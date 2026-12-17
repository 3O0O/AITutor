"""Render scored and committed denominators separately."""
def table(headers, rows):
    return "\n".join("| " + " | ".join(map(str,row)) + " |" for row in [headers,["---"]*len(headers),*rows])

def frac(n,d):
    return f"{n}/{d} ({n/d:.2%})" if d else "0 assessed"

def benchmark_tables(inv):
    metrics=inv["snapshot_metrics"]
    databases=inv["databases"]
    parts=[]
    arms=[("Qwen2.5-7B-Instruct","direct"),("Qwen2.5-Math-7B-Instruct","direct"),("TutorRL-7B","direct"),
          ("Qwen2.5-7B-Instruct","prompt_only"),("Qwen2.5-7B-Instruct","vceg")]
    for model,arm in arms:
        path=f"outputs/mtb/{model}/{arm}/"
        rows=databases.get(path+"generations.sqlite",{}).get("tables",{}).get("results",0)
        parts.append(f"**MathTutorBench {model} / {arm}** · {rows:,}/10,602 generation rows.")
        dual=metrics.get(path+"dual-rm-complete.json")
        if dual:
            parts.append(table(["Family / mask","Rows","Native RM wins","LREC wins"],[
                [k,v["n"],frac(v["native_win"],v["n"]),frac(v["lrec_win"],v["n"])] for k,v in dual.items()]))
        obj=metrics.get(path+"objective-metrics.json")
        if obj:
            parts.append(table(["Objective task","Rows","Score"],[[k,v["committed"],round(v["score"],4)] for k,v in obj.items()]))
    lt=[];edu=[]
    for name,doc in metrics.items():
        if not name.endswith("objective-metrics.json"):continue
        if "/lt/" in name:
            for view in ("gold","unmatched"):
                v=doc[view]
                lt.append(["/".join(name.split("/")[2:4]),view,f"{v['committed']}/{v['assigned']}",
                         " / ".join(f"{v['literal_memory_accuracy'][c]:.4f}" for c in ("IE","MR","HC")),
                         round(v["strict_diagnosis_accuracy"],4),round(v["T2_macro_F1"],4)])
        if "/eduardo/" in name:
            label="TutorRL-7B post" if doc["phase"]=="f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1" else doc["phase"]
            for view in ("all/same","all/transfer"):
                v=doc["strata"][view]
                edu.append([label,view,f"{v['cells']}/494",frac(v["correct"],v["attempts"])])
    parts.append(table(["LongTutor model/arm","View","Scored / assigned","T1 IE / MR / HC","T2 accuracy","T2 macro F1"],lt))
    parts.append(table(["EduardoRL","View","Scored pairs / 494","Correct / draws"],edu))
    parts.append(table(["Live checkpoint","Committed rows or pairs"],[
            [k,v.get("complete_pairs",next(iter(v["tables"].values()),0))] for k,v in databases.items()
            if ("/lt/" in k and k.endswith("generations.sqlite")) or ("/eduardo/" in k and k.endswith(("attempts.sqlite","trajectories.sqlite")))]))
    return "\n\n".join(parts)
