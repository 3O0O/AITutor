"""Publish the Wave 6 request atomically for consumption by the locked dispatcher."""
import json
from pathlib import Path
import re
import sys
import time
from inventory import P
from wave6_gate import PIN,SUP

code=sys.argv[1]
assert re.fullmatch("[0-9a-f]{64}",code)
rel=P/"src/wave5-releases"/code
assert (rel/"SHA256SUMS").is_file() and (P/"logs/wave6-mtb-hold.json").is_file()
req=P/"logs/wave3-diagnostic-request.json"
old=json.loads(req.read_bytes())
if old.get("wave6"):
    assert old["sha256"]==code
else:
    assert old.get("submitted")=="112980"
    tmp=req.with_suffix(".wave6-tmp")
    tmp.write_text(json.dumps(dict(campaign=4,isolated_wave5=True,wave6=True,sha256=code,predecessor="112980",
                                   pinned=PIN,supplemental=SUP,epoch=time.time())))
    tmp.replace(req)
print(req.read_text())
