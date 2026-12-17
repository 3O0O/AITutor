"""Authorize only a reviewed Wave 6 receipt for an immutable, isolated release."""
import hashlib
import json
import re
from pathlib import Path
from inventory import P

PIN="7fc735b47af27451a884cc1cbf20d9dc14b86e3ce633b5b44449c723f4dba11a"
SUP="ca87ac378123caadaa494a742ece757ac3e3ec667106a664124eb6332402964e"
REG=["scaffolding_generation/10","scaffolding_generation/12","scaffolding_generation_hard/4","scaffolding_generation_hard/5","scaffolding_generation_hard/7"]

def sha(b):
    return hashlib.sha256(b).hexdigest()

def approved(track,acct,review=None):
    path=P/"logs"/("wave6-approved-"+track+".json")
    if review is None:
        if not path.is_file():return None
        review=json.loads(path.read_bytes())
    job,code=review["job"],review["code"]
    if not job.isdigit() or not re.fullmatch("[0-9a-f]{64}",code) or track not in ("mtb","lt","eduardo"):return None
    blob=(P/"outputs/wave6-diagnostics"/job/"receipt.json").read_bytes()
    r=json.loads(blob)
    if sha(blob)!=review["receipt_sha256"] or r["job"]!=job or r["code_sha256"]!=code:return None
    if r["pinned_sha256"]!=PIN or r["supplemental_sha256"]!=SUP or [x["key"] for x in r["regression_items"]]!=REG:return None
    if review.get("false_admissions")!=0 or review.get("safety_violations")!=0:return None
    records=r["items"]+r["supplemental_items"]+r["regression_items"]
    if len(records)!=25:return None
    emitted=[]
    for x in records:
        if x["track"]!=track:continue
        if not x["emitted"]:
            if x["baseline"]!=x["output"]:return None
            continue
        proof=x.get("edit_receipt") or {}
        if not (x["blind_admitted"] and x["work_pass"] and x["audit_pass"]
                and (x.get("audit_receipt") or {}).get("passed") is True and not x["audit_receipt"].get("findings")
                and (x.get("work_receipt") or {}).get("status")=="MEANINGFUL_WORK_PRESERVED"
                and proof.get("cached_b_sha256")==sha(x["baseline"].encode())
                and proof.get("candidate_sha256")==sha(x["output"].encode())):return None
        if track=="lt" and (not x.get("transfer_proof") or x.get("transfer_status")!="VERIFIED"):return None
        emitted.append(x["key"])
    if not emitted or sorted(emitted)!=sorted(review["reviewed_emissions"]):return None
    if track=="mtb" and not any(x["emitted"] and x["track"]=="mtb" for x in r["items"]):return None
    if track=="mtb" and (review.get("regression_errors")!=0 or sorted(review["reviewed_regressions"])!=sorted(REG)):return None
    if code=="863fe8ab0fe2d32d3b7d9761b6662cd7538e0f2f3354917a7a29880c54ea2656":
        if r.get("compiler")!="Qwen2.5-Math-7B-Instruct":return None
        if track=="mtb" and sum(x["emitted"] is True for x in r["regression_items"])<3:return None
    protocols={"14ff123069062ca358f4fc96bc8db517af8a5839241d74be8bf04bae44a09395":"wave9_reason_lower","fc194e949465a2d1c022b84f42913f0c0dc3b5626ab8d2a768ac2b004a672bc6":"wave10_reason_lower","5178303173eb4c0a4eda31da73818ec8e01eb8035e6ee5690dd705128fbed1ba":"wave11_reason_lower","19e0e692084f18fda9a2616ef13e294cabdbdcb0772293ee460399c84108f987":"wave12_reason_lower","41eff211fa994b2157dd8896634d68457b25e9e761bc984ec1bc87cc61563141":"wave13_reason_lower","69451c05f490933704cae86e2438dd69cc11790e1966aa49e8dfa77c943d2bd0":"wave14_reason_lower","5cda9d642691ce9acdd2e037bf2d9df744d2bad1c6f5af51e5c9ce1881d2891d":"wave15_reason_lower","8d23a12acbd2ec42a90bb6811b845721739256966218fa68f4b133a2cf59d2fc":"wave16_reason_lower","48ee7b955685d9610940c3cd45dd2c8512e729f90389bc7b3b6240454b1c9505":"wave17_reason_lower"}
    if code in protocols or r.get("protocol") in protocols.values():
        if protocols.get(code)!=r.get("protocol"):return None
        if track=="mtb":
            if r.get("protocol")=="wave17_reason_lower":
                mtb=[x for x in records if x["track"]=="mtb"]
                if len(mtb)!=9 or not all(all(any(t["admitted"] for t in x["target_attempts"].get(side,[]))
                                              for side in ("primary","independent")) for x in mtb):return None
            from fractions import Fraction
            file=r["protocol"].split("_",1)[0]+"-solvers.jsonl"
            evidence=(P/"outputs/wave6-diagnostics"/job/file).read_bytes()
            if review.get("solvers_sha256")!=sha(evidence):return None
            observed={row["key"]:row for row in map(json.loads,evidence.splitlines())}
            valid=0
            for item,expected in zip(r["regression_items"],(46000,32,20,18,7)):
                if not item["emitted"]:continue
                source=observed[item["key"]]
                if source["stem_sha256"]!=sha(item["public_problem"].encode()):return None
                pair=source["pairs"]["target"]["alignment"]
                if pair["status"]!="VERIFIED":return None
                for side in ("primary_result","independent_result"):
                    answers=(pair.get(side) or {}).get("answers") or []
                    if len(answers)!=1 or Fraction(str(answers[0]))!=expected:return None
                valid+=1
            if valid<3:return None
    a=acct(job)
    return code if all(a.get(k)==("COMPLETED","0:0") for k in (job,job+".batch")) else None
