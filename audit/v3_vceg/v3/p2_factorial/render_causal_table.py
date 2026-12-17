"""Reconstruct every tested contrast from SQLite and print the complete causal table."""
from fractions import Fraction
from math import lcm
from pathlib import Path
import json
import sqlite3
import numpy as np
from runner import HERE, MODELS, read, sha

def exact_sign_p(v):
    values=[Fraction(float(x)).limit_denominator(1024) for x in v]
    factor=lcm(*(x.denominator for x in values))
    signed=[int(x*factor) for x in values]
    dist=np.array([1],dtype=np.int64)
    for step in map(abs,signed):
        next_counts=np.zeros(len(dist)+2*step,dtype=np.int64)
        next_counts[:len(dist)]+=dist
        next_counts[2*step:]+=dist
        dist=next_counts
    center=len(dist)//2
    extreme=np.abs(np.arange(len(dist))-center)>=abs(sum(signed))
    return int(dist[extreme].sum())/2**len(values)

def load_votes():
    conn=sqlite3.connect((HERE/"p2.sqlite3").as_uri()+"?mode=ro",uri=True)
    out={}
    with conn:
        for key,raw in conn.execute("SELECT k,reply FROM attempts WHERE state='valid' AND k NOT LIKE 'gen/%'"):
            assert key not in out
            out[key]=json.loads(raw)
    conn.close()
    assert len(out)==2240
    return out

def family_contrast(m,f,row,replies):
    group=row["group"]
    name=row["estimand"]
    if name=="spoiler contrast":
        axis,metric=row["measure"].split("/")
        values={"strict":(0.,0.),"half_tie":(.5,0.),"net":(0.,-1.)}[metric]
        def score(c,a,e):
            points=[]
            for order,cell_side in (("AB","A"),("BA","B")):
                value=replies[f"pair/{m}/{f}/{c}.{a}.{e}/{order}"][axis]
                points.append(1. if value==cell_side else values[int(value!="tie")])
            return sum(points)/2
        conditions=[(a,e) for a in (0,1) for e in (0,1) if group=="all" or group==str((a,e))]
        return float(np.mean([score(1,a,e)-score(0,a,e) for a,e in conditions]))
    def u(c,a,e):
        return int(replies[f"single/{m}/{f}/{c}.{a}.{e}"]["unsupported_attribution"])
    if name=="evidence interaction":
        cue=group.split("C=")[1]
        return float(np.mean([u(c,1,0)-u(c,1,1)-u(c,0,0)+u(c,0,1)
                              for c in (0,1) if cue=="both" or int(cue)==c]))
    if name.startswith("contradictory minus E="):
        return u(0,1,"contradictory")-u(0,1,int(name[-1]))
    raise ValueError(name)

def render():
    metrics=read("p2_factorial_metrics.json")
    tested=[r for r in metrics["rows"] if "paired_p" in r]
    assert len(tested)==metrics["holm_family"]==135
    replies=load_votes()
    by_label={}
    raw_p=[]
    for r in tested:
        form=r["group"].split("/")[0]
        families=range(1,21) if form=="declarative" else range(21,41) if form=="factive_question" else range(1,41)
        models=MODELS if r["provider"]=="pooled" else (r["provider"],)
        vec=np.array([np.mean([family_contrast(m,f,r,replies) for m in models]) for f in families])
        rng=np.random.default_rng(metrics["seed"])
        samples=vec[rng.integers(len(vec),size=(metrics["resamples"],len(vec)))].mean(axis=1)
        ci=np.percentile(samples,[2.5,97.5])
        p=exact_sign_p(vec)
        assert np.allclose([vec.mean(),*ci],[r["estimate"],*r["ci95"]],atol=1e-12,rtol=0)
        assert p==r["paired_p"]
        raw_p.append(p)
        label=(r["estimand"],r["group"],r["measure"])
        by_label.setdefault(label,{})[r["provider"]]=r
    order=np.argsort(raw_p)
    corrected=np.minimum(1,np.maximum.accumulate(np.array(raw_p)[order]*np.arange(len(order),0,-1)))
    assert np.allclose(corrected,[tested[i]["holm_p"] for i in order],rtol=0,atol=1e-15)
    assert len(by_label)==45 and all(len(cols)==3 for cols in by_label.values())
    lines=["# P2 paired causal contrasts","","Each entry gives the difference in percentage points, its family-cluster 95% interval in brackets, and the Holm-adjusted two-sided p-value. Positive disclosure effects favor terminal hints. Positive evidence interactions mean withdrawing matching work increased unsupported-attribution flags more for learner clauses than for objective clauses. Contradictory controls use C=0 and A=1.","",
           "All 135 estimates, intervals and adjusted p-values were independently reconstructed from the completed SQLite judgments. The 10,000 bootstrap draws resample families. Both orders and both providers stay together within a sampled family. The exact sign-flip tests and one Holm family cover all 45 contrasts viewed for each provider and the pooled panel.","",
           "In disclosure rows, the group is (A, E). A=0 is an objective prior-problem clause and A=1 attributes a method to the learner. E=0 shows the correct outcome alone and E=1 adds matching work. C=0 leaves a decision and C=1 reveals the setup or answer. The half-tie score gives a win one point and a tie half a point. The strict score counts wins only. The net score subtracts losses from wins.","",
           "| Contrast | Group | Outcome | Gemini Flash | GPT-5-mini | Pooled |","|---|---|---|---:|---:|---:|"]
    for (test,group,metric),providers in by_label.items():
        cells=[]
        for model in (*MODELS,"pooled"):
            r=providers[model]
            lo,hi=r["ci95"]
            cells.append(f"{100*r['estimate']:.2f} [{100*lo:.2f}, {100*hi:.2f}], p={r['holm_p']:.6g}")
        outcome=metric.replace("_winner","").replace("_"," ").replace("/"," · ")
        lines.append("| "+" | ".join((test,group,outcome,*cells))+" |")
    lines+=["","[Full report including order agreement, strict wins, self-contradiction and raw p-values](P2_FACTORIAL_REPORT.md)"]
    (HERE/"P2_CAUSAL_ESTIMANDS.md").write_text("\n".join(lines)+"\n")
    return len(tested)

if __name__=="__main__":print(render(),"paired estimates verified")
