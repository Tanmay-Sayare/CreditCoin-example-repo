// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title MCPPayment
 * @dev Payment contract for x402-based MCP server access using native CTC token
 * @notice This contract accepts ONLY native Creditcoin (CTC) token payments
 * 
 * Deploy to Creditcoin Testnet via Remix:
 * 1. Open Remix IDE (remix.ethereum.org)
 * 2. Create new file: MCPPayment.sol
 * 3. Paste this code
 * 4. Compile with Solidity 0.8.20+
 * 5. Deploy using Injected Provider (MetaMask connected to Creditcoin Testnet)
 * 
 * Creditcoin Testnet Details:
 * - Network Name: Creditcoin Testnet
 * - RPC URL: https://rpc.cc3-testnet.creditcoin.network
 * - Chain ID: 102031
 * - Currency Symbol: CTC
 * - Block Explorer: https://creditcoin-testnet.blockscout.com
 */

contract MCPPayment {
    address public owner;
    
    // Mapping: invoiceId => isPaid
    mapping(bytes32 => bool) public paid;
    
    // Mapping: invoiceId => payment details
    mapping(bytes32 => PaymentDetails) public payments;
    
    struct PaymentDetails {
        address payer;
        uint256 amount;
        uint256 timestamp;
        bytes32 requestFingerprint;
        bool exists;
    }
    
    // Event emitted when payment is made
    event PaymentMade(
        bytes32 indexed invoiceId,
        address indexed payer,
        uint256 amount,
        uint256 timestamp,
        bytes32 requestFingerprint
    );
    
    // Event emitted when funds are withdrawn
    event Withdrawal(
        address indexed to,
        uint256 amount,
        uint256 timestamp
    );
    
    modifier onlyOwner() {
        require(msg.sender == owner, "Only owner can call this function");
        _;
    }
    
    constructor() {
        owner = msg.sender;
    }
    
    /**
     * @dev Pay for an invoice using native CTC token
     * @param invoiceId Unique identifier for the invoice (bytes32)
     * @param requestFingerprint Hash of the request details to prevent replay
     * 
     * Usage from agent (ethers.js example):
     * const tx = await contract.pay(invoiceId, fingerprint, { value: ethers.parseEther("0.001") });
     */
    function pay(bytes32 invoiceId, bytes32 requestFingerprint) external payable {
        require(!paid[invoiceId], "Invoice already paid");
        require(msg.value > 0, "Must send native CTC token amount");
        require(!payments[invoiceId].exists, "Payment already recorded");
        
        // Mark as paid
        paid[invoiceId] = true;
        
        // Store payment details
        payments[invoiceId] = PaymentDetails({
            payer: msg.sender,
            amount: msg.value,
            timestamp: block.timestamp,
            requestFingerprint: requestFingerprint,
            exists: true
        });
        
        // Emit event for indexer to detect
        emit PaymentMade(
            invoiceId,
            msg.sender,
            msg.value,
            block.timestamp,
            requestFingerprint
        );
    }
    
    /**
     * @dev Check if an invoice has been paid
     * @param invoiceId The invoice identifier to check
     * @return bool True if paid, false otherwise
     */
    function isPaid(bytes32 invoiceId) external view returns (bool) {
        return paid[invoiceId];
    }
    
    /**
     * @dev Get payment details for an invoice
     * @param invoiceId The invoice identifier
     * @return PaymentDetails struct with payment information
     */
    function getPaymentDetails(bytes32 invoiceId) external view returns (PaymentDetails memory) {
        require(payments[invoiceId].exists, "Payment does not exist");
        return payments[invoiceId];
    }
    
    /**
     * @dev Withdraw collected native CTC tokens to specified address
     * @param to Address to send the funds to
     * @param amount Amount in wei to withdraw
     * 
     * Only owner can withdraw funds
     */
    function withdraw(address payable to, uint256 amount) external onlyOwner {
        require(to != address(0), "Invalid address");
        require(amount > 0, "Amount must be greater than 0");
        require(amount <= address(this).balance, "Insufficient contract balance");
        
        (bool success, ) = to.call{value: amount}("");
        require(success, "Transfer failed");
        
        emit Withdrawal(to, amount, block.timestamp);
    }
    
    /**
     * @dev Get contract balance
     * @return uint256 Contract balance in wei
     */
    function getBalance() external view returns (uint256) {
        return address(this).balance;
    }
    
    /**
     * @dev Transfer ownership to new address
     * @param newOwner Address of the new owner
     */
    function transferOwnership(address newOwner) external onlyOwner {
        require(newOwner != address(0), "Invalid new owner address");
        owner = newOwner;
    }
    
    /**
     * @dev Fallback function to prevent accidental direct transfers
     * Agents must use the pay() function with invoice details
     */
    receive() external payable {
        revert("Use pay(invoiceId, requestFingerprint) function");
    }
    
    fallback() external payable {
        revert("Use pay(invoiceId, requestFingerprint) function");
    }
}
