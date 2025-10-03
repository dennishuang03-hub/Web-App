/* migrations/1_deploy.js */
const UserManager = artifacts.require("UserManager");
const DataSharing = artifacts.require("DataSharing");
const SearchLog   = artifacts.require("SearchLog");

module.exports = async function (deployer) {
  await deployer.deploy(UserManager);
  await deployer.deploy(DataSharing);
  await deployer.deploy(SearchLog);
};
