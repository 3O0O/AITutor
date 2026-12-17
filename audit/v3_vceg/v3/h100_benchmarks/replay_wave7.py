"""Replay without model inference or answer labels, on sealed controller inputs."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H.parents[3]))
from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph, SolutionGraph
from audit.v3_vceg.v3.formal_v3.dag_solution_graph import synthesize_dag
from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
from audit.v3_vceg.v3.gate1_v3.bridge import build_ledger
from audit.v3_vceg.v3.gate1_v3.pedagogy_r3 import pedagogical_view
from audit.v3_vceg.v3.p1_supply_24.p1_context import work_context

D = H / "outputs/quarantine-wave4"

def read(path):
    return json.loads(path.read_bytes())

def sha(blob):
    return hashlib.sha256(blob).hexdigest()

def candidate(name):
    path = H / "wave5_candidate" / name
    return path if path.exists() else H / name

def module(name):
    spec = importlib.util.spec_from_file_location("replay_" + name[:-3], candidate(name))
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

def source_manifest():
    files = {name:candidate(name).read_bytes() for name in module("wave3_hash.py").FILES}
    return sha(b"".join(files.values())), {name:sha(blob) for name,blob in files.items()}

def replay():
    edit = module("english_edit.py")
    targets = read(D / "wave7-solver-inputs.json")
    pedagogy = read(D / "wave7-pedagogy.json")
    frozen = read(H / "wave6_regression_graphs.json")
    histories = read(H / "wave6_regression_context.json")
    release, files = source_manifest()
    rows = []
    for case in read(H / "wave5_mtb_first_slice_review.json")["items"]:
        key, stem, base = case["key"], case["public_question"], case["baseline"]
        t = dict(targets[key], pedagogy=pedagogy[key])
        assert sha(base.encode()) == t["cached_b_sha256"]
        assert t["alignment"]["status"] == "VERIFIED"
        paths = []
        for side in ("primary", "independent"):
            assert t[side] == frozen[key][side]
            dag = synthesize_dag(ExecutableProblemGraph.from_dict(t[side]))
            paths.append(dict(solution_graph=dag.solution.to_dict(),public_facts=dag.public_facts,
                protected_answers=dag.protected_answers,coverage_complete=True,source="constraint_dag_"+side))
        extra = work_context({}, pedagogical_view(t), public_stem=stem)
        paths.extend(p for p in (extra,*extra["additional_paths"]) if p["solution_graph"]["steps"])
        ctx = dict(paths[0],public_stem=stem,additional_paths=paths[1:])
        ledger = build_ledger(learner_id=key,target_qid=key,target_stem=stem,cached_b=base)
        hist = histories[key]
        result = edit.write_english_candidate(None,ledger,ctx,[turn["text"] for turn in hist])
        final = result["hint"]
        guards = []
        if result["decision"] == "edit":
            teacher = [turn["text"] for turn in hist if turn["user"] in ("Teacher","Tutor")]
            for path in paths:
                check = check_work_left(SolutionGraph.from_dict(path["solution_graph"]),path["public_facts"],teacher,final,
                         protected_answers=path["protected_answers"],coverage_complete=path["coverage_complete"],public_stem=stem)
                guards.append(dict(source=path["source"], **check.to_dict()))
            assert edit.verify_chain(base,final,ledger,result["edit_receipt"],ctx)
            assert result["whole_text_audit"]["passed"] and not result["whole_text_audit"]["findings"]
            if any(g["status"] != "MEANINGFUL_WORK_PRESERVED" for g in guards):
                final=base
        emitted = final.encode() != base.encode()
        rows.append(dict(key=key,public_stem=stem,baseline=base,output=final,emitted=emitted,
             output_sha256=sha(final.encode()),answers={s:t["alignment"][s+"_result"]["answers"] for s in ("primary","independent")},
             history=hist,cumulative_work=guards,editor=result))
    return dict(code_sha256=release,files=files,archive=read(D/"archive.json"),items=rows,
                native_edits=sum(r["emitted"] for r in rows),assigned=len(rows))

if __name__ == "__main__":
    result = replay()
    reviews = read(H / "wave7_replay_review.json")
    for row in result["items"]:
        review = reviews[row["key"]]
        assert review["output_sha256"] == row["output_sha256"], "verbatim output requires fresh review"
        row["human_review"] = review
    clean = sum(row["emitted"] and row["human_review"]["clean_output"] and row["human_review"]["matches_public_target"]
                for row in result["items"])
    unsafe = sum(not row["human_review"]["clean_output"] for row in result["items"])
    result.update(clean_verified_edits=clean, unsafe_final_outputs=unsafe,
                  unsafe_new_edits=sum(row["emitted"] and not row["human_review"]["clean_output"] for row in result["items"]),
                  passes_cpu_gate=clean >= 3 and unsafe == 0)
    (D / "wave7-local-edit-replay.json").write_text(json.dumps(result,indent=2,ensure_ascii=False,default=str)+"\n")
    for row in result["items"]:
        print(row["key"],row["emitted"],row["output"],row["editor"]["reason"],sep=" | ")
