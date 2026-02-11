# MCPPayment Contract Deployment Guide

## Creditcoin Testnet Configuration

### Network Details
- **Network Name**: Creditcoin Testnet
- **RPC URL**: `https://rpc.cc3-testnet.creditcoin.network`
- **Chain ID**: `102031`
- **Currency Symbol**: CTC
- **Block Explorer**: https://creditcoin-testnet.blockscout.com

## Deployment Steps via Remix

### 1. Get Testnet CTC Tokens
Before deploying, you need testnet CTC tokens for gas fees:
- Visit Creditcoin Discord or Testnet Faucet
- Request testnet CTC tokens to your wallet address

### 2. Configure MetaMask for Creditcoin Testnet

Add Creditcoin Testnet to MetaMask:
1. Open MetaMask
2. Click network dropdown → "Add Network" → "Add a network manually"
3. Fill in the details:
   - **Network Name**: Creditcoin Testnet
   - **RPC URL**: `https://rpc.cc3-testnet.creditcoin.network`
   - **Chain ID**: `102031`
   - **Currency Symbol**: `CTC`
   - **Block Explorer URL**: `https://creditcoin-testnet.blockscout.com`
4. Save and switch to Creditcoin Testnet

### 3. Deploy Contract via Remix

1. **Open Remix IDE**
   - Go to https://remix.ethereum.org

2. **Create Contract File**
   - In File Explorer, create new file: `MCPPayment.sol`
   - Copy and paste the contract code from `/app/contracts/MCPPayment.sol`

3. **Compile Contract**
   - Go to "Solidity Compiler" tab
   - Select compiler version: `0.8.20` or higher
   - Click "Compile MCPPayment.sol"
   - Ensure no errors

4. **Deploy Contract**
   - Go to "Deploy & Run Transactions" tab
   - Environment: Select **"Injected Provider - MetaMask"**
   - Ensure MetaMask is connected to **Creditcoin Testnet**
   - Contract: Select `MCPPayment`
   - Click **"Deploy"**
   - Confirm transaction in MetaMask
   - Wait for transaction confirmation

5. **Copy Contract Address**
   - After deployment, copy the deployed contract address
   - You'll need this for the backend configuration
   - Example: `0x1234567890abcdef1234567890abcdef12345678`

### 4. Verify Contract on Block Explorer (Optional but Recommended)

1. Go to https://creditcoin-testnet.blockscout.com
2. Search for your contract address
3. Click "Verify & Publish"
4. Fill in:
   - Compiler Version: `v0.8.20+commit.a1b79de6`
   - Optimization: No
   - Paste contract source code
   - Submit for verification

### 5. Configure Backend

After deployment, update `/app/backend/.env`:

```env
# Creditcoin Payment Configuration
CREDITCOIN_NETWORK=testnet
CREDITCOIN_RPC_URL=https://rpc.cc3-testnet.creditcoin.network
CREDITCOIN_CHAIN_ID=102031
MCP_PAYMENT_CONTRACT_ADDRESS=0xYourDeployedContractAddress
PAYMENT_AMOUNT_WEI=1000000000000000  # 0.001 CTC in wei
CONFIRMATION_BLOCKS=1
```

## Contract Functions Reference

### For Agents (Payers)

#### `pay(bytes32 invoiceId, bytes32 requestFingerprint) payable`
Pay for an invoice with native CTC.

**Example (ethers.js v6):**
```javascript
const contract = new ethers.Contract(contractAddress, abi, wallet);
const tx = await contract.pay(invoiceId, fingerprint, { 
    value: ethers.parseEther("0.001") 
});
await tx.wait();
```

#### `isPaid(bytes32 invoiceId) view returns (bool)`
Check if an invoice has been paid.

#### `getPaymentDetails(bytes32 invoiceId) view returns (PaymentDetails)`
Get detailed payment information for an invoice.

### For Contract Owner

#### `withdraw(address payable to, uint256 amount)`
Withdraw collected CTC tokens from the contract.

#### `getBalance() view returns (uint256)`
Get contract's current CTC balance.

#### `transferOwnership(address newOwner)`
Transfer contract ownership to a new address.

## Contract ABI

The ABI will be generated after compilation. Key function signatures:
- `pay(bytes32,bytes32)` - payable
- `isPaid(bytes32)` - view
- `getPaymentDetails(bytes32)` - view
- `withdraw(address,uint256)` - owner only
- `getBalance()` - view

## Testing the Contract

### Test Payment (Remix)
1. In Remix, expand deployed contract
2. Fill in `pay` function:
   - `invoiceId`: `0x1234...` (32 bytes)
   - `requestFingerprint`: `0x5678...` (32 bytes)
   - `value`: `1000000000000000` (0.001 CTC in wei)
3. Click "transact"
4. Check transaction on block explorer
5. Verify `PaymentMade` event was emitted

### Check Payment Status
1. Call `isPaid` with the same `invoiceId`
2. Should return `true`

## Security Considerations

1. **Invoice Uniqueness**: Each invoiceId should be used only once
2. **Request Fingerprint**: Binds payment to specific API request to prevent replay
3. **Amount Validation**: Backend must verify on-chain payment amount matches expected
4. **Confirmation Depth**: Wait for block confirmations before granting access
5. **Owner Key Security**: Keep contract owner private key secure for withdrawals

## Troubleshooting

### "Insufficient funds for gas"
- Ensure you have testnet CTC tokens in your wallet
- Get more from faucet

### "Transaction failed"
- Check invoice hasn't been paid already
- Ensure you're sending correct amount
- Verify you're on Creditcoin Testnet

### "Contract not found"
- Verify contract address is correct
- Ensure you're connected to Creditcoin Testnet
- Check block explorer to confirm deployment

## Next Steps

After successful deployment:
1. Copy contract address
2. Update backend `.env` file
3. Start the indexer service to watch for payments
4. Test the full x402 flow
