module.exports = {
  networks: {
    ganache: {
      host: "127.0.0.1",
      port: 8545,
      network_id: "*",   //  ← accept whatever Ganache reports
      chain_id: 1337
    }
  },
  compilers: { solc: { version: "0.8.20" } }
};
