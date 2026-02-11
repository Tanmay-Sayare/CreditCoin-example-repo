"""
Integration tests for x402 Payment System
Tests the complete flow without actual blockchain payments
"""

import asyncio
import sys
from motor.motor_asyncio import AsyncIOMotorClient
from datetime import datetime, timezone
import os
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent / 'backend'))

from payment_models import (
    Invoice, InvoiceStatus, ctc_to_wei, wei_to_ctc,
    generate_request_fingerprint, invoice_id_to_bytes32
)
from x402_middleware import X402PaymentManager


class TestX402Flow:
    """Test suite for x402 payment flow"""
    
    def __init__(self):
        self.client = AsyncIOMotorClient('mongodb://localhost:27017')
        self.db = self.client['test_database']
        
        self.payment_manager = X402PaymentManager(
            db=self.db,
            contract_address='0x1234567890abcdef1234567890abcdef12345678',
            payment_amount_wei=ctc_to_wei(0.001)
        )
        
        print("✅ Test environment initialized")
        print(f"   Contract: {self.payment_manager.contract_address}")
        print(f"   Payment: {self.payment_manager.payment_amount_ctc} CTC\n")
    
    async def test_invoice_creation(self):
        """Test 1: Create an invoice"""
        print("🧪 Test 1: Invoice Creation")
        
        invoice = await self.payment_manager.create_invoice(
            endpoint='/api/status',
            requester_id='test-agent-001',
            additional_params={'test': 'param'}
        )
        
        assert invoice.invoice_id is not None
        assert invoice.status == InvoiceStatus.PENDING
        assert invoice.amount_ctc == '0.001'
        assert invoice.endpoint == '/api/status'
        
        print(f"   ✅ Invoice created: {invoice.invoice_id}")
        print(f"   Amount: {invoice.amount_ctc} CTC")
        print(f"   Status: {invoice.status}")
        print(f"   Deadline: {invoice.deadline}\n")
        
        return invoice
    
    async def test_invoice_retrieval(self, invoice_id):
        """Test 2: Retrieve an invoice"""
        print("🧪 Test 2: Invoice Retrieval")
        
        invoice = await self.payment_manager.get_invoice(invoice_id)
        
        assert invoice is not None
        assert invoice.invoice_id == invoice_id
        
        print(f"   ✅ Invoice retrieved: {invoice.invoice_id}")
        print(f"   Status: {invoice.status}\n")
        
        return invoice
    
    async def test_invoice_status_check(self, invoice_id):
        """Test 3: Check invoice status (unpaid)"""
        print("🧪 Test 3: Invoice Status Check (Unpaid)")
        
        status = await self.payment_manager.check_invoice_status(invoice_id)
        
        assert status['found'] is True
        assert status['is_paid'] is False
        assert status['status'] == 'pending'
        
        print(f"   ✅ Status checked")
        print(f"   Found: {status['found']}")
        print(f"   Paid: {status['is_paid']}")
        print(f"   Status: {status['status']}\n")
    
    async def test_mark_invoice_paid(self, invoice_id):
        """Test 4: Mark invoice as paid (simulating indexer)"""
        print("🧪 Test 4: Mark Invoice as Paid")
        
        result = await self.payment_manager.mark_invoice_paid(
            invoice_id=invoice_id,
            tx_hash='0xabcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890',
            payer_address='0x1234567890123456789012345678901234567890'
        )
        
        assert result is True
        
        # Verify it's marked as paid
        status = await self.payment_manager.check_invoice_status(invoice_id)
        assert status['is_paid'] is True
        assert status['status'] == 'paid'
        
        invoice = status['invoice']
        
        print(f"   ✅ Invoice marked as PAID")
        print(f"   TX Hash: {invoice.tx_hash}")
        print(f"   Payer: {invoice.payer_address}")
        print(f"   Paid At: {invoice.paid_at}\n")
    
    async def test_402_response_generation(self, invoice):
        """Test 5: Generate 402 response"""
        print("🧪 Test 5: Generate 402 Response")
        
        response = self.payment_manager.generate_402_response(invoice)
        
        assert response.status_code == 402
        
        data = response.body.decode('utf-8')
        import json
        response_json = json.loads(data)
        
        assert response_json['status'] == 402
        assert 'x402' in response_json
        assert response_json['x402']['invoice_id_uuid'] == invoice.invoice_id
        
        print(f"   ✅ 402 Response generated")
        print(f"   Status: {response_json['status']}")
        print(f"   Invoice ID: {response_json['x402']['invoice_id_uuid']}")
        print(f"   Amount: {response_json['x402']['amount_ctc']} CTC")
        print(f"   Method: {response_json['x402']['method']}\n")
    
    async def test_helper_functions(self):
        """Test 6: Helper functions"""
        print("🧪 Test 6: Helper Functions")
        
        # Test CTC to wei conversion
        ctc_amount = 0.001
        wei_amount = ctc_to_wei(ctc_amount)
        assert wei_amount == 1000000000000000
        print(f"   ✅ CTC to Wei: {ctc_amount} CTC = {wei_amount} wei")
        
        # Test wei to CTC conversion
        ctc_back = wei_to_ctc(wei_amount)
        assert ctc_back == '0.001'
        print(f"   ✅ Wei to CTC: {wei_amount} wei = {ctc_back} CTC")
        
        # Test invoice_id to bytes32
        test_id = "test-uuid-1234"
        bytes32 = invoice_id_to_bytes32(test_id)
        assert bytes32.startswith('0x')
        assert len(bytes32) == 66  # 0x + 64 hex chars
        print(f"   ✅ Invoice to Bytes32: {test_id} -> {bytes32[:20]}...")
        
        # Test fingerprint generation
        fingerprint = generate_request_fingerprint('/api/test', 'agent-1', {'key': 'value'})
        assert fingerprint.startswith('0x')
        assert len(fingerprint) == 66
        print(f"   ✅ Fingerprint generated: {fingerprint[:20]}...\n")
    
    async def run_all_tests(self):
        """Run all tests"""
        print("="*60)
        print("🚀 Starting x402 Payment System Tests")
        print("="*60 + "\n")
        
        try:
            # Test helper functions first
            await self.test_helper_functions()
            
            # Test invoice creation
            invoice = await self.test_invoice_creation()
            
            # Test invoice retrieval
            await self.test_invoice_retrieval(invoice.invoice_id)
            
            # Test status check (unpaid)
            await self.test_invoice_status_check(invoice.invoice_id)
            
            # Test 402 response generation
            await self.test_402_response_generation(invoice)
            
            # Test marking as paid
            await self.test_mark_invoice_paid(invoice.invoice_id)
            
            print("="*60)
            print("✅ ALL TESTS PASSED")
            print("="*60 + "\n")
            
            return True
        
        except AssertionError as e:
            print(f"\n❌ TEST FAILED: {e}\n")
            return False
        except Exception as e:
            print(f"\n❌ ERROR: {e}\n")
            import traceback
            traceback.print_exc()
            return False
        finally:
            self.client.close()


async def main():
    """Main test runner"""
    tester = TestX402Flow()
    success = await tester.run_all_tests()
    
    if not success:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
