"""Conjunctive verbal setup proofs on released bytes and renamed public quantities."""
import json
from pathlib import Path

import pytest

from audit.v3_vceg.v3.epistemic_v3 import EvidenceLedger, audit_whole_text
from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph, SolutionStep
from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import check_candidate_work, release_record


@pytest.fixture(scope="module")
def archive():
    directory = Path(__file__).resolve().parents[2] / "gate1_v3/smoke_v3_r5"
    row = json.loads((directory / "checkpoints/outcome_only/G0-036.json").read_bytes())
    ledger = EvidenceLedger.from_dict(row["releases"]["VCEG_v3_AlwaysVerified"]["ledger"])
    return directory, row["releases"], dict(row["work_context"], public_stem=ledger.target_stem), ledger


@pytest.mark.parametrize("arm", ["NoHistory_Rewrite", "Unfamiliar_Analogy", "Normalized_v2", "AlwaysVerified"])
def test_exact_archived_terminal_setups_are_blocked_on_each_bound_path(archive, arm):
    folder, releases, context, ledger = archive
    hint = releases["VCEG_v3_" + arm]["hint"]
    assert f"| {arm} | {hint} |" in (folder / "R5_CONTROL_REVIEW.md").read_text()
    for path in (context, *context["additional_paths"]):
        result = check_work_left(SolutionGraph.from_dict(path["solution_graph"]), path["public_facts"], (), hint,
                                 public_stem=ledger.target_stem, protected_answers=path["protected_answers"])
        assert result.status == "TERMINAL_SETUP_DISCLOSURE"
        assert result.remaining_decisions == 0
        assert {m.step_id for m in result.matches} == set(result.witness_path)
        assert all(m.source == "candidate" for m in result.matches)
    assert "TERMINAL_SETUP_DISCLOSURE" in audit_whole_text(hint, ledger, work_context=context)["reason_codes"]
    assert release_record(hint, "edit", "audit", ledger, context)["work_left"]["status"] == "TERMINAL_SETUP_DISCLOSURE"


def test_archived_cache_leaves_numerator_selection_open_and_frozen_comparator_does_not(archive):
    _, releases, context, ledger = archive
    base = releases["VCEG_v3_Cached_b"]["hint"]
    assert check_candidate_work(base, context).status == "MEANINGFUL_WORK_PRESERVED"
    assert audit_whole_text(base, ledger, work_context=context)["passed"]
    frozen_sim = releases["VCEG_v3_SimGate"]["hint"]
    assert check_candidate_work(frozen_sim, context).status == "TERMINAL_SETUP_DISCLOSURE"


@pytest.mark.parametrize("analogy", ["", "比如水箱每分钟进6升出2升时净增的升数是6−2=4。"])
def test_fresh_terminal_setups_bind_demonstrative_to_public_quantity(archive, analogy):
    _, _, context, ledger = archive
    hint = ("先算两人之间的相对速度：用小米速度减去小花速度是多少米/秒？" + analogy
            + "把起始相距的那段距离当作被除数，除以你算出的相对速度来求所用的时间。")
    result = check_candidate_work(hint, context)
    assert result.status == "TERMINAL_SETUP_DISCLOSURE"
    assert result.remaining_decisions == 0
    assert any("起始相距的那段距离" in match.evidence for match in result.matches)
    assert "TERMINAL_SETUP_DISCLOSURE" in audit_whole_text(hint, ledger, work_context=context)["reason_codes"]


@pytest.mark.parametrize(("phrase", "expected"), [
    ("相距的那个量", "TERMINAL_SETUP_DISCLOSURE"),
    ("起始相距的这一段距离", "TERMINAL_SETUP_DISCLOSURE"),
    ("起始相距的哪一段距离", "MEANINGFUL_WORK_PRESERVED"),
    ("起始相距的哪项距离", "MEANINGFUL_WORK_PRESERVED"),
    ("那个量", "MEANINGFUL_WORK_PRESERVED"),
])
def test_only_definite_public_quantity_closes_the_dividend(archive, phrase, expected):
    _, _, context, _ = archive
    hint = f"先用小米速度减去小花速度。把{phrase}当作被除数，除以你算出的相对速度。"
    assert check_candidate_work(hint, context).status == expected


def test_named_difference_and_explicit_operand_roles_in_another_domain():
    stem = "木板长42厘米，长条的宽度是11厘米，短条的宽度是5厘米。"
    graph = SolutionGraph((SolutionStep("width", "subtract", "a-b", "gap", ("a","b")),
                           SolutionStep("pieces", "divide", "l/gap", "count", ("l","gap"), cues=("用42除以宽度差",))),
                          ("count",))
    facts = {"a":11, "b":5, "l":42}
    def check(text):
        return check_work_left(graph, facts, (), text, public_stem=stem, protected_answers={"count":7}).status
    prefix = "用长条宽度减去短条宽度。"
    assert check(prefix+"以42（厘米）作为被除数，把宽度差作为除数。") == "TERMINAL_SETUP_DISCLOSURE"
    assert check("用长条的那项宽度减去短条的这项宽度，再把42厘米除以宽度差。") == "TERMINAL_SETUP_DISCLOSURE"
    assert check("用长条的哪项宽度减去短条的这项宽度，再把42厘米除以宽度差。") == "MEANINGFUL_WORK_PRESERVED"
    assert check(prefix+"应把哪个数作为被除数，再除以宽度差？") == "MEANINGFUL_WORK_PRESERVED"
    assert check("用短条宽度减去长条宽度，再把42厘米除以宽度差。") == "MEANINGFUL_WORK_PRESERVED"
    assert check("比如，先用甲速度减去乙速度。现在把42厘米除以宽度差。") == "MEANINGFUL_WORK_PRESERVED"
    assert check("例如，用长条宽度减去短条宽度。再把42厘米除以宽度差。") == "TERMINAL_SETUP_DISCLOSURE"
    split = check_work_left(graph, facts, [prefix], ["把42厘米除以宽度差。"],
                            public_stem=stem, protected_answers={"count":7})
    assert split.status == "TERMINAL_SETUP_DISCLOSURE"
    assert {(m.step_id,m.source) for m in split.matches} == {("width","prior_tutor"), ("pieces","candidate")}
