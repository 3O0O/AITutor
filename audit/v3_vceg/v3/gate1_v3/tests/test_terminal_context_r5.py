from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph, SolutionStep
from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import _verbal_terminal


def test_named_and_unique_divisor_in_target_prose():
    first = SolutionStep("diff","compare","fast-slow","closing")
    last = SolutionStep("time","divide","distance/closing","t",("closing",),cues=("用30除以速度差",))
    def context(steps):
        return dict(public_facts=dict(distance="30",fast="8",slow="5"),protected_answers={"t":"10"},
                    solution_graph=SolutionGraph(tuple(steps),("t",)).to_dict(),
                    coverage_complete=True,source="fixture")
    stem = "路程是30米，甲的速度是8米/秒，乙的速度是5米/秒。"
    prefix = "先用甲的速度减去乙的速度。"
    assert _verbal_terminal(prefix+"写出用30去除以哪个带单位的速度差。",context([first,last]),stem)
    question = prefix+"决定把30除以哪个数。"
    assert _verbal_terminal(question, context([first,last]), stem, check_unique_dividend=True)
    for prompt in ("把30（起初距离的米数）作为被除数，写出你要除的那个数。",
                   "把30用作被除数，除数应该选哪个量？"):
        assert _verbal_terminal(prefix+prompt, context([first,last]), stem, check_unique_dividend=True)
    other = SolutionStep("combined","add","fast+slow","combined_rate")
    assert not _verbal_terminal(question, context([first,other,last]), stem, check_unique_dividend=True)
    assert not _verbal_terminal("哪些量能帮助你比较速度？",context([first,last]),stem,check_unique_dividend=True)
