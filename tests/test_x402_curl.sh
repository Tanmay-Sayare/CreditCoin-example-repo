#!/bin/bash

# x402 Payment Flow Test Script
# Demonstrates the complete payment flow using curl

set -e

BACKEND_URL="http://localhost:8001"
API="${BACKEND_URL}/api"

echo "============================================================"
echo "🧪 x402 Payment Flow Test"
echo "============================================================"
echo ""

# Test 1: Access root endpoint (public)
echo "📍 Test 1: Accessing public root endpoint..."
echo "   GET ${API}/"
response=$(curl -s "${API}/")
echo "   ✅ Response: $(echo $response | python3 -c 'import sys, json; print(json.load(sys.stdin).get("message"))')"
echo ""

# Test 2: Try to access protected endpoint without payment
echo "📍 Test 2: Accessing protected endpoint without payment..."
echo "   GET ${API}/status"
response=$(curl -s -w "\n%{http_code}" "${API}/status")
http_code=$(echo "$response" | tail -n 1)
body=$(echo "$response" | head -n -1)

if [ "$http_code" == "402" ]; then
    echo "   ✅ Received 402 Payment Required (as expected)"
    
    # Extract invoice details
    invoice_id=$(echo $body | python3 -c 'import sys, json; print(json.load(sys.stdin)["x402"]["invoice_id_uuid"])')
    amount_ctc=$(echo $body | python3 -c 'import sys, json; print(json.load(sys.stdin)["x402"]["amount_ctc"])')
    invoice_bytes32=$(echo $body | python3 -c 'import sys, json; print(json.load(sys.stdin)["x402"]["invoice_id"])')
    fingerprint=$(echo $body | python3 -c 'import sys, json; print(json.load(sys.stdin)["x402"]["request_fingerprint"])')
    
    echo "   Invoice ID (UUID): $invoice_id"
    echo "   Invoice ID (bytes32): ${invoice_bytes32:0:20}..."
    echo "   Amount: $amount_ctc CTC"
    echo "   Fingerprint: ${fingerprint:0:20}..."
else
    echo "   ❌ Expected 402, got $http_code"
    exit 1
fi
echo ""

# Test 3: Create invoice manually
echo "📍 Test 3: Creating invoice manually..."
echo "   POST ${API}/x402/invoice"
response=$(curl -s -X POST "${API}/x402/invoice" \
  -H "Content-Type: application/json" \
  -d '{
    "endpoint": "/api/status",
    "requester_id": "test-agent-cli"
  }')

new_invoice_id=$(echo $response | python3 -c 'import sys, json; print(json.load(sys.stdin)["invoice_id"])')
echo "   ✅ Created invoice: $new_invoice_id"
echo ""

# Test 4: Verify invoice status (should be unpaid)
echo "📍 Test 4: Verifying invoice status (unpaid)..."
echo "   GET ${API}/x402/verify/$new_invoice_id"
response=$(curl -s "${API}/x402/verify/$new_invoice_id")
is_paid=$(echo $response | python3 -c 'import sys, json; print(json.load(sys.stdin)["is_paid"])')
status=$(echo $response | python3 -c 'import sys, json; print(json.load(sys.stdin)["status"])')

if [ "$is_paid" == "False" ] && [ "$status" == "pending" ]; then
    echo "   ✅ Invoice status: pending (unpaid)"
else
    echo "   ❌ Unexpected status: is_paid=$is_paid, status=$status"
    exit 1
fi
echo ""

# Test 5: Simulate payment (manually mark as paid in DB)
echo "📍 Test 5: Simulating on-chain payment..."
echo "   (In production, agent would call contract.pay() here)"
echo "   Manually marking invoice as paid in MongoDB..."

mongosh test_database --quiet --eval "
db.invoices.updateOne(
    { invoice_id: '$new_invoice_id' },
    { 
        \$set: { 
            status: 'paid',
            paid_at: new Date().toISOString(),
            tx_hash: '0xabcd1234567890abcd1234567890abcd1234567890abcd1234567890abcd1234',
            payer_address: '0x1234567890123456789012345678901234567890'
        }
    }
)
" > /dev/null 2>&1

echo "   ✅ Invoice marked as paid"
echo ""

# Test 6: Verify invoice is now paid
echo "📍 Test 6: Verifying invoice status (paid)..."
echo "   GET ${API}/x402/verify/$new_invoice_id"
response=$(curl -s "${API}/x402/verify/$new_invoice_id")
is_paid=$(echo $response | python3 -c 'import sys, json; print(json.load(sys.stdin)["is_paid"])')
status=$(echo $response | python3 -c 'import sys, json; print(json.load(sys.stdin)["status"])')
tx_hash=$(echo $response | python3 -c 'import sys, json; print(json.load(sys.stdin).get("tx_hash", "None"))')

if [ "$is_paid" == "True" ] && [ "$status" == "paid" ]; then
    echo "   ✅ Invoice status: paid"
    echo "   TX Hash: ${tx_hash:0:20}..."
else
    echo "   ❌ Unexpected status: is_paid=$is_paid, status=$status"
    exit 1
fi
echo ""

# Test 7: Access protected endpoint with paid invoice
echo "📍 Test 7: Accessing protected endpoint with paid invoice..."
echo "   GET ${API}/status (with X-Invoice-ID: $new_invoice_id)"
response=$(curl -s -w "\n%{http_code}" "${API}/status" \
  -H "X-Invoice-ID: $new_invoice_id")

http_code=$(echo "$response" | tail -n 1)
body=$(echo "$response" | head -n -1)

if [ "$http_code" == "200" ]; then
    echo "   ✅ Received 200 OK - Access granted!"
    echo "   Response: $(echo $body | python3 -c 'import sys, json; data = json.load(sys.stdin); print(f"{len(data)} status entries")')"
else
    echo "   ❌ Expected 200, got $http_code"
    echo "   Body: $body"
    exit 1
fi
echo ""

# Test 8: Try POST with paid invoice
echo "📍 Test 8: Creating status entry with paid invoice..."
echo "   POST ${API}/status (with X-Invoice-ID: $new_invoice_id)"
response=$(curl -s -w "\n%{http_code}" -X POST "${API}/status" \
  -H "Content-Type: application/json" \
  -H "X-Invoice-ID: $new_invoice_id" \
  -d '{
    "client_name": "Test Client from CLI"
  }')

http_code=$(echo "$response" | tail -n 1)
body=$(echo "$response" | head -n -1)

if [ "$http_code" == "200" ]; then
    echo "   ✅ Status entry created successfully"
    client_name=$(echo $body | python3 -c 'import sys, json; print(json.load(sys.stdin).get("client_name"))')
    echo "   Client Name: $client_name"
else
    echo "   ❌ Expected 200, got $http_code"
    echo "   Body: $body"
    exit 1
fi
echo ""

echo "============================================================"
echo "✅ ALL TESTS PASSED"
echo "============================================================"
echo ""
echo "Summary:"
echo "  ✓ Public endpoints accessible"
echo "  ✓ Protected endpoints return 402 without payment"
echo "  ✓ Invoice creation works"
echo "  ✓ Invoice verification works"
echo "  ✓ Payment marking works"
echo "  ✓ Protected endpoints accessible with paid invoice"
echo ""
