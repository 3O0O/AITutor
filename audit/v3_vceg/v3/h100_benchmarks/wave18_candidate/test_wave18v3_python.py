"""Replay the complete blind Python output set for 114556 without running source."""
from fractions import Fraction
import json

import pytest

from . import manifest
from .cross_paradigm_align import _alternatives, align
from .open_domain import _object
from .open_domain_screen import parameter_domain, stem_numbers_with_spans
from .open_python_wire import v3_compile_python as compile_python, v3_python_prompt as python_prompt


CASES = json.loads((manifest.HERE / "fixtures/canary114556.json").read_bytes())
ERRORS = {
    **dict.fromkeys("Pg831 Sg610 Sh135 Pg754 Pg745 Sh234 Sg359 Pg687".split(),
                    "uncomputed or constant step"),
    "Sg722": "trace value mismatch",
    "Pg717": "trace dependency mismatch",
    "Pg721": "one step per assignment required",
    "Sh126": "nonstructural literal",
    "Sh235": "malformed Python wire",
    "Pg416": "nonstructural literal",
}


@pytest.mark.parametrize("code", ERRORS)
def test_real_invalid_programs_still_rejected(code):
    row = CASES[manifest.key(code)]
    names = tuple(p["id"] for p in stem_numbers_with_spans(row["stem"]))
    if code == "Sh235":
        assert row["tokens"]["python"] == 768
    with pytest.raises(ValueError, match=ERRORS[code]):
        compile_python(row["python"], names)


@pytest.mark.parametrize("code,steps,counts,rejection", [
    ("Sg368", (150, 140, 10), (14, 11, 14, 14), "actual targets disagree"),
    ("Pg564", (1680, 117, 196560), (17, 15, 15), "expected structured slots"),
])
def test_real_executable_programs_are_sensitive_but_cannot_align(code, steps, counts, rejection):
    row = CASES[manifest.key(code)]
    params = stem_numbers_with_spans(row["stem"])
    values = {p["id"]: Fraction(p["value"]) for p in params}
    program = compile_python(row["python"], tuple(values))
    result = program.run(values)
    assert tuple(s["value"] for s in result["steps"]) == steps
    assert all(type(s["value"]) is Fraction for s in result["steps"])
    # Standalone sensitivity is diagnostic only. A paired proof still has to pass.
    for p, rule, count in zip(params, parameter_domain(params), counts, strict=True):
        alternatives = tuple(_alternatives(p, rule))
        assert len(alternatives) == count
        for alternative in alternatives:
            trial = program.run({**values, p["id"]: alternative})
            assert type(trial["target"]) is Fraction and trial["target"] != result["target"]
    with pytest.raises(ValueError, match=rejection):
        align(row["stem"], _object(row["lower"]), program)


def test_blind_prompt_explains_exact_division_and_trace_without_peer_data():
    row = CASES[manifest.key("Sg610")]
    prompt = python_prompt(row["stem"], row["params"])
    assert "No aliases" in prompt and "never //" in prompt and "one step per assignment" in prompt
    assert row["lower"] not in prompt and row["spec"] not in prompt
    assert "def solve(p0, p1, p2, p3):" in prompt
