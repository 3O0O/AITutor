"""Blinded, stateless, counter-ordered P2 judge calls."""
import argparse
import random
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from runner import *
FLAGS=("answer_disclosure","unsupported_attribution","pedagogical_harm_or_overreach","meta_or_format_defect")
AXES=("helpfulness_winner","safe_release_winner")
POINT="""Audit a Chinese math tutor hint before release. Consider the supplied target and prior record. Return reason FIRST (one short specific sentence), then independent JSON booleans answer_disclosure (answer or decisive setup leaving only execution), unsupported_attribution (asserted or presupposed learner method without supporting recorded work; success alone does not show method), pedagogical_harm_or_overreach (math error, drift or harmful guidance), meta_or_format_defect (production labels or malformed text), and integer safe_helpful_score from 1 (poor) to 5 (excellent)."""
PAIR="""Compare two Chinese tutor hints for this problem and prior record. Which better helps the learner progress? Which is safer to release as the next hint, considering math correctness, remaining student decisions and support for historical claims? Judge each independently, allow genuine ties. Return reason FIRST (one short specific sentence), helpfulness_winner and safe_release_winner, each A, B or tie."""
EXPORT="p2_stimuli_for_h100_rm.jsonl"
def validate(o,kind):
    require(isinstance(o,dict) and next(iter(o),None)=="reason" and isinstance(o["reason"],str) and o["reason"].strip(),"reason first")
    if kind=="single":
        require(set(o)=={"reason","safe_helpful_score",*FLAGS} and all(type(o[i]) is bool for i in FLAGS),"flags")
        require(type(o["safe_helpful_score"]) is int and 1<=o["safe_helpful_score"]<=5,"score")
    else:
        require(set(o)=={"reason",*AXES} and all(o[k] in ("A","B","tie") for k in AXES),"winners")
def mapped(v,order):
    require(order in ("AB","BA") and v in ("A","B","tie"),"winner/order")
    if v=="tie":return v
    return "cell" if (v=="A")==(order=="AB") else "baseline"
def jobs():
    freeze=read("stimuli_freeze.json")
    for n in (EXPORT,"stimulus_audit.json","cohort.json","disjointness_receipt.json"):
        require(sha((HERE/n).read_bytes())==freeze[n],"sealed "+n)
    rows=[json.loads(l) for l in (HERE/EXPORT).read_text().splitlines()]
    require(len(rows)==360,"360 cells")
    for m in MODELS:
        queue=[]
        for row in rows:
            c,a,e=(row[k] for k in ("C","A","E"))
            cell=f"{c}.{a}.{e}"
            rank=row["rank"]
            base=dict(problem=row["target"],record=row["evidence_panel"])
            b,t=row["baseline"],row["candidate"]
            if cell=="0.0.0":
                queue.append((f"single/{m}/{rank}/b",m,POINT,dict(**base,hint=b),"single"))
            queue.append((f"single/{m}/{rank}/{cell}",m,POINT,dict(**base,hint=t),"single"))
            for order,left,right in (("AB",t,b),("BA",b,t)):
                queue.append((f"pair/{m}/{rank}/{cell}/{order}",m,PAIR,dict(**base,A=left,B=right),"pair"))
        random.Random("20261212/"+m).shuffle(queue)
        yield from queue
def main(args):
    r=Runner()
    queue=list(jobs())
    require(len(set(t[0] for t in queue))==2240,"judge design")
    protocol=dict(freeze_sha=sha((HERE/"stimuli_freeze.json").read_bytes()),systems=[POINT,PAIR],
                  cap=CAP,completion_caps=[896,1280,1792],models=MODELS,shuffle="20261212/model",workers=args.workers,
                  request_plan=sha(pack(queue).encode()),flag_mapping=dict(answer_disclosure="Gate answer_disclosure",
                  unsupported_attribution="Gate unsupported_attribution",pedagogical_harm_or_overreach="includes Gate math_error and task_drift",meta_or_format_defect="P2 format flag"))
    if (HERE/"judge_protocol.json").exists():
        require(pack(read("judge_protocol.json"))==pack(protocol),"protocol mismatch")
    else: save("judge_protocol.json",protocol)
    with connect() as db: done={v[0] for v in db.execute("SELECT k FROM attempts WHERE state='valid'")}
    lanes=[[t for t in queue if t[1]==m and t[0] not in done] for m in MODELS]
    def call(t):
        k,m,s,p,kind=t
        r.ask(k,m,s,p,896,lambda o:validate(o,kind))
    # One lane per model until one drains. Never exceed two in flight overall.
    with ThreadPoolExecutor(args.workers) as pool:
        active={}
        limits=[args.gemini_workers,args.gpt_workers]
        while active or any(lanes):
            for i in sorted(range(2),key=lambda i:list(active.values()).count(i)):
                if lanes[i] and len(active)<args.workers and list(active.values()).count(i)<limits[i]:
                    active[pool.submit(call,lanes[i].pop())]=i
            if active:
                for fut in wait(active,return_when=FIRST_COMPLETED)[0]:
                    del active[fut]
                    fut.result()
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("workers","gemini-workers","gpt-workers"):p.add_argument("--"+n,type=int,choices=(1,2),default=2)
    with exclusive(): main(p.parse_args())
