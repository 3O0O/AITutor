"""Mechanical wire placement and reverse spelling regressions."""
from copy import deepcopy
import json
import re

import pytest

from .open_domain import LOWER
from .public_cache import canonical
from .roundtrip_audit import _tokens, structural
from .sealed_projection import back_packet, parse_projection, projection_question
from .test_wave18v4_gate import POSITIVE, STEMS, responses, run, wire


def _lower(raw):
    stem = STEMS["368"]
    equations, python, _ = POSITIVE["368"]
    replies = responses(stem, wire("368", equations), python)
    replies.update(lower=canonical(raw), back="What is the remaining money in dollars "
                   "for e8a8d5cfc after_payment?")
    return run(stem, replies)


def _flat(scope="after_payment"):
    candidate = dict(wire("368", POSITIVE["368"][0]), target_entity="money", scope=scope)
    del candidate["slots"]["scope"]
    return candidate


def test_lower_packet_and_lossless_nesting():
    raw = _flat()
    expected = deepcopy(raw)
    expected["slots"]["scope"] = expected.pop("scope")
    core, prompts, _ = _lower(raw)
    assert core["original_lower"] == raw and core["primary"] == expected
    assert core["f3_status"] == "pass" and core["alignment"]["status"] == "VERIFIED"
    assert core["alignment"]["target"] == "10"
    packet = json.loads(dict(prompts)["lower"])
    assert packet["entities"] == {"e8a8d5cfc": "Grayson"}
    assert [(p["id"], p["value"]) for p in packet["parameters"]] == [
        ("p0", "50"), ("p1", "5"), ("p2", "20"), ("p3", "7")]
    assert all("⟦" + p["id"] + "⟧" in packet["problem"] for p in packet["parameters"])
    example, = [json.loads(line) for line in LOWER.splitlines() if line.startswith("{")]
    assert example["slots"] == dict(owners=["e1234abcd"], comparands=[], scope="after_payment")


@pytest.mark.parametrize("nested", ["after_payment", "daily", "", None])
def test_duplicate_scope_always_malformed(nested):
    raw = _flat()
    raw["slots"]["scope"] = nested
    core, prompts, _ = _lower(raw)
    assert core["alignment"]["cause"] == "malformed_encoding"
    assert "back" not in dict(prompts) and core["original_lower"] == raw


@pytest.mark.parametrize("scope", ["", "after payment", "after__payment", "2004", "p32", None])
def test_moved_scope_still_requires_atom(scope):
    core, prompts, _ = _lower(_flat(scope))
    assert "projection atom" in core["alignment"]["diagnostic"]
    assert "back" not in dict(prompts)


def test_quantity_cannot_become_calendar_scope():
    raw = _flat("p2")
    core, _, _ = _lower(raw)
    assert core["f3_diagnostics"]["binding"] == dict(passed=False, reason="wrong calendar scope")
    assert core["f3_status"] == "reject"


@pytest.mark.parametrize("definition,reason", [
    ("p0 = 10", "invalid or redefined variable"),
    ("bucket_capacity = 120", "unlicensed structural constant"),
])
def test_literal_bindings_fail_before_reverse(definition, reason):
    raw = _flat()
    raw["equations"].insert(0, definition)
    core, prompts, _ = _lower(raw)
    assert core["original_lower"] == raw and core["alignment"]["diagnostic"] == reason
    assert "back" not in dict(prompts)


def test_reverse_atoms_share_spelling_and_tokens():
    assert re.escape("after_payment") == "after_payment"
    w = dict(wire("368", POSITIVE["368"][0]), target_role="remaining_balance",
             target_entity="class_fund", target_unit="us_dollars")
    packet = back_packet(w)
    spaced = projection_question(w)
    mixed = spaced
    for key in ("target_role", "target_entity", "target_unit", "scope"):
        atom = packet[key]
        words = atom.replace("_", " ")
        assert _tokens(atom) == _tokens(words)
        mixed = mixed.replace(words, atom)
        assert mixed != spaced and atom in mixed
        assert parse_projection(mixed, packet) == parse_projection(spaced, packet)
        assert structural(STEMS["368"], w, mixed) == structural(STEMS["368"], w, spaced)
    for wrong in ("after__payment", "after  payment", "after-payment", "before_payment"):
        with pytest.raises(ValueError, match="unsupported reverse projection"):
            parse_projection(mixed.replace("after_payment", wrong), packet)


def test_underscores_cannot_hide_a_comparison():
    w = dict(wire("368", POSITIVE["368"][0]), target_role="remaining_more_than")
    for role in ("remaining more than", "remaining_more_than"):
        back = projection_question(w).replace("remaining more than", role)
        with pytest.raises(ValueError, match="unsupported comparison"):
            structural(STEMS["368"], w, back)
