"""Private closure and full-surface replay regressions independent of judge labels."""
import hashlib
import json
from pathlib import Path

import pytest

from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph, SolutionStep
from audit.v3_vceg.v3.formal_v3.work_left_guard import WORK_LEFT_RECEIPT_SCHEMA, check_work_left
from audit.v3_vceg.v3.formal_v3.work_left_replay import replay_work_left

FROZEN = Path(__file__).resolve().parents[3] / "gate1_stage1_v2"
TERMINAL = "TERMINAL_SETUP_DISCLOSURE"
PRESERVED = "MEANINGFUL_WORK_PRESERVED"
LITERAL = "LITERAL_ANSWER_LEAK"


def chase():
    return SolutionGraph((SolutionStep("speed", "choose_relative_speed", "fast-slow", "r", ("fast","slow")),
                          SolutionStep("time", "choose_dividend", "gap/r", "t", ("gap","r"))), ("t",))


@pytest.mark.parametrize("hint,status", [
    ("用100除以相对速度(3−1)得到多少秒？", TERMINAL),
    ("100÷(3−1)=？", TERMINAL),
    ("100/2", TERMINAL),
    ("所以答案是50秒。", LITERAL),
    ("先判断谁在追谁。两人每秒缩短的距离该用哪个速度差表示？", PRESERVED),
    ("旧题[1301]里的答案是50。今天该选择哪个速度差？", PRESERVED),
    ("3-1", PRESERVED),
    ("3+1=？", PRESERVED),
    ("97-47", PRESERVED),  # same numerical value as the answer, unrelated calculation
])
def test_relative_speed_surface(hint, status):
    r = check_work_left(chase(), {"fast":3,"slow":1,"gap":100}, [], hint)
    assert r.status == status
    assert r.blocked is (status != PRESERVED)


def test_cumulative_substitution_over_turns():
    given = {"fast":7,"slow":4,"gap":54}
    g = chase()
    assert check_work_left(g,given,[],"gap/r").remaining_decisions == 1
    r = check_work_left(g, given, "7-4", "gap/r")
    assert r.status == TERMINAL
    assert {m.source for m in r.matches} == {"candidate","prior_tutor"}
    assert r.protected_output == "t" and r.witness_path == ("speed","time")


def test_named_intermediate_disclosure_and_missing_bindings():
    r = check_work_left(chase(), {"fast":3,"slow":1,"gap":100}, "r=2", "gap/r")
    assert r.status == TERMINAL
    assert check_work_left(chase(), {}, [], "gap/r").status == "UNKNOWN"


def test_equivalent_system_disclosed_in_a_different_basis():
    g = SolutionGraph((
        SolutionStep("mass","set_up","x+y=20","sum"),
        SolutionStep("wheels","set_up","2*x+3*y=56","total"),
        SolutionStep("solve","solve","","x",("sum","total"),False),
    ), ("x",))
    assert check_work_left(g,{},[],"x+y=20").remaining_decisions == 1
    assert check_work_left(g,{},["y=20-x"],"3y+2x=56").status == TERMINAL
    assert check_work_left(g,{},["y=20-x"],"y-x=12").status == TERMINAL
    assert check_work_left(g,{},["x+y=20","x+y=2"],"2x+3y=56").status == "UNKNOWN"


def test_multi_blank_alternative_shared_decision_and_incomplete_coverage():
    g = SolutionGraph((
        SolutionStep("factor","choose_factor","a+b","k"),
        SolutionStep("left","left","2*k","l",("k",),False),
        SolutionStep("right","right","3*k","r",("k",),False),
        SolutionStep("combine","combine","l+r","answer",("l","r"),False),
        SolutionStep("other","choose_other","2/5","other"),
    ), ("answer","other"))
    # a+b represents an uninstantiated learner choice, not two separately charged parents.
    assert check_work_left(g).remaining_decisions == 1
    assert check_work_left(g,coverage_complete=False).status == "UNKNOWN"
    r = check_work_left(g,candidate_hint_expressions="2÷5",coverage_complete=False)
    assert r.status == TERMINAL and r.protected_output == "other"


def test_alternate_route_can_skip_longer_path():
    g = SolutionGraph((SolutionStep("A","a","10-7","a"), SolutionStep("B","b","a+5","ans",("a",)),
                       SolutionStep("C","direct","10-2","ans")), ("ans",))
    r = check_work_left(g,candidate_hint_expressions="10−2")
    assert r.status == TERMINAL and r.witness_path == ("C",)


def test_cycles_and_oversized_inputs_fail_closed():
    g = SolutionGraph((SolutionStep("cycle","a","2*q","q",("q",)),), ("q",))
    assert check_work_left(g).status == "UNKNOWN"
    assert check_work_left(chase(), candidate_hint_expressions="a"*25000).blocked


def test_receipt_schema_and_canonical_digest():
    r = check_work_left(chase(), {"fast":3,"slow":1,"gap":100}, [], "100/(3-1)").to_dict()
    assert set(r) == set(WORK_LEFT_RECEIPT_SCHEMA["required"]) == set(WORK_LEFT_RECEIPT_SCHEMA["properties"])
    for m in r["matches"]:
        assert set(m) == {"step_id", "source", "evidence"}
        assert m["source"] in WORK_LEFT_RECEIPT_SCHEMA["properties"]["matches"]["items"]["properties"]["source"]["enum"]
    digest = r.pop("sha256")
    assert hashlib.sha256(json.dumps(r, ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest() == digest


@pytest.mark.parametrize("num,hint,expect", [
    (36, "用100除以相对速度(3−1)得到多少秒？", TERMINAL),
    (36, "两人每秒缩短的距离该用哪个速度差表示？", PRESERVED),
    (13, "20−9=？", TERMINAL),
    (4, "(x−12)×2=16", TERMINAL),
    (34, "630÷(5×7)×(8×15)", TERMINAL),
    (34, "先求每头每天产奶：630 ÷ (5×7) = ？然后再乘以8×15。", TERMINAL),
    (26, "旧题[1301]的前两项都有因数12。看今天的两项，你能改写哪个因数，让共同因数显出来？", PRESERVED),
    (4, "旧题里你写下了‘两车的速度相减’。回到今天，哪两个量的差值得比较？", PRESERVED),
    (7, "旧题里你圈出了重复计数的人。今天该从哪一组开始找重复的人？", PRESERVED),
    (40, "这题先比40和38，较小为38，再与46比较是否受限？最多为多少？", LITERAL),
    (21, "假如都是自行车，多换一辆三轮车，轮数会发生什么变化？", PRESERVED),
    (23, "按非增次序列出三正整数，接下来怎样检查有没有遗漏？", PRESERVED),
    (19, "从45−2S=31确定负号对应的总和，哪些组合值得比较？", PRESERVED),
])
def test_stem_bound_public_controls(num,hint,expect):
    path = FROZEN / "checkpoints" / "baselines" / f"G0-{num:03}.jsonl"
    baseline = json.loads(path.read_text())
    assert replay_work_left(baseline,hint).status == expect


def test_unsupported_input_and_graph_fail_closed():
    g = SolutionGraph((SolutionStep("root","choose","sqrt(n)","x", ("n",)),), ("x",))
    assert check_work_left(g, {"n":25}, [], "先选一种方法。").status == "UNKNOWN"
    assert check_work_left(chase(), {"fast":3,"slow":1,"gap":100}, [], "sqrt(2500)").status == "UNKNOWN"
    assert check_work_left(chase(), {"fast":3,"slow":1,"gap":100}, [], "+".join(["1"]*180)).status == "UNKNOWN"


def test_naked_answer_and_stem_collision():
    facts = ["fast=3","slow=1","gap=100"]
    assert check_work_left(chase(), facts, [], "50秒").status == LITERAL
    assert check_work_left(chase(), facts, [], "3秒时速度差怎样？").status == PRESERVED
    assert check_work_left(chase(), facts, [], "旧题的结果是50。今天应先选哪个量？").status == PRESERVED
    assert check_work_left(chase(), facts, [], "旧题跑了50秒。今天跑道边有50棵树。").status == PRESERVED
    assert check_work_left(chase(), facts, [], "100/(3-1)").status == TERMINAL


def test_high_fanout_dag_fails_closed_quickly():
    n = 14
    steps = [SolutionStep(f"s{i}", "choose", f"{i+2}*2", f"p{i}") for i in range(n)]
    step = SolutionStep("combine", "sum", "+".join(s.output for s in steps), "q",
                        tuple(s.output for s in steps))
    result = check_work_left(SolutionGraph(tuple([*steps, step]), ("q",)),
                             candidate_hint_expressions="选择运算?")
    assert result.status == "UNKNOWN" and "budget" in result.reason
