"""
x402 Payment Middleware and Utilities
Handles payment requirement checks and 402 response generation
"""

from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from motor.motor_asyncio import AsyncIOMotorClient
from datetime import datetime, timezone
import os
from typing import Optional, Callable
from functools import wraps

from payment_models import (
    Invoice,
    InvoiceStatus,
    InvoiceResponse,
    generate_request_fingerprint,
    invoice_id_to_bytes32,
    wei_to_ctc,
    ctc_to_wei
)


class X402PaymentManager:
    """Manages x402 payment flow and invoice lifecycle"""
    
    def __init__(self, db: AsyncIOMotorClient, contract_address: str, payment_amount_wei: int):
        """
        Initialize payment manager
        
        Args:
            db: MongoDB database instance
            contract_address: Deployed MCPPayment contract address
            payment_amount_wei: Default payment amount in wei
        """
        self.db = db
        self.contract_address = contract_address
        self.payment_amount_wei = payment_amount_wei
        self.payment_amount_ctc = wei_to_ctc(payment_amount_wei)
    
    async def create_invoice(
        self,
        endpoint: str,
        requester_id: Optional[str] = None,
        additional_params: Optional[dict] = None
    ) -> Invoice:
        """
        Create a new payment invoice
        
        Args:
            endpoint: API endpoint requiring payment
            requester_id: Optional identifier for requester
            additional_params: Additional request parameters
        
        Returns:
            Invoice object
        """
        # Generate request fingerprint
        request_fingerprint = generate_request_fingerprint(
            endpoint, requester_id, additional_params
        )
        
        # Create invoice
        invoice = Invoice(
            amount_wei=str(self.payment_amount_wei),
            amount_ctc=self.payment_amount_ctc,
            payee_contract=self.contract_address,
            request_fingerprint=request_fingerprint,
            endpoint=endpoint,
            requester_id=requester_id
        )
        
        # Store in database
        invoice_dict = invoice.model_dump()
        # Convert datetime to ISO string for MongoDB
        invoice_dict['deadline'] = invoice_dict['deadline'].isoformat()
        invoice_dict['created_at'] = invoice_dict['created_at'].isoformat()
        
        await self.db.invoices.insert_one(invoice_dict)
        
        return invoice
    
    async def get_invoice(self, invoice_id: str) -> Optional[Invoice]:
        """
        Retrieve invoice by ID
        
        Args:
            invoice_id: Invoice UUID
        
        Returns:
            Invoice object or None if not found
        """
        invoice_dict = await self.db.invoices.find_one(
            {"invoice_id": invoice_id},
            {"_id": 0}
        )
        
        if not invoice_dict:
            return None
        
        # Convert ISO strings back to datetime
        if isinstance(invoice_dict.get('deadline'), str):
            invoice_dict['deadline'] = datetime.fromisoformat(invoice_dict['deadline'])
        if isinstance(invoice_dict.get('created_at'), str):
            invoice_dict['created_at'] = datetime.fromisoformat(invoice_dict['created_at'])
        if invoice_dict.get('paid_at') and isinstance(invoice_dict['paid_at'], str):
            invoice_dict['paid_at'] = datetime.fromisoformat(invoice_dict['paid_at'])
        
        return Invoice(**invoice_dict)
    
    async def mark_invoice_paid(
        self,
        invoice_id: str,
        tx_hash: str,
        payer_address: str
    ) -> bool:
        """
        Mark an invoice as paid
        
        Args:
            invoice_id: Invoice UUID
            tx_hash: Blockchain transaction hash
            payer_address: Address that made the payment
        
        Returns:
            True if updated successfully
        """
        result = await self.db.invoices.update_one(
            {"invoice_id": invoice_id},
            {
                "$set": {
                    "status": InvoiceStatus.PAID.value,
                    "paid_at": datetime.now(timezone.utc).isoformat(),
                    "tx_hash": tx_hash,
                    "payer_address": payer_address
                }
            }
        )
        
        return result.modified_count > 0
    
    async def check_invoice_status(self, invoice_id: str) -> dict:
        """
        Check if an invoice has been paid
        
        Args:
            invoice_id: Invoice UUID
        
        Returns:
            Dictionary with payment status information
        """
        invoice = await self.get_invoice(invoice_id)
        
        if not invoice:
            return {
                "found": False,
                "is_paid": False,
                "status": "not_found"
            }
        
        # Check if expired
        if invoice.status == InvoiceStatus.PENDING and invoice.deadline < datetime.now(timezone.utc):
            # Mark as expired
            await self.db.invoices.update_one(
                {"invoice_id": invoice_id},
                {"$set": {"status": InvoiceStatus.EXPIRED.value}}
            )
            invoice.status = InvoiceStatus.EXPIRED
        
        return {
            "found": True,
            "is_paid": invoice.status == InvoiceStatus.PAID,
            "status": invoice.status.value,
            "invoice": invoice
        }
    
    def generate_402_response(self, invoice: Invoice) -> JSONResponse:
        """
        Generate a 402 Payment Required response following x402 standard
        
        Args:
            invoice: Invoice object
        
        Returns:
            JSONResponse with 402 status
        """
        invoice_bytes32 = invoice_id_to_bytes32(invoice.invoice_id)
        
        response_data = {
            "status": 402,
            "message": "Payment required to access this resource",
            "x402": {
                "network": invoice.network,
                "chainId": invoice.chain_id,
                "payee_contract": invoice.payee_contract,
                "method": "pay(bytes32 invoiceId, bytes32 requestFingerprint) payable",
                "invoice_id": invoice_bytes32,
                "invoice_id_uuid": invoice.invoice_id,  # Also provide UUID for reference
                "request_fingerprint": invoice.request_fingerprint,
                "amount_wei": invoice.amount_wei,
                "amount_ctc": invoice.amount_ctc,
                "deadline": invoice.deadline.isoformat(),
                "deadline_unix": int(invoice.deadline.timestamp()),
                "verify_endpoint": f"/api/x402/verify/{invoice.invoice_id}",
                "rpc_url": os.environ.get('CREDITCOIN_RPC_URL', 'https://rpc.cc3-testnet.creditcoin.network')
            },
            "human": (
                f"Payment of {invoice.amount_ctc} CTC required to access {invoice.endpoint}. "
                f"Call pay(invoiceId, requestFingerprint) on contract {invoice.payee_contract} "
                f"with value {invoice.amount_ctc} CTC, then retry your request. "
                f"Invoice expires at {invoice.deadline.isoformat()}."
            )
        }
        
        return JSONResponse(
            status_code=402,
            content=response_data
        )


def create_payment_middleware(payment_manager: X402PaymentManager):
    """
    Create a middleware function to check for payment on protected routes
    
    Args:
        payment_manager: X402PaymentManager instance
    
    Returns:
        Middleware function
    """
    async def payment_check_dependency(
        request: Request,
        requester_id: Optional[str] = None
    ):
        """
        Dependency to check if payment has been made for this request
        Can be used with FastAPI's Depends()
        """
        # Check if there's a valid paid invoice for this request
        # In a real implementation, you'd need a way to associate requests with invoices
        # For MVP, we'll use a simple header-based approach
        
        invoice_id = request.headers.get("X-Invoice-ID")
        
        if not invoice_id:
            # No invoice provided, create one and return 402
            invoice = await payment_manager.create_invoice(
                endpoint=str(request.url.path),
                requester_id=requester_id
            )
            response = payment_manager.generate_402_response(invoice)
            raise HTTPException(status_code=402, detail=response.body.decode())
        
        # Check if the provided invoice is paid
        status = await payment_manager.check_invoice_status(invoice_id)
        
        if not status["found"]:
            raise HTTPException(status_code=404, detail="Invoice not found")
        
        if not status["is_paid"]:
            if status["status"] == "expired":
                raise HTTPException(status_code=410, detail="Invoice expired, please request a new one")
            # Return the invoice details again
            invoice = status["invoice"]
            response = payment_manager.generate_402_response(invoice)
            raise HTTPException(status_code=402, detail=response.body.decode())
        
        # Payment verified, allow request to proceed
        return True
    
    return payment_check_dependency
