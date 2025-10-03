from charm.toolbox.pairinggroup import PairingGroup, ZR, G1, pair
from Crypto.Cipher import AES
from Crypto.Hash import SHA256
import base64

# Initialize a Type‑A pairing group (MNT224). In production you may want BN254 or BLS12‑381.
group = PairingGroup('SS512')

def int_to_bytes(element):
    """Serialize a group element deterministically for hashing / KDF."""
    return bytes(group.serialize(element))


class CPABSE:
    """Minimal, self‑contained CP‑ABSE toy implementation for BMDS prototype."""

    def __init__(self):
        # Global (gp), public (pk) and master (mk) parameters will be filled by setup()
        self.gp: dict | None = None
        self.pk: dict | None = None
        self.mk: dict | None = None

    # ---------------------------------------------------------------------
    # 1) Setup  – run once by the System Admin / Trusted Authority (TA)
    # ---------------------------------------------------------------------
    def setup(self):
        g = group.random(G1)
        alpha = group.random(ZR)
        beta = group.random(ZR)
        h = g ** beta

        self.gp = {"g": g}
        self.pk = {"h": h, "egg_alpha": pair(g, g) ** alpha}
        self.mk = {"beta": beta, "g_alpha": g ** alpha}
        return self.gp, self.pk, self.mk

    # ---------------------------------------------------------------------
    # 2) KeyGen  – run by the TA for each user, given her attribute list
    # ---------------------------------------------------------------------
    def keygen(self, attrs: list[str], gid: str):
        assert self.gp and self.mk, "Run setup() first."
        inv_beta = self.mk["beta"] ** -1  # β⁻¹ for delegation‑style derivation

        d = self.mk["g_alpha"] * inv_beta               # core secret component
        dk = {
            a: self.gp["g"] ** (group.hash(a, ZR) * inv_beta) for a in attrs
        }
        return {"gid": gid, "d": d, "dk": dk, "attrs": attrs}

    # ---------------------------------------------------------------------
    # 3) Encrypt – Patient encrypts an EMR under an access policy (string)
    # ---------------------------------------------------------------------
    def encrypt(self, pk: dict, msg_bytes: bytes, keyword: str):
        s = group.random(ZR)
        c0 = pk["egg_alpha"] ** s                # header element
        aes_key = SHA256.new(int_to_bytes(c0)).digest()[:16]  # 128‑bit key

        cipher = AES.new(aes_key, AES.MODE_GCM)
        ct, tag = cipher.encrypt_and_digest(msg_bytes)
        aes_blob = cipher.nonce + tag + ct           # store as nonce|tag|ct

        iw_hash = SHA256.new(keyword.encode()).hexdigest()  # single‑keyword idx
        c1 = pk["h"] ** s

        return {
            "iw_hash": iw_hash,
            "keywords": keyword,
            "c0": c0,
            "c1": c1,
            "cipher_aes": base64.b64encode(aes_blob).decode(),
        }

    # ---------------------------------------------------------------------
    # 4) Trapdoor – Doctor produces a search token for a keyword (plus ZK later)
    # ---------------------------------------------------------------------
    def trapdoor(self, sk: dict, keyword: str):
        t = group.random(ZR)
        Tw = sk["d"] ** t
        return {
            "Tw": Tw,
            "t": t,  # may stay client‑side only
            "kw_hash": SHA256.new(keyword.encode()).hexdigest(),
        }

    # ---------------------------------------------------------------------
    # 5) Search – Hospital Server checks token against an index entry
    # ---------------------------------------------------------------------
    def search(self, index_entry: dict, Tw: dict) -> bool:
        # Now, simply compares keyword hashes
        return index_entry["iw_hash"] == Tw["kw_hash"]




    # ---------------------------------------------------------------------
    # 6) Decrypt – Doctor recovers plaintext once authorised
    # ---------------------------------------------------------------------
    def decrypt(self, sk: dict, ct_dict: dict) -> bytes:
        c0 = ct_dict["c0"]
        aes_key = SHA256.new(int_to_bytes(c0)).digest()[:16]
        blob = base64.b64decode(ct_dict["cipher_aes"])
        nonce, tag, ciphertext = blob[:16], blob[16:32], blob[32:]

        cipher = AES.new(aes_key, AES.MODE_GCM, nonce=nonce)
        plaintext = cipher.decrypt_and_verify(ciphertext, tag)
        return plaintext


    def encrypt_multi(self, pk: dict, msg_bytes: bytes, keywords: list[str]):
        """
        Encrypt msg_bytes under the same CP-ABE policy, but index under ALL keywords in 'keywords'.
        """
        # 1) pick s, derive c0, aes_key exactly as before
        s = group.random(ZR)
        c0 = pk["egg_alpha"] ** s
        aes_key = SHA256.new(int_to_bytes(c0)).digest()[:16]

        cipher = AES.new(aes_key, AES.MODE_GCM)
        ct, tag = cipher.encrypt_and_digest(msg_bytes)
        aes_blob = cipher.nonce + tag + ct

        # 2) for each keyword, compute its SHA256 hash
        iw_hashes = []
        for w in keywords:
            h = SHA256.new(w.encode()).hexdigest()
            iw_hashes.append(h)

        # 3) c1 is still the same for all keywords
        c1 = pk["h"] ** s

        return {
            "iw_hashes": iw_hashes,             # e.g. ["a1b2c3...", "d4e5f6...", ...]
            "keywords": ",".join(keywords),     # optional: store the raw list for auditing
            "c0": c0,
            "c1": c1,
            "cipher_aes": base64.b64encode(aes_blob).decode(),
        }