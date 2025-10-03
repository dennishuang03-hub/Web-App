# ipfs.py
import functools, os, ipfshttpclient
_IPFS = os.getenv("IPFS_API", "/dns/ipfs-node-1/tcp/5001/http")

@functools.lru_cache(maxsize=1)
def _client():
    return ipfshttpclient.connect(_IPFS)

def add_encrypted_file(buf: bytes) -> str:
    return _client().add_bytes(buf)

def get_encrypted_file(cid: str) -> bytes:
    return _client().cat(cid)
