# x402 MCP Payment Server MVP

A Model Context Protocol (MCP) server that requires payment in Creditcoin native token (CTC) before granting access to protected endpoints, following the x402 (HTTP 402 Payment Required) standard.

## 🎯 What is This?

This MVP implements a payment-gated API system where:
- **Agents** must pay in Creditcoin (CTC) tokens to access protected MCP resources
- Payments are made **on-chain** via a smart contract on Creditcoin Testnet
- The server automatically detects payments via a blockchain **indexer**
- Once payment is verified, agents can access protected endpoints

## 📋 Architecture

```
┌─────────┐          ┌─────────────┐          ┌──────────────────┐
│  Agent  │──402────▶│ MCP Server  │          │ MCPPayment.sol   │
│         │          │ (FastAPI)   │          │ (Creditcoin)     │
└────┬────┘          └──────┬──────┘          └────────┬─────────┘
     │                      │                          │
     │  1. Request /api/status                         │
     │ ─────────────────────▶                          │
     │                      │                          │
     │  2. 402 + Invoice    │                          │
     │ ◀─────────────────────                          │
     │                      │                          │
     │  3. Pay on-chain     │                          │
     │ ─────────────────────────────────────────────────▶
     │                      │                          │
     │                      │  4. Indexer detects      │
     │                      │     PaymentMade event    │
     │                      │ ◀────────────────────────┤
     │                      │                          │
     │                      │  5. Mark invoice paid    │
     │                      │     in MongoDB           │
     │                      │                          │
     │  6. Retry with       │                          │
     │     X-Invoice-ID     │                          │
     │ ─────────────────────▶                          │
     │                      │                          │
     │  7. 200 + Data       │                          │
     │ ◀─────────────────────                          │
```

## 🚀 Quick Start

### Step 1: Deploy Smart Contract

1. Follow instructions in `/app/contracts/DEPLOYMENT.md` to deploy the `MCPPayment.sol` contract to Creditcoin Testnet
2. Copy the deployed contract address

### Step 2: Configure Backend

Edit `/app/backend/.env`:

```env
# Replace with your deployed contract address
MCP_PAYMENT_CONTRACT_ADDRESS=0xYourDeployedContractAddress

# Payment amount (0.001 CTC per request)
PAYMENT_AMOUNT_CTC=0.001
```

### Step 3: Start Services

```bash
# Restart backend to load new config
sudo supervisorctl restart backend

# Start the payment indexer
sudo supervisorctl start indexer

# Check status
sudo supervisorctl status
```

### Step 4: Test the Flow

See the **Testing** section in the documentation.

## 📁 Project Structure

```
/app/
├── contracts/
│   ├── MCPPayment.sol           # Smart contract (deploy via Remix)
│   └── DEPLOYMENT.md            # Deployment instructions
├── backend/
│   ├── server.py                # Main FastAPI server with x402 routes
│   ├── payment_models.py        # Invoice and payment data models
│   ├── x402_middleware.py       # x402 payment logic
│   └── .env                     # Configuration
├── indexer/
│   └── payment_indexer.py       # Blockchain event indexer
└── README.md                     # This file
```

## 🔌 Key API Endpoints

### Public Endpoints

- `GET /api/` - Server info
- `POST /api/x402/invoice` - Create payment invoice
- `GET /api/x402/verify/{invoice_id}` - Check payment status

### Protected Endpoints (Payment Required)

- `POST /api/status` - Create status entry (requires X-Invoice-ID header)
- `GET /api/status` - Get all status entries (requires X-Invoice-ID header)

## 📚 Full Documentation

For complete documentation including:
- Detailed API reference
- Agent implementation examples (ethers.js, web3.py)
- Testing procedures
- Monitoring and debugging
- Configuration reference

See: `/app/contracts/DEPLOYMENT.md` and inline code documentation

## 🛡️ Security

- Invoice uniqueness with SHA256 hashing
- Request fingerprinting to prevent replay attacks
- 30-minute invoice expiration
- Configurable confirmation depth
- Amount verification on-chain

---

**Built for Creditcoin x402 Payment MVP**
