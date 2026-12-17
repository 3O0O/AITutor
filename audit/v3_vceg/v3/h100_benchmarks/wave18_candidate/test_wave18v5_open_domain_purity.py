"""CPU admission witnesses with authored replies and pinned public GPU traces.

These measure compiler acceptance. They make no claim about model accuracy.
Neither the fixtures nor the test transport belongs in the release.
"""
import ast
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

import pytest

from . import open_domain
from .open_domain_screen import route, tagged_stem, untag
from .open_python_wire import CONSTANTS
from .pilot128 import GENERAL, MATH, Handles, paired
from .public_cache import PublicSpecCache, canonical
from .replay_mtb import StubTokenizer
from .roundtrip_audit import JUDGMENTS, back_packet, projection_question
from .wave3_hash import FILES
from .sealed_projection import OPERATIONS

HERE = Path(__file__).parent
YES = canonical(dict.fromkeys(JUDGMENTS, True))
STAGES = ["python", "spec", "lower", "back", "judge"]


def _pinned(name, digest):
    raw = (HERE / "fixtures" / name).read_bytes()
    assert sha256(raw).hexdigest() == digest
    return json.loads(raw)


OLD = _pinned("canary114603_public.json", "a67437e58c54e9ff5cbcd2b13997676eb22658fbc1b60db94eede3dade238649")
LIVE = _pinned("canary114647_public.json", "a304174d707e9be4bfc97321ddbc91f93fab526d5bce2f84b1bd422f36ac69c5")


@dataclass(frozen=True)
class Example:
    stem: str
    unit: str
    role: str
    scope: str
    plan: str
    equations: tuple
    python: str
    answer: int


# Separate arithmetic declarations by hand. No production relation lookup.
NOVEL = {
    "drones": Example(
        "A depot has $540 for drones. It buys 6 drones at $45 each. "
        "How many dollars are left in the budget for drones?",
        "dollars", "remaining", "after_purchase",
        "Deduct the purchase cost from the original budget.",
        ("cost = p1*p2", "cash = p0-cost"),
        "def solve(p0,p1,p2):\n    paid = p2*p1\n    unspent = p0-paid\n    return unspent", 270),
    "lanterns": Example(
        "A workshop makes 18 lanterns each morning and 9 each evening. "
        "It discards 2 defective lanterns every day. How many usable lanterns does it produce each week?",
        "lanterns", "usable", "weekly",
        "Subtract the defective items from daily production and scale to a week.",
        ("made = p0+p1", "usable = made-p2", "week = usable*7"),
        "def solve(p0,p1,p2):\n    evening = p1-p2\n    output = 7*(p0+evening)\n    return output", 175),
    "bracelets": Example(
        "A customer buys 6 bracelets at $25 each with a 20% discount. "
        "How many dollars does the customer pay for the bracelets after the discount?",
        "dollars", "price", "after_discount",
        "Multiply the list price by the fraction paid.",
        ("listed = p0*p1", "paid = listed*(1-p2/100)"),
        "def solve(p0,p1,p2):\n    price = p1-p2*p1/100\n    bill = price*p0\n    return bill", 120),
    "kayaks": Example(
        "Each of 5 sheds holds 8 kayaks. A team rents 13 kayaks and then returns 6 of them. "
        "How many kayaks remain in the sheds?",
        "kayaks", "remaining", "after_return",
        "Remove rentals from the starting stock, then add returns.",
        ("stock = p0*p1", "available = stock-p2", "final = available+p3"),
        "def solve(p0,p1,p2,p3):\n    rented = p2-p3\n    left = p1*p0-rented\n    return left", 33),
    "origami_cranes": Example(
        "A craft shop charges $58 for a package of origami cranes and a package of fans together. "
        "The package of origami cranes costs $14 more than the package of fans. "
        "How many dollars do the origami cranes cost?",
        "dollars", "price", "per_package",
        "Let x and y denote the two prices. Their sum and difference determine x.",
        ("x+y = p0", "x-y = p1"),
        "def solve(p0,p1):\n    excess = p1+p0\n    price = excess/2\n    return price", 36),
}


def _runtime():
    # Include new unregistered files too. Evidence contains historical check scripts.
    return {p.relative_to(HERE).as_posix(): p.read_text() for p in HERE.rglob("*.py")
            if not {"fixtures", "tests", "evidence"}.intersection(p.relative_to(HERE).parts)
            and not p.name.startswith("test_")}


def test_runtime_purity():
    sources = _runtime()
    assert set(FILES) <= sources.keys()
    assert set(CONSTANTS) == {0, 1, 2, 7, 10, 12, 24, 60, 100, 1000}
    phrases = (
        "red notes", "class fund", "bucket that holds", "oz of rum", "cherries per quart",
        "rose petals", "sells pastries", "p0 airplanes", "silver beads", "blue notes under red",
        "number of children", "per shower", "monthly salary", "gave her dad", "has been.*thinks",
        "same amount.*all", "at random.*percentage chance", "students on own", "jars of candy",
        "p0 racers", "p0 students", "p0 songs", "p0 gallons", "p0 kilobytes", "p0 beads",
        "p0 cherries", "p0 ounces", "kids.*cookout", "p0-day trip", "blue per red", "notes per red",
        "p0 marbles", "p0 rows", "p0 of goldfish", "p0 feet wide", "p0 cups filled", "p0 dollars",
        "p0 of .*class", "p0 life vests", "p0 photos", "p0 more marbles",
        "days a week.*monthly", "p0 more to have", "thank you cards", "contained a gift card",
        "feet wide by .*feet long.*swath", "ticket .*costs", "cups filled with .*each",
        "extravagant gift bags", "squirrels instead of rabbits", "net increase in the number of bicycles",
        "p0 gallons per hour", "width of p0 inches", "her p0 (?:young )?daughters",
        *(name.replace("_", " ") for name in NOVEL),
    )
    violations = {}
    for file, text in sources.items():
        flat = " ".join(text.casefold().replace("_", " ").split())
        hits = {s for s in phrases if s in flat}
        hits.update(re.findall(r"\b(?:_RULES|VOCAB|_OTHER)\b", text))
        # Also catch renamed story regex tables and literal p-coordinate
        # lookups in a checker, even with a previously unseen choice of noun.
        if file in {"public_relation.py", "sealed_projection.py", "roundtrip_audit.py",
                    "open_domain_screen.py", "cross_paradigm_align.py"}:
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    hits.update(re.findall(r"\bp[0-9]+\b", node.value))
        if hits:
            violations[file] = sorted(hits)
    assert not violations, violations
    assert "slots.inputs" not in open_domain.LOWER and '"inputs"' not in open_domain.LOWER


class Model:
    window = 8192
    tokenizer = StubTokenizer()
    tokenizer_sha256, config_sha256 = "a"*64, "b"*64
    prompt = staticmethod(canonical)

    def __init__(self, model_id, replies, seen):
        self.model_id, self.replies, self.seen = model_id, replies, seen

    def generate(self, prompts, cap, stops, **kwargs):
        prompt, = prompts
        system, _ = json.loads(prompt)["messages"]
        stage = next((k for k, (_, s, _) in open_domain.STAGES.items() if s == system["content"]), None)
        if stage is None:
            assert not system["content"].startswith("OPEN_")
            text = '{"patches":[]}'
        else:
            assert not stops and (self.model_id, cap) == (open_domain.STAGES[stage][0], open_domain.STAGES[stage][2])
            self.seen.append((stage, prompt.encode()))
            assert stage in self.replies
            text = self.replies[stage]
            if isinstance(text, dict):
                return [dict(text, raw=text["text"])]
        return [dict(text=text, raw=text, input_tokens=len(prompt.split()), output_tokens=len(text.split())+1,
                     finish_reason="eos")]


def _paired(stem, replies, cache, marker="ORIGINAL"):
    seen = []
    math, general = (Model(name, replies, seen) for name in (MATH, GENERAL))
    handles = Handles(GENERAL, (math, general), general, StubTokenizer())
    row = dict(key="scaffolding_generation/0", prompt_sha="c"*64, question=stem,
               text=f"Check your work {marker}.", history=[dict(user="Student", text=f"Help {marker}?")],
               teacher=f"TEACHER_{marker}", solution=f"SOLUTION_{marker}")
    core, stats = paired(row, handles, cache, "d"*64)
    return core, stats, seen


def _replies(wire, python, spec):
    return dict(python=python, spec=spec, lower=canonical(wire), back=projection_question(wire), judge=YES)


def _admit(stem, replies, expected, tmp_path):
    assert route(stem)["route"] == "open_domain"
    tagged = tagged_stem(stem)
    assert untag(tagged).encode() == stem.encode() and "⟦p0⟧" in tagged
    cache = PublicSpecCache(tmp_path / "public.sqlite")
    row, stats, seen = _paired(stem, replies, cache)
    formal = row["formal"]
    proof = formal["alignment"]
    assert row["admitted"] and proof["status"] == "VERIFIED" and formal["f3_status"] == "pass", proof
    assert [r for r, _ in seen] == STAGES
    bodies = {r: json.loads(p)["messages"][1]["content"] for r, p in seen}
    for r in ("spec", "lower", "python", "judge"):
        assert tagged in bodies[r]
    assert replies["spec"] not in bodies["python"]
    assert replies["python"] not in bodies["lower"]
    assert bodies["back"] == canonical(back_packet(formal["primary"]))
    assert formal["judgment"] == json.loads(YES)
    assert formal["independent"] == replies["python"] and proof["origins"]
    assert proof["target"] == proof["python_target"] == str(expected)
    assert proof["actual_unique"] and proof["symbolic_identity"] and proof["symmetric_poles"]
    trials = proof["perturbations"]
    assert len({canonical(t["inputs"]) for t in trials}) >= 3
    for t in trials:
        assert t["target"] == t["python_target"] != str(expected)
        assert t["unique"] and t["sensitivity"]
        assert [k for k, v in t["inputs"].items() if v != proof["actual_inputs"][k]] == [t["occurrence"]]
    assert {t["occurrence"] for t in trials} == set(proof["free_dependencies"])
    warm, second, again = _paired(stem, {}, cache)
    assert canonical(row).encode() == canonical(warm).encode() and not again
    assert stats["cache_hits"] == 0 and second["cache_hits"] == second["cache_lookups"] == 5
    return formal


def _novel_wire(noun):
    case = NOVEL[noun]
    wire = dict(target_entity=noun, target_unit=case.unit, target_role=case.role,
                slots=dict(owners=[], comparands=[], scope=case.scope),
                equations=list(case.equations), requested=case.equations[-1].split()[0], constraints=[])
    if noun == "origami_cranes":
        wire.update(unknowns=dict(x="rational", y="rational"), requested="x")
    return wire


@pytest.mark.parametrize("noun", NOVEL)
def test_novel_noun_admission(noun, tmp_path):
    case = NOVEL[noun]
    replies = _replies(_novel_wire(noun), case.python, case.plan)
    formal = _admit(case.stem, replies, case.answer, tmp_path)
    if noun == "origami_cranes":
        assert formal["alignment"]["elimination"]["bidirectional"]
        assert formal["alignment"]["witness"] == {"x": "36", "y": "22"}


@pytest.mark.parametrize("number,answer", [("368", 10), ("564", 9240), ("416", 8)])
def test_live_114647_wire_replay(number, answer, tmp_path):
    key, = [k for k in LIVE["stages"] if k.endswith("/" + number)]
    saved = LIVE["stages"][key]
    stem = OLD[key]["stem"]
    assert sha256(stem.encode()).hexdigest() == saved["stem_sha256"]
    wire = json.loads(saved["lower"]["text"])
    # Only slots change. Drop the v4 table, omit optional nonessential or
    # invalid intents, and supply the missing named query owner on 416.
    del wire["slots"]["inputs"]
    if number in {"564", "416"}:
        del wire["slots"]["operation"]
    if number == "416":
        assert wire["slots"]["owners"] == []
        wire["slots"]["owners"] = ["e24b6bef2"]
    replies = _replies(wire, saved["python"]["text"], saved["spec"]["text"])
    formal = _admit(stem, replies, answer, tmp_path)
    original = json.loads(saved["lower"]["text"])
    for k in set(original) - {"slots"}:
        assert formal["original_lower"][k] == original[k]
    assert formal["specification"] == saved["spec"]["text"]


def test_reverse_prompt_and_full_cache_key_noninterference(tmp_path):
    base = NOVEL["drones"]
    wire = _novel_wire("drones")
    observations = []
    for i in range(2):
        marker = "SENTINEL" if i else "ORIGINAL"
        question = "STEM_SENTINEL $540 6 $45?" if i else base.stem
        peer = base.python.replace("paid", "PEER_SENTINEL") if i else base.python
        if i:
            wire = json.loads(canonical(wire).replace("cost", "NAME_SENTINEL"))
        cache = PublicSpecCache(tmp_path / f"{i}.sqlite")
        row, _, seen = _paired(question, _replies(wire, peer, "PLAN_" + marker), cache, marker)
        assert row["admitted"] is (i == 0)
        prompt = dict(seen)["back"]
        assert marker.encode() not in prompt
        with sqlite3.connect(cache.path) as db:
            key, = db.execute("SELECT public_prompt_sha256,model_id,tokenizer_sha256,role,"
                              "decode_params_sha256 FROM specs WHERE role='open/back'").fetchall()
        assert key[0] == sha256(prompt).hexdigest()
        observations.append((prompt, key))
    assert observations[0] == observations[1]


# A v3 dictionary return cannot prove a v5 admission. Also challenge the
# scalar interface by exposing its original target without changing a single
# assignment, equation, constraint or occurrence. Explicitly supply new slots.
BAD = {
    "831": "time hours total processing Jerry",
    "687": "carrots carrots remainder current Alma",
    "234": "showers showers maximum july Jerry",
    "359": "people people dropped_out before_finish",
    "135": "couples couples total prom Chalktown",
    "754": "kids kids total p9",
    "745": "salary dollars monthly monthly Julie",
    "126": None,  # recorded lower was UNAVAILABLE
    "235": "chance percent percentage current Jerry",
    "416": "rum oz remaining after_eating Don",
    "610": "pastries pastries average daily",
    "717": "gallons gallons additional daily Flora",
}


def _scalar_return(text):
    fn, = ast.parse(text).body
    result = fn.body[-1].value
    assert isinstance(result, ast.Dict)
    target, = [v.id for k, v in zip(result.keys, result.values) if k.value == "target"]
    return text.rsplit("return ", 1)[0] + "return " + target


@pytest.mark.parametrize("number", BAD)
def test_114603_archived_denial(number):
    key, = [k for k in OLD if k.endswith("/" + number)]
    stem, saved = OLD[key]["stem"], OLD[key]["stages"]
    raw = {k: v["text"] for k, v in saved.items()}
    # Preserve each recorded token count and finish reason on the original
    # wire generations. The CPU reverse tokenizer has its own token evidence.
    replay = {k: saved[k] if k in STAGES[:3] else v for k, v in raw.items()}
    denied, _, seen = _paired(stem, replay, None)
    assert [s for s, _ in seen][:3] == STAGES[:3]
    assert not denied["admitted"] and denied["formal"]["alignment"]["status"] != "VERIFIED"
    assert denied["formal"]["independent"] == raw["python"]
    if number == "126":
        assert raw["lower"] == "UNAVAILABLE" and "unavailable" in denied["formal"]["alignment"]["diagnostic"]
        return
    wire = json.loads(raw["lower"])
    assert denied["formal"]["original_lower"] == wire
    entity, unit, role, scope, *owners = BAD[number].split()
    ids = ["e" + sha256(owner.encode()).hexdigest()[:8] for owner in owners]
    wire.update(target_entity=entity, target_unit=unit, target_role=role,
                slots=dict(owners=ids, comparands=[], scope=scope))
    # Invalid mathematics can fail before a reverse packet exists.
    replies = dict(python=_scalar_return(raw["python"]), spec=raw["spec"],
                   lower=canonical(wire), judge=YES)
    try:
        replies["back"] = projection_question(wire)
    except ValueError:
        pass
    denied, _, seen = _paired(stem, replies, None)
    formal = denied["formal"]
    assert not denied["admitted"] and formal["alignment"]["status"] != "VERIFIED"
    assert formal["original_lower"] == wire and formal["independent"] == replies["python"]
    expected = {"687": "Euclidean", "234": "whole-count", "359": "dependency",
                "610": "unjustified constraint"}.get(number, "unlicensed structural constant")
    assert expected in formal["alignment"]["diagnostic"], formal["alignment"]
    if len(seen) > 3:
        assert [s for s, _ in seen] == STAGES
        assert formal["judgment"] == json.loads(YES)
        if formal["f3_status"] != "pass":
            assert formal["f3_diagnostics"]["inverse"]["passed"]


def test_live_unsealed_table_and_missing_owner_do_not_pass():
    for key, saved in LIVE["stages"].items():
        wire = json.loads(saved["lower"]["text"])
        with pytest.raises(ValueError, match="unsealed slots"):
            back_packet(wire)
        if key.endswith("/416"):
            del wire["slots"]["inputs"]
            del wire["slots"]["operation"]
            assert wire["slots"]["owners"] == []
            for owners in ([], ["e" + sha256(b"Sally").hexdigest()[:8]]):
                wire["slots"]["owners"] = owners
                replies = _replies(wire, saved["python"]["text"], saved["spec"]["text"])
                row, _, _ = _paired(OLD[key]["stem"], replies, None)
                assert not row["admitted"] and "owner" in row["formal"]["alignment"]["diagnostic"]


def test_compact_signature_grammar():
    candidate = _novel_wire("drones")
    assert OPERATIONS == set(("total remaining difference average rate ratio percentage product "
                              "quotient sum balance comparison conversion inverse count other").split())
    for intent in OPERATIONS:
        candidate["slots"]["operation"] = intent
        assert back_packet(candidate)["operation"] == intent
    candidate["slots"]["operation"] = "unrecognized"
    with pytest.raises(ValueError):
        back_packet(candidate)
    del candidate["slots"]["operation"]
    candidate["slots"]["scope"] = "p9"
    assert back_packet(candidate)["scope"] == "p9"
    for field in ("target_entity", "target_unit", "target_role", "scope"):
        malformed = ["", "a"*33, "bad atom", "an_atom_with_five_parts", "plain.", "a_23", "a23b", "Éclair",
                     "a__b", "b_", "123", "p01", "p32", "foo_p1", "bar_540"]
        if field != "scope":
            malformed += ["p0", "p9"]
        for bad in malformed:
            mutated = deepcopy(candidate)
            (mutated["slots"] if field == "scope" else mutated)[field] = bad
            with pytest.raises(ValueError):
                back_packet(mutated)


def test_archived_717_scalar_peer_exchange_is_symbolically_refuted():
    # Retain the exact swapped archived program even when Wire 1 is repaired
    # by hand. At the observed point p1 == p2 == 3, the numerical answers agree.
    case, = [v for k, v in OLD.items() if k.endswith("/717")]
    saved = case["stages"]
    peer = _scalar_return(saved["python"]["text"])
    assert "total_days = p2 * 7" in peer and "current_gallons = p1" in peer
    wire = dict(target_entity="gallons", target_unit="gallons", target_role="additional",
                slots=dict(owners=["e" + sha256(b"Flora").hexdigest()[:8]], comparands=[], scope="daily"),
                equations=["days=p1*7", "extra=p0/days-p2"], requested="extra", constraints=[])
    row, _, _ = _paired(case["stem"], _replies(wire, peer, saved["spec"]["text"]), None)
    assert not row["admitted"] and row["f3_status"] == "pass"
    assert "different symbolic target functions" in row["formal"]["alignment"]["diagnostic"]


@pytest.mark.parametrize("field,ids", [
    ("owners", ["e1234abcd", "e1234abcd"]), ("owners", ["e1234abcx"]), ("owners", ["eABCDEF12"]),
    ("comparands", ["e1234abcd"]), ("comparands", ["e1234abcd", "e1234abcd"]),
    ("comparands", ["e1234abcd", "ecdef1234", "e8765abcd"]),
])
def test_owner_id_syntax_and_arity(field, ids):
    wire = _novel_wire("lanterns")
    wire["slots"][field] = ids
    with pytest.raises(ValueError):
        back_packet(wire)


@pytest.mark.parametrize("mode", ["hole", "extra_bound", "wrong_unit", "wrong_role", "wrong_entity"])
def test_no_correlated_escape_even_with_favorable_judge(mode):
    case = NOVEL["drones"]
    wire, peer = _novel_wire("drones"), case.python
    if mode == "hole":
        # The cancelled denominator is nonzero at the observed input.
        wire["equations"][-1] = "cash=(p0-cost)*(p0-p1)/(p0-p1)"
        peer = peer.replace("p0-paid", "(p0-paid)*(p0-p1)/(p0-p1)")
    elif mode == "extra_bound":
        wire["constraints"] = ["p1>2"]
    elif mode == "wrong_role":
        wire.update(target_role="initial", slots=dict(owners=[],comparands=[],scope="before_purchase"))
    elif mode == "wrong_unit":
        wire["target_unit"] = "hours"
    else:
        wire["target_entity"] = "kayaks"
    row, _, seen = _paired(case.stem, _replies(wire, peer, case.plan), None)
    assert [s for s, _ in seen] == STAGES
    assert not row["admitted"]
    detail = row["formal"]["alignment"]["diagnostic"]
    assert {"hole":"pole", "extra_bound":"unjustified restriction", "wrong_role":"role mismatch",
            "wrong_entity":"unanchored requested entity", "wrong_unit":"unit projection"}[mode] in detail
