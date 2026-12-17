"""Blind inverse controls. Only the final source veto tests receive any prose."""
import pytest

from .roundtrip_audit import JUDGMENTS, audit, entity_ids, structural
from .sealed_projection import back_packet, parse_projection, projection_question, validate_back


def packet(entity, role, unit, scope, *owners, compared=False):
    ids = list(owners)
    return dict(target_entity=entity, target_role=role, target_unit=unit, scope=scope,
                owners=ids, comparands=ids.copy() if compared else [])


def test_recorded_questions():
    recorded = {
        564: (packet("water", "used_each_week", "ounces", "weekly", "e7efa869d"),
              "What is the water used each week in ounces for e7efa869d?"),
        714: (packet("bushes", "needed", "bushes", "general", "e2a6118aa"),
              "What is the needed bushes in bushes for e2a6118aa generally?"),
        715: (packet("mushrooms", "total_picked", "count", "general", "e29e0df09"),
              "What is the total_picked count of mushrooms in general for e29e0df09?"),
        691: (packet("flamingoes", "needed", "count", "general", "e0f526341"),
              "What is the needed count of flamingoes in general for e0f526341?"),
        707: (packet("flights_of_stairs", "total_walked", "flights", "daily", "eea07c757"),
              "What is the total_walked flights_of_stairs in daily for eea07c757?"),
    }
    for key, (candidate, text) in recorded.items():
        expected = {k: v.replace("_", " ") if isinstance(v, str) else v
                    for k, v in candidate.items()}
        assert parse_projection(text, candidate) == expected, key


@pytest.mark.parametrize("body", [
    "total in ounces for e12345678 weekly",                # no entity
    "water in ounces for e12345678 weekly",                # no role
    "total water for e12345678 weekly",                    # no unit
    "total water in pounds for e12345678 weekly",
    "total water in ounces weekly",                        # owner omitted
    "total water in ounces for e12345679 weekly",
    "total water in ounces for e1234567 weekly",           # truncated ID
    "total water in ounces for E12345678 weekly",
    "total water in ounces for e12345678 and e12345679 weekly",
    "total water in ounces for e12345678 and e12345678 weekly",
    "total water in ounces for e12345678",                 # no weekly scope
    "total water in ounces for e12345678 daily",
    "total water in ounces for e12345678 every weekend",
    "total water in ounces for e12345678 weekly after payment",
    "total water in ounces for e12345678 weekly or monthly",
    "total water in ounces for e12345678 weekly if 30 are left",
    "total water in ounces for e12345678 weekly v0 = p0",
    "total water in ounces for e12345678 weekly not daily",
    "total water in ounces for e12345678 weekly.",
])
def test_missing_or_spurious_slot(body):
    with pytest.raises(ValueError, match="F3"):
        parse_projection("What is the " + body + "?",
                         packet("water", "total", "ounces", "weekly", "e12345678"))


@pytest.mark.parametrize("form", [
    "weekly", "each week", "per week", "daily", "each_day", "per day",
    "monthly", "each month", "per_month", "yearly", "every year",
])
def test_period_aliases_are_symmetric(form):
    period = form.replace("_", " ").split()[-1]
    frequency = {"day": "daily", "week": "weekly", "month": "monthly",
                 "year": "yearly"}.get(period, period)
    for claim, surface in ((frequency, form), (form.replace(" ", "_"), frequency)):
        parsed = parse_projection(f"What is the total rainfall in inches {surface}?",
                                  packet("rainfall", "total", "inches", claim))
        assert parsed["scope"] == claim.replace("_", " ")


def test_calendar_requires_exact_coordinate():
    p = packet("visits", "total", "visits", "p7")
    assert parse_projection("What is the total visits in p7?", p)["scope"] == "p7"
    for form in ("", " p6", " P7", " p70", " 2004", " p7 and p6", " in general"):
        with pytest.raises(ValueError):
            parse_projection(f"What is the total visits{form}?", p)


A, B = "edc64d389", "e161b5245"


@pytest.mark.parametrize("word,first,second", [
    ("more", A, B), ("fewer", B, A), ("less", B, A),
])
def test_directed_comparison_and_reversal(word, first, second):
    p = packet("marbles", word, "count", "general", A, B, compared=True)
    text = f"How many {word} marbles does {first} have than {second}?"
    assert parse_projection(text, p)["comparands"] == [A, B]
    with pytest.raises(ValueError):
        parse_projection(f"How many {word} marbles does {second} have than {first}?", p)
    stem = "Mabel has 7 marbles. Amanda has 3 marbles. How many more marbles does Mabel have than Amanda?"
    assert set(entity_ids(stem)) == {A, B}
    wire = dict(target_entity="marbles", target_role=word, target_unit="count",
                slots=dict(owners=[A, B], comparands=[A, B], scope="general"),
                equations=["gap = p0 - p1"], requested="gap", constraints=[])
    assert audit(stem, wire, text, dict.fromkeys(JUDGMENTS, True))["structural"]


def test_owner_multiset_and_exact_subtraction():
    p = packet("marbles", "difference", "count", "general", A, B, compared=True)
    prefix = "What is the difference number of marbles for "
    assert parse_projection(prefix + f"{A} minus {B}?", p)["comparands"] == [A, B]
    for subject in (A, f"{B} minus {A}", f"{A} and {B}", f"{A} minus {B} and e23456789",
                    f"{A} minus {B} minus {A}", f"{A} plus {B}"):
        with pytest.raises(ValueError):
            parse_projection(prefix + subject + "?", p)
    unordered = dict(p, comparands=[])
    assert parse_projection(prefix + f"{B} and {A}?", unordered)["owners"] == [B, A]
    with pytest.raises(ValueError):
        parse_projection(prefix + f"{A} minus {B}?", unordered)


def test_general_omission_and_explicit_count():
    wire = dict(target_entity="tickets", target_unit="count", target_role="remaining",
                slots=dict(owners=[], comparands=[], scope="general"),
                equations=["leftover = p0 - p1"], requested="leftover", constraints=[])
    assert projection_question(wire) == "What is the remaining tickets in count?"
    stem = "A stall has 22 tickets and sells 3 tickets. How many tickets are remaining?"
    for text in ("What is the remaining count of tickets in general?",
                 "What is the remaining number of tickets generally?",
                 "How many tickets remaining?", "What is the remaining tickets?",
                 "What is the remaining tickets during general?"):
        assert audit(stem, wire, text, dict.fromkeys(JUDGMENTS, True))["projection"]["target_unit"] == "count"
    for text in ("What is the remaining tickets weekly?", "What is the remaining tickets for e12345678?",
                 "What is the remaining tickets in dollars?"):
        with pytest.raises(ValueError):
            parse_projection(text, back_packet(wire))


def test_counted_entity_is_not_the_input_measure():
    stem = ("Michael is baking a cake and needs 6 cups of flour. The only measuring cup he has is the "
            "1/4 cup. He has an 8 cup bag of flour and realizes it would be faster to measure the flour "
            "he doesn't need, take it out of the bag, and then dump the rest of the bag into the bowl. "
            "How many scoops should he remove?")
    wire = dict(target_entity="scoops", target_role="removed", target_unit="cups",
                slots=dict(owners=["ef089eaef"], comparands=[], scope="general"),
                equations=["n = (p2 - p0) / p1"], requested="n", constraints=[])
    text = "What is the removed scoops in cups for ef089eaef?"
    assert parse_projection(text, back_packet(wire))["target_unit"] == "cups"
    with pytest.raises(ValueError, match="unit projection"):
        audit(stem, wire, text, dict.fromkeys(JUDGMENTS, True))
    counted = dict(wire, target_unit="count")
    assert structural(stem, counted, projection_question(counted))


def test_shape_gate_still_precedes_transport_acceptance():
    for text, finish, count in (("What is it?", "length", 30), ("What is it?", "eos", 97),
                                ("What.?", "eos", 10), ("What? Why?", "eos", 10)):
        with pytest.raises(ValueError):
            validate_back(text, finish, count)
