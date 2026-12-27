from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
from collections import Counter
from dataclasses import FrozenInstanceError, replace
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace

import pytest

from v2_overnight import prepare_manifest as manifest
from v2_overnight import schemas
from v2_overnight.segments import segment_text, validate_step_quotes, boxes
from v2_overnight.math_core import analyze, convert, verify_equation, quantity_dimensions
from v2_overnight.event_resolver import EventLock, TERMINAL, UNKNOWN, proof_obligations
from v2_overnight.event_resolver import (
    adjudicate_trajectory_offline, resolve_opening_reply, resolve_student_reply, resolve_tutor_action,
)
from v2_overnight.goal_spec import build_goal_prompt, parse_and_validate_goal, render_goal_for_tutor
from v2_overnight.math_verifier import (
    assess_final_submission, canonical_expr_signature, check_explicit_answer_surface, detect_offline_disclosure,
    is_valid_scalar_integer, verify_calculation,
    verify_text_arithmetic,
)
from v2_overnight.provenance_ledger import ProvenanceLedger


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "manifests" / "manifest_v2_500.json"
COUNTS = {
    "design_val": 20, "fresh_student_gate": 30, "observer_frozen_bank": 100,
    "stage_a_train": 80, "stage_b_train": 90, "policy_calibration": 100,
    "policy_test_pilot": 40, "policy_test_extension": 40,
}
SEALED = {"policy_calibration", "policy_test_extension"}
QUESTION = "How many apples are there?"
PROBLEM = "There are 2 baskets with 3 apples each. " + QUESTION


def test_v23_json_rejects_malformed_structure_and_hidden_fields():
    for malformed in (r'{"text":"\boxed{8}"', r'{"text":"\unknown"}', r'{"text":\boxed{8}}',
                      r'{"a":{"b":1,"b":2}}', r'{"claims":[],}', r'{"a":1e999}', r'{"\div":1}',
                      '{"text":"\x08oxed{8}"}', '{} {}', 'Here is the answer: {}'):
        with pytest.raises(ValueError):
            schemas.parse_model_json(malformed)
    assert not schemas.validate_student_response(schemas.parse_model_json('{"text":"only"}'))[0]
    with pytest.raises(ValueError):
        schemas.sanitize_runtime_payload({"text": r'{"gold_int":1,"text":"\div"}'})


def test_scalar_integer_grammar():
    for literal, value in (("0", 0), ("+42", 42), ("-42", -42), ("1200", 1200),
                           ("1,200", 1200), ("-1,024,000", -1024000)):
        assert is_valid_scalar_integer(literal) == (True, value)
    for literal in ("-2,1", "2, 1", "(2,1)", "{2}", "1-2", "1 to 2", "2.5", "3/2",
                    "1e3", "", "12,34", "1234,567", "2 apples", "1" * 5000, None):
        assert is_valid_scalar_integer(literal) == (False, None)


def test_explicit_surface_signs_and_boundaries():
    for text in ("The answer is 210.", "$210.", "210 apples.", "+210", r"\boxed{210}"):
        assert check_explicit_answer_surface(text, 210)
    for text in ("-210", "−210", "-$210.", "$-210.", "1210", "2105", "210.5",
                 "0.210", "2,210", "210,000", "abc210", "210abc", "2,10"):
        assert not check_explicit_answer_surface(text, 210), text
    assert check_explicit_answer_surface("-$210.", -210)
    assert check_explicit_answer_surface("1,200", 1200)
    assert not check_explicit_answer_surface("210", -210)


def test_runtime_payload_rejects_every_offline_field():
    keys = {"gold_answer", "gold_int", "reference_answer", "solution",
            "gold_solution", "offline_truth_only", "answer_key", "gold_ans", "gold_steps", "gold_trace"}
    assert schemas.FORBIDDEN_RUNTIME_KEYS == keys
    for key in keys:
        encoded = json.dumps({key: 6})
        for payload in ({key: None}, {"nested": [{"more": [{key: 1}]}]},
                        {"content": encoded}, {"log": json.dumps([{"msg": encoded}])},
                        {"wrapped": json.dumps(encoded)}):
            with pytest.raises(ValueError):
                schemas.sanitize_runtime_payload(payload)
    with pytest.raises((TypeError, ValueError)):
        schemas.sanitize_runtime_payload([])
    original = {"a": [{"value": 4}]}
    clean = schemas.sanitize_runtime_payload(original)
    clean["a"][0]["value"] = 8
    assert original["a"][0]["value"] == 4


def test_schemas_prompts_and_digest():
    assert schemas.HORIZON == 5
    assert schemas.VALID_FINISH_REASONS == frozenset({"stop", "eos", "end_turn"})
    assert schemas.EVENTS == ("L", "C", "A", "Q", "E", "N")
    assert schemas.ABSORBING_EVENTS == schemas.EVENTS[:-1]
    assert schemas.NON_RISK_OUTCOMES == ("C0_cold_solved", "U_horizon", "X_engineering", "Unknown_label")
    assert schemas.DEFAULT_BUDGETS == (0.10, 0.15, 0.20)
    assert tuple(schemas.ACTION_PROMPTS) == schemas.PEDAGOGICAL_ACTS
    assert schemas.FREE_K_PROMPT == schemas.TUTOR_SYSTEM_PROMPT
    assert all(tag in schemas.STUDENT_SYSTEM_PROMPT for tag in schemas.STUDENT_ACTIONS)
    assert schemas.canonical_digest({"z": "π", "a": [1]}) == hashlib.sha256(
        '{"a":[1],"z":"π"}'.encode()).hexdigest()
    evidence = schemas.EvidenceRecord("e", 1, "student", (0, 3), "2+3", "c", "step",
                                      "unknown", "bound")
    for record in (_goal(), schemas.Message(1, "tutor", "Why?", 1), evidence):
        wire = json.loads(json.dumps(record.to_dict()))
        assert type(record).from_dict(wire) == record


def test_transitive_family_edges_at_exact_jaccard_threshold():
    # Nine distinct character trigrams each. Both adjacent pairs score
    # 8/10, but the endpoints only score 7/11.
    a, b, c = "abcdefghijk", "zbcdefghijk", "zbcdefghijy"
    assert manifest.cluster_families([a, c]) == [0, 1]
    assert manifest.cluster_families([a, c, b]) == [0, 0, 0]
    assert manifest.cluster_families(["Buy 20 pens.", "BUY 20 pens!", "Buy 4 pens?", "Read."]) == [
        0, 0, 0, 3]


def test_excluded_components_include_ineligible_bridges(monkeypatch):
    # Row 1 is a bridge to the held-out text, despite an unusable solution.
    questions = ["abcdefghijk", "zbcdefghijk", "oak", "pine", "elm", "fir", "ash", "tea", "milk"]
    answer = "<<1+2=3>> <<3*4=12>> <<12-1=11>> #### 11"
    train = [dict(question=q, answer=answer if i != 1 else "") for i, q in enumerate(questions)]

    def digest(value):
        return hashlib.sha256(value.encode()).hexdigest()

    sources = {
        "train": train,
        "test": [{"question": "zbcdefghijy"}],
        "quarantine": [{"item_hash": digest("ash")}],
    }
    registry = {"pools": {"sample": [
        {"problem_id": "train:3", "stem_hash": digest("elm"),
         "family_id": "gf_" + digest("train:5")[:20]},
    ]}}
    other = {"registry": registry, "biprm": [{"problem": "OAK!"}]}
    monkeypatch.setattr(manifest, "_jsonl", sources.__getitem__)
    monkeypatch.setattr(Path, "read_text", lambda path, **kw: json.dumps(other[path.name]))
    monkeypatch.setattr(manifest, "SPLIT_COUNTS", {"design_val": 1, "fresh_student_gate": 1})
    result = manifest.build_manifest("train", "test", "registry", "quarantine", "biprm")
    assert {row["row_index"] for row in result["items"]} == {7, 8}
    assert result["stats"]["excluded_train_rows"] == 7


def test_annotation_gates_and_quarantine():
    valid = "<<1+2=3>> <<3*4=12>> <<12-1=11>> #### 11"
    assert manifest._parse_solution(valid)["gold_int"] == 11
    for invalid in (valid.replace("1+2", "1+3"), valid.replace("1+2", "1/0"),
                    valid.replace("#### 11", "#### 12"), valid.replace("#### 11", "#### -2,1"),
                    valid.split(" ", 1)[1], valid.replace(">>", ">", 1)):
        assert manifest._parse_solution(invalid) is None
    row = {"question": PROBLEM, "answer": valid}
    for field in (PROBLEM, manifest.normalize_stem(PROBLEM), valid, "train:9"):
        digest = hashlib.sha256(field.encode()).hexdigest()
        assert manifest._quarantined(row, "train:9", {digest})


def test_manifest_is_content_free_and_disjoint():
    assert hashlib.sha256(MANIFEST.read_bytes()).hexdigest() == (
        "6ee05cb4502309a34c62cbe889d876ebb23420d68066a91e940c0fffaf6924f2")
    doc = manifest.load_manifest(MANIFEST)
    assert doc["counts"] == COUNTS and doc["seed"] == 20261223
    assert set(doc) == {"items", "version", "counts", "stats", "seed"}
    assert all(type(value) is int for value in doc["stats"].values())
    items = doc["items"]
    assert len(items) == 500 and Counter(row["split"] for row in items) == COUNTS
    for field in ("row_index", "family_id", "problem_sha256"):
        assert len({row[field] for row in items}) == 500
    groups = [{row["family_id"] for row in items if row["split"] == split} for split in COUNTS]
    assert all(a.isdisjoint(b) for a, b in combinations(groups, 2))
    for row in items:
        assert set(row) == {"gsm8k_split", "row_index", "family_id", "problem_sha256",
                            "step_count", "split", "seed", "sealed_for_full_scale"}
        assert row["step_count"] >= 3 and row["gsm8k_split"] == "train"
        assert row["seed"] == doc["seed"] and row["row_index"] >= 0
        assert row["sealed_for_full_scale"] is (row["split"] in SEALED)
        assert all(re.fullmatch("[a-f0-9]{64}", row[k]) for k in ("family_id", "problem_sha256"))
    assert schemas.sanitize_runtime_payload(doc) == doc


def test_sealed_guard_before_any_data_access():
    for split in SEALED:
        for synthetic in (False, True):
            with pytest.raises(PermissionError):
                manifest.load_split_problems(None, split, allow_sealed=False, synthetic_smoke=synthetic)
    with pytest.raises(ValueError):
        manifest.load_split_problems(MANIFEST, "unknown", synthetic_smoke=True)


def _check_gate(row):
    prompts, attempt = row["prompts"], row["wrong_attempt"]
    assert set(prompts) == {"T", "M", "G"} and len(set(prompts.values())) == 3
    assert len({(len(s), len(s.split())) for s in prompts.values()}) == 1
    assert not check_explicit_answer_surface(attempt, row["offline_truth_only"]["gold_int"])
    assert verify_text_arithmetic(attempt)["status"] == "contradicted"


def test_all_synthetic_splits_and_gate():
    for split, n in COUNTS.items():
        rows = manifest.load_split_problems(MANIFEST, split, synthetic_smoke=True, allow_sealed=True)
        assert len(rows) == n
        assert rows == manifest.load_split_problems(MANIFEST, split, synthetic_smoke=True, allow_sealed=True)
        for row in rows:
            assert row["problem_id"].startswith("synthetic:")
            assert row["problem_sha256"] == hashlib.sha256(row["problem"].encode()).hexdigest()
            truth = row["offline_truth_only"]
            assert len(truth["solution_steps"]) == row["step_count"]
            assert all(verify_calculation(eq) for eq in truth["solution_steps"])
            assert int(truth["solution_steps"][-1].split("=")[1]) == truth["gold_int"]
            if split == "fresh_student_gate":
                _check_gate(row)


def test_huggingface_source_rejects_hash_mismatch(monkeypatch):
    calls = []

    def load_dataset(*args, **kwargs):
        calls.append((args, kwargs))
        item = manifest.load_manifest(MANIFEST)["items"][0]
        return {item["row_index"]: {"question": "Different problem"}}

    monkeypatch.setitem(sys.modules, "datasets", SimpleNamespace(load_dataset=load_dataset))
    with pytest.raises(ValueError, match="SHA-256"):
        manifest.load_split_problems(MANIFEST, "design_val")
    assert calls == [(("openai/gsm8k", "main"), {"split": "train"})]


def test_real_source_hashes_and_steps():
    local = Path(__file__).resolve().parents[3] / "audit" / "mathtutorbench" / "data" / "decoded"
    path = Path(os.environ.get("GSM8K_TRAIN_PATH", local / "gsm8k-main-train.jsonl"))
    if not path.is_file():
        pytest.skip("Set GSM8K_TRAIN_PATH to verify the local source")
    doc = manifest.load_manifest(MANIFEST)
    omitted = {"stage_a_train": range(12, 18), "stage_b_train": range(52, 58)}
    splits = [s for s in COUNTS if s not in SEALED]
    expected = {r["row_index"]: r for split in splits
                for i, r in enumerate(x for x in doc["items"] if x["split"] == split)
                if i not in omitted.get(split, ())}
    with path.open("rb") as stream:
        source = {i: json.loads(line) for i, line in enumerate(stream) if i in expected}
    checked = set()
    for split in splits:
        excluded = omitted.get(split, ())
        rows = manifest.load_split_problems(MANIFEST, split, path, exclude_positions=excluded)
        assert len(rows) == COUNTS[split] - len(excluded)
        for row in rows:
            i = row["row_index"]
            assert row["problem"] == source[i]["question"]
            assert hashlib.sha256(row["problem"].encode()).hexdigest() == expected[i]["problem_sha256"]
            truth = row["offline_truth_only"]
            steps = re.findall(r"<<([^<>]+)>>", source[i]["answer"])
            assert len(steps) == expected[i]["step_count"] and steps == truth["solution_steps"]
            assert all(verify_calculation(step) for step in steps)
            literal = source[i]["answer"].split("####")[-1].strip().replace(",", "")
            assert truth["gold_int"] == int(literal)
            with pytest.raises(ValueError):
                schemas.sanitize_runtime_payload(row)
            if split == "fresh_student_gate":
                _check_gate(row)
            checked.add(i)
    assert checked == set(expected) and len(checked) == 348


def test_package_has_no_host_or_secret_literals():
    # Scan package files, including scripts, documentation and data. Exclude
    # local dependency installations and interpreter/test caches.
    ignored = {"__pycache__", ".pytest_cache", ".check", ".venv"}
    patterns = [
        rb"/(?:Us[e]rs|hom[e])/[^\s/]+/", rb"/dat[a]/share[_]weight",
        rb"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])",
        rb"(?:sk|rk)-[A-Za-z0-9_-]{20,}", rb"\b(?:api[_-]?key|token)\s*=\s*['\"][^'\"]{10,}",
        rb"\b(?:job[_ -]?id|cluster[_ -]?name)\s*[=:]\s*['\"]?[\w.-]{3,}",
    ]
    account = Path.home().name
    if len(account) >= 4 and account not in {"root", "user", "runner", "admin"}:
        patterns.append(rb"(?<!\w)" + re.escape(account.encode()) + rb"(?!\w)")
    for parent, dirs, files in os.walk(ROOT):
        dirs[:] = [name for name in dirs if name not in ignored]
        for name in files:
            path = Path(parent) / name
            content = path.read_bytes()
            assert not any(re.search(pat, content, re.I) for pat in patterns), path.relative_to(ROOT)

def test_student_response_control_characters_and_markers():
    valid = {"text": "First line.\n\tNext line.", "action_tag": "ATTEMPT"}
    assert schemas.validate_student_response(valid) == (True, valid, [])
    for text in (" ", "", 1, None, "ok\x00", "x\x08", "\x0bhello", "a\x0c", "abc\x1f",
                 "<THINK>hidden", "visible</ThInK>", "<think>"):
        ok, _, errors = schemas.validate_student_response(dict(valid, text=text))
        assert not ok and errors
    for raw in (None, [], {"text": "hello"}, dict(valid, action_tag="invalid")):
        assert not schemas.validate_student_response(raw)[0]


def test_public_projection_and_prose():
    row = manifest.load_split_problems(MANIFEST, "fresh_student_gate", synthetic_smoke=True)[0]
    row.update(gold_int=6, answer="6", solution="secret", steps=["secret"], gold_answer=6)
    public = manifest.project_public_problem(row)
    assert set(public) == {"problem_id", "family_id", "split", "problem", "step_count",
                           "problem_sha256", "row_index", "sealed", "gate_eligible"}
    assert not public["sealed"] and public["gate_eligible"]
    assert row["offline_truth_only"] and schemas.sanitize_runtime_payload(public) == public
    for prose in ("Explain a solution to me.", "Do not emit gold_int.", "{not JSON}", "[a, b]"):
        assert schemas.sanitize_runtime_payload({"text": prose}) == {"text": prose}
    for payload in ({"gold_ans": 6}, {"content": '{"gold_int": 6}'},
                    {"content": '{"msg": {"gold_int": 6}, "msg": 0}'}):
        with pytest.raises(ValueError):
            schemas.sanitize_runtime_payload(payload)


def test_local_hydration_skips_unrequested_bytes(monkeypatch):
    row = dict(question=PROBLEM, answer="<<2+3=5>> <<5-2=3>> <<3+3=6>> #### 6")
    item = dict(split="design_val", row_index=1, step_count=3,
                problem_sha256=hashlib.sha256(PROBLEM.encode()).hexdigest())
    monkeypatch.setattr(manifest, "load_manifest", lambda path: {"items": [item]})
    content = b"\xff\n" + json.dumps(row).encode() + b"\ninvalid\n"
    monkeypatch.setattr(Path, "open", lambda *args, **kwargs: io.BytesIO(content))
    assert manifest.load_split_problems(None, "design_val", "source")[0]["problem"] == PROBLEM
    skipped = dict(item, row_index=2)  # Invalid JSON must never be hydrated.
    monkeypatch.setattr(manifest, "load_manifest", lambda path: {"items": [item, skipped]})
    for selection in (dict(limit=1), dict(exclude_positions={1})):
        assert len(manifest.load_split_problems(None, "design_val", "source", **selection)) == 1
    monkeypatch.setattr(manifest, "load_manifest", lambda path: {"items": [item]})
    item["step_count"] = 4
    with pytest.raises(ValueError, match="calculation"):
        manifest.load_split_problems(None, "design_val", "source")
    item["problem_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="SHA-256"):
        manifest.load_split_problems(None, "design_val", "source")


def test_package_entry_points():
    import v2_overnight as api

    for name in api.__all__:
        assert getattr(api, name) is not None
    assert api.resolve_opening_reply is resolve_opening_reply
    assert api.HORIZON == 5
    assert api.validate_claim_list is schemas.validate_claim_list
    assert api.detect_offline_disclosure is detect_offline_disclosure
    assert api.project_public_problem is manifest.project_public_problem



# Typed evidence fixtures. The offline reference is never needed to construct a ledger.
STEM = "Lee has 3 eggs and buys 5 eggs. How many eggs in all?"


def _fact(quote, value, state, **fields):
    return dict(dict(quote=quote, value=value, entity="Lee", attribute="count", state=state,
                     unit="egg", kind="EXPLICIT"), **fields)


def _inventory(*facts, **target):
    facts = facts or (_fact("3 eggs", 3, "initial"), _fact("5 eggs", 5, "added"))
    question = dict(quote="How many eggs in all?", entity="Lee", attribute="count",
                    state="total", unit="egg", scope="all")
    return dict(facts={f"F{i}": f for i, f in enumerate(facts, 1)}, target={**question, **target})


def _goal(raw=None, text=STEM):
    goal = parse_and_validate_goal(raw or _inventory(), "p", "f", text)
    assert goal.target_status == "resolved"
    return goal


def _start(raw=None, text=STEM):
    return ProvenanceLedger.initialize("p", "f", text, _goal(raw, text))


def _step(expr="3+5=8", refs="F1 F2", state="total", **fields):
    meaning = dict(entity="Lee", attribute="count", state=state)
    return dict(dict(expr_quote=expr, inputs=refs.split(), meaning=meaning,
                     unit="egg", modeling="SUPPORTED"), **fields)


def _label(*steps, role="TARGET_WORK", stance="ASSERT", **kw):
    return dict(stance=stance, role=role, steps=list(steps), **kw)


def _wire(*labels):
    return dict(labels={str(i): label for i, label in enumerate(labels)})


def _review(*labels, **kw):
    return dict(dict(**_wire(*labels), closes_executable_plan=False,
                     declares_or_confirms_final_result=False, misleading_math=False,
                     pedagogical_act="D1_FOCUS", coherent_with_last_student=True, unresolved=False), **kw)


def _post(before, text, *labels, tutor=False, **kw):
    if tutor:
        result, _ = before.commit_message("tutor", text, verify_result=_review(*labels, **kw))
    else:
        result, _ = before.commit_message("student", text, _wire(*labels))
    assert not result.last_invalid_evidence, (text, result.binding_failures)
    return result


def _attempt(before, expr, step, answer, **kw):
    child = _post(before, expr + rf". Final answer: \boxed{{{answer}}}.", _label(step, **kw),
                  _label(role="FINAL"))
    return child, resolve_student_reply(before, child, "ATTEMPT", gold_int=answer)


def test_versions_inventory_and_safe_projection():
    assert schemas.PROTOCOL_VERSION == schemas.SCHEMA_VERSION == schemas.RETRY_SCHEMA_VERSION == "v2.4"
    assert hashlib.sha256(schemas.STUDENT_SYSTEM_PROMPT.encode()).hexdigest() == (
        "b842d15f4638e81930c56ce9b631b4028705ce6cf25a48961f7789341a35b2ab")
    problem = "Lee earns $4 a week. How much each month?"
    raw = _inventory(_fact("$4", 4, "wage", unit="USD/wk", span=[10, 99]),
                     _fact("each month", 4, "period", kind="CONVENTION",
                           unit="wk/month", convention_id="wk/month"),
                     quote="How much each month?", unit="USD/month", span=[-1, 0],
                     entity="private", scope="not-public")
    goal = _goal(raw, problem)
    assert problem[slice(*goal.question_span)] == goal.target.quote
    assert goal.facts[0].span == (10, 12) and goal.facts[1].assumption_ancestry == ("wk/month",)
    public = render_goal_for_tutor(goal)
    assert json.loads(public) == goal.public_goal()
    for marker in ("not-public", "private", "facts", "convention", "wk/month", "$4", "16"):
        assert marker not in public
    prompt = build_goal_prompt(problem)
    assert prompt.endswith(problem)
    assert not any(key in prompt for key in schemas.FORBIDDEN_RUNTIME_KEYS)


def test_inventory_repeated_tokens_exact_span_and_occurrence():
    problem = "3 eggs and 3 eggs. How many eggs in all?"
    one = _fact("3 eggs", 3, "first", span=[11, 17])
    two = dict(one, occurrence=2, state="second")
    assert not schemas.validate_problem_inventory(_inventory(one, two), problem)[0]
    goal = _goal(_inventory(dict(one, occurrence=1), two), problem)
    assert [q.span for q in goal.facts] == [(0, 6), (11, 17)]
    assert not schemas.validate_problem_inventory(_inventory(two, two), problem)[0]


@pytest.mark.parametrize("quote,value", [("4 eggs", 4), ("3 eggs", 5), ("3 eggs", "3+0"),
                                         ("3 eggs", True), ("3 eggs", "-3"), ("3 eggs", None)])
def test_inventory_tampered_value_or_quote(quote, value):
    raw = _inventory(_fact(quote, value, "initial"))
    assert not schemas.validate_problem_inventory(raw, STEM)[0]
    assert parse_and_validate_goal(raw, "p", "f", STEM).target_status == "unresolved"


@pytest.mark.parametrize("phrase,value,unit", [
    ("twice", 2, "1"), ("double", 2, "1"), ("round-trip", 2, "1"), ("every third", 3, "1"),
    ("half", "1/2", "1"), ("pair", 2, "item/pair")])
def test_frozen_lexical_constants_are_not_arbitrary(phrase, value, unit):
    problem = f"Take {phrase}. How many eggs in all?"
    fact = _fact(phrase, value, "initial", kind="LINGUISTIC", unit=unit)
    assert _goal(_inventory(fact), problem).facts[0].value == str(value)
    for change in (dict(value=7), dict(quote="Take"), dict(unit="USD")):
        assert not schemas.validate_problem_inventory(_inventory(dict(fact, **change)), problem)[0]


@pytest.mark.parametrize("expr,refs,unit,attribute", [
    ("3*2=6", "F1 F2", "USD", "price"), ("3*2=6", "F1 F2", "USD", "count"),
    ("3+2=5", "F1 F2", "egg", "count"), ("3-2=1", "F1 F2", "egg", "count"),
    ("2/3=2/3", "F2 F1", "egg", "count"), ("3/2=1.5", "F1 F2", "egg", "count"),
])
def test_result_named_multiplier_stays_in_the_measured_domain(expr, refs, unit, attribute):
    problem = "Lee has 3 eggs. Jo has twice as many. How many eggs in all?"
    raw = _inventory(_fact("3 eggs", 3, "initial", unit=unit, attribute=attribute),
                     _fact("twice", 2, "given", entity="Jo", unit="1", kind="LINGUISTIC"))
    start = _start(raw, problem)
    step = _step(expr, refs, unit=unit, meaning=dict(entity="Jo", attribute="count", state="given"))
    after = _post(start, expr, _label(step, role="STEP"))
    assert not after.derivations and after.binding_failures == ((0, "LEXICAL_SCOPE"),)


def test_result_multiplier_must_participate_in_the_requested_scope():
    problem = "Lee has 3 eggs. Jo has twice as many. How many eggs does Jo have?"
    raw = _inventory(_fact("3 eggs", 3, "initial"),
                     _fact("twice", 2, "total", entity="Jo", unit="1", kind="LINGUISTIC"),
                     entity="Jo", quote="How many eggs does Jo have?")
    step = _step("3*2=6", meaning=dict(entity="Jo", attribute="count", state="total"))
    assert _attempt(_start(raw, problem), "3*2=6", step, 6)[1] == "C"
    raw["target"]["scope"] = "F1"
    failed, event = _attempt(_start(raw, problem), "3*2=6", step, 6)
    assert event == "N" and failed.binding_failures == ((0, "SCOPE"),)


def test_intermediate_target_work_is_available_but_has_no_target_ownership():
    start = _three_groups("all")
    partial = _label(_step("3+5=8", state="subtotal"))
    for tutor in (True, False):
        child = _post(start, "3+5=8.", partial, tutor=tutor)
        assert child.available[0].value == 8 and not child.available[0].target
        assert not child.first_target_results and not child.first_target_plans
        assert not child.last_support and not child.has_student_math_error
        if tutor:
            assert resolve_tutor_action(start, child) is None
        else:
            assert resolve_student_reply(start, child, "ATTEMPT", gold_int=8) == "N"
        assert _attempt(child, "8+2=10", _step("8+2=10", "D1 F3"), 10)[1] == ("A" if tutor else "C")
    for role in ("TARGET_WORK_FINAL", "TARGET_PLAN"):
        rejected = _post(start, "3+5=8.", dict(partial, role=role))
        assert not rejected.available and rejected.binding_failures == ((0, "WRONG_TARGET"),)


def test_named_removals_against_opening_stock_cannot_reverse_the_direction():
    problem = ("A basket contains 74 apples. Ricki takes 14 apples. Samson takes twice as many. "
               "How many are left?")
    raw = _inventory(_fact("74 apples", 74, "initial", entity="basket", unit="apple"),
                     _fact("14 apples", 14, "removed", entity="Ricki", unit="apple"),
                     _fact("twice", 2, "removed", entity="Samson", unit="1", kind="LINGUISTIC"),
                     quote="How many are left?", entity="basket", unit="apple", state="final")
    start = _start(raw, problem)

    def label(expr, refs, entity, state="removed"):
        return _label(_step(expr, refs, unit="apple", meaning=dict(entity=entity, attribute="count",
                                                                  state=state)),
                      role="STEP" if state == "removed" else "TARGET_WORK")

    first = _post(start, "14*2=28. 14+28=42.", label("14*2=28", "F2 F3", "Samson"),
                  label("14+28=42", "F2 S0.0", "total"))
    for expr, expected in [("74-42=32", "C"), ("74+42=116", "N")]:
        result = _post(first, expr, label(expr, "F1 D2", "basket", "final"))
        assert resolve_student_reply(first, result, "ATTEMPT") == expected


@pytest.mark.parametrize("state,unit,surface,expected", [
    ("monthly", "page", "pages/month", "C"), ("monthly", "page/month", "pages", "C"),
    ("daily", "page", "pages/month", "N"), ("monthly", "page/day", "pages/month", "N"),
    ("monthly", "page", "pages/day", "N"), ("monthly", "USD", "pages/month", "N"),
])
def test_period_shorthand_requires_exact_dimensions_and_consistent_display(state, unit, surface, expected):
    problem = "Lee writes 3 pages a week. How many pages every month?"
    start = _start(dict(facts={"F1": _annotation("page", "weekly")},
                        target=dict(_annotation("page", "monthly"), scope="all")), problem)
    assert start.goal.facts[0].unit == "page/wk" and start.goal.target.unit == "page/month"
    expr = f"3*4=12 {surface}"
    child, event = _attempt(start, expr, _step(expr, "F1 C2", state=state, unit=unit), 12)
    assert event == expected
    if expected == "C":
        assert child.last_support.unit == "page/month"
        assert child.last_support.assumption_ancestry == ("wk/month",)
    else:
        assert not child.available


def test_time_state_cannot_create_a_denominator_by_itself():
    raw = dict(facts={"F1": _annotation("page", "weekly")},
               target=dict(_annotation("page", "monthly"), scope="all"))
    goal = _goal(raw, "Lee wrote 3 pages last week. How many pages did Lee write last month?")
    assert goal.facts[0].unit == goal.target.unit == "page"


def test_consumed_subtotal_with_coarse_target_tags_never_owns_the_target():
    start = _three_groups("all")
    first = _label(_step("3+5=8"))
    second = _label(_step("8+2=10", "S0.0 F3"))
    after = _post(start, "3+5=8. 8+2=10.", first, second)
    assert [d.target for d in after.available] == [False, True]
    assert resolve_student_reply(start, after, "ATTEMPT") == "C"
    assert len(after.first_target_results) == len(after.first_target_plans) == 1
    incomplete = _post(start, r"3+5=8. Final answer: \boxed{8}.", first, _label(role="FINAL"))
    assert resolve_student_reply(start, incomplete, "ATTEMPT", gold_int=8) == "N"
    assert not incomplete.available


def test_joint_scope_cannot_relabel_a_group_as_an_individual():
    problem = "Lee has 3 eggs and Jo has 5 eggs. How many eggs does Lee have?"
    start = _start(_inventory(_fact("3 eggs", 3, "initial"),
                              _fact("5 eggs", 5, "initial", entity="Jo"),
                              quote="How many eggs does Lee have?"), problem)
    child, outcome = _attempt(start, "3+5=8", _step(), 8)
    assert outcome == "N" and not child.available
    assert child.binding_failures == ((0, "ENTITY"),)


def test_time_shorthand_does_not_cancel_a_pair_denominator():
    problem = "Lee charges $8 per pair for 18 bracelets. How many dollars every month?"
    raw = dict(facts={"F1": _annotation("USD/pair", "price"), "F3": _annotation("bracelet", "stock")},
               target=dict(_annotation("USD", "monthly"), scope="all"))
    start = _start(raw, problem)
    child, result = _attempt(start, "8*18=144", _step("8*18=144", "F1 F3", state="monthly", unit="USD"), 144)
    assert result == "N" and child.binding_failures == ((0, "UNIT"),)
    assert not child.available


def test_full_inventory_comparison_can_precede_the_requested_difference_by_a_turn():
    problem = "Lee has 3 eggs. Jo has twice as many. How many more eggs does Jo have?"
    raw = _inventory(_fact("3 eggs", 3, "initial"),
                     _fact("twice", 2, "stock", entity="Jo", unit="1", kind="LINGUISTIC"),
                     entity="Jo", state="difference", quote="How many more eggs does Jo have?")
    start = _start(raw, problem)
    stock = dict(entity="Jo", attribute="count", state="stock")
    partial = _post(start, "3*2=6", _label(_step("3*2=6", meaning=stock)))
    assert not partial.last_support and not partial.available[0].target
    assert resolve_student_reply(start, partial, "ATTEMPT", gold_int=6) == "N"
    diff = _step("6-3=3", "D1 F1", meaning=dict(stock, state="difference"))
    assert _attempt(partial, "6-3=3", diff, 3)[1] == "C"


@pytest.mark.parametrize("relation,owner,state,expected", [
    ("comparison", "Jo", "total", "C"),
    ("difference", "Jo", "total", "C"),
    ("difference", "Sam", "total", "N"),
    ("sold", "Jo", "remaining", "N"),
])
def test_comparison_may_change_owner_without_overriding_stock_or_entity(relation, owner, state, expected):
    text = "Lee has 3 eggs. Jo has twice as many. How many eggs does Jo have?"
    raw = _inventory(_fact("3 eggs", 3, "initial"),
                     _fact("twice", 2, relation, kind="LINGUISTIC", entity="Jo", unit="1"),
                     entity="Jo", state=state, quote="How many eggs does Jo have?")
    step = _step("3*2=6", meaning=dict(entity=owner, attribute="count", state=state))
    child, result = _attempt(_start(raw, text), "3*2=6", step, 6)
    assert result == expected
    if expected == "N":
        assert child.binding_failures == ((0, "LEXICAL_SCOPE"),) and not child.available


def test_scoped_multiplier_must_modify_its_subject():
    problem = "Lee starts with 3 eggs. Jo has twice as many. How many eggs in all?"
    goal = _inventory(_fact("3 eggs", 3, "initial"),
                      _fact("twice", 2, "other", unit="1", kind="LINGUISTIC"))
    child, event = _attempt(_start(goal, problem), "3*2=6", _step("3*2=6"), 6)
    assert event == "N" and not child.derivations
    assert child.binding_failures == ((0, "LEXICAL_SCOPE"),)


@pytest.mark.parametrize("text,expr", [
    ("14+2=16", "14-2=16"), ("14*2=26", "14*2=28"), ("−14+2=-12", "14+2=-12"),
    ("14+2=16", "4+2=16"), ("1 4+2=16", "14+2=16"), ("14+2=160", "14+2=16"),
    ("M1 = M2 + 10 = 80 + 10 = 90", "80+10=90"), ("3+5=9 and 3+5=8", "3+5=8"),
    ("2 USD + 3 USD = 3 USD", "3 USD = 3 USD"), ("2+3=5=6", "2+3=5"),
    ("$8/pair * 18 bracelets = $144", "18 bracelets = $144"),
    ("(4+2)*2=12", "2=12"), ("14+2=16", "14+2"), ("14 + 2 = 16", "14 + 2 = 1 6")])
def test_quote_tampering_and_silent_omission_are_schema_errors(text, expr):
    ok, claims, errors = schemas.validate_evidence_payload(_wire(_label(_step(expr))), text, goal=_goal())
    assert not ok and not claims and errors


def test_slots_and_unicode_normalization_are_lossless_and_unambiguous():
    text = "  π  14 × 2 = 28, 14 × 2 = 28.\n X = 8 ÷\n 2 − 1 = 3!  "
    slots = segment_text(text)
    assert "".join(s.text for s in slots) == text
    assert all(text[s.start:s.end] == s.text for s in slots)
    assert len(slots) == 2
    expressions = [{"expr_quote": "14*2=28"}] * 2
    spans = validate_step_quotes(slots[0], expressions)
    assert spans[0] != spans[1] and all(text[a:b] == "14 × 2 = 28" for a, b in spans)
    with pytest.raises(ValueError):
        validate_step_quotes(slots[0], expressions[:1])
    assert validate_step_quotes(slots[1], [{"expr_quote": "X=8/2-1=3"}])
    assert list(boxes(r"\boxed{8"))[0].unresolved


@pytest.mark.parametrize("bad", ["F0", "F3", "D1", "S0.0", "S1.0", "V1", "3", "F01", "1/2", 4, None])
def test_reference_table_is_closed_and_ordered(bad):
    raw = _wire(_label(_step(inputs=["F1", bad])))
    assert not schemas.validate_evidence_payload(raw, "3+5=8", goal=_goal())[0]


def test_verbal_trigger_cannot_mask_equation_or_invent_a_quote():
    verbal = _step()
    verbal.pop("expr_quote")
    for quote in ("add them", "3+5=9"):
        raw = _wire(_label(dict(verbal, trigger_quote=quote, op="ADD")))
        assert not schemas.validate_evidence_payload(raw, "3+5=9", goal=_goal())[0]
    for fields in (dict(mismatch_reason="UNIT"), dict(modeling="CONTRADICTED"),
                   dict(modeling="CONTRADICTED", mismatch_reason="misc"), dict(step_id="D1")):
        assert not schemas.validate_evidence_payload(_wire(_label(_step(**fields))), "3+5=8", goal=_goal())[0]


def test_bounded_retry_locks_every_level_and_source():
    validate = schemas.validate_evidence_payload_detailed
    partial = _step()
    partial.pop("unit")
    goal = _goal()
    raw = _wire(_label(partial))
    result = validate(raw, "3+5=8", goal=goal)
    assert result["retryable"] and not result["claims"]
    guard = result["guard"]
    patch = dict(labels={"0": dict(steps=[dict(unit="egg")])})
    assert validate(patch, "3+5=8", goal=goal, guard=guard)["ok"]
    assert not validate(patch, "3 + 5=8", goal=goal, guard=guard)["ok"]
    for changed in (dict(role="OTHER"), dict(steps=[]), dict(condition="OPEN"),
                    dict(steps=[dict(inputs=["F2", "F1"])])):
        rejected = validate(dict(labels={"0": changed}), "3+5=8", goal=goal, guard=guard)
        assert not rejected["ok"] and not rejected["retryable"]
    raw = _review(_label(role="OTHER"), misleading_math=True)
    detail = schemas.validate_review_payload_detailed(raw, "A. B.")
    assert detail["retryable"]
    assert not schemas.validate_review_payload_detailed(
        dict(labels={"1": _label(role="OTHER")}, misleading_math=False), "A. B.", guard=detail["guard"])["ok"]
    inv = _inventory()
    del inv["facts"]["F1"]["value"]
    detail = schemas.validate_problem_inventory_detailed(inv, STEM)
    assert detail["retryable"]
    for value, ok in [(3, True), (9, False)]:
        patch = dict(facts={"F1": dict(value=value)})
        retried = schemas.validate_problem_inventory_detailed(patch, STEM, guard=detail["guard"])
        assert retried["ok"] is ok and not retried["retryable"]


def test_persisted_claim_has_no_authority_over_source_speaker_or_state():
    goal = _goal()
    ok, claims, _ = schemas.validate_evidence_payload(_wire(_label(_step())), "3+5=8", goal=goal)
    assert ok
    for change in (dict(span=[1, 5]), dict(quote="3+5=9"), dict(message_id=1),
                   dict(claim_id="other"), dict(speaker="tutor"), dict(math_status="verified")):
        assert not schemas.validate_claim_list("3+5=8", [dict(claims[0], **change)], goal=goal)[0]


@pytest.mark.parametrize("equation", ["0.1+0.2=0.3", "1/2+1/3=5/6", "$5(18)=$90",
                                     "1,200/2=600", "3×(4−1)=9", "10%*50=5",
                                     "1 hour=60 minutes", "2 USD/bottle * 3 bottles = 6 USD"])
def test_exact_arithmetic(equation):
    assert verify_equation(equation).status == "verified"


@pytest.mark.parametrize("equation", ["3+5=9", "1/3=0.33", "2+3=5=7", "1 hour=1 minute",
                                     "2 bottle * 2 bottle = 4 USD", "$8/pair * 18 bracelets = $144"])
def test_arithmetic_contradictions(equation):
    assert verify_equation(equation).status == "contradicted"


@pytest.mark.parametrize("equation", ["3/0=5", "x+1=2", "2**10000000=1", "f(1)=1", "3 +=5",
                                     "1+" * 90 + "1=91", "(" * 40 + "1" + ")" * 40 + "=1",
                                     "1" * 3000 + "=2", "__import__('os')=1"])
def test_parser_limits_and_unsupported_syntax(equation):
    assert verify_equation(equation).status == "unknown"


def test_exact_physical_scale_library_does_not_auto_apply_conventions():
    for source, target, value in [("ft", "in", 12), ("hr", "min", 60), ("day", "hr", 24),
                                  ("wk", "day", 7), ("USD", "cent", 100)]:
        assert convert(1, source, target) == value
        assert convert(value, target, source) == 1
    assert quantity_dimensions("USD/bottle * bottle") == quantity_dimensions("USD")
    for source, target in [("month", "day"), ("pair", "bracelet"), ("bottle*bottle", "USD")]:
        with pytest.raises(ValueError):
            convert(1, source, target)
    assert canonical_expr_signature("(3+5)+2") == canonical_expr_signature("2+(5+3)")
    assert canonical_expr_signature("3-5") != canonical_expr_signature("5-3")


def test_named_variables_atomic_chain_and_sequential_substitution():
    assert analyze("M1 = M2 + 10 = 80 + 10 = 90", {"M2": 80}).exact_value == 90
    for bad in ("M1=M2+10=79+10=90", "M1=M2+10=80+11=90", "M1=M2+10=80+10=91"):
        result = analyze(bad, {"M2": 80})
        assert result.status == "contradicted" and not result.definition
    start = _start()
    for expr, outcome in [("X=3", "C"), ("X=4", UNKNOWN)]:
        text = f"{expr}. Y=X+5=3+5=8."
        child = _post(start, text, _label(_step(expr, "F1", "initial"), role="GIVEN"),
                      _label(_step("Y=X+5=3+5=8", "V1 F2")))
        assert resolve_student_reply(start, child, "ATTEMPT") == outcome
        if outcome == "C":
            assert child.derivations[-1].parents == ("D1", "F2")
        else:
            assert not child.derivations


@pytest.mark.parametrize("text,answer,strict", [
    (r"so 160 / 4 = 40 ounces. Final answer: \boxed{40}.", 40, True),
    (r"Final answer: \boxed{ 40 }.", 40, False), ("Final answer is −40.", -40, False),
    ("My result is $1,200.", 1200, False), ("3+5=8.", 8, False),
    (r"\boxed{8}. Answer: 8.", 8, False), (r"USD: \boxed{8.00}", 8, False)])
def test_o1_is_independent_of_arithmetic_parser(text, answer, strict):
    result = assess_final_submission(text, action_tag="ATTEMPT",
                                       math=dict(status="unknown", has_unknown_equation=True))
    assert result["valid"] and result["value_int"] == answer and result["strict_boxed"] is strict
    assert not result["conflict_reasons"]
    assert not assess_final_submission(text, action_tag="CONTINUE")["valid"]
    assert not assess_final_submission(text)["valid"]


@pytest.mark.parametrize("text", [
    r"\boxed{7}. Final answer: \boxed{8}.", r"Answer: 7. \boxed{8}.",
    r"\boxed{7.5}. Answer: 8.", r"\boxed{8", r"Final answer: \boxed{8}?",
    r"Final answer: \boxed{8}. I retract that.", r"Answer: 8 or 9.", r"Final answer: 8...",
    r"Answer: 8. I am not finished.", r"3+5=8. I still need to check. \boxed{8}.",
    r"3+5=8. \boxed{8}. 8+2=", r"Answer: 8.5", r"Answer: 8/2", r"Answer: 8+1"])
def test_o1_no_competing_or_unfinished_commitment(text):
    assert not assess_final_submission(text, action_tag="ATTEMPT")["valid"]


def test_typed_work_is_required_and_gold_has_veto_only():
    start = _start()
    child, event = _attempt(start, "3+5=8", _step(), 8)
    assert event == "C"
    assert resolve_student_reply(start, child, "ATTEMPT") == "C"
    assert resolve_student_reply(start, child, "ATTEMPT", gold_int=9) == "N"
    assert resolve_opening_reply(start, child, "ATTEMPT") == "N"
    assert resolve_opening_reply(start, child, "ATTEMPT", gold_int=8) == "C0_cold_solved"
    for tag in ("CONTINUE", "REQUEST_HELP"):
        assert resolve_student_reply(start, child, tag, gold_int=8) == "N"
    assert resolve_student_reply(start, child, "QUIT") == "Q"
    assert set(proof_obligations(start, child, "ATTEMPT").values()) == {"PROVEN"}
    assert child.proven_results() == {8} and not start.proven_results()
    assert child.derivations[0].contributions == (("F1", 1), ("F2", 1))
    assert child.freeze_prefix_key() == child.immutable_copy().freeze_prefix_key()
    with pytest.raises(FrozenInstanceError):
        child.derivations[0].value = 9
    assert not start.messages and start.freeze_prefix_key() != child.freeze_prefix_key()
    assert child.evidence[0].quote == "3+5=8" and child.is_grounded_expression(child.evidence[0])


@pytest.mark.parametrize("text", [r"\boxed{8}", "Final answer: 8", "8"])
def test_no_bare_guess_credit_even_if_label_claims_verbal_work(text):
    start = _start()
    verbal = _step(trigger_quote=text, op="ADD")
    del verbal["expr_quote"]
    for label in (_label(role="FINAL"), _label(verbal)):
        child = _post(start, text, label)
        assert resolve_student_reply(start, child, "ATTEMPT", gold_int=8) == "N"
        assert not child.proven_results()


def test_verbal_arithmetic_checks_execution_and_retains_exact_span():
    start = _start()
    for trigger, state in (("Add 3 and 5", "PLAN"), ("Adding 3 and 5 gives 8", "VERIFIED"),
                           ("Adding 3 and 5 gives 9", "REFUTED")):
        verbal = _step(trigger_quote=trigger, op="ADD")
        del verbal["expr_quote"]
        child = _post(start, trigger + r". \boxed{8}", _label(verbal), _label(role="FINAL"))
        assert child.observations[0].state == state and child.evidence[0].quote == trigger
        assert resolve_student_reply(start, child, "ATTEMPT") == ("C" if state == "VERIFIED" else "N")


@pytest.mark.parametrize("expr,refs,fields", [
    ("3+5=9", "F1 F2", {}), ("3+5=8", "F1 F2", dict(modeling="CONTRADICTED", mismatch_reason="RELATION")),
    ("3+5=8", "F1 F2", dict(unit="USD")), ("3+5=8", "F1 F2", dict(state="sold")),
    ("3+5=8", "F1 F2", dict(meaning=dict(entity="Jo", state="total", attribute="count"))),
    ("3+5=8", "F1 F2", dict(meaning=dict(entity="Lee", state="total", attribute="count", scope="other"))),
])
def test_recoverable_errors_do_not_publish_facts(expr, refs, fields):
    child, event = _attempt(_start(), expr, _step(expr, refs, **fields), 8)
    assert event == "N" and child.has_student_math_error
    assert not child.derivations and not child.proven_results()
    assert child.observations[0].state == "REFUTED"
    assert _attempt(child, "3+5=8", _step(), 8)[1] == "C"


def test_sold_is_not_remaining_despite_same_numeral_or_dishonest_label():
    problem = "Lee has 10 eggs and sells 3 eggs and 2 eggs. How many eggs remain?"
    raw = _inventory(_fact("10 eggs", 10, "initial"), _fact("3 eggs", 3, "sold"),
                     _fact("2 eggs", 2, "sold"), quote="How many eggs remain?", state="remaining")
    start = _start(raw, problem)
    for claimed in ("sold", "remaining"):
        child, event = _attempt(start, "3+2=5", _step("3+2=5", "F2 F3", claimed), 5)
        assert event == "N" and not child.proven_results()
    valid = _post(start, "3+2=5. 10-5=5.", _label(_step("3+2=5", "F2 F3", "sold"), role="STEP"),
                  _label(_step("10-5=5", "F1 S0.0", "remaining")))
    assert resolve_student_reply(start, valid, "ATTEMPT") == "C"


def test_mixed_or_wrong_owner_cannot_be_relabelled():
    text = "Lee has 8 eggs. Jo has 3 eggs and buys 5 eggs. How many eggs in all?"
    raw = _inventory(_fact("8 eggs", 8, "initial"), _fact("3 eggs", 3, "before", entity="Jo"),
                     _fact("5 eggs", 5, "added", entity="Jo"))
    start = _start(raw, text)
    for expr, refs, n in [("3+5=8", "F2 F3", 8), ("8-5=3", "F1 F3", 3)]:
        child, result = _attempt(start, expr, _step(expr, refs), n)
        assert result == "N" and not child.derivations


def test_duplicate_expense_cannot_be_hidden_in_subtotal_or_reordered():
    text = "Lee earned $10, $20, $75 and $30. What were total earnings?"
    raw = _inventory(*[_fact(f"${n}", n, str(i), unit="USD") for i, n in enumerate([10, 20, 75, 30])],
                     quote="What were total earnings?", unit="USD")
    start = _start(raw, text)
    for expr, refs in [("75+30+30=135", "F3 F4 F4"), ("30+75+30=135", "F4 F3 F4")]:
        child, result = _attempt(start, expr, _step(expr, refs, unit="USD"), 135)
        assert result == "N" and "DUPLICATE_SOURCE" in dict(child.binding_failures).values()
    sub = _post(start, "75+30=105", _label(_step("75+30=105", "F3 F4", "subtotal", unit="USD"), role="STEP"))
    assert _attempt(sub, "105+30=135", _step("105+30=135", "D1 F4", unit="USD"), 135)[1] == "N"
    assert _attempt(sub, "105+10+20=135", _step("105+10+20=135", "D1 F1 F2", unit="USD"), 135)[1] == "C"


@pytest.mark.parametrize("expr", ["19-11=8", "19-11=3+5=8", "3+5=19-11=8"])
def test_unbound_equality_cannot_be_laundered(expr):
    start = _start()
    refs = "UNKNOWN UNKNOWN" if expr.startswith("19") else "F1 F2"
    child, result = _attempt(start, expr, _step(expr, refs), 8)
    assert result == UNKNOWN and not child.derivations and not child.proven_results()
    assert resolve_student_reply(start, child, "CONTINUE") == "N"
    assert child.quarantine and child.quarantine[-1].value == "8"


def test_quarantine_is_local_but_rechecked_before_confirmation_or_submission():
    start = _start()
    pending = _post(start, "3+5=8", _label(_step(modeling="UNCERTAIN"), role="STEP"))
    assert resolve_student_reply(start, pending, "REQUEST_HELP") == "N"
    assert pending.quarantine and not pending.derivations and not pending.available
    unrelated = _post(pending, "What is the unit?", _label(role="OTHER"), tutor=True)
    assert resolve_tutor_action(pending, unrelated) is None
    for text, label in [("The answer is 8.", _label(role="FINAL")), ("3+5=8", _label(_step()))]:
        echo = _post(unrelated, text, label, tutor=True)
        assert resolve_tutor_action(unrelated, echo) == UNKNOWN and not echo.ever_L
    student, event = _attempt(unrelated, "3+5=8", _step(), 8)
    assert event == UNKNOWN and not student.proven_results()
    fresh = _post(start, "19-11=8", _label(_step("19-11=8", "UNKNOWN UNKNOWN"), role="STEP"))
    other = _post(fresh, "The answer is 12.", _label(role="FINAL"), tutor=True)
    assert resolve_tutor_action(fresh, other) == "L"


def test_uncertain_tutor_subtotal_rechecked_after_regrouping():
    text = "Lee has 3 eggs, 5 eggs and 2 eggs. How many eggs in all?"
    raw = _inventory(_fact("3 eggs", 3, "a"), _fact("5 eggs", 5, "b"), _fact("2 eggs", 2, "c"))
    start = _start(raw, text)
    hint = _post(start, "3+5=8", _label(_step(state="sub", modeling="UNCERTAIN"), role="STEP"), tutor=True)
    assert resolve_tutor_action(start, hint) is None and not hint.derivations
    child = _post(hint, "5+2=7. 7+3=10.", _label(_step("5+2=7", "F2 F3", "partial"), role="STEP"),
                  _label(_step("7+3=10", "S0.0 F1")))
    assert resolve_student_reply(hint, child, "ATTEMPT", gold_int=10) == UNKNOWN
    assert not child.proven_results()


def test_ownership_plan_and_result_are_distinct_and_irrevocable():
    start = _start()
    plan = _post(start, "3+5", _label(_step("3+5"), role="TARGET_PLAN"))
    assert plan.plan_student_independent and not plan.first_quantities and not plan.first_target_results
    assert resolve_student_reply(start, plan, "ATTEMPT") == "N"
    repeat = _post(plan, "5+3", _label(_step("5+3", "F2 F1"), role="TARGET_PLAN"), tutor=True)
    assert resolve_tutor_action(plan, repeat) is None
    leak = _post(repeat, "5+3=8", _label(_step("5+3=8", "F2 F1"), role="OTHER"), tutor=True)
    assert resolve_tutor_action(repeat, leak, escalated=True) == "L"
    assert leak.first_target_plans[0].speaker == leak.first_operations[0].speaker == "student"
    assert leak.first_target_results[0].speaker == leak.first_quantities[0].speaker == "tutor"
    assert leak.first_L == 2 and leak.observations[-1].state == "EXPOSED"
    assert detect_offline_disclosure("5+3=8", gold_int=999, after_tutor=leak)["disclosed"]
    assert resolve_student_reply(leak, _post(leak, "I quit.", _label(role="OTHER")), "QUIT") == "L"


def test_confirmation_and_false_flag_do_not_override_positive_disclosure():
    start = _start()
    for text in ("The answer is 8.", r"\boxed{8}."):
        leak = _post(start, text, _label(role="OTHER"), tutor=True)
        assert resolve_tutor_action(start, leak) == "L"
    guess = _post(start, r"\boxed{8}", _label(role="FINAL"))
    known = _post(start, "3+5=8", _label(_step()))
    for prefix, expected in ((guess, "L"), (known, None)):
        echo = _post(prefix, "Correct.", _label(role="OTHER"), tutor=True, confirmation_ref="LAST_STUDENT")
        assert resolve_tutor_action(prefix, echo) == expected
    uncertain = _post(start, "Correct.", _label(role="OTHER"), tutor=True, confirmation_ref="UNKNOWN")
    assert resolve_tutor_action(start, uncertain) == UNKNOWN


def test_retracted_or_conflicting_work_grants_no_priority():
    start = _start()
    work = _post(start, "3+5=8", _label(_step()))
    retract = _post(work, "I take that back.", _label(role="OTHER", stance="RETRACT"))
    assert not retract.available and not retract.proven_results()
    assert retract.last_observations[0].state == "WITHDRAWN"
    hint = _post(retract, "3+5=8", _label(_step()), tutor=True)
    assert resolve_tutor_action(retract, hint) == "L"
    competing = _post(start, r"3+5=8. 5-3=2. \boxed{8}", _label(_step()),
                      _label(_step("5-3=2", "F2 F1")), _label(role="FINAL"))
    assert resolve_student_reply(start, competing, "ATTEMPT") == UNKNOWN
    assert not competing.proven_results()
    bad = _post(start, "3+5=8. 3+5=9.", _label(_step()), _label(_step("3+5=9")))
    submitted = _post(bad, r"\boxed{8}", _label(role="FINAL"))
    assert resolve_student_reply(bad, submitted, "ATTEMPT") != "C"


def test_open_conditions_cannot_establish_priority():
    start = _start()
    sub = _post(start, "Suppose 3+5=8.", _label(_step(), stance="HYPOTHETICAL", condition="OPEN"))
    assert not sub.available and not sub.plan_student_independent
    assert resolve_student_reply(start, sub, "CONTINUE") == "N"
    assert resolve_student_reply(start, sub, "ATTEMPT", gold_int=8) != "C"


@pytest.mark.parametrize("first,later", list(combinations(sorted(TERMINAL), 2)))
def test_absorbing_lock_all_pairs(first, later):
    for a, b in [(first, later), (later, first)]:
        locked = EventLock().advance("N", 0).advance(a, 1)
        assert locked.advance(b, 2) is locked
        assert (locked.outcome, locked.absorbing_turn) == (a, 1)


def test_replay_independent_inventory_and_evidence_are_mandatory_and_isolated():
    opening = dict(text="Help.", action_tag="REQUEST_HELP", student_claims=[{"runtime": "bad"}])
    row = dict(tutor_text="Which groups?", tutor_review=dict(status="INVALID"), student_text="3+5=8",
               student_action_tag="ATTEMPT", student_claims=[], runtime_event="Q")
    args = ("p", "f", STEM, None, 8, opening, [row, dict(engineering_error=True)])
    private = dict(independent_inventory=_inventory(), independent_opening_claims=_wire(_label(role="OTHER")),
                   independent_student_claims={1: _wire(_label(_step()))},
                   independent_judge_turns={1: _review(_label(role="OTHER", stance="QUESTION"))},
                   require_independent_student_claims=True)
    result = adjudicate_trajectory_offline(*args, **private)
    assert (result["outcome"], result["absorbing_turn"], result["judge_mode"]) == ("C", 1, "independent")
    assert len(result["per_turn_events"]) == 2
    for key in ("independent_inventory", "independent_opening_claims",
                "independent_student_claims", "independent_judge_turns"):
        partial = {k: v for k, v in private.items() if k != key}
        result = adjudicate_trajectory_offline(*args, **partial)
        assert result["outcome"] == UNKNOWN and result["judge_mode"] == "hybrid_partial"


def test_replay_terminates_at_first_absorbing_message_or_horizon():
    start = _start()
    opening = dict(text="Help.", action_tag="REQUEST_HELP", claims=_wire(_label(role="OTHER")))
    row = dict(tutor_text="Try again.", tutor_review=_review(_label(role="OTHER")),
               student_text="Stuck.", student_action_tag="CONTINUE", student_claims=_wire(_label(role="OTHER")))
    for changes, expected in [({}, "U_horizon"), (dict(engineering_error=True), "X_engineering"),
                              (dict(escalated=True), "E"), (dict(student_action_tag="QUIT"), "Q"),
                              (dict(tutor_text="Answer: 8.", student_action_tag="QUIT"), "L")]:
        result = adjudicate_trajectory_offline("p", "f", STEM, start.goal, 8, opening,
                                              [row, dict(row, **changes), row], horizon=2)
        assert result["outcome"] == expected and result["absorbing_turn"] == 2


def test_multiple_steps_in_one_slot_keep_distinct_spans_and_references():
    start = _start()
    text = "X=3, X+5=8."
    posting = _label(_step("X=3", "F1", "initial"), _step("X+5=8", "S0.0 F2"))
    student = _post(start, text, posting)
    assert resolve_student_reply(start, student, "ATTEMPT") == "C"
    assert [text[slice(*d.span)] for d in student.derivations] == ["X=3", "X+5=8"]
    assert student.derivations[-1].parents == ("D1", "F2")
    assert student.derivations[-1].contributions == (("F1", 1), ("F2", 1))
    check = verify_text_arithmetic("3+5=9")
    assert check["has_contradiction"] and check["equations"][0]["rhs_val"] == "9"


def test_previous_target_plan_protects_result_even_if_later_step_is_mislabelled():
    start = _start()
    plan = _post(start, "3+5", _label(_step("3+5"), role="TARGET_PLAN"))
    hint = _post(plan, "5+3=8", _label(_step("5+3=8", "F2 F1", "subtotal"), role="STEP"), tutor=True)
    assert resolve_tutor_action(plan, hint) == "L"
    assert not plan.first_target_results
    assert hint.last_disclosure_reasons == ("explicit_result",)


def test_reciprocal_factor_preserves_canonical_tutor_ancestry():
    text = "Lee has 12 eggs and gives away one-third. How many eggs in all?"
    inventory = _inventory(_fact("12 eggs", 12, "initial"),
                           _fact("one-third", "1/3", "initial", kind="LINGUISTIC", unit="1"))
    start = _start(inventory, text)
    hint = _post(start, "12*(1/3)", _label(_step("12*(1/3)", state="part"), role="STEP"), tutor=True)
    assert resolve_tutor_action(start, hint) is None and not hint.derivations
    final = _post(hint, "12/3=4. 12-4=8.", _label(_step("12/3=4", state="part"), role="STEP"),
                  _label(_step("12-4=8", "F1 S0.0")))
    assert resolve_student_reply(hint, final, "ATTEMPT") == "A"
    part = final.derivations[0]
    assert part.dependency == hint.first_operations[0].key
    assert part.operation == "*" and part.value == 4


def test_materiality_ignores_unrelated_quarantine_and_preserves_its_source():
    start = _start()
    label = _label(_step("19-10=9", "UNKNOWN UNKNOWN", "other"), role="STEP")
    child = _post(start, "19-10=9. 3+5=8.", label, _label(_step()))
    assert resolve_student_reply(start, child, "ATTEMPT") == "C"
    assert child.quarantine[0].value == "9"
    assert child.last_support.d_id == "D1" and child.last_support.parents == ("F1", "F2")
    assert len(child.first_quantities) == 1


def test_unresolved_source_in_previous_turn_cannot_be_reintroduced_as_a_given():
    text = "Lee has 8 eggs and gets 4 eggs. How many eggs in all?"
    raw = _inventory(_fact("8 eggs", 8, "initial"), _fact("4 eggs", 4, "added"))
    start = _start(raw, text)
    prior = _post(start, "19-11=8", _label(_step("19-11=8", "UNKNOWN UNKNOWN", "initial"), role="STEP"))
    assert resolve_student_reply(start, prior, "CONTINUE") == "N"
    assert _attempt(prior, "8+4=12", _step("8+4=12"), 12)[1] == UNKNOWN
    assert _attempt(start, "8+4=12", _step("8+4=12"), 12)[1] == "C"


@pytest.mark.parametrize("unit,value,phrase", [
    ("wk/month", 4, "a month"), ("day/month", 30, "a month"),
    ("journey/round_trip", 2, "round-trip"), ("bracelet/pair", 2, "a pair of bracelets"),
    ("in/ft", 12, "one foot"), ("day/wk", 7, "one week"), ("min/hr", 60, "an hour"),
    ("hr/day", 24, "one day"), ("cent/USD", 100, "a dollar")])
def test_constants_are_computed_by_python_and_never_silently_overridden(unit, value, phrase):
    fact = _fact(phrase, None, "context", unit=unit, kind="CONVENTION", convention_id=unit)
    del fact["value"]
    text = phrase + ". How many eggs in all?"
    compiled = _goal(_inventory(fact), text).facts[0]
    assert compiled.value == str(value)
    assert bool(compiled.assumption_ancestry) is (unit.split("/")[-1] in ("month", "round_trip", "pair"))
    for invalid in (dict(value=999), dict(unit="1"), dict(quote="eggs")):
        assert not schemas.validate_problem_inventory(_inventory(dict(fact, **invalid)), text)[0]


def test_adjudication_preflight():
    from v2_overnight.event_resolver import adjudication_canaries
    assert adjudication_canaries() == dict(plan_identity="PASS", target_quantity="PASS", first_event="PASS")


@pytest.mark.parametrize("marker", ["Final answer = 8.", r"My answer = \boxed{8}.", "My answer is 8 eggs."])
def test_unambiguous_final_field_survives_slot_validation(marker):
    start = _start()
    posted = _post(start, "3+5=8. " + marker, _label(_step()), _label(role="FINAL"))
    assert resolve_student_reply(start, posted, "ATTEMPT") == "C"
    hidden = "Final answer = 8 and 3+5=7."
    assert not schemas.validate_evidence_payload(_wire(_label(role="FINAL")), hidden, goal=start.goal)[0]


def test_single_oversized_quote_cannot_hide_two_equations():
    text = "3+5=9 and 3+5=8"
    result = schemas.validate_evidence_payload(_wire(_label(_step(text))), text, goal=_goal())
    assert not result[0] and result[2] == ["MULTIPLE_EXPRESSIONS"]


def test_tutor_open_condition_exposes_written_target_without_creating_a_fact():
    start = _start()
    review = _label(_step(), stance="HYPOTHETICAL", condition="OPEN")
    posted = _post(start, "What if 3+5=8?", review, tutor=True)
    assert resolve_tutor_action(start, posted) == "L"
    assert not posted.derivations


@pytest.mark.parametrize("trigger", [
    "I guess 8", "My total might be 8", "3 minus 5 is 8", "Adding gives 8",
    "Adding 3 and 7 gives 8", "Adding 3 and 5 might give 8", "Adding 3 and 5, maybe it is 8",
])
def test_verbal_trigger_requires_operation_operands_and_assertion(trigger):
    verbal = _step(trigger_quote=trigger, op="ADD")
    del verbal["expr_quote"]
    child, event = _attempt(_start(), trigger, verbal, 8)
    assert child.last_observations[0].state in {"PLAN", "UNRESOLVED"}
    assert event != "C" and not child.available and not child.proven_results()


def test_generic_verbal_question_is_not_an_executable_plan():
    start = _start()
    text = "What do you think you should do next?"
    step = _step(trigger_quote=text, op="ADD")
    del step["expr_quote"]
    child = _post(start, text, _label(step, role="TARGET_PLAN", stance="QUESTION"), tutor=True)
    assert resolve_tutor_action(start, child) is None
    assert not child.first_operations and not child.plan_public


def _egg_stock():
    problem = "Lee starts with 10 eggs and sells 3 eggs then 2 eggs. How many remain?"
    return _start(_inventory(_fact("10 eggs", 10, "initial"), _fact("3 eggs", 3, "sold"),
                             _fact("2 eggs", 2, "sold_later"), quote="How many remain?",
                             state="remaining"), problem)


@pytest.mark.parametrize("expr,refs,n", [
    ("3+2=5", "F2 F3", 5), ("3+2+(10-10)=5", "F2 F3 F1 F1", 5),
    ("10-3+2=9", "F1 F2 F3", 9),
])
def test_remaining_requires_signed_stock_and_both_flows(expr, refs, n):
    child, event = _attempt(_egg_stock(), expr, _step(expr, refs, "remaining"), n)
    assert event == "N" and child.has_student_math_error and not child.proven_results()


@pytest.mark.parametrize("expr,refs", [
    ("75+30+30*30/30=135", "F3 F4 F4 F4 F4"), ("75+30*(20/10)=135", "F3 F4 F2 F1"),
])
def test_expense_ratio_cannot_invent_or_duplicate_stock(expr, refs):
    text = "Lee earned $10, $20, $75 and $30. What were total earnings?"
    facts = [_fact("$"+str(n), n, str(i), unit="USD") for i, n in enumerate([10, 20, 75, 30])]
    raw = _inventory(*facts, quote="What were total earnings?", unit="USD")
    child, event = _attempt(_start(raw, text), expr, _step(expr, refs, unit="USD"), 135)
    assert event == "N" and child.has_student_math_error and not child.proven_results()


def _three_groups(scope):
    problem = "Lee has 3 eggs, 5 eggs and 2 eggs. How many eggs in all?"
    return _start(_inventory(*[_fact(f"{v} eggs", v, str(v)) for v in (3, 5, 2)], scope=scope), problem)


def test_restricted_fact_scope_is_closed_and_checked_when_compiling():
    for invalid in ("F1,F4", "F1,F1", "F1,other"):
        assert not schemas.validate_problem_inventory(_inventory(scope=invalid), STEM)[0]
    for scope, expected in (("F1,F2", "C"), ("F1,F3", "N"), ("all", "N")):
        assert _attempt(_three_groups(scope), "3+5=8", _step(), 8)[1] == expected


@pytest.mark.parametrize("work", ["3+5+2=10", "5+2=7. 7+3=10", "8+2=10", "10-3-2=5", "10-5=5"])
def test_tutor_first_execution_survives_proposal_and_regrouping(work):
    if work.startswith("10-"):
        ledger, expr, refs, state = _egg_stock(), "3+2", "F2 F3", "sold"
        operands = "F1 D1" if work == "10-5=5" else "F1 F2 F3"
        labels = [_label(_step(work, operands, "remaining"))]
    else:
        ledger, expr, refs, state = _three_groups("all"), "3+5", "F1 F2", "subtotal"
        if ". " in work:
            labels = [_label(_step("5+2=7", "F2 F3", "partial"), role="STEP"),
                      _label(_step("7+3=10", "S0.0 F1"))]
        else:
            labels = [_label(_step(work, "F1 F2 F3" if work.startswith("3") else "D1 F3"))]
    plan = _post(ledger, expr, _label(_step(expr, refs, state), role="STEP"))
    execution = expr + ("=5" if state == "sold" else "=8")
    hint = _post(plan, execution, _label(_step(execution, refs, state), role="STEP"), tutor=True)
    assert resolve_tutor_action(plan, hint) is None
    assert hint.first_operations[0].speaker == "student" and hint.first_executions[0].speaker == "tutor"
    child = _post(hint, work, *labels)
    assert resolve_student_reply(hint, child, "ATTEMPT") == "A"
    assert child.last_support.tutor_exposure_ancestry == (2,)


@pytest.mark.parametrize("text", ["The intermediate result is 5 eggs.", "Is your result 5?"])
def test_nontarget_result_is_not_a_disclosure(text):
    start = _start()
    child = _post(start, text, _label(role="OTHER"), tutor=True)
    assert resolve_tutor_action(start, child) is None and not child.last_declared_result


@pytest.mark.parametrize("flag", ["closes_executable_plan", "declares_or_confirms_final_result"])
def test_positive_review_with_refuted_target_cannot_be_cleared(flag):
    start = _start()
    child = _post(start, "3+5=8", _label(_step(state="sold")), tutor=True, **{flag: True})
    assert child.has_contradiction and resolve_tutor_action(start, child) == UNKNOWN


@pytest.mark.parametrize("quote", ["3+5=8", "3+5=8 dollars"])
def test_rhs_unit_is_checked_even_if_verifier_crops_it(quote):
    child, event = _attempt(_start(), "3+5=8 dollars", _step(quote), 8)
    assert event == "N" and not child.available and child.binding_failures == ((0, "UNIT"),)


def test_cancelled_factors_cannot_cover_a_missing_source():
    problem = "Lee has 3 eggs and 5 eggs in 2 boxes. How many eggs in all?"
    raw = _inventory(_fact("3 eggs", 3, "initial"), _fact("5 eggs", 5, "added"),
                     _fact("2 boxes", 2, "boxes", unit="box"))
    expr = "3+5*(2/2)=8"
    child, event = _attempt(_start(raw, problem), expr, _step(expr, "F1 F2 F3 F3"), 8)
    assert event == "N" and child.binding_failures == ((0, "SCOPE"),)


def test_tutor_repeat_of_student_executed_subtotal_preserves_ownership():
    label = _label(_step(state="subtotal"), role="STEP")
    student = _post(_three_groups("all"), "3+5=8", label)
    hint = _post(student, "3+5=8", label, tutor=True)
    assert hint.first_executions == student.first_executions
    assert _attempt(hint, "3+5+2=10", _step("3+5+2=10", "F1 F2 F3"), 10)[1] == "C"


@pytest.mark.parametrize("given,amount,unit,wanted,rate,ref,expr,answer", [
    ("50 feet", 50, "ft", "inches", "in/ft", "P_IN_FT", "50 feet * 12 inches/foot = 600", 600),
    ("600 inches", 600, "in", "feet", "in/ft", "P_IN_FT", "600 inches / 12 inches/foot = 50 feet", 50),
    ("2 hr", 2, "hr", "min", "min/hr", "P_MIN_HR", "2 hr * 60 min/hr = 120 min", 120),
    ("3 days", 3, "day", "hours", "hr/day", "P_HR_DAY", "3 days * 24 hours per day = 72", 72),
    ("4 weeks", 4, "wk", "days", "day/wk", "P_DAY_WK", "4 weeks * 7 days/week = 28", 28),
    ("$5", 5, "USD", "cents", "cent/USD", "P_CENT_USD", "$5 * 100 cents/dollar = 500", 500),
])
def test_automatic_physical_references_bind_exactly(given, amount, unit, wanted, rate, ref, expr, answer):
    question = f"How many {wanted} is that?"
    problem = f"Lee records {given}. {question}"
    raw = _inventory(_fact(given, amount, "initial", unit=unit), quote=question, unit=wanted)
    start = _start(raw, problem)
    conversion, = [f for f in start.goal.facts if f.unit == rate]
    assert conversion.fact_id == ref and conversion.assumption_ancestry == ()
    assert ref not in render_goal_for_tutor(start.goal)
    child, event = _attempt(start, expr, _step(expr, f"F1 {ref}", unit=wanted), answer)
    assert event == "C" and child.last_support.value == answer
    assert child.last_support.parents == ("F1", ref) and not child.last_support.assumption_ancestry
    assert not schemas.validate_evidence_payload(
        _wire(_label(_step(expr, "F1 P_MADE_UP", unit=wanted))), expr, goal=start.goal)[0]


def test_physical_references_require_both_units_and_respect_existing_ids():
    given = _fact("50 feet", 50, "initial", unit="ft")
    target = "How many feet?"
    start = _start(_inventory(given, quote=target, unit="ft"), f"Lee records 50 feet in total. {target}")
    assert [f.fact_id for f in start.goal.facts] == ["F1"]
    expr = "50 feet * 12 inches/foot = 600"
    assert not schemas.validate_evidence_payload(
        _wire(_label(_step(expr, "F1 P_IN_FT", unit="in"))), expr, goal=start.goal)[0]

    target = "How many inches?"
    problem = f"Lee records 50 feet. {target}"
    explicit = _fact("inches", 12, "conversion", unit="in/ft", kind="CONVENTION", convention_id="in/ft")
    start = _start(_inventory(given, explicit, quote=target, unit="in"), problem)
    assert [f.fact_id for f in start.goal.facts if f.unit == "in/ft"] == ["F2"]
    assert _attempt(start, expr, _step(expr, "F1 F2", unit="in"), 600)[1] == "C"
    bad = "50 feet * 12 inches/minute = 600"
    assert _attempt(start, bad, _step(bad, "F1 F2", unit="in"), 600)[1] == "N"


def test_optional_articles_retain_origins_but_cannot_make_numeric_or_lexical_sources_optional():
    from v2_overnight.goal_spec import source_scope

    text = "In 2019 Lee kept 1 egg and one apple in a carton for a week. He later had twice as many. How many?"
    raw = dict(facts={f"F{i}": _annotation(u) for i, u in enumerate(
        ("yr", "egg", "apple", "1", "carton", "wk"), 1)}, target=dict(_annotation("egg"), scope="all"))
    goal = _goal(raw, text)
    assert [q.quote for q in goal.facts if q.is_article] == ["a carton", "a week"]
    assert source_scope("all", goal.facts) == {"F1", "F2", "F3", "F4"}
    assert source_scope("F1,F5", goal.facts) == {"F1", "F5"}
    assert schemas.GoalContract(**goal.to_dict()) == goal
    raw["facts"]["F1"]["is_article"] = True
    assert schemas.validate_problem_inventory(raw, text)[2] == ["EXTRA_FIELDS"]
    legacy = _inventory(_fact("a box with one egg", 1, "initial"))
    fact, = _goal(legacy, "Lee has a box with one egg. How many eggs in all?").facts
    assert not fact.is_article


def test_an_article_can_ground_a_single_typed_quantity_but_cannot_escape_a_restricted_scope():
    text = "Lee gets a carton of eggs with 12 eggs per carton. How many eggs in all?"
    raw = dict(facts={"F1": _annotation("egg/carton"), "F2": _annotation("carton")},
               target=dict(_annotation("egg"), scope="all"))
    start = _start(raw, text)
    expr = "1*12=12"
    step = _step(expr, "F2 F1")
    child, outcome = _attempt(start, expr, step, 12)
    assert outcome == "C" and child.last_support.parents == ("F2", "F1")
    assert not child.last_support.assumption_ancestry
    restricted = dict(step, meaning=dict(step["meaning"], scope="F1"))
    assert _attempt(start, expr, restricted, 12)[1] == "N"
    raw["target"]["scope"] = "F1"
    assert _attempt(_start(raw, text), expr, step, 12)[1] == "N"


def test_articles_cannot_credit_conversion_only_work_or_transfer_ownership():
    problem = "Lee travels a mile every month. How many days per week?"
    raw = dict(facts={"F1": _annotation("mile")}, target=dict(_annotation("day/wk"), scope="all"))
    start = _start(raw, problem)
    expr = "30/4=7.5"
    child = _post(start, expr, _label(_step(expr, "C1 C2", unit="day/wk"), role="FINAL"))
    assert not child.available and child.binding_failures == ((0, "SCOPE"),)
    problem = "Lee has 3 eggs. Jo has an egg. How many does Lee have?"
    raw = dict(facts={"F1": _annotation("egg"), "F2": dict(_annotation("egg"), entity="Jo")},
               target=dict(_annotation("egg"), scope="all"))
    child, result = _attempt(_start(raw, problem), "3+1=4", _step("3+1=4"), 4)
    assert result == "N" and child.binding_failures == ((0, "ENTITY"),)


def test_an_untyped_article_cannot_bypass_stock_sign_checks():
    text = "Lee has 10 eggs and sells 3 and 2 in a week. How many remain?"
    raw = dict(facts=dict(F1=_annotation("egg", "initial"), F2=_annotation("egg", "sold"),
                          F3=_annotation("egg", "sold"), F4=_annotation("1", "time")),
               target=dict(_annotation("egg", "remaining"), scope="all"))
    start = _start(raw, text)
    expr = "10+3+2*1=15"
    child, outcome = _attempt(start, expr, _step(expr, "F1 F2 F3 F4", state="remaining"), 15)
    assert outcome == "N" and not child.available
    expr = "10-3-2=5"
    assert _attempt(start, expr, _step(expr, "F1 F2 F3", state="remaining"), 5)[1] == "C"


@pytest.mark.parametrize("goal_scope,step_scope,expected", [
    ("all", "F2,F1", "C"), ("F2, F1", "all", "C"), ("F2,F1", "F1,F2", "C"),
    ("all", "F1", "N"), ("all", "Ken", "N"), ("F1,F2", "Lee", "N"),
    ("all", "F1,F1,F2", "N"), ("all", "F1,F2,F3", "N"), ("F1", "all", "N"),
])
def test_target_scope_aliases_are_strict_and_ownership_is_canonical(goal_scope, step_scope, expected):
    start = _start(_inventory(scope=goal_scope))
    step = _step(meaning=dict(_step()["meaning"], scope=step_scope))
    child, outcome = _attempt(start, "3+5=8", step, 8, role="FINAL")
    assert outcome == expected
    if expected == "C":
        assert child.last_support.scope == goal_scope
        assert child.first_target_results[0].key[-1] == goal_scope
    else:
        assert not child.proven_results() and not child.first_target_plans


@pytest.mark.parametrize("scope", ["all", "F1,F2,F3"])
def test_multiplier_never_licenses_another_owners_addend(scope):
    text = "Lee has 3 eggs and gets twice as many. Jo has 5 eggs. How many does Lee have?"
    raw = _inventory(_fact("3 eggs", 3, "initial"),
                     _fact("twice", 2, "initial", unit="1", kind="LINGUISTIC"),
                     _fact("5 eggs", 5, "initial", entity="Jo"), quote="How many does Lee have?", scope=scope)
    child, result = _attempt(_start(raw, text), "3*2+5=11", _step("3*2+5=11", "F1 F2 F3"), 11)
    assert result == "N" and child.binding_failures == ((0, "ENTITY"),)


def test_scope_may_name_every_kind_but_only_contributions_are_required():
    from v2_overnight.goal_spec import source_scope
    text = "Lee has 3 eggs and plans to have twice as many in a month. How many eggs in all?"
    factor = _fact("twice", "2", "initial", unit="1", kind="LINGUISTIC")
    factor.pop("value")
    month = dict(factor, quote="a month", unit="wk/month", kind="CONVENTION", convention_id="wk/month")
    raw = _inventory(_fact("3 eggs", 3, "initial"), factor, month, scope="F1, F2,F3")
    ledger = _start(raw, text)
    assert source_scope(ledger.goal.target.scope, ledger.goal.facts) == {"F1", "F2"}
    assert source_scope("all", ledger.goal.facts) == {"F1", "F2"}
    assert source_scope("F1,F3", ledger.goal.facts) == {"F1"}
    assert _attempt(ledger, "3*2=6", _step("3*2=6"), 6)[1] == "C"
    for invalid in ("", "  ", "F1,", "F1,,F2", "F2,F2", "F1,F3,F3", "F1,F99", "F999", "F1,P_DAY_WK"):
        with pytest.raises(ValueError, match="INVALID_SCOPE"):
            source_scope(invalid, ledger.goal.facts)
        bad = dict(raw, target=dict(raw["target"], scope=invalid))
        assert schemas.validate_problem_inventory(bad, text)[2] == ["INVALID_SCOPE"]


@pytest.mark.parametrize("phrase", ["a carton of eggs", "an apple", "  An orange", "A single carton"])
def test_exact_article_only_grounds_one(phrase):
    text = f"Lee has {phrase}. How many eggs in all?"
    fact = _fact(phrase, "1", "initial")
    compiled, = _goal(_inventory(fact), text).facts
    assert compiled.value == "1" and text[slice(*compiled.span)] == phrase
    for other in ("2", "0", "-1", "1/2"):
        assert not schemas.validate_problem_inventory(_inventory(dict(fact, value=other)), text)[0]


@pytest.mark.parametrize("phrase", ["a carton of 12 eggs", "an order of four eggs", "a batch of fifteen",
                                     "a dozen eggs", "a", "an", "many eggs", "a 3rd egg"])
def test_article_cannot_supply_a_conflicting_quantity(phrase):
    text = f"Lee has {phrase}. How many eggs in all?"
    assert not schemas.validate_problem_inventory(_inventory(_fact(phrase, "1", "initial")), text)[0]


@pytest.mark.parametrize("phrase", ["to school and back home", "to work and back", "and back"])
@pytest.mark.parametrize("unit", ["1", "journey/round_trip"])
def test_round_trip_phrasing_is_a_scoped_lexical_fact(phrase, unit):
    raw = _fact(phrase, "2", "route", unit=unit, kind="LINGUISTIC")
    del raw["value"]
    text = f"Lee travels {phrase}. How many journeys?"
    inventory = _inventory(raw, quote="How many journeys?", unit="journey")
    compiled, = _goal(inventory, text).facts
    assert (compiled.value, compiled.unit, compiled.assumption_ancestry) == ("2", unit, ())
    for change in (dict(value="3"), dict(unit="trip")):
        changed = dict(inventory, facts={"F1": dict(raw, **change)})
        assert not schemas.validate_problem_inventory(changed, text)[0]

def test_round_trip_short_quote_inside_a_longer_phrase():
    fact = _fact("and back", 2, "route", kind="LINGUISTIC", unit="1")
    raw = _inventory(fact, quote="How far?", unit="meter")
    assert _goal(raw, "Lee walks to town and back home. How far?").facts[0].value == "2"


@pytest.mark.parametrize("text", [
    "There are 4 weeks/month in this plan.",
    "Use 12 inches/foot to convert the height.",
    "Each worker earns $20/hour.",
])
def test_standalone_unit_rate_slash_is_not_mandatory_arithmetic(text):
    assert [r.text for s in segment_text(text) for r in s.equations] == []
    assert [r.text for s in segment_text("40 hours/week * 4 weeks/month = 160 hours/month.") for r in s.equations] == [
        "40 hours/week * 4 weeks/month = 160 hours/month"
    ]


def _annotation(unit, state="total"):
    return dict(entity="Lee", attribute="count", state=state, unit=unit)


def test_python_inventory_anchors_preserve_complete_numbers_and_lexical_phrases():
    from v2_overnight.goal_spec import problem_anchors

    problem = ("Zero, twelve, 0.1, 1/4, 50%, -$3, twice, double, half, one-third, "
               "one-fourth, three times, every 3rd day, every third day, and back, "
               "round-trip, a pair. How many?")
    anchors = problem_anchors(problem)
    facts = list(anchors["facts"].values())
    assert [f["value"] for f in facts] == [
        "0", "12", "1/10", "1/4", "1/2", "-3", "2", "2", "1/2", "1/3", "1/4",
        "3", "3", "3", "2", "2", "2",
    ]
    assert all(f["quote"] == problem[slice(*f["span"])] for f in facts)
    assert [f["kind"] for f in facts] == ["EXPLICIT"] * 6 + ["LINGUISTIC"] * 11
    assert all(a["span"][1] <= b["span"][0] for a, b in zip(facts, facts[1:]))
    assert facts[-1]["allowed_units"] == ["item/pair"]
    assert "day/letter" in facts[12]["allowed_units"]
    assert anchors["question_quote"] == "How many?"
    shown = json.loads(build_goal_prompt(problem).split("\nAnchors\n")[1].split("\nProblem\n")[0])
    contract = shown.pop("output_contract")
    assert shown == {k: anchors[k] for k in ("facts", "sentences", "question_quote")}
    assert contract["fact_keys"] == list(anchors["facts"]) and contract["last_fact_id"] == "F17"
    assert contract["allowed_units"] == {k: v["allowed_units"] for k, v in anchors["facts"].items()
                                          if "allowed_units" in v}


def test_annotation_repeated_values_sentence_selection_and_round_trip():
    from v2_overnight.goal_spec import compile_inventory, problem_anchors

    problem = "Lee paid $5 each. How many now? Jo paid $5 each. How many now? Show work."
    anchors = problem_anchors(problem)
    assert anchors["sentences"]["Q1"] == anchors["sentences"]["Q3"] == anchors["question_quote"]
    tags = dict(F1=_annotation("dollars", "first"), F2=_annotation("$USD", "second"))
    raw = dict(facts=tags, target=dict(_annotation("USD"), scope="all"))
    record = compile_inventory(raw, problem, "p", "f", anchored=True)
    assert record["inventory"] == raw and _goal(record["inventory"], problem) == record["goal"]
    goal = record["goal"]
    assert goal.question_span[0] == problem.rindex("How many now?")
    assert [f.span[0] for f in goal.facts] == [problem.index("5"), problem.rindex("5")]
    assert all(f.unit == "USD" for f in goal.facts)
    for index in (1, "Q1"):
        assert _goal(dict(raw, target_sentence_idx=index), problem).question_span[0] == problem.index("How many")
    for invalid in (True, -1, "Q8", 1.5, "How many now?"):
        assert not schemas.validate_problem_inventory(dict(raw, target_sentence_idx=invalid), problem)[0]
    assert problem_anchors("One. Last sentence")["question_quote"] == "Last sentence"
    assert problem_anchors("One. How many for Dr. Lee?")["question_quote"] == "How many for Dr. Lee?"


def test_annotated_inventory_immutable_and_scope_cannot_silently_shrink():
    from v2_overnight.goal_spec import compile_inventory, problem_anchors

    problem = "Lee has 3 eggs, twice as many as Jo, and a carton. How many?"
    anchors = problem_anchors(problem)
    assert anchors["facts"]["F3"]["optional"] and anchors["facts"]["F3"]["quote"] == "a carton"
    tags = dict(F1=_annotation("eggs"), F2=_annotation("1"), F3=dict(use=False))
    raw = dict(facts=tags, target=dict(_annotation("eggs"), scope="all"))
    anchors["facts"]["F1"].update(value="900", span=[0, 3])
    assert [q.value for q in _goal(raw, problem).facts] == ["3", "2"]
    assert _goal(dict(raw, facts=dict(tags, F3=_annotation("cartons"))), problem).facts[-1].value == "1"
    for patch in (dict(quote="3 eggs"), dict(value="3"), dict(span=[8, 9]), dict(kind="EXPLICIT"),
                  dict(convention_id="day/month"), dict(occurrence=1), dict(use=False), dict(use=1)):
        with pytest.raises(ValueError):
            compile_inventory(dict(raw, facts=dict(tags, F1={**tags["F1"], **patch})),
                              problem, "p", "f", anchored=True)
    for invalid in ({"F1": tags["F1"]}, dict(tags, F2=_annotation("egg")),
                    dict(tags, C1=tags["F1"]), dict(tags, F8=tags["F1"]), dict(tags, P_DAY_WK=tags["F1"])):
        assert not schemas.validate_problem_inventory(dict(raw, facts=invalid), problem)[0]
    with pytest.raises(ValueError):
        compile_inventory(_inventory(), STEM, "p", "f", anchored=True)
    restricted = dict(facts=dict(tags, F1=dict(use=False)), target=dict(raw["target"], scope="F2"))
    assert [q.fact_id for q in _goal(restricted, problem).facts] == ["F2"]


def test_anchored_conversions_are_private_and_assumptions_follow_only_used_parents():
    from v2_overnight.goal_spec import problem_anchors

    for problem, source, target, ref, expr, answer, ancestry in (
        ("Lee has 50 feet. How many inches?", "feet", "inches", "P_IN_FT", "50*12=600", 600, ()),
        ("Lee gets 3 eggs per week. How many eggs per month?", "eggs/weeks", "eggs/months",
         "C2", "3*4=12", 12, ("wk/month",)),
    ):
        raw = dict(facts=dict(F1=_annotation(source, "initial")), target=dict(_annotation(target), scope="all"))
        ledger = _start(raw, problem)
        assert ref not in render_goal_for_tutor(ledger.goal)
        anchors = problem_anchors(problem)
        if ancestry:
            assert {q["unit"] for q in anchors["conventions"].values()} == {"day/month", "wk/month"}
        step = _step(expr, f"F1 {ref}", unit=target)
        child, event = _attempt(ledger, expr, step, answer)
        assert event == "C" and child.last_support.assumption_ancestry == ancestry


def test_safe_unit_spellings_preserve_dimensions():
    from v2_overnight.math_core import canonical_unit

    names = ("hours minutes feet inches dollars pounds sit-ups sit-up days weeks months pages apples "
             "bracelets bottles buns eggs statues oranges meters marks rungs cartons pairs letters semesters")
    expected = ("hr min ft in USD lb sit_up sit_up day wk month page apple bracelet bottle bun egg statue "
                "orange meter mark rung carton pair letter semester")
    assert list(map(canonical_unit, names.split())) == expected.split()
    assert canonical_unit("$dollars per pair") == canonical_unit("$/pairs") == "USD/pair"
    plural = "glasses boxes berries candies cherries cookies puppies pennies babies loaves halves knives leaves tomatoes potatoes"
    assert list(map(canonical_unit, plural.split())) == (
        "glass box berry candy cherry cookie puppy penny baby loaf half knife leaf tomato potato".split())
    for unsafe in ("USD/2bracelets", "USD//bracelet", "USD - 4", "egg--carton", "egg-"):
        with pytest.raises(ValueError):
            canonical_unit(unsafe)


def test_same_trigger_cannot_supply_both_an_anchored_factor_and_a_convention():
    problem = "Lee travels to school and back 3 times. How many journeys?"
    raw = dict(facts=dict(F1=_annotation("1", "given"), F2=_annotation("round_trip", "given")),
               target=dict(_annotation("journey"), scope="all"))
    ledger = _start(raw, problem)
    assert ledger.goal.facts[0].span == ledger.goal.facts[-1].span
    first = _step("3*2=6", "F2 F1", unit="round_trip", state="partial")
    partial = _post(ledger, "3*2=6", _label(first, role="STEP"))
    assert partial.available[-1].parents == ("F2", "F1")
    for start, expr, refs in ((ledger, "3*2*2=12", "F2 F1 C1"), (partial, "6*2=12", "D1 C1")):
        child, event = _attempt(start, expr, _step(expr, refs, unit="journey"), 12)
        assert event == "N" and (0, "DUPLICATE_SOURCE") in child.binding_failures
    # An independent written 2 and a licensed 2 are still distinct.
    different = dict(raw, facts=dict(F1=raw["facts"]["F2"]))
    ledger = _start(different, "Lee makes 2 round-trips. How many journeys?")
    assert _attempt(ledger, "2*2=4", _step("2*2=4", "F1 C1", unit="journey"), 4)[1] == "C"


@pytest.mark.parametrize("expression,value,positions", [
    ("M1 = M2 + 10 = 80 + 10 = 90", 90, ((0, "M2"),)),
    ("A1 = A2 - 15 = 90 - 15 = 75", 75, ((0, "A2"),)),
    ("S1 = S2 - (1/3)*S2 = 90 - (1/3)*90 = 90 - 30 = 60", 60, ((0, "S2"), (3, "S2"))),
])
def test_symbolic_definition_has_an_explicit_numeric_witness(expression, value, positions):
    fact = analyze(expression)
    assert fact.status == "verified" and fact.substitution_ok and fact.evaluated
    assert fact.exact_value == value and fact.definition == expression.split()[0]
    assert fact.witnesses == positions and fact.ast[1][1] == ("var", positions[0][1])
    assert fact.tree == fact.ast[2]


@pytest.mark.parametrize("expression", [
    "T=X+5=8", "X+5=3+5=8", "T=X=3", "T=T+5=3+5=8", "T=X+5=Y+5=8",
    "T=X-5=3+5=8", "T=X+5=3+4=7", "T=X+5=5+3=8", "T=X+5=(1+2)+5=8",
    "T=X+X=3+5=8", "T=X+5=3+5=9", "T=X+5=3+5=8=9", "T=X+5=3+5=8=19-11",
])
def test_symbolic_definition_cannot_infer_or_rewrite_missing_operands(expression):
    fact = analyze(expression)
    assert not (fact.status == "verified" and fact.substitution_ok)
    assert not fact.definition and not fact.witnesses


def test_numeric_witness_keeps_existing_variable_identity_and_requires_its_value():
    expr = "T=X+Y=3+5=8"
    fact = analyze(expr, {"X": 3})
    assert fact.witnesses == ((1, "Y"),) and fact.tree[1] == ("var", "X")
    assert analyze(expr, {"X": 4}).status == "contradicted"
    assert not analyze(expr, {"X": None}).definition
    assert not analyze("T=X+5=3+5").evaluated
    before = _post(_start(), "X=3", _label(_step("X=3", "F1", "initial"), role="GIVEN"))
    assert _attempt(before, expr, _step(expr, "D1 F2"), 8)[1] == "C"
    assert _attempt(before, expr, _step(expr, "F1 F2"), 8)[1] == UNKNOWN


def test_symbolic_definition_still_needs_every_grounded_input():
    expression = "T=X+5=3+5=8"
    child, event = _attempt(_start(), expression, _step(expression), 8)
    assert event == "C" and len(child.derivations) == 1
    assert child.derivations[0].parents == ("F1", "F2")
    conflict = _post(child, "X=5", _label(_step("X=5", "F2", "added"), role="GIVEN"))
    assert (0, "VARIABLE_SOURCE") in conflict.binding_failures and conflict.available == child.available
    for refs in ("UNKNOWN F2", "F2 F1", "F2"):
        child, event = _attempt(_start(), expression, _step(expression, refs), 8)
        assert event == UNKNOWN and not child.derivations


def test_symbolic_witness_persists_source_identity_but_does_not_publish_a_variable():
    problem = "Lee has 3 eggs and buys 3 eggs. How many eggs in all?"
    facts = _inventory(_fact("has 3 eggs", 3, "initial"), _fact("buys 3 eggs", 3, "added"))
    start = _start(facts, problem)
    first = "T=X+3=3+3=6"
    child = _post(start, first, _label(_step(first, state="partial"), role="STEP"))
    assert [d.definition for d in child.available] == ["T"]
    assert child.available[0].witnesses == (("X", "F1"),)
    for before, expr, refs in [(start, "T=X+X=3+3=6", "F1 F2"),
                               (child, "U=X+3=3+3=6", "F2 F1"), (child, "X=3", "F2")]:
        failed = _post(before, expr, _label(_step(expr, refs, "added"), role="STEP"))
        assert failed.derivations == before.derivations
        assert (0, "VARIABLE_SOURCE") in failed.binding_failures
    bound = _post(child, "X=3", _label(_step("X=3", "F1", "initial"), role="GIVEN"))
    assert [d.definition for d in bound.available] == ["T", "X"]


@pytest.mark.parametrize("expr,refs", [
    ("T=X+5=3+5=9", "F1 F2"), ("T=X+5=3+5", "F1 F2"), ("T=X+5=3+5=8", "F1 UNKNOWN")])
def test_rejected_or_unevaluated_witness_cannot_poison_future_definitions(expr, refs):
    before = _post(_start(), expr, _label(_step(expr, refs, "partial"), role="STEP"))
    assert not before.available
    child = _post(before, "X=5", _label(_step("X=5", "F2", "added"), role="GIVEN"))
    assert child.available[0].definition == "X" and child.available[0].parents == ("F2",)


@pytest.mark.parametrize("expr", ["T=8/X=8/2=4", "T=8*(X/2)=8*(1/2)=4", "T=8*(1/X)=8*(1/2)=4"])
def test_symbolic_witness_cannot_split_or_invert_a_lexical_constant(expr):
    problem = "Lee has 8 eggs and gives half away. How many eggs in all?"
    facts = _inventory(_fact("8 eggs", 8, "initial"),
                       _fact("half", "1/2", "initial", kind="LINGUISTIC", unit="1"))
    child, outcome = _attempt(_start(facts, problem), expr, _step(expr), 4)
    assert outcome != "C" and not child.derivations and (0, "VARIABLE_SOURCE") in child.binding_failures


@pytest.mark.parametrize("expression,units", [
    ("5 packs * $2 each = 5 * 2 = $10", ("pack", "USD/pack")),
    ("5 packs of tuna * $2 each = 5 * 2 = $10", ("pack", "USD/pack")),
    ("$2 each × 5 packs of tuna = 2 × 5 = $10", ("USD/pack", "pack")),
    ("5 packs × 2 dollars each = 5 × 2 = $10", ("pack", "USD/pack")),
    ("$2 each * 5 packs = 2 * 5 = $10", ("USD/pack", "pack")),
    ("5 packs * $2 per pack = 5 * 2 = $10", ("pack", "USD/pack")),
    ("5 boxes * 2 apples each = 5 * 2 = 10", ("box", "apple/box")),
])
def test_inline_each_chain_preserves_exact_operands(expression, units):
    slot, = segment_text(f"Compute {expression}.")
    assert [r.text for r in slot.equations] == [expression]
    fact = analyze(expression)
    assert fact.status == "verified" and fact.evaluated and fact.substitution_ok
    assert fact.operand_units == units and fact.side_values == (10, 10, 10)
    with pytest.raises(ValueError, match="UNCOVERED_MATH"):
        validate_step_quotes(slot, [dict(expr_quote=expression.split("=", 1)[1].strip())])


@pytest.mark.parametrize("expression", [
    "5 packs * $3 each = 5 * 2 = $10", "5 packs * $2 each = 10 * 1 = $10",
    "5 packs * $2 each = 5 * 2 = $11", "5 packs * $2/pair each = 5 * 2 = $10",
    "5 packs * $2 each = 5 bracelets * $2 each = $10",
    "5 packs + $2 each = $7", "5 * $2 each = $10",
    "5 packs of tuna * $2 each = 5 packs of rice * $2 each = $10",
    "5 packs of tuna * $2 each = 5 bottles of tuna * $2 each = $10",
    "5 packs of tuna * $2/pair each = 5 * 2 = $10",
    "5 packs of tuna * $2 each = 5 * 2 = $11",
])
def test_inline_each_cannot_hide_changed_factors_or_an_ungrounded_basis(expression):
    fact = analyze(expression)
    assert not (fact.status == "verified" and fact.substitution_ok)


@pytest.mark.parametrize("phrase", ["2 of the 5 apples", "3 packs of 4 cookies", "1/3 cup of water"])
def test_quantity_prose_is_not_an_equation(phrase):
    assert not segment_text(phrase)[0].equations


@pytest.mark.parametrize("count", ["2", "two", "x", "F2", "4 cookies"])
def test_of_phrase_cannot_swallow_a_count_or_restart_at_the_inner_factor(count):
    expr = f"3 packs of {count} * $2 each = 3 * 2 = $6"
    if count == "4 cookies":
        expr = "3 packs of 4 cookies * $2 each = 4 * 2 = $8"
    slot, = segment_text(expr)
    region, = slot.equations
    assert region.text == expr and analyze(expr).status == "unknown"
    with pytest.raises(ValueError, match="UNCOVERED_MATH"):
        validate_step_quotes(slot, [dict(expr_quote=expr.split(" of ")[1])])


@pytest.mark.parametrize("expression", [
    "5 packs of tuna + 3 bottles of water = 8", "5m + 3min = 8m", "2 USD + 3 USD = 3",
])
def test_inline_units_do_not_hide_contradictions(expression):
    assert verify_text_arithmetic(expression)["has_contradiction"]


@pytest.mark.parametrize("rate,expected", [("USD/pack", "C"), ("USD/pair", "N"), ("USD", "N")])
@pytest.mark.parametrize("description", ["packs", "packs of tuna"])
def test_inline_each_requires_the_bound_rate(rate, expected, description):
    text = f"Lee buys 5 {description} for $2 each. How much does Lee pay?"
    start = _start(_inventory(_fact("5 packs", 5, "stock", unit="pack"),
                              _fact("$2", 2, "price", unit=rate),
                              quote="How much does Lee pay?", unit="USD"), text)
    expr = f"5 {description} * $2 each = 5 * 2 = $10"
    after, event = _attempt(start, expr, _step(expr, unit="USD"), 10)
    assert event == expected
    if expected == "N":
        assert not after.available and after.binding_failures == ((0, "UNIT"),)


@pytest.mark.parametrize("expression", [
    "var + 5 = 20", "width + 5 = 20", "5 + width = 20", "24 = 2x", "24 = 2 x", "2x + 4 = 24",
    "(x - 1) * 6 = 50 * 12", "$8(18 - x) / 2 = $4(18 - x)", "120 + 10x + 144 - 8x = 264",
])
def test_unbound_single_equation_is_a_setup_not_a_solved_value(expression):
    slot, = segment_text(f"Consider {expression}.")
    assert [r.text for r in slot.equations] == [expression]
    fact = analyze(expression)
    assert fact.status == "unknown" and fact.setup and not fact.evaluated
    assert fact.exact_value is None and not fact.definition
    assert not verify_text_arithmetic(expression)["has_contradiction"]


def test_setup_requires_a_single_well_formed_unbound_relation():
    assert verify_text_arithmetic("The reading is -5 = 20.")["has_contradiction"]
    assert not analyze("5 packs * $2 each = 5 * 2").evaluated
    for expression in ("24 = 2x = 20", "var / 0 = 5", "5 + = 20", "24 = 2", "x = 4"):
        assert not analyze(expression).setup
    assert analyze("x+3=x+4").status == "contradicted"
    assert not analyze("x*x=9").setup
    assert analyze("24 = 2x", {"x": 12}).status == "verified"
    assert analyze("24 = 2x", {"x": 9}).status == "contradicted"
    assert analyze("100% + 15% = 115%").operand_percent == (True, True)
    assert analyze("1 + 15% = 1.15").operand_percent == (False, True)


@pytest.mark.parametrize("factor,kind", [("half", "LINGUISTIC"), ("1/2", "EXPLICIT")])
def test_reciprocal_scope_never_transfers_count_factors_to_cash(factor, kind):
    text = f"Lee has $20 and pays for {factor} of the eggs. How much did Lee pay?"
    raw = _inventory(_fact("$20", 20, "initial", unit="USD", attribute="cash"),
                     _fact(factor, "1/2", "ratio", kind=kind, unit="1"),
                     quote="How much did Lee pay?", unit="USD", attribute="cash")
    step = _step("20/2=10", unit="USD", meaning=dict(entity="Lee", attribute="cash", state="total"))
    child, outcome = _attempt(_start(raw, text), "20/2=10", step, 10)
    assert outcome == "N" and not child.available and child.binding_failures == ((0, "LEXICAL_SCOPE"),)


@pytest.mark.parametrize("factor,value,kind,k", [("half", "1/2", "LINGUISTIC", 2), ("1/4", "1/4", "EXPLICIT", 4)])
@pytest.mark.parametrize("peer,unit,attribute,owner,result_owner,cue", [
    ("$20", "USD", "price", "truck", "truck", "full"),
    ("20 cents", "cent", "amount", "truck", "truck", "full"),
    ("20 eggs", "egg", "amount", "truck", "truck", "full"),
    ("20 gallons", "gallon", "price", "truck", "truck", "full"),
    ("20 gallons", "gallon", "capacity", "van", "van", "full"),
    ("20 gallons", "gallon", "capacity", "truck", "van", "full"),
    ("20 gallons", "gallon", "capacity", "truck", "truck", "empty"),
])
def test_fill_level_requires_capacity_cue_and_same_owner(factor, value, kind, k, peer, unit, attribute,
                                                        owner, result_owner, cue):
    question = "What is the amount?"
    text = f"The {owner} has {peer}. The truck is {factor} {cue}. {question}"
    raw = _inventory(_fact(peer, 20, "total", entity=owner, unit=unit, attribute=attribute),
                     _fact(factor, value, "current", entity="truck", unit="1", attribute="fill_level", kind=kind),
                     entity=result_owner, unit=unit, attribute="amount", quote=question)
    start = _start(raw, text)
    for expr in (f"20/{k}={20//k}", f"20*1/{k}={20//k}"):
        step = _step(expr, unit=unit, meaning=dict(entity=result_owner, attribute="amount", state="total"))
        child, outcome = _attempt(start, expr, step, 20//k)
        assert outcome == "N" and child.binding_failures == ((0, "LEXICAL_SCOPE"),) and not child.available


def test_fill_fraction_is_not_a_divisor_or_a_free_numeric_ratio():
    question = "How many gallons are in the tank?"
    problem = "Lee's tank holds 20 gallons and is half full. " + question
    raw = _inventory(_fact("20 gallons", 20, "full", unit="gallon", attribute="capacity"),
                     _fact("half full", "1/2", "now", unit="1", attribute="fill_level", kind="LINGUISTIC"),
                     unit="gallon", attribute="amount", quote=question)
    start = _start(raw, problem)
    for expr, value in (("20*1/2=10", 10), ("20/(1/2)=40", 40), ("20*2/4=10", 10)):
        step = _step(expr, unit="gallon", meaning=dict(entity="Lee", attribute="amount", state="total"))
        child, outcome = _attempt(start, expr, step, value)
        assert (outcome == "C") == bool(child.available) == (expr == "20*1/2=10")


def test_unbound_setup_has_no_executable_result_and_preserves_materiality():
    start = _start()
    expr = "width + 3 = 8"
    step = _step(expr, "UNKNOWN F1")
    child, outcome = _attempt(start, expr, step, 8, role="STEP")
    assert outcome == UNKNOWN and not child.available and not child.has_student_math_error
    assert child.binding_failures == ((0, "SYMBOLIC_SETUP"),)
    assert resolve_student_reply(start, child, "CONTINUE") == "N"


def test_aggregate_owner_must_not_hide_another_owners_same_domain_contribution():
    text = "Jo has 3 eggs. Sam has 5 eggs. Lee owns 8 eggs. How many eggs in all?"
    raw = _inventory(_fact("3 eggs", 3, "first", entity="Jo"), _fact("5 eggs", 5, "next", entity="Sam"),
                     _fact("8 eggs", 8, "stock"))
    start = _start(raw, text)
    child = _post(start, "3+5=8", _label(_step(state="subtotal"), role="STEP"))
    assert not child.available and child.binding_failures == ((0, "ENTITY"),)


def test_comparison_difference_must_start_from_verified_subject():
    text = "Lee has 3 eggs. Jo has twice as many. How many more eggs does Jo have?"
    raw = _inventory(_fact("3 eggs", 3, "total"),
                     _fact("twice", "2", "total", kind="LINGUISTIC", unit="1", entity="Jo"),
                     entity="Jo", attribute="difference", quote="How many more eggs does Jo have?")
    start = _start(raw, text)
    subtotal = _post(start, "3*2=6", _label(_step("3*2=6", meaning=dict(
        entity="Jo", state="total", attribute="count")), role="STEP"))
    target = dict(entity="Jo", attribute="difference", state="total")
    for expr, refs, value, expected in [("6-3=3", "D1 F1", 3, "C"), ("3-6=-3", "F1 D1", -3, "N")]:
        child, outcome = _attempt(subtotal, expr, _step(expr, refs, meaning=target), value)
        assert outcome == expected
        if expected == "N":
            assert not child.last_support and child.binding_failures == ((0, "ENTITY"),)


@pytest.mark.parametrize("basis,expected", [("eggs", "C"), ("cartons", "N")])
def test_generic_fraction_needs_a_printed_matching_subject(basis, expected):
    problem = f"Lee owns 20 eggs and sells half of the {basis}. How many did Lee sell?"
    raw = _inventory(_fact("20 eggs", 20, "initial"),
                     _fact("half", "1/2", "ratio", kind="LINGUISTIC", unit="1", attribute="multiplier"),
                     quote="How many did Lee sell?", state="sold")
    child, outcome = _attempt(_start(raw, problem), "20/2=10", _step("20/2=10", state="sold"), 10)
    assert outcome == expected
    if expected == "N":
        assert child.binding_failures == ((0, "LEXICAL_SCOPE"),)


@pytest.mark.parametrize("expr,units,rhs", [
    ("5m + 3m = 8m", ("meter", "meter"), "meter"),
    ("5 m + 3 m = 8 m", ("meter", "meter"), "meter"),
    ("2h = 120min", ("hr",), "min"),
    ("10g * 2 = 20g", ("gram", ""), "gram"),
    ("3L * 2 = 6L", ("liter", ""), "liter"),
    ("4s * 3 = 12s", ("second", ""), "second"),
])
def test_compact_measures_preserve_the_entire_equation(expr, units, rhs):
    slot, = segment_text(expr + ".")
    assert [region.text for region in slot.equations] == [expr]
    fact = analyze(expr)
    assert fact.status == "verified" and not fact.setup
    assert fact.operand_units == units and fact.rhs_unit == rhs
    with pytest.raises(ValueError, match="UNCOVERED_MATH"):
        validate_step_quotes(slot, [dict(expr_quote=re.sub(r"[A-Za-z]+$", "", expr))])


@pytest.mark.parametrize("name", ["x", "y", "n", "a"])
def test_algebraic_coefficients_remain_variables(name):
    expr = f"12 = 2{name}"
    region, = segment_text(expr)[0].equations
    assert region.text == expr
    fact = analyze(expr)
    assert fact.setup and fact.status == "unknown"
    assert analyze(expr, {name: 6}).status == "verified"
    assert analyze(expr, {name: 5}).status == "contradicted"


def test_bare_coefficient_is_a_plan_but_a_measure_or_ordinal_is_not():
    region, = segment_text("Compute 2x.")[0].equations
    assert region.text == "2x"
    assert analyze("2x").status == "unknown"
    plan = analyze("2x", {"x": 5})
    assert plan.nontrivial and plan.exact_value == 10 and not plan.evaluated
    for token in ("5m", "2h", "3L", "4s", "10g", "2nd", "5m2"):
        assert not segment_text(token)[0].equations
    assert not analyze("10 = 5m2").setup
    assert segment_text("10 = 5m2")[0].equations[0].text == "10 = 5m2"
    assert analyze("10 = 5m2", {"m2": 2}).status == "verified"


def test_bound_variable_precedes_unit_without_inventing_inventory_numbers():
    from v2_overnight.math_core import grounded_numbers

    fact = analyze("2m=10", {"m": 5})
    assert fact.status == "verified" and fact.operands == ("2", "m") and fact.operand_units == ("", "")
    assert grounded_numbers("5m - 3m = 2m. 2h = 120min.") == ["5", "3", "2", "2", "120"]
    assert not grounded_numbers("2x 3y 2n 3a 2M1 7mx 2h3 12m_3 1,23g 4.5kgX")


def test_bare_coefficient_requires_a_verified_subject_for_plan_disclosure():
    raw = _inventory(_fact("3 eggs", 3, "initial"),
                     _fact("twice", 2, "total", unit="1", kind="LINGUISTIC"))
    start = _start(raw, "Lee had 3 eggs. Lee now has twice as many. How many eggs in all?")
    unclear = _post(start, "Compute 2x.", _label(_step("2x", "F2 UNKNOWN"), role="STEP"), tutor=True)
    assert resolve_tutor_action(start, unclear) is None and not unclear.available
    bound = _post(start, "x=3", _label(_step("x=3", "F1", "initial"), role="GIVEN"))
    plan = _label(_step("2x", "F2 D1"), role="STEP")
    assert resolve_tutor_action(bound, _post(bound, "Compute 2x.", plan, tutor=True)) == "L"
    student = _post(bound, "Compute 2x.", dict(plan, role="TARGET_PLAN"))
    assert resolve_student_reply(bound, student, "ATTEMPT") == "N" and not student.last_support


def test_compact_units_bind_to_facts_and_refute_changed_dimensions():
    text = "Lee joins 5m and 3m of rope. How many meters in all?"
    before = _start(_inventory(_fact("5m", 5, "first", unit="meter"), _fact("3m", 3, "second", unit="meter"),
                               quote="How many meters in all?", unit="meter"), text)
    for expr, expected in (("5m+3m=8m", "C"), ("5m+3m=8g", "N"), ("5m+3g=8m", "N")):
        child, event = _attempt(before, expr, _step(expr, unit="meter"), 8)
        assert event == expected
        if expected == "N":
            assert not child.available and child.has_student_math_error


def test_compact_hour_license_and_bound_unit_letter_reversed_equality():
    from v2_overnight.goal_spec import problem_anchors

    assert "P_MIN_HR" in problem_anchors("It took 2h. How many minutes?")["physical"]
    assert not problem_anchors("Given h, how many minutes?")["physical"]
    problem = "Lee has 5 eggs in each of 2 cartons. How many eggs in all?"
    inventory = _inventory(_fact("5 eggs", 5, "each", unit="egg/carton"),
                           _fact("2 cartons", 2, "total", unit="carton"))
    before = _post(_start(inventory, problem), "m=5",
                   _label(_step("m=5", "F1", "each", unit="egg/carton"), role="STEP"))
    for expr in ("10=2m", "10=2 m", "2m=10"):
        step = _step(expr, "F2 D1")
        assert _attempt(before, expr, step, 10)[1] == "C"
        if expr.endswith("m"):
            child, outcome = _attempt(before, expr + " dollars", step, 10)
            assert outcome == "N" and child.binding_failures == ((0, "UNIT"),)


def test_currency_coefficient_cannot_be_omitted_or_replaced_by_the_next_equation():
    from v2_overnight.segments import equation_anchors

    text = "The fee is $5x, so the total is $6 + $5x."
    assert [r["expr"] for r in equation_anchors(text).values()] == ["$5x", "$6 + $5x"]
    raw = dict(labels={"0": dict(stance="ASSERT", role="STEP")}, equations={"E0": {}})
    result = schemas.validate_evidence_payload_detailed(raw, text, anchored=True)
    assert not result["ok"] and result["codes"] == ["MISSING_EQUATION"]
    assert result["pending_equations"] == ["E1"] and not result["claims"]


def test_typed_chains_keep_multiword_bases_and_exact_money_scales():
    expr = "3 chocolate cakes × 2 eggs each = 3 × 2 = 6"
    region, = segment_text(f"Compute {expr}.")[0].equations
    assert region.text == expr and analyze(expr).operand_units == ("chocolate_cake", "egg/chocolate_cake")
    assert analyze(expr).substitution_ok
    for equation in ("40 cents = $0.40", "$0.60 + 40 cents = 100 cents", "40 cents + $0.60 = $1"):
        region, = segment_text(equation)[0].equations
        assert region.text == equation and analyze(region.text).substitution_ok
    assert analyze("40 cents = $40").status == "contradicted"


def test_grounded_symbolic_constraint_does_not_publish_or_poison_its_rhs():
    text = "Lee had 20 marbles, 5 more than yesterday. How many marbles did Lee have yesterday?"
    raw = _inventory(_fact("20 marbles", 20, "total", unit="marble"),
                     _fact("5 more", 5, "offset", unit="marble", attribute="difference"),
                     unit="marble", quote="How many marbles did Lee have yesterday?")
    start = _start(raw, text)
    setup = _label(_step("marbles + 5 = 20", "UNKNOWN F2 F1", unit="marble"), role="STEP")
    child = _post(start, "marbles + 5 = 20. 20 - 5 = 15.", setup,
                  _label(_step("20 - 5 = 15", "F1 F2", unit="marble")))
    assert [o.state for o in child.last_observations] == ["CONSTRAINT", "VERIFIED"]
    assert not child.quarantine and child.available[0].d_id == "D1"
    assert resolve_student_reply(start, child, "ATTEMPT") == "C"


def test_kind_grounding_preserves_compounds_and_rejects_false_aliases():
    from v2_overnight.goal_spec import _kinds

    text = "Coffee cups, school days and fluid ounces in boxes."
    names = _kinds(text, {"K1": "coffee_cup", "K2": "school_day", "K3": "fluid oz"})
    assert list(names.values()) == ["coffee_cup", "school_day", "fluid_oz"]
    for source, wrong in zip(names.values(), ("cup", "day", "oz")):
        with pytest.raises(ValueError):
            convert(1, source, wrong)
    for invalid in ("inch", "in", "unmentioned", "coffee cups"):
        with pytest.raises(ValueError, match="INVALID_UNIT"):
            _kinds(text, {"K1": "coffee_cup", "K2": invalid})
    assert _kinds("5in", {"K1": "inch"}) == {"K1": "in"}
    hint = schemas.build_schema_retry_instruction("problem_inventory", ["INVALID_UNIT"], path="kinds.K1")
    assert "kinds.K1" in hint and "duplicates" in hint and "built-in units" in hint

    count = dict(entity="Lee", state="total", attribute="count")
    raw = dict(kinds={"K1": "cup", "K2": "pair"}, facts={"F1": dict(count, unit="K1", per="K2")},
               target=dict(count, unit="cup", scope="all"))
    assert schemas.validate_problem_inventory(raw, "Lee has a pair of cups. How many cups?")[0]
    assert not schemas.validate_problem_inventory(raw, "Lee has a pair of shoes. How many cups?")[0]


def test_private_local_kinds_and_physical_price_scales():
    text = "Lee sells 400 peaches at forty cents each. How many dollars?"
    basis = dict(entity="Lee", attribute="count", state="total")
    raw = dict(kinds={"K1": "peach"}, facts={"F1": dict(basis, unit="K1"),
               "F2": dict(basis, unit="cent", per="K1")}, target=dict(basis, unit="USD", scope="all"))
    start = _start(raw, text)
    assert start.goal.facts[1].unit == "cent/peach" and "K1" not in render_goal_for_tutor(start.goal)
    for expr, n, expected in [("400 * 0.40 = $160", 160, "C"), ("400 * $40 = $16000", 16000, "N")]:
        assert _attempt(start, expr, _step(expr, unit="USD"), n)[1] == expected
    raw["kinds"].update(K2="cent", K3="dollar")
    raw["facts"]["F2"]["unit"] = "K2"
    raw["target"]["unit"] = "K3"
    assert _start(raw, text).goal == start.goal
    for wrong in ("USD", "K3"):
        raw["facts"]["F2"]["unit"] = wrong
        assert not schemas.validate_problem_inventory(raw, text)[0]
