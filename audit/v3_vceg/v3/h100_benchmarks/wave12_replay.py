"""Replay archived H100 graphs and prospective CPU fixtures as separate cohorts."""
def main():
    import json
    import sys
    from test_wave12_candidate import H, FIXTURES, program, _graph, replay, ExecutableProblemGraph
    sys.path.insert(0,str(H/"wave12_candidate"))
    from wave12_grounding import varied_alignment
    d=H/"outputs/wave6-diagnostics/113117"
    sol={v["key"]:v for v in map(json.loads,(d/"wave11-solvers.jsonl").read_text().splitlines())}
    out=[]
    for src,items in [("Wave 11 H100 graph replay",(3,21)),("Hand-authored stem-literal graph fixtures",sorted(FIXTURES))]:
        for i in items:
            r=json.loads((d/f"{i:02d}.json").read_bytes());stem=r["public_problem"]
            if src.startswith("Wave"):
                a=sol[r["key"]]["pairs"]["target"]
                gs=[ExecutableProblemGraph.from_dict(a[k]) for k in ("primary","independent")]
            else:gs=[_graph(program(e),stem,bool(j)) for j,e in enumerate(FIXTURES[i])]
            v=varied_alignment(*gs,stem)
            res=replay(i,gs) if v["status"]=="UNSAT" else dict(decision="abstain",hint=r["baseline"],reason="varied-input equivalence failed")
            print(r["key"],src[:7],v["status"],res["decision"],res["hint"])
            out.append(dict(cohort=src,item=r["key"],graphs=[g.sha256 for g in gs],before=r["baseline"],after=res["hint"],reason=res["reason"],decision=res["decision"],z3=v,edit_receipt=res.get("edit_receipt")))
    (H/"wave12-cpu-replay.json").write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n")
if __name__=="__main__":main()
