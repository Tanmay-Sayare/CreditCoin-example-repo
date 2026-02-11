from fastapi import FastAPI, APIRouter, Request, Header
from fastapi.responses import JSONResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone

# Import x402 payment modules
from payment_models import (
    Invoice, InvoiceCreate, InvoiceStatus, PaymentVerification,
    ctc_to_wei
)
from x402_middleware import X402PaymentManager

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Initialize x402 Payment Manager
contract_address = os.environ.get('MCP_PAYMENT_CONTRACT_ADDRESS', '0x0000000000000000000000000000000000000000')
payment_amount_ctc = float(os.environ.get('PAYMENT_AMOUNT_CTC', '0.001'))
payment_amount_wei = ctc_to_wei(payment_amount_ctc)

payment_manager = X402PaymentManager(
    db=db,
    contract_address=contract_address,
    payment_amount_wei=payment_amount_wei
)

# Create the main app without a prefix
app = FastAPI(
    title="x402 MCP Payment Server",
    description="MCP Server with x402 payment requirement for protected endpoints",
    version="1.0.0"
)

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# Define Models
class StatusCheck(BaseModel):
    model_config = ConfigDict(extra="ignore")  # Ignore MongoDB's _id field
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    client_name: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StatusCheckCreate(BaseModel):
    client_name: str

# ============================================================================
# PUBLIC ROUTES (No payment required)
# ============================================================================

@api_router.get("/")
async def root():
    """Public root endpoint"""
    return {
        "message": "x402 MCP Payment Server",
        "version": "1.0.0",
        "payment_required": f"{payment_amount_ctc} CTC per protected request",
        "contract": contract_address,
        "network": "Creditcoin Testnet (Chain ID: 102031)",
        "docs": "/docs"
    }

@api_router.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


# ============================================================================
# x402 PAYMENT ROUTES
# ============================================================================

@api_router.post("/x402/invoice", response_model=Invoice)
async def create_invoice_endpoint(
    request: Request,
    invoice_request: InvoiceCreate
):
    """
    Create a new payment invoice for accessing a protected endpoint
    
    This is called automatically when you try to access a protected endpoint
    without payment, but can also be called directly to pre-generate an invoice.
    """
    invoice = await payment_manager.create_invoice(
        endpoint=invoice_request.endpoint,
        requester_id=invoice_request.requester_id,
        additional_params=invoice_request.additional_params
    )
    return invoice


@api_router.get("/x402/verify/{invoice_id}")
async def verify_payment(invoice_id: str):
    """
    Verify if an invoice has been paid
    
    Args:
        invoice_id: The invoice UUID
    
    Returns:
        Payment verification status
    """
    status = await payment_manager.check_invoice_status(invoice_id)
    
    if not status["found"]:
        return JSONResponse(
            status_code=404,
            content={"error": "Invoice not found", "invoice_id": invoice_id}
        )
    
    invoice = status.get("invoice")
    
    return PaymentVerification(
        invoice_id=invoice_id,
        is_paid=status["is_paid"],
        status=InvoiceStatus(status["status"]),
        tx_hash=invoice.tx_hash if invoice else None,
        payer_address=invoice.payer_address if invoice else None,
        paid_at=invoice.paid_at if invoice else None
    )


@api_router.get("/x402/invoice/{invoice_id}", response_model=Invoice)
async def get_invoice_endpoint(invoice_id: str):
    """
    Get invoice details by ID
    
    Args:
        invoice_id: The invoice UUID
    
    Returns:
        Invoice object with payment details
    """
    invoice = await payment_manager.get_invoice(invoice_id)
    
    if not invoice:
        return JSONResponse(
            status_code=404,
            content={"error": "Invoice not found", "invoice_id": invoice_id}
        )
    
    return invoice


# ============================================================================
# PROTECTED ROUTES (Payment required via x402)
# ============================================================================

async def check_payment_or_402(request: Request, x_invoice_id: Optional[str] = Header(None)):
    """
    Dependency to check payment status and return 402 if not paid
    
    Agents should include X-Invoice-ID header with a paid invoice ID
    """
    if not x_invoice_id:
        # No invoice provided, create one and return 402
        invoice = await payment_manager.create_invoice(
            endpoint=str(request.url.path),
            requester_id=request.headers.get("X-Requester-ID")
        )
        response = payment_manager.generate_402_response(invoice)
        return response
    
    # Check if the provided invoice is paid
    status = await payment_manager.check_invoice_status(x_invoice_id)
    
    if not status["found"]:
        return JSONResponse(
            status_code=404,
            content={
                "error": "Invoice not found",
                "invoice_id": x_invoice_id,
                "message": "Please create a new invoice via POST /api/x402/invoice"
            }
        )
    
    if not status["is_paid"]:
        if status["status"] == "expired":
            return JSONResponse(
                status_code=410,
                content={
                    "error": "Invoice expired",
                    "invoice_id": x_invoice_id,
                    "message": "Please create a new invoice via POST /api/x402/invoice"
                }
            )
        
        # Return 402 with invoice details
        invoice = status["invoice"]
        response = payment_manager.generate_402_response(invoice)
        return response
    
    # Payment verified, allow request to proceed
    return None  # None means no error, proceed with request


@api_router.post("/status", response_model=StatusCheck)
async def create_status_check(
    input: StatusCheckCreate,
    request: Request,
    x_invoice_id: Optional[str] = Header(None)
):
    """
    Create a status check entry (PROTECTED - requires payment)
    
    Headers:
        X-Invoice-ID: Paid invoice ID for this request
        X-Requester-ID: (Optional) Your agent/user identifier
    """
    # Check payment
    payment_check = await check_payment_or_402(request, x_invoice_id)
    if payment_check:
        return payment_check  # Return 402 or error response
    
    # Payment verified, process request
    status_dict = input.model_dump()
    status_obj = StatusCheck(**status_dict)
    
    # Convert to dict and serialize datetime to ISO string for MongoDB
    doc = status_obj.model_dump()
    doc['timestamp'] = doc['timestamp'].isoformat()
    
    _ = await db.status_checks.insert_one(doc)
    return status_obj


@api_router.get("/status", response_model=List[StatusCheck])
async def get_status_checks(
    request: Request,
    x_invoice_id: Optional[str] = Header(None)
):
    """
    Get all status check entries (PROTECTED - requires payment)
    
    Headers:
        X-Invoice-ID: Paid invoice ID for this request
        X-Requester-ID: (Optional) Your agent/user identifier
    """
    # Check payment
    payment_check = await check_payment_or_402(request, x_invoice_id)
    if payment_check:
        return payment_check  # Return 402 or error response
    
    # Payment verified, process request
    # Exclude MongoDB's _id field from the query results
    status_checks = await db.status_checks.find({}, {"_id": 0}).to_list(1000)
    
    # Convert ISO string timestamps back to datetime objects
    for check in status_checks:
        if isinstance(check['timestamp'], str):
            check['timestamp'] = datetime.fromisoformat(check['timestamp'])
    
    return status_checks

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()