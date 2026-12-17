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

    def __init__(self, last=2):
        self.last = last
        self.requests, self.samples = [], []

    def turns(self, requests, role):
        self.requests.extend(requests)
        out = []
        for chat in requests:
            if role == "student":
                response = "I will think about " + chat[-1]["content"]
            else:
                response = ("check" if chat[0]["content"].endswith(p.PERFORM) else "first")
                response += " line" + (p.STOP if len(chat) >= self.last*2 else "")
            out.append({"text": response})
        return out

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

    def test_guide_and_transcript(self):
        case = checks.synthetic()
        chats = [p.chat(case, PROMPTS, "teacher", a, None if a == "N" else "fixed guidance")
                 for a in "NCP"]
        self.assertEqual(len({p.digest(c[1:]) for c in chats}), 1)
        self.assertEqual(len({p.digest(c) for c in chats}), 3)
        self.assertEqual([c[0]["content"].count("fixed guidance") for c in chats], [0,1,1])
        self.assertEqual(chats[0][0]["content"], "Teach " + case["problem"])
        self.assertEqual(chats[2][-1]["content"], case["turns"][-1]["content"])

    def test_reject_misrouting(self):
        for arm, note in (("N","note"), ("C", None), ("P", ""), ("X","test"), ("C",p.STOP)):
            with self.assertRaises(ValueError):
                p.chat(checks.synthetic(), PROMPTS, "teacher", arm, note)

    def test_premature_or_copied_probe(self):
        rows = sources(4)
        c = dict(text="What have you tried?", output_tokens=7)
        a = dict(text="Where would you start?", output_tokens=7)
        notes = {i:"Did you check the domain?" for i in range(4)}
        b = [a, dict(a,text=a["text"]+p.STOP), c, dict(a,text=notes[3])]
        self.assertEqual(checks.pair_flags(rows,notes,dict(C=[c]*4,P=b)),[True,False,False,False])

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
        self.assertNotEqual(a, p.seed("teacher", ["x"]))
        self.assertNotEqual(a, p.seed("student", ["y"]))

    def test_sanity(self):
        self.assertTrue(checks.fluent("What would you do next?"))
        for text in [p.STOP, "Okay", "go "*70, "####"]:
            self.assertFalse(checks.fluent(text))


class Paired(unittest.TestCase):
    def test_reuse_then_diverge(self):
        q, tr, s = Fake(), Fake(), sources(1)
        done = []
        dialogue.converse(q, tr, s, "TR", PROMPTS, {0:"private math"}, lambda *args: done.append(args))
        self.assertEqual(len(done), 3)
        self.assertEqual(len(q.requests), 2)
        self.assertEqual(len(tr.requests), 6)
        self.assertNotIn("private math", p.wire(q.requests))
        arms = s[0]["arms"]
        self.assertEqual(arms["TR_N"]["turns"], arms["TR_C"]["turns"])
        self.assertNotEqual(arms["TR_N"]["turns"], arms["TR_P"]["turns"])
        self.assertEqual({r["end"] for r in arms.values()}, {"natural"})

    def test_six_source_snapshots(self):
        q, tr, s = Fake(), Fake(last=3), sources(18)
        snapshots = []
        dialogue.converse(q, tr, s, "TR", PROMPTS, {i:"note" for i in range(18)}, lambda *args: None,
                          lambda group,tag,m:snapshots.append((len(group),tag,m)))
        self.assertEqual(snapshots,[(6,"TR",m) for m in (1,2,3) for _ in range(3)])
        self.assertEqual((len(q.requests), len(tr.requests)), (72,162))

    def test_turn_limit(self):
        q, e, s = Fake(), Fake(last=14), sources(1)
        dialogue.converse(q, e, s, "E", PROMPTS, {0:"note"}, lambda *args: None)
        self.assertEqual(len(q.requests), 20)
        self.assertEqual(len(s[0]["arms"]["E_N"]["turns"]), 22)
        self.assertEqual(s[0]["arms"]["E_P"]["end"], "turn_limit")

    def test_context_limit(self):
        for response, reason in [(None, "context_limit"), ({"text": ""}, "empty_teacher")]:
            q, tr, s = Fake(), Fake(), sources(1)
            tr.turns = lambda ms, role: [response for _ in ms]
            dialogue.converse(q, tr, s, "TR", PROMPTS, {0:"note"}, lambda *args: None)
            self.assertEqual({r["end"] for r in s[0]["arms"].values()}, {reason})
            self.assertFalse(q.requests)

    def test_empty_student(self):
        q, s = Fake(), sources(1)
        q.turns = lambda ms, role: [{"text": ""} for _ in ms]
        dialogue.converse(q, Fake(), s, "E", PROMPTS, {0:"note"}, lambda *args: None)
        self.assertTrue(all(r["end"] == "empty_student" for r in s[0]["arms"].values()))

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
            row["arms"] = {a: {"turns": "x"*(4000 if a == "TR_P" else 80)} for a in arms}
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

def local_temp():
    return p.RUN / "tmp" if p.HERE == p.ROOT / "option1-code/check_live" else p.HERE.parent / "check_live_summary"
