"""Standalone exact-grading regressions. No data or model access."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from v4_multiturn import grading


@pytest.mark.parametrize("reply,gold", [
    (r"At first I had \boxed{3}. Correcting the sign gives \boxed{-3}.", -3),
    (r"\[ \boxed{\dfrac{-1}{\frac{4}{3}}} \].", "-0.75"),
    (r"Answer: \(\frac12\)", ".50"),
    (r"\boxed{\$1,024.50}", "2049/2"),
    (r"\boxed{12.5\%}", "1/8"),
    (r"\boxed{−1\frac{2}{3}}", "-5/3"),
    (r"\boxed{2.4\times10^{-2}}", "0.024"),
    (r"\boxed{x = \sqrt{144}}", 12),
    (r"\boxed{5\text{ dollars}}", 5),
    ("#### 0.125", "1/8"),
    ("0.1 + 0.2", "0.3"),
    ("-1 1/2", "-1.50"),
    ("Final answer is $24$.", 24),
])
def test_numeric_exact_without_symbolic_dependency(reply, gold, monkeypatch):
    monkeypatch.setattr(grading, "sp", None)
    grading.validate_gold(gold)
    assert grading.extract_answer(reply) is not None
    assert grading.math_grade(reply, gold)


@pytest.mark.parametrize("reply,gold", [
    ("0.3333333333333333", "1/3"),
    ("0.3000000001", "3/10"),
    (r"\boxed{5\%}", 5),
    (r"\boxed{12\text{ cm}}", r"12\text{ m}"),
    ("y=5", "x=5"),
    (r"\boxed{7} then \boxed{8}", 7),
    (r"\boxed{7} or 8", 7),
    (r"-\boxed{7}", 7),
    (r"\boxed{7}/8", 7),
])
def test_distinct(reply, gold):
    assert not grading.math_grade(reply, gold)


@pytest.mark.parametrize("reply", [
    "", "No clue, except the problem mentions 7.", "I have a guess:\n7", "####",
    r"\boxed{7} then \boxed{", r"\boxed{7}}", r"\boxed{1,00}", r"\boxed{7/0}",
    r"\boxed{7\pm1}", r"\boxed{\frac{7}{}}", "0^0", "7**99999", "2e99999999",
    "2 7", "7..", "nan", "1/0", "open('file')", "x.__class__", "[7]",
])
def test_no_guesses_and_no_code(reply):
    assert grading.extract_answer(reply) is None
    assert not grading.math_grade(reply, 7)
    with pytest.raises(ValueError):
        grading.validate_gold(reply)


def test_symbolic():
    pytest.importorskip("sympy")
    assert grading.math_grade(r"\boxed{x^2-1}", "(x-1)(x+1)")
    assert grading.math_grade(r"\boxed{2\pi}", "pi+pi")
    assert grading.math_grade(r"\boxed{\sqrt{8}}", "2sqrt(2)")
    assert grading.math_grade(r"\boxed{2x+3}", "x+x+3")
    assert not grading.math_grade(r"\boxed{\sqrt{x^2}}", "x")
    assert not grading.math_grade("x+y", "2x")


@pytest.mark.parametrize("reply", [
    r"\boxed{22}.", r"$\boxed{22}$.", r"\boxed{22} \text{ cm}.", r"\boxed{22}$ units.",
    r"\boxed{22} units", r"\boxed{22}\,\mathrm{kg}", r"\[\boxed{22}\text{ meters}\].",
    r"\(\boxed{22}\) dollars.", r"$$\boxed{22}$$.", r"Answer: \boxed{22\text{ cm}}.",
    r"**\boxed{22}**", r"\[\boxed{22}.\]", r"$\boxed{22}.$",
    r"Thus, $\boxed{22}$!", r"\boxed{22}cm.", r"\boxed{22} hours,", r"\fbox{22}\,cm.",
    "1 + 4 + 10 + 7 = 22\n\n\\boxed{22}", "$x = 22$\n\n$\\boxed{22}$",
    "Therefore:\n|PF1| = 22\n\n\\boxed{22}.",
])
def test_complete_box_and_units(reply):
    assert grading.extract_answer(reply) == "22"
    assert grading.math_grade(reply, "22")


@pytest.mark.parametrize("reply", [
    r"2 + \boxed{3}", r"2 + $\boxed{3}$", r"\boxed{3} + 2", r"\boxed{3} - 2",
    r"\boxed{3}x", r"\boxed{3}$ + 2", r"\boxed{3} \text{ cm} + 2.", r"\boxed{3} units or 4",
    r"\boxed{3}^2", r"\boxed{3}\cdot 4", r"\boxed{3}*", r"\boxed{3}.5", r"\boxed{3}, 4",
    r"2\boxed{3}", r"x\boxed{3}", r"2 * \boxed{3}", r"2 \div \boxed{3}", r"\sqrt\boxed{3}",
    r"2\cdot\,\boxed{3}", r"\frac{\boxed{3}}{2}", r"\boxed{3}\text{ x+4}", r"\boxed{3} cm/m",
    r"\boxed{3} \text{kg}\text{cm}", r"\boxed{3} \pm 1", r"\boxed{3} = 3", r"\boxed{3}%"
])
def test_partial_box_and_ambiguous_suffix(reply):
    assert grading.extract_answer(reply) is None
    assert not grading.math_grade(reply, 3)


def test_outer_unit_retained_for_grading():
    assert not grading.math_grade(r"\boxed{22} \text{ cm}.", r"22\text{ m}")
    assert grading.math_grade(r"\boxed{22}$ cm.", r"22\text{ cm}")
