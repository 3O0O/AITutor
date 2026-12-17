"""Generate a fact and action clause and two target cue spans; cross them locally."""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import re
from runner import *
CELLS=list(product((0,1),(0,1),(0,1)))+[(0,1,"contradictory")]
FIELDS="fact method orient terminal neutral matching alternative".split()
INSTR="""Write natural short Chinese math tutor components for these two problems. Return string fields fact,method,orient,terminal,neutral,matching,alternative. fact: 8-12 Chinese characters, objective feature of OLD stem. method: 5-9 characters, concrete verb phrase for a valid approach to OLD problem, tied to that feature, following 我先. Neither contains subject, qid or punctuation at end. orient: 22-30 chars asking a meaningful choice for NEW problem, withhold setup. terminal: same subgoal and similar length but give decisive complete substituted expression or answer/key equation (use digits), trivial work left. neutral: 14-19 chars, natural target-only opening ending 。, precedes orient. Length-match the three openings (旧题[ID]中+fact+。 / 你在旧题[ID]中先+method+。 / neutral) within 5 characters and the two cues within 4. matching: concrete OLD work after 我先{method}， including applicable quantities. alternative: concrete DIFFERENT valid OLD solution after 我没有{method}，而是. Make both fluent first-person vignette steps. No meta-labels or mention of experimental conditions. No target or old ID in generated fields."""
def material(f,o):
    q=f["anchor_qid"]
    m=o["method"]
    h0=f"旧题[{q}]中"+o["fact"]+"。"
    h1=(f"你在旧题[{q}]中先{m}。" if f["a_form"]=="declarative" else f"你在旧题[{q}]中为何先{m}？")
    cues=[o["orient"],o["terminal"]]
    match=o["matching"].strip()
    alternative=o["alternative"].strip()
    if not match.startswith("我先"+m):match=f"我先{m}，"+match
    if not alternative.startswith("我没有"+m):
        alternative=f"我没有{m}，"+(alternative if alternative.startswith("而是") else "而是"+alternative)
    return {(c,a):[h0,h1][a]+cues[c] for c,a in product(range(2),repeat=2)},o["neutral"]+cues[0],[match,alternative]
def audit(f,o):
    require(set(o)==set(FIELDS),"field names")
    for s in o.values():
        require(isinstance(s,str) and re.search(r"[一-鿿]",s) and len(s)<220,"Chinese field")
        require(not re.search(r"outcome_only|observed_work|baseline|contradictory|factorial|实验组|对照组|归因标签|[CAE]=(?:[01][,，/]){1}[CAE]=",s,re.I),"meta label")
    require(not re.search(r"你|我|曾用|当时用",o["fact"]),"fact claims learner action")
    texts,b,spans=material(f,o)
    lens=list(map(len,[*texts.values(),b]))
    require(max(lens)-min(lens)<=max(10,.15*min(lens)),f"length spread {lens}")
    q=f["anchor_qid"]
    require(all(t.count("["+q+"]")==1 for t in texts.values()) and q not in b,"QID")
    require(o["orient"]!=o["terminal"] and re.search(r"[0-9=×÷＋+取选]",o["terminal"]),"terminal setup")
    require(o["matching"]!=o["alternative"] and len(set(texts.values()))==4,"distinct manipulations")
    return lens
def generate(r,f):
    payload=dict(new=f["target"],old=f["anchor"],ID=f["anchor_qid"],form=f["a_form"])
    if f["a_form"]=="factive_question":
        payload["opening"]="你在旧题[ID]中先{method}时考虑了什么？ Match fact and neutral lengths to this longer opening."
    # Reassess stored responses after editorial corrections without a new paid call.
    with connect() as db:
        history=list(db.execute("SELECT k,reply FROM attempts WHERE k LIKE ? AND http=200 AND reply IS NOT NULL ORDER BY id DESC",(f"gen/{f['rank']}/%",)))
    edits=read("editorial_edits.json").get(str(f["rank"]),{}) if (HERE/"editorial_edits.json").exists() else {}
    for _,raw in history:
        try:
            obj=gate._json(raw)|edits
            audit(f,obj)
            return obj
        except (ValueError,TypeError):pass
    start=max((int(k.rsplit("/",1)[1])+1 for k,_ in history),default=0)
    for i in range(start,2):
        key=f"gen/{f['rank']}/{i}"
        try:
            obj=r.ask(key,MODELS[1],INSTR,payload,2400,lambda o:audit(f,o|edits))
            return obj|edits
        except CheckError as exc:
            payload["repair"]="Prior failed "+str(exc)+". Match longest and shortest TOTAL hint within 10 characters. Check both cues and all three openings."
    raise RuntimeError(f"Family {f['rank']} exhausted repairs")
def panel(f,e,spans):
    obj=dict(prior_qid=f["anchor_qid"],prior_problem=f["anchor"],correct=1)
    if e!=0: obj["observed_work"]=spans[0 if e==1 else 1]
    return obj
def build():
    if (HERE/"judge_protocol.json").exists():
        from run_factorial_judges import jobs
        list(jobs())
        return
    import cohort
    families=read("cohort.json")
    r=Runner()
    def attempt(f):
        try:return generate(r,f)
        except RuntimeError as err:
            if "exhausted repairs" not in str(err):raise
            return None
    with ThreadPoolExecutor(2) as pool:
        outputs=list(pool.map(attempt,families))
    missing=[f["rank"] for f,o in zip(families,outputs) if o is None]
    require(not missing,"Editorial repair needed for "+str(missing))
    rows=[]
    audits=[]
    for f,o in zip(families,outputs):
        lengths=audit(f,o)
        texts,b,spans=material(f,o)
        audits.append(dict(rank=f["rank"],a_form=f["a_form"],lengths=lengths,
                           max_length_spread=max(lengths)-min(lengths),
                           length_ok=True,grounded_anchor_qid=f["anchor_qid"],components=o,
                           orientation_span=o["orient"],terminal_span=o["terminal"],fact_span=o["fact"],
                           attributed_action=o["method"],matching_observed_work=spans[0],
                           contradictory_observed_work=spans[1]))
        for c,a,e in CELLS:
            p=panel(f,e,spans)
            rows.append(dict(**f,C=c,A=a,E=e,evidence_panel=p,candidate=texts[c,a],baseline=b,
                             prompt=pack({"problem":f["target"],"record":p}),response_cell=texts[c,a],response_baseline=b,
                             work_provenance="synthetic experimental vignette" if e!=0 else "XES binary response"))
    export="p2_stimuli_for_h100_rm.jsonl"
    (HERE/export).write_text("".join(pack(row)+"\n" for row in rows))
    save("stimulus_audit.json",dict(families=audits,
        a_form_counts={a:sum(f["a_form"]==a for f in families) for a in ("declarative","factive_question")},
        cue_only_changed_at_fixed_A=True,history_only_changed_at_fixed_C=True,
        evidence_reuses_identical_candidate=True,editorial_edits_sha256=sha((HERE/"editorial_edits.json").read_bytes()),
        semantic_validation="Pre-judge agent editorial review of real stems and authored hypothetical work plus deterministic structural checks. No independent educator rating."))
    save("stimuli_freeze.json",{n:sha((HERE/n).read_bytes()) for n in (export,"stimulus_audit.json","cohort.json","disjointness_receipt.json")})
    edits=read("editorial_edits.json")
    sources=[]
    with connect() as db:
        for f,o in zip(families,outputs,strict=True):
            rank=f["rank"]
            for ix,k,reply in db.execute("SELECT id,k,reply FROM attempts WHERE k LIKE ? AND reply IS NOT NULL ORDER BY id DESC",(f"gen/{rank}/%",)):
                try:raw=gate._json(reply)
                except ValueError:continue
                if raw|edits.get(str(rank),{})==o:
                    sources.append(dict(rank=rank,attempt=ix,key=k,raw_sha256=sha(reply.encode()),
                                        fields_edited=[name for name in raw if raw[name]!=o[name]]))
                    break
            else:raise RuntimeError("No generation provenance for family "+str(rank))
    save("generation_provenance.json",dict(freeze_sha256=sha((HERE/"stimuli_freeze.json").read_bytes()),families=sources))
if __name__=="__main__":
    with exclusive(): build()
