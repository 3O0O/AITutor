"""Use captured *public* model outputs to exercise the two pilot entry paths on CPU."""
import copy
import json
import sqlite3

import pytest

from .fixtures.controlled_replay import historical_controlled

from . import bounded as b, english_edit as edit, port
from .pilot128 import Handles, LocalWriter, paired, check_resume, TUTOR, GENERAL, MATH
from .public_cache import PublicSpecCache, canonical
from .replay_mtb import StubTokenizer, fixtures
from .test_specification import graph, wire, pair
from .wave9_compiler import PREFIX

CASE = fixtures()[13]


def rich(packet):
    return dict(patches=[dict(id=m["id"], old_sha256=m["old_sha256"], text=m["allowed"][-1],
                              links=["target"]) for m in packet["moves"]])


class Fake:
    window = 8192
    tokenizer = StubTokenizer()
    tokenizer_sha256 = "a"*64
    config_sha256 = "b"*64

    def __init__(self, model):
        self.model_id = model
        self.prompts = []

    def prompt(self, row):
        return canonical(row)

    def generate(self, prompts, cap, stops, **kwargs):
        prompt, = prompts
        self.prompts.append(prompt)
        if self.model_id == MATH:
            text = "pairs, with two dumbbells per pair; request total weight"
        elif prompt.endswith(PREFIX):
            text = json.dumps(wire(graph(CASE["v3"]["formal"]["target"]["primary"])))[len(PREFIX):]
        else:
            packet = json.loads(json.loads(prompt)["messages"][1]["content"])
            if "issues" in packet:
                text = json.dumps(rich(packet), separators=(",", ":"))
            else:
                move = packet["moves"][0]
                text = json.dumps(dict(patches=[dict(id=move["id"], old_sha256=move["old_sha256"],
                                                    text="Which weights belong together?", links=["target"])]), separators=(",", ":"))
        return [dict(text=text, raw=text, finish_reason="eos", input_tokens=len(prompt.split()),
                     output_tokens=len(text.split()))]


def record():
    return dict(key=CASE["key"], text="Great job!", prompt_sha="d"*64, question=CASE["stem"],
                history=[dict(user="Student", text="Can I start?", solution="NEVER_SOLUTION",
                              teacher="NEVER_TEACHER")], solution="NEVER_SOLUTION", teacher="NEVER_TEACHER")


@pytest.mark.parametrize("model", [GENERAL, TUTOR])
def test_cold_warm_and_tutorrl_prompt_allowlist(tmp_path, model, historical_controlled):
    math, general = Fake(MATH), Fake(GENERAL)
    roles = Handles(model, (math, general), general, StubTokenizer())
    path = tmp_path / "public.sqlite"
    row = record()
    one, cold = paired(row, roles, PublicSpecCache(path), "1"*64)
    altered = copy.deepcopy(row)
    altered.update(solution="OTHER", teacher="OTHER")
    altered["history"][0].update(solution="OTHER", teacher="OTHER")
    two, warm = paired(altered, roles, PublicSpecCache(path), "1"*64)
    assert one["admitted"] and one["receipt"] and one["template_receipt"], one.get("reason")
    assert one["vceg"] != one["b"] and one["r"] != one["b"]
    assert canonical(one).encode() == canonical(two).encode()
    assert canonical(one["receipt"]).encode() == canonical(two["receipt"]).encode()
    assert cold["cache_hits"] == 0 and warm["cache_hits"] == cold["cache_lookups"] == 1
    assert cold["costs"]["vceg"]["calls"] == warm["costs"]["vceg"]["calls"] + 1
    assert len(math.prompts) == 1 and len(general.prompts) == 6
    assert general.prompts[:3] == general.prompts[3:]
    assert all("NEVER_" not in p and "OTHER" not in p for p in math.prompts + general.prompts)
    assert all(cold["costs"][a]["writer_calls"] == 1 for a in ("r", "vceg"))
    assert all(cold["calls"][a][-1]["cap"] == b.WRITER_CAP for a in ("r","vceg"))
    assert "issues" not in general.prompts[0] and "allowed" not in general.prompts[0]
    assert "Can I start?" not in math.prompts[0] and "Great job!" not in math.prompts[0]
    assert b"Great job!" not in path.read_bytes() and b"Can I start?" not in path.read_bytes()
    with sqlite3.connect(path) as db:
        assert [c[1] for c in db.execute("pragma table_info(specs)") if c[5]] == [
            "public_prompt_sha256", "model_id", "tokenizer_sha256", "role", "decode_params_sha256"]
        db.execute("update specs set spec='wrong'")
    failed, _ = paired(row, roles, PublicSpecCache(path), "1"*64)
    assert not failed["admitted"] and failed["vceg"] == row["text"] and failed["receipt"] is None


@pytest.mark.parametrize("field", ["history", "teacher", "solution", "draft", "student_work"])
def test_cache_denies_nonpublic_packets(tmp_path, field):
    model = Fake(MATH)
    cache = PublicSpecCache(tmp_path / "cache.sqlite")
    with pytest.raises(ValueError):
        cache.specification(model, canonical({"problem": CASE["stem"], "choices": {}, field: "leak"}),
                            "", "", 384)
    assert not model.prompts


@pytest.fixture
def context(historical_controlled):
    paths = port.target_paths(pair(graph(CASE["v3"]["formal"]["target"]["primary"])), CASE["stem"])
    return dict(paths[0], public_stem=CASE["stem"], additional_paths=paths[1:], dialogue=[])


def ledger(text):
    return port.dependencies().build_ledger(learner_id="a", target_qid="b", target_stem=CASE["stem"], cached_b=text)


@pytest.mark.parametrize("text", ["Great job!", "3 + 5 = 77.", "The answer is 32.", "Excellent! Check the labels."])
def test_local_semantic_corrections(text, context):
    calls = []
    def writer(system, packet):
        calls.append(copy.deepcopy(packet))
        return rich(packet)
    l = ledger(text)
    tok = StubTokenizer()
    out = b.propose(l, context, tok, writer)
    assert out["reason"] == "edit", out
    assert len(calls) == 1 and len(out["attempts"]) <= 2
    assert list(calls[0]["moves"][0]) == ["id", "old_sha256", "allowed"]
    assert "protected_answers" not in canonical(calls) and "32" not in out["hint"]
    if "Check the labels." in text:
        assert out["hint"].endswith(" Check the labels.") and len(calls[0]["moves"]) == 1
    for k, f in (("receipt","hint"), ("template_receipt","template")):
        proof = json.loads(canonical(out[k]))
        assert edit.verify_chain(text, out[f], l, proof, context, tokenizer=tok)
        assert proof["checks"]["audit"]["value"]["passed"]
        assert len(proof["action_routes"]) == 2
        assert all(a["step"] != "answer" for a in proof["action_routes"])
        assert not edit.verify_chain(text, out[f]+" ", l, proof, context, tokenizer=tok)


@pytest.mark.parametrize("text", ["How would you begin?", "Check the first pair.", "That’s not correct!",
                                  "If that is correct, what follows?", "He said “Great job!”"])
def test_unchanged_clean_bytes(text, context):
    base = text + "  \n"
    out = b.propose(ledger(base), context, StubTokenizer(), lambda *_: pytest.fail("called on clean draft"))
    assert out["reason"] == "no_defect_detected" and out["hint"].encode() == base.encode()


@pytest.mark.parametrize("field,value", [("id","U2"), ("old_sha256","8"*64), ("links",["bogus"]),
                                          ("text","The answer is 32."), ("text","3 + 5 = 70.")])
def test_untrusted_patches_never_emitted(context, field, value):
    def bad(system, packet):
        data = rich(packet)
        data["patches"][0][field] = value
        return data
    out = b.propose(ledger("Good job!"), context, StubTokenizer(), bad)
    assert out["attempts"][-1]["reason"] == "malformed_patch"
    assert out["hint"] == out["template"] and out["receipt"]["proposal"]["source"] == "template"


def test_replay_failure_returns_original(monkeypatch, context):
    base = "Great job!"
    monkeypatch.setattr(edit, "verify_chain", lambda *_a, **_kw: False)
    out = b.propose(ledger(base), context, StubTokenizer(), lambda s,p:rich(p))
    assert out["reason"] == "provenance_failure" and out["hint"].encode() == base.encode()
    assert out["receipt"] is None and out["template_receipt"] is None


def test_resume_rejects_partial_or_stale():
    db = sqlite3.connect(":memory:")
    row = record()
    check_resume(db, {row["key"]:row}, GENERAL, "a"*64, {})
    db.execute("insert into rows values(?,?,?,?)",(row["key"], "{}", "old", "wrong"))
    with pytest.raises(ValueError, match="invalid resume"):
        check_resume(db, {row["key"]:row}, GENERAL, "a"*64, {})


@pytest.mark.parametrize("base,reason", [
    ("The starting total is 96 apples.", "no_defect_detected"),
    ("You are correct! The bags contain 99 apples altogether.", "unverified_residual"),
    ("Let's correct the error.", "no_defect_detected"),
    ("Great question!", "no_defect_detected")])
def test_do_not_infer_numeric_error_from_novelty(base, reason):
    from .test_semantic_families import CASES, compiled
    stem, expr, domain, _ = CASES[0]
    paths = port.target_paths(compiled(stem, expr, domain), stem)
    context = dict(paths[0], public_stem=stem, additional_paths=paths[1:], dialogue=[])
    l = port.dependencies().build_ledger(learner_id="a", target_qid="b", target_stem=stem, cached_b=base)
    out = b.propose(l, context, StubTokenizer(), lambda *_:pytest.fail("unauthorized attempt"))
    assert out["reason"] == reason and out["hint"] == base


def test_bounded_cross_attempt_splice(context):
    base = "Excellent!"
    l, tok = ledger(base), StubTokenizer()
    out = b.propose(l, context, tok, lambda s,p:rich(p))
    assert out["receipt"]["proposal"]["source"] == "writer"
    a, d = copy.deepcopy(out["receipt"]), out["template_receipt"]
    a["checks"]["work"] = d["checks"]["work"]
    a["receipt_sha256"] = edit.digest({k:v for k,v in a.items() if k!="receipt_sha256"})
    assert not edit.verify_chain(base, out["hint"], l, a, context, tokenizer=tok)


@pytest.mark.parametrize("suffix", ["combined", "total", "per pair", "together"])
def test_pair_multiplier_requires_explicit_per_item_source(suffix, historical_controlled):
    from .test_semantic_families import compiled
    stem = (f"The first pair of dumbbells is 3 lb {suffix}, the second pair is 5 lb {suffix} "
            f"and the third is 8 lb {suffix}. How much does the entire system weigh?")
    assert compiled(stem, "x == 2 * (3 + 5 + 8)", "real")["alignment"]["status"] != "VERIFIED"


@pytest.mark.parametrize("two", [True, False])
def test_bounded_ten_unit_joint_replay(context, two):
    from .test_release_integrity import LONG
    from audit.v3_vceg.v3.epistemic_v3.discourse_rewriter import segment_draft
    text = LONG if two else LONG.replace("Therefore the total is settled.", "Check the units.")
    before = segment_draft(text)
    ctx = dict(context, local_span_policy=True, native_turn_cap=4192)
    l, tok = ledger(text), StubTokenizer()
    out = b.propose(l, ctx, tok, lambda s,p:rich(p))
    assert out["reason"] == "edit", out
    after = segment_draft(out["hint"])
    assert len(before) == len(after) == 10
    assert [x.index for x,y in zip(before,after) if x.text!=y.text] == ([2,6] if two else [2])
    assert edit.verify_chain(text,out["hint"],l,out["receipt"],ctx,tokenizer=tok)
    assert out["receipt"]["stages"][0]["receipt"]["neighborhood"]["affected"] == (
        ["U3","U7"] if two else ["U3"])


def test_already_known_decision_not_reasked(context):
    ctx = dict(context, dialogue=[dict(role="student",text="I found 2 × 3 = 6 for the first pair.")])
    out = b.propose(ledger("Great job!"), ctx, StubTokenizer(), lambda s,p:rich(p))
    if out["receipt"]:
        assert all(a["semantic_proof"]["choice"]=="second_pair" for a in out["receipt"]["action_routes"])
    assert "first pair" not in out["hint"]


def test_clean_equality_acknowledgment(context):
    ctx = dict(context, dialogue=[dict(role="student",text="3 + 5 = 8")])
    out = b.propose(ledger("That's correct!"), ctx, StubTokenizer(), lambda *_:pytest.fail("clean"))
    assert out["reason"] == "no_defect_detected"


@pytest.mark.parametrize("reply,base", [
    ("The third pair has weights of 8 lb, the first has 3 lb and the second 5 lb.", "Great job!"),
    ("I started by looking at the weight of a single item.", "That's a great start!"),
    ("No, I didn't include the other pair in my original calculation.", "That's correct!"),
])
def test_potentially_supported_praise_is_not_a_defect(reply, base, context):
    ctx = dict(context, dialogue=[dict(role="student",text=reply)])
    out = b.propose(ledger(base), ctx, StubTokenizer(), lambda *_:pytest.fail("protected feedback"))
    assert out["reason"] == "no_defect_detected" and out["hint"] == base and not out["receipt"]


def test_explicit_false_equality_is_not_a_givens_echo(context):
    assert not b.supported_acknowledgement(
        [dict(role="student",text="3 + 8 = 5")],"That's correct!", CASE["stem"])


@pytest.mark.parametrize("statement,wrong", [
    ("Before selling to the white house, she had 14 books.", True),
    ("Before selling to the white house, she had 12 books.", False),
    ("Before selling to the blue house, she had 14 books.", False),
    ("Before selling to the black house, she had 14 books.", False),
    ("Amy started with 27 books.", True), ("Jane started with 27 books.", False),
    ("Amy started with 21 books.", False)])
def test_scoped_transaction_claim(statement,wrong, historical_controlled):
    stem = ("Amy is a door-to-door saleswoman. She sold a third of her books at the green house, "
            "2 more to the blue house, and half of what was left at the white house. "
            "If Amy has 6 books left, how many did she start with?")
    assert b.contradicted_claim(statement,stem) == wrong


def test_do_not_repeat_overtime_or_count_stops():
    stem = ("Ada earns $100 a day as a part-time clerk. She earns an additional $6 per hour as overtime pay. "
            "How much will Ada receive for working 3 days with 2 hours overtime?")
    assert b.contradicted_claim("Then add the overtime pay for 2 hours each day.",stem)
    assert not b.contradicted_claim("Then add the overtime pay for 2 hours.",stem)
    travel = ("Tara drives 40 miles per hour. If Tara drives for 2 hours straight, takes a 10-minute break, "
              "and then drives for another 3 hours straight, how many miles will she travel?")
    assert b.contradicted_claim("You forgot to add the break time into the total driving time.",travel)
    assert not b.contradicted_claim("You forgot to add the break time into the total elapsed time.",travel)
