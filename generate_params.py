# import json, os
# from crypto import CPABSE, group     # your CP-ABSE engine

# cpabse          = CPABSE()
# gp, pk, mk      = cpabse.setup()     # paper’s Setup()

# def ser(elem):                       # hex-encode any group element
#     return group.serialize(elem).hex()

# blob = {
#     "gp": {"g": ser(gp["g"])},
#     "pk": {
#         "h":         ser(pk["h"]),
#         "egg_alpha": ser(pk["egg_alpha"])
#     }
# }
# with open("bmds_params.json", "w") as f:
#     json.dump(blob, f)
# print("✅  bmds_params.json written")


# from crypto import CPABSE, group
# import json, os, stat

# cp = CPABSE()
# gp, pk, mk = cp.setup()

# def ser(e): return group.serialize(e).hex()

# json.dump({
#     "gp": {"g": ser(gp['g'])},
#     "pk": {"h": ser(pk['h']), "egg_alpha": ser(pk['egg_alpha'])}
# }, open("bmds_params.json","w"))

# os.makedirs("/opt/secret", exist_ok=True)
# mk_path = "/opt/secret/mk.bin"
# with open(mk_path, "wb") as f:
#     f.write(group.serialize(mk))
# os.chmod(mk_path, stat.S_IRUSR)          # 0400, TA container only
# print("✅  GP/PK in bmds_params.json, MK stored privately at", mk_path)

from crypto import CPABSE, group
import json
import os
from datetime import datetime

def serialize_elem(e):
    return group.serialize(e).hex()

# 1. Create GP, PK, MK
cpabse = CPABSE()
gp, pk, mk = cpabse.setup()

# 2. Structure the output JSON
params = {
    "generated_at": datetime.utcnow().isoformat() + "Z",
    "gp": {
        "g": serialize_elem(gp["g"])
    },
    "pk": {
        "h": serialize_elem(pk["h"]),
        "egg_alpha": serialize_elem(pk["egg_alpha"])
    },
    "mk": {
        "beta": serialize_elem(mk["beta"]),
        "g_alpha": serialize_elem(mk["g_alpha"])
    }
}

# 3. Save to JSON file
output_file = "bmds_params.json"
with open(output_file, "w") as f:
    json.dump(params, f, indent=2)

print(f"✅ Generated GP / PK / MK and saved to {output_file}")
