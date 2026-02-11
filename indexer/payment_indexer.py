"""
Blockchain Event Indexer for MCPPayment Contract
Watches for PaymentMade events and updates invoice status
"""

import asyncio
import os
import sys
import logging
from web3 import Web3
from web3.contract import Contract
from motor.motor_asyncio import AsyncIOMotorClient
from datetime import datetime, timezone
from dotenv import load_dotenv
from pathlib import Path

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Load environment variables
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# Contract ABI - only the events and functions we need
MCP_PAYMENT_ABI = [
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "name": "invoiceId", "type": "bytes32"},
            {"indexed": True, "name": "payer", "type": "address"},
            {"indexed": False, "name": "amount", "type": "uint256"},
            {"indexed": False, "name": "timestamp", "type": "uint256"},
            {"indexed": False, "name": "requestFingerprint", "type": "bytes32"}
        ],
        "name": "PaymentMade",
        "type": "event"
    },
    {
        "inputs": [{"name": "invoiceId", "type": "bytes32"}],
        "name": "isPaid",
        "outputs": [{"name": "", "type": "bool"}],
        "stateMutability": "view",
        "type": "function"
    }
]


class PaymentIndexer:
    """Indexes PaymentMade events from MCPPayment contract"""
    
    def __init__(self):
        """Initialize the indexer"""
        # Get configuration from environment
        self.rpc_url = os.environ.get('CREDITCOIN_RPC_URL', 'https://rpc.cc3-testnet.creditcoin.network')
        self.contract_address = os.environ.get('MCP_PAYMENT_CONTRACT_ADDRESS')
        self.confirmation_blocks = int(os.environ.get('CONFIRMATION_BLOCKS', '1'))
        self.poll_interval = int(os.environ.get('INDEXER_POLL_INTERVAL', '10'))  # seconds
        
        # Validate configuration
        if not self.contract_address:
            raise ValueError("MCP_PAYMENT_CONTRACT_ADDRESS not set in environment")
        
        # Initialize Web3
        logger.info(f"Connecting to Creditcoin RPC: {self.rpc_url}")
        self.web3 = Web3(Web3.HTTPProvider(self.rpc_url))
        
        if not self.web3.is_connected():
            raise ConnectionError(f"Failed to connect to Creditcoin RPC: {self.rpc_url}")
        
        logger.info(f"Connected to Creditcoin. Chain ID: {self.web3.eth.chain_id}")
        
        # Initialize contract
        self.contract: Contract = self.web3.eth.contract(
            address=Web3.to_checksum_address(self.contract_address),
            abi=MCP_PAYMENT_ABI
        )
        
        # Initialize MongoDB
        mongo_url = os.environ['MONGO_URL']
        self.mongo_client = AsyncIOMotorClient(mongo_url)
        self.db = self.mongo_client[os.environ['DB_NAME']]
        
        # Track last processed block
        self.last_processed_block = None
        
        logger.info(f"Indexer initialized. Contract: {self.contract_address}")
    
    def invoice_bytes32_to_uuid(self, invoice_bytes32: str) -> str:
        """
        We need to reverse the bytes32 -> UUID mapping
        Since we use SHA256 hash of UUID, we need to store this mapping
        The invoice creation already stores the invoice_id (UUID) in DB
        We'll query by the bytes32 hash instead
        """
        # For now, we'll search by matching the fingerprint or use a mapping table
        # In production, consider adding an index on invoice_bytes32 field
        return invoice_bytes32
    
    async def get_invoice_by_bytes32(self, invoice_bytes32: str):
        """
        Find invoice by its bytes32 representation
        
        Note: We store both UUID and can compute bytes32 from UUID
        We need to query all pending invoices and check which one matches
        """
        from payment_models import invoice_id_to_bytes32
        
        # Get all pending invoices
        pending_invoices = await self.db.invoices.find(
            {"status": "pending"},
            {"_id": 0}
        ).to_list(1000)
        
        # Find matching invoice
        for inv in pending_invoices:
            invoice_id = inv.get('invoice_id')
            if invoice_id and invoice_id_to_bytes32(invoice_id) == invoice_bytes32:
                return inv
        
        return None
    
    async def process_payment_event(self, event: dict):
        """
        Process a PaymentMade event
        
        Args:
            event: Event log dictionary
        """
        try:
            # Extract event data
            invoice_bytes32 = event['args']['invoiceId'].hex()
            payer = event['args']['payer']
            amount = event['args']['amount']
            timestamp = event['args']['timestamp']
            request_fingerprint = event['args']['requestFingerprint'].hex()
            tx_hash = event['transactionHash'].hex()
            block_number = event['blockNumber']
            
            logger.info(f"Processing payment event:")
            logger.info(f"  Invoice: {invoice_bytes32}")
            logger.info(f"  Payer: {payer}")
            logger.info(f"  Amount: {amount} wei")
            logger.info(f"  TX: {tx_hash}")
            logger.info(f"  Block: {block_number}")
            
            # Find corresponding invoice in database
            invoice = await self.get_invoice_by_bytes32(invoice_bytes32)
            
            if not invoice:
                logger.warning(f"No pending invoice found for bytes32: {invoice_bytes32}")
                return
            
            invoice_id = invoice['invoice_id']
            
            # Verify request fingerprint matches
            if invoice.get('request_fingerprint') != request_fingerprint:
                logger.warning(
                    f"Request fingerprint mismatch for invoice {invoice_id}. "
                    f"Expected: {invoice.get('request_fingerprint')}, Got: {request_fingerprint}"
                )
                # Still process but log warning
            
            # Verify amount matches expected
            expected_amount = int(invoice['amount_wei'])
            if amount != expected_amount:
                logger.warning(
                    f"Payment amount mismatch for invoice {invoice_id}. "
                    f"Expected: {expected_amount} wei, Got: {amount} wei"
                )
                # Still process but log warning
            
            # Check confirmation depth
            current_block = self.web3.eth.block_number
            confirmations = current_block - block_number
            
            if confirmations < self.confirmation_blocks:
                logger.info(
                    f"Waiting for confirmations. Current: {confirmations}, "
                    f"Required: {self.confirmation_blocks}"
                )
                return
            
            # Update invoice status to paid
            result = await self.db.invoices.update_one(
                {"invoice_id": invoice_id},
                {
                    "$set": {
                        "status": "paid",
                        "paid_at": datetime.now(timezone.utc).isoformat(),
                        "tx_hash": tx_hash,
                        "payer_address": payer
                    }
                }
            )
            
            if result.modified_count > 0:
                logger.info(f"✅ Invoice {invoice_id} marked as PAID")
            else:
                logger.warning(f"Failed to update invoice {invoice_id}")
        
        except Exception as e:
            logger.error(f"Error processing payment event: {e}", exc_info=True)
    
    async def poll_events(self):
        """Poll for new PaymentMade events"""
        try:
            current_block = self.web3.eth.block_number
            
            # Initialize last_processed_block if not set
            if self.last_processed_block is None:
                # Start from 100 blocks ago or genesis
                self.last_processed_block = max(0, current_block - 100)
                logger.info(f"Starting from block: {self.last_processed_block}")
            
            # Don't query if no new blocks
            if current_block <= self.last_processed_block:
                return
            
            # Query events from last processed block to current
            from_block = self.last_processed_block + 1
            to_block = current_block
            
            logger.info(f"Querying blocks {from_block} to {to_block}")
            
            # Get PaymentMade events
            events = self.contract.events.PaymentMade.get_logs(
                fromBlock=from_block,
                toBlock=to_block
            )
            
            logger.info(f"Found {len(events)} PaymentMade events")
            
            # Process each event
            for event in events:
                await self.process_payment_event(event)
            
            # Update last processed block
            self.last_processed_block = to_block
        
        except Exception as e:
            logger.error(f"Error polling events: {e}", exc_info=True)
    
    async def run(self):
        """Main indexer loop"""
        logger.info("Starting Payment Indexer...")
        logger.info(f"Contract: {self.contract_address}")
        logger.info(f"Poll interval: {self.poll_interval}s")
        logger.info(f"Confirmation blocks: {self.confirmation_blocks}")
        
        try:
            while True:
                await self.poll_events()
                await asyncio.sleep(self.poll_interval)
        except KeyboardInterrupt:
            logger.info("Indexer stopped by user")
        except Exception as e:
            logger.error(f"Indexer error: {e}", exc_info=True)
            raise
        finally:
            self.mongo_client.close()
            logger.info("Indexer shut down")


async def main():
    """Entry point for the indexer"""
    try:
        indexer = PaymentIndexer()
        await indexer.run()
    except Exception as e:
        logger.error(f"Failed to start indexer: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
