"""Hash and assemble the exact candidate overlay while preserving earlier releases."""
import hashlib
import json
from pathlib import Path
import runpy
import sys

H=Path(__file__).resolve().parent
def sources():
    names=runpy.run_path(str(H/"wave17_candidate/wave3_hash.py"))["FILES"]
    return {n:next(p for p in (H/"wave17_candidate"/n,H/"wave16_candidate"/n,H/"wave15_candidate"/n,H/"wave14_candidate"/n,H/"wave13_candidate"/n,H/"wave12_candidate"/n,H/"wave11_candidate"/n,H/"wave10_candidate"/n,H/"wave9_candidate"/n,H/"wave5_candidate"/n,H/n) if p.is_file()).read_bytes() for n in names}

def manifest():
    files=sources()
    return dict(code=hashlib.sha256(b"".join(files.values())).hexdigest(),
                files={n:hashlib.sha256(b).hexdigest() for n,b in files.items()})

if __name__=="__main__":
    import re
    stage=Path(sys.argv[1]);checked=json.loads((H/"wave17-tested-build.json").read_bytes())
    assert manifest()==checked["manifest"] and re.fullmatch(r"\d+ passed, 111 subtests passed in [\d.]+s",checked["suite"])
    for n,b in sources().items():(stage/n).write_bytes(b)
    print(checked["manifest"]["code"])
