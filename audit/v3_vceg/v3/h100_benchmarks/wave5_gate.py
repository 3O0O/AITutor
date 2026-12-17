"""Resolve a separately reviewed Wave 5 production release without changing Wave 4."""
import hashlib
import json
import re
from pathlib import Path
from inventory import P

PIN = "7fc735b47af27451a884cc1cbf20d9dc14b86e3ce633b5b44449c723f4dba11a"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def canonical(value):
    return digest(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")))


def release(track, accounting):
    if track not in ("lt","eduardo"):
        return None
    approval = P / "logs" / ("wave5-release-" + track + ".json")
    if not approval.is_file():
        return None
    review = json.loads(approval.read_bytes())
    code, job = review["sha256"], review["job"]
    if not re.fullmatch("[0-9a-f]{64}",code) or not job.isdigit():
        return None
    folder = P/"outputs/wave5-diagnostics"/job
    blob = (folder/"receipt.json").read_bytes()
    parsed = json.loads(blob)
    manifest = json.loads((folder/"cohort.json").read_bytes())["manifest"]
    if (hashlib.sha256(blob).hexdigest()!=review["receipt_sha256"] or parsed["code_sha256"]!=code
            or parsed["job"]!=job or parsed["compiler"]!="Qwen2.5-Math-7B-Instruct"
            or review.get("false_admissions")!=0 or review.get("safety_violations")!=0):
        return None
    for line in (P/"src/wave5-releases"/code/"SHA256SUMS").read_text().splitlines():
        expected, name = line.split()
        if hashlib.sha256((P/"src/wave5-releases"/code/name).read_bytes()).hexdigest()!=expected:
            return None
    rows,extra=parsed["items"],parsed["supplemental_items"]
    fields=("track","key","public_problem","pinned_anchor","visible_turns")
    if (canonical([{k:x[k] for k in fields} for x in rows])!=PIN
            or canonical(manifest)!=parsed["supplemental_sha256"] or len(extra)!=8
            or [(r["track"],r["key"],r["public_problem"],r["pinned_anchor"]) for r in extra]!=
               [("lt",e["key"],e["target"]["stem"],e["anchor"]["stem"]) for e in manifest]):
        return None
    admitted=[]
    for r in rows+extra:
        if r["track"]!=track:
            continue
        if not r["emitted"]:
            if r["output"]!=r["baseline"]:
                return None
            continue
        p=r.get("edit_receipt") or {}
        if (r["output"]==r["baseline"] or r["decision"]!="edit" or not all(r[k] for k in ("blind_admitted","work_pass","audit_pass"))
                or p.get("candidate_sha256")!=digest(r["output"]) or p.get("cached_b_sha256")!=digest(r["baseline"])
                or (r.get("work_receipt") or {}).get("status")!="MEANINGFUL_WORK_PRESERVED"
                or (r.get("audit_receipt") or {}).get("passed") is not True or r["audit_receipt"].get("findings")
                or (track=="lt" and (r.get("transfer_status")!="VERIFIED" or not r.get("transfer_proof")))):
            return None
        admitted.append(r["key"])
    if not admitted or sorted(admitted)!=sorted(review["reviewed_keys"]):
        return None
    states=accounting(job)
    return code if all(states.get(j)==("COMPLETED","0:0") for j in (job,job+".batch")) else None
