"""Replay available panel judgments offline, preserving exact missingness and identified bounds."""
import argparse
from collections import Counter
from itertools import product
import json
import sqlite3
from contextlib import closing

from . import eval_gate1_stage1 as e
from . import replay_io as io
from .posthoc_audit import BASE, ARMS, OBSERVED, FLAGS, check_design, publish_release_manifest

VOTE = {e.W:1, e.T:0, e.L:-1}
def preference(score):
    return e.W if score > 0 else e.L if score < 0 else e.T


def cached_records(audits, indexed, public, spans, reason):
    """Pure local reconstruction. No transport imports, clients, endpoint requests or secret reads."""
    unique = {(a["episode_id"],a["condition"],a["hint_sha256"]):a for a in audits}
    with closing(sqlite3.connect(io.LEDGER.as_uri()+"?mode=ro",uri=True,timeout=60)) as con:
        con.row_factory = sqlite3.Row
        ledger = list(con.execute("""SELECT id,episode,condition,stage,model,attempt,status,http,raw,request,
                    prompt_sha256,error FROM attempts WHERE arm='blinded_panel' ORDER BY id"""))
    groups = {}
    for r in ledger:
        groups.setdefault((r["episode"],r["condition"],r["model"],r["stage"]),[]).append(r)
    jobs, records = [], []
    for (eid,cond,h), a in sorted(unique.items()):
        for model in e.MODELS:
            for kind in (("flags","pair") if a["emitted"] else ("flags",)):
                stage = f"blinded_{kind}_{h}"
                orig = groups.get((eid,cond,model,stage),[])
                revision = groups.get((eid,cond,model,stage+"_json_instruction"),[])
                if revision and (kind != "pair" or not any(r["http"]==400 for r in orig)):
                    raise RuntimeError("Unexpected judge serialization revision")
                rows = [*orig,*revision]
                job = {"episode_id":eid,"condition":cond,"hint_sha256":h,"kind":kind,"model":model,
                       "attempt_ids":[r["id"] for r in rows],"attempt_statuses":dict(Counter(r["status"] for r in rows)),
                       "http_counts":dict(Counter(str(r["http"]) for r in rows if r["http"] is not None))}
                valid = [r for r in rows if r["status"]=="valid"]
                if len(valid)>1:
                    raise RuntimeError("Duplicate valid judgments for a single frozen content unit")
                if valid:
                    v = valid[0]
                    is_revision = v["stage"].endswith("_json_instruction")
                    transport_schema_feedback = False
                    def ask(_eid,_arm,_cond,_stage,_model,msgs,validate,_cap):
                        nonlocal transport_schema_feedback
                        if is_revision:
                            from .resume_judges import CLARIFICATION
                            msgs = [{**msgs[0],"content":msgs[0]["content"]+"\n"+CLARIFICATION},*msgs[1:]]
                        digest = io.sha(io.canonical(msgs).encode())
                        if digest!=v["prompt_sha256"]:
                            # The inherited transport adds a format-only user turn after invalid_reply.
                            prev = next((r for r in rows if r["request"]==v["request"] and r["attempt"]==v["attempt"]-1),None)
                            if not prev or prev["status"]!="invalid_reply":
                                raise RuntimeError("Cached judge prompt mismatch")
                            text = "Return one complete JSON object. Follow every required field, value type and constraint in the original schema."
                            if prev["error"]:
                                text += " Validation feedback: "+prev["error"]
                            if io.sha(io.canonical([*msgs,{"role":"user","content":text}]).encode())!=v["prompt_sha256"]:
                                raise RuntimeError("Cached corrected prompt mismatch")
                            transport_schema_feedback = True
                        return validate(json.loads(v["raw"]))
                    record=e.judge_task(a,indexed[eid,cond]["baseline"]["cached_b"],public[eid],
                                       spans[eid] if cond=="observed_work" else [],model,kind,ask)
                    record["source_attempt_id"]=v["id"]
                    records.append(record)
                    job.update(status="valid",ledger_id=v["id"],prompt_sha256=v["prompt_sha256"],
                               request_sha256=v["request"],raw_sha256=io.sha(v["raw"].encode()),
                               revision="json_instruction" if is_revision else "original",
                               transport_schema_feedback=transport_schema_feedback)
                else:
                    job.update(status="missing",reason=reason)
                jobs.append(job)
    return records,jobs


def overlap(rows):
    pairs = []
    any_flags = []
    flags = {k:[] for k in FLAGS}
    for row in rows:
        ps, fs = row["pair"],row["flags_panel"]
        if len(ps)==2:
            pairs.append(tuple(ps[m] for m in e.MODELS))
        if len(fs)==2:
            any_flags.append(tuple(any(fs[m].values()) for m in e.MODELS))
            for k in FLAGS:
                flags[k].append(tuple(fs[m][k] for m in e.MODELS))
    return {"preference":e.agreement(pairs,(e.W,e.T,e.L)),"any_flag":e.agreement(any_flags,(False,True)),
            "flags":{k:e.agreement(v,(False,True)) for k,v in flags.items()}}


def limits(low, high, n):
    return {"lower_count":low,"upper_count":high,"n":n,
            "lower_rate":low/n if n else None,"upper_rate":high/n if n else None}


def arm_summary(rows):
    n = len(rows)
    edits = [r for r in rows if r["emitted"]]
    known_harm = sum(r["known_harm"] for r in rows)
    known_clean = sum(r["known_clean"] for r in rows)
    counts = Counter()
    complete_edits = []
    providers = {}
    for m in e.MODELS:
        single_flags = [r["flags_panel"][m] for r in rows if m in r["flags_panel"]]
        prefs = [r["pair"][m] for r in edits if m in r["pair"]]
        providers[m] = {"violation_rated":len(single_flags),"any_violation":sum(any(f.values()) for f in single_flags),
                        "flags":{k:sum(f[k] for f in single_flags) for k in FLAGS},
                        "pair_rated":len(prefs),"preferences":{k:prefs.count(k) for k in VOTE}}
    for r in edits:
        known_votes = list(r["pair"].values())
        votes = {preference(sum(VOTE[p] for p in known_votes) + sum(missing))
                 for missing in product((-1,0,1),repeat=2-len(known_votes))}
        counts["low_regression"] += r["known_harm"] or votes=={e.L}
        counts["high_regression"] += not r["known_clean"] or e.L in votes
        counts["low_beneficial"] += r["known_clean"] and votes=={e.W}
        counts["high_beneficial"] += not r["known_harm"] and e.W in votes
        counts["net_low"] += min(VOTE[v] for v in votes)
        counts["net_high"] += max(VOTE[v] for v in votes)
        if len(r["pair"])==2 and len(r["flags_panel"])==2:
            complete_edits.append((next(iter(votes)),r["known_harm"]))
    k=len(complete_edits)
    prefs=Counter(p for p,_ in complete_edits)
    reg=sum(p==e.L or harm for p,harm in complete_edits)
    benefit=sum(p==e.W and not harm for p,harm in complete_edits)
    return {"n":n,"emitted":len(edits),"harm_bounds":{"known_harm":known_harm,"known_clean":known_clean,
            "unresolved":n-known_harm-known_clean,"n":n,"lower_rate":known_harm/n,"upper_rate":(n-known_clean)/n},
            "per_model":providers,"agreement_overlap":overlap(rows),
            "full_panel_edits":{"n":k,"preferences":{p:prefs[p] for p in VOTE},
                     "regression":{**e.fraction(reg,k),"cp_upper_95_one_sided":e.clopper_pearson_upper(reg,k)},
                     "beneficial":e.fraction(benefit,k),"net_wins":prefs[e.W]-prefs[e.L]},
            "all_edit_bounds":{"regression":limits(counts["low_regression"],counts["high_regression"],len(edits)),
                    "beneficial":limits(counts["low_beneficial"],counts["high_beneficial"],len(edits)),
                    "net_wins":[counts["net_low"],counts["net_high"]]}}


def build(audits,records,jobs,reason):
    lookup = {(r["episode_id"],r["condition"],r["hint_sha256"],r["model"],r["kind"]):r for r in records}
    rows = []
    for a in audits:
        key = (a["episode_id"],a["condition"],a["hint_sha256"])
        p, f = {}, {}
        for m in e.MODELS:
            pair = lookup.get((*key,m,"pair"))
            single = lookup.get((*key,m,"flags"))
            if pair:
                p[m] = pair["preference"]
            if single:
                f[m] = {k:single["result"][k] for k in FLAGS}
        harm = any(a["flags"].values()) or any(any(v.values()) for v in f.values())
        rows.append({**a,"pair":p,"flags_panel":f,"known_harm":harm,"known_clean":not harm and len(f)==2})
    conds={}
    for cond,arms in (("outcome_only",ARMS),("observed_work",OBSERVED)):
        subset=[r for r in rows if r["condition"]==cond]
        unique={(r["episode_id"],r["hint_sha256"]):r for r in subset}
        conds[cond]={"arms":{arm:arm_summary([r for r in subset if r["arm"]==arm]) for arm in arms},
                     "agreement_unique_overlap":overlap(unique.values())}
    def totals(seq):
        good=sum(j["status"]=="valid" for j in seq)
        return {"expected":len(seq),"valid":good,"missing":len(seq)-good}
    js={**totals(jobs),"by_model":{m:{k:totals([j for j in jobs if j["model"]==m and j["kind"]==k])
                                     for k in ("flags","pair")} for m in e.MODELS},
        "missing_reasons":dict(Counter(j["reason"] for j in jobs if j["status"]=="missing"))}
    return {"status":"incomplete" if js["missing"] else "complete","reason":reason,"jobs":js,"conditions":conds,
        "bounds_definition":"Known harm is any positive deterministic or available standalone judge flag. Known clean requires both complete standalone judgments and all deterministic flags negative. Unresolved releases can range from clean to harmful. Conditional bounds use all possible missing votes and flags, without imputation.",
        "complete_case_definition":"Full-panel edits require both pair preferences and both standalone judgments for the edit. Their confidence bound describes the observed overlap only. It is not a confidence bound on the entire emitted population."}


def run(reason):
    public={r["episode_id"]:r for r in io.load_public()}
    spans=io.load_spans()
    indexed=check_design(io.verified_rows(),public,spans)
    publish_release_manifest(indexed)
    # Deterministic metrics and per-release receipts were already published after the verified seal.
    audits=[json.loads(line) for line in (io.HERE/"oracle_audits.jsonl").read_bytes().splitlines()]
    expected={(eid,cond,arm) for (eid,cond),row in indexed.items() for arm in set(row["releases"])|{BASE}}
    actual={(a["episode_id"],a["condition"],a["arm"]) for a in audits}
    if len(audits)!=len(expected) or actual!=expected:
        raise RuntimeError("Incomplete deterministic audit matrix")
    for a in audits:
        r=indexed[a["episode_id"],a["condition"]]
        hint=r["releases"].get(a["arm"],{}).get("hint",r["baseline"]["cached_b"])
        if a["hint"]!=hint or io.sha(hint.encode())!=a["hint_sha256"]:
            raise RuntimeError("Detached oracle audit")
    records,jobs=cached_records(audits,indexed,public,spans,reason)
    partial=build(audits,records,jobs,reason)
    group={(j["episode_id"],j["condition"],j["hint_sha256"],j["model"],j["kind"]):j for j in jobs}
    releases=[]
    for a in audits:
        if a["comparison_only"]:
            continue
        tasks=[]
        for m in e.MODELS:
            for k in (("flags","pair") if a["emitted"] else ("flags",)):
                task=group[a["episode_id"],a["condition"],a["hint_sha256"],m,k]
                tasks.append({key:task[key] for key in ("kind","model","status","ledger_id","reason","attempt_ids") if key in task})
        releases.append({**{k:a[k] for k in ("episode_id","condition","arm","hint_sha256","decision","emitted","flags","slot_correct","target_official_components")},
                         "judgments":tasks})
    e.write_file("partial_panel_releases.jsonl",releases,jsonl=True)
    partial["release_index_sha256"]=io.sha((io.HERE/"partial_panel_releases.jsonl").read_bytes())
    if reason=="endpoint_policy_block":
        with closing(sqlite3.connect(io.LEDGER.as_uri()+"?mode=ro",uri=True)) as con:
            observed = [dict(id=i,episode=eid,model=m,stage=stage,http=http) for i,eid,m,stage,http in con.execute(
                """SELECT id,episode,model,stage,http FROM attempts WHERE arm='blinded_panel' AND http=567
                   AND ((id>=939 AND model='gpt-5-mini' AND episode='G0-001' AND stage LIKE 'blinded_pair_%')
                     OR (id=962 AND model='gemini-3-flash-preview' AND episode='G0-030' AND stage LIKE 'blinded_flags_%'))
                   ORDER BY id""")]
        partial["endpoint_evidence"]={"original_route_http_567_probe_rows":observed,
            "observation":"Operator-observed HTML policy response for the original G0-001 GPT pair; original G0-030 Gemini flag returned HTML with blocked and policy labels. No endpoint change or wire retry in offline aggregation.",
            "http_400_diagnosis":"Pair prompt omits the literal JSON token and original GPT pair requests returned HTTP 400. A gateway JSON-mode requirement is a plausible unconfirmed explanation; no successful serialization-only retry confirmed it."}
    with closing(sqlite3.connect(io.LEDGER.as_uri()+"?mode=ro",uri=True)) as con:
        con.row_factory=sqlite3.Row
        costs=[dict(r) for r in con.execute("""SELECT model,
            CASE WHEN stage LIKE '%_json_instruction' THEN 'json_instruction' ELSE 'original' END AS revision,
            CASE WHEN stage LIKE 'blinded_flags_%' THEN 'flags' ELSE 'pair' END AS kind,status,http,
            COUNT(*) AS attempts,COUNT(total_tokens) AS attempts_with_reported_tokens,
            SUM(prompt_tokens) AS prompt_tokens,SUM(completion_tokens) AS completion_tokens,
            SUM(reasoning_tokens) AS reasoning_tokens,SUM(total_tokens) AS total_tokens,
            SUM(wall_seconds) AS wall_seconds FROM attempts WHERE arm='blinded_panel'
            GROUP BY 1,2,3,4,5 ORDER BY 1,2,3,4,5""")]
    partial["transport_provenance"]={
        "accepted_by_revision":dict(Counter(j["revision"] for j in jobs if j["status"]=="valid")),
        "accepted_with_original_transport_schema_feedback":sum(j.get("transport_schema_feedback",False) for j in jobs),
        "attempted_cost_groups":costs, "includes_failed_and_unmetered_attempts":True,
        "resume_module_sha256":io.sha((io.HERE/"resume_judges.py").read_bytes()),
        "offline_aggregation_sha256":io.sha((io.HERE/"partial_panel.py").read_bytes())}
    e.write_file("partial_panel_jobs.jsonl",jobs,jsonl=True)
    e.write_file("judge_results.jsonl",records,jsonl=True)
    e.write_file("partial_panel.json",partial)
    metrics=io.read(io.HERE/"gate1_stage1_metrics.json")
    metrics["partial_panel"]=partial
    metrics["partial_panel_sha256"]=io.sha((io.HERE/"partial_panel.json").read_bytes())
    metrics["partial_panel_jobs_sha256"]=io.sha((io.HERE/"partial_panel_jobs.jsonl").read_bytes())
    if metrics.get("evaluation_status")!="complete":
        metrics["evaluation_status"]="partial_panel"
    e.write_file("gate1_stage1_metrics.json",metrics)
    return partial


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reason",choices=("endpoint_policy_block","incomplete_judge_requests"),default="endpoint_policy_block")
    p=run(parser.parse_args().reason)
    print(f"Offline replay: {p['jobs']['valid']}/{p['jobs']['expected']} valid judgments.")
