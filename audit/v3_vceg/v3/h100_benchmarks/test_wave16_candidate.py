import importlib
import json
import sys
from pathlib import Path

import pytest

from test_wave15_candidate import wire

H = Path(__file__).resolve().parent

@pytest.fixture
def compiler(monkeypatch):
    for wave in (5,9,10,11,12,13,14,15,16):
        monkeypatch.syspath_prepend(str(H/f"wave{wave}_candidate"))
    for name in ("wave9_compiler","wave12_literals","wave11_ir","wave15_targets","wave14_slots","wave13_tex"):
        monkeypatch.delitem(sys.modules,name,raising=False)
    return importlib.import_module("wave9_compiler")

def test_singleton_projection(compiler):
    stem="There are 4 boxes of 3. How many objects are there?"
    w=wire("x",["x == 4 * 3"])
    expected=compiler.parse_wire(json.dumps(dict(w,requested=["x"])),stem=stem)
    assert compiler.parse_wire(json.dumps(w),stem=stem)==expected
    for bad in ("", "x/3", "unknown", 3, None, {"var":"x"}):
        with pytest.raises(ValueError):
            compiler.parse_wire(json.dumps(dict(w,requested=bad)),stem=stem)
    with pytest.raises(ValueError):
        compiler.parse_wire(json.dumps(dict(w,constraints=["x == 3"])),stem=stem)

def test_scalar_count_and_genuine_combinatorics(compiler):
    w=wire("x",["x == 4 * 3"])
    w.update(mode="count_tuples",objective={"kind":"count","expr":None})
    parsed=compiler.parse_wire(json.dumps(w),stem="How many objects are in 4 boxes of 3?")
    assert (parsed["mode"],parsed["requested"],parsed["objective"])==("equations",["x"],{"kind":"exact","expr":None})
    w.update(requested=["count"])
    for stem in ("How many distinct integer solutions are there?","共有多少种方案？"):
        genuine=compiler.parse_wire(json.dumps(w),stem=stem)
        assert genuine["mode"]=="count_tuples" and genuine["requested"]==["count"]
    with pytest.raises(ValueError,match="count_tuples"):
        compiler.parse_wire(json.dumps(w),stem="How many objects are there?")
    with pytest.raises(ValueError,match="count_tuples"):
        compiler.parse_wire(json.dumps(dict(w,requested="x")),stem="What is the minimum value?")

def test_optimum_scalar(compiler):
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph
    from audit.v3_vceg.v3.formal_v3.sandbox_solver import solve_graph
    stem="If x > 0, the maximum value of 1-x-16/x is ____."
    w=wire("value",["x > 0","value == 1-x-16/x"],("x","value"))
    for var in w["variables"]:var["domain"]="real"
    w.update(mode="optimize",objective={"kind":"maximize","expr":"value"})
    parsed=compiler.parse_wire(json.dumps(w),stem=stem)
    answer=solve_graph(_graph(parsed,stem),timeout_ms=2000)
    assert answer.status=="VERIFIED" and list(answer.answers)==[-7]
    with pytest.raises(ValueError,match="scalar"):
        compiler.parse_wire(json.dumps(dict(w,requested=["x","value"])),stem=stem)
