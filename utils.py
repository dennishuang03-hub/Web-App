import hashlib
import json, os
from datetime import datetime
from charm.toolbox.pairinggroup import PairingGroup, ZR
from crypto import CPABSE, group         
import hashlib, json

PARAM_FILE = "bmds_params.json"

def check_policy(policy: str, sk_attrs: list[str]) -> bool:
    required = [p.strip() for p in policy.split("AND")]
    return all(req in sk_attrs for req in required)

def load_gp_pk(param_file: str = PARAM_FILE):
    """
    Return (gp, pk) – quick helper for front-end encryption.
    Does NOT expose the master key.
    """
    if not os.path.exists(param_file):
        raise RuntimeError("Parameter file not found: run generate_params.py")

    obj = json.load(open(param_file))
    gp = {"g": group.deserialize(bytes.fromhex(obj["gp"]["g"]))}
    pk = {
        "h":         group.deserialize(bytes.fromhex(obj["pk"]["h"])),
        "egg_alpha": group.deserialize(bytes.fromhex(obj["pk"]["egg_alpha"]))
    }
    return gp, pk

def _deserialize(hex_str: str):
    return group.deserialize(bytes.fromhex(hex_str))

def load_params(param_file: str = PARAM_FILE):
    """
    Return (gp, pk, mk) – **includes** the master key.
    Use ONLY inside the Trusted-Authority service.
    """
    if not os.path.exists(param_file):
        raise RuntimeError("Parameter file not found – run generate_params.py")

    obj = json.load(open(param_file))
    gp = {"g": _deserialize(obj["gp"]["g"])}
    pk = {
        "h":         _deserialize(obj["pk"]["h"]),
        "egg_alpha": _deserialize(obj["pk"]["egg_alpha"])
    }
    mk = {
        "beta":    _deserialize(obj["mk"]["beta"]),
        "g_alpha": _deserialize(obj["mk"]["g_alpha"])
    }
    return gp, pk, mk

def mint_sk(user_id: int, attributes: list[str]) -> str:
    """
    Generate a Secret Key for `user_id` bound to `attributes`
    and return it as a compact JSON string suitable for LONGTEXT.
    """
    gp, pk, mk = load_params()
    cp = CPABSE()
    cp.gp, cp.pk, cp.mk = gp, pk, mk

    sk = cp.keygen(attributes, str(user_id))  # ← returns Charm elements

    sk_json = json.dumps({
        "gid":   sk["gid"],
        "attrs": sk["attrs"],
        "d":     group.serialize(sk["d"]).hex(),
        "dk":    {a: group.serialize(e).hex() for a, e in sk["dk"].items()}
    }, separators=(",", ":"))

    return sk_json