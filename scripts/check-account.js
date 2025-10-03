const { ethers } = require("hardhat");

async function main() {
  const [deployer] = await ethers.getSigners();
  
  console.log("Network:", await deployer.provider.getNetwork());
  console.log("Deployer address:", deployer.address);
  
  const balance = await deployer.provider.getBalance(deployer.address);
  console.log("Balance:", ethers.formatEther(balance), "ETH");
  
  // Check if this matches your Ganache accounts
  console.log("\nExpected first Ganache account: 0x053F6EC119479758e758113e65D1B64f246907C7");
  console.log("Current deployer account:      ", deployer.address);
  console.log("Addresses match:", deployer.address.toLowerCase() === "0x053F6EC119479758e758113e65D1B64f246907C7".toLowerCase());
}

main()
  .then(() => process.exit(0))
  .catch((error) => {
    console.error(error);
    process.exit(1);
  });