"""Bind manually supplied item assessments to both strings in saved receipts."""
import json
import sys
from wave17_report import H,read,sha,evidence

def main():
    folder,items,_=evidence(read(H/"wave17_inventory.json"))
    out=folder/"wave17-forensic-review.json"
    doc=read(out) if out.exists() else {"assessments":{}}
    for key,note in json.load(sys.stdin).items():
        r=items[int(key)]
        doc["assessments"][key]=dict(note,before_sha256=sha(r["baseline"].encode()),output_sha256=sha(r["output"].encode()))
    tmp=out.with_suffix(".partial")
    tmp.write_text(json.dumps(doc,indent=2,ensure_ascii=False)+"\n");tmp.replace(out)
if __name__=="__main__":main()
