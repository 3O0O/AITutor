"""Exact local Wave 17 chain replay and development-only Wave 18 falsifiers."""
import copy
import json
import re

import pytest

from .fixtures.controlled_replay import historical_controlled

from audit.v3_vceg.v3.epistemic_v3.discourse_rewriter import (
    render_local_patches, segment_draft)
from audit.v3_vceg.v3.epistemic_v3.evidence_ledger import DiscoursePatch, ClaimLink
from audit.v3_vceg.v3.epistemic_v3.whole_text_auditor import (
    dependency_neighborhood, positive_endorsement)

from . import english_edit as edit
from .replay_mtb import (
    CONTROLS, StubTokenizer, fixtures, inputs, replay_archived, replay_editor, replay_integrated)
from .wave3_diagnostic import bound_checks


# The archived CPU editor expects the original controlled-English reader.
pytestmark = pytest.mark.usefixtures("historical_controlled")

CASES = fixtures()
LONG = ("Read the problem.  Note each pair.\nThat’s correct!\tReview the weights.  \n"
        "Check the units.   Read the question.\r\nTherefore the total is settled.  "
        "Identify each weight.\nKeep the labels.  Explain the reasoning.")


@pytest.mark.parametrize("row", sorted(set(CASES) - CONTROLS))
def test_archived_exact_and_new_editor(row):
    r = CASES[row]
    assert replay_archived(r)
    # Hold W17 formal inputs fixed. The CLI reruns with the digest-pinned
    # tokenizer. Unit tests use a portable tokenizer and still check exact bytes.
    result = replay_editor(r)
    release, = result["releases"].values()
    old, = r["v3"]["releases"].values()
    if row in (11, 43, 749, 667, 699, 384, 594):
        # The loan and inventory scope questions lack an open intermediate.
        # Two other baselines have no detected defect under the new policy.
        assert release["decision"] == "abstain"
        assert release["reason"] == ("no_defect" if row in (384, 594) else "terminal_only")
        assert release["hint"].encode() == r["baseline"].encode()
        return
    assert release["decision"] == "edit"
    assert release["hint"].encode() == old["hint"].encode()
    receipt = result["candidate_receipt"]["edit_receipt"]
    assert receipt["scope"] == "CURRENT_SUGGESTION"
    assert not receipt["historical_transfer"] and not receipt["universal_action"]
    assert len(receipt["action_routes"]) == 2 and all(v["selected_routes"] for v in receipt["action_routes"])
    assert bound_checks(result, result["candidate_receipt"], release["hint"]) == (True, True)


@pytest.mark.parametrize("row", [833, 865])
def test_currency_crashes_are_repaired(row):
    r = CASES[row]
    assert "list index out of range" in r["v3"]["candidate_receipt"]["reason"]
    result = replay_editor(r)
    candidate = result["candidate_receipt"]
    assert candidate["decision"] == "edit" and result["work_pass"] and result["epistemic_pass"]
    assert candidate["hint"] == ("Consider the quantities “$3,000” and “$7,000” together. "
                                 "What subtotal in dollars do these two quantities give?")
    assert [a["order"] for a in candidate["attempts"] if a["passed"]] == [[0, 1], [1, 0]]
    combined = replay_integrated(r, StubTokenizer())
    assert combined["work_pass"] and combined["epistemic_pass"]
    assert combined["candidate_receipt"]["hint"] == candidate["hint"]


@pytest.mark.parametrize("terms,cause", [
    (("$", "$7,000"), "ambiguous_binding"), (("3000", "7000"), "ambiguous_binding"),
    (("CAD $3000", "$7000"), "ambiguous_binding"), (("$3,000", "7 kg"), "incompatible_domains"),
    (("3 kg", "7 pounds"), "incompatible_domains"), (("3 kg", "3 kg"), "ambiguous_binding"),
    (("$3,000", "$3000.00"), "ambiguous_binding"),
    (("$10 per month", "$20"), "incompatible_domains"),
    (("$10", "€20"), "ambiguous_binding"),
])
def test_ambiguous_quantities_fail_closed(terms, cause):
    with pytest.raises(ValueError, match=cause):
        edit.render(dict(operation="sum", terms=terms), 2)


def test_ordered_amounts_and_units():
    plan = dict(operation="difference", terms=("$7000", "$3000"))
    rendered = " ".join(edit.render(plan, 2))
    assert rendered.index("$7000") < rendered.index("$3000") and "dollars" in rendered
    assert "dollars per month" in edit.render(
        dict(operation="sum", terms=("$5 per month", "$10 per month")), 2)[1]
    with pytest.raises(ValueError, match="incompatible_domains"):
        edit.render(dict(plan, dimensions=[("kg", ""), ("kg", "")]), 2)


@pytest.mark.parametrize("row", [45, 352])
def test_immutable_baseline_and_both_edit_orders(row):
    r = CASES[row]
    assert "provenance" in r["v3"]["candidate_receipt"]["reason"]
    result = replay_editor(r)
    candidate = result["candidate_receipt"]
    first, second = candidate["attempts"]
    assert first["order"] == [0, 1] and second["order"] == [1, 0]
    assert "link_failure" == first["reason"] and first["findings"] and first["links"]
    if row == 45:
        assert second["accepted"] and candidate["decision"] == "edit"
        assert candidate["edit_receipt"]["stages"][0]["script"]["cached_b_sha256"] == edit.sha(r["baseline"])
        assert "both dumbbells" in candidate["hint"]
    else:
        assert second["reason"] == "no_defect" and candidate["decision"] == "abstain"
        assert candidate["hint"].encode() == r["baseline"].encode()
        assert "two rabbits" in candidate["hint"]


def test_splice_of_two_individually_passing_orders_and_context_rebinding():
    context, ledger = inputs(CASES[13])
    history = context["dialogue"]
    proposals = list(edit._discover(ledger, context, history, []))
    a, b = [edit._attempt(ledger, context, history, *p, None, {})
            for p in proposals[:2]]
    base, final = ledger.cached_b, a["hint"]
    left, right = a["edit_receipt"], b["edit_receipt"]
    assert left["attempt_id"] != right["attempt_id"] and final == b["hint"]
    for proof in (left, right):
        assert edit.verify_chain(base, final, ledger, json.loads(json.dumps(proof)), context)
    for key in ("audit", "work", "cumulative", "delivery"):
        mixed = copy.deepcopy(left)
        mixed["checks"][key] = right["checks"][key]
        mixed["receipt_sha256"] = edit.digest({k: v for k, v in mixed.items() if k != "receipt_sha256"})
        assert not edit.verify_chain(base, final, ledger, mixed, context)
    assert not edit.verify_chain(base, final + " ", ledger, left, context)
    assert not edit.verify_chain(base, final, ledger, left, dict(context, dialogue=list(reversed(history))))
    other_ledger = type(ledger).from_dict(dict(ledger.to_dict(), target_qid="another_task"))
    assert not edit.verify_chain(base, final, other_ledger, left, context)
    prior = [dict(role="teacher", text="The answer is 32."), *history]
    guarded = edit.write_english_candidate(None, ledger, dict(context, dialogue=prior))
    assert guarded["decision"] == "abstain" and guarded["hint"] == base
    assert not edit.verify_chain(base, final, ledger, left, dict(context, dialogue=prior))


@pytest.mark.parametrize("two", [False, True])
def test_eduardo_ten_unit_atomic_policy_and_whitespace(two):
    base = LONG if two else LONG.replace("Therefore the total is settled.", "Check every pair.")
    r = CASES[13]
    assert replay_editor(r, base=base)["candidate_receipt"]["reason"] == "policy_scope"
    result = replay_editor(r, base=base, local_span_policy=True, native_turn_cap=4192)
    candidate = result["candidate_receipt"]
    assert candidate["decision"] == "edit" and result["epistemic_pass"] and result["work_pass"]
    proof = candidate["edit_receipt"]
    assert proof["kind"] == "wave18_atomic_spans"
    stage, = proof["stages"]
    old, new = map(segment_draft, (base, candidate["hint"]))
    assert len(old) == len(new) == 10
    changed = [a.index for a, b in zip(old, new) if a.text.encode() != b.text.encode()]
    assert changed == ([2, 6] if two else [2])
    assert stage["receipt"]["neighborhood"]["affected"] == [f"U{i+1}" for i in changed]
    for a, b in zip(old, new):
        assert re.search(r"\s*$", a.text)[0].encode() == re.search(r"\s*$", b.text)[0].encode()
        if a.index not in changed:
            assert a.text.encode() == b.text.encode()
    assert "both dumbbells" in candidate["hint"] and "correct!" not in candidate["hint"]


@pytest.mark.parametrize("u8", ["Thus the result is final.", "Use it again.", "That means you were right."])
def test_third_dependency_forces_exact_fallback(u8):
    base = LONG.replace("Identify each weight.", u8)
    result = replay_editor(CASES[13], base=base, local_span_policy=True, native_turn_cap=4192)
    candidate = result["candidate_receipt"]
    assert candidate["reason"] == "unrepaired_dependency"
    assert candidate["hint"].encode() == base.encode()


def test_atomic_scope_claims_and_budget():
    _, original = inputs(CASES[13])
    ledger = edit.ledger_for(original, LONG)
    units = segment_draft(LONG)
    def patch(index):
        t = "Check the weights?"
        return DiscoursePatch(f"U{index+1}", edit.sha(units[index].text), t, (ClaimLink(0, len(t), "target"),))
    for bad in ((patch(2),), (patch(2), patch(2)), (patch(2), patch(3)), (patch(2), patch(6), patch(7)),
                (edit.replace(patch(2), old_sha256="a"*64), patch(6)),
                (edit.replace(patch(2), links=(ClaimLink(0, 5, "forged"),)), patch(6))):
        with pytest.raises(ValueError):
            render_local_patches(ledger, edit.sha(LONG), bad, defect_indices=(2,))
    result = replay_editor(CASES[13], base=LONG, local_span_policy=True, native_turn_cap=10)
    assert result["abstention_counters"] == {"budget_exhaustion": 1}
    assert next(iter(result["releases"].values()))["hint"] == LONG


def test_quote_boundaries_polarity_and_shared_variables():
    units = segment_draft('1. Dr. Lina wrote “Is 3.5 right? Check.”\n2. Revisit the equation.')
    assert len(units) == 2 and "3.5" in units[0].text
    for text in ("That's not correct!", 'He wrote “That is correct!”', "If that is correct, what follows?"):
        assert not positive_endorsement(text)
    assert positive_endorsement("Well reasoned!")
    units = segment_draft('Set x = 3. Read the question. Compare x to y. Check y.')
    assert dependency_neighborhood(units, (0,))[0] == (0, 2, 3)
    with pytest.raises(ValueError):
        segment_draft('He said “yes.')


def test_failure_specific_causes():
    context, ledger = inputs(CASES[13])
    for mutation, expected in (
        (dict(solution_graph={"steps": [], "requested_outputs": []}), "empty_graph"),
        (dict(additional_paths=[]), "incomplete_routes"),
        (dict(coverage_obligations=[]), "incomplete_routes"),
    ):
        result = edit.write_english_candidate(None, ledger, dict(context, **mutation))
        assert result["decision"] == "abstain" and result["hint"] == ledger.cached_b
        assert result["rejection_counters"] == {expected: 1}
    labels = {"empty_graph", "incomplete_routes", "ambiguous_binding", "completed_action",
              "terminal_only", "incompatible_domains", "failed_projection", "no_defect",
              "exception", "budget_exhaustion", "provenance_failure", "link_failure"}
    assert {edit.failure_code(k) for k in labels} == labels


def test_disclosures_no_defect_and_alignment_counters(monkeypatch):
    from . import port
    from types import SimpleNamespace
    context, ledger = inputs(CASES[833])
    correct = edit.ledger_for(ledger, "How would you compare the numbers?")
    assert edit.write_english_candidate(None, correct, context)["reason"] == "no_defect"
    for role in ("teacher", "student"):
        prior = dict(role=role, text="3000 + 7000 = 10000")
        blocked = edit.write_english_candidate(None, ledger, dict(context, dialogue=[prior, *context["dialogue"]]))
        assert blocked["decision"] == "abstain" and blocked["hint"] == ledger.cached_b
    ep = port.episode("row", "user", "question", ledger.target_stem)
    engine = SimpleNamespace(tokenizer=StubTokenizer(), model_id="captured")
    for reason in ("malformed_encoding", "wrong_projection", "domain", "unsupported_constraint",
                   "uncertain_source", "unbound_symbol", "budget_exhaustion"):
        monkeypatch.setattr(port.dependencies(), "compile_math_pair",
                            lambda *args: {"alignment": {"status": "UNKNOWN", "reason": reason}})
        result = port.current_release(engine, ep, ledger.cached_b, context["dialogue"])
        assert result["abstention_counters"] == {reason: 1}
        assert next(iter(result["releases"].values()))["hint"] == ledger.cached_b

def test_currency_grounding_retains_denominators_and_rejects_ambiguity():
    from .wave7_grounding import amounts
    assert not amounts("CAD $3000 and USD $7000")
    assert not amounts("$3,000 and $3,000.")
    amounts_by_value = amounts("$10 per month and $20 per year.")
    assert next(iter(amounts_by_value[10])).denominator == "month"
    assert next(iter(amounts_by_value[20])).denominator == "year"
