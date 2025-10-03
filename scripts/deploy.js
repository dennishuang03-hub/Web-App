const hre = require("hardhat");

async function main() {
  const [deployer] = await hre.ethers.getSigners();
  console.log("Deploying with", deployer.address);

  const UserManager  = await hre.ethers.getContractFactory("UserManager");
  const DataSharing  = await hre.ethers.getContractFactory("DataSharing");
  const SearchLog    = await hre.ethers.getContractFactory("SearchLog");

  const um  = await UserManager.deploy();
  await um.deployed();
  console.log("USER_MGR_ADDR =", um.address);

  const ds  = await DataSharing.deploy();
  await ds.deployed();
  console.log("DATA_SHARE_ADDR =", ds.address);

  const sl  = await SearchLog.deploy();
  await sl.deployed();
  console.log("SEARCH_LOG_ADDR =", sl.address);
}

main().catch((e) => { console.error(e); process.exit(1); });
