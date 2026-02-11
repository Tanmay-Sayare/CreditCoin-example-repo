"""
Payment Models for x402 MCP Payment System
Handles invoice generation, validation, and payment tracking
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import Optional
from datetime import datetime, timezone, timedelta
from enum import Enum
import uuid
import hashlib


class InvoiceStatus(str, Enum):
    """Invoice payment status"""
    PENDING = "pending"
    PAID = "paid"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class Invoice(BaseModel):
    """Invoice model for x402 payments"""
    model_config = ConfigDict(extra="ignore")
    
    invoice_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    amount_wei: str  # Store as string to handle large numbers
    amount_ctc: str  # Human-readable CTC amount (e.g., "0.001")
    network: str = "creditcoin"
    chain_id: int = 102031  # Creditcoin Testnet
    payee_contract: str  # Contract address where payment should be sent
    status: InvoiceStatus = InvoiceStatus.PENDING
    request_fingerprint: str  # Hash of request details (endpoint + params + requester)
    endpoint: str  # API endpoint being accessed
    requester_id: Optional[str] = None  # Optional: agent/user identifier
    deadline: datetime = Field(default_factory=lambda: datetime.now(timezone.utc) + timedelta(minutes=30))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    paid_at: Optional[datetime] = None
    tx_hash: Optional[str] = None  # Blockchain transaction hash
    payer_address: Optional[str] = None  # Ethereum address that paid


class InvoiceCreate(BaseModel):
    """Request model for creating an invoice"""
    endpoint: str
    requester_id: Optional[str] = None
    additional_params: Optional[dict] = None


class InvoiceResponse(BaseModel):
    """Response model for 402 Payment Required"""
    status: int = 402
    message: str = "Payment required to access this resource"
    x402: dict  # Contains payment instructions
    human: str  # Human-readable payment instructions


class PaymentVerification(BaseModel):
    """Payment verification result"""
    invoice_id: str
    is_paid: bool
    status: InvoiceStatus
    tx_hash: Optional[str] = None
    payer_address: Optional[str] = None
    paid_at: Optional[datetime] = None


def generate_request_fingerprint(
    endpoint: str,
    requester_id: Optional[str] = None,
    params: Optional[dict] = None
) -> str:
    """
    Generate a unique fingerprint for the request to prevent replay attacks
    
    Args:
        endpoint: API endpoint path
        requester_id: Identifier for the requester (optional)
        params: Additional request parameters (optional)
    
    Returns:
        Hex string of the SHA256 hash (with 0x prefix for bytes32 compatibility)
    """
    # Construct fingerprint data
    fingerprint_data = f"{endpoint}|{requester_id or 'anonymous'}"
    
    if params:
        # Sort params for consistent hashing
        param_str = "|".join(f"{k}:{v}" for k, v in sorted(params.items()))
        fingerprint_data += f"|{param_str}"
    
    # Add timestamp to make it unique (within second)
    fingerprint_data += f"|{datetime.now(timezone.utc).isoformat()}"
    
    # Generate SHA256 hash
    hash_obj = hashlib.sha256(fingerprint_data.encode('utf-8'))
    
    # Return as hex string with 0x prefix (bytes32 format for Solidity)
    return "0x" + hash_obj.hexdigest()


def invoice_id_to_bytes32(invoice_id: str) -> str:
    """
    Convert UUID invoice_id to bytes32 format for Solidity
    
    Args:
        invoice_id: UUID string
    
    Returns:
        Hex string with 0x prefix (bytes32 format)
    """
    # Hash the UUID to get a consistent bytes32 representation
    hash_obj = hashlib.sha256(invoice_id.encode('utf-8'))
    return "0x" + hash_obj.hexdigest()


def wei_to_ctc(wei_amount: int) -> str:
    """
    Convert wei to CTC (1 CTC = 10^18 wei)
    
    Args:
        wei_amount: Amount in wei
    
    Returns:
        String representation of CTC amount
    """
    return str(wei_amount / 10**18)


def ctc_to_wei(ctc_amount: float) -> int:
    """
    Convert CTC to wei (1 CTC = 10^18 wei)
    
    Args:
        ctc_amount: Amount in CTC
    
    Returns:
        Amount in wei
    """
    return int(ctc_amount * 10**18)
