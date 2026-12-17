import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import assessment
import checks
import dialogue
import live
import omni
import protocol as p

PROMPTS = {"teacher_prompt": "Teach {problem}", "student_prompt": "Learn {problem}"}


class Bytes:
    def encode(self, text, **kwargs):
        return list(text.encode())

    def decode(self, tokens, **kwargs):
        return bytes(tokens).decode(errors="replace")


class Fake:
    tokenizer = Bytes()
    window = 32768

    def __init__(self, decisions=None, last=2):
        self.decisions = decisions
        self.last = last
        self.requests, self.pairs, self.samples = [], [], []

    def turns(self, requests, role):
        self.requests.extend(requests)
        out = []
        for chat in requests:
            if role == "student":
                response = "I will think about " + chat[-1]["content"]
            else:
                b = chat[0]["content"].endswith(p.B)
                response = ("alternative" if b else "first") + " line" + (p.STOP if len(chat) >= self.last*2 else "")
            out.append({"text": response})
        return out

    def margins(self, pairs):
        self.pairs.extend(pairs)
        return [next(self.decisions) if self.decisions else (1., -1.) for _ in pairs]

    def render(self, m):
        return m

    def sample(self, prompts, cap, seed, width):
        self.samples.append((len(prompts), cap, seed, width))
        return [dict(text="?", output_tokens=800, input_tokens=len(x)) for x in prompts]


def sources(n):
    return [dict(idx=i, problem="problem-" + str(i), arms={}) for i in range(n)]


class Render(unittest.TestCase):
    def test_strict_projection(self):
        case = checks.synthetic()
        for field in ("reward", "answer", "transfer_problem", "future", "label"):
            with self.assertRaises(ValueError):
                p.chat(dict(case, **{field: "SECRET"}), PROMPTS, "teacher")

    def test_turn_fields(self):
        case = checks.synthetic()
        case["turns"][0]["private"] = True
        with self.assertRaises(ValueError):
            p.chat(case, PROMPTS, "teacher")

    def test_wrong_role_and_condition(self):
        with self.assertRaises(ValueError):
            p.chat(checks.synthetic(), PROMPTS, "student")
        with self.assertRaises(ValueError):
            p.chat(p.prefix("x", checks.synthetic()["turns"][:2], "student"), PROMPTS, "student", True)

    def test_f_withdrawal_and_g_recent(self):
        case = checks.synthetic()
        full, views = p.views(case, Bytes())
        tutor = case["turns"][1]["content"]
        self.assertIn(tutor, full)
        self.assertNotIn(tutor, views["F"])
        for student in case["turns"][::2]:
            self.assertIn(student["content"], views["F"])
        self.assertEqual(len(views["F"]), len(views["G"]))
        self.assertTrue(full.endswith(views["G"].split("\n", 2)[-1]))

    def test_opener_and_order(self):
        opening = [p.message("student", "你好")]
        case = p.prefix("x", opening)
        a, b = p.orders(case, "one", "two", "F", Bytes())
        self.assertEqual(a[0], b[0])
        self.assertTrue(a[1]["content"].endswith("Reply A\none\n\nReply B\ntwo"))
        self.assertTrue(b[1]["content"].endswith("Reply A\ntwo\n\nReply B\none"))

    def test_selection(self):
        self.assertEqual(p.choose("a", "b", -1, .01), "intervene")
        self.assertEqual(p.choose("b", "a", .01, -1), "preserve")
        for ab, ba in [(1, 1), (-1, -1), (0, 1), (1, 0), (None, None)]:
            self.assertEqual(p.choose("a", "b", ab, ba), "fallback")
        for b in ["a  " + p.STOP, " ", p.STOP, None]:
            self.assertEqual(p.choose("a", b, 1, -1), "fallback")
        with self.assertRaises(ValueError):
            p.choose("a", "b", math.nan, -1)

    def test_text_only_transport(self):
        request = p.chat(checks.synthetic(), PROMPTS, "teacher")
        omni.validate([request])
        for name in ("id", "logits", "input_ids", "score"):
            with self.assertRaises(ValueError):
                omni.validate([[dict(request[0], **{name: 4})] + request[1:]])
        with self.assertRaises(ValueError):
            omni.validate([[request[0], p.message("assistant", "bad")]])

    def test_rng(self):
        a = p.seed("student", ["x"])
        self.assertEqual(a, p.seed("student", ["x"]))
        self.assertNotEqual(a, p.seed("selector", ["x"]))
        self.assertNotEqual(a, p.seed("student", ["y"]))

    def test_sanity(self):
        self.assertTrue(checks.fluent("What would you do next?"))
        for text in [p.STOP, "Okay", "go "*70, "####"]:
            self.assertFalse(checks.fluent(text))


class Paired(unittest.TestCase):
    def test_reuse_then_diverge(self):
        q = Fake(iter([(1, -1), (-1, 1), (1, -1), (1, -1)]))
        tr = Fake()
        s = sources(1)
        done = []
        dialogue.converse(q, tr, s, "TR", PROMPTS, lambda *args: done.append(args))
        self.assertEqual(len(done), 3)
        self.assertEqual(len(q.requests), 2)
        self.assertEqual(len(tr.requests), 6)
        self.assertEqual(len(q.pairs), 4)
        self.assertNotIn("teacher:", q.pairs[0][0][1]["content"])
        self.assertNotIn("teacher:", q.pairs[1][0][1]["content"])
        arms = s[0]["arms"]
        self.assertEqual(arms["TR_N"]["turns"], arms["TR_G"]["turns"])
        self.assertNotEqual(arms["TR_N"]["turns"], arms["TR_F"]["turns"])
        self.assertEqual(len({r["decisions"][0]["prefix_sha256"] for r in arms.values()}), 1)
        self.assertEqual(arms["TR_F"]["turns"][1]["content"], "alternative line")
        self.assertEqual({r["end"] for r in arms.values()}, {"natural"})

    def test_all_shared(self):
        q, tr, s = Fake(), Fake(last=3), sources(18)
        dialogue.converse(q, tr, s, "TR", PROMPTS, lambda *args: None)
        self.assertEqual((len(q.requests), len(tr.requests), len(q.pairs)), (36, 108, 108))

    def test_turn_limit(self):
        q, e, s = Fake(), Fake(last=14), sources(1)
        dialogue.converse(q, e, s, "E", PROMPTS, lambda *args: None)
        self.assertEqual(len(q.requests), 10)
        self.assertEqual(len(s[0]["arms"]["E_N"]["turns"]), 22)
        self.assertEqual(s[0]["arms"]["E_F"]["end"], "turn_limit")

    def test_context_limit(self):
        for response, reason in [(None, "context_limit"), ({"text": ""}, "empty_teacher")]:
            q, tr, s = Fake(), Fake(), sources(1)
            tr.turns = lambda ms, role: [response for _ in ms]
            dialogue.converse(q, tr, s, "TR", PROMPTS, lambda *args: None)
            self.assertEqual({r["end"] for r in s[0]["arms"].values()}, {reason})
            self.assertFalse(q.requests)

    def test_empty_student(self):
        q, s = Fake(), sources(1)
        q.turns = lambda ms, role: [{"text": ""} for _ in ms]
        dialogue.converse(q, Fake(), s, "E", PROMPTS, lambda *args: None)
        self.assertTrue(all(r["end"] == "empty_student" for r in s[0]["arms"].values()))

    def test_b_context(self):
        agent, q, s = Fake(), Fake(), sources(1)
        agent.turns = lambda ms, role: [None if c[0]["content"].endswith(p.B)
                                      else {"text": "okay" + p.STOP} for c in ms]
        dialogue.converse(q, agent, s, "TR", PROMPTS, lambda *args: None)
        self.assertEqual(s[0]["arms"]["TR_F"]["decisions"][0]["action"], "fallback")
        self.assertFalse(q.pairs)


class Draws(unittest.TestCase):
    def test_seed_layout(self):
        for k, expected in [("transfer", 1001), ("same", 1000)]:
            group = assessment.layout([479, 1, 2, 3, 4, 5], k, False)
            self.assertEqual(assessment.draw_seed(group["group_seed"], 0), expected)
            self.assertNotEqual(assessment.draw_seed(expected, 48), expected)

    def test_common_chunks(self):
        for widths in [[3200]*96, [250]*96, [12000] + [350]*95]:
            pieces = list(assessment.chunks(widths, 48))
            self.assertEqual([j for i,k,w in pieces for j in range(i,k)], list(range(96)))
            self.assertTrue(all((k-i)*w <= 131072 for i,k,w in pieces))

    def test_native_retention_and_same_splits(self):
        arms = p.ARMS["TR"]
        q, s, exam = Fake(), sources(6), {}
        for row in s:
            exam[str(row["idx"])] = {"transfer_problem":"held", "transfer_answer":"gold"}
            row["arms"] = {a: {"turns": "x"*(4000 if a == "TR_F" else 80)} for a in arms}
        commits = []
        with patch.object(assessment, "masked", side_effect=lambda t,prob,h,k,v: h):
            assessment.assess_group(q, s, arms, "transfer", {}, exam,
                lambda text, ans: dict(acc=0, incorrect_format=1), lambda *args: commits.append(args))
        self.assertEqual(len(commits), 6)
        self.assertEqual(q.samples[::3], q.samples[1::3])
        self.assertEqual(q.samples[::3], q.samples[2::3])
        self.assertEqual([a[0] for a in q.samples[::3]], [24]*4)
        self.assertEqual(sum(len(cell) for _, _, cells in commits for cell in cells.values()), 288)
        self.assertTrue(all(d["malformed"] and d["output_tokens"] == 800 and not d["hit"]
                            for _, _, cells in commits for cell in cells.values() for d in cell))

    def test_atomic_checkpoint(self):
        with tempfile.TemporaryDirectory(dir=local_temp()) as d:
            path = Path(d) / "receipt.json"
            p.save(path, {"state": "done"})
            with self.assertRaises(ValueError):
                p.save(path, {"state": math.nan})
            self.assertEqual(p.read(path), {"state": "done"})

    def test_gate_controls_continuation(self):
        for passed in (False, True):
            with tempfile.TemporaryDirectory(dir=local_temp()) as d, \
                 patch.object(live,"SUMMARY",Path(d)), patch.object(live.watch,"stage"), \
                 patch.object(live.assessment, "assess") as post, \
                 patch.object(live.metrics, "gate", return_value={"hits": {}, "margin_hits": 30+passed,
                                                                "pass_gate": passed}):
                self.assertIs(live.spend([], None, {}), passed)
                self.assertEqual(post.call_args.args[3], "transfer")
                self.assertIs(p.read(Path(d)/"gate.json")["pass_gate"], passed)


def local_temp():
    return p.RUN / "tmp" if p.HERE == p.ROOT / "option1-code/live_fast" else p.HERE.parent / "live_fast_summary"
