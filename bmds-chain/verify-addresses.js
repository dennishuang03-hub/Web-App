const Web3 = require('web3');

// Connect to your Ganache instance
const web3 = new Web3('http://127.0.0.1:8545');

async function verifyAddresses() {
    try {
        console.log('Connecting to Ganache...');
        
        // Get all accounts
        const accounts = await web3.eth.getAccounts();
        console.log('\nAvailable accounts with proper checksums:');
        
        for (let i = 0; i < accounts.length; i++) {
            const balance = await web3.eth.getBalance(accounts[i]);
            const balanceETH = web3.utils.fromWei(balance, 'ether');
            console.log(`Account (${i}): ${accounts[i]} - Balance: ${balanceETH} ETH`);
        }
        
        // Check network ID
        const networkId = await web3.eth.net.getId();
        console.log(`\nNetwork ID: ${networkId}`);
        
        // Verify specific addresses from your Ganache
        const addressesToCheck = [
            "0xe70A2B0E162260adDAf091cE6a17AEb79F0932Ce",
            "0xb696e91f1Dbf7B47F55F9C2B8ca671115b28b2d"
        ];
        
        console.log('\nChecking specific addresses:');
        for (const addr of addressesToCheck) {
            try {
                const checksummed = web3.utils.toChecksumAddress(addr);
                const balance = await web3.eth.getBalance(checksummed);
                const balanceETH = web3.utils.fromWei(balance, 'ether');
                console.log(`${addr} -> ${checksummed} - Balance: ${balanceETH} ETH`);
            } catch (error) {
                console.log(`${addr} -> Invalid address`);
            }
        }
        
    } catch (error) {
        console.error('Error connecting to Ganache:', error.message);
        console.log('\nMake sure Ganache is running on http://127.0.0.1:8545');
    }
}

verifyAddresses();