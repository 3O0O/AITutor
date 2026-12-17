"""Only the positions of known fields and checked input assertions may change."""
from copy import deepcopy

import pytest

from .open_domain import LOWER, SPEC, bind_equations
from .public_cache import canonical
from .public_relation import literal_binder
from .sealed_projection import back_packet
from .test_wave18v4_gate import responses, run


STEM = "A bin has 10 screws. A worker adds 5 screws. How many screws are in the bin in total?"
WIRE = dict(target_role="total", target_entity="screws", target_unit="screws",
            constraints=[], slots=dict(owners=[], comparands=[], scope="general"),
            equations=["total=p0+p1"], requested="total")


def _lower(raw):
    replies = responses(STEM, WIRE, "amount=p1+p0")
    replies["lower"] = canonical(raw)
    result, prompts, _ = run(STEM, replies)
    assert result["original_lower"] == raw
    return result, dict(prompts)


def _verified(raw):
    result, prompts = _lower(raw)
    assert result["primary"] == WIRE
    assert prompts["back"] == canonical(back_packet(WIRE))
    assert result["f3_status"] == "pass"
    assert result["alignment"]["status"] == "VERIFIED"
    assert result["alignment"]["target"] == "15"
    assert result["alignment"]["dependencies"] == ["p0", "p1"]


def _denied(raw):
    result, prompts = _lower(raw)
    assert result["alignment"]["status"] != "VERIFIED"
    assert result["f3_status"] == "not_run" and "back" not in prompts
    return result["alignment"]


def test_lower_names_all_required_keys_and_prebound_inputs():
    instruction = LOWER.split("Example format")[0]
    assert all(f'"{key}"' in instruction for key in WIRE)
    assert 'Never omit "requested" and never rename it to "queried".' in instruction
    assert 'NEVER include lines like "p0 = 10" or copy raw numbers from the specification.' in instruction
    assert "⟦pN⟧" in SPEC and "p0 * p1" in SPEC


@pytest.mark.parametrize("alias", [False, True])
def test_omitted_or_renamed_requested_preserves_original_lower(alias):
    raw = deepcopy(WIRE)
    requested = raw.pop("requested")
    if alias:
        raw["queried"] = requested
    _verified(raw)


@pytest.mark.parametrize("alias", ["total", "other", None])
def test_ambiguous_requested_roles_rejected_even_if_equal(alias):
    assert _denied(dict(WIRE, queried=alias))["cause"] == "malformed_encoding"


def test_explicit_wrong_target_is_never_replaced():
    raw = dict(WIRE, requested="first", equations=["first=p0", "total=first+p1"])
    assert _denied(raw)["cause"] == "wrong_projection"
    raw["queried"] = raw.pop("requested")
    assert _denied(raw)["cause"] == "wrong_projection"


def test_simultaneous_unknowns_require_an_explicit_projection():
    # Even an equation that looks like a definition cannot pick a target here.
    raw = dict(WIRE, unknowns={"total": "integer"})
    del raw["requested"]
    assert _denied(raw)["diagnostic"] == "unexpected affine fields"
    raw["queried"] = "total"
    result, _ = _lower(raw)
    assert result["primary"] == dict(WIRE, unknowns=raw["unknowns"])
    assert result["alignment"]["status"] == "VERIFIED"


@pytest.mark.parametrize("invalid", [
    [], ["p0 = 10"], ["total==p0+p1"], ["total-p1=p0"], ["total="],
    ["x=y", "y=p1", "total=p0+x"], ["x=p0", "x=p1", "total=x"],
])
def test_no_projection_from_malformed_or_nontriangular_system(invalid):
    raw = dict(WIRE, equations=invalid)
    del raw["requested"]
    _denied(raw)


@pytest.mark.parametrize("declaration", ["p0 = 10", "p0=10.000", "p0 = 20 / 2"])
def test_exact_input_assertions_are_recorded_but_never_projected(declaration):
    raw = dict(WIRE, equations=[declaration, *WIRE["equations"]])
    _verified(raw)


def test_exact_rationals_and_last_computed_definition():
    raw = dict(WIRE, equations=["p0 = -1/3", "total=p0+p1", "p1 = .25"])
    del raw["requested"]
    saved = deepcopy(raw)
    wire, proofs = bind_equations(raw, literal_binder({}, ()), {"p0": "-1/3", "p1": "1/4"})
    assert raw == saved and wire == WIRE and not proofs


@pytest.mark.parametrize("declaration", [
    "p0 = 11", "p0 = 5", "p2 = 10", "p0 = 1/0", "p0 = 10.0000000000000000001",
])
def test_false_or_unknown_input_assertion_is_unbound(declaration):
    denial = _denied(dict(WIRE, equations=[declaration, *WIRE["equations"]]))
    assert denial["cause"] == "unbound_symbol"


@pytest.mark.parametrize("line", [
    "bucket_capacity = 120", "weeks_per_month = 4", "total_cost = 48*1 + 36*2", "total_sales == 35",
])
def test_unlicensed_literals_are_never_rewritten(line):
    denial = _denied(dict(WIRE, equations=["p0 = 10", line, *WIRE["equations"]]))
    assert denial["diagnostic"] == "unlicensed structural constant"


@pytest.mark.parametrize("line", ["p0 == 10", "p0 = 10 + 0", "p0 = p1 * 2", "p0 = (10)"])
def test_only_bare_single_equals_literal_is_an_input_assertion(line):
    _denied(dict(WIRE, equations=[line, *WIRE["equations"]]))
