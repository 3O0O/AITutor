"""Local projection, parameterized only by Stage 0 receipts. Run from workspace root."""
import json
from pathlib import Path

S = Path(__file__).resolve().parents[1] / "summary"
def read(name):
    return json.loads((S / (name+".json")).read_text())

LIMITS={"mechanism":4,"interface":1,"lt":2,"mtb":3,"edu":11}
TR="TutorRL-7B"
E="Eduardo-4b"


def project(rate):
    g=read("gpu")
    a=read("mtb_gpu")
    b=read("lt_json")
    j=read("lt_judge")
    cpu=read("edu_cpu")
    c={t:read("edu_timing_"+t) for t in ("TR","E")}
    assert all(t["complete"] for t in c.values())
    costs={}
    def plan(name,units,**seconds):
        total=sum(seconds.values())
        assert min(seconds.values())>=0
        costs[name]=dict(items=units,components_s=seconds,total_s=total,hours=total/3600,
                         per_unit=total/units,cap_h=LIMITS[name],fits=total<=LIMITS[name]*3600)
    post=c["TR"]["posts"]
    p={t:v["profiles"][str(rate)] for t,v in c.items()}
    warm={t:sum(x["seconds"] for x in v["warm"].values()) for t,v in c.items()}
    startup={t:g["tasks"]["edu_"+t]["wall_s"]-v["seconds"]+v["launch"]+
             v["q_load"]+v["tutor_load"]+warm[t] for t,v in c.items()}
    q=c["TR"]["probes"]["ops"]
    profile=p["TR"]["ops"]
    n=p["TR"]["n"]
    assert n==16 and rate in (25,100)
    k=str(n*rate//100)
    # Unshared, every on-arm decision triggers three simulations and three masked checks.
    off=(profile["plan"]["seconds"]+sum(q[key]["seconds"] for key in
         ("q_draft","q_audit","q_regen_"+k,"q_reaudit_"+k))+p["TR"]["overhead"])/n
    extra=(q["simulations"]["seconds"]+q["masked_assessments"]["seconds"])/n
    plan("mechanism",1440,launch= startup["TR"],decisions=1440*off,branches=720*extra)
    costs["mechanism"].update(off_s=off,search_extra_s=extra,all_trigger_ratio=(off+extra)/off,
         trigger_ceiling_30pct=min(1,.30*off/extra),reuse_all_trigger_h=(startup["TR"]+720*(off+extra))/3600,
         no_trigger_h=(startup["TR"]+1440*off)/3600,
         with_30pct_premium_h=(startup["TR"]+1440*off+720*.3*off)/3600)
    controlled={t:(v["seconds"]-v["ops"]["student"]["seconds"])/v["n"] for t,v in p.items()}
    audit=(sum(profile[key]["seconds"] for key in ("plan","audit","reaudit"))+p["TR"]["overhead"])/n
    draft=a["gpu_seconds_per_generated_reply"]
    # Shared plan, one direct conditioned I and isolated II draft + proportional retry; both checked.
    i=q["interface_I"]["per_request"]
    check=profile["audit"]["per_request"]
    plan("interface",64,launch=startup["TR"],edu_prefixes=32*(i+controlled["TR"]+check),
         mtb_prefixes=32*((2+rate/100)*draft+audit+check))

    # Use only full-window Q batch measurements. All non-inference time is charged once, including teardown.
    s199=sum(row["seconds"] for row in b["batches"] if row["window"]==199)
    startup_b=g["phases"]["B"]["wall_s"]-sum(row["seconds"] for row in b["batches"]+j["batches"])
    judge_s=sum(row["seconds"] for row in j["batches"])
    assert sum(row["n"] for row in b["batches"] if not row.get("oom") and row["window"]==199)==32
    plan("lt",192,launch=startup_b,q199=192*s199/32,judge=192*judge_s/48,
         deterministic=read("lt_cpu")["seconds"])
    rm=a["gpu_seconds_per_rm_string"]
    w=a["wall_seconds"]
    # Count a fresh baseline draft in each revised arm, an unconditional rewrite r,
    # a conditional rewrite in II and two teacher-relative scorers on 768 final replies.
    # Re-score the reference each time. Use measured TR regeneration time as a second estimate.
    setup_a=g["phases"]["A"]["wall_s"]-sum(w[x] for x in
                          ("score_fp32","score_bf16","score_lrec","generate64","pad_diagnostic"))
    plan("mtb",768,launch=setup_a+startup["TR"],direct_and_drafts=3*256*draft,
         matched_revision=256*draft,controller=256*audit,
         retries=256*(rate/100)*max(draft,profile["regen"]["per_request"]),
         two_scorers=2*768*(rm["bf16"]+rm["lrec"]))
    # Eduardo twins: price independent fresh cold because a stored draw layout is incomplete.
    ed=dict(launch=sum(startup.values())+post["setup"],cold=3072*post["cold"]["seconds_per_draw"])
    for t,arm in (("TR",TR),("E",E)):
        observed=cpu["rollouts"][arm]
        teach=96*observed["teacher"]/observed["n"]
        study=96*observed["student"]/observed["n"]
        ed[t+"_direct"]=teach*p[t]["ops"]["draft"]["per_request"]
        ed[t+"_controlled"]=teach*controlled[t]
        ed[t+"_student"]=2*study*p[t]["ops"]["student"]["per_request"]
        ed[t+"_direct_post"]=3072*post[t+"_sealed"]["seconds_per_draw"]
        ed[t+"_controlled_post"]=3072*post[t+"_"+str(rate)]["seconds_per_draw"]
    plan("edu",384,**ed)
    costs["edu"]["no_fresh_cold_h"]=(sum(ed.values())-ed["cold"])/3600
    costs["edu"]["sealed_depth_both_h"]=(sum(ed.values())+sum(ed[t+"_direct_post"]-
                                  ed[t+"_controlled_post"] for t in c))/3600
    costs["edu"]["turn_growth_25pct_h"]=(sum(ed.values())+.25*sum(ed[t+"_"+field]
                      for t in c for field in ("direct","controlled","student")))/3600
    packs={name:sum(costs[k]["hours"] for k in blocks) for name,blocks in
           dict(screen=["mechanism","interface"],offline=["lt","mtb"],live=["edu"]).items()}
    return dict(regen_percent=rate,search_trigger_percent_mechanism=100,natural_search=False,blocks=costs,
                packing_hours=packs,total_hours=sum(packs.values()),inside_each_allocation=all(x["fits"] for x in costs.values()),
                diagnostics=dict(controlled_teacher_s=controlled,controller_except_regen_s=audit,
                                 per_reply_s=draft,ms_per_judge=1000*judge_s/48,q199_s=s199/32,
                                 launches_s=startup,warm_s=warm))


if __name__=="__main__":
    payload={rate:project(rate) for rate in (25,100)}
    (S/"projection.json").write_text(json.dumps(payload,indent=2,allow_nan=False)+"\n")
    for r,d in payload.items():
        print(r,{k:round(v["hours"],5) for k,v in d["blocks"].items()},d["total_hours"])

