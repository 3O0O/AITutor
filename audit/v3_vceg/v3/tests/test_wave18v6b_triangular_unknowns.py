"""Sort-preserving routing between definitions and simultaneous equations."""
from copy import deepcopy
from fractions import Fraction
import json

import pytest

from wave18_candidate import open_domain
from wave18_candidate.affine_system import AffineSystem
from wave18_candidate.cross_paradigm_align import Equations, triangular_wire
from wave18_candidate.model_json import loads
from wave18_candidate.public_cache import PublicSpecCache, canonical
from wave18_candidate.sealed_projection import back_packet
from wave18_candidate.test_wave18v4_gate import POSITIVE, STEMS, responses, run, wire
from wave18_candidate.test_wave18v4_wires import pair, wire as assignments
from wave18_candidate.test_wave18v6_edit import CONTEXT, REPLIES


def test_prompt_reserves_unknowns_for_cycles():
    assert ('OMIT "unknowns" for normal step-by-step equations! Include "unknowns" ONLY for '
            'simultaneous cyclic equations where an unknown appears on the RHS before it is defined.'
            in open_domain.LOWER)
    example = open_domain.LOWER.split("Example format for an unrelated problem:\n")[1].splitlines()[0]
    assert "unknowns" not in loads(example)
    assert open_domain.POLICY.startswith("w18v6b-rational-")


@pytest.mark.parametrize("key,sorts,target", [
    ("368", {"remaining": "integer"}, "10"),
    ("368", {"raised": "integer", "cost": "rational"}, "10"),
    ("135", {"couples": "integer"}, "60"),
    ("255", {"red_beads": "integer", "white_beads": "integer", "silver_beads": "rational"}, "10"),
])
def test_declared_assignments_keep_telemetry_f3_and_every_sort(key, sorts, target, tmp_path):
    if key == "255":
        stem, replies = CONTEXT["question"], REPLIES.copy()
        plain = loads(replies["lower"])
    else:
        stem = STEMS[key]
        if key == "135":
            eq = "students=p0; singles=p1; paired=students-singles; couples=paired/2"
            python = "attending=p0-p1; answer=attending/2"
        else:
            eq, python, _ = POSITIVE[key]
        plain = wire(key, eq)
        replies = responses(stem, plain, python)
    raw = dict(plain, unknowns=sorts)
    before = deepcopy(raw)
    replies["lower"] = json.dumps(raw, indent=2)
    names = [p["id"] for p in open_domain.stem_numbers_with_spans(stem)]
    system = Equations(raw, names)
    assert type(system) is Equations and system.projection_wire == plain
    assert system.sorts == sorts and system.sorts is not sorts
    assert back_packet(raw) == back_packet(plain) and raw == before
    cache = PublicSpecCache(tmp_path/"pairs.sqlite")
    result, prompts, log = run(stem, replies, cache)
    assert result["original_lower"] == raw == before
    assert log[2]["raw"] == replies["lower"]
    assert dict(prompts)["back"] == canonical(back_packet(plain))
    assert json.loads(dict(prompts)["judge"])["formal"]["unknowns"] == sorts
    assert result["f3_status"] == "pass", result["alignment"]
    proof = result["alignment"]
    assert proof["status"] == "VERIFIED" and "elimination" not in proof, proof
    assert proof["sorts"] == sorts and proof["target"] == proof["python_target"] == target
    assert proof["symbolic_identity"] and proof["actual_unique"] and proof["symmetric_poles"]
    assert len(proof["perturbations"]) >= 3
    assert all(t["unique"] and t["target"] == t["python_target"] for t in proof["perturbations"])
    for point in [proof, *proof["perturbations"]]:
        for name, sort in sorts.items():
            if sort == "integer":
                assert Fraction(point["witness"][name]).denominator == 1
    warm, calls, again = run(stem, {}, cache)
    assert not calls and sum(e["cache_hit"] for e in again) == 5
    assert canonical(result).encode() == canonical(warm).encode()


def test_fractional_intermediate_rejected_even_if_target_whole():
    params = dict(p0=Fraction(5))
    w = assignments("a=p0/2; b=a*2", unknowns={"a":"integer", "b":"integer"})
    system = Equations(w, params)
    with pytest.raises(ArithmeticError, match="nonintegral"):
        system.solve(params)
    with pytest.raises(ValueError, match="solver witness"):
        system.prove_unique(params, 5)
    rational = Equations(dict(w, unknowns={"a":"rational", "b":"integer"}), params)
    assert rational.solve(params) == {"a":Fraction(5, 2), "b":5}
    with pytest.raises(ArithmeticError, match="nonintegral"):
        system.solve({"p0":Fraction(6)}, ("a", Fraction(5, 2)))


def test_perturbations_cannot_count_fractional_points():
    eq = "a=p0-p1; pairs=a/2"
    w = assignments(eq, unknowns={"pairs":"integer"})
    system = Equations(w, ("p0", "p1"))
    assert system.solve({"p0":123, "p1":3})["pairs"] == 60
    with pytest.raises(ArithmeticError, match="nonintegral"):
        system.solve({"p0":124, "p1":3})
    with pytest.raises(ArithmeticError, match="nonintegral"):
        pair(STEMS["135"].replace("123", "124"), eq, "y=(p0-p1)/2; return y", unknowns=w["unknowns"])
    # A legal actual point alone cannot license a proof with fewer than three trials.
    with pytest.raises(ValueError, match="fewer than three"):
        pair("A crate holds 7 parts. How many parts are there?",
             "a=7/p0; y=a*2", "q=7/p0; answer=q*2; return answer",
             unknowns={"a":"integer"})


@pytest.mark.parametrize("sorts", [
    None, 1, "integer", [], [("y","integer")], {}, {"ghost":"integer"},
    {"x":"number"}, {"x":None}, {"x":["integer"]}, {1:"rational"}, {"":"integer"},
    {"p0":"integer"}, {"p99":"integer"}, {"__x":"integer"}, {"ab__cd":"integer"},
    {"bad-name":"integer"}, {"class":"rational"}, {"x"*41:"integer"},
    {f"v{i}":"integer" for i in range(21)},
])
def test_invalid_declarations_fail_closed(sorts):
    w = assignments("x=p0+p1; y=x*p1", unknowns=sorts)
    with pytest.raises(ValueError):
        Equations(w, ("p0", "p1"))
    with pytest.raises(ValueError):
        back_packet(w)


@pytest.mark.parametrize("sort", ["integer", "rational"])
def test_duplicate_or_conflicting_json_declarations_rejected(sort):
    with pytest.raises(ValueError, match="duplicate JSON field"):
        loads('{"unknowns":{"x":"integer","x":"' + sort + '"}}')
    with pytest.raises(ValueError, match="duplicate JSON field"):
        loads('{"unknowns":{"x":"integer"},"unknowns":{"x":"' + sort + '"}}')


def test_twenty_sorted_definitions_allowed():
    eqs = ["x0=p0"] + [f"x{i}=x{i-1}+p0" for i in range(1, 20)]
    w = assignments("; ".join(eqs), unknowns={f"x{i}":"integer" for i in range(20)})
    system = Equations(w, ("p0",))
    assert type(system) is Equations and len(system.sorts) == 20
    assert system.solve({"p0":Fraction(2)})["x19"] == 40
    assert "unknowns" not in back_packet(w)


def test_754_still_requires_full_affine_proof():
    equations, python, answer = POSITIVE["754"]
    w = wire("754", equations)
    names = tuple(p["id"] for p in open_domain.stem_numbers_with_spans(STEMS["754"]))
    assert type(Equations(w, names)) is AffineSystem
    assert "unknowns" in back_packet(w)
    result, _, _ = run(STEMS["754"], responses(STEMS["754"], w, python))
    proof = result["alignment"]
    assert result["f3_status"] == "pass" and proof["target"] == answer
    assert proof["elimination"]["bidirectional"] and not proof["shared_decisions"]


@pytest.mark.parametrize("eqs", ["y=x+p0; x=p1", "y=x+p0; x=p1-y"])
def test_forward_reference_or_real_cycle_keeps_affine_semantics(eqs):
    w = assignments(eqs, unknowns={"x":"rational","y":"rational"})
    s = Equations(w, ("p0","p1"))
    assert isinstance(s, AffineSystem) and "unknowns" in back_packet(w)
    s.prove_elimination(("p0","p1"))
    s.prove_unique(dict(p0=2, p1=8), 8 if eqs.endswith("p1") else 3)


@pytest.mark.parametrize("eqs,requested", [
    ("x=p0; x=p1", "x"), ("x=p0; y=x+p1", "x"), ("x==p0; y=x+p1", "y"),
    ("x=p0; y=z+p1", "y"), ("x=x+p0; y=x+p1", "y"),
])
def test_no_fast_path_for_redefinitions_wrong_target_or_unbound_references(eqs, requested):
    w = assignments(eqs, unknowns={"x":"integer","y":"rational"}, requested=requested)
    assert triangular_wire(w, ("p0", "p1")) is w


def test_new_path_cannot_bypass_vetoes():
    eq, python, _ = POSITIVE["368"]
    w = dict(wire("368", eq), unknowns={"raised":"integer"})
    replies = responses(STEMS["368"], w, python)
    for change in [dict(judge="{}"), dict(back="What is the cost?")]:
        result, _, _ = run(STEMS["368"], dict(replies, **change))
        assert result["f3_status"] == "reject" and result["alignment"]["status"] != "VERIFIED"
    result, _, _ = run(STEMS["368"], dict(replies, python="def solve(p0,p1,p2,p3):\n    return p0"))
    assert result["f3_status"] == "pass" and result["alignment"]["status"] != "VERIFIED"
