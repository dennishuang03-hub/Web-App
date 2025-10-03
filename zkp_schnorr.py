import json
from Crypto.Random import random
import hashlib

# load fixed ZKP parameters once
params = json.load(open("zkp_params.json"))
p = int(params["p"], 16)
g = int(params["g"], 16)

with open("zkp_params.json","w") as f:
    f.write(f'{{"p":"{hex(p)}","g":"{hex(g)}"}}')
print("wrote zkp_params.json")

def generate_schnorr_keypair():
    """Returns (x, Y) where x is private, Y = g^x mod p."""
    x = random.randint(1, p-2)
    Y = pow(g, x, p)
    return x, Y

def create_schnorr_proof(x: int):
    """
    Prover picks random r, computes R = g^r;
    challenge c = H(R) mod (p−1);
    response s = r + c·x mod (p−1).
    """
    r = random.randint(1, p-2)
    R = pow(g, r, p)
    # Fiat–Shamir challenge
    c = int(hashlib.sha256(str(R).encode()).hexdigest(), 16) % (p-1)
    s = (r + c * x) % (p-1)
    return {"R": R, "s": s, "c": c}

def verify_schnorr_proof(Y: int, proof: dict) -> bool:
    # coerce hex→int if needed
    R = int(proof["R"], 16) if isinstance(proof["R"], str) else proof["R"]
    s = int(proof["s"], 16) if isinstance(proof["s"], str) else proof["s"]
    c = int(proof["c"], 16) if isinstance(proof["c"], str) else proof["c"]

    # -- DEBUG LOGGING --
    print(f"[ZKP verify] g={g}\np={p}\nY={Y}\nR={R}\ns={s}\nc={c}")

    lhs = pow(g, s, p)
    rhs = (R * pow(Y, c, p)) % p

    # -- MORE DEBUGGING --
    print(f"[ZKP verify] g^s mod p = {lhs}")
    print(f"[ZKP verify] R * Y^c mod p = {rhs}")

    return lhs == rhs