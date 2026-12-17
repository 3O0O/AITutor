"""Print exact text and the compact evidence needed for each human item assessment."""
import sys
from wave17_report import H, read, evidence, answer
folder, rows, solvers = evidence(read(H/"wave17_inventory.json"))
for index in map(int,sys.argv[1:]):
    if index not in rows:
        continue
    row=rows[index]
    print(index,row["key"],"public:",row["public_problem"])
    if row["pinned_anchor"]:
        print("anchor:",row["pinned_anchor"])
    for role,packet in solvers[index]["pairs"].items():
        alignment=packet["alignment"]
        print(role,answer(solvers[index],role),alignment["status"],
              (alignment.get("wave12_perturbation") or {}).get("status"),
              [(e.get("field"),e.get("reason")) for e in alignment.get("conflicts",[])])
        if alignment["status"]=="VERIFIED":
            for side in ("primary","independent"):
                g=packet[side]
                print("  ",side,g["objective"],[x["expression"] for x in g["constraints"]],
                      [(v["name"],v["domain"],v.get("lower"),v.get("upper")) for v in g["symbols"]],
                      [x["expression"] for x in g["requested_slots"]])
    print("errors",list(dict.fromkeys(c["wire_error"] for c in row["calls"] if c.get("wire_error"))),
          "fallbacks",[c["stage"] for c in row["calls"] if c.get("soft_repair_fallback")])
    print("decision",row["decision"],row["reason"],row["candidate_reason"],row["transfer_reason"])
    print("before:",row["baseline"])
    if row["emitted"]:
        print("history:",row["visible_turns"],"after:",row["output"])
        print("guards",row["work_pass"],row["audit_pass"],row["transfer_status"])
    else:
        assert row["baseline"].encode()==row["output"].encode()
        print("after: byte-identical")
