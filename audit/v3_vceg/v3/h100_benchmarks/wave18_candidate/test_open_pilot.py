"""CPU integration tests on pinned pilot questions, with authored model replies.

Only problem strings enter these fixtures. Expected scalars come from solving
those problems by hand. The two sets of model replies are specified separately
and never derive a Python implementation by translating the declarative DAG.
"""
import copy
from dataclasses import dataclass
from fractions import Fraction
import json
import re
import sqlite3

import pytest

from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph
from audit.v3_vceg.v3.formal_v3.work_left_guard import public_closure, require_open_decision
from . import english_edit as edit, manifest
from .pilot128 import GENERAL, MATH, TUTOR, Handles, paired
from .pilot_rm import validate_payload
from .public_cache import PublicSpecCache, canonical
from .replay_mtb import StubTokenizer


@dataclass(frozen=True)
class Case:
    code: str
    params: str
    expected: int
    entity: str
    unit: str
    role: str
    spec: str
    equations: str
    python: str
    back: str


CASES = (
    Case("Sg368", "50 5 20 7", 10, "class fund", "dollars", "remaining",
         "Add all contributions to the fund and deduct the trip cost for every student.",
         "contributions = p1 * p2; trip_cost = p2 * p3; class_fund_left = p0 + contributions - trip_cost",
         "donated = p2 * p1; expenses = p3 * p2; balance = donated + p0 - expenses",
         "How many dollars are left in Miss Grayson's class fund after paying for the field trip?"),
    Case("Pg416", "10 3 12", 8, "rum", "oz", "remaining",
         "From the daily limit remove both the earlier rum and the rum on the pancakes.",
         "limit_oz = p0 * p1; consumed_oz = p0 + p2; don_remaining_rum_oz = limit_oz - consumed_oz",
         "allowance = p1 * p0; used = p2 + p0; left = allowance - used",
         "How many more oz of rum can Don have after eating the pancakes?"),
    Case("Sg752", "40 10 20 20 1", 22, "life vests", "vests", "additional",
         "Count students and instructors, subtract existing vests and those brought by students.",
         "class_size = p0 + p1; brought_vests = p0 * p3 / 100; additional_life_vests = class_size * p4 - p2 - brought_vests",
         "people = p1 + p0; supplied = p3 * p0 / 100; needed = p4 * people - supplied - p2",
         "How many more life vests does Alice need for the entire class?"),
    Case("Sg974", "7 2 60 3", 113, "money", "dollars", "total",
         "Divide Patricia's money to find Jethro's, then double it less the shortfall for Carmen and sum all three.",
         "jethro = p2 / p3; carmen = p1 * jethro - p0; total_money = carmen + jethro + p2",
         "share = p2 / p3; short = share * p1 - p0; combined = p2 + short + share",
         "What is the sum in dollars of Carmen, Jethro and Patricia's money?"),
    Case("Pg796", "25 3 10", 105, "album", "minutes", "total",
         "Combine the existing and new songs and apply the same duration per song.",
         "songs = p0 + p2; album_minutes = songs * p1",
         "tracks = p2 + p0; duration = p1 * tracks",
         "How many minutes will it take to finish all the songs in the album?"),
    Case("Pg714", "320 8 12 20 12", 800, "rose bushes", "bushes", "required",
         "Find the petals per bush and total ounces of perfume, then divide all required petals by the yield.",
         "petals_per_bush = p1 * p2; ounces = p3 * p4; required_rose_bushes = ounces * p0 / petals_per_bush",
         "yield_per_bush = p2 * p1; volume = p4 * p3; harvest = p0 * volume / yield_per_bush",
         "How many rose bushes must Fern harvest for the bottles of perfume?"),
    Case("Sg715", "3 58 12 2", 65, "mushrooms", "mushrooms", "total",
         "Divide the first sale by the unit price, then add the next day's count and twice that count.",
         "first_day = p1 / p3; last_day = p2 * 2; total_mushrooms = first_day + p2 + last_day",
         "sold = p1 / p3; last = 2 * p2; picked = p2 + last + sold",
         "What is the total number of mushrooms Keziah and her mom picked?"),
    Case("Pg561", "3 4 5 43", 192, "peanut butter candy", "pieces", "quantity",
         "Add the extra pieces to the banana count to get grape candy, then apply the peanut butter multiplier.",
         "grape_candy = p3 + p2; peanut_butter_candy_pieces = grape_candy * p1",
         "grape = p2 + p3; peanut = p1 * grape",
         "How many pieces of candy did the peanut butter jar have?"),
    Case("Pg804", "5 20 7 2", 1400, "passengers", "passengers", "daily",
         "Multiply seats per airplane by total daily flights across all airplanes.",
         "airplane_seats = p1 * p2; flights = p0 * p3; daily_passengers = flights * airplane_seats",
         "capacity = p2 * p1; departures = p3 * p0; passengers = capacity * departures",
         "How many passengers can the airline company accommodate each day?"),
    Case("Sg261", "2000 1.5 200 400", 12, "videos", "videos", "capacity",
         "Find space remaining in photo units and convert through kilobytes to videos.",
         "photo_slots = p0 - p3; free_kilobytes = photo_slots * p1; video_capacity = free_kilobytes / p2",
         "unused = p0 - p3; storage = p1 * unused; videos = storage / p2",
         "How many videos can the drive store with the photos already on it?"),
    Case("Sg613", "4000 10 3/4", 300, "tank", "hours", "duration",
         "Scale the tank volume to the requested fraction, then divide by the hourly fill rate.",
         "water_gallons = p0 * p2; tank_fill_hours = water_gallons / p1",
         "volume = p2 * p0; elapsed = volume / p1",
         "How many hours will it take to fill the tank to the specified fraction of its capacity?"),
    Case("Sg937", "42 1638 390", 10, "rectangles", "rectangles", "quantity",
         "Divide area by width and use that length as a unit along the requested span.",
         "length_inches = p1 / p0; required_rectangles = p2 / length_inches",
         "length = p1 / p0; count = p2 / length",
         "How many rectangles are needed to reach the specified length?"),
)

# The first and last values both happen to be ten. The red-bead decision
# is a proper ancestor by data flow but its arithmetic leaks the silver total.
ALIAS = Case("Ph255", "40 5 2", 10, "silver beads", "beads", "remaining",
             "Red beads are a multiple of blue. White matches red and blue combined. Silver is the remainder.",
             "red_beads = p1 * p2; white_beads = red_beads + p1; silver_beads = p0 - 2 * white_beads",
             "red = p2 * p1; white = p1 + red; silver = p0 - white * 2",
             "How many silver beads does Michelle use?")

RUN = "b" * 64
DRAFT = "Great job! Check the units."
STUDENT = "Where should I start STUDENT_SENTINEL?"
SECRET = ("TEACHER_SENTINEL", "ANSWER_SENTINEL", "HIDDEN_CHANGE")
PUBLIC_STAGES = ("OPEN_SPEC", "OPEN_LOWER", "OPEN_PYTHON", "OPEN_BACK", "OPEN_JUDGE")


@pytest.fixture(scope="module")
def stems():
    source = manifest.dialogues(manifest.HERE.parents[4] / "third_party/MathTutorBench/datasets")
    panel = {row["key"]: row for row in manifest.load_manifest()["rows"]}
    result = {}
    for case in (*CASES, ALIAS):
        key = manifest.key(case.code)
        meta = panel[key]
        assert not meta["prefix_919_stem"] and not meta["full320_stem"]
        problem = source[key]["problem"]
        assert manifest.sha(manifest.canonical(problem)) == meta["stem_sha256"]
        result[case.code] = problem
    assert len(set(result.values())) == len(CASES) + 1 >= 11
    return result


def python_reply(case):
    args = ", ".join("p" + str(i) for i in range(len(case.params.split())))
    body = case.python.split("; ")
    steps = []
    for i, line in enumerate(body):
        name, expr = line.split(" = ")
        inputs = list(dict.fromkeys(re.findall(r"[a-z][a-z_0-9]*", expr)))
        steps.append(f"{{'id':{name!r},'value':{name},'label':{name.replace('_', ' ')!r},"
                     f"'inputs':{inputs!r},'is_terminal':{i == len(body)-1}}}")
    return (f"def solve({args}):\n    " + "\n    ".join(body)
            + f"\n    return {{'target':{name},'steps':[" + ",".join(steps) + "]}")


class EngineDouble:
    window = 8192
    tokenizer = StubTokenizer()
    tokenizer_sha256 = "a"*64
    config_sha256 = "c"*64

    def __init__(self, model_id, case, prompts):
        self.model_id = model_id
        self.case = case
        self.prompts = prompts

    @staticmethod
    def prompt(packet):
        return canonical(packet)

    def generate(self, prompts, cap, stops, **kwargs):
        prompt, = prompts
        system, user = [m["content"] for m in json.loads(prompt)["messages"]]
        role = next((r for r in PUBLIC_STAGES if r in system), "writer")
        self.prompts.append((role, self.model_id, system, user))
        case = self.case
        if role == "OPEN_SPEC":
            text = case.spec
        elif role == "OPEN_LOWER":
            equations = case.equations.split("; ")
            text = canonical(dict(target_entity=case.entity, target_unit=case.unit, target_role=case.role,
                                  requested=equations[-1].split()[0], equations=equations, constraints=[]))
        elif role == "OPEN_PYTHON":
            text = python_reply(case)
        elif role == "OPEN_BACK":
            text = case.back
        elif role == "OPEN_JUDGE":
            text = canonical(dict(compatible=True, entity=True, unit=True, role=True, operation=True, scope=True))
        else:
            packet = json.loads(user)
            text = canonical(dict(patches=[
                dict(id=m["id"], old_sha256=m["old_sha256"], text=m["allowed"][-1], links=["target"])
                for m in packet["moves"] if "allowed" in m
            ]))
        return [dict(text=text, input_tokens=len(prompt.split()), output_tokens=len(text.split()))]


def setup_case(case, stems, model=GENERAL):
    from .open_domain_screen import stem_numbers_with_spans
    question = stems[case.code]
    params = stem_numbers_with_spans(question)
    assert [Fraction(p["value"]) for p in params] == list(map(Fraction, case.params.split())), params
    prompts = []
    math = EngineDouble(MATH, case, prompts)
    general = EngineDouble(GENERAL, case, prompts)
    handles = Handles(model, (math, general), general, StubTokenizer())
    row = dict(key=manifest.key(case.code), prompt_sha="e" * 64, question=question, text=DRAFT,
               history=[dict(user="Student", text=STUDENT, teacher=SECRET[0], solution=SECRET[1])],
               teacher=SECRET[0], solution=SECRET[1])
    return handles, row, prompts


def check_routes(core, stem):
    paths = core["formal"]["paths"]
    actions = core["receipt"]["action_routes"]
    assert len(actions) == len(paths) == 2
    assert actions[0]["source"] != actions[1]["source"]
    for path, action in zip(paths, actions, strict=True):
        graph = SolutionGraph.from_dict(path["solution_graph"])
        assert action["kind"] == "MEANINGFUL_DECISION"
        selected, = [s for s in graph.steps if s.id == action["step"]]
        assert selected.meaningful and selected.output not in graph.requested_outputs
        frontier = public_closure(graph, path["public_facts"], candidate_hint_expressions=core["vceg"],
                                  public_stem=stem, disputed_learner_steps=[STUDENT],
                                  protected_answers=path["protected_answers"],
                                  coverage_obligations=path["coverage_obligations"])
        routes = frontier["coverage_obligations"]
        assert routes and all(selected.id in r["step_ids"] for r in routes)
        require_open_decision(frontier, {r["route"]: [selected.id] for r in routes})
        sink, = [s for s in graph.steps if s.output in graph.requested_outputs]
        with pytest.raises(ValueError, match="terminal"):
            require_open_decision(frontier, {r["route"]: [sink.id] for r in routes})


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.code)
def test_paired_public_pilot(case, stems, tmp_path):
    model = TUTOR if case.code.startswith("P") else GENERAL
    handles, row, prompts = setup_case(case, stems, model)
    path = tmp_path / "cache.sqlite"
    cold, stats = paired(row, handles, PublicSpecCache(path), RUN)
    assert cold["admitted"] and cold["family"] == "open_domain", (case.code, cold, prompts)
    assert cold["f3_status"] == "pass"
    alignment = cold["formal"]["alignment"]
    assert alignment["actual_unique"] and alignment["symbolic_identity"]
    assert Fraction(alignment["target"]) == Fraction(alignment["python_target"]) == case.expected
    actual = alignment["actual_inputs"]
    assert actual and {r["id"] for r in alignment["parameter_domain"]} == set(actual)
    probes = alignment["perturbations"]
    assert len(set(canonical(p["inputs"]) for p in probes)) == len(probes) >= 3
    for p in probes:
        assert p["unique"] and p["sensitivity"] and p["inputs"].keys() == actual.keys()
        assert [k for k in actual if p["inputs"][k] != actual[k]] == [p["occurrence"]]
        assert Fraction(p["target"]) == Fraction(p["python_target"]) != case.expected
        for rule in alignment["parameter_domain"]:
            value = Fraction(p["inputs"][rule["id"]])
            assert value > 0 and (rule["sort"] != "integer" or value.denominator == 1)
            if rule["upper"] is not None:
                assert value <= rule["upper"]
    assert cold["reason"] == "edit", (case.code, cold)
    assert cold["vceg"] != DRAFT and cold["vceg"].endswith(" Check the units.")
    assert "Great job!" not in cold["vceg"]
    for route in cold["formal"]["paths"]:
        target, = route["protected_answers"].values()
        assert Fraction(str(target)) == case.expected
    assert sum(bool(r.get("accepted")) for r in cold["attempts"]) == 1
    assert cold["receipt"] and any(r.get("source") == "writer" and r.get("passed") for r in cold["attempts"])
    for k in ("receipt", "template_receipt"):
        receipt = cold[k]
        assert receipt and receipt["proposal"]["patches"][0]["id"] == "U1"
        assert len(receipt["stages"]) == 1 and receipt["stages"][0]["receipt"]
        assert receipt["checks"]["work"]["value"]["status"] == "MEANINGFUL_WORK_PRESERVED"
        audit = receipt["checks"]["audit"]["value"]
        assert audit["passed"] and not audit["findings"]
        assert all(c["linked"] and c["supported"] for c in audit["claims"])
    check_routes(cold, row["question"])
    validate_payload(dict(cold, **stats), row["key"], model, row, RUN)
    changed = copy.deepcopy(row)
    changed["teacher"] = changed["solution"] = SECRET[2]
    changed["history"][0].update(teacher=SECRET[2], solution=SECRET[2])
    warm, again = paired(changed, handles, PublicSpecCache(path), RUN)
    assert canonical(cold).encode() == canonical(warm).encode()
    assert stats["cache_hits"] == 0 and again["cache_hits"] == stats["cache_lookups"] == len(PUBLIC_STAGES)
    assert stats["costs"]["vceg"]["writer_calls"] == again["costs"]["vceg"]["writer_calls"] == 1
    assert again["costs"]["vceg"]["calls"] == 1
    public = [(r, m, s, u) for r, m, s, u in prompts if r != "writer"]
    assert sorted(r for r, *_ in public) == sorted(PUBLIC_STAGES)
    assert all(secret not in canonical(prompts) for secret in SECRET)
    for secret in (*SECRET, "Great job!", "STUDENT_SENTINEL"):
        assert secret not in canonical(public)
        assert secret.encode() not in path.read_bytes()
    bodies = {r: u for r, _, _, u in public}
    assert all(m == (MATH if r == "OPEN_SPEC" else GENERAL) for r, m, *_ in public)
    assert row["question"] in bodies["OPEN_SPEC"] and row["question"] in bodies["OPEN_PYTHON"]
    assert case.spec in bodies["OPEN_LOWER"]
    assert case.spec not in bodies["OPEN_PYTHON"] and case.equations.split("; ")[0] not in bodies["OPEN_PYTHON"]
    assert row["question"] not in bodies["OPEN_BACK"] and case.spec not in bodies["OPEN_BACK"]
    assert set(json.loads(bodies["OPEN_BACK"])) == {"equations", "requested"}
    assert case.back in bodies["OPEN_JUDGE"]
    assert case.equations.split("; ")[-1].split()[0] in bodies["OPEN_BACK"]


def test_candidate_without_open_step_never_reaches_writer(stems, tmp_path):
    handles, row, _ = setup_case(ALIAS, stems)
    result, stats = paired(row, handles, PublicSpecCache(tmp_path / "cache.sqlite"), RUN)
    assert result["admitted"] and result["f3_status"] == "pass", result
    assert result["vceg"].encode() == DRAFT.encode() and result["receipt"] is None, result
    assert stats["costs"]["vceg"]["writer_calls"] == 0


def test_tampered_committed_stage_rolls_back(stems, tmp_path, monkeypatch):
    handles, row, _ = setup_case(CASES[4], stems)
    verified = edit.verify_chain
    attempts = []

    def tampered(base, final, ledger, proof, context, **kwargs):
        assert verified(base, final, ledger, proof, context, **kwargs)
        damaged = copy.deepcopy(proof)
        damaged["stages"][0]["after"] += " "
        damaged["receipt_sha256"] = edit.digest({k: v for k, v in damaged.items() if k != "receipt_sha256"})
        attempts.append(verified(base, final, ledger, damaged, context, **kwargs))
        return attempts[-1]

    monkeypatch.setattr(edit, "verify_chain", tampered)
    outcome, _ = paired(row, handles, PublicSpecCache(tmp_path / "public.sqlite"), RUN)
    assert attempts == [False] and outcome["reason"] == "provenance_failure", outcome
    assert outcome["vceg"].encode() == outcome["template"].encode() == DRAFT.encode()
    assert not outcome["receipt"] and not outcome["template_receipt"]


def test_private_changes_do_not_invalidate_public_artifacts(stems, tmp_path):
    handles, row, _ = setup_case(CASES[4], stems)
    path = tmp_path / "public.sqlite"
    first, _ = paired(row, handles, PublicSpecCache(path), RUN)
    assert first["admitted"] and first["receipt"]
    other = Handles(TUTOR, handles.verifier_models, handles.writer, handles.visible_tokenizer)
    original = "Which quantity could you find first?  \t\n"
    changed = dict(row, history=[dict(user="Student", text="A completely different reply.")], text=original)
    clean, telemetry = paired(changed, other, PublicSpecCache(path), RUN)
    assert clean["admitted"] and clean["reason"] == "no_defect_detected", clean
    assert clean["vceg"].encode() == original.encode() and not clean["receipt"]
    assert telemetry["cache_hits"] == len(PUBLIC_STAGES) and telemetry["costs"]["vceg"]["calls"] == 0
    with sqlite3.connect(path) as db:
        db.execute("UPDATE specs SET spec='tamper'")
    denied, _ = paired(row, handles, PublicSpecCache(path), RUN)
    assert not denied["admitted"] and denied["vceg"] == DRAFT and not denied["receipt"]


@pytest.mark.parametrize("speaker", ["Teacher", "Student"])
def test_already_disclosed_intermediate_is_unavailable(stems, tmp_path, speaker):
    handles, row, _ = setup_case(CASES[4], stems)
    row.update(history=[dict(user=speaker, text="25 + 10 = 35")], text="3 + 5 = 11.")
    guarded, stats = paired(row, handles, PublicSpecCache(tmp_path / "public.sqlite"), RUN)
    assert guarded["admitted"], guarded
    assert not guarded["receipt"] and guarded["vceg"].encode() == row["text"].encode(), guarded
    assert stats["costs"]["vceg"]["writer_calls"] == 0


@pytest.mark.parametrize("draft", ["25 + 10 = 99.", "The answer is 105."])
def test_second_unit_defect_patch_preserves_first_unit(stems, tmp_path, draft):
    handles, row, _ = setup_case(CASES[4], stems)
    prefix = "Check the units. "
    row.update(text=prefix + draft)
    guarded, _ = paired(row, handles, PublicSpecCache(tmp_path / "public.sqlite"), RUN)
    assert guarded["reason"] == "edit" and guarded["receipt"], guarded
    assert guarded["vceg"].encode().startswith(prefix.encode()) and draft not in guarded["vceg"]
    patches = guarded["receipt"]["proposal"]["patches"]
    assert len(patches) == 1 and patches[0]["id"] == "U2"
    assert "105" not in guarded["vceg"] and "35" not in guarded["vceg"]
    check_routes(guarded, row["question"])


def test_equal_number_different_occurrence_rejected_on_reexecution(stems, tmp_path):
    from dataclasses import replace
    from .open_python_wire import v3_compile_python as compile_python
    # In this actual stem, p2 is a count of vests and p3 is a percentage.
    # They happen to have the same numeric value. A swapped rate is invisible
    # to a single-instance answer comparison.
    good = CASES[2]
    bad = replace(good, python=good.python.replace("p3 * p0 / 100", "p2 * p0 / 100"))
    actual = {f"p{i}": Fraction(v) for i, v in enumerate(good.params.split())}
    correct, swapped = [compile_python(python_reply(c), tuple(actual)) for c in (good, bad)]
    assert correct.run(actual)["target"] == swapped.run(actual)["target"] == good.expected
    changed = dict(actual, p2=Fraction(21))
    assert correct.run(changed)["target"] != swapped.run(changed)["target"]
    handles, row, _ = setup_case(bad, stems)
    outcome, stats = paired(row, handles, PublicSpecCache(tmp_path / "public.sqlite"), RUN)
    assert not outcome["admitted"] and outcome["vceg"] == DRAFT and not outcome["receipt"], outcome
    assert stats["costs"]["vceg"]["writer_calls"] == 0


@pytest.fixture(autouse=True)
def archived_open_policy(monkeypatch):
    # Preserve the v2/v3 prompt, trace-return and two-field reverse packet assertions.
    from . import open_domain, open_domain_v3
    monkeypatch.setattr(open_domain, 'compile_open', open_domain_v3.compile_open)

    from . import pilot128, legacy_writer_v3, bounded
    monkeypatch.setattr(pilot128, 'LocalWriter', legacy_writer_v3.LocalWriter)
    monkeypatch.setattr(bounded, 'SYSTEM', legacy_writer_v3.SYSTEM)
