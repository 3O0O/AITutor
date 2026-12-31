"""Original v4 grading suite (unchanged cases), followed by V7 checks."""
import pytest
import grading_v7 as grading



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


@pytest.mark.parametrize("text,gold", [
    (r"\boxed{\text{75}}", 75),
    (r"\boxed{\text{\$540}}", 540),
    (r"\boxed{\text{72}} employees.", 72),
    (r"\boxed{\(\frac{3}{4}\times 100 = 75\)}", 75),
    (r"\boxed{81 / 3 = 27}", 27),
    (r"$540", 540),
    (r"\$540", 540),
    (r"Mark's budget should be $540.", 540),
    (r"Therefore, the final amount is \$1,045.50.", "2091/2"),
    (r"Therefore, Mark should budget $\boxed{\$540}$ for the weekend camping trip.", 540),
    (r"So, there are \boxed{60} possible four-letter words in the Martian language.", 60),
    (r"There are \boxed{8} integers $a$ between $-8$ and $-1$ inclusive.", 8),
    (r"Therefore, $\boxed{75}$ employees should be kept in the third department.", 75),
    (r"\boxed{30}\text{ people}.", 30),
    (r"So, the company had $\boxed{30}$ people attend the retreat.", 30),
    ("$k = \\boxed{-2}$.\n\n(Note: The final answer is given in LaTeX format as requested.)", -2),
    ("Earlier I found 9. The only solution in this range is n = 30.", 30),
    ("Earlier I found 9. The total = 30.", 30),
    ("Earlier I found 9. The total is 30.", 30),
    ("Earlier I found 9.\n = 30.", 30),
    ("Earlier I found 9. Therefore, x = 30.", "x=30"),
    ("Hence, 20 + 10 = 30.", 30),
    ("So, the result is 0.125.", "1/8"),
])
def test_v7_complete_conclusions(text, gold, monkeypatch):
    monkeypatch.setattr(grading, "sp", None)
    assert grading.math_grade(text, gold)
    row = grading.grade_draw(text, gold, "stop")
    assert row["correct"] and not row["needs_blind_audit"]
    assert row["extracted"] == grading.extract_answer(text)


@pytest.mark.parametrize("text", [
    r"\boxed{6 + 9 = 7}", r"\boxed{3 = 7}", r"\boxed{x + 3 = 7}",
    r"\boxed{7} minus one", r"\boxed{7} times two", r"\boxed{7} thousand people",
    r"\boxed{7} is incorrect.", r"\boxed{7} people or more.",
    r"\boxed{7} employees, but 6 remain.", r"\boxed{7} dollars per hour",
    r"\boxed{7}xy", r"\boxed{7} squared", r"\boxed{7} percent",
    r"\boxed{7} choices between 8 and 9", r"\boxed{8} or \boxed{7}",
    r"\boxed{\text{7}} + 9", r"\boxed{\text{7 or 8}}", r"\boxed{7}\text{possible words or 9}",
    r"\boxed{\7}", r"\boxed{7} = 7", r"\boxed{7} or the result is 7",
    "I saw the number 7.", "Maybe the solution is 7.", "Assume x = 7.", "The total is 6 or 7.",
    "If the price is 7.", "The given quantity is 7.", "No clue, the total is 7.",
    "This is an example.\n7", "This is 7.\nI cannot solve this.", "2 = 7",
    "x = 3 or x = 7", "x = 5 and y = 7.", "3 + 9 = 7", "The result is 7?",
    "x = 7% or 7", "The result is 7 / 0.", "The result is 7.1.7",
])
def test_v7_preserve_ambiguity(text):
    assert grading.extract_answer(text) is None
    assert grading.grade_draw(text, 7, "stop") == dict(
        correct=False, extracted=None, needs_blind_audit=True, truncated=False)


def test_v7_retain_units_and_variable_labels():
    assert not grading.math_grade("Therefore, x = 7.", "y=7")
    assert not grading.math_grade("The length is 7 cm.", r"7\text{ m}")
    assert not grading.math_grade(r"\boxed{7} cm long.", r"7\text{ m}")


def test_v7_termination_and_wrong_but_parsed():
    assert grading.grade_draw(r"\boxed{7}", 7, "length") == dict(
        correct=False, extracted=None, needs_blind_audit=False, truncated=True)
    assert grading.grade_draw("I am unsure", 7, "error") == dict(
        correct=False, extracted=None, needs_blind_audit=False, truncated=False)
    assert grading.grade_draw("The total is 9.", 7, "stop") == dict(
        correct=False, extracted="9", needs_blind_audit=False, truncated=False)
