import json
import sys
from wave13_report import H,read,evidence,answer,reasons

def inspect():
    _,items,sources=evidence(read(H/"wave13_inventory.json"))
    for i in range(int(sys.argv[1]),int(sys.argv[2])+1):
        if i not in items:continue
        r=items[i];s=sources[i]
        print(i,r["track"],r["key"],"aligned",r["blind_admitted"],"work",r["work_pass"],"audit",r["audit_pass"],"edit",r["emitted"])
        print("PUBLIC",r["public_problem"])
        if r["pinned_anchor"]:print("ANCHOR",r["pinned_anchor"],answer(s,"anchor"))
        print("TARGET",answer(s),"REASON",reasons(r))
        if r["emitted"] or i>=20:
            print("HISTORY",r["visible_turns"])
            print("BEFORE",r["baseline"],"\nAFTER",r["output"])
            if r["emitted"]:
                print("WORK",r.get("work_receipt"),"AUDIT",r.get("audit_receipt"),"TRANSFER",r.get("transfer_proof"))
        else:print("FALLBACK",r["output"])
if __name__=="__main__":inspect()
