"""Bind the 25 manual judgments to the actual numbered receipt bytes before publication."""
from collections import Counter
import json
from wave10_report import H,read,sha,evidence,group

def main():
    inv=read(H/"wave10_inventory.json")
    folder,items,_=evidence(inv)
    job=inv["diagnostic"]["submitted"]
    statuses={r[0]:(r[2],r[3]) for line in inv["accounting"].splitlines() if (r:=line.split("|"))}
    assert all(statuses[k]==("COMPLETED","0:0") for k in (job,job+".batch"))
    assert len(items)==25 and (folder/"receipt.json").is_file()
    notes=read(folder/"wave10-forensic-review.json")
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
            model="Qwen2.5-Math-7B-Instruct" if c["wire"]=="primary" and is_spec else "Qwen2.5-7B-Instruct"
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
    (folder/"wave10-publication.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
if __name__=="__main__":main()
