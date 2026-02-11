# 🚀 Quick Start Guide - x402 MCP Payment System

This guide will help you get the x402 payment system up and running in 15 minutes.

## ✅ Prerequisites

Before starting, ensure you have:

1. **Wallet with testnet CTC tokens**
   - MetaMask or similar Web3 wallet
   - Connected to Creditcoin Testnet
   - At least 0.1 CTC for gas + testing

2. **Development tools**
   - Access to this server/pod
   - Terminal access

## 📝 Step-by-Step Setup

### Step 1: Deploy the Smart Contract (5 minutes)

1. **Open Remix IDE**
   - Go to https://remix.ethereum.org

2. **Add Creditcoin Testnet to MetaMask**
   - Network Name: `Creditcoin Testnet`
   - RPC URL: `https://rpc.cc3-testnet.creditcoin.network`
   - Chain ID: `102031`
   - Currency: `CTC`
   - Explorer: `https://creditcoin-testnet.blockscout.com`

3. **Deploy Contract**
   - Create new file: `MCPPayment.sol`
   - Copy contract code from `/app/contracts/MCPPayment.sol`
   - Compile with Solidity 0.8.20+
   - Deploy using "Injected Provider"
   - **SAVE THE CONTRACT ADDRESS**

### Step 2: Configure Backend (2 minutes)

Edit `/app/backend/.env`:

```bash
# Replace this line with your deployed contract address
MCP_PAYMENT_CONTRACT_ADDRESS=0xYourActualContractAddressHere

# Other settings (already configured)
PAYMENT_AMOUNT_CTC=0.001
CREDITCOIN_RPC_URL=https://rpc.cc3-testnet.creditcoin.network
CONFIRMATION_BLOCKS=1
```

### Step 3: Start Services (1 minute)

```bash
# Restart backend to load new config
sudo supervisorctl restart backend

# Start the payment indexer
sudo supervisorctl start indexer

# Verify all services are running
sudo supervisorctl status
```

Expected output:
```
backend       RUNNING
frontend      RUNNING
indexer       RUNNING
mongodb       RUNNING
```

### Step 4: Test the System (5 minutes)

#### Test 1: Check backend is responding
```bash
curl http://localhost:8001/api/
```

Should return server info with your contract address.

#### Test 2: Try protected endpoint (should get 402)
```bash
curl http://localhost:8001/api/status
```

Should return 402 with payment invoice.

#### Test 3: Run full test suite
```bash
cd /app/tests
./test_x402_curl.sh
```

Should see all tests pass ✅

### Step 5: Monitor Services (2 minutes)

#### Check Backend Logs
```bash
sudo tail -f /var/log/supervisor/backend.out.log
```

#### Check Indexer Logs
```bash
sudo tail -f /var/log/supervisor/indexer.out.log
```

You should see:
- Backend: HTTP requests being processed
- Indexer: Polling blockchain for events

## 🧪 Making Your First Real Payment

### Option A: Using ethers.js (Node.js)

See `/app/examples/x402_agent.py` (Python version)

Or use this Node.js snippet:

```javascript
const { ethers } = require('ethers');
const axios = require('axios');

async function testPayment() {
  const SERVER = 'http://localhost:8001';
  
  // 1. Try to access protected endpoint
  const response = await axios.get(`${SERVER}/api/status`)
    .catch(err => err.response);
  
  if (response.status === 402) {
    const { x402 } = response.data;
    
    // 2. Make payment
    const provider = new ethers.JsonRpcProvider(x402.rpc_url);
    const wallet = new ethers.Wallet('YOUR_PRIVATE_KEY', provider);
    
    const contract = new ethers.Contract(
      x402.payee_contract,
      ['function pay(bytes32 invoiceId, bytes32 requestFingerprint) payable'],
      wallet
    );
    
    const tx = await contract.pay(
      x402.invoice_id,
      x402.request_fingerprint,
      { value: ethers.parseEther(x402.amount_ctc) }
    );
    
    await tx.wait();
    
    // 3. Wait for indexer (a few seconds)
    await new Promise(r => setTimeout(r, 5000));
    
    // 4. Retry with invoice ID
    const result = await axios.get(`${SERVER}/api/status`, {
      headers: { 'X-Invoice-ID': x402.invoice_id_uuid }
    });
    
    console.log('Success!', result.data);
  }
}
```

### Option B: Using Python (web3.py)

See full example in `/app/examples/x402_agent.py`

## 🔧 Troubleshooting

### Backend not starting?
```bash
# Check error logs
sudo tail -n 100 /var/log/supervisor/backend.err.log

# Common issue: Missing contract address in .env
grep MCP_PAYMENT_CONTRACT_ADDRESS /app/backend/.env
```

### Indexer not detecting payments?
```bash
# Check indexer logs
sudo tail -f /var/log/supervisor/indexer.out.log

# Verify it's connected to blockchain
# Should see: "Connected to Creditcoin. Chain ID: 102031"

# Check if contract address is correct
grep MCP_PAYMENT_CONTRACT_ADDRESS /app/backend/.env
```

### Payment made but not verified?
```bash
# Check invoice status
curl http://localhost:8001/api/x402/verify/YOUR_INVOICE_ID

# Check MongoDB
mongosh test_database --eval "db.invoices.find({status: 'paid'}).pretty()"

# Verify transaction on block explorer
# https://creditcoin-testnet.blockscout.com/tx/YOUR_TX_HASH
```

### Still having issues?

1. Restart all services:
   ```bash
   sudo supervisorctl restart all
   ```

2. Check all logs:
   ```bash
   # Backend
   sudo tail -n 50 /var/log/supervisor/backend.err.log
   
   # Indexer
   sudo tail -n 50 /var/log/supervisor/indexer.err.log
   ```

3. Verify environment variables:
   ```bash
   cat /app/backend/.env
   ```

## 📚 Next Steps

Once everything is working:

1. **Deploy to Production**
   - Use mainnet contract address
   - Update RPC URL to mainnet
   - Increase confirmation blocks (e.g., 3)

2. **Customize Payment Amounts**
   - Edit `PAYMENT_AMOUNT_CTC` in `.env`
   - Different endpoints can have different prices (requires code changes)

3. **Add More Protected Endpoints**
   - Follow the pattern in `/app/backend/server.py`
   - Add payment check to your endpoint

4. **Build Agent Integration**
   - Use `/app/examples/x402_agent.py` as template
   - Implement in your preferred language

5. **Monitor & Analytics**
   - Query MongoDB for payment statistics
   - Add admin dashboard (future enhancement)

## 🎯 Success Checklist

- [ ] Smart contract deployed to Creditcoin Testnet
- [ ] Contract address configured in `.env`
- [ ] Backend service running
- [ ] Indexer service running
- [ ] Test script passes all tests
- [ ] Made a test payment successfully
- [ ] Protected endpoint accessible with paid invoice

## 📞 Support

For issues or questions:
- Check `/app/README.md` for full documentation
- Review `/app/contracts/DEPLOYMENT.md` for contract details
- Examine code comments in source files

---

**🎉 Congratulations! Your x402 payment system is live!**
