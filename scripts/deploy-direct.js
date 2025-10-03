const { ethers } = require("hardhat");

async function main() {
  // Connect directly to Ganache
  const provider = new ethers.JsonRpcProvider("http://127.0.0.1:8545");
  
  // Use the private key from Ganache directly
  const privateKey = "0xcb4137b9330af567cecfc43e8c84a61a598d4cffb3dcb31b931a5ebe1c9d386";
  const wallet = new ethers.Wallet(privateKey, provider);
  
  console.log("Deploying with account:", wallet.address);
  
  const balance = await provider.getBalance(wallet.address);
  console.log("Account balance:", ethers.formatEther(balance), "ETH");
  
  if (parseFloat(ethers.formatEther(balance)) < 0.1) {
    throw new Error("Insufficient balance for deployment");
  }

  // Deploy UserManager
  const UserManager = await ethers.getContractFactory("UserManager", wallet);
  console.log("Deploying UserManager...");
  const userManager = await UserManager.deploy();
  await userManager.waitForDeployment();
  console.log("UserManager deployed to:", await userManager.getAddress());

  // Deploy DataSharing
  const DataSharing = await ethers.getContractFactory("DataSharing", wallet);
  console.log("Deploying DataSharing...");
  const dataSharing = await DataSharing.deploy();
  await dataSharing.waitForDeployment();
  console.log("DataSharing deployed to:", await dataSharing.getAddress());

  // Deploy SearchLog
  const SearchLog = await ethers.getContractFactory("SearchLog", wallet);
  console.log("Deploying SearchLog...");
  const searchLog = await SearchLog.deploy();
  await searchLog.waitForDeployment();
  console.log("SearchLog deployed to:", await searchLog.getAddress());

  const addresses = {
    UserManager: await userManager.getAddress(),
    DataSharing: await dataSharing.getAddress(),
    SearchLog: await searchLog.getAddress(),
    deployer: wallet.address,
    deployerPrivateKey: privateKey
  };

  const fs = require('fs');
  fs.writeFileSync('deployed-addresses.json', JSON.stringify(addresses, null, 2));
  
  console.log("\n=== DEPLOYMENT SUCCESSFUL ===");
  console.log("Update your config.py with:");
  console.log(`USER_MGR_ADDR = "${addresses.UserManager}"`);
  console.log(`DATA_SHARE_ADDR = "${addresses.DataSharing}"`);
  console.log(`SEARCH_LOG_ADDR = "${addresses.SearchLog}"`);
  console.log(`DEPLOYER_PRIVKEY = "${privateKey}"`);
}

main()
  .then(() => process.exit(0))
  .catch((error) => {
    console.error(error);
    process.exit(1);
  });