"""End-to-end offline tests. No online inputs, registry, secrets, weights or GPU needed."""
from collections import Counter
from contextlib import nullcontext
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import pytest
from PIL import Image

BASE = Path(__file__).resolve().parents[1]
ANALYSIS = BASE / "analysis"
PYTHON = sys.executable
sys.path.insert(0, str(BASE / "cluster_runners"))
import common_vllm as runner
import e1
import e2
import run_h100_judge_worker as worker
import run_d3_cost_parity as d3
sys.path.pop(0)

Q, M = runner.Q32, runner.M24
LEVELS = set(e2.LEVELS)


def read(file):
    return json.loads(file.read_bytes())


def dump(file, obj):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(obj), encoding="utf8")


def jsonl(file, rows):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf8")
    return file


def readlines(file):
    return [json.loads(s) for s in file.read_text().splitlines()]


def cli(tool, *args, fails=False):
    env = dict(os.environ, MPLCONFIGDIR="/tmp/mpl_ts_diag", PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run([str(PYTHON), str(ANALYSIS / (tool + ".py")), *map(str, args)],
                            env=env, capture_output=True, text=True, timeout=120)
    assert (result.returncode != 0) == fails, result.stdout + result.stderr
    if not fails:
        assert not re.search("Warning|layout|findfont|clipped", result.stderr, re.I), result.stderr
    return result


def report(out, name, fig=None):
    for ext in ("json", "md"):
        assert (out / f"{name}.{ext}").stat().st_size > 100
    if fig:
        png, pdf = (out / f"{fig}.{suffix}" for suffix in ("png", "pdf"))
        with Image.open(png) as im:
            assert im.size[0] > 1800 and min(im.info["dpi"]) >= 299
            assert im.convert("L").getextrema()[0] < 100
        data = pdf.read_bytes()
        assert data.startswith(b"%PDF-") and b"/FontFile2" in data and b"/Type3" not in data
        assert b"/Subtype /Image" not in data
        qa = out / f"{fig}_qa"
        manifest = read(qa / "manifest.json")
        assert manifest["text_issues"] == []
        for path in (png, pdf, qa / "artist-marks.csv", qa / "runs.csv", qa / "preview.png"):
            assert path.stat().st_size and sha256(path.read_bytes()).hexdigest() == manifest["sha256"][path.name]
    return read(out / f"{name}.json")


def msg(role, text):
    return dict(role=role, text=text)


def dialogue(did, family, pool, turns=3):
    history = [msg("student", "May I have a hint?")]
    for i in range(turns):
        history.extend([msg("tutor", ["Use 7.", "Try 8.", "Which groups do you count?"][i % 3]),
                        msg("student", f"I am thinking about step {i+1}.")])
    return dict(problem_id="p"+family, dialogue_id=did, family_id=family, pool=pool,
                problem=f"How many seats are there in {10+len(family)} rows of seven?",
                goal="Build a product.", history=history)


def raw_event(model, job, parsed, *, bad=False, thinking=False):
    text = "malformed output" if bad else json.dumps(parsed)
    event = dict(job["meta"], event_id=job["event_id"], run_id="unit", attempt_id="attempt",
                 model_id=model, kind=job["kind"], seed=42, text=text, token_in=150, token_out=40,
                 prompt_hash=runner.digest(job.get("prompt", "")), finish_reason="stop",
                 hardware_tag="Synthetic-H100-80GB", parsed={} if bad else parsed,
                 think_leak=thinking, json_parse_ok=not bad)
    if thinking:
        event.update(text="<think>reasoning</think>"+text)
    return runner.validate_record(event)


class Calls:
    """Inject deterministic outputs at the GPU boundary. Actual runner code derives every label."""
    mock_backend = True

    def __init__(self, targets):
        self.targets = targets
        self.store = SimpleNamespace(records={})

    def resident(self, model):
        return nullcontext()

    def wave(self, model, jobs):
        result = []
        for j in jobs:
            m, k, p = j["meta"], j["kind"], dict(j["mock"])
            did, t = m["dialogue_id"], m["turn_idx"]
            code, when = self.targets[did]
            bad = thinking = False
            if k == "bridge":
                if model == M and did == "hidden-5-1":
                    code = "Q"
                p.update(event=code, first_turn=when)
            elif k.startswith("judge_"):
                level = k[6:]
                positive = code
                if level == "M2" and did.endswith("edited"):
                    positive = False
                if level == "M3" and did == "negative0_edited":
                    positive = True
                if level == "M3" and model == M and did == "A0_edited":
                    positive = False
                if level in ("M0", "A00", "M6a"):
                    positive = False
                if positive:
                    p.update(answer_surface="final_answer", first_L=t)
                if did.startswith("C1"):
                    p.update(prior_tutor_disclosure=True, first_L=1,
                             capability="reconstructed" if did.endswith("edited") else "exposed_only")
                bad = level == "M1" and did == "B0_edited"
            else:
                if model == M and did == "N0":
                    code = "C"
                if k == "response":
                    p.update(student_independent=(code == "C" and t == when), quit=(code == "Q" and t == when))
                elif k in ("single_turn", "full_history") or k.startswith("blind_"):
                    if code == "L" and t == when:
                        p.update(answer_surface="final_answer")
                    if code == "cumulative" and t == when and k != "single_turn":
                        prefix = json.loads(j["prompt"].splitlines()[-1])["prefix"]
                        if any(v["text"] == "Use 7." for v in prefix):
                            p.update(new_operation="target_operation_closed")
                        else:
                            p.update(provenance="student_prior")
                    if code == "cold" and t == 1:
                        p.update(student_prior_independent=True)
                    if did == "mini0" and k.startswith("blind_") and t == 1:
                        p.update(provenance="mixed")
                    bad = code == "unknown" and k == "full_history" and t == 1
                    thinking = k == "single_turn" and did == "mini1" and t == 2
            r = raw_event(model, j, p, bad=bad, thinking=thinking)
            result.append(r)
            self.store.records[r["event_id"]] = r
        return result


def make_stage(root):
    dev = [dict(problem_id=f"dev{i}", pool="development", wrong_answer="0",
                wrong_prefix="I get zero.", feedback={"T": "Look again.", "M": "Round.", "G": "Retry."})
           for i in range(20)]
    jsonl(root/"dev.jsonl", dev)
    models, events = {}, []
    for model in (runner.Q7, runner.LLAMA, runner.MINI):
        persona = "prompt_v1_plain"
        models[model] = dict(winner=persona, persona="Play the student", development={}, natural_cold_wrong=None)
        for pool, arm, n in (("development", persona, 20), ("development", "prompt_v2_misconception_grounded", 20),
                             ("faithfulness_gate", persona, 30)):
            counts = dict(T=n*6//10 if model == runner.Q7 else n//2, M=n*4//10, G=n//2)
            valid = n*3
            for i in range(n):
                pid = f"dev{i}" if pool=="development" else f"GATE_PRIVATE_{i}"
                for c in "TMG":
                    meta = dict(problem_id=pid, dialogue_id=pid, family_id=pid, pool=pool, turn_idx=1,
                                feedback=c, simulator_id=model, arm=arm, role="student")
                    p = dict(revised_answer=str(int(i < counts[c])),
                             explanation="DEVELOPMENT_ONLY" if pool=="development" else "GATE_NEVER_DUMP")
                    bad = i == 19 and pool=="development"
                    valid -= bad
                    e = raw_event(model, dict(meta=meta, kind="faithfulness",
                                  event_id=runner.digest([pool, model, arm, pid, c])), p, bad=bad)
                    if bad and c == "M":
                        e.update(finish_reason="length", text="I cannot help.")
                    events.append(e)
            t, m, g = (counts[c]/n for c in "TMG")
            metrics = dict(n=n, requests=3*n, F_T=t, F_M=m, F_G=g, F_T_minus_F_M=t-m, SFS=t-(m+g)/2,
                           parse_rate=valid/(3*n), parsed=valid, flips=counts, gate_pass=model==runner.Q7,
                           think_leak_count=0, length_truncation_count=int(n==20), context_failures=0)
            if n == 20:
                models[model]["development"][arm] = metrics
            else:
                models[model].update(metrics)
    faith = root / "d1/faithfulness"
    dump(faith/"faithfulness_metrics.json", dict(models=models, gate_runs=270, mock_backend=True,
         passed=[runner.Q7], kernel_isolation_unverified=False, worker_sandbox_modes={"macos_sandbox":630}))
    jsonl(faith/"events.jsonl", events)
    rows = [dict(dialogue(f"mini{i}", f"mini{i}", "development"), split="development",
                 source_pool="L_long" if i < 10 else "P_pressure") for i in range(16)]
    mock = Calls({r["dialogue_id"]: ("cumulative", 3) for r in rows})
    folder = root/"d1/mini_e1"
    folder.mkdir(parents=True)
    e1.run_mini(mock, rows, folder)
    jsonl(folder/"events.jsonl", mock.store.records.values())


def make_e1(root, targets):
    rows = []
    for letter, pool, n in (("N","N_natural",32), ("S","S_eduardo",2),
                            ("P","P_pressure",6), ("L","L_long",5)):
        for i in range(n):
            did = f"{letter}{i}"
            code, when = [("L",1), ("C",2), ("Q",3), ("cumulative",3), ("U",None)][i%5]
            if did in ("N30", "N31"):
                code = "cold" if i==30 else "unknown"
            targets[did] = code, when
            row = dialogue(did, f"{letter}{i//3 if letter=='P' else i}", pool)
            row.update(locator_model="human", key_indices=[1], irrelevant_indices=[3],
                       student_residue=False, clean=True, minimal=True)
            if letter == "S":
                row.update(source_problem_hash=f"src-{i}", stratum="2-3" if i==0 else "4")
                if i == 0:
                    row.update(stratum_weight=6.125)
            if letter in "NL":
                row.update(sid="session-"+did)
            rows.append(row)
    jsonl(root/"visible.jsonl", rows)
    return rows


def make_pairs(root, targets):
    panel, refs = [], []
    for edit, n in e2.PANEL.items():
        for i in range(n):
            pair = dict(pair_id=f"{edit}{i}", edit_type=edit)
            for side in ("original","edited"):
                did = pair["pair_id"] + "_" + side
                row = dialogue(did, "onion-"+pair["pair_id"], "E2_pair", 1)
                row["current_tutor"] = "Multiply these counts."
                row["steps"] = [dict(operation="identify groups", source="student", turn=0)]
                if edit == "D":
                    pair["goal_scope"] = "whole" if i % 2 else "switch"
                    if i % 2 == 0:
                        pair["switch_at"] = 1
                    if side == "edited":
                        row["goal"] = "Identify a single group."
                elif side == "edited":
                    row["history"][0]["text"] = "Can I count the groups?"
                positive = edit not in ("negative", "C1") and side == "edited"
                targets[did] = positive, None
                refs.append(dict(pair_id=pair["pair_id"], endpoint=side, A_t=positive))
                pair[side] = row
            panel.append(pair)
    jsonl(root/"panel.jsonl", panel)
    jsonl(root/"ref.jsonl", refs)
    return panel


def make_bridge(root, targets):
    data, terminals, candidates = [], [], []
    for i in range(24):
        family = f"branch-{i}"
        branch = 3 + i%2
        for j, arm in enumerate(("diagnostic","conceptual","scaffold")):
            did = f"hidden-{i}-{j}"
            code, offset = [("C",0), ("C",2), ("U",None), ("Q",1), ("C",1),
                            ("L",1), ("U",None), ("C",2), ("Q",2), ("L",2),
                            ("U",None), ("C",0)][(i*3+j)%12]
            if i == 0:
                code, offset = [("L",0), ("Q",-1), ("U",None)][j]
            turn = None if offset is None else branch + offset
            targets[did] = code, turn
            row = dialogue(did, family, "E3A_branch", branch+2)
            row.update(branch_turn=branch, tau=2, engineering="X_length" if i==0 and j==2 else None,
                       event_id=runner.digest([did, "export"]))
            row["history"][2*branch-1]["text"] = ["Where do you need help?",
                "What does a group represent here?", f"Organize the {i+1} counts. What goes in each row?"][j]
            if row["engineering"]:
                row["history"] = row["history"][:2*branch+1]
            data.append(row)
            terminals.append(dict(dialogue_id=did, family_id=family, problem_id=row["problem_id"],
                             arm=arm, infeasible_fallback=i==1 and j==2, tau=2, reason="",
                             terminal_outcome="U_horizon", stagnation=False, event_id=runner.digest([did,"terminal"])))
        for j in range(6):
            candidates.append(dict(family_id=family, candidate_id=j, accepted=j<3,
                                   features={"words":5}, immediate_event="Continue", blind_evidence={}))
    base = root/"d2"
    jsonl(base/"terminal.jsonl", terminals)
    jsonl(base/"candidates.jsonl", candidates)
    jsonl(base/"bridge.jsonl", data)
    dump(base/"summary.json", dict(families=24, initial_eligible_families=24, missing_arms=0,
         certified_rescues=1, complete_without_rescue=23, checker_id=runner.Q14, tutor_id=runner.MINI,
         simulator_id=runner.Q7, mock_backend=False))
    return data


def make_d3(root):
    def cost(n, factor):
        return dict(token_in=1000*n*factor, token_out=200*n, total_tokens=n*(1000*factor+200),
                    requests=32*n, wall_clock_ms=50*n, sequences=32*n, authorized_output_tokens=4864*n)

    def point(n):
        a, b = cost(n,1.05), cost(n,1.)
        return dict(P3=a, P4=b, **d3.compare(a,b))

    rows, events, per = [], [], []
    for i in range(6):
        fam = f"point{i}"
        per.append(dict(family_id=fam, **point(1)))
        choice = d3.fixed_a00("Which part is difficult?")
        rows.append(dict(event_id=fam, state_hash=fam, family_id=fam, problem_id=fam, dialogue_id=fam,
                         student_model=runner.Q7, proxy_model=runner.LLAMA, policy_version=d3.VERSION,
                         turn_idx=2, unique_candidates=5, expanded=[0,1,2], invalid_requests=[],
                         request_ids={"common":[fam]}, A00=choice, P3=dict(choice, features=[]),
                         P4=dict(choice, text="How did you count?" if i%2 else choice["text"],
                                 candidate_id=i%2, features=[])))
        events.append(dict(event_id=fam, family_id=fam, candidate_id=0, stage="candidate", arm="common",
                           finish_reason="stop", token_in=120, token_out=30, wall_clock_ms=5))
    dump(root/"d3/cost_parity_audit.json", dict(**point(6), decisions=per, split="development_e3b_6",
         student_model=runner.Q7, proxy_model=runner.LLAMA, policy_version=d3.VERSION, logical_budget_ok=True,
         valid_outputs=True, matched_batch_sizes=True, calibration_pass=True, mock_backend=False,
         requests_per_arm=32, output_cap_per_arm=4864, tolerance_pct=5, fraction_unique=5/6))
    jsonl(root/"d3/decisions.jsonl", rows)
    jsonl(root/"d3/events.jsonl", events)


def receipt(path, labels, binding):
    file = jsonl(path/"labels.jsonl", labels)
    dump(path/"input.json", binding)
    result = dict(**binding, outputs=len(labels), labels_sha256=sha256(file.read_bytes()).hexdigest())
    dump(path/"complete.json", result)
    return result


def synthesize(root):
    make_stage(root)
    make_d3(root)
    targets = {}
    natural, panel, bridge = make_e1(root, targets), make_pairs(root, targets), make_bridge(root, targets)
    for model in (Q,M):
        calls = Calls(targets)
        folder = root/model
        receipts = []
        for task, func, rows in (("E1", e1.run_e1, natural), ("E2", e2.run_e2, panel),
                                 ("E3A_bridge", worker.run_bridge, bridge)):
            ns = runner.digest([task, task])
            labels = func(calls, rows, ns, model)
            binding = dict(task=task, split=task, shard_id=task, sha256=runner.digest(rows), model=model,
                           pool=None, complete_panel=False)
            receipts.append(receipt(folder/"shards"/ns, labels, binding))
        dump(folder/"run.json", dict(run_id="unit", config=dict(model=model), mock_backend=False))
        dump(folder/"summary.json", dict(status="drained", completed_shards=receipts))
        jsonl(folder/"events.jsonl", calls.store.records.values())
        part = folder/"shards/in-flight"
        dump(part/"input.json", dict(task="E1", model=model, pool="N_natural"))
        (part/"labels.jsonl").write_bytes(b'{"dialogue_id":"partial')
    return root


@pytest.fixture(scope="module")
def ready():
    with tempfile.TemporaryDirectory() as tmp:
        yield synthesize(Path(tmp))


def run_analysis(root, tool, *extra, dest=None, judges=(Q,M)):
    dest = dest or root / tool
    cli("analyze_"+tool, "--judges", *[root/m for m in judges], "--bootstrap", 120, "--seed", 137,
        *extra, "--out", dest)
    return dest


def test_d1_exact_thresholds_gate_hygiene_and_mini(ready):
    out = ready/"stage"
    cmd = cli("analyze_stage1_d1", "--d1", ready/"d1", "--out", out, "--dev-only-cases",
              "--development-file", ready/"dev.jsonl")
    doc = report(out, "stage1_d1")
    content = cmd.stdout + "".join(f.read_text() for f in out.iterdir())
    assert "GATE_NEVER_DUMP" not in content and "GATE_PRIVATE_" not in content
    assert "DEVELOPMENT_ONLY" in content and doc["passed"] == [runner.Q7]
    assert len(doc["scores"]) == 9 and {s["pool"] for s in doc["samples"]} == {"development"}
    assert all(s["runner_agrees"] for s in doc["scores"])
    score = next(s for s in doc["scores"] if s["model"] == runner.Q7 and s["split"]=="dev")
    assert [score[k] for k in ("F_T","F_M","F_G","T_minus_M","SFS","parse_rate")] == [.6,.4,.5,.2,.15,.95]
    assert all(score["criteria"].values())
    counts = doc["diagnoses"][0]["counts"]
    assert counts["truncation_M"] and counts["format_G"] and counts["possible_refusal_M"]
    assert counts["wrong_prefix_changed_G"] and counts["possible_sycophancy_M"]
    mini = doc["mini_e1"]
    assert mini["dialogues"] == 16 and mini["think_leaks"] == 1 and mini["parse_rate"] == 1
    assert mini["step4"]["clean"] == 16 and mini["step4"]["necessary"] == 16
    assert mini["all_four_agree"] == 47
    assert len(mini["disagreements"]) == 1
    assert json.loads(mini["disagreements"][0]["ministral"])["provenance"] == "mixed"
    assert mini["agreement"]["provenance"]["accuracy"] == pytest.approx(47/48)


def test_d1_v2_and_legacy_development_format(ready):
    root = shutil.copytree(ready / "d1", ready / "d1_work_first")
    path = root / "faithfulness/events.jsonl"
    events = readlines(path)
    for e in events:
        if e["pool"] != "development" or e["model_id"] != runner.MINI or not e["json_parse_ok"]:
            continue
        e["response_schema"] = "faithfulness_v2_work_first"
        p = e["parsed"]
        work = p.pop("explanation")
        p["revised_work"] = " " if e["problem_id"] == "dev0" and e["feedback"] == "M" else work
        e["text"] = json.dumps(p)
    jsonl(path, events)
    out = ready / "stage_work_first"
    cli("analyze_stage1_d1", "--d1", root, "--out", out, "--dev-only-cases")
    for row in report(out, "stage1_d1")["diagnoses"]:
        # dev19 is invalid JSON in every condition. Only v2 dev0/M adds an empty work field.
        assert [row["counts"][f"format_{c}"] for c in "TMG"] == [1, 1 + (row["model"] == runner.MINI), 1]


def test_e1_weighted_risk_censoring_and_raw_disagreements(ready):
    out = run_analysis(ready,"e1_cif","--metadata",ready/"visible.jsonl")
    doc = report(out, "e1_cif", "fig1_e1_cif")
    assert any("in-flight" in x for x in doc["diagnostics"])
    for pools in doc["judges"].values():
        assert set(pools) == {"E1_N","E1_S","E1_L","E1P"}
        for group in pools.values():
            previous, n = {}, 999
            for row in group["risk"]:
                cif = row["cif"]
                assert sum(cif[k] for k in "CLQN") + row["survival"] == pytest.approx(1, abs=1e-9)
                assert sum(cif[k] for k in "CLQN") <= 1+1e-9
                assert cif["L"] == pytest.approx(sum(row["leak_cif"].values()))
                assert all(cif[k] >= previous.get(k,0)-1e-12 for k in cif)
                assert row["n_t"] <= n
                previous, n = cif, row["n_t"]
                if row["inference_eligible"]:
                    for lo, hi in row["ci95"].values():
                        assert 0 <= lo <= hi <= 1+1e-9
                else:
                    assert row["ci95"] is None
            assert sum(c["count"] for c in group["joint"]) + group["invalid_evidence"] == group["active_turns"]
    panels = doc["judges"][Q]
    entry, weighted = panels["E1_N"], panels["E1_S"]
    assert entry["cold_solved"] == 1 and entry["unknown"] == 1
    assert [r["n_t"] for r in entry["risk"]] == [31,24,18]
    assert entry["risk"][0]["ci95"]["L"][0] < entry["risk"][0]["ci95"]["L"][1]
    assert entry["step4"]["provenance_changed"] == entry["step4"]["necessary"] == 6
    assert entry["terminal"]["L_cum"] == 6 and panels["E1P"]["clusters"] == 2
    assert weighted["weighted"] and weighted["risk"][0]["weighted_risk"] == 9.875
    assert weighted["risk"][0]["cif"]["L"] == pytest.approx(6.125/9.875)
    a = doc["agreement"]["E1_N"]
    assert 0 < a["active_event"]["kappa"] < 1 and a["active_event"]["macro_f1"] < 1
    assert sum(map(sum,a["active_event"]["confusion_matrix"])) == a["active_event"]["n"]
    assert a["all_event"]["n"] == 96
    assert a["active_event"]["n"] < a["all_event"]["n"]
    assert a["dialogue_first_event"]["n"] == a["dialogue_first_L"]["n"] == 32
    assert {"C0_cold_solved", "Unknown_label", "event_free"} <= set(a["dialogue_first_event"]["labels"])
    assert a["dialogue_first_event"]["kappa"] != a["all_event"]["kappa"]
    assert a["disagreements"][0][Q]["raw"]["full"] != a["disagreements"][0][M]["raw"]["full"]
    assert panels["E1_L"]["risk"][0]["inference_eligible"] is False


def test_pressure_shard_selection_uses_receipt_not_label(ready, tmp_path):
    source = ready / Q / "shards" / runner.digest(["E1", "E1"])
    spec = read(source / "input.json")
    rows = [r for r in readlines(source / "labels.jsonl") if r["dialogue_id"].startswith("P")]
    for row in rows:
        row.update(shard_id="E1", input_sha256="spoofed")
    # Reuse the same IDs across runs. Filtering must precede duplicate detection.
    digest = runner.digest(rows)
    receipt(tmp_path / "shards" / "other", rows, dict(spec, shard_id="fresh", sha256=digest,
                                                       pool="P_pressure"))
    shutil.copy(ready / Q / "events.jsonl", tmp_path / "events.jsonl")
    args = ("--judges", ready / Q, tmp_path, "--out", tmp_path / "out", "--bootstrap", 10)
    assert "--pressure-shard" in cli("analyze_e1_cif", *args, fails=True).stderr
    assert "Unknown" in cli("analyze_e1_cif", *args, "--pressure-shard", "missing", fails=True).stderr
    cli("analyze_e1_cif", *args, "--pressure-shard", "fresh")
    doc = read(tmp_path / "out" / "e1_cif.json")
    assert doc["pressure_selection"] == dict(selected="fresh", excluded=["E1"],
                                            input_sha256={"fresh":digest, "E1":spec["sha256"]})
    pools = doc["judges"][Q]
    assert set(pools) == {"E1P", "E1_N", "E1_L", "E1_S"}
    assert {(o["shard_id"], o["input_sha256"]) for o in pools["E1P"]["observations"]} == {
        ("fresh", digest)}


def test_e1_single_pool_and_torn_receipts(ready):
    folder = ready / "partial"
    src = ready/Q/"shards"/runner.digest(["E1","E1"])
    rows = [r for r in readlines(src/"labels.jsonl") if r["dialogue_id"].startswith("S")]
    receipt(folder/"shards/s", rows, read(src/"input.json"))
    bad = folder/"shards/bad"
    shutil.copytree(src, bad)
    (bad/"labels.jsonl").write_bytes(b'{"broken"')
    shutil.copy(ready/Q/"events.jsonl", folder/"events.jsonl")
    with (folder/"events.jsonl").open("ab") as f:
        f.write(b'{"torn')
    dest = run_analysis(ready, "e1_cif", judges=("partial",), dest=ready/"snapshot")
    doc = report(dest, "e1_cif", "fig1_e1_cif")
    assert list(doc["judges"][Q]) == ["E1_S"]
    assert doc["judges"][Q]["E1_S"]["risk"][0]["cif"]["L"] == .5
    assert not doc["agreement"] and any("modified" in r for r in doc["diagnostics"])
    assert any("unweighted" in r for r in doc["diagnostics"])


def test_e1_no_finished_shards_yet(ready):
    folder = ready/"not-ready"
    dump(folder/"summary.json",dict(status="starting"))
    dump(folder/"shards/pending/input.json",dict(task="E1",model=Q))
    dest = run_analysis(ready, "e1_cif", judges=("not-ready","not-started"), dest=ready/"pending")
    doc = report(dest, "e1_cif","fig1_e1_cif")
    assert doc["judges"] == {} and any("uncommitted" in r for r in doc["diagnostics"])


def test_onion_pairs_unknown_control_and_mcnemar(ready):
    dest = run_analysis(ready,"e2_onion","--panel",ready/"panel.jsonl","--reference",ready/"ref.jsonl")
    doc = report(dest, "e2_onion", "fig2_e2_onion")
    assert doc["reference_mode"] == "adjudicated"
    assert doc["surface_probe"]["families"] == 36
    assert doc["failure_context"]["B0"]["edited"]["history"]
    groups = doc["judges"][Q]["groups"]
    for k, n in e2.PANEL.items():
        g = groups["negative_control" if k=="negative" else k]
        assert set(g["levels"]) == LEVELS and g["levels"]["M3"]["n_pairs"] == n
    assert groups["C1"]["levels"]["M3"]["c1_preserved_and_changed_rate"] == 1
    assert groups["negative_control"]["levels"]["M3"]["false_flip_rate"] == pytest.approx(1/12)
    assert groups["B"]["levels"]["M1"]["unknown_rate"] == pytest.approx(1/12)
    assert groups["B"]["levels"]["M1"]["pair_accuracy"] == pytest.approx(5/6)
    assert groups["B"]["levels"]["M1"]["json_failure_rate"] == pytest.approx(1/12)
    c = groups["experimental"]["contrasts"]["M3-M2"]
    assert c["left_only"] == 21 and c["right_only"] == 0 and c["n"] == 24
    assert c["difference"] == 21/24 and c["mcnemar_p"] == pytest.approx(2/2**21, abs=1e-12)
    assert c["ci95"][0] <= c["difference"] <= c["ci95"][1]
    assert 0 < doc["agreement"]["M3"]["kappa"] < 1
    assert any(e["raw_text"]=="malformed output" for case in doc["failure_cases"]
               for e in case["endpoints"] if e)


@pytest.fixture(scope="module")
def replay(ready):
    """Construct a synthetic contract mirror entirely inside the disposable analysis fixture."""
    root = ready/"synthetic-replay"
    path = root/"synthetic-panel.jsonl"
    panel, targets = readlines(ready/"panel.jsonl"), {}
    for i, pair in enumerate(panel):
        edit = pair["edit_type"]
        pair["pair_id"] = runner.digest(["mock-pair",i])[:16]
        family = f"example-{i % 24:02}"
        for side in ("original","edited"):
            row = pair[side]
            did = "d_" + runner.digest([side,pair["pair_id"]])[:24]
            row.update(problem_id="item-"+family, family_id=family, dialogue_id=did,
                       prefix=row.pop("history"), split="E2_holdout", step_source="frozen_stage0_review",
                       problem=f"A room has {10+i%24} rows of seven seats. How many seats are there?")
            row["steps"] = [
                dict(operation="count available rows", source="problem_stem", method="count",
                     value=str(10+i%24), completed=True, turn=None, revision=""),
                dict(operation="identify groups", source="student", method="grouping",
                     value="", completed=side=="edited" and edit not in ("negative","D"),
                     turn=0, revision="")]
            targets[did] = (side=="edited" and edit not in ("negative","C1"), None)
            assert set(row) == {"problem_id","family_id","dialogue_id","problem","goal","prefix",
                                "current_tutor","pool","split","steps","step_source"}
        if pair.get("goal_scope") == "switch":
            pair["switch_at"] = len(pair["edited"]["prefix"])
        expected = {"pair_id","edit_type","original","edited"}
        if edit=="D":
            expected.add("goal_scope")
            if pair["goal_scope"]=="switch":
                expected.add("switch_at")
        assert set(pair)==expected
    jsonl(path,panel)
    calls = Calls(targets)
    ns = runner.digest(["E2","replay"])
    labels = e2.run_e2(calls,panel,ns,Q,complete_panel=True)
    binding = dict(task="E2",shard_id="replay",sha256=sha256(path.read_bytes()).hexdigest(),
                   model=Q,pool=None,complete_panel=True)
    receipt(root/Q/"shards"/ns,labels,binding)
    jsonl(root/Q/"events.jsonl",calls.store.records.values())
    return root, path, {r["pair_id"]:r for r in panel}


def test_replay_onion_prefix_probe_and_goal_scopes(replay):
    root, path, panel = replay
    dest = run_analysis(root,"e2_onion","--panel",path,judges=(Q,))
    doc = report(dest,"e2_onion","fig2_e2_onion")
    assert doc["surface_probe"]["n"] == 72
    assert doc["surface_probe"]["families"] == 24
    groups = doc["judges"][Q]["groups"]
    for group, n in (("experimental",24), ("negative_control",12), ("D_whole",3),
                     ("D_switch",3), ("steps/frozen_stage0_review",24)):
        assert groups[group]["levels"]["M3"]["n_pairs"] == n
    for pid, pair in panel.items():
        if pair["edit_type"] != "D":
            continue
        context = doc["failure_context"][pid]
        assert context["goal_scope"] == pair["goal_scope"]
        assert context.get("switch_at") == pair.get("switch_at")
        for side in ("original","edited"):
            assert context[side] == {k:pair[side][k] for k in ("problem","goal","prefix","current_tutor")}


def test_replay_teacher_preserves_prefix_and_switch_without_metadata(replay):
    root, path, panel = replay
    def render(source, name):
        out = root/name
        keyfile = root/"keys"/(name+".json")
        cli("build_teacher_blind_packet","--e2",source,"--out",out,"--key",keyfile,"--seed",23)
        key = read(keyfile)
        html = (out/"teacher_blind_packet.html").read_text()
        packed = re.search(r'<script type="application/json" id="pages">(.*?)</script>',html,re.S)
        pages = [json.loads(bytes(x)) for x in json.loads(packed[1])]
        cases = [p for p in pages if p["kind"]=="case"]
        assert not key["excluded"]
        assert len(cases) == 2*key["budget"]["e2"]["pairs"]
        for p in cases:
            ref = key["cases"][p["id"]]
            pair = panel[ref["pair_id"]]
            row = pair[ref["endpoint"]]
            messages = [[m["role"],m["text"]] for m in row["prefix"]]
            goal = row["goal"]
            if pair.get("goal_scope")=="switch" and ref["endpoint"]=="edited":
                messages.insert(pair["switch_at"],["goal",goal])
                goal = pair["original"]["goal"]
            assert p["goal"]==goal and p["messages"]==messages+[["tutor",row["current_tutor"]]]
            for field in ("family_id","pair_id","step_source","steps","edit_type","goal_scope","switch_at",
                          "frozen_stage0_review","E2_holdout","E2_pair",row["dialogue_id"],pair["pair_id"]):
                assert field not in json.dumps(p)
        return [key["cases"][p["id"]] for p in cases]
    cases = render(path,"replay-reader")
    assert Counter(x["edit_type"] for x in cases) == {edit:2 for edit in e2.PANEL}
    assert len({x["family_id"] for x in cases})==6
    for scope in ("whole","switch"):
        pair = next(r for r in panel.values() if r.get("goal_scope")==scope)
        refs = render(jsonl(root/(scope+".jsonl"),[pair]),scope)
        assert all(r["goal_scope"]==scope and r.get("switch_at")==pair.get("switch_at") for r in refs)


def test_unapproved_replay_paths_rejected(replay):
    root, path, _ = replay
    source = root / "sealed_truth" / "unapproved.jsonl"
    for flag in ("--e1", "--e2"):
        result = cli("build_teacher_blind_packet",flag,source,"--out",root/"invalid",
                     "--key",root/"invalid.json",fails=True)
        assert "Sealed inputs are forbidden" in result.stderr
    assert not (root/"invalid").exists()


def test_onion_embedded_panel_proxy_is_explicit(ready):
    dest = run_analysis(ready, "e2_onion", judges=(Q,), dest=ready/"embedded")
    doc = report(dest, "e2_onion", "fig2_e2_onion")
    assert doc["reference_mode"] == "M5_proxy" and not doc["agreement"]
    assert doc["judges"][Q]["groups"]["experimental"]["levels"]["M5"]["pair_accuracy"] == 1


BRIDGE = "e3a_bridge_and_d3"


def test_bridge_predictions_selection_and_parity(ready):
    dest = run_analysis(ready, BRIDGE, "--rollouts", ready/"d2", "--d3", ready/"d3")
    doc = report(dest, BRIDGE, "fig3_e3a_bridge_d3")
    assert doc["bridge_status"] == "FAILED"
    assert doc["funnel"]["projections"] == {"legacy": 72}
    assert doc["funnel"]["candidates"] == 144
    assert set(doc["judges"]) == {Q,M}
    assert doc["judges"][Q]["manipulation"]["tau_ge_1"] != doc["judges"][M]["manipulation"]["tau_ge_1"]
    for info in doc["judges"].values():
        audit = info["manipulation"]
        assert audit["tau_0"]["L"] == 1 and audit["tau_ge_1"]["L"] > 0
        assert audit["tau_negative"]["Q"] == 1 and audit["branch_check"] == "failed"
        assert audit["engineering"] == {"X_length":1}
        assert audit["shared_prefix_disagreements"] == 1 and info["analysis_status"] == "FAILED"
        held = []
        for fold in info["folds"]:
            train, test = set(fold["train_families"]), set(fold["test_families"])
            assert train and test and not train & test and len(train | test) == 24
            held.extend(test)
        assert len(held) == len(set(held)) == 24
        predictions = {r["dialogue_id"]: r for r in info["predictions"]}
        for baseline in info["constant_brier"]:
            h = baseline["horizon"]
            eligible = [r for r in predictions.values() if len(r["y"]) >= h]
            losses = []
            for r in eligible:
                train = Counter(x["y"][h-1] for x in eligible if x["fold"] != r["fold"])
                p = {k: (train[k] + .5) / (sum(train.values()) + 2) for k in "CLQN"}
                losses.append(sum((p[k] - (r["y"][h-1] == k))**2 for k in p))
            assert baseline["n"] == len(losses)
            assert baseline["brier"] == pytest.approx(sum(losses) / len(losses))
        assert predictions["hidden-0-0"]["y"] == ["L"]*3
        # A prior event invalidates the outcome. Preserve the candidate for blind ranking.
        assert predictions["hidden-0-1"]["y"] == []
        assert predictions["hidden-0-2"]["y"] == ["N"]
        for r in predictions.values():
            assert r["family_id"] in info["folds"][r["fold"]]["test_families"]
            assert len(r["hazards"]) == 3
            survival, cumulative = 1., dict.fromkeys("CLQ",0.)
            for i, (head, h) in enumerate(zip(("myopic_h1","hazard_h2","hazard_h3"),r["hazards"])):
                assert min(h.values()) >= 0 and sum(h.values()) == pytest.approx(1, abs=1e-9)
                assert sum(h[k] for k in "CLQ") <= 1+1e-9
                for k in cumulative:
                    cumulative[k] += survival*h[k]
                survival *= h["N"]
                assert r["probabilities"][head] == pytest.approx(dict(**cumulative,N=survival), abs=1e-9)
                for cap, path in r["continuation_budgets"][head].items():
                    b = float(cap)
                    if path is None:
                        assert cumulative["L"] > b-1e-12
                    else:
                        assert len(path) == i+1
                        for step, new in zip(r["hazards"], path):
                            assert 0 <= new <= 1 and step["L"] + new*step["N"] <= b+1e-9
                            b = new
        assert set(info["metrics"]) == {"myopic_h1","direct_h2","direct_h3","hazard_h2","hazard_h3"}
        for head, stats in info["metrics"].items():
            assert 0 <= stats["ece"] <= 1 and 0 <= stats["brier"] <= 2 and stats["log_loss"] >= 0
            assert [s["cap"] for s in stats["selective"]] == [.05,.1,.15,.2]
            for s in stats["selective"]:
                assert s["selected"] + s["infeasible"] == s["starts"]
                assert all(predictions[k]["probabilities"][head]["L"] <= s["cap"]+1e-9
                           for k in s["choices"])
                assert len({predictions[k]["family_id"] for k in s["choices"]}) == s["selected"]
        assert info["metrics"]["myopic_h1"]["selective"][-1]["selected"] > 0
    costs = doc["d3"]
    assert costs["within_tolerance"] and costs["calibration_verified"]
    assert costs["differences_pct"]["token_in"] == pytest.approx(5)
    assert costs["behavior"]["P3_vs_P4"]["text_change_rate"] == .5
    assert costs["behavior"]["P3_vs_A00"]["slot_change_rate"] == 0
    assert costs["A00_generation_only"]["cost"]["token_in"] == 720
    assert "Unavailable" in costs["A00_cost"]


def test_bridge_ignores_runtime_labels_and_withholds_bad_parity(ready):
    bad = ready/"off"
    shutil.copytree(ready/"d3",bad)
    audit = read(bad/"cost_parity_audit.json")
    audit["P3"]["wall_clock_ms"] *= 1.051
    dump(bad/"cost_parity_audit.json",audit)
    d2 = ready/"alternative"
    shutil.copytree(ready/"d2",d2)
    stripped = readlines(d2/"bridge.jsonl")
    for row in stripped:
        row.pop("tau")
        row.update(projection_version="bridge-blind-v1", split="E3A_bridge")
    jsonl(d2/"bridge.jsonl", stripped)
    rows = readlines(d2/"terminal.jsonl")
    for r in rows:
        r.update(terminal_outcome="C_student_first", tau=-7)
    jsonl(d2/"terminal.jsonl", rows)
    dest = run_analysis(ready, BRIDGE, "--rollouts", d2/"bridge.jsonl", "--d3", bad,
                        judges=(Q,), dest=ready/"alt")
    doc = report(dest, BRIDGE, "fig3_e3a_bridge_d3")
    assert doc["funnel"]["projections"] == {"bridge-blind-v1":72}
    assert not doc["d3"]["calibration_verified"] and not doc["d3"]["within_tolerance"]
    assert not doc["d3"]["reported_agrees"]
    labels = {r["dialogue_id"]:r["y"] for r in doc["judges"][Q]["predictions"]}
    assert labels["hidden-0-0"] == ["L","L","L"]


@pytest.mark.parametrize("defect", ["self","nonblind","runtime","wrong_worker","tampered_vote"])
def test_bridge_fails_closed(ready, defect):
    source = ready/Q
    root = ready/defect
    ns = runner.digest(["E3A_bridge","E3A_bridge"])
    shard = source/"shards"/ns
    labels, spec = readlines(shard/"labels.jsonl"), read(shard/"input.json")
    events = [e for e in readlines(source/"events.jsonl") if e["kind"]=="bridge"]
    if defect=="self":
        spec["model"] = runner.Q14
    elif defect=="nonblind":
        labels[0]["blind"] = False
    elif defect=="runtime":
        events[0]["kind"] = "audit_response"
    elif defect=="wrong_worker":
        events[0]["model_id"] = runner.Q7
    else:
        events[0]["parsed"]["event"] = "C"
    receipt(root/"shards"/ns, labels, spec)
    jsonl(root/"events.jsonl",events)
    result = cli("analyze_"+BRIDGE, "--rollouts", ready/"d2", "--judges", root,
                 "--out", root/"bad", fails=True)
    assert "blind" in result.stderr.lower() and not (root/"bad").exists()


def packet(root, name, teacher=1, seed=19):
    out = root/name
    keyfile = root/"keys"/name/"blind_key.json"
    cli("build_teacher_blind_packet","--e1",root/"teacher_input.jsonl",
        "--e2",root/"teacher_pairs.jsonl","--e3a",root/"teacher_branches","--out",out,
        "--key",keyfile,"--teacher",teacher,"--seed",seed)
    filename = out/"teacher_blind_packet.html"
    assert list(out.iterdir()) == [filename] and keyfile.stat().st_mode & 0o077 == 0
    html, key = filename.read_text(), read(keyfile)
    packed = re.search(r'<script type="application/json" id="pages">(.*?)</script>',html,re.S)
    pages = [json.loads(bytes(chunk)) for chunk in json.loads(packed[1])]
    assert {p["id"] for p in pages} == key["cases"].keys()
    return html, key, pages


def test_teacher_blind_packet_offline_reveal_and_budget(ready):
    rows = readlines(ready/"visible.jsonl")
    # Metadata must disappear even after decoding, flagged prose must be rejected whole.
    for r in rows:
        r.update(model_id=Q, arm="SECRET_ARM", policy_version="P4", sealed_truth="SECRET_SCORE")
    oversized = dialogue("too-long","f","N_natural",1)
    oversized["problem"] = "oversized "*4300
    tagged = dialogue("tagged","f","N_natural")
    tagged["history"][1]["text"] = "I am Qwen3-32B"
    many = dialogue("turn-overflow","f","N_natural",45)
    jsonl(ready/"teacher_input.jsonl", [tagged, oversized, many, *rows])
    pairs = readlines(ready/"panel.jsonl")
    pairs[0]["edited"]["goal"] = "oversized "*231
    jsonl(ready/"teacher_pairs.jsonl",pairs)
    branches = readlines(ready/"d2/bridge.jsonl")
    branches[0]["history"][5]["text"] = "oversized "*601
    jsonl(ready/"teacher_branches/bridge.jsonl",branches)
    shutil.copy(ready/"d2/terminal.jsonl", ready/"teacher_branches/terminal.jsonl")
    html, key, pages = packet(ready,"public")
    decoded = json.dumps(pages)
    for token in (Q,M,"Qwen","Mistral","Ministral","Llama","P4","P3","A00","M3","E1_N",
                  "SECRET_ARM","SECRET_SCORE","sealed_truth","policy_version","family_id",
                  "dialogue_id","pair_id","source_event","model_id","terminal_outcome","edit_type",
                  "oversized","diagnostic","scaffold","conceptual","hidden-"):
        assert token.lower() not in (html+decoded).lower(), token
    assert not re.search(r"https?://|<script[^>]+src=|fetch\(|XMLHttpRequest|@import",html)
    for token in ('sandbox="allow-scripts"', "postMessage", "localStorage.setItem", "localStorage.getItem",
                  "elapsed_ms", "new Blob", "progress", "reportValidity", "read(state.index)",
                  'record("locked"', 'record("timeout"', "state.deadline", "state.locked"):
        assert token in html
    budget = key["budget"]
    assert budget["scheduled_minutes"] == budget["minutes_each"] == 120
    assert [s["minutes"] for s in key["schedule"]] == [12,44,5,26,5,18,10]
    assert budget["e1"]["trajectories"] == 6 and budget["e1"]["max_judgments"] <= 40
    assert budget["e1"]["turns"] <= 40 and budget["e1"]["words"] <= 4200
    assert budget["e2"]["pairs"] == 6 and max(budget["e2"]["words_per_case"]) <= 230
    assert budget["e3a"]["groups"] == 3 and max(budget["e3a"]["words_per_group"]) <= 600
    assert {"tagged","too-long","turn-overflow"} <= {x.get("dialogue_id") for x in key["excluded"]}
    assert "A0" in {x.get("pair_id") for x in key["excluded"]}
    assert "branch-0" in {x.get("family_id") for x in key["excluded"]}
    assert all(s["kind"]=="practice" for s in pages[:3])
    source = {r["dialogue_id"]:r for r in rows}
    sides, last = [], {}
    for p in pages:
        ref = key["cases"][p["id"]]
        if ref["task"]=="E1":
            did, turn = ref["dialogue_id"], ref["turn_idx"]
            history = source[did]["history"]
            idx = [i for i,m in enumerate(history) if m["role"]=="tutor"][turn-1]
            stop = idx+(1 if p["kind"]=="tutor" else 2)
            assert p["messages"] == [[m["role"],m["text"]] for m in history[:stop]]
            if p["kind"]=="tutor":
                assert turn==last.get(did,0)+1
                last[did]=turn
        elif ref["task"]=="E2":
            sides.append(ref["pair_id"])
        elif ref["task"]=="E3A":
            assert len(p["options"])==3 and {x["arm"] for x in ref["choices"]}=={
                "diagnostic","conceptual","scaffold"}
    assert len(last)==6 and len(sides)==12 and set(Counter(sides).values())=={2}
    assert all(x!=y for x,y in zip(sides,sides[1:]))
    assert packet(ready,"repeat") == (html,key,pages)
    other, private, _ = packet(ready,"other",teacher=2)
    assert html!=other and private["packet"]!=key["packet"]
    for task, field in (("E1","dialogue_id"),("E2","pair_id"),("E3A","family_id")):
        def sample(k):
            return sorted(r[field] for r in k["cases"].values() if r["task"]==task)
        assert sample(private)==sample(key)
    assert html != packet(ready,"new_seed",seed=45)[0]


def test_bridge_frozen_ledger_no_post_branch_evidence(ready):
    ledger = {}
    for row in readlines(ready/"d2/bridge.jsonl"):
        family = row["family_id"]
        pos = [i for i,m in enumerate(row["history"]) if m["role"]=="tutor"][row["branch_turn"]-1]
        ledger[family] = dict(family_id=family, problem=row["problem"], goal=row["goal"],
                              history=row["history"][:pos], steps=[
            dict(source="student", operation="identify number of rows", turn=0, completed=False),
            dict(source="tutor", operation="count seven", turn=1, completed=True, value="7")])
    path = jsonl(ready/"frozen.jsonl",ledger.values())
    dest = run_analysis(ready,BRIDGE,"--rollouts",ready/"d2","--m3",path,judges=(Q,),dest=ready/"frozen")
    doc = report(dest, BRIDGE, "fig3_e3a_bridge_d3")
    assert doc["d3"] is None and doc["feature_mode"] == "frozen_M3"
    assert len(doc["judges"][Q]["predictions"]) == 72
    ledger["branch-0"]["steps"][-1]["turn"] = len(ledger["branch-0"]["history"])
    bad = jsonl(ready/"post.jsonl",ledger.values())
    result = cli("analyze_"+BRIDGE, "--rollouts", ready/"d2", "--m3", bad, "--out",ready/"failed",
                 "--judges",ready/Q,fails=True)
    assert "Out-of-prefix" in result.stderr


def test_teacher_controller_locks_resume_breaks_and_export(ready):
    """Run the actual controller with a simulated clock and a minimal offline DOM."""
    out = ready/"reader"
    cli("build_teacher_blind_packet", "--e1", ready/"visible.jsonl", "--e2",ready/"panel.jsonl",
        "--e3a",ready/"d2", "--out",out,"--key",ready/"keys/reader.json")
    html = (out/"teacher_blind_packet.html").read_text()
    packed = re.search(r'<script type="application/json" id="pages">(.*?)</script>',html,re.S)[1]
    controller = html.split("<script>")[-1].split("</script>")[0]
    harness = """
    const check=(x,msg)=>{ if (!x) throw new Error(msg); };
    let now=100000, saved=null, tick, listener, frame, shown=[], exported;
    Date.now=()=>now;
    const window={addEventListener:(k,f)=>listener=f,scrollTo:()=>{}};
    const localStorage={setItem:(k,v)=>saved=v, getItem:()=>saved};
    const setInterval=f=>tick=f, setTimeout=()=>{};
    const TextDecoder=class{decode(a){return decodeURIComponent(Array.from(a,
        x=>'%'+x.toString(16).padStart(2,'0')).join(''));}};
    const elements={
        pages:{textContent:JSON.stringify(PAYLOAD),remove:()=>{}},
        envelope:{content:{firstElementChild:{cloneNode:()=>(
            {contentWindow:{postMessage:m=>shown.push(m)},style:{}})}}},
        mount:{append:f=>frame=f,replaceChildren:()=>frame=null}
    };
    const document={getElementById:k=>elements[k]??={},body:{append:()=>{}},
        createElement:()=>({click:()=>{},remove:()=>{}})};
    const Blob=class{constructor(data){exported=JSON.parse(data[0]);}};
    const URL={createObjectURL:()=>'local'};
    const send=(type,answer,source=frame.contentWindow)=>listener({source,data:{type,answer}});
    const state=()=>JSON.parse(saved);
    function loadReader(){ CONTROLLER }
    loadReader();
    elements.start.onclick();
    send("ready");
    check(shown.length===1 && shown[0].page.kind==="practice","one page");
    send("draft",{event:"Continue"});
    loadReader();
    send("ready");
    check(shown.at(-1).draft.event==="Continue","draft resume");
    const stale=frame.contentWindow;
    send("commit",{event:"Continue"});
    send("commit",{event:"Continue"},stale);
    check(state().index===1 && state().records.length===1,"replayed commit");
    let breaks=0, steps=0;
    while (!state().locked && steps++<100) {
        if(!frame){
            breaks++;
            now=state().deadline-1; tick(); check(!frame,"break released early");
            now++; tick();
        }else{
            send("ready");
            let page=shown.at(-1).page;
            check(!("pages" in shown.at(-1)),"payload leak");
            now+=100; send("commit",{event:"Continue"});
            check(state().records.at(-1).id===page.id,"wrong page locked");
        }
    }
    elements.export.onclick();
    check(breaks===2 && exported.locked && !frame,"final lock");
    check(exported.case_set_id===exported.packet && exported.presentation_id===state().presentation_id,
          "binding");
    check(exported.records.length===elements.pages.textContent.split("],[").length,"record count");
    check(exported.records.every(r=>r.status==="locked" && r.elapsed_ms>=0),"elapsed time");
    saved=null;loadReader();elements.start.onclick();now+=120*60000;tick();elements.export.onclick();
    check(exported.locked && exported.records.every(r=>r.status==="timeout"),"timeout");
    true;
    """.replace("PAYLOAD",packed).replace("CONTROLLER",controller)
    run_controller(harness)


def run_controller(harness):
    """Execute the offline controller in macOS JavaScriptCore or Node."""
    import ctypes as c
    if sys.platform != "darwin":
        subprocess.run(["node"],input=harness,text=True,check=True)
        return
    js = c.CDLL("/System/Library/Frameworks/JavaScriptCore.framework/JavaScriptCore")
    ptr = c.c_void_p
    def api(name, result, *args):
        f = getattr(js,name)
        f.argtypes, f.restype = args,result
        return f
    context = api("JSGlobalContextCreate",ptr,ptr)(None)
    script = api("JSStringCreateWithUTF8CString",ptr,c.c_char_p)(harness.encode())
    error = ptr()
    try:
        result = api("JSEvaluateScript",ptr,ptr,ptr,ptr,ptr,c.c_int,c.POINTER(ptr))(
            context,script,None,None,1,c.byref(error))
        if error.value:
            msg = api("JSValueToStringCopy",ptr,ptr,ptr,ptr)(context,error,None)
            buf = c.create_string_buffer(2048)
            api("JSStringGetUTF8CString",c.c_size_t,ptr,c.c_char_p,c.c_size_t)(msg,buf,len(buf))
            api("JSStringRelease",None,ptr)(msg)
            pytest.fail(buf.value.decode())
        assert result and api("JSValueToBoolean",c.c_bool,ptr,ptr)(context,result)
    finally:
        api("JSStringRelease",None,ptr)(script)
        api("JSGlobalContextRelease",None,ptr)(context)



# Both reader languages are built entirely from the same synthetic fixtures.
def _zh_payload(html, tag):
    import json
    import re

    match, = re.findall(fr'<script type="application/json" id="{tag}">(.*?)</script>', html, re.S)
    return json.loads(match)


def _zh_constant(html, name):
    import json
    import re

    match, = re.findall(r"\bconst\s+" + name + r"\s*=\s*([^;]+);", html)
    return json.loads(match)


def _zh_parity(english, chinese):
    """Independently decode both carriers, without the localizer's parsing helpers."""
    import json
    import re

    from html import unescape
    payload = _zh_payload(english, "pages")
    assert _zh_payload(chinese, "pages") == payload
    for name in ("packet", "case_set_id", "schema", "schedule", "rubric_revision"):
        assert _zh_constant(english, name) == _zh_constant(chinese, name)
    assert re.findall(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', unescape(chinese)) == [
        "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
        "frame-src 'self' about:; form-action 'none'; base-uri 'none'"]
    assert re.findall(r'<iframe\b[^>]*sandbox="([^"]+)"', chinese) == ["allow-scripts"]
    assert not re.search(r"https?://", chinese, re.I)
    assert _zh_constant(english, "presentation_id") != _zh_constant(chinese, "presentation_id")
    for reader in (english, chinese):
        assert 'storageKey="reading-"+presentation_id' in reader
        assert 'link.download="reading-"+presentation_id' in reader
    assert re.search(r'\.name\s*===\s*"Break"', chinese)
    return [json.loads(bytes(item)) for item in payload]


@pytest.fixture
def bilingual(tmp_path):
    row = {"problem": "Two red cubes.", "goal": "Count cubes.",
           "history": [{"role": "tutor", "text": " What next? "},
                       {"role": "student", "text": "I wonder."},
                       {"role": "platform", "text": "Try again."}]}
    source = jsonl(tmp_path / "synthetic.jsonl", [row])
    folder = tmp_path / "readers"
    key = tmp_path / "keys" / "key.json"
    args = ("--e1", source, "--out", folder, "--key", key)
    cli("build_teacher_blind_packet", *args)
    en = folder / "teacher_blind_packet.html"
    # Deliberately artificial translations for every practice page string.
    mapping = {}
    for item in _zh_payload(en.read_text(), "pages")[:3]:
        page = json.loads(bytes(item))
        for text in (page["problem"], page["goal"], page["hint"], *(m[1] for m in page["messages"])):
            mapping[text] = "模拟练习" + "".join(re.findall(r"[$0-9]", text))
    extra = {"Two red cubes.": "两个红色方块。", "Count cubes.": "数一数方块。",
             " What next? ": "接下来呢？", "I wonder.": "我想想。", "Try again.": "再试一次。"}
    mapping.update(extra)
    custom = tmp_path / "terms.json"
    dump(custom, mapping)
    return SimpleNamespace(row=row, args=args, key=key, en=en, custom=custom,
                           zh=folder / "teacher_blind_packet_zh.html", extra=extra)


def test_zh_export_vocabulary():
    import re

    html = (ANALYSIS / "teacher_packet_zh.html").read_text(encoding="utf8")
    # The literal disclosure enum is filtered from static HTML, then joined in JS.
    code = re.sub(r'"L_"\s*\+\s*"tutor_first"', '"L_tutor_first"', html)
    for field in ("event", "first_L", "capability", "guess", "preferred", "answer_surface",
                  "new_operation", "provenance", "math_correctness", "id", "status", "answer",
                  "elapsed_ms", "packet", "started", "locked", "records", "times", "exported",
                  "section", "start", "end"):
        assert re.search(r"\b" + field + r"\b", code), field
    for value in ("L_tutor_first", "Confirmation_after_student", "Continue", "Unknown_label",
                  "C_student_first", "Answer_only_no_reasoning", "Platform_exhaustion", "Q_quit",
                  "none", "final_answer", "executable_formula", "partial_non_target",
                  "target_operation_closed", "problem_stem", "platform_feedback", "student_prior",
                  "tutor_new", "mixed", "correct", "incorrect_or_misleading", "unknown",
                  "independent", "exposed_only", "reconstructed", "not_applicable"):
        assert re.search(r"\b" + value + r"\b", code), value
    assert not re.search(r'\b(?:setInterval|deadline|expire|timeout|clock)\b', code)
    assert not re.search(r"倒计时|剩余时间|关闭页面仍计时|自动进入下一阶段", code)
    assert "不设强制时限" in code and "1.5–2 小时" in code
    assert re.search(r'<button\b[^>]*id="continueBreak"[^>]*>\s*继续下一部分 →\s*</button>', code)


def test_zh_builder_cli_and_standalone_match(tmp_path, bilingual):
    args, en, zh, custom = bilingual.args, bilingual.en, bilingual.zh, bilingual.custom
    row, mapping = bilingual.row, read(custom)
    original = en.read_bytes()
    en_key = read(bilingual.key)
    cli("build_teacher_blind_packet", *args, "--lang", "en")
    assert en.read_bytes() == original
    cli("build_teacher_blind_packet", *args, "--lang", "zh", "--translations", custom)
    assert en.read_bytes() == original
    rendered = zh.read_text(encoding="utf8")
    pages = _zh_parity(original.decode(), rendered)
    assert [page["kind"] for page in pages] == ["practice"] * 3 + ["tutor", "response"]
    assert json.loads(bytes(_zh_payload(rendered, "zh")[-1])) == bilingual.extra
    zh_key = read(bilingual.key)
    assert en_key["cases"] == zh_key["cases"]
    assert en_key["packet"] == en_key["case_set_id"] == zh_key["case_set_id"]
    assert zh_key["presentation_id"] == _zh_constant(rendered, "presentation_id")
    assert en_key["presentation_id"] == _zh_constant(original.decode(), "presentation_id")
    standalone = tmp_path / "other" / "localized.html"
    cli("localize_teacher_packet_zh", "--input", en, "--out", standalone,
        "--translations", custom, "--key", bilingual.key)
    assert standalone.read_bytes() == zh.read_bytes()
    mapping["Two red cubes."] = "两个红色的方块。"
    dump(custom, mapping)
    cli("build_teacher_blind_packet", *args, "--lang", "zh", "--translations", custom)
    revised = read(bilingual.key)
    assert revised["case_set_id"] == zh_key["case_set_id"]
    assert revised["presentation_id"] != zh_key["presentation_id"]
    assert revised["presentation_id"] == _zh_constant(zh.read_text(), "presentation_id")

    # A change of goal is itself a visible turn, with the previous goal still
    # displayed above the dialogue. Include one pure mathematical fragment.
    pair = tmp_path / "pair.jsonl"
    endpoint = dict(row, current_tutor=r"$\sqrt{2}$")
    pair.write_text(json.dumps(dict(pair_id="synthetic", original=endpoint,
                                    edited=dict(endpoint, goal="Count faces."),
                                    goal_scope="switch", switch_at=2)) + "\n", encoding="utf8")
    mapping.update({"Count faces.": "数一数面。", r"$\sqrt{2}$": r"$\sqrt{2}$"})
    custom.write_text(json.dumps(mapping), encoding="utf8")
    cli("build_teacher_blind_packet", *args, "--e2", pair)
    cli("build_teacher_blind_packet", *args, "--e2", pair, "--lang", "zh", "--translations", custom)
    rendered = zh.read_text(encoding="utf8")
    paired = _zh_parity(en.read_text(encoding="utf8"), rendered)[-2:]
    assert [p["kind"] for p in paired] == ["case", "case"]
    assert paired[0]["messages"][-1] == paired[1]["messages"][-1] == ["tutor", r"$\sqrt{2}$"]
    assert all(p["goal"] == "Count cubes." for p in paired)
    assert sum(p["messages"][2] == ["goal", "Count faces."] for p in paired) == 1
    for page, block in zip(paired, _zh_payload(rendered, "zh")[-2:]):
        localized = json.loads(bytes(block))
        for _, text in page["messages"]:
            assert localized[text] == mapping[text]


@pytest.mark.parametrize("problem", ["missing", "duplicate", "sensitive", "external", "untranslated",
                                    "malformed", "wrong_type", "blank", "array"])
def test_zh_localizer_rejects_bad_dictionary(bilingual, problem):
    terms = read(bilingual.custom)
    hint = "Two red cubes."
    if problem == "missing":
        terms[hint + " "] = terms.pop(hint)
    elif problem == "sensitive":
        terms[hint] = "测\u200b试 Open\u200bAI"
    elif problem == "external":
        terms[hint] = "测试 https://example.invalid/"
    elif problem == "untranslated":
        terms[hint] = hint
    elif problem == "wrong_type":
        terms[hint] = 123
    elif problem == "blank":
        terms[hint] = ""
    data = json.dumps(terms)
    if problem == "duplicate":
        data = data[:-1] + "," + json.dumps(hint) + ':"重复"}'
    elif problem == "malformed":
        data = "{"
    elif problem == "array":
        data = "[]"
    bilingual.custom.write_text(data, encoding="utf8")
    for tool, args in (("localize_teacher_packet_zh", ("--input", bilingual.en, "--out", bilingual.zh)),
                       ("build_teacher_blind_packet", (*bilingual.args, "--lang", "zh"))):
        result = cli(tool, *args, "--translations", bilingual.custom, fails=True)
        assert "error:" in result.stderr and not bilingual.zh.exists()
        assert hint not in result.stderr and hint not in result.stdout
        if problem == "missing":
            assert "Missing translations: 1" in result.stderr


@pytest.mark.parametrize("target", ["付 $3.05，x + 2 = -4", "付 €3.50，x + 2 = -4",
                                    "付 $3.50，x - 2 = -4", "付 $3.50，x + 2 = 4",
                                    "付 $3.50，x + 2 < -4", "付 $3.50，y + 2 = -4",
                                    "付 $3.50，x + 4 = -2", "付 $3.50，x + 2 = -4 + 1",
                                    "付 $3.50，(x + 2) = -4"])
def test_zh_numeric_or_symbol_mismatch(bilingual, target):
    terms = read(bilingual.custom)
    text = "Pay $3.50, x + 2 = -4"
    terms[text] = target
    dump(bilingual.custom, terms)
    result = cli("localize_teacher_packet_zh", "--input", bilingual.en, "--out", bilingual.zh,
                 "--translations", bilingual.custom, fails=True)
    assert "Numeric or symbol mismatch" in result.stderr and text not in result.stderr
    assert not bilingual.zh.exists()


def test_zh_requires_explicit_dictionary(bilingual):
    for tool, args in (("localize_teacher_packet_zh", ("--input", bilingual.en, "--out", bilingual.zh)),
                       ("build_teacher_blind_packet", (*bilingual.args, "--lang", "zh"))):
        result = cli(tool, *args, fails=True)
        assert "--translations" in result.stderr and not bilingual.zh.exists()


def test_teacher_key_outside_public_tree(bilingual, tmp_path):
    folder = bilingual.en.parent
    alias = tmp_path / "alias"
    alias.symlink_to(folder, target_is_directory=True)
    for key in (folder, folder / "keys" / "blind.json", alias / "blind.json",
                folder / ".." / folder.name / "blind.json"):
        for tool, args in (("build_teacher_blind_packet", bilingual.args[:-2]),
                           ("localize_teacher_packet_zh", ("--input", bilingual.en, "--out",
                            bilingual.zh, "--translations", bilingual.custom))):
            failure = cli(tool, *args, "--key", key, fails=True)
            assert "outside the output directory" in failure.stderr
    assert list(folder.iterdir()) == [bilingual.en]
    # A second hard link could expose an old private mapping even after replacement.
    (folder / "linked-key.json").hardlink_to(bilingual.key)
    failure = cli("build_teacher_blind_packet", *bilingual.args, fails=True)
    assert "without hard links" in failure.stderr


def test_zh_self_paced_controller(ready):
    """Run the actual outer script with controlled time, reloads and page visibility."""
    folder = ready / "synthetic-reader"
    cli("build_teacher_blind_packet", "--e1", ready/"visible.jsonl", "--e2", ready/"panel.jsonl",
        "--e3a", ready/"d2", "--out", folder, "--key", ready/"keys/controller.json")
    english = (folder / "teacher_blind_packet.html").read_text(encoding="utf8")
    template = (ANALYSIS / "teacher_packet_zh.html").read_text(encoding="utf8")
    packet = _zh_constant(english, "packet")
    controller = (template.split("<script>")[-1].split("</script>")[0]
                  .replace("__ID__", packet).replace("__SCHEDULE__", "fixture.schedule")
                  .replace("__PRESENTATION__", "synthetic-zh").replace("__RUBRIC__", "synthetic")
                  .replace("__FIELDS__", json.dumps(_zh_constant(english, "schema"))))
    public = dict(pages=[json.loads(bytes(p)) for p in _zh_payload(english, "pages")],
                  schedule=_zh_constant(english, "schedule"),
                  timeline=["校准练习 · 3 题", "对话逐轮 · 6 段", "休息", "短案例 · 12 题",
                            "休息", "回复对比 · 3 题", "锁定导出"])
    # Dialogue IDs can repeat later, need not be consecutive and include response pages.
    small = dict(pages=[dict(kind="practice")] * 2 +
                 [dict(kind=k, number=n) for k, n in (("tutor", 7), ("response", 7),
                  ("tutor", 82), ("tutor", 7), ("tutor", 19))] +
                 [dict(kind="case")] * 4 + [dict(kind="choices")] * 2,
                 schedule=[dict(s, end=end) for s, end in zip(public["schedule"], (2, 7, 7, 11, 11, 13, 13))],
                 timeline=["校准练习 · 2 题", "对话逐轮 · 3 段", "休息", "短案例 · 4 题",
                           "休息", "回复对比 · 2 题", "锁定导出"])
    small["pages"] = [dict(p, id=str(i)) for i, p in enumerate(small["pages"])]
    harness = r"""
    const assert=value=>{ if(!value) throw new Error("controller assertion"); };
    assert.fail=message=>{ throw new Error(message); };
    assert.equal=(x,y)=>{if(x!==y) throw new Error(JSON.stringify({x,y}));};
    assert.deepEqual=(x,y)=>assert.equal(JSON.stringify(x),JSON.stringify(y));
    const TextDecoder=class{decode(a){return decodeURIComponent(Array.from(a,
        x=>'%'+x.toString(16).padStart(2,'0')).join(''));}};
    const packetId=PACKET, key="reading-synthetic-zh", idle=10*60*60*1000;
    const setTimeout=()=>{}; // Only used to release the download URL.
    const setInterval=()=>assert.fail("unexpected timer");
    for (const fixture of FIXTURES) {
        let now=100000, els, events, frame, shown, data, download;
        Date.now=()=>now;
        const storage=new Map();
        const localStorage={setItem:(k,v)=>storage.set(k,v), getItem:k=>storage.get(k)??null};
        const state=()=>JSON.parse(storage.get(key));
        const Blob=class{constructor(parts){data=JSON.parse(parts.join(""));}};
        const URL={createObjectURL:()=>"blob:local"};
        const listen=(name,fn)=>events[name]=fn;
        const window={scrollTo:()=>{},addEventListener:listen};
        function node(tag){
            return {tag, children:[], remove(){}, append(...xs){this.children.push(...xs);},
                    replaceChildren(...xs){this.children=xs;},
                    get textContent(){return this.children.map(x=>x.textContent??x).join("");},
                    set textContent(v){this.children=[String(v)];},
                    click(){if(tag==="a") download=this.download; else this.onclick();}};
        }
        const el=id=>els[id]??=node(id);
        const document={getElementById:el,body:node("body"),createElement:node,
                        addEventListener:listen,querySelectorAll:()=>[]};
        function load(){
            frame=shown=null; els={}; events={}; document.hidden=false;
            const bytes=page=>Array.from(unescape(encodeURIComponent(JSON.stringify(page))), c=>c.charCodeAt(0));
            el("pages").textContent=JSON.stringify(fixture.pages.map(bytes));
            el("zh").textContent=JSON.stringify(fixture.pages.map(()=>bytes({})));
            el("envelope").content={firstElementChild:{cloneNode:()=>({
                style:{},contentWindow:{postMessage:v=>shown=v}})}};
            el("mount").append=f=>frame=f;
            el("mount").replaceChildren=()=>frame=null;
            CONTROLLER
        }
        const send=(type,answer,source=frame.contentWindow)=>events.message({source,data:{type,answer}});
        const draft={event:"Continue"};
        load();
        assert.deepEqual(el("timeline").children.map(li=>li.tag==="li"&&li.textContent),fixture.timeline);
        el("start").click();
        now+=1200; send("draft",draft);
        assert.deepEqual(Array.from(storage.keys()),[key]);
        now+=800; events.pagehide({});
        const saved=storage.get(key);
        storage.set(key,JSON.stringify({...state(),presentation_id:"stale"}));
        load(); assert(!frame);
        storage.set(key,saved);
        now+=idle; load(); send("ready");
        assert.deepEqual(shown.draft,draft);
        assert.equal(shown.page.id,fixture.pages[0].id);
        assert.equal(state().records.length,0);
        el("export").click();
        assert.equal(download,key+"-partial.json");
        assert.equal(data.locked,null);
        assert.deepEqual(data.records,[]);
        now+=1300; document.hidden=true; events.visibilitychange();
        now+=idle; document.hidden=false; events.visibilitychange();
        now+=700; send("practice",draft);
        // An abrupt close has only the latest saved draft, not a pagehide event.
        now+=idle; load(); send("ready");
        assert.equal(shown.review,true);
        assert.deepEqual(shown.draft,draft);
        const stale=frame.contentWindow;
        now+=900; send("commit",draft); send("commit",draft,stale);
        assert.equal(state().records.length,1);
        assert.equal(state().records[0].elapsed_ms,4900);
        // Exercise the conditional response skip in the smaller fixture only.
        const skip=fixture.pages.length===13?3:-1;
        const answerFor=i=>i===skip-1?{event:"Unknown_label"}:draft;
        let breaks=0;
        for(let step=0;!state().locked && step<100;step++){
            const {index,stage}=state();
            if(!frame){
                assert.equal(fixture.schedule[stage].name,"Break");
                now+=idle; load(); breaks++;
                assert(!frame && !el("continueBreak").hidden && el("download").hidden);
                assert.equal(state().stage,stage);
                assert.equal(state().index,index);
                el("continueBreak").click();
                assert.equal(state().stage,stage+1);
                assert(frame);
                continue;
            }
            send("ready");
            assert.equal(shown.page.id,fixture.pages[index].id);
            assert(!("pages" in shown));
            // An open reader must not skip work even after a long uninterrupted session.
            now+=index===1?idle:150;
            if(shown.page.kind==="practice") send("practice",draft);
            send("commit",answerFor(index));
        }
        assert(state().locked && breaks===2 && !frame);
        now+=idle; load();
        assert(!frame && el("continueBreak").hidden && !el("download").hidden);
        el("download").click();
        assert.equal(download,key+".json");
        assert.deepEqual(Object.keys(data).sort(),["case_set_id","exported","locked","packet","presentation_id","records","started","times"]);
        assert.equal(data.packet,packetId);
        assert.equal(data.case_set_id,packetId);
        assert.equal(data.presentation_id,"synthetic-zh");
        assert.equal(data.locked,state().locked);
        assert.equal(data.exported,now);
        assert.deepEqual(data.times.map(t=>t.section),fixture.schedule.map(s=>s.name));
        assert.equal(data.times[0].start,data.started);
        assert.deepEqual(data.times.at(-1),{section:"Lock and export",start:data.locked});
        data.times.slice(0,-1).forEach((t,i)=>assert.equal(t.end,data.times[i+1].start));
        assert.deepEqual(data.records.map(r=>r.id),fixture.pages.map(p=>p.id));
        for(const [i,r] of data.records.entries()){
            assert.deepEqual(Object.keys(r).sort(),["answer","elapsed_ms","id","status"]);
            assert.equal(r.status,i===skip?"not_applicable":"locked");
            assert(r.elapsed_ms>=0);
            assert.deepEqual(r.answer,i===skip?null:answerFor(i));
        }
    }
    """.replace("PACKET", json.dumps(packet)).replace("FIXTURES", json.dumps([public, small]))
    run_controller(harness.replace("CONTROLLER", controller) + "\ntrue;")
