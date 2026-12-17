"""Offline adversarial and conformance checks for the independent interpreter."""
from fractions import Fraction
import json

import pytest

from . import open_python_wire as wire

NAMES = ("p0", "p1", "p2")
VALUES = dict(p0=Fraction(5), p1=Fraction(3), p2=Fraction(7))
GOOD = """def solve(p0,p1,p2):
    subtotal = p0 / p1
    left = p2 - subtotal
    return {"target":left, "steps":[
        {"id":"part","label":"each","value":subtotal,"inputs":["p0","p1"],"is_terminal":False},
        {"id":"rest","label":"balance","value":left,"inputs":["p2","part"],"is_terminal":True}]}
"""


def _program(source=GOOD):
    return wire.v3_compile_python(source, NAMES)


def test_public_prompt_has_only_occurrence_data_and_example_is_valid():
    rows = [dict(id=name, text=t, value=v, span=[i, i+1], answer="SECRET", draft="DRAFT",
                 teacher="TEACHER", student="STUDENT", specification="PEER")
            for i, (name, t, v) in enumerate(zip(NAMES, ["5%", "half", "7"], ["5", "1/2", "7"]))]
    prompt = wire.v3_python_prompt("5% of half of $7", rows)
    assert not any(s in prompt for s in ("SECRET", "DRAFT", "TEACHER", "STUDENT", "PEER"))
    packet = json.loads(prompt.split("Public data:\n")[1])
    assert packet["parameters"][0] == dict(id="p0", text="5%", value="5", span=[0, 1])
    assert packet["parameters"][1]["text"] == "half"
    assert "divide by 100" in prompt
    example = prompt.split("different problem:\n")[1].split("Public data:")[0]
    assert _program(example).run(VALUES)["target"] == -8


@pytest.mark.parametrize("source", [
    GOOD, "```python\n" + GOOD + "```",
    GOOD.replace('return {"target":left, "steps":[', "steps = [")
        .replace('}]}', '} ]\n    return {"target":Fraction(left),"steps":steps}'),
])
def test_exact_nonterminal_trace_replay_and_intervention(source):
    program = _program(source)
    trace = program.run(VALUES)
    assert trace == dict(target=Fraction(16, 3), steps=[
        dict(id="part", label="each", value=Fraction(5, 3), inputs=["p0", "p1"], is_terminal=False),
        dict(id="rest", label="balance", value=Fraction(16, 3), inputs=["p2", "part"], is_terminal=True)])
    assert program.expressions == {"part": "p0 / p1", "rest": "p2 - part"}
    assert program.probe(VALUES, "part", Fraction(2)) == 5
    with pytest.raises(ValueError, match="proper ancestor"):
        program.probe(VALUES, "rest", Fraction(3))
    trace["steps"][0]["value"] = 0
    program.expressions["part"] = "False"
    assert program.run(VALUES)["target"] == Fraction(16, 3)
    assert program.expressions["part"] == "p0 / p1"


@pytest.mark.parametrize(("expr", "expected"), [
    ("Fraction(p0,p1)", Fraction(5, 3)), ("p0 // p1", 1), ("p0 % p1", 2),
    ("p0 ** (p1-2)", 5), ("p0 ** -2 + p1", Fraction(76, 25)),
    ("abs(-p0) + int(p0 / p1)", 6), ("min([p0,p1]) + max(p1,p0)", 8),
    ("Fraction(p0,p1).numerator + (p0/p1).denominator", 8),
    ("sum([p0,p1]) / len([p0,p1])", 4), ("sum(range(7)) + p0 - p1", 23),
    ("p0 - p1 if p0 >= p1 else p1 - p0", 2),
    ("p0 * p1 / 100", Fraction(3, 20)),
])
def test_bounded_exact_operations(expr, expected):
    subtotal = _program(GOOD.replace("p0 / p1", expr)).run(VALUES)["steps"][0]["value"]
    assert type(subtotal) is Fraction and subtotal == expected


@pytest.mark.parametrize("payload", [
    "import os", "from os import system", "class X: pass", "async def evil(): pass",
    "yield p2", "yield from []", "global x", "nonlocal x", "del p2",
    "try:\n        pass\n    finally:\n        pass", "with x: pass", "raise Error",
    "while True: pass", "for i in range(2): pass", "assert True", "print(1)",
    "def solve(): return 0", "subtotal += p0", "x,y = p0,p1",
    "subtotal = p0 + p1", "if p0: pass",
])
def test_no_statements_except_checked_assignments_and_one_return(payload):
    with pytest.raises(ValueError):
        _program(GOOD.replace("    subtotal =", f"    {payload}\n    subtotal ="))


@pytest.mark.parametrize("payload", [
    "__import__('os').system('x')", "getattr(p0,'numerator') + p1",
    "setattr(p0,'test',p1)", "eval('1')", "exec('1')", "open('x')",
    "(lambda: 1)()", "p0.__class__.__base__.__subclasses__()", "p0.numerator.real",
    "Fraction.__new__(Fraction,p0,p1)", "p0.__dict__", "p0.numerator.__class__",
    "p0.as_integer_ratio()", "p0[0]", "().__class__", "(p0 := p1)", "locals()",
    "sum(n for n in range(10))", "len([n for n in range(10)])", "sum(range(p0))",
    "sum(range(1000)) + p0 / p1", "min(*[p0,p1])", "Fraction(p0, denominator=p1)",
    "p0 or p1", "p0 << p1", "p0 / 0.5", "p0 * 85", 'p0 + Fraction("1/3")',
    "p0 < p1", "False", "None", "f'{p0}'", "p0 + p1 if p0 > p1 else open('x')",
])
def test_reject_escapes_and_unapproved_expressions_before_execution(payload):
    with pytest.raises(ValueError):
        _program(GOOD.replace("p0 / p1", payload))


@pytest.mark.parametrize("mutation", [
    "@staticmethod\n" + GOOD, GOOD.replace("p2):", "p2=1):"),
    GOOD.replace("p2):", "p2: int):"), GOOD.replace("p2):", "p2)->int:"),
    GOOD.replace("p2):", "p2,*extra):"), GOOD.replace("p2):", "p2,**kwargs):"),
    GOOD.replace("p2):", "p2,/,):"), GOOD.replace("def solve", "async def solve"),
    GOOD.replace("def solve", "def __solve__"), GOOD.replace("subtotal", "__part"),
    GOOD.replace("subtotal", "open"), GOOD + "open('x')", "import sys\n" + GOOD,
    GOOD + "\n" + GOOD, " " * 6400 + GOOD, GOOD.replace("p0 / p1", "+" * 600 + "p0/p1"),
])
def test_invalid_signature_namespace_and_module(mutation):
    with pytest.raises(ValueError):
        _program(mutation)


@pytest.mark.parametrize("mutation", [
    GOOD.replace('"target":left', '"target":subtotal'),
    GOOD.replace('"target":left', '"target":left,"target":subtotal'),
    GOOD.replace('"value":left', '"value":p2'), GOOD.replace('True', 'False'),
    GOOD.replace('False', '0'), GOOD.replace('"id":"rest"', '"id":"part"'),
    GOOD.replace('"id":"rest"', '"id":"p0"'), GOOD.replace('"id":"rest"', '"id":"__x"'),
    GOOD.replace('["p2","part"]', '["p2"]'), GOOD.replace('["p0","p1"]', '["p2","p1"]'),
    GOOD.replace('p2 - subtotal', 'p2 - 1').replace('["p2","part"]', '["p2"]'),
    GOOD.replace('p0 / p1', '1 + 2').replace('["p0","p1"]', '[]'),
    GOOD.replace('p0 / p1', 'left + p1'), GOOD.replace('"label":"each"', '"label":eval("1")'),
])
def test_forged_trace_or_unused_computation(mutation):
    with pytest.raises(ValueError):
        _program(mutation)


@pytest.mark.parametrize("expr", [
    "p0 / (p1 - p1)", "Fraction(p0,p1-p1)", "p0 % (p1-p1)", "p0 // (p1-p1)",
    "p0 ** (p1 + 10)", "p0 ** (1 / p1)", "((p0 + p1) ** 7) ** 7 ** 7",
    "((p0 + p1) ** 7) ** 7 ** 2", "((p0 + p1) ** 7) ** 7 ** 1 * p0 ** 7 ** 2",
    "(((p0+p1)**7)**7)**7", "p0 if p0 > 0 else p1",
])
def test_undefined_or_oversized_math_and_inactive_edge(expr):
    with pytest.raises(ValueError):
        _program(GOOD.replace("p0 / p1", expr)).run(VALUES)


def test_bad_values_and_budget_limits(monkeypatch):
    program = _program()
    for values in [dict(VALUES, p0=True), dict(VALUES, p0=5.0), dict(VALUES, p0=1 << 300),
                   dict(VALUES, p3=7), dict(p0=1,p1=2)]:
        with pytest.raises(ValueError):
            program.run(values)
    # Five legal small aggregates exceed the global per-execution step bound.
    expr = "p0 / p1" + " + sum(range(60))" * 5
    with pytest.raises(ValueError, match="budget exhausted"):
        _program(GOOD.replace("p0 / p1", expr)).run(VALUES)
    # Simulate the clock crossing the 40ms deadline between node evaluations.
    ticks = iter([0, 1, 40_000_000])
    monkeypatch.setattr(wire, "monotonic_ns", lambda: next(ticks))
    with pytest.raises(ValueError, match="budget exhausted"):
        program.run(VALUES)
