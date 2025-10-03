# config.py
SECRET_KEY      = "controlrate"
ZKP_VK_PATH     = "groth16_vk.json"

# ----  MySQL (XAMPP) ---------------------------------------------
# Inside Docker use host.docker.internal (Win/macOS) or 172.17.0.1 (Linux).
MYSQL_HOST      = "host.docker.internal"   # ← changed from "localhost"
MYSQL_USER      = "root"
MYSQL_PASSWORD  = ""                       # set if you have one
MYSQL_DB        = "bmds"

GANACHE_RPC_URL   = "http://ganache:8545"     # matches docker-compose
CHAIN_ID          = 1337                     # your ganache --chainId
USER_MGR_ADDR   = "0x59d3631c86BbE35EF041872d502F218A39FBa150"
DATA_SHARE_ADDR = "0x0290FB167208Af455bB137780163b7B7a9a10C16"
SEARCH_LOG_ADDR = "0x9b1f7F645351AF3631a656421eD2e40f2802E6c0"
DEPLOYER_PRIVKEY = "0x4f3edf983ac636a65a842ce7c78d9aa706d3b113bce9c46f30d7d21715b23b1d"
