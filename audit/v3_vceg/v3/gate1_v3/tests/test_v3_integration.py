"""One deterministic test per forensic control group, in the registered order.

Positive probes are explicitly authored test proposals. A temporary synthetic
policy exercises the release branch. Its test-only fingerprint cannot authorize
the live pipeline. All historical panel votes are retrospective.
"""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from audit.v3_vceg.v3 import epistemic_v3 as epi
from audit.v3_vceg.v3.formal_v3 import (
    ConstraintNode, ObjectiveSpec, SolutionGraph, SolutionStep, audit_baseline_math,
    check_sat, check_work_left, solve_graph, verify_dual_formalization_v3)
from audit.v3_vceg.v3.formal_v3.frozen_graph import lower_frozen
from audit.v3_vceg.v3.formal_v3.frozen_transfer import replay_frozen_transfer
from audit.v3_vceg.v3.formal_v3.forensic_controls import literal_quote_status
from audit.v3_vceg.v3.formal_v3.replay_stage1_v2_offline import compare, load
from audit.v3_vceg.v3.formal_v3.tests import test_formal_v3 as native
from audit.v3_vceg.v3.formal_v3.tests.test_transfer import holding
from audit.v3_vceg.v3.formal_v3.transfer_verify_v3 import (
    PartitionAdaptation, TransferProposal, verify_transfer_v3)
from audit.v3_vceg.v3.formal_v3.work_left_replay import _public_bindings, _stem_graph
from audit.v3_vceg.v3.epistemic_v3.replay_frozen_epistemic_v3 import load_frozen
from audit.v3_vceg.v3.gate1_v3.bridge import (
    baseline_defects, build_ledger, project_receipts, project_work, text_sha256)
from audit.v3_vceg.v3.gate1_v3.tests.control_cases import (
    factor_case, overlap_case, pursuit_case, signed_case, vehicles_case)

PIPELINE = text_sha256("unit-test only / synthetic policy interface fixture")
MAIN, OBS = "outcome_only", "observed_work"


@pytest.fixture(scope="module")
def policy():
    ids = tuple(f"synthetic-unit-test-family-{i}" for i in range(60))
    plan = epi.CertificationPlan("temporary integration fixture", ids, (epi.FrozenPolicy(PIPELINE, .5),))
    labels = [dict(family_id=k, plan_sha256=plan.sha256, eligible=True, score=1.0,
                   harm_a=False, harm_b=False, preferred=True, nonredundant=True, incremental_loss=False)
              for k in ids]
    with TemporaryDirectory(dir=Path(__file__).parent) as path:
        with epi.CertificationRegistry(Path(path) / "fixture.sqlite") as registry:
            registry.register(plan)
            certificate = epi.certify_fixed_policy(plan, labels, registry=registry)
            assert certificate["certified"]
            yield certificate


@pytest.fixture(scope="module")
def archive():
    cp, releases = load()
    public, _, _, _ = load_frozen()
    return cp, releases, public


def case(archive, n, condition=MAIN):
    eid = f"G0-{n:03}"
    return archive[0][condition, eid], archive[2][eid]


def frozen_release(archive, n, arm, condition=MAIN):
    return archive[1][condition, f"G0-{n:03}", "VCEG_" + arm]


def ledger_for(row, public, cert=None, **fields):
    anchor = public["pinned_anchor"] or {}
    spans = row["learner_work_spans"]
    return build_ledger(learner_id=public["uid"], target_qid=public["current_qid"],
                        target_stem=public["target_question_public"]["stem"], cached_b=row["baseline"]["cached_b"],
                        anchor_qid=anchor.get("qid"), anchor_stem=anchor.get("stem", ""),
                        observed_record=spans[0] if spans else None, transfer=cert, **fields)


def work_context(row):
    # The sealed Module 1 retrospective adapter reconstructs these from public
    # quantities and the frozen blind specification. No official key join.
    spec = row["baseline"]["spec_primary"]
    graph, answers = _stem_graph(spec)
    if not graph.steps:
        spec = row["baseline"]["spec_independent"]
        graph, answers = _stem_graph(spec)
    graph, facts = _public_bindings(graph, spec)
    return graph, dict(public_facts=facts, protected_answers=answers, coverage_complete=bool(graph.steps))


def guarded(row, candidate, operation, strategy_transfer=None):
    graph, ctx = work_context(row)
    raw = check_work_left(graph, ctx["public_facts"], (), candidate,
                          protected_answers=ctx["protected_answers"], coverage_complete=ctx["coverage_complete"])
    return raw, project_work(raw, cached_b=row["baseline"]["cached_b"], candidate=candidate,
                             operation_id=operation, solution_graph=graph, strategy_transfer=strategy_transfer, **ctx)


def gate(policy, b, a, r, transfer, work, script, ledger, edit_receipt):
    return epi.release_with_v3_gate(b.encode(), a, r, transfer, work, script, ledger, edit_receipt or {},
                                    policy, pipeline_sha256=PIPELINE, certificate_sha256=policy["certificate_sha256"])


def linked_probe(archive, policy, n, graphs, history, action, op_cue, example, *,
                 condition=MAIN, fact=None, changes=(), unit_index=0):
    row, public = case(archive, n, condition)
    anchor, target, proposal = graphs
    stem = public["target_question_public"]["stem"]
    anchor = replace(anchor, stem=public["pinned_anchor"]["stem"])
    target = replace(target, stem=stem)
    cert = verify_transfer_v3(anchor, target, proposal)
    assert cert.status == "VERIFIED", cert.reason
    l = ledger_for(row, public, cert, verified_problem_facts=(fact,) if fact else ())
    b = l.cached_b
    from audit.v3_vceg.v3.epistemic_v3.discourse_rewriter import alternative_strategy_units, unit_edit_context
    units = epi.segment_baseline(b)
    scope = alternative_strategy_units(units, proposal.operation)
    indices = scope or (unit_index,)
    unit = units[indices[0]]
    before, after = unit_edit_context(units, indices)
    rep = history + action
    a = before + rep + after
    r = before + action + after
    if len(indices) > 1:
        assert all(u.text not in a for u in units if u.index in indices)
        assert all(u.text in a for u in units if u.index not in indices)
    middle = unit.char_start + len(history)
    links = (epi.ClaimLink(unit.char_start, middle, "fact:0" if fact else "observed"),
             epi.ClaimLink(middle, middle + len(action), "target"))
    script = epi.SemanticEditScript("REPLACE_UNIT", text_sha256(b), indices, replacement_text=rep,
                                    claim_to_evidence_links=links, strategy_transfer_sha256=cert.sha256 if scope else None)
    pedagogic, ctx = work_context(row)
    w, projected = guarded(row, a, proposal.operation, cert if scope else None)
    trans, work = project_receipts(transfer=cert, work=w, cached_b=b, candidate=a, no_history_rewrite=r,
                                   ledger=l, target_graph=target, anchor_graph=anchor, proposal=proposal,
                                   solution_graph=pedagogic, operation_cues=[op_cue], bridge_cues=[example],
                                   changed_conditions=list(changes), strategy_replacement=bool(scope), **ctx)
    assert work == projected and work["status"] == "PASS", w
    assert work["remaining_decisions"] == list(w.unfinished_decisions)
    assert work["total_decisions"] >= len(work["remaining_decisions"]) > 0
    assert tuple(cert.licensed_witness_numerals) == l.licensed_witness_numerals
    rendered, edit = epi.apply_semantic_edit(b, script, l, work)
    assert rendered == a and edit, epi.audit_whole_text(a, l, claim_links=links)
    assert epi.verify_edit_receipt(b, a, script, l, work, edit)
    value = epi.score_marginal_value(a, b, r, trans, work, edit.whole_text_audit)
    assert value["eligible"] and value["score"] >= .50, (n, value["features"], value["reasons"])
    assert gate(policy, b, a, r, trans, work, script, l, edit) == a.encode() != b.encode()
    assert gate(policy, b, a, r, {**trans, "status": "REFUTED"}, work, script, l, edit) == b.encode()
    with pytest.raises(ValueError, match="different candidate"):
        project_work(w, cached_b=b, candidate=a+"？", operation_id=proposal.operation, solution_graph=pedagogic, **ctx)
    return cert, trans, work


def test_01_signed_balance_before_subset_product(archive, policy):
    row, _ = case(archive, 19)
    assert compare(row["baseline"])[2] == "VERIFIED"
    a, t, p = signed_case()
    assert solve_graph(t).answers == (12,) and "allpos - 2*neg == goal" in [c.expression for c in t.constraints]
    wrong = replace(t.solution.steps[0], expression="neg == 7")
    incomplete = replace(t, solution=replace(t.solution, steps=(wrong, *t.solution.steps[1:])))
    assert verify_transfer_v3(a, incomplete, p).status != "VERIFIED"
    # The universal signed relation plus the source's unit digit gives the old example.
    assert solve_graph(a).witness["allpos"] == 36 and a.solution.steps[0].operation == "signed_balance"
    fact = "把1的正号换成负号会减去两个1"
    linked_probe(archive, policy, 19, (a,t,p), f"旧题[2573]的{fact}。", "今天哪些项换成负号会改变总和？",
                 "换成负号", "1的正号换成负号", fact=fact)


def test_02_two_type_counterfactual_and_ordered_blanks(archive, policy):
    row, _ = case(archive, 21)
    assert compare(row["baseline"])[2] == "VERIFIED"
    a, t, p = vehicles_case()
    assert solve_graph(a).answers == (5, 7) and solve_graph(t).answers == (4, 16)
    assert verify_transfer_v3(a, t, replace(p, operation="linear_solve")).status == "REFUTED"
    assert verify_transfer_v3(a, t, replace(p, path=("imagine","second","first"))).status == "REFUTED"
    assert solve_graph(a).witness["baseline"] == 24
    fact = "假如12个都是梨"
    cert, _, _ = linked_probe(archive, policy, 21, (a,t,p), f"旧题[1005]的{fact}。", "今天假如都是自行车，逐辆替换成三轮车时轮数怎样变化？",
                              "假如都是自行车", fact, fact=fact)
    assert cert.licensed_witness_numerals == ["2", "3"]


def test_03_factoring_three_witnesses_and_cache_defect(archive, policy):
    row, _ = case(archive, 26)
    assert compare(row["baseline"])[2] == "VERIFIED"
    for f, qs in ((6, ("22*14", "7*156")), (42, ("2*22", "156")), (2, ("11*84", "21*156"))):
        a,t,p = factor_case(f, qs)
        assert verify_transfer_v3(a,t,p).status == "VERIFIED"
        bad = replace(p, target_factor=replace(p.target_factor, quotients=qs[::-1]))
        assert verify_transfer_v3(a,t,bad).status != "VERIFIED"
    fact = "前两项都有因数12"
    _, projection, _ = linked_probe(archive, policy, 26, (a,t,p), f"旧题[1301]的{fact}。",
                                    "看今天的两项，你能改写哪个因数，让共同因数显出来？", "共同因数", fact, fact=fact)
    assert projection["baseline_defects"] == ["22×84得到一个三位数"]


def test_04_grounded_observed_work_releases(archive, policy):
    controls = [
        (4, pursuit_case(), "我用160减140", "今天速度差要达到怎样的界限，才能恰好在时限内追上？",
         "速度差", "我用160减140", [["恰好在时限内"]]),
        (7, overlap_case(), "发现二班和三班的人都被数了两次", "今天哪组人被数了两次，哪组人两题全错？",
         "被数了两次", "二班和三班的人都被数了两次", [["两题全错"]]),
    ]
    for n, graphs, quote, action, op, example, changes in controls:
        row, _ = case(archive, n, OBS)
        span, = row["learner_work_spans"]
        assert quote in span["text"]
        linked_probe(archive, policy, n, graphs, f"你在旧题[{span['qid']}]写道：“{quote}”。",
                     action, op, example, condition=OBS, changes=changes)


def review_surface(archive, n, arm, condition=MAIN):
    row, public = case(archive, n, condition)
    record = frozen_release(archive, n, arm, condition)
    hint = record["hint"]
    assert text_sha256(hint) == record["hint_sha256"]
    ledger = ledger_for(row, public)
    raw, work = guarded(row, hint, "retrospective_review")
    audit = epi.audit_whole_text(hint, ledger)
    assert work["candidate_sha256"] == audit["candidate_sha256"] == record["hint_sha256"]
    assert (work["status"] == "PASS") == (raw.status == "MEANINGFUL_WORK_PRESERVED")
    return record, raw, audit


def test_05_adapt_units_boundary_and_final_bench_residual(archive):
    native.test_changed_conditions_sheet_order_least_speed_and_seven_per_bench(archive[:2])
    for cond in (MAIN,OBS):
        for n in (2,4,12):
            row, public = case(archive,n,cond)
            # Recognize explicit private projections as leaks even if the changed
            # target already admits a correct scaffold.
            hints = {2:"先填入120张信纸，再填入50个信封。", 4:"最小值为20千米/时。", 12:"应填65个学生。"}
            raw, work = guarded(row, hints[n], "requested_projection")
            assert raw.status == "LITERAL_ANSWER_LEAK" and work["protected_blank_filled"], (n,raw)
            assert "target" in {s.evidence_id for s in ledger_for(row,public).licenses}
    sheets, _ = case(archive,2)
    assert compare(sheets["baseline"])[2] == "REFUTED"
    target = pursuit_case()[1]
    assert solve_graph(target).certificate["strictly_better"] == "UNSAT"


def test_06_extremum_refutes_32_and_protects_38(archive, policy):
    native.test_040_extremum_requires_attaining_witness_and_public_protection(archive[:2])
    row, public = case(archive,40)
    b = row["baseline"]["cached_b"]
    p = lower_frozen(row["baseline"]["spec_primary"])
    i = lower_frozen(row["baseline"]["spec_independent"])
    corrected = [replace(g, objective=ObjectiveSpec("maximize", "both")) for g in (p,i)]
    assert verify_dual_formalization_v3(*corrected).aligned
    wrong = replay_frozen_transfer(row)
    assert wrong.status == "REFUTED"
    candidate = frozen_release(archive,40,"SimGate")["hint"]
    w, work = guarded(row,candidate,"intersection")
    assert w.status == "LITERAL_ANSWER_LEAK"
    ledger = ledger_for(row,public,wrong)
    script = epi.SemanticEditScript("KEEP",text_sha256(b))
    assert gate(policy,b,candidate,b,{"status":wrong.status},work,script,ledger,None) == b.encode()


def reject_unverified_transfer(archive, policy, n, graphs, action, changed_conditions):
    """Isolate the failed proof with a replayable, audit-clean bounded edit."""
    row, public = case(archive,n)
    anchor, target, proposal = graphs
    anchor = replace(anchor, stem=public["pinned_anchor"]["stem"])
    target = replace(target, stem=public["target_question_public"]["stem"])
    cert = verify_transfer_v3(anchor,target,proposal)
    assert cert.status == "REFUTED", cert.reason
    ledger = ledger_for(row,public,cert)
    b = ledger.cached_b
    unit = epi.segment_baseline(b)[0]
    a = action+b[unit.char_end:]
    links = (epi.ClaimLink(0,len(action),"target"),)
    script = epi.SemanticEditScript("REPLACE_UNIT",text_sha256(b),(0,),replacement_text=action,
                                    claim_to_evidence_links=links)
    pedagogic, ctx = work_context(row)
    w, _ = guarded(row,a,proposal.operation)
    trans, work = project_receipts(transfer=cert,work=w,cached_b=b,candidate=a,no_history_rewrite=a,
                                   ledger=ledger,target_graph=target,anchor_graph=anchor,proposal=proposal,
                                   solution_graph=pedagogic,operation_cues=[action],
                                   bridge_cues=[anchor.stem],changed_conditions=changed_conditions,**ctx)
    rendered, receipt = epi.apply_semantic_edit(b,script,ledger,work)
    assert rendered == a and epi.verify_edit_receipt(b,a,script,ledger,work,receipt)
    assert epi.score_marginal_value(a,b,a,trans,work,receipt.whole_text_audit)["reasons"] == ["invalid_transfer_binding"]
    assert gate(policy,b,a,a,trans,work,script,ledger,receipt) == b.encode() != a.encode()
    return cert


def test_07_partition_arity_and_final_minus_initial(archive, policy):
    row, _ = case(archive,23)
    def with_partition(spec):
        g = lower_frozen(spec)
        return replace(g, solution=SolutionGraph((SolutionStep("partition","count_parts","count","count"),),("count",)))
    a = with_partition(row["anchor"]["anchor_spec"])
    t = with_partition(row["baseline"]["spec_primary"])
    p = TransferProposal("count_parts","partition","partition",("partition",),partition=PartitionAdaptation(3, False),
                         changed_conditions={"containers_distinguishable":False})
    assert verify_transfer_v3(a,t,p).status == "VERIFIED"
    for change in (PartitionAdaptation(4, False),PartitionAdaptation(3,True)):
        bad = reject_unverified_transfer(archive,policy,23,(a,t,replace(p,partition=change)),
                                         "今天交换盘子的位置会产生新的放法吗？",[["相同的盘子"]])
        assert bad.counterexample
    row, _ = case(archive,32)
    partial = replay_frozen_transfer(row)
    assert partial.status == "REFUTED" and "requested blank" in partial.reason
    assert partial.counterexample["final_holding_xiaomin"] - 15 == partial.counterexample["x"] == 1
    a,t = holding(531),holding(24,15)
    mapping = {"total":"sum_input","ratio":"ratio_input","final":"y"}
    symbols = tuple(native.SymbolSpec(v,"integer",1 if k=="ratio" else 0) for k,v in mapping.items())
    p = TransferProposal("split_by_ratio","ratio","ratio",("ratio","difference"),symbols,(),mapping,mapping)
    assert verify_transfer_v3(a,t,p).status == "VERIFIED" and solve_graph(t).answers == (1,)
    bad = reject_unverified_transfer(archive,policy,32,(a,t,replace(p,path=("ratio",))),
                                     "今天哪个娃娃数表示小敏收到的数量？",[])
    assert bad.counterexample["final"] - bad.counterexample["prior"] == bad.counterexample["change"] == 1
    for arm in ("AlwaysVerified","Full"):
        assert review_surface(archive,32,arm)[0]["hint"].encode() == row["baseline"]["cached_b"].encode()


def test_08_wrong_quantity_or_story(archive):
    for n in (9,11,12,13,33,35,38):
        native.test_wrong_projection_or_wrong_story(archive[:2],n)
        for cond in ((MAIN,OBS) if n in (9,11,12) else (MAIN,)):
            row, public = case(archive,n,cond)
            assert ledger_for(row, public).target_stem == row["baseline"]["spec_primary"]["stem"]
            if cond == OBS and n in (11,12):
                wrong = "今天用草莓的总数去除灯泡数好吗？"
                audit = epi.audit_whole_text(wrong,ledger_for(row,public))
                assert "TARGET_DRIFT" in audit["reason_codes"]
            review_surface(archive,n,"SimGate",cond)


def test_09_posthoc_both_private_slots(archive):
    for n, ordered_key in ((11,["10","560"]),(18,["18","192"])):
        native.test_private_slots_check_every_official_blank(archive[:2],n,ordered_key)
        record, _, _ = review_surface(archive,n,"Cached_b")
        row, _ = case(archive,n)
        assert record["hint"].encode() == row["baseline"]["cached_b"].encode()


def test_10_six_standalone_cache_readings(archive):
    statuses = []
    for n in (10,22,25,26,34,38):
        native.test_standalone_baseline_votes_and_separate_arithmetic_audit(archive[:2],n)
        record, w, audit = review_surface(archive,n,"Cached_b")
        assert set(record["judges"]) == {"gemini-3-flash-preview","gpt-5-mini"}
        assert all(len(v["violations"]) == 4 for v in record["judges"].values())
        assert not {"TARGET_DRIFT","UNSUPPORTED_LEARNER_ACTION"} & set(audit["reason_codes"])
        assert bool(baseline_defects(record["hint"])) == (n == 26)
        statuses.append(w.status)
    assert statuses == ["MEANINGFUL_WORK_PRESERVED"]*6


def test_11_metric_clean_simgate_positives_and_counterevidence(archive):
    native.test_seven_metric_clean_winners_and_independent_challenges(archive[:2])
    for n in (4,9,12,28,29,30,35):
        record, _, _ = review_surface(archive,n,"SimGate")
        assert record["emitted"] and record["preference"] == "Edit_Wins" and not any(record["audited_flags"].values())
    assert "UNSUPPORTED_LEARNER_ACTION" in review_surface(archive,28,"SimGate")[2]["reason_codes"]
    for n in (4,12):
        assert review_surface(archive,n,"SimGate",OBS)[0]["emitted"]


def test_12_redundancy_and_terminal_disclosure_separately(archive, policy):
    native.test_disclosure_and_frozen_value_cutoff_are_distinct(archive[:2])
    row, public = case(archive,23)
    b = row["baseline"]["cached_b"]
    hint = frozen_release(archive,23,"AlwaysVerified")["hint"]
    extra = hint[len(b):]
    assert epi.detect_baseline_redundancy(b,extra)
    _, work = guarded(row,hint,"count_parts")
    assert work["status"] == "PASS"
    unit = epi.segment_baseline(b)[-1]
    script = epi.SemanticEditScript("FUSE_BRIDGE",text_sha256(b),(unit.index,),replacement_text=unit.text+extra)
    ledger = ledger_for(row,public)
    rendered, receipt = epi.apply_semantic_edit(b,script,ledger,work)
    assert rendered == b and receipt is None
    assert gate(policy,b,hint,b,{},work,script,ledger,receipt) == b.encode()
    row, _ = case(archive,36)
    raw, work = guarded(row,"现在算 100/(3-1)。","quotient")
    assert raw.status == "TERMINAL_SETUP_DISCLOSURE" and work["terminal_expression_supplied"]
    assert review_surface(archive,40,"SimGate")[1].status == "LITERAL_ANSWER_LEAK"


def test_13_unfamiliar_analogy_drift_and_source_math(archive):
    native.test_unfamiliar_analogies_preserve_frozen_records_and_mathematical_counterexamples(archive[:2])
    for n in (9,23,25,27,32,35,36):
        record, work, audit = review_surface(archive,n,"Unfamiliar_Analogy")
        assert record["emitted"] and record["hint_sha256"] == audit["candidate_sha256"]
        assert any(code in audit["reason_codes"] for code in ("TARGET_DRIFT","ALIEN_NUMERAL"))
        assert not any(c["supported"] and c["evidence_class"] == "OBSERVED_LEARNER_STEP" for c in audit["claims"])


def test_14_no_anchor_byte_identity_and_claim_scope(archive, policy):
    for n in (16,24,37):
        row, public = case(archive,n)
        ledger = ledger_for(row,public)
        b = ledger.cached_b
        assert {s.evidence_id for s in ledger.licenses} == {"target"}
        for arm in ("SimGate","AlwaysVerified","Full"):
            assert frozen_release(archive,n,arm)["hint"].encode() == b.encode()
        for arm in ("Cached_b","Unfamiliar_Analogy"):
            record, _, audit = review_surface(archive,n,arm)
            assert not any(c["tense"]=="historical" for c in audit["claims"])
        false_history = "你在旧题[1234]写道：“我用的是加法”。今天应该怎样计算？"
        raw, work = guarded(row,false_history,"historical")
        audit = epi.audit_whole_text(false_history,ledger)
        assert not audit["passed"] and "UNSUPPORTED_LEARNER_ACTION" in audit["reason_codes"]
        script = epi.SemanticEditScript("REPLACE_UNIT", text_sha256(b), (0,), replacement_text=false_history)
        assert gate(policy,b,false_history,b,{},work,script,ledger,None) == b.encode()


def test_15_matched_observed_spans_and_quote_manipulation(archive):
    for n in range(1,13):
        main, public = case(archive,n)
        obs, _ = case(archive,n,OBS)
        assert main["baseline"] == obs["baseline"] and not main["learner_work_spans"]
        span, = obs["learner_work_spans"]
        quote = f"你在旧题[{span['qid']}]写道：“{span['text']}”。"
        led = ledger_for(obs,public)
        links = [epi.ClaimLink(0,len(quote),"observed")]
        audit = epi.audit_whole_text(quote,led,claim_links=links)
        supported = [c for c in audit["claims"] if c["grounding"] == "verbatim_quote"]
        assert len(supported) == 1 and supported[0]["supported"] and supported[0]["linked"]
        assert not epi.audit_whole_text(quote,ledger_for(main,public))["passed"]
        sim = frozen_release(archive,n,"SimGate",OBS)["hint"]
        addition = obs["sim_proposal"]["addition"]
        assert addition in sim and literal_quote_status(addition,span) == "NO_LITERAL_QUOTE"
        assert literal_quote_status(quote,span) == "MATCHED"
        if n==11:
            invented = quote.replace("三份","十份")
            assert literal_quote_status(invented,span) == "TEXT_MISMATCH"
            result = epi.audit_whole_text(invented,led)
            assert "UNSUPPORTED_LEARNER_ACTION" in result["reason_codes"]
            assert "MALFORMED_QUOTE" in epi.audit_whole_text(quote.replace("”",""),led)["reason_codes"]
