"""Regression tests for decision-bound transfer and bounded public knowledge."""
from dataclasses import replace
from hashlib import sha256

import pytest

from audit.v3_vceg.v3.formal_v3 import (
    SolutionGraph, SolutionStep, check_work_left, coverage_obligations,
    public_closure, require_open_decision, verify_transfer_v3,
)
from audit.v3_vceg.v3.formal_v3.dag_solution_graph import synthesize_dag
from audit.v3_vceg.v3.formal_v3.tests.test_subgraph_transfer import math_graph, committed_pair
from audit.v3_vceg.v3.formal_v3.tests.test_transfer import simple, map_affine
from audit.v3_vceg.v3.gate1_v3.bridge import (
    build_ledger, project_receipts, verify_aligned_subgraph_transfer,
)


def composite():
    anchor = math_graph(["(19-7)*(3+2)"], stem="There are 19, 7, 3 and 2 groups.")
    target = math_graph(["(31-11)*(8+5)"], stem="There are 31, 11, 8 and 5 groups.")
    cert = verify_aligned_subgraph_transfer(committed_pair(anchor), committed_pair(target))
    assert cert.status == cert.decision_status == "VERIFIED"
    dag = synthesize_dag(target, timeout_ms=cert.timeout_ms)
    return anchor, target, dag, cert


def project(anchor, target, dag, cert, candidate, *, history=(), learner=()):
    ledger = build_ledger(learner_id="student", target_qid="present", target_stem=target.stem,
                          anchor_qid="past", anchor_stem=anchor.stem, cached_b="Consider the groups.",
                          transfer=cert)
    work = check_work_left(dag.solution, dag.public_facts, history, candidate,
                           protected_answers=dag.protected_answers, public_stem=target.stem,
                           validated_learner_steps=learner)
    return project_receipts(transfer=cert, work=work, cached_b=ledger.cached_b, candidate=candidate,
                            no_history_rewrite="What belongs together?", ledger=ledger, anchor_graph=anchor,
                            target_graph=target, public_stem=target.stem, prior_disclosures=history,
                            validated_learner_steps=learner)


def test_open_match_and_exact_historical_replay():
    a, t, dag, cert = composite()
    action = cert.unfinished_target_operation["step_id"]
    assert action not in dag.terminals
    assert next(n for n in dag.nodes if n.id == action).kind == "MEANINGFUL_DECISION"
    projected, work = project(a, t, dag, cert, "Which quantities should you add?")
    assert projected["status"] == "VERIFIED" and work["status"] == "PASS"
    assert projected["delivered_sha256"] == sha256(b"Which quantities should you add?").hexdigest()
    assert projected["reachable_terminals"] == list(dag.terminals)
    for route, ids in projected["matched_decision_ids_by_route"].items():
        assert ids == [action] and action in projected["open_before"][route]
        assert action in projected["open_after"][route]
    with pytest.raises(ValueError, match="does not elicit"):
        project(a, t, dag, cert, "What color are the boxes?")


@pytest.mark.parametrize("history,learner,hint", [
    (("8+5", "Let's continue."), (), "Which quantities should you add?"),
    ((), ("8+5=13",), "Which quantities should you add?"),
    ((), (), "Compute 8+5. Which quantities should you add?"),
    ((), (), "The sum is 13. Which quantities should you add?"),
    ((), (), "Add 8 and 5. What is their sum?"),
])
def test_completed_match_with_unrelated_work_open_is_refused(history, learner, hint):
    a, t, dag, cert = composite()
    match = cert.unfinished_target_operation["step_id"]
    other = next(n.id for n in dag.nodes if n.operation == "subtract")
    assert other != match
    state = public_closure(dag.solution, dag.public_facts, history, hint,
                           protected_answers=dag.protected_answers, validated_learner_steps=learner)
    assert all(other in ids and match not in ids for ids in state["open_after"].values())
    if not history and not learner:
        assert all(match in ids for ids in state["open_before"].values())
    with pytest.raises(ValueError, match="matched action completed"):
        project(a, t, dag, cert, hint, history=history, learner=learner)


def test_disputed_work_is_separate_from_validated_execution():
    _, _, dag, cert = composite()
    args = dict(protected_answers=dag.protected_answers)
    prior = public_closure(dag.solution, dag.public_facts, **args)
    wrong = public_closure(dag.solution, dag.public_facts, disputed_learner_steps=("8+5=12",), **args)
    assert prior["history_sha256"] != wrong["history_sha256"]
    require_open_decision(wrong, cert.matched_decision_ids_by_route)
    known = public_closure(dag.solution, dag.public_facts, validated_learner_steps=("8+5=13",), **args)
    with pytest.raises(ValueError, match="matched action completed"):
        require_open_decision(known, cert.matched_decision_ids_by_route)


def test_no_terminal_or_its_alias_can_be_unfinished():
    _, _, dag, _ = composite()
    root, = dag.nodes_for_origin("slot", 0)
    for key in (root, *dag.terminals):
        assert next(n.kind for n in dag.nodes if n.id == key) == "TERMINAL_ANSWER"
        reach = dag.certify_reachability((root,), decision_ids=(key,))
        assert not reach["unfinished_target_operation"] and not reach["matched_decision_ids_by_route"]
    with pytest.raises(ValueError):
        dag.certify_reachability(dag.terminals)
    c = verify_transfer_v3(simple("2*x"), simple("x+x", 17), map_affine())
    assert c.status == "VERIFIED" and c.decision_status == "UNKNOWN"
    assert not c.unfinished_target_operation and "terminal_only" in c.decision_reason


def test_routine_alias_and_terminal_expression_in_a_question_are_not_decisions():
    graph = SolutionGraph((SolutionStep("apply", "divide", "28/4", "y"),
                           SolutionStep("alias", "copy", "y", "answer", ("y",), False)), ("answer",))
    state = public_closure(graph, {}, (), "28/4?", protected_answers={"answer": 7})
    assert not any(state["open_before"].values()) and not any(state["open_after"].values())
    assert state["closure_trace"]["slot0/route0"]["after"]["status"] == "TERMINAL_SETUP_DISCLOSURE"


def test_shortcut_route_missing_output_and_tampered_alias_fail_closed():
    graph = SolutionGraph((
        SolutionStep("share", "divide", "48/6", "y"),
        SolutionStep("left", "subtract", "y-3", "a", ("y",)),
        SolutionStep("direct", "divide", "20/4", "a"),
        SolutionStep("right", "add", "y+2", "b", ("y",)),
    ), ("a", "b"))
    answers = {"a": [5, "five"], "b": 10}
    coverage = coverage_obligations(graph, {}, answers)
    assert len(coverage) == 3 and [r["terminal"] for r in coverage] == ["a", "a", "b"]
    state = public_closure(graph, {}, protected_answers=answers, coverage_obligations=coverage)
    with pytest.raises(ValueError, match="matched action completed"):
        require_open_decision(state, {r["route"]: ["share"] for r in coverage})
    for bad in ((), coverage[:-1], coverage[::-1], [*coverage, coverage[0]]):
        with pytest.raises(ValueError, match="incomplete routes"):
            public_closure(graph, {}, protected_answers=answers, coverage_obligations=bad)
        assert check_work_left(graph, protected_answers=answers, coverage_obligations=bad).blocked
    with pytest.raises(ValueError, match="altered public facts"):
        public_closure(graph, {}, protected_answers={"a": 5, "b": 10}, coverage_obligations=coverage)
    with pytest.raises(ValueError, match="protected slot"):
        coverage_obligations(graph, {}, {"a": 5})


def test_wait_for_prerequisites_but_do_not_solve_from_initial_facts():
    graph = SolutionGraph((SolutionStep("first", "subtract", "x-y", "f", ("x", "y")),
                           SolutionStep("second", "divide", "f/2", "s", ("f",)),
                           SolutionStep("last", "add", "s+5", "out", ("s",))), ("out",))
    state = public_closure(graph, {"x": 10, "y": 2}, (), "10-2", protected_answers={"out": 9})
    assert state["open_before"] == {"slot0/route0": ["first"]}
    assert state["open_after"] == {"slot0/route0": ["second"]}


@pytest.mark.parametrize("change", ["unit", "time_index", "role", "domain", "price", "divisor"])
def test_compatible_algebra_is_insufficient_on_changed_roles(change):
    a = math_graph(["(19-7)*3"], stem="Runners have speed 19 and 7 for 3 hours.")
    t = math_graph(["(31-11)*8"], stem="Cars have speed 31 and 11 for 8 hours.")
    if change == "price":
        t = replace(t, stem="A price per metre of 31 and 11 for 8 metres.")
    elif change == "divisor":
        t = replace(t, stem="31 divided by divisor 11 has quotient and remainder. Also 8.")
    elif change == "domain":
        t = replace(t, domain="finance")
    else:
        t = replace(t, requested_slots=(replace(t.requested_slots[0], **{change: "other"}),))
    cert = verify_transfer_v3(a, t)
    assert cert.status != "VERIFIED" or cert.decision_status == "UNKNOWN"
    assert cert.unfinished_target_operation is None


def test_incomplete_representation_must_not_be_hidden_by_a_passing_primary():
    a, t, _, _ = composite()
    secondary = replace(t, requested_slots=(replace(t.requested_slots[0], expression="260"),))
    pair = committed_pair(t)
    pair["independent"] = secondary.to_dict()
    pair["compilation_attempts"]["independent"][0]["graph_sha256"] = secondary.sha256
    cert = verify_aligned_subgraph_transfer(committed_pair(a), pair)
    assert cert.decision_status == "UNKNOWN" and cert.unfinished_target_operation is None
    assert "incomplete_routes" in cert.decision_reason


@pytest.mark.parametrize("text", [
    "What is your address?", "Can you summarize?", "What is the sum of 8 and 5?",
    "What is 8 plus 5? Which numbers should you add?",
    "The sum of 8 and 5 is 13. Which quantities should you add?",
    "8 and 5 give 13. Which numbers should you add?",
    "Why are 31 and 11 added?", "Which quantities should you add, 31 and 11?",
])
def test_action_cue_cannot_be_a_substring_or_supply_the_matched_operands(text):
    with pytest.raises(ValueError, match="matched"):
        project(*composite(), text)


def test_period_is_a_sentence_boundary_without_accepting_decimal_prefixes():
    graph = SolutionGraph((SolutionStep("result", "multiply", "8*4", "x"),), ("x",))
    args = dict(protected_answers={"x": 32})
    assert check_work_left(graph, {}, ["The answer is 32."], "", **args).status == "LITERAL_ANSWER_LEAK"
    assert check_work_left(graph, {}, ["The answer is 32.5."], "", **args).status != "LITERAL_ANSWER_LEAK"
    observed = check_work_left(graph, {}, validated_learner_steps=["8*4=32"], **args)
    assert observed.blocked and observed.matches[0].source == "validated_learner"


@pytest.mark.parametrize("suffix", ["*1", "+0", "-0", "/1", "*(3-2)", "*(4/4)", "+(4-4)"])
def test_neutral_continuation_does_not_turn_an_answer_into_a_choice(suffix):
    a = math_graph(["(17+9)" + suffix], stem="17, 9, 1, 0, 3, 2, 4 units")
    t = math_graph(["(8+5)" + suffix], stem="8, 5, 1, 0, 3, 2, 4 units")
    proof = verify_transfer_v3(a, t)
    assert not proof.unfinished_target_operation


@pytest.mark.parametrize("text", [
    "What color are these items?", "Factor out 42. Which factor should you choose?",
    "The common factor is 42. What remains inside the brackets?", "提取42作为公因数，怎样计算？",
])
def test_explicit_factor_prompt_must_leave_the_actual_choice_open(text):
    from audit.v3_vceg.v3.gate1_v3.tests.control_cases import factor_case
    from audit.v3_vceg.v3.gate1_v3.bridge import _proposal_closure
    cert = verify_transfer_v3(*factor_case(42, ("2*22", "156")))
    assert cert.decision_status == "VERIFIED"
    assert cert.unfinished_target_operation["operation"] == "choose_common_factor"
    with pytest.raises(ValueError, match="matched"):
        _proposal_closure(cert.to_dict(), (), (), text)
