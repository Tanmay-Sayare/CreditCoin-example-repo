"""
Example Agent Implementation for x402 Payment System
Demonstrates how an AI agent can automatically handle 402 payments
"""

import requests
from web3 import Web3
import time
from typing import Optional, Dict, Any


class X402Agent:
    """
    An AI agent that can automatically handle x402 payment requirements
    """
    
    def __init__(
        self,
        mcp_server_url: str,
        contract_address: str,
        private_key: str,
        rpc_url: str = "https://rpc.cc3-testnet.creditcoin.network",
        agent_id: str = "agent-001"
    ):
        """
        Initialize the x402 agent
        
        Args:
            mcp_server_url: Base URL of the MCP server
            contract_address: MCPPayment contract address
            private_key: Private key for signing transactions
            rpc_url: Creditcoin RPC URL
            agent_id: Unique identifier for this agent
        """
        self.mcp_server = mcp_server_url.rstrip('/')
        self.contract_address = contract_address
        self.private_key = private_key
        self.agent_id = agent_id
        
        # Initialize Web3
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        
        if not self.w3.is_connected():
            raise ConnectionError(f"Failed to connect to {rpc_url}")
        
        # Get account from private key
        self.account = self.w3.eth.account.from_key(private_key)
        
        print(f"🤖 Agent initialized")
        print(f"   Agent ID: {self.agent_id}")
        print(f"   Address: {self.account.address}")
        print(f"   Network: Chain ID {self.w3.eth.chain_id}")
        print(f"   MCP Server: {self.mcp_server}")
        
        # Contract ABI (only what we need)
        self.contract_abi = [{
            "inputs": [
                {"name": "invoiceId", "type": "bytes32"},
                {"name": "requestFingerprint", "type": "bytes32"}
            ],
            "name": "pay",
            "outputs": [],
            "stateMutability": "payable",
            "type": "function"
        }]
        
        self.contract = self.w3.eth.contract(
            address=Web3.to_checksum_address(contract_address),
            abi=self.contract_abi
        )
        
        # Cache of paid invoices (to avoid re-paying)
        self.paid_invoices = {}
    
    def _make_payment(self, payment_info: Dict[str, Any]) -> str:
        """
        Make on-chain payment for an invoice
        
        Args:
            payment_info: Payment information from 402 response
        
        Returns:
            Transaction hash
        """
        invoice_id = payment_info['invoice_id']
        fingerprint = payment_info['request_fingerprint']
        amount_wei = int(payment_info['amount_wei'])
        
        print(f"💳 Making payment...")
        print(f"   Amount: {payment_info['amount_ctc']} CTC")
        print(f"   Invoice: {invoice_id[:20]}...")
        
        # Build transaction
        tx = self.contract.functions.pay(
            bytes.fromhex(invoice_id[2:]),
            bytes.fromhex(fingerprint[2:])
        ).build_transaction({
            'from': self.account.address,
            'value': amount_wei,
            'gas': 100000,
            'gasPrice': self.w3.eth.gas_price,
            'nonce': self.w3.eth.get_transaction_count(self.account.address)
        })
        
        # Sign transaction
        signed_tx = self.w3.eth.account.sign_transaction(tx, self.private_key)
        
        # Send transaction
        tx_hash = self.w3.eth.send_raw_transaction(signed_tx.raw_transaction)
        tx_hash_hex = tx_hash.hex()
        
        print(f"   📤 Transaction sent: {tx_hash_hex}")
        
        # Wait for confirmation
        print(f"   ⏳ Waiting for confirmation...")
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)
        
        if receipt['status'] == 1:
            print(f"   ✅ Payment confirmed in block {receipt['blockNumber']}")
        else:
            raise Exception("Transaction failed")
        
        return tx_hash_hex
    
    def _wait_for_indexer(self, invoice_id: str, max_wait: int = 30) -> bool:
        """
        Wait for the indexer to detect and process the payment
        
        Args:
            invoice_id: Invoice UUID to check
            max_wait: Maximum seconds to wait
        
        Returns:
            True if payment verified, False if timeout
        """
        print(f"   ⏳ Waiting for indexer to process payment...")
        
        start_time = time.time()
        
        while time.time() - start_time < max_wait:
            response = requests.get(
                f"{self.mcp_server}/api/x402/verify/{invoice_id}"
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get('is_paid'):
                    print(f"   ✅ Payment verified by indexer")
                    return True
            
            time.sleep(2)  # Poll every 2 seconds
        
        print(f"   ⚠️ Indexer verification timeout (waited {max_wait}s)")
        return False
    
    def request(
        self,
        method: str,
        endpoint: str,
        data: Optional[Dict] = None,
        auto_pay: bool = True,
        max_retries: int = 3
    ) -> requests.Response:
        """
        Make a request to the MCP server with automatic payment handling
        
        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint (e.g., '/api/status')
            data: Request data for POST/PUT
            auto_pay: Automatically pay if 402 received
            max_retries: Maximum payment retry attempts
        
        Returns:
            Response object
        
        Raises:
            Exception if payment fails or non-402/200 response
        """
        url = f"{self.mcp_server}{endpoint}"
        headers = {
            'X-Requester-ID': self.agent_id
        }
        
        attempt = 0
        
        while attempt < max_retries:
            attempt += 1
            
            # Make request
            print(f"\n🌐 Request #{attempt}: {method} {endpoint}")
            
            if method == 'GET':
                response = requests.get(url, headers=headers)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=headers)
            else:
                raise ValueError(f"Unsupported method: {method}")
            
            # Handle response
            if response.status_code == 200:
                print(f"   ✅ Success (200 OK)")
                return response
            
            elif response.status_code == 402:
                print(f"   💳 Payment required (402)")
                
                if not auto_pay:
                    print(f"   ⚠️ Auto-pay disabled, returning 402 response")
                    return response
                
                # Extract payment info
                payment_info = response.json().get('x402')
                if not payment_info:
                    raise Exception("Invalid 402 response: missing x402 data")
                
                invoice_uuid = payment_info.get('invoice_id_uuid')
                
                # Check if we already paid this invoice
                if invoice_uuid in self.paid_invoices:
                    print(f"   ℹ️ Already paid this invoice, using cached ID")
                    headers['X-Invoice-ID'] = invoice_uuid
                    continue
                
                # Make payment
                tx_hash = self._make_payment(payment_info)
                
                # Wait for indexer
                verified = self._wait_for_indexer(invoice_uuid, max_wait=30)
                
                if verified:
                    # Cache paid invoice
                    self.paid_invoices[invoice_uuid] = tx_hash
                    
                    # Retry request with invoice ID
                    headers['X-Invoice-ID'] = invoice_uuid
                    print(f"   🔄 Retrying request with paid invoice...")
                    continue
                else:
                    # Indexer didn't confirm yet, but try anyway
                    headers['X-Invoice-ID'] = invoice_uuid
                    print(f"   🔄 Retrying request (indexer pending)...")
                    continue
            
            else:
                # Other error
                print(f"   ❌ Error {response.status_code}: {response.text[:200]}")
                return response
        
        raise Exception(f"Max retries ({max_retries}) exceeded")
    
    def get(self, endpoint: str, **kwargs) -> requests.Response:
        """GET request with automatic payment handling"""
        return self.request('GET', endpoint, **kwargs)
    
    def post(self, endpoint: str, data: Dict, **kwargs) -> requests.Response:
        """POST request with automatic payment handling"""
        return self.request('POST', endpoint, data=data, **kwargs)


# Example usage
def main():
    """
    Example: Using the X402Agent to interact with protected endpoints
    """
    
    print("="*60)
    print("🤖 X402 Agent Example")
    print("="*60)
    
    # IMPORTANT: Replace these with your actual values
    agent = X402Agent(
        mcp_server_url='http://localhost:8001',
        contract_address='0xYourContractAddress',  # Replace with deployed contract
        private_key='0xYourPrivateKey',  # Replace with your private key
        rpc_url='https://rpc.cc3-testnet.creditcoin.network',
        agent_id='example-agent-001'
    )
    
    # Example 1: GET request to protected endpoint
    print("\n" + "="*60)
    print("Example 1: GET /api/status")
    print("="*60)
    
    response = agent.get('/api/status')
    
    if response.status_code == 200:
        data = response.json()
        print(f"\n📊 Retrieved {len(data)} status entries")
    
    # Example 2: POST request to protected endpoint
    print("\n" + "="*60)
    print("Example 2: POST /api/status")
    print("="*60)
    
    response = agent.post('/api/status', data={
        'client_name': 'AI Agent Test'
    })
    
    if response.status_code == 200:
        data = response.json()
        print(f"\n✅ Created status entry: {data.get('client_name')}")
    
    print("\n" + "="*60)
    print("✅ Demo complete")
    print("="*60)


if __name__ == "__main__":
    # NOTE: This is an example. To actually run this, you need:
    # 1. Deploy the MCPPayment contract
    # 2. Get testnet CTC tokens
    # 3. Replace placeholder values above
    # 4. Have the MCP server and indexer running
    
    print("\n⚠️  This is an example script.")
    print("    To run, uncomment main() and configure your credentials.\n")
    
    # Uncomment to run:
    # main()
