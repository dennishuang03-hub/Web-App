from web3 import Web3
w3 = Web3(Web3.HTTPProvider("http://localhost:8545"))

FAUCET_KEY = "0xa7615e9115b0e1667e3252e1da650231b8386ecf1c78ba0b14fdcb2b7d5f8837"
TARGETS    = [w3.eth.accounts[i] for i in range(10)]   # the same 10 test accts

faucet = w3.eth.account.from_key(FAUCET_KEY)
nonce  = w3.eth.get_transaction_count(faucet.address)
for addr in TARGETS:
    if w3.eth.get_balance(addr) < w3.to_wei(1, "ether"):
        tx = {
          "to": addr,
          "value": w3.to_wei(1000, "ether"),
          "gas": 21000,
          "gasPrice": w3.to_wei(1, "gwei"),
          "nonce": nonce
        }
        nonce += 1
        signed = faucet.sign_transaction(tx)
        w3.eth.send_raw_transaction(signed.rawTransaction)
