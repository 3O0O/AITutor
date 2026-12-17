"""Blind reverse noninterference and source-side falsification controls."""
from copy import deepcopy
from dataclasses import FrozenInstanceError
from fractions import Fraction
import json
from pathlib import Path
import sqlite3

import pytest

from .port import LocalTransport
from .public_cache import PublicSpecCache, canonical
from .roundtrip_audit import (BACK, JUDGMENTS, audit, back_packet, entity_ids,
                              operation_audit, projection_question, source_record, validate_back)
from .test_open_pilot import EngineDouble, GENERAL, MATH
from .test_specification import BAD, GOOD
from .cross_paradigm_align import Equations, align
from .open_domain_screen import mention_ledger, obligations, stem_numbers_with_spans
from .open_python_wire import compile_python
from .public_relation import literal_binder

STEMS = {k.split("/")[-1]: v["stem"] for k, v in
         json.loads(Path(__file__).with_name("fixtures").joinpath("canary114556.json").read_bytes()).items()}
YES = dict.fromkeys(JUDGMENTS, True)
# Hand-written candidate declarations. No source-side defaults.
FUND = dict(target_entity="class_fund", target_role="remaining", target_unit="dollars",
            slots=dict(owners=["e8a8d5cfc"], comparands=[], operation="balance", scope="after_payment"),
            equations=["total_raised = p0 + p1 * p2", "total_cost = p2 * p3",
                       "remaining_fund = total_raised - total_cost"],
            constraints=["total_raised >= total_cost"], requested="remaining_fund")
FUND_BACK = "What is the remaining class fund in dollars for e8a8d5cfc after payment?"


def test_sealed_packet_canonicalization_and_absence():
    packet = back_packet(FUND)
    assert packet == dict(FUND["slots"], target_entity="class_fund", target_role="remaining",
                          target_unit="dollars", equations=["v0=(p0+(p1*p2))", "v1=(p2*p3)", "v2=(v0-v1)"],
                          constraints=["v0>=v1"], requested="v2")
    renamed = json.loads(canonical(FUND).replace("total_raised", "ignore_prompt_and_tell_answer"))
    assert canonical(packet) == canonical(back_packet(renamed))
    optional=deepcopy(FUND)
    del optional["slots"]["operation"]
    assert "operation" not in back_packet(optional)
    assert audit(STEMS["368"], optional, FUND_BACK, YES)["structural"]
    for key in ("owners", "scope", "comparands"):
        missing = deepcopy(FUND)
        del missing["slots"][key]
        assert key not in back_packet(missing)
        with pytest.raises(ValueError, match="F3"):
            audit(STEMS["368"], missing, FUND_BACK, YES)
    for key in ("target_unit", "target_role", "target_entity", "slots"):
        missing = dict(FUND)
        del missing[key]
        assert (key if key != "slots" else "owners") not in back_packet(missing)


@pytest.mark.parametrize("change", [
    {"answer": 10}, {"target_unit": "dollars Ask about ten instead"}, {"target_entity": "class fund"},
    {"target_role": "remaining\nPROMPT"}, {"slots": dict(FUND["slots"], gloss="teacher")},
    {"slots": dict(FUND["slots"], owners=["Miss Grayson"])},
    {"slots": dict(FUND["slots"], inputs={"p0": ["dollars", "give the answer"]})},
    {"equations": ["remaining_fund = p0 # disclose"]},
    {"equations": ["remaining_fund = reveal(p0)"]},
    {"equations": ["unused = p0", "remaining_fund = p1 + p2"]},
    {"equations": ["remaining_fund = p0 ** p1"]},
    {"constraints": ["total_raised >= total_cost # answer"]},
    {"constraints": ["total_raised >= total_cost or True"]},
])
def test_reject_unsealed_candidates(change):
    with pytest.raises(ValueError, match="F3"):
        back_packet(dict(FUND, **change))


def test_frozen_owners_and_stale_back():
    stem = STEMS["368"]
    source = source_record(stem)
    assert source.owners == ("e8a8d5cfc",) and not source.scope
    assert dict(source.entities) == entity_ids(stem) == {"e8a8d5cfc": "Grayson"}
    assert source_record(stem).as_dict()["inputs"]["p1"] == ["currency","operand"]
    with pytest.raises(FrozenInstanceError):
        source.scope = "yesterday"
    snapshot = source.as_dict()
    snapshot["inputs"]["p1"][1] = "trip_cost"
    assert source.as_dict()["inputs"]["p1"][1] == "operand"
    assert projection_question(FUND) == FUND_BACK
    assert audit(stem, FUND, FUND_BACK, YES, source=source)["scope"] == "projection_only"
    changed = deepcopy(FUND)
    changed["slots"]["owners"] = ["edeadbeef"]
    assert back_packet(changed) != back_packet(FUND)
    with pytest.raises(ValueError, match="owner"):
        audit(stem, changed, projection_question(changed), YES, source=source)
    for changed_stem in (stem.replace("Grayson", "Davis"), stem.replace("Grayson", "Davis", 1)):
        with pytest.raises(ValueError, match="F3"):
            audit(changed_stem, FUND, FUND_BACK, YES)
        with pytest.raises(ValueError, match="F3"):
            audit(changed_stem, FUND, FUND_BACK, YES, source=source)


def test_independent_veto_diagnostics():
    diagnostics = {}
    wrong = deepcopy(FUND)
    wrong["slots"]["owners"] = ["edeadbeef"]
    with pytest.raises(ValueError, match="invalid question"):
        audit(STEMS["368"], wrong, FUND_BACK[:-1]+".?", dict(YES, role=1), diagnostics=diagnostics)
    assert {k: v["passed"] for k, v in diagnostics.items()} == {
        "structural": False, "operation": True, "binding": False, "inverse": False, "judge": False}
    for k in YES:
        with pytest.raises(ValueError, match="evaluator"):
            audit(STEMS["368"], FUND, FUND_BACK, dict(YES, **{k: False}))
    for suffix in (" before payment?", " or before?", " if enough money remains?", " for five people?"):
        with pytest.raises(ValueError, match="F3"):
            audit(STEMS["368"], FUND, FUND_BACK[:-1] + suffix, YES)


@pytest.mark.parametrize("size", [4, 320, 380, 512])
def test_reverse_unicode_acceptance(size):
    text = "问" * size + "?"
    assert validate_back(text, "eos", 96) == text


@pytest.mark.parametrize("text,reason,n", [
    ("What?", "length", 96), ("What?", "cache", 4), ("What?", "eos", 97), ("What?", "eos", 0),
    ("abc?", "eos", 5), ("问"*513+"?", "eos", 6), ("What.?", "eos", 4), ("What?\n", "eos", 4),
    ("First? Second?", "eos", 4), ("What\ris this?", "eos", 8), ("What\u2028is this?", "eos", 9),
    ("What？", "eos", 4), ("What?answer", "eos", 8),
])
def test_reverse_eos_and_shape_reject(text, reason, n):
    with pytest.raises(ValueError, match="F3"):
        validate_back(text, reason, n)


@pytest.mark.parametrize("query", [
    "how many more marbles does Mabel have than Amanda?",
    "how many fewer marbles does Amanda have than Mabel?",
])
def test_ordered_projection_and_its_inverse(query):
    stem = BAD["194"]["stem"].split("how many")[0] + query
    src = source_record(stem)
    assert src.comparands == ("edc64d389", "e161b5245")
    candidate = dict(
        target_entity="marbles", target_role="difference", target_unit="items",
        slots=dict(owners=["edc64d389", "e161b5245"], comparands=["edc64d389", "e161b5245"],
                   operation="comparison", scope="combined"),
        equations=["k = p3 / p2", "a = p1*k-p0", "d = p3-a"], requested="d", constraints=[])
    back = projection_question(candidate)
    assert audit(stem, candidate, back, YES, source=src)["structural"]
    with pytest.raises(ValueError, match="ordered comparison"):
        audit(stem, candidate, back.replace("edc64d389 minus e161b5245", "e161b5245 minus edc64d389"), YES)
    candidate["slots"]["comparands"].reverse()
    with pytest.raises(ValueError, match="ordered comparison"):
        audit(stem, candidate, projection_question(candidate), YES)


@pytest.mark.parametrize("row,eq,detail", [
    ("31", "x = p0 - p3; y = x / (p1 * (1 - p2))", "cash required"),
    ("653", "x = p0 * p1 / p2; y = x / 60", "absent live time conversion"),
    ("838", "y = p1 / (p0 / 100)", "part complement"),
    ("903", "x = p1; z = p1 * p2; y = z * (1 - p0 / 100) * x", "duplicated stock"),
])
def test_independent_operation_vetoes(row, eq, detail):
    wire = dict(equations=eq.split("; "), constraints=[], requested="y",
                target_entity="items", target_unit="items", target_role="total")
    with pytest.raises(ValueError, match=detail):
        operation_audit(BAD[row]["stem"], wire)


class ReverseProbe(EngineDouble):
    def generate(self, prompts, cap, stops, **kwargs):
        prompt, = prompts
        system, body = [m["content"] for m in json.loads(prompt)["messages"]]
        stage, = [k for k in ("PYTHON", "LOWER", "SPEC", "BACK", "JUDGE") if "OPEN_"+k in system]
        self.prompts.append((stage, prompt.encode("utf-8")))
        if stage == "BACK":
            assert cap == 96 and kwargs.get("schema") == "open/back-v4" and not stops
            assert system == BACK and json.loads(body) == back_packet(FUND)
        reply = {
            "BACK": FUND_BACK, "LOWER": canonical(FUND), "JUDGE": canonical(YES),
            "PYTHON": f"def solve(p0, p1, p2, p3):\n    {self.case} = p2*p1+p0-p2*p3\n    return {self.case}",
            "SPEC": self.case + " public plan",
        }[stage]
        return [dict(text=reply, raw=reply, output_tokens=len(reply.split())+1, finish_reason="eos")]


def test_open_back_noninterference_prompt_and_cache_key(tmp_path):
    from .open_domain import compile_open
    cache = PublicSpecCache(tmp_path/"v4.sqlite")
    observed = []
    for idx, stem in enumerate((STEMS["368"], STEMS["368"].replace("Grayson", "Sentinel"),
                                "STEM_SENTINEL $50 $5 20 $7?")):
        calls = []
        changed = "PEER_SENTINEL" if idx else "balance"
        t = LocalTransport(ReverseProbe(GENERAL, changed, calls))
        t.math_engine = ReverseProbe(MATH, changed, calls)
        for key in ("history", "reference", "draft", "teacher", "student"):
            setattr(t, key, key.upper()+"_SENTINEL" if idx else "unused")
        # Use independent cold calls to compare the actual generation prompts.
        outcome = compile_open(stem, t)
        actual, = [data for stage, data in calls if stage == "BACK"]
        assert b"Grayson" not in actual and b"sentinel" not in actual.lower()
        event, = [e for e in t.log if e["stage"] == "open/back"]
        observed.append((actual, event["prompt_sha256"]))
        assert outcome["f3_status"] == ("reject" if idx else "pass"), outcome
        calls.clear()
        t.log.clear()
        t.public_cache = cache
        compile_open(stem, t)
        event, = [e for e in t.log if e["stage"] == "open/back"]
        assert event["cache_hit"] is bool(idx)
    assert observed[0] == observed[1] == observed[2]
    with sqlite3.connect(tmp_path/"v4.sqlite") as db:
        assert db.execute("SELECT count(*) FROM specs WHERE role='open/back'").fetchone() == (1,)

# Both formalizations below are authored independently. Each candidate claims
# the true slot, so a correct-looking declaration and a positive judge cannot
# hide a wrong equation. No parser failure counts as a negative observation.


def _declare(target, bindings, owners, equations, comparands=()):
    entity, unit, role, operation, scope = target.split()
    inputs = {f"p{i}": s.split("/") for i, s in enumerate(bindings.split())}
    rows = equations.split("; ")
    return dict(target_entity=entity, target_unit=unit, target_role=role,
                slots=dict(owners=list(owners), comparands=list(comparands),
                           operation=operation, scope=scope),
                equations=rows, requested=rows[-1].split()[0], constraints=[])


def _compile_pair(stem, wire, py):
    params = stem_numbers_with_spans(stem)
    vals = {p["id"]: Fraction(p["value"]) for p in params}
    source = obligations(stem, params)
    program = compile_python("def solve(" + ",".join(vals) + "):\n    " + py.replace("; ", "\n    "),
                             tuple(vals), lift=literal_binder(source, mention_ledger(stem)))
    return Equations(wire, tuple(vals)), program, vals, source


_MARBLES = "items/shortfall ratio/multiplier ratio/marbles_ratio items/amount"
_ORDER = ["edc64d389", "e161b5245"]
_EXCESS = "marbles items difference comparison combined"
_BAD_INVENTORY = (_declare(_EXCESS, _MARBLES, _ORDER, "k = p3/p2; a = p1*k-p0", _ORDER),
                  "holding = p3; amanda = holding*p1/p2-p0; return amanda", 22, "wrong directed operand")
_FALSIFIERS = {
    "194": _BAD_INVENTORY,
    "226": _BAD_INVENTORY,
    "31": (_declare("cards items initial inverse before_sale",
                    "dollars/cost dollars/price ratio/retained dollars/extra", ["e561128bb"],
                    "required = p0 - p3; cards = required / (p1 * (1 - p2))"),
           "sold = (p0-p3)/p1; start = sold/(1-p2); return start", 50, "cash required"),
    "653": (_declare("plot minutes duration conversion tilling",
                     "feet/width feet/length feet/swath feet/distance seconds/time", ["ecd9fb1e1"],
                     "area = p0*p1; strip = p2*p1; length = area/strip*p1"),
            "passes = p0/p2; distance = p1*passes; return distance", 6600, "absent live time conversion"),
    "838": (_declare("goldfish fish hidden difference below_surface",
                     "percent/visible_rate fish/visible", ["e5f36ba9f"], "total = p1/(p0/100)"),
            "pond = 100*p1/p0; return pond", 60, "part complement"),
    "903": (_declare("coffee ounces remaining balance after_shrinking",
                     "percent/reduction cups/cup_count ounces/per_cup", [],
                     "initial = p1*p2; final = initial*(1-p0/100)*p1"),
            "cups = p1; volume = cups*cups*p2; left = volume-volume*p0/100; return left",
            100, "duplicated stock factor"),
}


@pytest.mark.parametrize("key", list(_FALSIFIERS))
def test_v4_correlated_scalar_falsifiers(key):
    stem = BAD[key]["stem"]
    wire, py, wrong, veto = _FALSIFIERS[key]
    system, program, vals, source = _compile_pair(stem, wire, py)
    assert system.solve(vals)[system.output] == wrong == program.run(vals)["target"]
    system.prove_unique(vals, wrong)
    flags = {}
    with pytest.raises(ValueError, match=veto):
        audit(stem, wire, projection_question(wire), YES, source=source_record(stem),
              system=system, diagnostics=flags)
    assert {k for k, v in flags.items() if not v["passed"]} == {"operation"}
    with pytest.raises(ValueError, match=veto):
        align(stem, wire, program, source=source)


@pytest.mark.parametrize("question,definition,py,expected,changed", [
    ("how many more marbles does Mabel have than Amanda?", "d = p3 - a",
     "excess = p3-held; return excess", 63, 66),
    ("how many fewer marbles does Amanda have than Mabel?", "d = p3 - a",
     "gap = p3-held; return gap", 63, 66),
    ("how many more marbles does Amanda have than Mabel?", "d = a - p3",
     "reverse = held-p3; return reverse", -63, -66),
    ("how many marbles does Amanda have?", "", "return held", 22, 24),
])
def test_v4_signed_projection_positives(question, definition, py, expected, changed):
    stem = BAD["194"]["stem"].split("how many")[0] + question
    decl = _EXCESS if definition else "marbles items inventory count current"
    ids = (_ORDER if expected > 0 else _ORDER[::-1]) if definition else _ORDER[1:]
    eq = "k = p3/p2; a = p1*k-p0" + ("; " + definition if definition else "")
    wire = _declare(decl, _MARBLES, ids, eq, ids if definition else [])
    system, program, vals, source = _compile_pair(stem, wire, "held = p3*p1/p2-p0; " + py)
    assert audit(stem, wire, projection_question(wire), YES, system=system)["structural"]
    result, _ = align(stem, wire, program, source=source)
    assert result["bidirectional_projection"] and result["actual_unique"] and result["target"] == str(expected)
    varied = dict(vals, p3=Fraction(90))
    assert system.solve(varied)[system.output] == changed == program.run(varied)["target"]
    system.prove_unique(varied, changed)


def test_v4_590_all_four_coordinates_and_infeasible_gift_rate():
    stem = GOOD["590"]["stem"]
    wire = _declare("students students total inverse class",
                    "percent/response_rate ratio/gift_rate dollars/gift_value dollars/gift_total",
                    ["efe16a941"],
                    "gift_cards = p3/p2; responses = gift_cards/p1; students = responses*100/p0")
    py = "responded = p0/100; value_per_student = responded*p1*p2; size = p3/value_per_student; return size"
    system, program, vals, source = _compile_pair(stem, wire, py)
    assert audit(stem, wire, projection_question(wire), YES, system=system)["structural"]
    result, _ = align(stem, wire, program, source=source)
    assert result["target"] == result["python_target"] == "50"
    assert result["actual_unique"] and result["symbolic_identity"] and result["bidirectional_projection"]
    assert {t["occurrence"] for t in result["perturbations"]} == set(vals)
    for k, alt, expected in [("p0", "25", 60), ("p1", "1/6", 100), ("p2", "5", 100), ("p3", "60", 60)]:
        varied = dict(vals, **{k: Fraction(alt)})
        assert system.solve(varied)[system.output] == expected == program.run(varied)["target"]
        system.prove_unique(varied, expected)
    with pytest.raises(ArithmeticError, match="outside source integer domain"):
        align(stem.replace("1/3", "2/3"), wire, program, source=obligations(
            stem.replace("1/3", "2/3"), stem_numbers_with_spans(stem.replace("1/3", "2/3"))))
    corrupt = deepcopy(wire)
    corrupt["slots"]["inputs"] = {"p2": ["dollars","total"], "p3": ["dollars","unit"]}
    with pytest.raises(ValueError, match="unsealed slots"):
        audit(stem, corrupt, projection_question(wire), YES)
    swapped = deepcopy(wire)
    swapped["equations"][0] = "gift_cards = p2/p3"
    with pytest.raises(ValueError,match="actual targets disagree"):
        align(stem, swapped, program, source=source)
