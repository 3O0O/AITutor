"""Synthetic public ledger positives and falsifiers. No pilot text or labels."""
from fractions import Fraction

import pytest

from .fidelity import valid
from .request_contract import extract_request
from .test_semantic_families import compiled, discover
from .english_edit import _guards


CASES = [
    ("June had 32 pencils. She sold 9 pencils and then bought 4 more pencils. How many pencils does June have left?",
     "32 - 9 + 4", "int", 27),
    ("Jon started with 8 apples. He bought 12 apples. Then he gave away 6 apples. How many apples are left?",
     "8 + 12 - 6", "int", 14),
    ("Noa had 40 stickers. Noa sold 5 stickers, then received 8 stickers and lost 3 stickers. How many stickers does Noa have now?",
     "40 - 5 + 8 - 3", "int", 40),
    ("June had $50. She spent $14 on lunch and received $8. How much money does she have left?",
     "50 - 14 + 8", "real", 44),
    ("Gus had $63. Gus spent $9 on food and paid $6 for a toy. How much is left?",
     "63 - (9 + 6)", "real", 48),
    ("Mona had $50. She bought 4 books for $6 each. How much money does Mona have now?",
     "50 - 4 * 6", "real", 26),
    ("Mona had $50. She sold 4 books for $6 each. How much money does Mona have now?",
     "50 + 4 * 6", "real", 74),
    ("Mona bought 4 books for $6 each and paid with a $50 bill. How much change did Mona get back?",
     "50 - 4 * 6", "real", 26),
    ("Gus bought 6 pencils at $2 each and a book for $5. How much did Gus spend in total?",
     "6 * 2 + 5", "real", 17),
    ("Erin had $25. She then received $10 and spent $7 on snacks. How much money does Erin have left?",
     "25 + 10 - 7", "real", 28),
]


@pytest.mark.parametrize("stem,expr,domain,result", CASES)
def test_ledger_source_lowerer_both_wires_and_actions(stem, expr, domain, result):
    pair = compiled(stem, "x == " + expr, domain)
    a = pair["alignment"]
    assert a["status"] == "VERIFIED", a
    assert a["primary_result"]["answers"] == a["independent_result"]["answers"] == [result]
    paths, plans = discover(pair, stem)
    for question in [*plans[0]["terms"], *plans[0]["variants"]]:
        for action in _guards(plans, paths[:2], stem, [], question):
            for route in action["coverage_obligations"]:
                assert action["step"] in route["step_ids"][:-1]
                assert action["step"] in action["open_after"][route["route"]]


@pytest.mark.parametrize("index,before,after", [
    (0, "bought", "sold"), (0, "4 more pencils", "4 more pens"),
    (0, "June have", "Ann have"), (1, "He bought", "Jo bought"),
    (3, "received", "paid"), (3, "on lunch", "on lunch per day"),
    (3, "$14", "14"), (3, "$8", "€8"), (3, "she have", "he have"),
    (5, "each", "altogether"), (6, "sold", "bought"),
    (7, "$50", "$8"), (8, "in total", "on pencils"),
])
def test_ledger_direction_scope_and_owner(index, before, after):
    stem, expr, domain, _ = CASES[index]
    assert before in stem
    assert compiled(stem.replace(before, after), "x == " + expr, domain)["alignment"]["status"] != "VERIFIED"


def test_infeasible_overdraft_and_nonintegral_interventions():
    request = extract_request(CASES[3][0])
    assert not valid(request, dict(request.facts, first_flow=Fraction(56)))
    assert not valid(request, dict(request.facts, second_flow=Fraction(3, 200)))
    sale = extract_request(CASES[6][0])
    assert not valid(sale, dict(sale.facts, item_count=Fraction(3, 2)))
    stock = extract_request(CASES[0][0])
    assert not valid(stock, dict(stock.facts, first_flow=Fraction(35)))

@pytest.mark.parametrize("index", [0, 3, 7, 8])
def test_full_ledger_patch_and_receipt(index):
    from . import port
    from .bounded import propose, replay
    from .replay_mtb import StubTokenizer

    stem, expr, domain, _ = CASES[index]
    paths, plans = discover(compiled(stem, "x == " + expr, domain), stem)
    context = dict(paths[0], public_stem=stem, additional_paths=paths[1:], dialogue=[])
    ledger = port.dependencies().build_ledger(
        learner_id="test", target_qid="test", target_stem=stem, cached_b="You are correct!")
    result = propose(ledger, context, StubTokenizer(), lambda *_: dict(patches=[]))
    assert result["hint"] == plans[0]["terms"][0] and result["receipt"]
    assert replay(ledger, context, [], StubTokenizer(), result["receipt"], result["hint"])
