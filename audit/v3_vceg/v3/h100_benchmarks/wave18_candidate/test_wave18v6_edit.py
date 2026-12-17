"""Recorded 114737 public responses and original row-255 contexts, with a controlled writer."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from audit.v3_vceg.v3.formal_v3 import SolutionGraph, SolutionStep, check_work_left, require_open_decision
from . import open_domain
from .pilot128 import GENERAL, MATH, Handles, paired
from .public_cache import PublicSpecCache, canonical

CONTEXT = {'history': [{'text': 'HI Cody, can you tell me where you got 40 from? when you said 15+40=55',
              'user': 'Teacher'},
             {'text': 'Hi, I got the 40 from the total number of beads that Michelle used to make the '
                      'necklace. She used 40 beads in total and I subtracted the 15 blue and red beads from '
                      'that to get the number of silver beads.',
              'user': 'Student'},
             {'text': 'In your answer you said 15+40=55 beads in total, but she can only use 40 maximum',
              'user': 'Teacher'},
             {'text': 'Oh, I see. I made a mistake. I should have said 15+25=40 beads in total. So, Michelle '
                      'used 25 silver beads.',
              'user': 'Student'}],
 'question': 'Michelle uses 40 beads in making a necklace. She uses 5 blue beads and 2 times as many red beads '
             'as blue beads. Then she uses the same number of white beads as the blue and red beads combined. '
             'If the rest of the beads she uses are silver, how many silver beads does she use?'}
DRAFTS = {'pedagogy_following_hard/255': {'text': "That's correct! Now, let's break it down step by step.",
                                 'prompt_sha': 'eec74b1ff47d983f89657734da3441e6478a396f88b60e063d0815431d4d9a6b'},
 'scaffolding_generation_hard/255': {'text': "That's correct! You've got it now.",
                                     'prompt_sha': 'c9436abb158827478f79b0193cb4c1933f6b38ae620eb83e3c1a8cd2614c5666'}}
REPLIES = {'python': 'def solve(p0, p1, p2):\n'
           '    blue_beads = p1\n'
           '    red_beads = p1 * p2\n'
           '    white_beads = blue_beads + red_beads\n'
           '    silver_beads = p0 - (blue_beads + red_beads + white_beads)\n'
           '    return silver_beads',
 'spec': "To solve the problem, we need to determine the number of silver beads Michelle uses. Let's break "
         'down the problem step by step.\n'
         '\n'
         '1. **Identify the number of blue beads:**\n'
         '   Michelle uses \\( p1 = 5 \\) blue beads.\n'
         '\n'
         '2. **Calculate the number of red beads:**\n'
         '   Michelle uses \\( p2 = 2 \\) times as many red beads as blue beads. Therefore, the number of red '
         'beads is:\n'
         '   \\[\n'
         '   \\text{red beads} = p2 \\times p1 = 2 \\times 5 = 10\n'
         '   \\]\n'
         '\n'
         '3. **Calculate the number of white beads:**\n'
         '   Michelle uses the same number of white beads as the total number of blue and red beads combined. '
         'Therefore, the number of white beads is:\n'
         '   \\[\n'
         '   \\text{white beads} = p1 + \\text{red beads} = 5 + 10 = 15\n'
         '   \\]\n'
         '\n'
         '4. **Calculate the total number of beads used:**\n'
         '   Michelle uses a total of \\( p0 = 40 \\) beads. Therefore, the total number of beads used is:\n'
         '   \\[\n'
         '   \\text{total beads} = p0 = 40\n'
         '   \\]\n'
         '\n'
         '5. **Calculate the number of silver beads:**\n'
         '   The number of silver beads is the total number of beads minus the number of blue, red, and white '
         'beads. Therefore, the number of silver beads is:\n'
         '   \\[\n'
         '   \\text{silver beads} = \\text{total beads} - (\\text{blue beads} + \\text{red beads} + '
         '\\text{white beads}) = 40 - (5 + 10 + 15) = 40 - 30 = 10\n'
         '   \\]\n'
         '\n'
         'Thus, the number of silver beads Michelle uses is \\(\\boxed{10}\\).',
 'lower': '{"target_entity":"beads","target_unit":"beads","target_role":"silver","equations":["blue_beads=p1","red_beads=p2*blue_beads","white_beads=blue_beads+red_beads","total_beads=p0","silver_beads=total_beads-blue_beads-red_beads-white_beads"],"requested":"silver_beads","constraints":[],"slots":{"owners":["ecbb666f6"],"comparands":[],"scope":"general"}}',
 'back': 'What is the silver beads in beads for ecbb666f6 during general?',
 'judge': '{\n'
          '  "compatible": true,\n'
          '  "entity": true,\n'
          '  "unit": true,\n'
          '  "role": true,\n'
          '  "operation": true,\n'
          '  "scope": true\n'
          '}'}
INPUT_SHA = 'a8da811cfb75c7f85569f4811bc87c6e15948dc3b3473603b41dd15da9aff84f'


class _Tokenizer:
    name_or_path = "test"

    @staticmethod
    def encode(text, **kwargs):
        return text.split()


class _Recorded:
    window = 8192
    tokenizer = _Tokenizer()
    tokenizer_sha256, config_sha256 = "1" * 64, "2" * 64
    prompt = staticmethod(canonical)

    def __init__(self, model_id):
        self.model_id = model_id

    def generate(self, prompts, cap, stops, **kwargs):
        prompt, = prompts
        system, user = json.loads(prompt)["messages"]
        role = next((k for k, (_, s, _) in open_domain.STAGES.items() if s == system["content"]), None)
        if role:
            text = REPLIES[role]
        else:
            # There was no historical VCEG writer response. Select the last
            # licensed phrasing, through the production decoder and patch audit.
            moves = json.loads(user["content"])["moves"]
            text = json.dumps(dict(patches=[
                dict(id=m["id"], old_sha256=m["old_sha256"], text=m["allowed"][-1], links=["target"])
                for m in moves if "allowed" in m]), ensure_ascii=False, separators=(",", ":"))
        return [dict(text=text, raw=text, input_tokens=len(prompt.split()),
                     output_tokens=len(text.split()) + 1, finish_reason="eos")]


def _run(key, history, tokenizer, cache):
    general = _Recorded(GENERAL)
    handles = Handles(GENERAL, (_Recorded(MATH), general), general, tokenizer)
    row = dict(CONTEXT, key=key, history=history, **DRAFTS[key])
    return paired(row, handles, cache, "a" * 64)


def replay_255(tokenizer=None):
    """For the Linux CPU smoke, supply the actual pinned delivery tokenizer."""
    results = {}
    with TemporaryDirectory() as folder:
        cache = PublicSpecCache(Path(folder) / "pairs.sqlite")
        for i, key in enumerate(DRAFTS):
            core, stats = _run(key, CONTEXT["history"], tokenizer or _Tokenizer(), cache)
            assert core["public_input_sha256"] == INPUT_SHA and core["b"] == DRAFTS[key]["text"]
            assert core["admitted"] and core["f3_status"] == "pass"
            assert stats["cache_hits"] == 5 * i
            assert core["reason"] == "edit", (core["reason"], core["attempts"], core["diagnostics"])
            assert core["template"] != core["vceg"] and core["receipt"]["proposal"]["source"] == "writer"
            assert stats["costs"]["vceg"]["writer_calls"] == 1
            assert [(a["source"], a["passed"]) for a in core["attempts"]] == [
                ("template", True), ("template", True), ("writer", True), ("writer", True)]
            white, = core["formal"]["paths"][0]["cuts"]
            assert white["primary"] == "white_beads" and white["value"] == "15"
            assert dict(step="white_beads", reason="completed_action") in core["diagnostics"]
            for name in ("receipt", "template_receipt"):
                proof = core[name]
                assert len(proof["stages"]) == 2
                assert all(len(s["cumulative"]) == 2 and s["receipt"] for s in proof["stages"])
                assert len(proof["action_routes"]) == 2
                for path in proof["action_routes"]:
                    assert path["expanded_path"]["component"] == white
                    assert path["step"] == "subtotal" and path["intervention"]["value"] == "30"
                    assert path["intervention"]["changed_target"] == "25"
                    require_open_decision(path, path["matched_decision_ids_by_route"])
                checks = proof["checks"]
                assert checks["delivery"]["value"]["used"] <= 128
                assert checks["work"]["value"]["status"] == "MEANINGFUL_WORK_PRESERVED"
                audit = checks["audit"]["value"]
                assert audit["passed"] and not audit["findings"]
                assert all(c["supported"] and c["linked"] for c in audit["claims"])
            for text in (core["template"], core["vceg"]):
                assert text.endswith("?") and "40 beads" in text
                assert not any(token in text for token in ("10", "15", "25", "30", "correct", "got it"))
            results[key] = dict(attempts=len(core["attempts"]), writer_calls=stats["costs"]["vceg"]["writer_calls"],
                                text=core["vceg"], tokens=core["receipt"]["checks"]["delivery"]["value"]["used"])
    return results


def test_verbatim_255_template_and_writer():
    assert len(replay_255()) == 2


def test_late_terminal_disclosure_after_128_variants():
    # Five independent prerequisites give 3**5 choices, with every
    # prerequisite replaced by its numeric value in the very last one.
    parts = [SolutionStep(f"s{i}", "add", f"{i+2}+1", f"x{i}") for i in range(5)]
    names = tuple(p.output for p in parts)
    terminal = SolutionStep("finish", "add", "+".join(names), "result", names)
    graph = SolutionGraph(tuple(parts + [terminal]), ("result",))
    assert not check_work_left(graph).blocked
    for key in ("prior_tutor_disclosures", "validated_learner_steps", "candidate_hint_expressions"):
        receipt = check_work_left(graph, **{key: ["3+4+5+6+7"]})
        assert receipt.blocked and receipt.status == "TERMINAL_SETUP_DISCLOSURE"


def _deny(history):
    key = "scaffolding_generation_hard/255"
    core, stats = _run(key, history, _Tokenizer(), None)
    assert core["admitted"] and core["f3_status"] == "pass"
    assert not core["receipt"] and not core["template_receipt"] and not core["attempts"]
    assert core["vceg"] == core["template"] == DRAFTS[key]["text"]
    assert stats["costs"]["vceg"]["writer_calls"] == 0


def test_no_subtotal_without_disputed_named_balance():
    base = CONTEXT["history"][:-1]
    for text in (
        "15+25=40.",
        "15+25=40. So, Michelle used 25 blue beads.",
        "15+25=40. So, Michelle used 24 silver beads.",
        "15+25=40. So, Michelle did not use 25 silver beads.",
        "15+25=41. So, Michelle used 25 silver beads.",
        "14+26=40. So, Michelle used 26 silver beads.",
        "30+10=40. So, Michelle used 10 silver beads.",
    ):
        _deny([*base, dict(user="Student", text=text)])


def test_no_subtotal_with_completed_action_or_terminal_history():
    for user in ("Teacher", "Student"):
        for text in ("The subtotal is 30.", "15+15", "15 plus 15",
                     "The answer is 10.", "40-5-2*5-(5+2*5)", "40-(5+5*2+(5+5*2))"):
            _deny([dict(user=user, text=text), *CONTEXT["history"]])
