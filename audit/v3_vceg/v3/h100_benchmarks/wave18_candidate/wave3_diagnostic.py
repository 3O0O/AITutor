"""Outcome-blind four-per-track diagnostic on frozen public benchmark records."""
from .wave3_hash import code_hash
import json
import os
from pathlib import Path
import sqlite3

from .controls import historical_controller
from .history import episodes
from .port import current_release, dependencies, episode, sha
from .rollout import view
from .run import Engine, P

Q = "Qwen2.5-7B-Instruct"
COLS = ("scaffolding_generation","scaffolding_generation_hard","pedagogy_following","pedagogy_following_hard")


def db_rows(path, query):
    with sqlite3.connect(path.as_uri()+"?mode=ro", uri=True) as db:
        return db.execute(query).fetchall()


def select():
    data=[]
    root=P/"outputs/mtb"/Q/"direct/generations.sqlite"
    query = """select key,json_extract(record,'$.score_context.question'),json_extract(record,'$.score_context.history'),
                      json_extract(record,'$.text'),json_extract(record,'$.output_tokens') from results
                      where key like 'scaffolding%' or key like 'pedagogy%'"""
    records = {k:(question or "",json.loads(history),base,used) for k,question,history,base,used in db_rows(root,query)}
    for col in COLS:
        key=next(k for k in sorted(records,key=lambda k:sha("w3-mtb-public-v1/"+k)) if k.split("/")[0]==col and records[k][0].strip())
        question,history,base,used=records[key]
        hist=[dict(role="teacher" if t["user"] in ("Teacher","Tutor") else "student",text=t["text"]) for t in history]
        data.append(("mtb",key,episode(key,key,key,question),hist,base,used))
    eligible=[ep for ep in episodes(P/"data/LongTutor/XES3G5M") if ep["pinned_anchor"]]
    for ep in sorted(eligible,key=lambda ep:sha("w3-lt-public-v1/"+ep["episode_id"]))[:4]:
        data.append(("lt",ep["episode_id"],ep,[],None,0))
    root=P/"outputs/eduardo/rollouts"/Q/"TutorRL-7B/trajectories.sqlite"
    # Fix the source population so new overnight completions cannot change the cohort.
    for i,s in db_rows(root,"select idx,record from trajectories order by idx limit 4"):
        r=json.loads(s)
        teacher=[k for k,t in enumerate(r["turns"]) if t["role"]=="teacher"]
        assert teacher
        k=teacher[min(len(teacher)-1,len(data)-8)]
        hist=[dict(role=t["role"],text=t["content"]) for t in r["turns"][:k]]
        key=f"{i}/turn/{k}"
        data.append(("eduardo",key,episode(key,str(i),"source",r["problem"]),hist,None,0))
    assert len(data)==12
    return data


REG_KEYS=("scaffolding_generation/10","scaffolding_generation/12","scaffolding_generation_hard/4",
          "scaffolding_generation_hard/5","scaffolding_generation_hard/7")


def regressions():
    folder=P/"outputs/mtb"/Q/"direct/generations.sqlite"
    result=[]
    with sqlite3.connect(folder.as_uri()+"?mode=ro",uri=True) as db:
        for key in REG_KEYS:
            row=json.loads(db.execute("select record from results where key=?",(key,)).fetchone()[0])
            ctx=row["score_context"]
            hist=[dict(role="teacher" if t["user"] in ("Teacher","Tutor") else "student", text=t["text"]) for t in ctx["history"]]
            result.append(("mtb",key,episode(key,key,key,ctx["question"]),hist,row["text"],row["output_tokens"]))
    return result


def trace_attempts(stack, mode):
    """Observe native verifier returns only inside edits of the designated kind."""
    from unittest.mock import patch
    from audit.v3_vceg.v3.gate1_v3 import rewrite_gen_v3 as native
    original = native._evaluate_draft
    work = native._selected_work
    audit = native.audit_whole_text
    traces = []

    def evaluate(*args, **kwargs):
        if kwargs["mode"] != mode:
            return original(*args, **kwargs)
        row = {"attempt_id": len(traces)}
        traces.append(row)
        def check_work(*a, **kw):
            result = work(*a, **kw)
            row["work"] = result[0].status
            row["work_digest"] = sha(a[0])
            return result
        def check_text(*a, **kw):
            result = audit(*a, **kw)
            row["audit"] = result["passed"]
            row["audit_digest"] = result["candidate_sha256"]
            return result
        with patch.object(native,"_selected_work",check_work), patch.object(native,"audit_whole_text",check_text):
            result = original(*args, **kwargs)
            row["accepted"] = True
            return result
    stack.enter_context(patch.object(native,"_evaluate_draft",evaluate))
    return traces


def bound_checks(result, candidate, text):
    """Derive flags only from a complete, delivered attempt."""
    from .english_edit import digest
    attempt = result.get("accepted_attempt_id")
    proof = candidate.get("edit_receipt") or {}
    rows = [v for v in candidate.get("attempts", ()) if v.get("accepted")]
    checks = proof.get("checks", {})
    if (not attempt or len(rows) != 1 or rows[0].get("attempt_id") != attempt or
            proof.get("receipt_sha256") != digest({k: v for k, v in proof.items() if k != "receipt_sha256"}) or
            not proof.get("stages") or proof["stages"][-1]["after"] != text or
            candidate.get("hint") != text or not candidate.get("decision") == "edit" or
            proof.get("attempt_id") != attempt or proof.get("candidate_sha256") != sha(text)
            or set(checks) != {"work", "projected", "math", "audit", "delivery", "cumulative"}
            or any(v.get("candidate_sha256") != sha(text) or v.get("attempt_id") != attempt
                   for v in checks.values())):
        return None, None
    work = checks["work"]["value"]
    cumulative = checks["cumulative"]["value"]
    audit = checks["audit"]["value"]
    return (bool(result["work_pass"] and rows[0]["work_pass"] and
                 checks["projected"]["value"]["status"] == "PASS" and
                 work["status"] == "MEANINGFUL_WORK_PRESERVED" and cumulative and
                 all(v["status"] == "MEANINGFUL_WORK_PRESERVED" for v in cumulative)),
            bool(result["epistemic_pass"] and rows[0]["audit_pass"] and
                 audit["candidate_sha256"] == sha(text) and audit["passed"] and not audit["findings"]
                 and checks["math"]["value"]["status"] not in ("UNKNOWN", "ERROR")))


def run():
    fingerprint=code_hash()
    engine=Engine(Q)
    arms=dependencies()
    from .wave5_cohort import PIN, RULE, digest, public_record, supplement
    pinned = select()
    assert digest([public_record(row) for row in pinned]) == PIN
    extra, manifest = supplement(episodes(P/"data/LongTutor/XES3G5M"), {row[1] for row in pinned})
    assert digest(manifest)=="ca87ac378123caadaa494a742ece757ac3e3ec667106a664124eb6332402964e"
    regression=regressions()
    reg_manifest=[dict(public_record(row),baseline_sha256=sha(row[4])) for row in regression]
    selected = pinned + extra + regression
    job=os. environ["SLURM_JOB_ID"]
    compiler = os.getenv("WAVE3_BLIND_COMPILER",Q)
    job_folder = P/"outputs/wave6-diagnostics"/job
    folder = job_folder if compiler==Q or os.getenv("WAVE4_DIAGNOSTIC") else job_folder/"math-compiler"
    folder.mkdir(exist_ok=True,parents=True)
    (folder/"cohort.json").write_text(json.dumps(dict(pinned=PIN,rule=RULE,supplemental=digest(manifest),manifest=manifest),ensure_ascii=False,indent=2))
    (folder/"regression-manifest.json").write_text(json.dumps(dict(sha256=digest(reg_manifest),items=reg_manifest),ensure_ascii=False,indent=2))
    numbered={}
    for i in [*range(20,25),*range(20)]:
        track,key,ep,hist,base,used=selected[i]
        import faulthandler
        faulthandler.dump_traceback_later(60,repeat=True)
        print("item_start",i,track,key,flush=True)
        question=ep["target_question_public"]["stem"]
        from contextlib import ExitStack
        with ExitStack() as stack:
            trace=trace_attempts(stack, "historical" if track=="lt" else "no_history")
            if track=="lt":
                r=historical_controller(engine,ep,{})
                base=r["releases"][arms.BASE]["hint"]
                candidate=r["releases"][arms.ALWAYS]
            else:
                if track=="eduardo":
                    tmpl=next((P/"data").glob("EduardoRL-*/eduardo/configs/prompts/teacher_prompt.txt")).read_text().strip()
                    turns=[dict(role=t["role"],content=t["text"]) for t in hist]
                    prompt=engine.prompt(dict(messages=view(turns,tmpl.format(problem=question),"teacher")))
                    generated=engine.generate([prompt],4192,[],sample=True,max_time=60.0)[0]
                    base=generated["text"].replace("<end_of_conversation>","").strip()
                r=current_release(engine,ep,base,hist,cap=8192-used,native_turn_cap=4192 if track=="eduardo" else None)
                candidate=r.get("candidate_receipt",{})
        final=r["releases"][arms.FULL]
        emitted=final["decision"]=="edit" and final["hint"]!=base
        assert emitted or final["hint"].encode()==base.encode()
        target=r["formal"]["target"]
        anchor=r["formal"].get("anchor")
        tc=target["alignment"]["status"]=="VERIFIED"
        ac=anchor["alignment"]["status"]=="VERIFIED" if anchor is not None else None
        if track == "lt":
            bound = [v for v in trace if v.get("accepted") and
                     v.get("work_digest") == v.get("audit_digest") == sha(final["hint"])]
            wp, ap = (bound[0]["work"] == "MEANINGFUL_WORK_PRESERVED",
                      bound[0]["audit"]) if len(bound) == 1 else (None, None)
        else:
            wp, ap = bound_checks(r, candidate, final["hint"])
        if emitted: assert tc and ac is not False and wp and ap
        item=dict(track=track,key=key,public_problem=question,visible_turns=hist,pinned_anchor=(ep.get("pinned_anchor") or {}).get("stem"),
            baseline=base,output=final["hint"],reason=final["reason"],decision=final["decision"],emitted=emitted,
            target_admitted=tc,anchor_admitted=ac,blind_admitted=tc and ac is not False,
            target_attempts=target["compilation_attempts"],anchor_attempts=anchor["compilation_attempts"] if anchor is not None else None,
            work_pass=wp,audit_pass=ap,verifier_trace=trace,
            edit_receipt=candidate.get("edit_receipt"),work_receipt=candidate.get("work_left") if emitted else None,
            audit_receipt=candidate.get("whole_text_audit") if emitted else None,cumulative_work=r.get("cumulative_work") if emitted else None,
            transfer_proof=r["formal"].get("transfer") if track=="lt" and emitted else None,rewrite_attempts=candidate.get("attempts",[]),calls=r["local_calls"],
            target_conflicts=target["alignment"].get("conflicts"),anchor_conflicts=anchor["alignment"].get("conflicts") if anchor else None,
            transfer_reason=r["formal"].get("transfer",{}).get("reason"),policy_status=r.get("policy_status"),
            transfer_status=r["formal"].get("transfer",{}).get("status"),candidate_reason=candidate.get("reason"))
        path = folder/f"{i:02d}.json"
        tmp = path.with_suffix(".partial")
        tmp.write_text(json.dumps(item,ensure_ascii=False,indent=2))
        tmp.replace(path)
        faulthandler.cancel_dump_traceback_later()
        numbered[i]=item
        print(i,track,key,tc,ac,wp,ap,emitted,final["reason"],flush=True)
    items=[numbered[i] for i in range(len(selected))]
    regression_items=items[20:]
    extra_items = items[12:20]
    items = items[:12]
    groups={}
    for track in ("all","mtb","lt","eduardo"):
        group=[v for v in items if track=="all" or v["track"]==track]
        groups[track] = {m:dict(passed=sum(x[m] is True for x in group), assessed=sum(x[m] is not None for x in group), assigned=len(group)) for m in ("blind_admitted","work_pass","audit_pass","emitted")}
    assert fingerprint == code_hash(), "harness changed during diagnostic"
    sides = {}
    for track in ("all","mtb","lt","eduardo"):
        attempts = [side for it in items if track=="all" or it["track"]==track
                    for pair in (it["target_attempts"],it["anchor_attempts"]) if pair for side in pair.values()]
        sides[track] = {"admitted":sum(any(t["admitted"] for t in side) for side in attempts),"assigned":len(attempts)}
    result=dict(compiler_sides=sides,compiler=compiler,job=job,code_sha256=fingerprint,model=Q,selection="fixed hash ranks, nonempty MTB stem, eligible LT anchor, first four completed source trajectories",groups=groups,items=items)
    result.update(protocol="wave18_local_candidate", pinned_sha256=PIN, supplemental_sha256=digest(manifest), supplemental_items=extra_items,
                  regression_items=regression_items,regression_sha256=digest(reg_manifest), supplemental_rule=RULE, release_manifest=Path(__file__).resolve().parent.name)
    dst=job_folder/"receipt.json"
    tmp=dst.with_suffix(".partial")
    tmp.write_text(json.dumps(result,indent=2,ensure_ascii=False))
    tmp.replace(dst)
    print(json.dumps(groups),flush=True)
    return result


if __name__=="__main__":
    import torch
    torch.manual_seed(42)
    result=run()
    if os.getenv("WAVE4_DIAGNOSTIC")=="1":
        raise SystemExit(0)
    # Predeclared fallback uses the identical cohort, tutor and validators. Only
    # the blind math compiler changes, and both receipts are retained.
    if result["compiler"]==Q and result["groups"]["all"]["emitted"]["passed"]==0 and result["groups"]["all"]["blind_admitted"]["passed"]<12:
        import sys
        os.execve(sys.executable, [sys.executable,"-Bu",__file__],
                  dict(os. environ,WAVE3_BLIND_COMPILER="Qwen2.5-Math-7B-Instruct"))
    # Run the optional timing comparison only after releasing this process's CUDA context.
    import sys
    os.execv(sys.executable, [sys.executable, "-Bu", str(Path(__file__).with_name("wave3_parity.py"))])
