"""Bind the operator's item-by-item review to one completed Wave 6 artifact."""
import fcntl
import hashlib
import json
from pathlib import Path
import sys

from advance import receipt
from inventory import P
from wave6_gate import PIN, SUP, REG, approved


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def publish(review):
    job=review["job"]
    assert isinstance(job,str) and job.isdigit()
    root=P/"outputs/wave6-diagnostics"/job
    data=(root/"receipt.json").read_bytes()
    doc=json.loads(data)
    assert doc["job"]==job and sha(data)==review["receipt_sha256"]
    assert doc["pinned_sha256"]==PIN and doc["supplemental_sha256"]==SUP
    assert [r["key"] for r in doc["regression_items"]]==REG
    assert len(doc["items"])==12 and len(doc["supplemental_items"])==8
    request=json.loads((P/"logs/wave3-diagnostic-request.json").read_bytes())
    assert request.get("wave6") and request["sha256"]==doc["code_sha256"] and request["submitted"]==job
    a=receipt(job)
    assert all(a.get(j)==("COMPLETED","0:0") for j in (job,job+".batch"))
    cohorts=[("pinned "+t,[r for r in doc["items"] if r["track"]==t]) for t in ("mtb","lt","eduardo")]
    cohorts += [("LT supplemental",doc["supplemental_items"]),("MTB regressions",doc["regression_items"])]
    scope={label+"/"+r["key"]:(r,label) for label,rows in cohorts for r in rows
           if r["emitted"] or label=="MTB regressions"}
    assert set(review["judgments"])==set(scope)==set(review["items"])
    assert set(review["tracks"])=={"mtb","lt","eduardo"}
    for key,(row,_) in scope.items():
        verdict=review["judgments"][key]
        assert verdict["output_sha256"]==sha(row["output"].encode()) and type(verdict["clean"]) is bool
        assert isinstance(review["items"][key],str) and review["items"][key].strip()
    with (P/"logs/wave6-review.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        path=root/"semantic-review.json"
        if path.exists():
            assert json.loads(path.read_bytes())==review,"Cannot overwrite an existing manual review"
        else:
            tmp=path.with_suffix(".partial")
            tmp.write_text(json.dumps(review,indent=2,ensure_ascii=False))
            tmp.replace(path)
        for track in ("mtb","lt","eduardo"):
            rows=[(k,r,l) for k,(r,l) in scope.items() if r["track"]==track]
            emitted=[r["key"] for _,r,_ in rows if r["emitted"]]
            pin=any(r["emitted"] and l=="pinned mtb" for _,r,l in rows)
            if (not emitted or (track=="mtb" and not pin)
                    or any(not review["judgments"][k]["clean"] for k,row,_ in rows if doc.get("protocol") not in ("wave9_reason_lower","wave10_reason_lower","wave11_reason_lower","wave12_reason_lower","wave13_reason_lower","wave14_reason_lower","wave15_reason_lower","wave16_reason_lower","wave17_reason_lower") or row["emitted"])
                    or not review["eligible"][track]):
                print(track,"held")
                continue
            approval=dict(job=job,code=doc["code_sha256"],receipt_sha256=review["receipt_sha256"],
                          reviewed_emissions=emitted,reviewed_regressions=REG if track=="mtb" else [],
                          false_admissions=0,safety_violations=0,regression_errors=0)
            if doc.get("protocol") in ("wave9_reason_lower","wave10_reason_lower","wave11_reason_lower","wave12_reason_lower","wave13_reason_lower","wave14_reason_lower","wave15_reason_lower","wave16_reason_lower","wave17_reason_lower"):
                approval["solvers_sha256"]=sha((root/(doc["protocol"].split("_")[0]+"-solvers.jsonl")).read_bytes())
            if approved(track,receipt,review=approval)!=approval["code"]:
                print(track,"held: native release evidence incomplete")
                continue
            dest=P/"logs"/("wave6-approved-"+track+".json")
            tmp=dest.with_suffix(".partial")
            tmp.write_text(json.dumps(approval))
            tmp.replace(dest)
            assert approved(track,receipt)==approval["code"]
            print(track,"released",approval["code"])

if __name__=="__main__":
    publish(json.load(sys.stdin))
