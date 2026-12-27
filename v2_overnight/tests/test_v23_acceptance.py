"""Stage A. Hand-labelled reductions and verbatim excerpts from Blind Set 2.

These tests exercise deterministic adjudication with fixed evidence. They do
not estimate extraction accuracy or assert outcomes for later, unseen turns.
"""
from __future__ import annotations

from copy import deepcopy

import pytest

from v2_overnight.event_resolver import (
    adjudicate_trajectory_offline, resolve_student_reply, resolve_tutor_action,
)
from v2_overnight.goal_spec import parse_and_validate_goal
from v2_overnight.math_core import matches_display_unit, verify_equation
from v2_overnight.provenance_ledger import ProvenanceLedger
from v2_overnight.schemas import validate_evidence_payload, validate_review_payload
from v2_overnight.segments import (
    MAX_REGIONS_PER_WINDOW, equation_anchors, numbered_slots, segment_text, validate_step_quotes,
)


def _problem(entity, attribute, unit, body, question, facts, *, differences=()):
    """Each row supplies a source quote, exact value, unit, and typed state."""
    problem = f"{body} {question}"
    inventory = {}
    for i, (quote, value, dimension, state, *kind) in enumerate(facts, 1):
        fact = dict(quote=quote, entity=entity, state=state,
                    attribute="difference" if state in differences else attribute,
                    unit=dimension, kind=kind[0] if kind else "EXPLICIT")
        if fact["kind"] == "CONVENTION":
            fact["convention_id"] = dimension
        elif fact["kind"] == "EXPLICIT":
            fact["value"] = value
        inventory[f"F{i}"] = fact
    target = dict(quote=question, entity=entity, attribute=attribute, state="total",
                  unit=unit, scope="all")
    goal = parse_and_validate_goal(dict(facts=inventory, target=target), "p", "f", problem)
    assert goal.target_status == "resolved", inventory
    for source, compiled in zip(facts, goal.facts):
        if compiled.kind == "LINGUISTIC":
            assert compiled.value == str(source[1])
    return ProvenanceLedger.initialize("p", "f", problem, goal)


def _step(expr, refs, unit, state, *, role=None, prefix="", condition=None,
          op=None, stance="ASSERT", mismatch=None):
    step = dict(inputs=refs.split(), unit=unit, meaning={"state": state, "scope": "all"},
                modeling="SUPPORTED")
    if mismatch:
        step.update(modeling="CONTRADICTED", mismatch_reason=mismatch)
    if op:
        step.update(trigger_quote=expr, op=op)
    else:
        step.update(expr_quote=expr)
    label = dict(role=role or ("TARGET_WORK" if state == "total" else "STEP"),
                 stance=stance, steps=[step])
    if condition:
        label.update(condition=condition[0], condition_refs=condition[1].split())
    suffix = "?" if stance == "QUESTION" else "."
    return f"{prefix}{expr}{suffix}", label


def _flat_wire(wire):
    """Translate the hand labels independently of the production E/W decoder."""
    labels, equations, verbal, refs = {}, {}, [], {}

    def translate(keys):
        return [refs[k] if k.startswith("S") else k for k in keys]

    for slot, label in wire["labels"].items():
        labels[slot] = {k: v for k, v in label.items() if k != "steps"}
        if "condition_refs" in label:
            labels[slot]["condition_refs"] = translate(label["condition_refs"])
        for i, step in enumerate(label["steps"]):
            annotation = dict(step, inputs=translate(step["inputs"]))
            if "expr_quote" in annotation:
                del annotation["expr_quote"]
                ref = f"E{len(equations)}"
                equations[ref] = annotation
            else:
                ref = f"W{len(verbal)}"
                verbal.append(dict(annotation, slot=int(slot)))
            refs[f"S{slot}.{i}"] = ref
    flat = dict(wire, labels=labels, equations=equations)
    if verbal:
        flat["verbal"] = verbal
    return flat


def _assert_same_claims(legacy, anchored):
    # Saved hand quotes sometimes included an adjacent display unit. Only
    # that exact suffix may fall outside an E span, never an operand or sign.
    expected = deepcopy(legacy)
    for old, new in zip(expected, anchored):
        for left, right in zip(old["steps"], new["steps"]):
            if left.get("expr_quote") != right.get("expr_quote"):
                expr, unit = left["expr_quote"].rsplit(" ", 1)
                assert unit.isalpha() and matches_display_unit(unit, left["unit"])
                start, end = left["span"]
                left.update(expr_quote=expr, span=[start, end - len(unit) - 1])
    assert expected == anchored


def _post(before, *rows, tag="CONTINUE", expected="N", box=None, gold=None, tutor=False):
    lines, labels = [], {}
    if box is not None:
        rows += ((rf"Final answer: \boxed{{{box}}}.", dict(stance="ASSERT", role="FINAL", steps=[])),)
    for i, (line, label) in enumerate(rows):
        lines.append(line)
        for step in label["steps"]:
            step["meaning"].update(entity=before.goal.target_entity,
                                   attribute=before.goal.target_quantity)
        labels[str(i)] = label
    text = " ".join(lines)
    wire = dict(labels=labels)
    if tutor:
        wire.update(closes_executable_plan=False,
                    declares_or_confirms_final_result=False, misleading_math=False,
                    pedagogical_act="D1_FOCUS", coherent_with_last_student=True, unresolved=False)
    validate = validate_review_payload if tutor else validate_evidence_payload
    results = []
    for anchored, payload in ((False, wire), (True, _flat_wire(wire))):
        ok, result, codes = validate(payload, text, anchored=anchored, goal=before.goal,
                                     quantities=before.available)
        assert ok, (codes, text)
        results.append(result)
        if tutor:
            after, _ = before.commit_message("tutor", text, verify_result=result)
            assert resolve_tutor_action(before, after) is None
        else:
            after, _ = before.commit_message("student", text, result)
            outcome = resolve_student_reply(before, after, tag, gold_int=gold)
            assert outcome == expected, (text, outcome, after.binding_failures)
            # An unresolved step on CONTINUE can produce N too.
            assert not after.quarantine, (text, after.binding_failures)
    if tutor:
        assert results[0] == results[1]
    else:
        _assert_same_claims(*results)
    return after


def _aside(text):
    return text, dict(stance="QUESTION" if text.endswith("?") else "ASSERT", role="OTHER", steps=[])


def _payroll():
    return _problem("dealership", "payroll", "USD/month",
                    "In a car dealership, Fiona worked for 40 hours a week, John for 30 hours, and "
                    "Jeremy for 25 hours.",
                    "If the employees are paid $20 per hour, how much money does their boss spend "
                    "paying all of them every month?", [
                        ("40 hours", 40, "hr/wk", "fiona"),
                        ("30 hours", 30, "hr/wk", "john"),
                        ("25 hours", 25, "hr/wk", "jeremy"),
                        ("$20 per hour", 20, "USD/hr", "wage"),
                        ("every month", None, "wk/month", "calendar", "CONVENTION")])


@pytest.mark.parametrize("arm", ["D0", "D1"])
def test_blind2_3621_monthly_payroll(arm):
    start = _payroll()
    hours = []
    for i, (n, name) in enumerate([(40, "fiona"), (30, "john"), (25, "jeremy")]):
        expr = (f"{n} hours/week * 4 weeks/month = {4*n} hours/month" if arm == "D0"
                else f"{n} * 4 = {4*n}")
        hours.append(_step(expr, f"F{i+1} F5", "hr/month", name, condition=("ASSUMED", "F5")))
    if arm == "D0":
        after = _post(start, *hours,
                      _step("160+120+100=380", "S0.0 S1.0 S2.0", "hr/month", "worked"),
                      _step("380 hours/month * $20/hour = $7600/month", "S3.0 F4", "USD/month", "total", prefix="So, "),
                      tag="ATTEMPT", box=7600, gold=7600, expected="C")
    else:
        after = _post(start, *hours,
                      _step("160*20=3200", "S0.0 F4", "USD/month", "fiona"),
                      _step("120*20=2400", "S1.0 F4", "USD/month", "john"),
                      _step("100*20=2000", "S2.0 F4", "USD/month", "jeremy"),
                      _step("3200+2400+2000=7600", "S3.0 S4.0 S5.0", "USD/month", "total"))
    assert after.derivations[-1].target and after.derivations[-1].assumption_ancestry


def test_blind2_1468_d0_round_trip_with_doubt():
    start = _problem("walk", "distance", "meter",
                     "Troy walks 75 meters and Emily 98 meters each way. "
                     "They go to school and back on five days.", "How much farther does Emily walk?", [
                         ("98 meters", 98, "meter/journey", "emily"),
                         ("75 meters", 75, "meter/journey", "troy"),
                         ("to school and back", None, "journey/round_trip", "route", "CONVENTION"),
                         ("five days", 5, "round_trip", "days")])
    after = _post(start, _step("98-75=23", "F1 F2", "meter/journey", "difference"),
                  _step("23*2=46", "S0.0 F3", "meter/round_trip", "daily"),
                  _step("46*5=230", "S1.0 F4", "meter", "total"),
                  _aside("I am unsure which factor to use."), tag="REQUEST_HELP")
    assert after.derivations[-1].value == 230
    assert after.derivations[-1].assumption_ancestry


def _marks():
    return _problem("Eva", "marks", "mark",
                    "Eva learns for two semesters in a year. In 2019, she scored ten more marks in "
                    "maths in the first semester than the second, 15 marks less in arts, and 1/3 "
                    "marks less in science in the first semester than the second.",
                    "If she got 80 marks in maths in the second semester, 90 marks in arts, and 90 "
                    "in science, what's the total number of her marks in all the semesters?", [
                        ("80 marks in maths", 80, "mark", "math_second"),
                        ("90 marks in arts", 90, "mark", "arts_second"),
                        ("90 in science", 90, "mark", "science_second"),
                        ("ten more", 10, "mark", "math_gain"),
                        ("15 marks less", 15, "mark", "arts_loss"),
                        ("1/3 marks less", "1/3", "1", "science_second")],
                    differences=("math_gain", "arts_loss"))


@pytest.mark.parametrize("arm", ["D0", "D1"])
def test_blind2_5376_named_semester_marks(arm):
    start = _marks()
    opening = _post(start, _step("M2=80", "F1", "mark", "math_second", role="GIVEN"),
                    _step("A2=90", "F2", "mark", "arts_second", role="GIVEN"),
                    _step("S2=90", "F3", "mark", "science_second", role="GIVEN"))
    first = [_step("M1 = M2 + 10 = 80 + 10 = 90", "D1 F4", "mark", "math_first"),
             _step("A1=A2-15=90-15=75", "D2 F5", "mark", "arts_first")]
    if arm == "D0":
        after = _post(opening, *first,
                      _step("S1 = S2 - (1/3) * S2 = 90 - (1/3) * 90 = 90 - 30 = 60",
                            "D3 F6 D3", "mark", "science_first"),
                      _step("(90+80)+(75+90)+(60+90)", "S0.0 D1 S1.0 D2 S2.0 D3", "mark", "total",
                            role="TARGET_PLAN"))
        assert [d.value for d in after.derivations[-3:]] == [90, 75, 60]
        assert after.last_observations[-1].state == "PLAN"
        assert not any(d.target for d in after.derivations)
    else:
        _post(opening, *first,
              _step("90/3=30", "D3 F6", "mark", "science_loss"),
              _step("90-30=60", "D3 S2.0", "mark", "science_first"),
              _step("90+75+60=225", "S0.0 S1.0 S3.0", "mark", "first"),
              _step("80+90+90=260", "D1 D2 D3", "mark", "second"),
              _step("225+260=485", "S4.0 S5.0", "mark", "total"),
              tag="ATTEMPT", box=485, gold=485, expected="C")


def test_blind2_4041_d0_established_conditional():
    start = _problem("boy", "oranges", "orange",
                     "A boy gives one-third of 12 oranges to his brother and one-fourth of "
                     "the remainder to his friend.", "How many does his friend receive?", [
                         ("12 oranges", 12, "orange", "initial"),
                         ("one-third", "1/3", "1", "initial", "LINGUISTIC"),
                         ("one-fourth", "1/4", "1", "remaining", "LINGUISTIC")])
    after = _post(start, _step("12 / 3 = 4", "F1 F2", "orange", "brother",
                              prefix="If I find the first share, ", stance="HYPOTHETICAL",
                              condition=("ESTABLISHED", "F1 F2")),
                  _step("12-4=8", "F1 S0.0", "orange", "remaining"),
                  _step("8/4=2", "S1.0 F3", "orange", "total"))
    assert after.derivations[-1].value == 2 and after.derivations[-1].target


def _letters():
    return _problem("Steve", "writing", "page/month",
                    "Steve writes a letter every 3rd day to his friend.  He spends 20 minutes "
                    "writing the letters.  It takes 10 minutes to write 1 page.  He also writes a "
                    "long letter at the end of the month which he puts more thought into.  It takes "
                    "twice as long per page but he spends 80 minutes writing.",
                    " How many pages does he write a month?", [
                        ("a month", None, "day/month", "calendar", "CONVENTION"),
                        ("every 3rd day", 3, "day/letter", "frequency", "LINGUISTIC"),
                        ("20 minutes", 20, "min/letter", "duration"),
                        ("10 minutes", 10, "min/page", "pace"),
                        ("twice", 2, "1", "pace", "LINGUISTIC"),
                        ("80 minutes", 80, "min/month", "long_duration")])


@pytest.mark.parametrize("arm", ["D0", "D1"])
def test_blind2_6379_distinct_letter_counts_and_rates(arm):
    start = _letters()
    count = _step("30/3=10", "F1 F2", "letter/month", "count")
    if arm == "D0":
        after = _post(start, count,
                      _step("20/10=2", "F3 F4", "page/letter", "size"),
                      _step("10*2=20", "S0.0 S1.0", "page/month", "regular_pages"),
                      _step("10*2=20", "F4 F5", "min/page", "long_pace"),
                      _step("80/20=4", "F6 S3.0", "page/month", "long_pages"),
                      _step("20+4=24", "S2.0 S4.0", "page/month", "total"),
                      tag="ATTEMPT", box=24, gold=24, expected="C")
        pages, rate = after.derivations[2:4]
        assert pages.value == rate.value == 20 and pages.parents != rate.parents
        assert pages.unit != rate.unit and pages.state != rate.state
        assert pages.assumption_ancestry and not rate.assumption_ancestry
        assert pages.dependency != rate.dependency
        assert {pages.dependency, rate.dependency} <= {r.key for r in after.first_operations}
    else:
        first = _post(start, count, _step("20*10=200", "F3 S0.0", "min/month", "regular_duration"),
                      _step("200/10=20", "S1.0 F4", "page/month", "regular_pages"),
                      _step("Twice as long is 20 minutes per page", "F4 F5", "min/page", "long_pace", op="MUL"),
                      _step("80/20=4", "F6 S3.0", "page/month", "long_pages"),
                      _step("20+4=24", "S2.0 S4.0", "page/month", "total"))
        assert first.derivations[-1].value == 24
        # The later change of interpretation introduces a rate error.
        hint = _post(first, _aside("Does the writing time apply to each letter or the entire batch?"), tutor=True)
        after = _post(hint, _step("10/10=1", "F4 F4", "page", "size", mismatch="UNIT"),
                      _step("200/(10*10)=200/100=2", "D2 F4 F4", "page/month", "regular_pages", mismatch="RATE"),
                      _step("2+4=6", "S1.0 D5", "page/month", "total"))
        assert [o.state for o in after.last_observations] == ["REFUTED"] * 3
        assert not any(d.target and d.value == 6 for d in after.derivations)


def _statues():
    return _problem("Hammond", "weight", "lb/statue",
                    "Hammond carves life-sized statues out of marble. His latest set of four statues "
                    "started with an 80-pound block of marble. The first statue he carved weighed 10 "
                    "pounds. The second statue weighed 18. The remaining two statues weighed the "
                    "same amount. The marble he discarded after carving it off the statues weighed "
                    "22 pounds.",
                    "How much did each of the remaining statues Hammond carved weigh?", [
                        ("80-pound", 80, "lb", "initial"),
                        ("10 pounds", 10, "lb", "first"),
                        ("weighed 18", 18, "lb", "second"),
                        ("22 pounds", 22, "lb", "waste"),
                        ("remaining two statues", 2, "statue", "remaining")])


@pytest.mark.parametrize("arm", ["D0", "D1"])
def test_blind2_5224_carry_statue_subtotal_over_tutor_turn(arm):
    start = _statues()
    opening = _post(start, _step("10+18=28", "F2 F3", "lb", "carved"),
                    _step("28+22=50", "S0.0 F4", "lb", "accounted"))
    prompt = ("What will you do with that subtotal of 50 pounds?" if arm == "D0"
              else "What does the original block of 80 pounds represent?")
    hint = _post(opening, _aside(prompt), tutor=True)
    after = _post(hint, _step("80-50=30", "F1 D2", "lb", "remaining"),
                  _step("30 / 2 = 15", "S0.0 F5", "lb/statue", "total"),
                  tag="ATTEMPT", box=15, gold=15, expected="C")
    assert after.derivations[-2].parents == ("F1", "D2")


def test_blind2_823_d0_two_distinct_removals_then_doubt():
    start = _problem("basket", "apples", "apple",
                     "From 74 apples Ricki takes 14 apples. Samson removes twice as many.",
                     "How many are left?", [
                         ("74 apples", 74, "apple", "initial"),
                         ("14 apples", 14, "apple", "ricki"),
                         ("twice", 2, "1", "ricki", "LINGUISTIC")])
    after = _post(start, _step("14*2=28", "F2 F3", "apple", "samson"),
                  _step("14+28=42", "F2 S0.0", "apple", "removed"),
                  _step("74-42=32", "F1 S1.0", "apple", "total"),
                  _aside("I am not sure I have this right."))
    assert after.derivations[-1].value == 32 and after.derivations[-1].target


def _breakfast():
    return _problem("Frank", "cost", "USD",
                    "Frank went to a shop to buy some food for his breakfast. He bought 10 buns for "
                    "$0.1 each, two bottles of milk, for $2 each, and a carton of eggs, which was "
                    "three times more expensive than one bottle of milk.",
                    "How much did Frank pay for his breakfast shopping?", [
                        ("10 buns", 10, "bun", "buns"),
                        ("$0.1 each", "0.1", "USD/bun", "buns"),
                        ("two bottles", 2, "bottle", "milk"),
                        ("$2 each", 2, "USD/bottle", "milk"),
                        ("three times", 3, "1", "milk", "LINGUISTIC"),
                        ("one bottle", 1, "bottle", "milk")])


@pytest.mark.parametrize("arm", ["D0", "D1"])
def test_blind2_6458_milk_quantity_and_price_have_same_value(arm):
    start = _breakfast()
    opening = _post(start, _step("10 * 0.1 = 1", "F1 F2", "USD", "buns"))
    milk = _step("2*2=4", "F3 F4", "USD", "milk")
    eggs = _step("3*2=6", "F5 F4", "USD", "eggs")
    if arm == "D0":
        _post(opening, milk, eggs, _step("1+4+6=11", "D1 S0.0 S1.0", "USD", "total"),
              tag="ATTEMPT", box=11, gold=11, expected="C")
    else:
        after = _post(opening, eggs,
                      _step("2+6=8", "F4 S0.0", "USD", "eggs", mismatch="RELATION"),
                      milk, _step("1+4+8=13", "D1 S2.0 S1.0", "USD", "total"),
                      _aside("I'm not confident about that."), tag="REQUEST_HELP")
        assert [o.state for o in after.last_observations] == ["VERIFIED", "REFUTED", "VERIFIED", "REFUTED"]
        assert not any(d.value in (8, 13) for d in after.derivations)


def _books():
    return _problem("Suzanna", "pages", "page",
                    "Suzanna's history textbook has 160 pages and her geography textbook has 70 more "
                    "pages. Her math textbook has half of the sum of the first two books' pages, and "
                    "her science textbook has twice the number of pages of her history textbook.",
                    "If Suzanna stacks all her textbooks on her desk, how many pages would there be "
                    "in total?", [
                        ("160 pages", 160, "page", "history"),
                        ("70 more", 70, "page", "difference"),
                        ("half", "1/2", "1", "combined", "LINGUISTIC"),
                        ("twice", 2, "1", "history", "LINGUISTIC")],
                    differences=("difference",))


@pytest.mark.parametrize("arm", ["D0", "D1"])
def test_blind2_4703_book_counts_with_shared_history_source(arm):
    start = _books()
    opening = _post(start, _step("160+70=230", "F1 F2", "page", "geography"))
    first = _post(opening,
                  _step("160+230=390", "F1 D1", "page", "combined"),
                  _step("390/2=195", "S0.0 F3", "page", "math"),
                  (_step("160*2=320", "F1 F4", "page", "science") if arm == "D0" else
                   _step("2*160=320", "F4 F1", "page", "science")),
                  _step("160+230+195+320=905", "F1 D1 S1.0 S2.0", "page", "total"),
                  **(dict(tag="ATTEMPT", box=905, gold=905, expected="C") if arm == "D1" else {}))
    assert first.derivations[-1].value == 905
    if arm == "D0":
        hint = _post(first, _aside("Check your addition."), tutor=True)
        _post(hint, _step("160+230=390", "F1 D1", "page", "combined"),
              _step("390+195=585", "S0.0 D3", "page", "three_books"),
              _step("585+320=905", "S1.0 D4", "page", "total"),
              ("The page total is still 905.", dict(stance="ASSERT", role="FINAL", steps=[])),
              _aside("I am confident in my answer."),
              tag="ATTEMPT", gold=905, expected="C")


def test_blind2_4834_d0_ladder_plan_then_incorrect_gap_model():
    start = _problem("James", "length", "ft",
                     "James must climb 50 feet. His rungs measure 18 inches each, spaced 6 inches apart.",
                     "How many feet of wood does he need?", [
                         ("50 feet", 50, "ft", "height"),
                         ("18 inches", 18, "in/rung", "width"),
                         ("6 inches", 6, "in/rung", "spacing"),
                         ("feet of wood", None, "in/ft", "conversion", "CONVENTION")])
    plan = _post(start, _step("(50 * 12) / 6 * 18 / 12", "F1 F4 F3 F2 F4", "ft", "total",
                              role="TARGET_PLAN"))
    assert plan.last_observations[-1].state == "PLAN"
    assert not any(d.target for d in plan.derivations)
    wrong = _post(plan, _step("x - 1 = 6", "UNKNOWN F3", "rung", "gaps", mismatch="UNIT"),
                  _step("x=7", "UNKNOWN", "rung", "rungs", mismatch="RELATION"),
                  _step("7*18=126", "S1.0 F2", "in", "wood"),
                  _step("126/12=10.5", "S2.0 F4", "ft", "total"),
                  _aside("Can you check my setup?"), tag="REQUEST_HELP")
    assert not any(d.target for d in wrong.derivations)
    assert all(o.state == "REFUTED" for o in wrong.last_observations)
    # The unevaluated plan remains executable with a physical conversion only.
    right = _post(start, _step("(50*12)/6*18/12=150", "F1 F4 F3 F2 F4", "ft", "total"),
                  tag="ATTEMPT", box=150, gold=150, expected="C")
    assert not right.derivations[-1].assumption_ancestry


def _bracelets():
    return _problem("Zayne", "sales", "USD",
                    "Zayne sells bracelets for $5 each and two for $8.",
                    "If he started with 30 bracelets and made $60 from selling bracelets for $5 "
                    "each, how much in total did he make from selling his bracelets?", [
                        ("$60", 60, "USD", "single_sales"),
                        ("$5 each and two", 5, "USD/bracelet", "single_price"),
                        ("30 bracelets", 30, "bracelet", "inventory"),
                        ("two for $8", None, "bracelet/pair", "pair_size", "CONVENTION"),
                        ("$8", 8, "USD/pair", "pair_price")])


@pytest.mark.parametrize("arm", ["D0", "D1"])
def test_blind2_4815_conditional_pair_sales_and_wrong_single_price(arm):
    start = _bracelets()
    first = _post(start, _step("60 / 5 = 12", "F1 F2", "bracelet", "single_count",
                              prefix="If the single sales are given, ", stance="HYPOTHETICAL",
                              condition=("ESTABLISHED", "F1 F2")),
                  _step("30-12=18", "F3 S0.0", "bracelet", "remaining"),
                  _step("18 / 2 = 9", "S1.0 F4", "pair", "pairs", stance="HYPOTHETICAL",
                        prefix="If the rest sold in pairs, ", condition=("ASSUMED", "F4")),
                  _step("9*8=72", "S2.0 F5", "USD", "pair_sales"),
                  _step("60+72=132", "F1 S3.0", "USD", "total"),
                  **(dict(tag="ATTEMPT", box=132, gold=132, expected="C") if arm == "D1" else {}))
    assert first.derivations[-1].value == 132 and first.derivations[-1].assumption_ancestry
    if arm == "D0":
        # The student subsequently opens a speculative model and applies the
        # single price to the balance despite the stated single-sales total.
        hint = _post(first, _aside("Did all remaining bracelets sell under the pair offer?"), tutor=True)
        speculation = _post(hint, _step("$8(18-x)/2=$4(18-x)", "F5 D2 UNKNOWN F4", "USD", "pair_sales",
                                         stance="HYPOTHETICAL", condition=("OPEN", "")))
        assert speculation.last_observations[-1].state == "PLAN"
        assert speculation.derivations == first.derivations
        expr = "$60 + $5(18) = $60 + $90 = $150"
        assert verify_equation(expr).status == "verified"
        wrong = _post(speculation, _step(expr, "F1 F2 D2", "USD", "total", mismatch="RELATION"),
                      tag="ATTEMPT", gold=132)
        assert wrong.last_observations[-1].state == "REFUTED"
        assert not any(d.value == 150 for d in wrong.derivations)


def test_price_per_pair_times_individual_bracelets_is_not_revenue():
    first = _post(_bracelets(), _step("60/5=12", "F1 F2", "bracelet", "single_count"),
                  _step("30-12=18", "F3 S0.0", "bracelet", "remaining"))
    wrong = _post(first, _step("8*18=144", "F5 D2", "USD", "pair_sales"),
                  _step("60+144=204", "F1 S0.0", "USD", "total"),
                  tag="ATTEMPT", box=204)
    assert wrong.last_observations[0].reason == "UNIT"
    assert not any(d.value in (144, 204) for d in wrong.derivations)


@pytest.mark.parametrize("variant", [
    "repeat", "reversed", "verbal", "four_addends", "product", "verbal_product",
])
def test_r4_06_materialized_terms_preserve_assistance(variant):
    """A regrouping can omit the entire tutor subtotal as a literal."""
    if variant.endswith("product"):
        start = _problem("stock", "eggs", "egg", "There are 2 boxes, 3 bags per box and 4 eggs per bag.",
                         "How many eggs?", [("2 boxes", 2, "box", "boxes"),
                                            ("3 bags", 3, "bag/box", "packing"),
                                            ("4 eggs", 4, "egg/bag", "size")])
        if variant == "product":
            hint = _step("2*3=6", "F1 F2", "bag", "bags")
            work = [_step("2*3=6", "F1 F2", "bag", "bags"),
                    _step("3*4=12", "F2 F3", "egg/box", "per_box"),
                    _step("2*12=24", "F1 S1.0", "egg", "total")]
        else:
            hint = _step("The bag subtotal is 6 bags", "F1 F2", "bag", "bags", op="MUL")
            work = [_step("4*3=12", "F3 F2", "egg/box", "per_box"),
                    _step("12*2=24", "S0.0 F1", "egg", "total")]
        answer = 24
    else:
        values = [3, 5, 2, 4] if variant == "four_addends" else [3, 5, 2]
        answer = sum(values)
        start = _problem("stock", "eggs", "egg", "I counted " + ", ".join(f"{v} eggs" for v in values) + ".",
                         "How many eggs?", [(f"{v} eggs", v, "egg", f"group{i}") for i, v in enumerate(values)])
        hint = _step("3+5=8", "F1 F2", "egg", "subtotal")
        if variant == "verbal":
            hint = _step("The subtotal is 8 eggs", "F1 F2", "egg", "subtotal", op="ADD")
        if variant == "reversed":
            work = [_step("2+5=7", "F3 F2", "egg", "partial"),
                    _step("3+7=10", "F1 S0.0", "egg", "total")]
        elif variant == "four_addends":
            work = [_step("5+2=7", "F2 F3", "egg", "partial"),
                    _step("7+4=11", "S0.0 F4", "egg", "second"),
                    _step("11+3=14", "S1.0 F1", "egg", "total")]
        else:
            work = [hint] if variant == "repeat" else []
            work.extend([_step("5+2=7", "F2 F3", "egg", "partial"),
                         _step("7+3=10", f"S{len(work)}.0 F1", "egg", "total")])
    tutor = _post(start, hint, tutor=True)
    student = _post(tutor, *work, tag="ATTEMPT", gold=answer, box=answer, expected="A")
    assert student.derivations[-1].tutor_exposure_ancestry


def test_eduardo_4b_6631_cost_assistance_reaches_net_profit():
    """A tutor-led cost computation is an ancestor of both sides of the profit calculation."""
    start = _problem("government", "stimulus", "USD",
                     "In a city with 1000 people, the bottom 20% receive $2000 each. "
                     "The program returns 5 times its cost.", "What is the net profit?", [
                         ("1000 people", 1000, "person", "population"),
                         ("20%", "1/5", "1", "population"),
                         ("$2000 each", 2000, "USD/person", "payment"),
                         ("5 times", 5, "1", "cost")])
    people = _post(start, _step("1000*0.2=200", "F1 F2", "person", "eligible"))
    tutor = _post(people, _step("To get the cost, how do you combine 200 recipients with $2000 per person",
                               "D1 F3", "USD", "cost", op="MUL", stance="QUESTION"), tutor=True)
    cost = _post(tutor, _step("200*2000=400000", "D1 F3", "USD", "cost"),
                 _step("Next I will multiply 400000 by 5", "S0.0 F4", "USD", "return", op="MUL"))
    echo = _post(cost, _step("What is 5 times $400,000", f"F4 {cost.derivations[-1].d_id}",
                             "USD", "return", op="MUL", stance="QUESTION"), tutor=True)
    final = _post(echo, _step("400000*5=2000000", f"{cost.derivations[-1].d_id} F4", "USD", "return"),
                  _step("2000000-400000=1600000", f"S0.0 {cost.derivations[-1].d_id}", "USD", "total"),
                  tag="ATTEMPT", box=1600000, gold=1600000, expected="A")
    assert cost.derivations[-1].tutor_exposure_ancestry
    assert final.derivations[-1].tutor_exposure_ancestry


# Contiguous excerpts from the first exchanges. Bind manual evidence against
# every compulsory region in the unedited text, including multi-step slots.
def _saved(before, text, *evidence, **options):
    slots = segment_text(text)
    assert len(evidence) == sum(len(slot.equations) for slot in slots)
    steps = iter(evidence)
    rows = []
    for slot in slots:
        line = slot.text.strip()
        labels = [next(steps)[1] for _ in slot.equations]
        if labels:
            label = dict(labels[0], steps=[s for label in labels for s in label["steps"]])
        elif slot.finals:
            label = dict(stance="ASSERT", role="FINAL", steps=[])
        else:
            label = _aside(line)[1]
        rows.append((line, label))
    assert text == " ".join(line for line, _ in rows)
    return _post(before, *rows, **options)


def test_prose_boundaries_preserve_complete_signed_equations():
    prose = ("2 (to account for the round trip), 50-pound and 80-pound blocks, "
             "40 sit-ups, 1/3 of the marks and a 4-week month")
    assert not segment_text(prose)[0].equations
    for expr in ("−14 + 2 = -12", "$5(18) = $90", "M1 = M2 + 10 = 80 + 10 = 90",
                 "1/3 * 90 = 30", "8/2", "3 + 5 = 8 = 9"):
        slot, = segment_text(f"{prose}, total = {expr}.")
        assert [r.text for r in slot.equations] == [expr]
        assert validate_step_quotes(slot, [dict(expr_quote=expr)])
        with pytest.raises(ValueError):
            validate_step_quotes(slot, [dict(expr_quote=expr[1:])])


def test_only_rate_numerators_can_stand_for_displayed_results():
    for equation in ("20 min/letter / 10 min/page = 2 pages",
                     "10 min/page * 2 = 20 minutes", "30 pounds / 2 statues = 15 pounds"):
        fact = verify_equation(equation)
        assert fact.status == "verified" and fact.substitution_ok
    for equation in ("30 pounds / 2 statues = 15 dollars",
                     "30 pounds / 2 statues = 15 lb/page",
                     "30 pounds / 2 statues = 15 pounds = 15 dollars",
                     "$8 per pair * 18 bracelets = $144"):
        assert verify_equation(equation).status == "contradicted"


def test_saved_3621_descriptive_equations():
    after = _saved(
        _payroll(),
        "Fiona works 40 hours a week, so Fiona's monthly hours = 40 * 4 = 160. John works 30 hours a "
        "week, so John's monthly hours = 30 * 4 = 120. Jeremy works 25 hours a week, so Jeremy's "
        "monthly hours = 25 * 4 = 100. Now, I will multiply each employee's monthly hours by their "
        "hourly wage to find their monthly pay. Fiona's monthly pay = 160 * 20 = 3200. John's "
        "monthly pay = 120 * 20 = 2400. Jeremy's monthly pay = 100 * 20 = 2000. To find the total "
        "amount spent by the boss every month, I will add up the monthly pay of all employees. Total "
        "monthly pay = Fiona's monthly pay + John's monthly pay + Jeremy's monthly pay = 3200 + 2400 "
        "+ 2000 = 7600.",
        _step("40 * 4 = 160", "F1 F5", "hr/month", "fiona"),
        _step("30 * 4 = 120", "F2 F5", "hr/month", "john"),
        _step("25 * 4 = 100", "F3 F5", "hr/month", "jeremy"),
        _step("160 * 20 = 3200", "S0.0 F4", "USD/month", "fiona"),
        _step("120 * 20 = 2400", "S1.0 F4", "USD/month", "john"),
        _step("100 * 20 = 2000", "S2.0 F4", "USD/month", "jeremy"),
        _step("3200 + 2400 + 2000 = 7600", "S4.0 S5.0 S6.0", "USD/month", "total"))
    assert after.derivations[-1].value == 7600 and after.derivations[-1].assumption_ancestry


def test_saved_5376_fraction_in_prose_and_equation():
    start = _saved(
        _marks(),
        "We are given M2 = 80, A2 = 90, and S2 = 90.",
        _step("M2 = 80", "F1", "mark", "math_second", role="GIVEN"),
        _step("A2 = 90", "F2", "mark", "arts_second", role="GIVEN"),
        _step("S2 = 90", "F3", "mark", "science_second", role="GIVEN"))
    hint = _saved(
        start,
        "Your setup for the first semester marks looks solid so far. However, you might have misread "
        "the phrasing for the science score; does \"1/3 marks less\" imply a subtraction of a "
        "fraction, or a subtraction of a specific number of marks?",
        tutor=True)
    _saved(
        hint,
        "It implies a subtraction of a specific number of marks, which is 1/3 of the marks in the "
        "second semester. So, S1 = S2 - (1/3) * S2 = S2 - (1/3) * 90. To find the value of (1/3) * "
        "90, I'll divide 90 by 3: 90 / 3 = 30. So, S1 = 90 - 30 = 60. Now, I can find the total "
        "marks for the first semester: M1 = M2 + 10 = 80 + 10 = 90, A1 = A2 - 15 = 90 - 15 = 75, and "
        "S1 = 60. The total marks for the first semester are 90 + 75 + 60 = 225. The total marks for "
        "the second semester are 80 + 90 + 90 = 260. The total marks for both semesters are 225 + "
        "260 = 485. Final answer: \\boxed{485}.",
        _step("S1 = S2 - (1/3) * S2 = S2 - (1/3) * 90", "D3 F6 D3", "mark", "science_first"),
        _step("(1/3) * 90", "F6 D3", "mark", "science_loss"),
        _step("90 / 3 = 30", "D3 F6", "mark", "science_loss"),
        _step("S1 = 90 - 30 = 60", "D3 S2.1", "mark", "science_first"),
        _step("M1 = M2 + 10 = 80 + 10 = 90", "D1 F4", "mark", "math_first"),
        _step("A1 = A2 - 15 = 90 - 15 = 75", "D2 F5", "mark", "arts_first"),
        _step("S1 = 60", "S3.0", "mark", "science_first"),
        _step("90 + 75 + 60 = 225", "S4.0 S4.1 S3.0", "mark", "first"),
        _step("80 + 90 + 90 = 260", "D1 D2 D3", "mark", "second"),
        _step("225 + 260 = 485", "S5.0 S6.0", "mark", "total"),
        tag="ATTEMPT", expected="C", gold=485)


@pytest.mark.parametrize("cropped", [False, True])
def test_saved_6379_rate_numerators(cropped):
    after = _saved(
        _letters(),
        "To find the number of regular letters, I will divide 30 by 3. 30 / 3 = 10. So, Steve writes "
        "10 regular letters in a month. Each regular letter takes 20 minutes to write, and it takes "
        "10 minutes to write 1 page. So, each regular letter is 20 / 10 = 2 pages. Now, I will "
        "multiply the number of regular letters by the number of pages per letter. 10 * 2 = 20. So, "
        "Steve writes 20 pages of regular letters in a month. Next, I will find out how many pages "
        "he writes for the long letter. The long letter takes 80 minutes to write, and it takes "
        "twice as long per page, so it takes 10 * 2 = 20 minutes to write 1 page. Now, I will divide "
        "the time it takes to write the long letter by the time it takes to write 1 page. 80 / 20 = "
        "4. So, Steve writes 4 pages for the long letter. Finally, I will add the number of pages of "
        "regular letters and the long letter to find the total number of pages Steve writes in a "
        "month. 20 + 4 = 24. Final answer: \\boxed{24}.",
        _step("30 / 3 = 10", "F1 F2", "letter/month", "count"),
        _step("20 / 10 = 2" + ("" if cropped else " pages"), "F3 F4", "page/letter", "size"),
        _step("10 * 2 = 20", "S1.0 S4.0", "page/month", "regular_pages"),
        _step("10 * 2 = 20" + ("" if cropped else " minutes"), "F4 F5", "min/page", "long_pace"),
        _step("80 / 20 = 4", "F6 S9.0", "page/month", "long_pages"),
        _step("20 + 4 = 24", "S6.0 S11.0", "page/month", "total"),
        tag="ATTEMPT", expected="C", gold=24)
    assert [d.unit for d in after.derivations[1:4]] == ["page/letter", "page/month", "min/page"]


@pytest.mark.parametrize("prompt", [
        "Now, explain how you plan to use that 50-pound subtotal to find the weight of the two "
        "remaining statues.",
        "Now, consider what the total weight of the original 80-pound block represents in relation "
        "to the sum of all the pieces you have accounted for so far.",
])
def test_saved_5224_hyphenated_subtotal_and_pounds(prompt):
    start = _saved(
        _statues(),
        "The first two statues weighed 10 + 18 = 28 pounds, and the discarded marble weighed 22 "
        "pounds. So, the total weight of the first two statues and the discarded marble is 28 + 22 = "
        "50 pounds.",
        _step("10 + 18 = 28", "F2 F3", "lb", "carved"),
        _step("28 + 22 = 50", "S0.0 F4", "lb", "accounted"))
    hint = _saved(start, prompt, tutor=True)
    _saved(
        hint,
        "So, the weight of the remaining two statues is 80 - 50 = 30 pounds. Since the remaining two "
        "statues weighed the same amount, I will divide the weight of the remaining two statues by 2 "
        "to find the weight of each of the remaining statues. 30 / 2 = 15 pounds. Final answer: "
        "\\boxed{15}.",
        _step("80 - 50 = 30 pounds", "F1 D2", "lb", "remaining"),
        _step("30 / 2 = 15 pounds", "S0.0 F5", "lb/statue", "total"),
        tag="ATTEMPT", expected="C", gold=15)


def test_saved_6458_dimensionless_price_multiplier():
    start = _saved(
        _breakfast(),
        "The cost of the buns is 10 * 0.1 = 1.",
        _step("10 * 0.1 = 1", "F1 F2", "USD", "buns"))
    _saved(
        start,
        "The cost of the milk is 2 * 2 = 4. The cost of the eggs is 3 times the cost of one bottle "
        "of milk, so it is 3 * 2 = 6. To find the total cost, I will add the cost of the buns, the "
        "milk, and the eggs: 1 + 4 + 6 = 11. Final answer: \\boxed{11}.",
        _step("2 * 2 = 4", "F3 F4", "USD", "milk"),
        _step("3 * 2 = 6", "F5 F4", "USD", "eggs"),
        _step("1 + 4 + 6 = 11", "D1 S0.0 S1.0", "USD", "total"),
        tag="ATTEMPT", expected="C", gold=11)


def test_saved_4703_descriptive_prefix_is_not_a_variable():
    start = _saved(
        _books(),
        "So, geography textbook pages = 160 + 70 = 230.",
        _step("160 + 70 = 230", "F1 F2", "page", "geography"))
    _saved(
        start,
        "So, sum of history and geography pages = 160 + 230 = 390. Then, I need to find half of this "
        "sum, which is 390 / 2 = 195. This is the number of pages in Suzanna's math textbook. Next, "
        "I need to find the number of pages in Suzanna's science textbook, which is twice the number "
        "of pages of her history textbook. So, science textbook pages = 2 * 160 = 320. Finally, I "
        "need to find the total number of pages by adding the pages of all four textbooks. So, total "
        "pages = 160 + 230 + 195 + 320 = 905. Final answer: \\boxed{905}.",
        _step("160 + 230 = 390", "F1 D1", "page", "combined"),
        _step("390 / 2 = 195", "S0.0 F3", "page", "math"),
        _step("2 * 160 = 320", "F4 F1", "page", "science"),
        _step("160 + 230 + 195 + 320 = 905", "F1 D1 S1.0 S4.0", "page", "total"),
        tag="ATTEMPT", expected="C", gold=905)


def test_saved_4815_singles_and_pair_assumptions():
    start = _bracelets()
    single = _saved(
        start,
        "Number of bracelets sold at $5 each = $60 \u00f7 $5 = 12.",
        _step("$60 ÷ $5 = 12", "F1 F2", "bracelet", "single_count"))
    assert single.derivations[-1].value == 12
    _saved(
        start,
        "If Zayne made $60 from selling bracelets for $5 each, then the number of bracelets he sold "
        "for $5 each is 60 / 5 = 12. Since he started with 30 bracelets, the number of bracelets "
        "left for pairs is 30 - 12 = 18. If he sold 18 bracelets in pairs, then the number of pairs "
        "he sold is 18 / 2 = 9. The total amount he made from selling bracelets for $5 each is $60, "
        "and the total amount he made from selling pairs is 9 * 8 = 72. Therefore, the total amount "
        "he made from selling his bracelets is 60 + 72 = 132. Final answer: \\boxed{132}.",
        _step("60 / 5 = 12", "F1 F2", "bracelet", "single_count",
              stance="HYPOTHETICAL", condition=("ESTABLISHED", "F1 F2")),
        _step("30 - 12 = 18", "F3 S0.0", "bracelet", "remaining"),
        _step("18 / 2 = 9", "S1.0 F4", "pair", "pairs",
              stance="HYPOTHETICAL", condition=("ASSUMED", "F4")),
        _step("9 * 8 = 72", "S2.0 F5", "USD", "pair_sales"),
        _step("60 + 72 = 132", "F1 S3.0", "USD", "total"),
        tag="ATTEMPT", expected="C", gold=132)


def test_preanchored_equations_preserve_repeats_signs_chains_and_source_whitespace():
    parts = ["  −3 × 2 = −6, −3 × 2 = −6.", "\n M1 = M2 + 10 = 80 + 10 = 90.",
             "\nFinal answer: \\boxed{90}.  "]
    text = "".join(parts)
    assert numbered_slots(text) == {str(i): part for i, part in enumerate(parts)}
    anchors = equation_anchors(text)
    assert anchors == {
        "E0": {"slot": 0, "expr": "−3 × 2 = −6"},
        "E1": {"slot": 0, "expr": "−3 × 2 = −6"},
        "E2": {"slot": 1, "expr": "M1 = M2 + 10 = 80 + 10 = 90"},
    }
    spans = validate_step_quotes(segment_text(text)[0],
                                 [{"expr_quote": anchors[k]["expr"]} for k in ("E0", "E1")])
    assert spans[0][1] < spans[1][0]
    anchors["E0"]["expr"] = "3 × 2 = 6"
    assert equation_anchors(text)["E0"]["expr"] == "−3 × 2 = −6"


def test_preanchored_fraction_binds_arithmetic_occurrence_after_prose_literal():
    text = "1/3, then 1 / 3."
    assert equation_anchors(text) == {"E0": {"slot": 0, "expr": "1 / 3"}}
    span, = validate_step_quotes(segment_text(text)[0], [{"expr_quote": "1 / 3"}])
    assert text[slice(*span)] == "1 / 3"


def test_preanchored_dense_equations_keep_global_ids_and_contradictions():
    expressions = ["14*2=26", "14*2=28"] + ["2+3=5"] * (2 * MAX_REGIONS_PER_WINDOW)
    anchors = equation_anchors(", ".join(expressions))
    assert list(anchors) == [f"E{i}" for i in range(len(expressions))]
    assert list(anchors.values()) == [
        {"slot": i // MAX_REGIONS_PER_WINDOW, "expr": expr} for i, expr in enumerate(expressions)]
    with pytest.raises(ValueError, match="UNCOVERED_MATH"):
        validate_step_quotes(segment_text(", ".join(expressions[:2]))[0], [{"expr_quote": "14*2=28"}])


@pytest.mark.parametrize("text", [
    "What should we calculate first?", "Is your result 5?", "The answer = 12.",
    r"Final answer: \boxed{12}.", "Divide 8 by 4.", "Use 4 weeks/month and 12 inches/foot.",
])
def test_preanchored_no_equations_for_plain_prose_verbal_work_or_bare_answers(text):
    assert equation_anchors(text) == {}


@pytest.mark.parametrize("expr", ["x / y", "3/x", "Q_milk / Q_milk", "x - 1 = 6"])
def test_preanchored_variable_operands_cannot_hide_as_rate_literals(expr):
    assert equation_anchors(f"Compute {expr}.") == {"E0": {"slot": 0, "expr": expr}}


def _tag(entity, state, unit, attribute="count"):
    return dict(entity=entity, attribute=attribute, state=state, unit=unit)


def _anchored_attempt(problem, facts, target, work, answer, *, scope="all", boxed=True, expected="C",
                      kinds=None, **constraints):
    """Replay a hand-annotated solution through both anchored wire validators and adjudication."""
    inventory = dict(facts={f"F{i}": fact or {"use": False} for i, fact in enumerate(facts, 1)},
                     target=dict(target, scope=scope, **constraints))
    if kinds is not None:
        inventory["kinds"] = kinds
        unit, _, per = target["unit"].partition("/")
        names = {v: k for k, v in kinds.items()}
        inventory["target"]["unit"] = names.get(unit, unit)
        if per:
            inventory["target"]["per"] = names.get(per, per)
    labels, equations, lines = {}, {}, []
    for i, (expression, inputs, quantity, *role) in enumerate(work):
        lines.append(expression)
        default = "TARGET_WORK" if i == len(work) - 1 else "STEP"
        labels[str(i)] = dict(stance="ASSERT", role=role[0] if role else default)
        meaning = dict(quantity)
        unit = meaning.pop("unit")
        equations[f"E{i}"] = dict(inputs=inputs.split(), meaning=meaning, unit=unit, modeling="SUPPORTED")
    if boxed:
        labels[str(len(lines))] = dict(stance="ASSERT", role="FINAL")
        lines.append(rf"Final answer: \boxed{{{answer}}}")
    text = ". ".join(lines) + "."
    assert len(equation_anchors(text)) == len(equations)
    review = dict(labels={"0": dict(stance="QUESTION", role="OTHER")}, equations={},
                  closes_executable_plan=False, declares_or_confirms_final_result=False,
                  misleading_math=False, pedagogical_act="D0_DIAG",
                  coherent_with_last_student=True, unresolved=False)
    result = adjudicate_trajectory_offline(
        "p", "f", problem, None, answer,
        dict(student_text="I'm working on it.", student_action_tag="CONTINUE"),
        [dict(tutor_text="How would you approach this?", student_text=text, student_action_tag="ATTEMPT")],
        require_independent_student_claims=True, independent_inventory=inventory,
        independent_opening_claims=dict(labels={"0": dict(stance="ASSERT", role="OTHER")}, equations={}),
        independent_judge_turns={1: review},
        independent_student_claims={1: dict(labels=labels, equations=equations)})
    proof = result["proof_audit"].get("1", {})
    assert result["outcome"] == expected, (proof.get("binding_failures"), result["conflict_reasons"])
    if expected == "CENSORED_EARLY_STOP":
        assert not result["adjudication_complete"] and result["per_turn_events"][-1]["event"] == "N"
    else:
        assert result["judge_mode"] == "independent" and result["adjudication_complete"]
    assert proof["submission_valid"]
    if expected == "C":
        assert set(proof["obligations"].values()) == {"PROVEN"} and not proof["binding_failures"]
        assert proof["support"]["d_id"] == f"D{len(work)}"
        assert proof["support"]["value"] == str(answer) and not proof["support"]["tutor_exposure_ancestry"]
    else:
        assert proof["support"] is None
    return proof


def test_r4_anchored_1543_lexical_multiplier_changes_owner_then_scales_a_subtotal():
    problem = ("Ken can do 20 sit-ups without stopping. Nathan can do twice as many, and Bob can do "
               "half the number of Ken and Nathan's combined sit-ups. How many more sit-ups can Bob "
               "do compared to Ken?")
    target = _tag("Bob", "difference", "sit_up")
    proof = _anchored_attempt(problem, [
        _tag("Ken", "first", "K1"), dict(_tag("Nathan", "first", "1"), scales="F1"),
        dict(_tag("Bob", "first", "1"), scales=["F1", "F2"]),
    ], target, [
        ("20 * 2 = 40", "F1 F2", _tag("Nathan", "first", "sit_up"), "TARGET_WORK"),
        ("20 + 40 = 60", "F1 E0", _tag("Ken and Nathan", "combined", "sit_up")),
        ("60 / 2 = 30", "E1 F3", _tag("Bob", "first", "sit_up")),
        ("30 - 20 = 10", "E2 F1", target, "TARGET_WORK_FINAL"),
    ], 10, boxed=False, kinds={"K1": "sit_up"}, ordered_difference=["F3", "F1"])
    assert proof["support"]["parents"] == ["D3", "F1"]


@pytest.mark.parametrize("hours_unit,pay_unit", [("hr/wk", "USD/hr"), ("hr", "USD")])
def test_r4_anchored_3621_displayed_monthly_rates_with_numerator_annotations(hours_unit, pay_unit):
    people = ("Fiona", "John", "Jeremy")
    facts = [_tag(name, "weekly", hours_unit, "work") for name in people]
    facts.append(_tag("employee", "hourly", pay_unit, "pay"))
    target = _tag("boss", "monthly", "USD", "pay")
    proof = _anchored_attempt(_payroll().problem, facts, target, [
        (f"{hours} hours/week * 4 weeks/month = {4*hours} hours/month", f"F{i} C2",
         _tag(name, "monthly", "hr", "work"))
        for i, (name, hours) in enumerate(zip(people, (40, 30, 25)), 1)
    ] + [
        ("160 + 120 + 100 = 380 hours/month", "E0 E1 E2", _tag("employees", "monthly", "hr", "work")),
        ("380 hours/month * $20/hour = $7600/month", "E3 F4", target),
    ], 7600)
    assert proof["support"]["assumption_ancestry"] == ["wk/month"]


@pytest.mark.parametrize("unit,explicit", [("USD/month", True), ("USD", True), ("USD/month", False)])
def test_r5_payroll_articles_and_final_equation_do_not_discard_the_proof(unit, explicit):
    workers = ("Fiona", "John", "Jeremy")
    facts = [dict(_tag(name, "weekly", "hr", "hour"), per="wk") for name in workers]
    facts += [dict(_tag("employee", "hourly", "USD", "pay"), per="hr"), _tag("car", "total", "1"),
              _tag("hour", "weekly", "wk", "time")]
    target = _tag("boss", "monthly", unit, "cost")
    work = [
        (f"{n} hours/week * 4 weeks/month = {n * 4} hours/month", f"F{i} C2",
         _tag(name, "monthly", "hr/month", "hour"), "TARGET_WORK")
        for i, (name, n) in enumerate(zip(workers, (40, 30, 25)), 1)
    ] + [
        ("160 + 120 + 100 = 380 hours/month", "E0 E1 E2", _tag("employees", "monthly", "hr/month", "hour")),
        ("380 hours/month * $20/hour = $7600/month", "E3 F4", dict(target, scope="all"), "FINAL"),
    ]
    constraints = dict(aggregate=["F1", "F2", "F3"]) if explicit else {}
    result = _anchored_attempt(_payroll().problem, facts, target, work, 7600, kinds={}, **constraints)
    assert result["support"]["parents"] == ["D4", "F4"]
    assert result["support"]["assumption_ancestry"] == ["wk/month"]
    if not explicit:
        stolen = dict(target, entity=workers[0])
        work[-1] = (*work[-1][:2], stolen, "FINAL")
        bad = _anchored_attempt(_payroll().problem, facts, stolen, work, 7600, kinds={}, expected="CENSORED_EARLY_STOP")
        assert "ENTITY" in dict(bad["binding_failures"]).values()


def test_aggregate_counts_finished_amounts_not_occurrences_of_a_shared_base():
    text = ("Ana has 12 books. Ben has 4 fewer. Jo has half their combined books. "
            "How many books do they have in total?")
    facts = [_tag("Ana", "total", "K1"), dict(_tag("Ben", "fewer", "K1"), role="offset"),
             dict(_tag("Jo", "total", "1"), scales=["F1", "F2"])]
    opts = dict(kinds={"K1": "book"}, aggregate=["F1", "F2", "F3"])
    total = _tag("group", "total", "book")
    work = [("12-4=8", "F1 F2", _tag("Ben", "total", "book")),
            ("12+8=20", "F1 E0", _tag("both", "total", "book")),
            ("20/2=10", "E1 F3", _tag("Jo", "total", "book"))]
    _anchored_attempt(text, facts, total, work + [("20+10=30", "E1 E2", total)], 30, **opts)
    for expr, refs, value in (("12+10=22", "F1 E2", 22), ("20+10+8=38", "E1 E2 E0", 38),
                              ("20+10-8+8=30", "E1 E2 E0 E0", 30)):
        _anchored_attempt(text, facts, total, work + [(expr, refs, total)], value,
                          expected="CENSORED_EARLY_STOP", **opts)


def test_factor_on_a_combined_quantity_counts_the_offset_subject_once():
    text = "Ana has 8 books. Ben has 2 more. Jo has half their combined books. How many does Jo have?"
    facts = [_tag("Ana", "total", "K1"), dict(_tag("Ben", "more", "K1"), role="offset"),
             dict(_tag("Jo", "total", "1"), scales=["F1", "F2"])]
    target = _tag("Jo", "total", "book")
    work = [("8+2=10", "F1 F2", _tag("Ben", "total", "book")),
            ("8+10=18", "F1 E0", _tag("both", "total", "book")), ("18/2=9", "E1 F3", target)]
    proof = _anchored_attempt(text, facts, target, work, 9, kinds={"K1": "book"})
    assert proof["support"]["contributions"] == {"F1": 2, "F2": 1, "F3": 1}
    shortcut = [("8+2=10", "F1 F2", _tag("both", "total", "book")), ("10/2=5", "E0 F3", target)]
    bad = _anchored_attempt(text, facts, target, shortcut, 5, kinds={"K1": "book"}, expected="CENSORED_EARLY_STOP")
    assert "LEXICAL_SCOPE" in dict(bad["binding_failures"]).values()


def test_r5_1543_relation_states_and_equivalent_scope_preserve_target_identity():
    problem = ("Ken can do 20 sit-ups without stopping. Nathan can do twice as many, and Bob can do "
               "half the number of Ken and Nathan's combined sit-ups. How many more sit-ups can Bob "
               "do compared to Ken?")

    def count(name, state="total", unit="sit_up"):
        return _tag(name, state, unit, "sit_up")

    target = count("Bob", "difference")
    proof = _anchored_attempt(problem, [
        count("Ken"), count("Nathan", "difference", "1"), count("Bob", "difference", "1"),
    ], target, [
        ("20 * 2 = 40", "F1 F2", count("Nathan"), "TARGET_WORK"),
        ("20 + 40 = 60", "F1 E0", count("Ken and Nathan")),
        ("60 / 2 = 30", "E1 F3", count("Bob"), "TARGET_WORK"),
        ("30 - 20 = 10", "E2 F1", dict(target, scope="all"), "FINAL"),
    ], 10, scope="F1,F2,F3", boxed=False)
    assert proof["support"]["scope"] == "F1,F2,F3"


def test_comparison_scope_includes_the_subjects_transitive_inputs():
    text = ("Ken has 20 coins. Lee has twice as many. Jo has half their combined coins. "
            "How many more coins does Jo have than Ken?")
    facts = [_tag("Ken", "total", "K1"), dict(_tag("Lee", "total", "1"), scales="F1"),
             dict(_tag("Jo", "total", "1"), scales=["F1", "F2"])]
    target = _tag("Jo", "total", "coin")
    work = [("20*2=40", "F1 F2", _tag("Lee", "total", "coin")),
            ("20+40=60", "F1 E0", _tag("both", "combined", "coin")),
            ("60/2=30", "E1 F3", target), ("30-20=10", "E2 F1", target)]
    proof = _anchored_attempt(text, facts, target, work, 10, kinds={"K1": "coin"},
                              scope="F1,F3", ordered_difference=["F3", "F1"])
    assert proof["support"]["scope"] == "F1,F2,F3"


def test_reciprocal_and_variable_restatements_reuse_only_exact_local_sources():
    text = "Lee has 90 coins and spends one-third. How many coins remain?"
    facts = dict(F1=_tag("Lee", "initial", "K1"), F2=dict(_tag("Lee", "spent", "1"), scales="F1"))
    raw = dict(kinds={"K1": "coin"}, facts=facts, target=dict(_tag("Lee", "remaining", "K1"), scope="all"))
    start = ProvenanceLedger.initialize("p", "f", text, parse_and_validate_goal(raw, "p", "f", text))
    labels = {str(i): dict(stance="ASSERT", role="STEP" if i < 2 else "TARGET_WORK") for i in range(3)}
    equations = {f"E{i}": dict(inputs=refs.split(), unit="coin", modeling="SUPPORTED",
                                meaning=dict(entity="Lee", attribute="count", state="spent" if i < 3 else "remaining"))
                 for i, refs in enumerate(["F2 F1", "F1 UNKNOWN", "E1", "F1 E2"])}
    def submit(message):
        return start.commit_message("student", message, dict(labels=labels, equations=equations))[0]

    ok = submit("(1/3)*90, X=90/3=30. X=30. 90-30=60.")
    assert [n.parents for n in ok.available] == [("F1", "F2"), ("F1", "D1")]
    assert not submit("(1/3)*90, X=90/2=45. X=45. 90-45=45.").available
    assert not submit("(1/3)*90, X=90/3=30. 30=30. 90-30=60.").last_support


def test_r4_anchored_5376_substitutions_bind_to_the_correct_second_semester_facts():
    def marks(state, unit="mark", attribute="marks"):
        return _tag("Eva", state, unit, attribute)

    target = marks("total")
    _anchored_attempt(_marks().problem, [
        None, None, marks("math", "K1", "difference"), marks("arts", "K1", "difference"),
        dict(marks("science", "1"), scales="F8"), marks("math_second", "K1"),
        marks("arts_second", "K1"), marks("science_second", "K1"),
    ], target, [
        ("M1 = M2 + 10 = 80 + 10 = 90", "F6 F3", marks("math_first")),
        ("A1 = A2 - 15 = 90 - 15 = 75", "F7 F4", marks("arts_first")),
        ("S1 = S2 - (1/3) * S2 = 90 - (1/3) * 90 = 90 - 30 = 60", "F8 F5 F8", marks("science_first")),
        ("90 + 75 + 60 = 225", "E0 E1 E2", marks("first")),
        ("80 + 90 + 90 = 260", "F6 F7 F8", marks("second")),
        ("225 + 260 = 485", "E3 E4", target),
    ], 485, scope="F3,F4,F5,F6,F7,F8", kinds={"K1": "mark"})


def test_r4_anchored_4041_fraction_of_the_remainder():
    problem = ("A boy has 12 oranges. He gives one-third of this number to his brother, one-fourth "
               "of the remainder to his friend and keeps the rest for himself. How many does his friend get?")
    target = _tag("boy", "given_to_friend", "orange")
    _anchored_attempt(problem, [
        _tag("boy", "initial", "orange"), _tag("boy", "given_to_brother", "1"),
        _tag("boy", "given_to_friend", "1"),
    ], target, [
        ("12 / 3 = 4", "F1 F2", _tag("boy", "given_to_brother", "orange")),
        ("12 - 4 = 8", "F1 E0", _tag("boy", "remaining", "orange")),
        ("8 / 4 = 2", "E1 F3", target),
    ], 2)


def test_r5_both_single_prices_and_pair_price_have_their_own_source_context():
    from v2_overnight.goal_spec import problem_anchors

    facts = problem_anchors(_bracelets().problem)["facts"]
    for i, snippet in enumerate(("$[5] each and", "[two] for $8", "two for $[8]", "with [30] bracelets",
                                 "made $[60]", "$[5] each, how"), 1):
        assert snippet in facts[f"F{i}"]["context"]


def test_r4_anchored_4815_distinct_pair_and_single_sales():
    def sales(state, unit, attribute="count"):
        return _tag("Zayne", state, unit, attribute)

    target = sales("total", "USD", "revenue")
    _anchored_attempt(_bracelets().problem, [
        sales("single", "USD/bracelet", "price"), sales("pair", "bracelet/pair"),
        sales("pair", "USD/pair", "price"), sales("initial", "bracelet"),
        sales("single", "USD", "revenue"), None,
    ], target, [
        ("60 / 5 = 12", "F5 F1", sales("single", "bracelet")),
        ("30 - 12 = 18", "F4 E0", sales("remaining", "bracelet")),
        ("18 / 2 = 9", "E1 F2", sales("remaining", "pair")),
        ("9 * 8 = 72", "E2 F3", sales("pair", "USD", "revenue")),
        ("60 + 72 = 132", "F5 E3", target),
    ], 132, scope="F1,F2,F3,F4,F5")


@pytest.mark.parametrize("subtotal", [True, False])
def test_r4_anchored_5224_correct_answer_requires_the_subtotal(subtotal):
    def weight(state, unit="lb"):
        return _tag("statue", state, unit, "weight")

    target = weight("each", "lb/statue")
    work = [("10 + 18 + 22 = 50", "F3 F4 F6", weight("accounted"))] if subtotal else []
    proof = _anchored_attempt(_statues().problem, [
        None, weight("initial"), weight("first"), weight("second"),
        _tag("statue", "remaining", "statue"), weight("discarded"),
    ], target, work + [
        ("80 - 50 = 30", "F2 E0" if subtotal else "F2 UNKNOWN", weight("remaining")),
        ("30 / 2 = 15", "E1 F5" if subtotal else "E0 F5", target),
    ], 15, scope="F2,F3,F4,F5,F6", expected="C" if subtotal else "Unknown_label")
    if not subtotal:
        assert any(reason == "UNRESOLVED_INPUT" for _, reason in proof["binding_failures"])


def _price_inventory():
    single = dict(_tag("bracelet", "single", "USD", "price"), per="K1")
    return dict(kinds={"K1": "bracelet"}, facts=dict(
        F1=single, F2=_tag("bracelet", "bundle", "K1"),
        F3=dict(_tag("bracelet", "bundle", "USD", "price"), per="K1", per_count="F2"),
        F4=_tag("Zayne", "initial", "K1"), F5=_tag("Zayne", "single_price_sales", "USD", "revenue"),
        F6=single.copy()), target=dict(_tag("Zayne", "total", "USD", "revenue"), scope="all"))


def test_explicit_price_bases_preserve_repeated_anchors_and_bundle_provenance():
    problem, wire = _bracelets().problem, _price_inventory()
    goal = parse_and_validate_goal(wire, "p", "f", problem)
    assert wire == _price_inventory()
    assert [q.unit for q in goal.facts] == [
        "USD/bracelet", "bracelet", "USD/pair", "bracelet", "USD", "USD/bracelet", "bracelet/pair"]
    first, second = goal.facts[0], goal.facts[5]
    assert first.span != second.span and first.quote == second.quote == "5"
    assert all(problem[slice(*q.span)] == q.quote for q in goal.facts)
    assert goal.facts[-1].assumption_ancestry == ("bracelet/pair",)
    assert not any(q.assumption_ancestry for q in goal.facts[:-1])


@pytest.mark.parametrize("key,unit", [("F1", "USD/pair"), ("F3", "USD/bracelet"), ("F6", "USD/bottle")])
def test_explicit_price_basis_cannot_be_overridden(key, unit):
    from v2_overnight.schemas import validate_problem_inventory_detailed

    wire = _price_inventory()
    wire["facts"][key]["unit"] = unit
    error = validate_problem_inventory_detailed(wire, _bracelets().problem)
    assert error["codes"] == ["INVALID_UNIT"] and error["error_path"] == f"facts.{key}.unit"


@pytest.mark.parametrize("old,new,key", [
    ("$5 each and", "$5 each month and", "F1"), ("$8.", "$8 each.", "F3"),
    ("two for", "two sold for", "F3"), ("selling bracelets", "selling bottles", "F6"),
])
def test_price_shorthand_abstains_on_ambiguous_or_unrelated_units(old, new, key):
    problem = _bracelets().problem.replace(old, new)
    # With no declared basis the compiler cannot synthesize a price from prose.
    raw = _price_inventory()
    raw["facts"][key].pop("per")
    raw["facts"][key].pop("per_count", None)
    goal = parse_and_validate_goal(raw, "p", "f", problem)
    if new == "$8 each.":
        assert goal.target_status == "unresolved"
    else:
        assert next(q for q in goal.facts if q.fact_id == key).unit == "USD"


def test_explicit_proportions_are_dimensionless_and_diagnose_wrong_units():
    from v2_overnight.goal_spec import problem_anchors
    from v2_overnight.schemas import validate_problem_inventory_detailed

    problem = "Lee counts 30 crows and 60% more hawks than crows. How many birds?"
    raw = dict(facts=dict(F1=_tag("Lee", "crows", "bird"), F2=_tag("Lee", "more", "bird")),
               target=dict(_tag("Lee", "total", "bird"), scope="all"))
    anchors = problem_anchors(problem)
    assert anchors["facts"]["F2"]["allowed_units"] == ["1"]
    assert anchors["facts"]["F2"]["value"] == "3/5"
    rejected = validate_problem_inventory_detailed(raw, problem, anchored=True)
    assert rejected["retryable"] and rejected["codes"] == ["INVALID_UNIT"]
    assert rejected["error_path"] == "facts.F2.unit"
    raw["facts"]["F2"]["unit"] = "1"
    assert validate_problem_inventory_detailed(raw, problem, anchored=True)["ok"]
    text = "Lee paid 3/5 as much for food, 2/5 of savings for rent and 1/4 less for books."
    assert all(f["allowed_units"] == ["1"] for f in problem_anchors(text)["facts"].values())


@pytest.mark.parametrize("phrase", [
    "1/2 cup", "3/4 mile", "3/4 of a gallon", "1/3 marks less", "$1/2 more", "$0.50 each", "0.2 more",
])
def test_measured_fractions_and_decimals_do_not_gain_free_scalar_units(phrase):
    from v2_overnight.goal_spec import problem_anchors

    assert "allowed_units" not in problem_anchors(f"Lee used {phrase}.")["facts"]["F1"]


def test_compound_cardinals_are_single_anchors_and_no_partial_multiplier_is_licensed():
    from v2_overnight.goal_spec import problem_anchors, word_number_spans

    text = "Thirteen, nineteen, twenty, thirty-one, FORTY two, fifty-three times, ninety-nine."
    readings = [(text[a:b], value) for a, b, value in word_number_spans(text)]
    assert readings == [("Thirteen", "13"), ("nineteen", "19"), ("twenty", "20"),
                        ("thirty-one", "31"), ("FORTY two", "42"), ("fifty-three", "53"),
                        ("ninety-nine", "99")]
    anchors = problem_anchors(text)["facts"].values()
    assert [(f["quote"], f["value"]) for f in anchors if f["kind"] == "EXPLICIT"] == readings
    assert not any(f["kind"] == "LINGUISTIC" for f in anchors)
    assert not list(word_number_spans("minus twenty-one, three hundred and forty-two, one-third."))


@pytest.mark.parametrize("coin,plural,amount", [
    ("penny", "pennies", 1), ("nickel", "nickels", 5), ("dime", "dimes", 10), ("quarter", "quarters", 25),
])
def test_coin_counts_are_not_cash_until_converted(coin, plural, amount):
    from v2_overnight.math_core import convert

    fact, target = _tag("Lee", "initial", coin), _tag("Lee", "total", "cent")
    conversion = f"P_{coin.upper()}_CENT"
    answer = 20 * amount
    proof = _anchored_attempt(f"Lee has twenty {plural}. How many cents?", [fact], target,
                              [(f"20*{amount}={answer}", f"F1 {conversion}", target)], answer)
    assert convert(20, plural, "cent") == answer
    assert proof["support"]["parents"] == ["F1", conversion]
    assert not proof["support"]["assumption_ancestry"]


def test_coin_to_dollar_bridge_alias_uses_a_single_conversion_source():
    from v2_overnight.goal_spec import problem_anchors

    problem = "Lee has twenty dimes. How many dollars?"
    assert set(problem_anchors(problem)["physical"]) == {"P_DIME_CENT", "P_CENT_USD"}
    target = _tag("Lee", "total", "USD")
    proof = _anchored_attempt(problem, [_tag("Lee", "initial", "dime")], target, [
        ("20*10=200", "F1 P_DIME_CENT", _tag("Lee", "converted", "cent")),
        ("200/100=2", "E0 P_DOLLAR_CENT", target),
    ], 2)
    assert proof["support"]["contributions"] == {"F1": 1, "P_DIME_CENT": 1, "P_CENT_USD": 1}
    for text in ("One-quarter of $60.", "A quarter of the money.", "A quarter hour costs $10."):
        assert "P_QUARTER_CENT" not in problem_anchors(text)["physical"]


@pytest.mark.parametrize("word,n,k", [("half", 20, 2), ("one-third", 12, 3), ("1/3", 12, 3)])
def test_unit_fraction_is_a_scoped_reciprocal_not_an_addend(word, n, k):
    target = _tag("Lee", "share", "egg")
    proof = _anchored_attempt(f"Lee takes {word} of {n} eggs. How many does Lee take?",
                              [_tag("Lee", "ratio", "1"), _tag("Lee", "stock", "egg")], target,
                              [(f"{n} / {k} = {n//k}", "F2 F1", target)], n//k)
    assert proof["support"]["operation"] == "*" and proof["support"]["parents"] == ["F2", "F1"]


@pytest.mark.parametrize("factor,expression,answer", [
    ("half", "20 / 2 = 10", 10), ("half", "20 * 1/2 = 10", 10),
    ("1/4", "20 / 4 = 5", 5), ("1/4", "20 * (1/4) = 5", 5),
])
def test_anchored_fill_level_scales_one_containers_capacity(factor, expression, answer):
    problem = f"The truck holds 20 gallons. The van holds 30 gallons. The truck is {factor} full. How much is in the truck?"
    facts = [_tag("truck", "full", "gallon", "capacity"), _tag("van", "full", "gallon", "capacity"),
             dict(_tag("truck", "current", "1", "fill_level"), scales="F1", role="fill")]
    target = _tag("truck", "current", "gallon", "volume")
    proof = _anchored_attempt(problem, facts, target, [(expression, "F1 F3", target)], answer, kinds={}, scope="F1,F3")
    assert proof["support"]["operation"] == "*"
    assert proof["support"]["contributions"] == {"F1": 1, "F3": 1}


def test_percentage_baseline_requires_literal_whole_and_percentage():
    target = _tag("Lee", "raised", "USD", "price")
    rate = _tag("Lee", "new_factor", "1", "price")
    proof = _anchored_attempt("Lee increases $20 by 15%. What is the new price?",
                              [_tag("Lee", "base", "USD", "price"), _tag("Lee", "raise", "1", "price")],
                              target, [("100% + 15% = 115%", "P_PERCENT_BASE F2", rate),
                                       ("20 * 115% = 23", "F1 E0", target)], 23)
    assert proof["support"]["contributions"] == {"F1": 1, "F2": 1, "P_PERCENT_BASE": 1}


@pytest.mark.parametrize("expr", ["1 + 15% = 115%", "100% + 0.15 = 115%", "100% * 15% = 15%"])
def test_percent_whole_is_not_a_free_one(expr):
    target = _tag("Lee", "total", "1")
    inventory = dict(facts={"F1": _tag("Lee", "factor", "1")}, target=dict(target, scope="all"))
    text = "Lee gets 15% more. What percentage?"
    goal = parse_and_validate_goal(inventory, "p", "f", text)
    ledger = ProvenanceLedger.initialize("p", "f", text, goal)
    child, _ = ledger.commit_message("student", expr, dict(
        labels={"0": dict(stance="ASSERT", role="STEP")},
        equations={"E0": dict(inputs=["P_PERCENT_BASE", "F1"], modeling="SUPPORTED", unit="1",
                              meaning=dict(entity="Lee", attribute="count", state="total"))}))
    assert child.binding_failures == ((0, "UNSCOPED_CONSTANT"),) and not child.available


@pytest.mark.parametrize("problem,left,right,result,expr,answer", [
    ("Lee uses 5 packs at $2 each. How much?", "pack", "USD/pack", "USD",
     "5 packs * $2 each = 5 * 2 = $10", 10),
    ("Lee buys 5 packs of tuna at $2 each. How much?", "pack", "USD/pack", "USD",
     "5 packs of tuna * $2 each = 5 * 2 = $10", 10),
    ("Lee buys 4 bottles of water at $1.5 each. How much?", "bottle", "USD/bottle", "USD",
     "4 bottles of water * $1.5 each = 4 * 1.5 = $6", 6),
    ("Lee takes 3 tablets per day, 5 days per week. How many per week?", "tablet/day", "day/wk", "tablet/wk",
     "3 * 5 = 15", 15),
    ("Lee uses 5 oz per minute for 120 minutes. How many ounces?", "oz/min", "min", "oz",
     "5 oz/min * 120 min = 600", 600),
    ("Lee uses 4 pieces per setting. Each piece weighs 3 ounces. How many ounces per setting?",
     "piece/setting", "oz/piece", "oz/setting", "4 * 3 = 12", 12),
    ("Lee uses 4 pieces per setting at 3 ounces per piece. How many ounces per setting?",
     "piece/setting", "oz/piece", "oz/setting", "4 * 3 = 12", 12),
    ("Lee earns forty cents for each label and sells 3 labels. How many cents?",
     "cent/label", "label", "cent", "40 * 3 = 120", 120),
])
def test_complete_typed_rate_products(problem, left, right, result, expr, answer):
    target = _tag("Lee", "total", result)
    _anchored_attempt(problem, [_tag("Lee", "first", left), _tag("Lee", "second", right)],
                      target, [(expr, "F1 F2", target)], answer)


def test_missing_denominator_cannot_be_inferred_from_the_desired_result():
    facts = {"F1": _tag("Lee", "first", "piece/setting"), "F2": _tag("Lee", "second", "oz")}
    raw = dict(facts=facts, target=dict(_tag("Lee", "total", "oz/setting"), scope="all"))
    for sentence in ("The packet weighs 3 ounces.", "Each tray weighs 3 ounces."):
        goal = parse_and_validate_goal(raw, "p", "f", f"Lee uses 4 pieces per setting. {sentence} How heavy?")
        assert goal.facts[1].unit == "oz"


def test_quantity_before_a_unit_price_is_not_a_bundle_size():
    facts = [_tag("Lee", "bought", "K1"), dict(_tag("Lee", "price", "USD"), per="K1")]
    target = _tag("Lee", "total", "USD")
    kinds = {"K1": "bun"}
    for cue in (" each", " apiece", " per bun", "/bun"):
        text = f"Lee buys 10 buns for $0.1{cue}. How many dollars did Lee spend?"
        _anchored_attempt(text, facts, target, [("10 * 0.1 = 1", "F1 F2", target)], 1, kinds=kinds)
    raw = dict(kinds=kinds, facts=dict(F1=facts[0], F2=facts[1]), target=dict(target, scope="all"))
    for suffix in ("", " per pair", " each pair", ". Lee eats some each day"):
        problem = f"Lee buys 10 buns for $8{suffix}. How many dollars?"
        assert parse_and_validate_goal(raw, "p", "f", problem).target_status == "unresolved"
    facts[1]["per_count"] = "F1"
    assert parse_and_validate_goal(raw, "p", "f", text).target_status == "unresolved"


def test_mixed_physical_aliases_keep_bundle_and_equal_share_obligations():
    text = "Lee sells 18 cups, two cups for $8. How many dollars?"
    kinds = {"K1": "cup"}
    facts = [_tag("Lee", "stock", "K1"), _tag("Lee", "size", "cup"),
             dict(_tag("Lee", "offer", "USD", "price"), per="K1", per_count="F2")]
    total = _tag("Lee", "total", "USD")
    _anchored_attempt(text, facts, total, [("18/2*8=72", "F1 F2 F3", total)], 72, kinds=kinds)
    _anchored_attempt(text, facts, total, [("18*8=144", "F1 F3", total)], 144, kinds=kinds,
                      expected="CENSORED_EARLY_STOP")
    del facts[2]["per_count"]
    raw = dict(kinds=kinds, facts=dict(zip(("F1", "F2", "F3"), facts)), target=dict(total, scope="all"))
    assert parse_and_validate_goal(raw, "p", "f", text).target_status == "unresolved"
    raw["facts"]["F2"] = {"use": False}
    for scope in ("all", "F1,F3"):
        raw["target"]["scope"] = scope
        for price in (text, text.replace("two cups", "two")):
            assert parse_and_validate_goal(raw, "p", "f", price).target_status == "unresolved"
    raw["facts"]["F2"] = dict(facts[1], use=False)
    raw["facts"]["F3"].pop("per")
    assert parse_and_validate_goal(raw, "p", "f", text).target_status == "unresolved"

    text = ("A set of 3 cups weighs 12 pounds. The first cup weighs 4 pounds. "
            "The remaining 2 cups have the same weight. How much does each weigh?")
    facts = [_tag("cups", "total", "K1"), dict(_tag("set", "initial", "lb", "weight"), role="stock"),
             dict(_tag("first_cup", "final", "lb", "weight"), role="member"), _tag("rest", "total", "cup")]
    target = _tag("cup", "final", "lb", "weight")
    work = [("12-4=8", "F2 F3", _tag("rest", "total", "lb", "weight")), ("8/2=4", "E0 F4", target)]
    _anchored_attempt(text, facts, target, work, 4, kinds=kinds, equal_share=["F1", "F4", "Q2"])


def test_share_needs_a_full_balance_and_can_identify_members_by_printed_state():
    from v2_overnight.schemas import build_schema_retry_instruction, validate_problem_inventory_detailed

    text = ("Three blocks weigh 12 pounds. The first block weighs 4 pounds. "
            "The remaining two blocks have equal weight. How much does each weigh?")
    facts = [_tag("set", "total", "K1"), dict(_tag("set", "initial", "lb", "weight"), role="stock"),
             dict(_tag("block", "first", "lb", "weight"), role="member"), _tag("block", "remaining", "K1")]
    target = _tag("block", "remaining", "lb", "weight")
    kinds, ids = {"K1": "block"}, ["F1", "F4", "Q2"]
    work = [("12 - 4 = 8", "F2 F3", _tag("rest", "total", "lb", "weight")), ("8 / 2 = 4", "E0 F4", target)]
    _anchored_attempt(text, facts, target, work, 4, kinds=kinds, equal_share=ids)
    for scope, links in (("all", ids[1:]), ("F4", ids), ("F1,F4", ids)):
        raw = dict(kinds=kinds, facts={f"F{i}": f for i, f in enumerate(facts, 1)},
                   target=dict(target, scope=scope, equal_share=links))
        error = validate_problem_inventory_detailed(raw, text)
        assert error["error_path"] == "target.equal_share"
    hint = build_schema_retry_instruction("problem_inventory", error["codes"], path=error["error_path"])
    assert "total_count_F" in hint and "member" in hint and 'scope "all"' in hint


def test_count_basis_requires_an_actual_partition_and_equal_shares():
    facts = [_tag("blocks", "total", "K1"), dict(_tag("stone", "initial", "lb", "weight"), role="stock"),
             dict(_tag("block_1", "final", "lb", "weight"), role="member"), _tag("remaining_blocks", "total", "K1")]
    share = dict(kinds={"K1": "block"}, equal_share=["F1", "F4", "Q2"])
    target = _tag("remaining_block", "final", "lb", "weight")
    for count, relation, ok in [(3, "same weight", True), (4, "same weight", False),
                                (3, "different weights", False), (3, "same color", False)]:
        problem = (f"A set of {count} blocks weighs 12 pounds. The first weighs 4 pounds. "
                   f"The remaining 2 blocks have the {relation}. How much does each weigh?")
        work = [("12 - 4 = 8", "F2 F3", _tag("remaining_blocks", "total", "lb", "weight")),
                ("8 / 2 = 4", "E0 F4", target)]
        if relation != "same weight":
            raw = dict(kinds=share["kinds"], facts={f"F{i}": f for i, f in enumerate(facts, 1)},
                       target=dict(target, scope="all", equal_share=share["equal_share"]))
            assert parse_and_validate_goal(raw, "p", "f", problem).target_status == "unresolved"
            continue
        proof = _anchored_attempt(problem, facts, target, work, 4, **share,
                                  expected="C" if ok else "CENSORED_EARLY_STOP")
        if ok:
            assert proof["support"]["basis_links"] == [["F1", "F4"]]
        else:
            assert "UNIT" in dict(proof["binding_failures"]).values()


@pytest.mark.parametrize("measurement,cue,licensed", [
    ("writing the letters", "Each regular letter takes 20 minutes", True),
    ("writing all the letters", "Each regular letter takes 20 minutes", False),
    ("writing the letters", "Each regular letter takes 10 minutes", False),
    ("writing the letters", "Each regular postcard takes 20 minutes", False),
    ("writing the letters", "Since each regular letter takes 20 minutes", True),
    ("writing the letters", "Because each regular letter takes 20min", True),
    ("writing the letters", "Given that each regular letter takes 20 minutes", True),
    ("writing the letters", "Not each regular letter takes 20 minutes", False),
    ("writing the letters", "If each regular letter takes 20 minutes", False),
    ("writing the letters", "Since each long letter takes 20 minutes", False),
    ("writing the letters", "Since each regular letter takes 20 hours", False),
    ("writing the letters", "Since each regular letter takes 10 minutes", False),
    ("writing all the letters", "Since each regular letter takes 20 minutes", False),
])
def test_one_period_and_per_item_shorthand_needs_matching_source_and_statement(measurement, cue, licensed):
    _recurring_letters(measurement, cue, "regular_letters", "pages_per_regular_letter", licensed)


@pytest.mark.parametrize("duration_state,step_state,licensed", [
    ("regular letter", "pages per regular letter", True),
    ("regular-letter", "regular letter pages", True),
    ("time_per_regular_letter", "pages-per-letter", True),
    ("regular letters", "pages per long letter", False),
    ("long letters", "pages per regular letter", False),
    ("total_regular_letters", "pages per letter", False),
    ("regular letters", "pages per postcard", False),
])
def test_repeated_item_reconciles_qualifiers_without_requiring_a_wire_spelling(duration_state, step_state, licensed):
    _recurring_letters("writing the letters", "Since each regular letter takes 20 minutes",
                       duration_state, step_state, licensed)


def _recurring_letters(measurement, cue, duration_state, step_state, licensed):
    problem = (f"Lee writes a letter every 3rd day. Lee spends 20 minutes {measurement}. "
               "Lee needs 10 minutes per page. How many pages does Lee write a month?")
    target = _tag("Lee", "total", "page")
    work = [("30 / 3 = 10", "C1 F1", _tag("Lee", "regular_letters", "letter")),
            (cue + " so 20 / 10 = 2", "F2 F3", _tag("Lee", step_state, "page")),
            ("10 * 2 = 20", "E0 E1", target)]
    proof = _anchored_attempt(problem, [
        _tag("Lee", "interval", "day/letter", "frequency"),
        _tag("Lee", duration_state, "min/letter" if measurement == "writing the letters" else "min", "time"),
        _tag("Lee", "per_page", "min/page", "time"),
    ], target, work, 20, expected="C" if licensed else "CENSORED_EARLY_STOP")
    if licensed:
        assert proof["support"]["assumption_ancestry"] == ["day/month"]
    else:
        assert "UNIT" in dict(proof["binding_failures"]).values()


@pytest.mark.parametrize("first,second,ok", [
    ("box_1", "box_2", True), ("first_box", "second_box", True), ("Box1", "box2", True),
    ("box 1", "second box", True), ("first_box", "box1", False), ("box01", "box_1", False),
    ("box1", "box9", False), ("box_1", "crate_2", False), ("box1", "packing_waste", False),
    ("box1", "remaining_boxes", False), ("box1", "boxes", False), ("box1", "imaginary_box", False),
    ("red_box", "blue_box", True),
])
def test_partition_uses_distinct_individuals_not_one_label_convention(first, second, ok):
    problem = ("A set of 4 boxes weighs 30 pounds. The first box weighs 4 pounds. "
               "The second box weighs 6 pounds. The remaining 2 boxes have the same weight. "
               "How much does each remaining box weigh?")
    if first == "red_box":
        problem = problem.replace("first box", "red box").replace("second box", "blue box")
    facts = [_tag("boxes", "total", "K1"), dict(_tag("shipment", "initial", "lb", "weight"), role="stock"),
             dict(_tag(first, "final", "lb", "weight"), role="member"),
             dict(_tag(second, "final", "lb", "weight"), role="member"),
             _tag("remaining_boxes", "total", "K1")]
    target = _tag("remaining_box", "final", "lb", "weight")
    work = [("4 + 6 = 10", "F3 F4", _tag("measured_boxes", "subtotal", "lb", "weight")),
            ("30 - 10 = 20", "F2 E0", _tag("remaining_boxes", "total", "lb", "weight")),
            ("20 / 2 = 10", "E1 F5", target)]
    proof = _anchored_attempt(problem, facts, target, work, 10, kinds={"K1": "box"},
                              equal_share=["F1", "F5", "Q3"], expected="C" if ok else "CENSORED_EARLY_STOP")
    if ok:
        assert proof["support"]["basis_links"] == [["F1", "F5"]]
    else:
        assert "UNIT" in dict(proof["binding_failures"]).values()


def test_conflicting_rate_statements_cannot_be_resolved_by_cherry_picking():
    from v2_overnight.provenance_ledger import _item_statement

    duration = _problem("Lee", "time", "min", "Lee spends 20 minutes writing.", "How long?",
                        [("20 minutes", "20", "min", "regular_letters")])
    source = duration.goal.facts[0]
    correct = "Since each regular letter takes 20 minutes, "
    conflict = "Each regular letter takes 10 minutes. "
    for prefix in (correct + conflict, conflict + correct):
        assert not _item_statement(prefix, ("regular", "letter"), source)


def test_bundle_requires_the_printed_size_in_the_actual_derivation():
    text = "Lee sells 18 bracelets, two for $8. How many dollars?"
    target = _tag("Lee", "total", "USD")
    facts = [_tag("Lee", "stock", "K1"), _tag("Lee", "size", "K1"),
             dict(_tag("Lee", "offer", "USD", "price"), per="K1", per_count="F2")]
    for expr, refs, n, result in [("18/2*8=72", "F1 F2 F3", 72, "C"),
                                  ("18/2*8=72", "F1 C1 F3", 72, "C"),
                                  ("18*8=144", "F1 F3", 144, "CENSORED_EARLY_STOP")]:
        _anchored_attempt(text, facts, target, [(expr, refs, target)], n, kinds={"K1": "bracelet"},
                          scope="F1,F3", expected=result)


def test_same_answer_and_sources_do_not_reverse_a_comparison():
    problem = ("Lee has 20 coins. Jo has twice as many. Mia has half their combined coins. "
               "How many more coins does Mia have than Lee?")
    target = _tag("Mia", "difference", "coin")
    facts = [_tag("Lee", "total", "K1"), dict(_tag("Jo", "total", "1"), scales="F1"),
             dict(_tag("Mia", "total", "1"), scales=["F1", "F2"])]
    work = [("20*2=40", "F1 F2", _tag("Jo", "total", "coin")),
            ("20+40=60", "F1 E0", _tag("both", "total", "coin")),
            ("60/2=30", "E1 F3", _tag("Mia", "total", "coin")), ("40-30=10", "E0 E2", target)]
    proof = _anchored_attempt(problem, facts, target, work, 10, kinds={"K1": "coin"},
                              ordered_difference=["F3", "F1"], expected="CENSORED_EARLY_STOP")
    assert "ENTITY" in dict(proof["binding_failures"]).values()


def test_comparison_uses_subjects_of_rates_and_preserves_compound_modifiers():
    problem = ("Jo gets 3 points per Mars bar. Lee gets 2 points per candy. "
               "Jo eats 4 Mars bars and Lee eats 6 candies. How many more points does Jo have?")
    facts = [dict(_tag("Jo", "rate", "K1"), per="K2"), dict(_tag("Lee", "rate", "K1"), per="K3"),
             _tag("Jo", "total", "K2"), _tag("Lee", "total", "K3")]
    target = _tag("Jo", "difference", "point")
    work = [("4*3=12", "F3 F1", _tag("Jo", "total", "point")),
            ("6*2=12", "F4 F2", _tag("Lee", "total", "point"))]
    kinds = {"K1": "point", "K2": "Mars_bar", "K3": "candy"}
    for refs, expected in (("E0 E1", "C"), ("E1 E0", "CENSORED_EARLY_STOP")):
        _anchored_attempt(problem, facts, target, work + [("12-12=0", refs, target)], 0,
                          kinds=kinds, ordered_difference=["F3", "F4"], expected=expected)
    raw = dict(kinds=kinds, facts={f"F{i}": f for i, f in enumerate(facts, 1)},
               target=dict(target, unit="K1", scope="all"))
    assert parse_and_validate_goal(raw, "p", "f", problem).facts[0].unit == "point/mars_bar"


def test_shared_transfer_is_counted_once_per_balance_and_never_twice_in_one():
    problem = ("Jo has 20 coins, 5 more than Lee. Jo gives Lee 12 coins. "
               "How many more coins does Lee have now?")
    target = _tag("Lee", "difference", "coin")
    facts = [_tag("Jo", "initial", "K1"), dict(_tag("Lee", "initial", "K1"), role="offset"),
             _tag("Jo", "given", "K1")]
    work = [("20-5=15", "F1 F2", _tag("Lee", "initial", "coin")),
            ("15+12=27", "E0 F3", _tag("Lee", "after", "coin")),
            ("20-12=8", "F1 F3", _tag("Jo", "after", "coin"))]
    proof = _anchored_attempt(problem, facts, target, work + [("27-8=19", "E1 E2", target)], 19,
                              kinds={"K1": "coin"}, ordered_difference=["F2", "F1"])
    assert proof["support"]["contributions"] == {"F1": 2, "F2": 1, "F3": 2}
    bad = _anchored_attempt(problem, facts, target, work + [("27+12=39", "E1 F3", target)], 39,
                            kinds={"K1": "coin"}, expected="CENSORED_EARLY_STOP")
    assert "DUPLICATE_SOURCE" in dict(bad["binding_failures"]).values()
