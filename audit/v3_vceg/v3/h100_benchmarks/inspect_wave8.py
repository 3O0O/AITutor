"""Print the source, evidence, verifiers and visible text for a chosen item range."""
import json
from pathlib import Path
import sys

h=Path(__file__).resolve().parent
req=json.loads((h/"wave8_inventory.json").read_bytes())["diagnostic"]
root=h/"outputs/wave6-diagnostics"/req["submitted"]
solvers=[json.loads(v) for v in (root/"wave8-solvers.jsonl").read_text().splitlines()] if (root/"wave8-solvers.jsonl").exists() else []
for i in range(int(sys.argv[1]),int(sys.argv[2])+1):
    path=root/f"{i:02d}.json"
    if not path.exists():continue
    item=json.loads(path.read_bytes())
    print(i,item["track"],item["key"],"admitted",item["blind_admitted"],"work",item["work_pass"],"audit",item["audit_pass"],"edit",item["emitted"])
    print("PUBLIC",item["public_problem"])
    if item["pinned_anchor"]:print("ANCHOR",item["pinned_anchor"])
    for tag,results in solvers[i]["pairs"].items():
        align=results["alignment"]
        print(tag,align["status"],[(align.get(s+"_result") or {}).get("answers") for s in ("primary","independent")])
        for s,trials in results["compilation_attempts"].items():
            print(s,[t.get("diagnostic","accepted") for t in trials])
    if item["emitted"] or i>=20:
        print("HISTORY",item["visible_turns"])
        print("BEFORE",item["baseline"]);print("AFTER",item["output"])
        print("PROOF",item["transfer_status"],item["work_receipt"],item["audit_receipt"])
    print("REASON",item["reason"],item["candidate_reason"],item.get("transfer_reason"),item["policy_status"])
