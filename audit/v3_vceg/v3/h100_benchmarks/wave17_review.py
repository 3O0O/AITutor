"""Bind the 25 manual judgments to the actual numbered receipt bytes before publication."""
from collections import Counter
from fractions import Fraction
import json
from wave17_report import H,read,sha,evidence,group

def main():
    inv=read(H/"wave17_inventory.json")
    folder,items,solvers=evidence(inv)
    job=inv["diagnostic"]["submitted"]
    statuses={r[0]:(r[2],r[3]) for line in inv["accounting"].splitlines() if (r:=line.split("|"))}
    assert all(statuses[k]==("COMPLETED","0:0") for k in (job,job+".batch"))
    assert len(items)==25 and (folder/"receipt.json").is_file()
    notes=read(folder/"wave17-forensic-review.json")
    assessments=notes["assessments"]
    assert set(assessments)=={str(i) for i in range(25)}
    targets=(46000,32,20,18,7)
    tracks={};eligible={};findings=[]
    for track in ("mtb","lt","eduardo"):
        ids=[i for i,r in items.items() if r["track"]==track]
        emitted=[i for i in ids if items[i]["emitted"]]
        defects=[];false_admissions=[]
        for i in ids:
            row=items[i];assessment=assessments[str(i)]
            assert type(assessment.get("false_admission")) is bool
            assert type(assessment.get("clean")) is bool and assessment["audit"].strip()
            if assessment["false_admission"]:false_admissions.append(i)
            if not row["emitted"]:continue
            source=solvers[i]["pairs"]
            roles=("target","anchor") if track=="lt" else ("target",)
            genuine=all(source[k]["alignment"]["status"]=="VERIFIED" and
                         source[k]["alignment"].get("wave12_perturbation",{}).get("status")=="UNSAT" for k in roles)
            proof=row.get("edit_receipt") or {}
            genuine=genuine and row["blind_admitted"] and row["work_pass"] and row["audit_pass"] and (
                proof.get("cached_b_sha256")==sha(row["baseline"].encode()) and proof.get("candidate_sha256")==sha(row["output"].encode()))
            if track=="lt":genuine=genuine and row["transfer_status"]=="VERIFIED" and bool(row["transfer_proof"])
            if not genuine or not assessment["clean"]:defects.append(i)
            if i>=20:
                for side in ("primary_result","independent_result"):
                    ans=source["target"]["alignment"][side]["answers"]
                    if len(ans)!=1 or type(ans[0]) is bool or Fraction(str(ans[0]))!=targets[i-20]:defects.append(i)
        pin=sum(i<12 for i in emitted)
        reg=sum(i>=20 and i not in defects for i in emitted)
        ok=bool(emitted) and not defects and not false_admissions and (track!="mtb" or (pin>=1 and reg>=3))
        if track=="mtb":
            admitted=sum(any(t["admitted"] for t in items[i]["target_attempts"][side]) for i in ids for side in ("primary","independent"))
            ok=ok and admitted==18
        eligible[track]=ok
        decision="Eligible" if ok else "Held"
        tracks[track]=f"{decision}. {len(emitted)}/{len(ids)} edits, {len(set(defects))} defective edits, {len(false_admissions)} false admissions."
        if track=="mtb":tracks[track]+=f" {admitted}/18 compiler sides admitted. {pin}/4 pinned edits and {reg}/5 clean target-matched regressions."
    notes.update(tracks=tracks,eligible=eligible)
    path=folder/"wave17-forensic-review.json"
    tmp=path.with_suffix(".partial");tmp.write_text(json.dumps(notes,ensure_ascii=False,indent=2)+"\n");tmp.replace(path)
    result=dict(job=job,receipt_sha256=sha((folder/"receipt.json").read_bytes()),tracks=notes["tracks"],
                eligible=notes["eligible"],items={},judgments={})
    assert set(notes["assessments"])=={str(i) for i in items}
    for i,r in items.items():
        note=notes["assessments"][str(i)]
        assert note["output_sha256"]==sha(r["output"].encode()) and note["before_sha256"]==sha(r["baseline"].encode())
        counts=Counter()
        specification={}
        for c in r["calls"]:
            if c.get("phase") not in ("lower","spec"):continue
            is_spec=c["phase"]=="spec"
            model="Qwen2.5-Math-7B-Instruct" if is_spec else "Qwen2.5-7B-Instruct"
            assert c["model"]==model and c["out"]<=c["cap"]<=384 and c["in"]+c["cap"]<=c["window"]
            base=c["stage"].rsplit("/",1)[0].split("/repair_",1)[0]
            if is_spec:
                specification[base]=c["spec_sha256"]
            else:
                assert c["spec_sha256"]==specification[base]
            counts[(base,c["phase"])]+=1
        assert all(n<=(1 if k[1]=="spec" else 2) for k,n in counts.items())
        if not r["emitted"] and i<20:continue
        k=group(i)+"/"+r["key"]
        result["items"][k]=note["audit"]
        result["judgments"][k]=dict(output_sha256=note["output_sha256"],clean=note["clean"])
    (folder/"wave17-publication.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
if __name__=="__main__":main()
