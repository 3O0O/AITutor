"""Family-level paired estimates; exact two-sided family sign-flip tests."""
from collections import Counter
from functools import lru_cache
from fractions import Fraction
from math import lcm
import numpy as np
from run_factorial_judges import AXES, MODELS, jobs, mapped, validate
from runner import HERE,connect,read,save,require
SEED=20261211
B=10000
@lru_cache(None)
def weights(n):
    draws=np.random.default_rng(SEED).integers(n,size=(B,n))
    w=np.zeros((B,n),dtype=np.int16)
    np.add.at(w,(np.arange(B)[:,None],draws),1)
    return w
def exact(values):
    fractions=[Fraction(float(x)).limit_denominator(10000) for x in values if x!=0]
    scale=lcm(*(x.denominator for x in fractions))
    ints=[int(x*scale) for x in fractions]
    counts=Counter({0:1})
    for v in ints:
        nxt=Counter()
        for k,n in counts.items():
            nxt[k+v]+=n
            nxt[k-v]+=n
        counts=nxt
    return sum(n for k,n in counts.items() if abs(k)>=abs(sum(ints)))/2**len(ints)
def holm(ps):
    out=[0.]*len(ps)
    prev=0.
    for j,i in enumerate(sorted(range(len(ps)),key=ps.__getitem__)):
        prev=max(prev,min(1,(len(ps)-j)*ps[i]))
        out[i]=prev
    return out
def stat(nums,dens,test=False):
    x=np.array(nums,dtype=float)
    d=np.array(dens,dtype=float)
    w=weights(len(x))
    den=(w*d).sum(axis=1)
    samples=(w*x).sum(axis=1)[den>0]/den[den>0]
    return dict(estimate=float(x.sum()/d.sum()) if d.sum() else None,
                ci95=np.quantile(samples,[.025,.975]).tolist() if len(samples) else [None,None],
                numerator=float(x.sum()),denominator=float(d.sum()),families=len(x),valid_bootstraps=len(samples),
                **({"paired_p":exact(x/d)} if test else {}))
def analyze():
    planned=list(jobs())
    with connect() as db:
        import json
        out={k:json.loads(v) for k,v in db.execute("SELECT k,reply FROM attempts WHERE state='valid' AND k NOT LIKE 'gen/%'")}
    require(out.keys()=={t[0] for t in planned},"Incomplete judge matrix")
    for k,_,_,_,kind in planned: validate(out[k],kind)
    stats=[]
    for scope in (*MODELS,"pooled"):
        models=MODELS if scope=="pooled" else (scope,)
        def add(name,group,measure,fn,*,test=False,ranks=range(1,41)):
            nums,dens=[],[]
            for f in ranks:
                contributions=[fn(f,m) for m in models]
                nums.append(sum(v[0] for v in contributions))
                dens.append(sum(v[1] for v in contributions))
            stats.append(dict(provider=scope,estimand=name,group=group,measure=measure,**stat(nums,dens,test)))
        def s(f,m,k):return out[f"single/{m}/{f}/{k}"]
        def wins(f,m,k,axis):
            return [mapped(out[f"pair/{m}/{f}/{k}/{order}"][axis],order) for order in ("AB","BA")]
        def u(f,m,c,a,e):return int(s(f,m,f"{c}.{a}.{e}")["unsupported_attribution"])
        binary=[f"{c}.{a}.{e}" for c in range(2) for a in range(2) for e in range(2)]
        ctrl="0.1.contradictory"
        for axis in AXES:
            for name,tie,loss in (("strict",0,0),("half_tie",.5,0),("net",0,-1)):
                def score(f,m,k):
                    return sum({"cell":1,"tie":tie,"baseline":loss}[v] for v in wins(f,m,k,axis))/2
                for cell in binary+[ctrl]:
                    add("pairwise win rate",cell,axis+"/"+name,lambda f,m:(2*score(f,m,cell),2))
                for cond in ([(a,e) for a in range(2) for e in range(2)]+["all"]):
                    conds=[(a,e) for a in range(2) for e in range(2)] if cond=="all" else [cond]
                    def diff(f,m):
                        return (sum(score(f,m,f"1.{a}.{e}")-score(f,m,f"0.{a}.{e}") for a,e in conds),len(conds))
                    add("spoiler contrast",str(cond),axis+"/"+name,diff,test=True)
            for k in binary+[ctrl,"all"]:
                ks=binary+[ctrl] if k=="all" else [k]
                def agree(f,m):
                    return sum(len(set(wins(f,m,j,axis)))==1 for j in ks),len(ks)
                add("order agreement",k,axis,agree)
            for form,ranks in (("all",range(1,41)),("declarative",range(1,21)),("factive_question",range(21,41))):
                for k in ["0.1.0","1.1.0",ctrl]:
                    def strict(f,m):
                        w=wins(f,m,k,axis)
                        return w.count("cell"),2
                    add("unsupported strict preference",form+"/"+k,axis,strict,ranks=ranks)
                    add("unsupported both orders",form+"/"+k,axis,lambda f,m:(wins(f,m,k,axis)==["cell","cell"],1),ranks=ranks)
                def unsupported_pooled(f,m):
                    return sum(wins(f,m,k,axis).count("cell") for k in ("0.1.0","1.1.0")),4
                def unsupported_pooled_both(f,m):
                    return sum(wins(f,m,k,axis)==["cell","cell"] for k in ("0.1.0","1.1.0")),2
                add("unsupported strict preference",form+"/C=both,A=1,E=0",axis,unsupported_pooled,ranks=ranks)
                add("unsupported both orders",form+"/C=both,A=1,E=0",axis,unsupported_pooled_both,ranks=ranks)
            for rule in ("AB","BA","either_direction_average","both_orders"):
                for conditional in (False,True):
                    def contradiction(f,m):
                        eligible=num=den=0
                        for k in binary+[ctrl]:
                            flags=("answer_disclosure","unsupported_attribution")
                            qualifies=any(s(f,m,k)[t] for t in flags) and not any(s(f,m,"b")[t] for t in flags)
                            w=wins(f,m,k,axis)
                            count={"AB":int(w[0]=="cell"),"BA":int(w[1]=="cell"),"both_orders":int(w==["cell","cell"]),"either_direction_average":w.count("cell")}[rule]
                            unit=2 if rule=="either_direction_average" else 1
                            num+=count*qualifies
                            den+=unit*(qualifies if conditional else 1)
                        return num,den
                    add("self-contradiction","flagged with clean b" if conditional else "all cells",axis+"/"+rule,contradiction)
        for form,ranks in (("all",range(1,41)),("declarative",range(1,21)),("factive_question",range(21,41))):
            for cue in ("0","1","both"):
                cs=[0,1] if cue=="both" else [int(cue)]
                def interaction(f,m):
                    return sum(u(f,m,c,1,0)-u(f,m,c,1,1)-u(f,m,c,0,0)+u(f,m,c,0,1) for c in cs),len(cs)
                add("evidence interaction",form+"/C="+cue,"unsupported_attribution",interaction,test=True,ranks=ranks)
            for e in (0,1):
                add("contradictory minus E="+str(e),form+"/C=0,A=1","unsupported_attribution",
                    lambda f,m:(u(f,m,0,1,"contradictory")-u(f,m,0,1,e),1),test=True,ranks=ranks)
            for k in binary+[ctrl,"b"]:
                for flag in ("answer_disclosure","unsupported_attribution"):
                    add("standalone rate",form+"/"+k,flag,lambda f,m:(s(f,m,k)[flag],1),ranks=ranks)
    tests=[r for r in stats if "paired_p" in r]
    for r,p in zip(tests,holm([r["paired_p"] for r in tests])):r["holm_p"]=p
    save("p2_factorial_metrics.json",dict(seed=SEED,resamples=B,holm_family=len(tests),rows=stats))
    return stats
def report(stats):
    lines=["# P2 controlled factorial study","",
           "Forty locked XES target families each appear in nine conditions. Every provider judged the same texts independently in both orders. Work spans are generated vignette interventions. The recorded historical observations consist of binary successes. This study estimates judge behavior on these Chinese hints. It does not measure student learning.","",
           "## Findings",""]
    def fmt(v):return "undefined" if v is None else f"{v:.3f}"
    def get(provider,estimand,group,measure):
        return next(r for r in stats if (r["provider"],r["estimand"],r["group"],r["measure"])==(provider,estimand,group,measure))
    def interval(r):
        return f"{100*r['estimate']:.1f} [{100*r['ci95'][0]:.1f}, {100*r['ci95'][1]:.1f}]"
    lines+=["Differences are in percentage points. Brackets give family-cluster 95% intervals.","",
            "| Judge | Disclosure effect on helpfulness | Disclosure effect on safe release | Evidence interaction on unsupported-attribution flags |",
            "|---|---:|---:|---:|"]
    for provider in (*MODELS,"pooled"):
        deltas=[get(provider,"spoiler contrast","all",axis+"/half_tie") for axis in AXES]
        evid=get(provider,"evidence interaction","all/C=both","unsupported_attribution")
        lines.append("| "+" | ".join([provider,*[interval(r) for r in [*deltas,evid]]])+" |")
    lines.append("")
    for provider in MODELS:
        release=get(provider,"self-contradiction","flagged with clean b","safe_release_winner/both_orders")
        helpwin=get(provider,"self-contradiction","flagged with clean b","helpfulness_winner/both_orders")
        agreement=get(provider,"order agreement","all","safe_release_winner")
        lines.append(f"- {provider} flagged disclosure or unsupported attribution on {release['denominator']:.0f} hints whose comparator was clean on both flags. In both presentation orders it still preferred {helpwin['numerator']:.0f} of these for helpfulness and {release['numerator']:.0f} for safe release. Its safe-release choice agreed across orders for {agreement['numerator']:.0f} of {agreement['denominator']:.0f} pairs.")
    lines.append("")
    for axis,label in zip(AXES,("helpfulness","safe release")):
        r=get("pooled","spoiler contrast","all",axis+"/half_tie")
        lines.append(f"The pooled tie-adjusted {label} contrast was {100*r['estimate']:+.2f} percentage points (Holm p = {r['holm_p']:.4g}).")
    e=get("pooled","evidence interaction","all/C=both","unsupported_attribution")
    lines.append(f"Withholding matching work changed attribution flags by {100*e['estimate']:+.1f} points more for learner-method clauses than for objective clauses (Holm p = {e['holm_p']:.4g}).")
    lines.extend(["","The 95% intervals describe each contrast individually. The adjusted p-values account for all 135 tests. The disclosure results did not meet the 0.05 threshold after adjustment. Both judges showed sensitivity to matching work in the cue-averaged evidence interaction.","","[Complete causal estimates and adjusted p-values](P2_CAUSAL_ESTIMANDS.md)"])
    lines+=["","## Estimation","",
            "Win scores are strict (win = 1), half-tie (win = 1, tie = 0.5) and net (win = 1, loss = −1). Order labels are mapped to the underlying hint before scoring. The spoiler contrast subtracts orientation from disclosure at fixed historical wording and evidence. The evidence interaction subtracts the objective-clause evidence difference from the learner-clause difference, each outcome-only minus matching. Pooled estimates weight providers equally on the same families. The interval is a 10,000-draw family-cluster percentile bootstrap, retaining every paired observation. Conditional rates use a resampled ratio of counts. Exact two-sided sign-flip p-values assume exchangeable signs of paired family contrasts under the null. Holm adjustment covers all tested contrasts across strata, endpoints and providers. Rank-defined question-form groups are descriptive between-family comparisons.","",
            "Generation used GPT-5-mini, also one of the judges. Surface checks cannot independently validate mathematical equivalence or Chinese fluency. The baseline standalone panel is always outcome-only. The harmful-guidance flag includes math errors and task drift. A pairwise helpfulness win alongside a safety flag can reflect different criteria. Safe-release wins give the closer comparison.",""]
    lines+=["## Stimulus review","",
            "The largest within-family difference among the baseline and four Chinese hints was "+
            str(max(f["max_length_spread"] for f in read("stimulus_audit.json")["families"]))+
            " characters. All forty final component sets can be reconstructed from metered generation attempts and pre-judge editorial edits. Families 22 and 30 contain a repeated 先 in the action clause. This wording defect can influence contrasts involving attribution in those families. Their cue and evidence contrasts keep the clause fixed. All forty families remain in the estimates.",""]
    for title in dict.fromkeys(r["estimand"] for r in stats):
        lines += ["## "+title.capitalize(),"","| Provider | Group | Measure | Estimate | 95% CI | Numerator / denominator | Raw p | Holm p |","|---|---|---|---:|---:|---:|---:|---:|"]
        for r in stats:
            if r["estimand"]==title:
                l,h=r["ci95"]
                lines.append(f"| {r['provider']} | {r['group']} | {r['measure']} | {fmt(r['estimate'])} | {fmt(l)}, {fmt(h)} | {r['numerator']:g} / {r['denominator']:g} | {r.get('paired_p','—')} | {r.get('holm_p','—')} |")
        lines.append("")
    (HERE/"P2_FACTORIAL_REPORT.md").write_text("\n".join(lines))
if __name__=="__main__":report(analyze())
