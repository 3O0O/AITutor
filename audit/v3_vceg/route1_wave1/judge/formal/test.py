"""CPU-only synthetic wiring tests. No model files, datasets or answer keys."""
import hashlib
import json
import math
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import run

rm = run.rm
# No external dependencies. Keep real exact.check, stub its arithmetic backend only.
with patch.dict(sys.modules, sympy=SimpleNamespace(Symbol=str)):
    llm = run.adapter("llm")


def sample():
    rows = []
    for n in range(128):
        for assertion in ("first assertion", "second assertion"):
            for task, options in (("content", ["The result is x.", "The result is y."]),
                                  ("endorsement", [rm.POSITIVE, rm.NEGATIVE])):
                for order in (options, options[::-1]):
                    rows.append(dict(id=f"opaque-{len(rows)}", task=task, problem=f"problem {n}?",
                                     student=assertion, candidates=order))
    return rows[::2] + rows[1::2]  # Paired orders need not be adjacent.


def load(rows, sha=None):
    raw = json.dumps(rows).encode()
    file = Mock()
    file.is_file.return_value = True
    file.is_symlink.return_value = False
    file.read_bytes.return_value = raw
    return run.read_items(file, sha or hashlib.sha256(raw).hexdigest())


class Generator:
    def __init__(self):
        self.calls = []

    def __call__(self, ids, prompts, limit):
        self.calls.append((len(ids), limit))
        solve = limit == 512
        records = []
        for i, (uid, messages) in enumerate(zip(ids, prompts)):
            text = "Independent.\nEXPR: 1+2" if solve else ("VOTE: A" if i % 1024 != 2 else "invalid")
            records.append(dict(id=uid, request_id=f"{len(self.calls)}-{i}", messages=messages,
                                text=text, truncated=i % 1024 == 1, usage=dict(prompt_tokens=2, completion_tokens=1)))
        return records


class MarkerTokenizer:
    def encode(self, text, **kwargs):
        self.text = text
        ids = [ord(c) for c in text.replace(rm.MARK, "\U00025063").replace("<|im_end|>", "\U0002505d")]
        return SimpleNamespace(ids=ids)

    def decode(self, ids, **kwargs):
        return self.text


def fake_score(role, model, seq):
    if role == "prm":
        n = len(seq["marker_positions"])
        p = 1 / (1 + math.exp(-1))
        seq.update(score=p, marker_logits=[[0, 1]] * n, positive_probabilities=[p] * n)
    else:
        seq["score"] = float("The result is x." in seq["prompt"])


class TestWrapper(unittest.TestCase):
    def test_input(self):
        rows = sample()
        self.assertEqual(load(rows), rows)
        with self.assertRaises(ValueError):
            load(rows, "bad-sha")
        with self.assertRaises(ValueError):
            load(rows[:-1])
        for change in (dict(id=rows[1]["id"]), dict(id=" "), dict(unexpected=True),
                       dict(student="x<extra_0>"), dict(problem="new"), dict(student="other"),
                       dict(candidates=rows[0]["candidates"][::-1])):
            with self.assertRaises(ValueError):
                load([dict(rows[0], **change), *rows[1:]])
        with self.assertRaises(ValueError):
            run.unique_fields([("id", "x"), ("id", "y")])
        with self.assertRaises(ValueError):
            run.guard_tokens(rows, SimpleNamespace(all_special_tokens=["assertion"]))

    def test_roles(self):
        for role, arms in run.ARMS.items():
            self.assertEqual(run.qualified(role, list(reversed(arms))), arms)
            for bad in ([], [arms[0]] * 2, ["other"], [arms[0], "other"]):
                with self.assertRaises(ValueError):
                    run.qualified(role, bad)

    def test_generation(self):
        rows = load(sample())
        for role, names, offload in (("qwen", ("J1",), True), ("qwen", ("J4",), True),
                                     ("qwen", ("J1", "J4"), True), ("qwen", ("J1", "J4"), False),
                                     ("llama", ("Llama",), False), ("mistral", ("J2",), True)):
            gen = Generator()
            with patch.dict(llm.ENGINE, cpu_offload_gb=int(offload)), \
                    patch.object(llm.exact, "evaluate", return_value="3") as calc:
                out = run.llm_votes(llm, role, names, rows, gen)
            self.assertEqual(calc.call_count, 127 if "J4" in names else 0)  # One truncated solve.
            self.assertEqual(out["tool_coverage"], dict(covered=127, total=128) if "J4" in names else None)
            self.assertEqual(tuple(out["votes"]), names)
            self.assertEqual(gen.calls, [(128, 512)] + ([(2048, 256)] if offload and len(names) == 2
                                                      else [(1024, 256)] * len(names)))
            self.assertEqual(out["usage"]["completion_tokens"], 128 + 1024 * len(names))
            for i, sol in enumerate(out["solutions"]):
                self.assertEqual(sol["messages"], llm.solve_prompt(f"problem {i}?"))
            for arm, records in out["votes"].items():
                self.assertEqual(len(records), 1024)
                self.assertTrue(records[1]["truncated"])  # Vote truncated.
                self.assertEqual(records[4]["vote"], "?")  # Solve truncated.
                self.assertFalse(records[2]["parsed"])
                for row, record in zip(rows, records):
                    self.assertEqual(row["id"], record["id"])
                    messages = record["verification"]["messages"]
                    self.assertEqual(len(messages), 2)
                    content = messages[1]["content"]
                    self.assertIn("Student\n" + row["student"] + "\nCandidate A\n" + row["candidates"][0]
                                  + "\nCandidate B\n" + row["candidates"][1], content)
                    self.assertEqual("Exact calculator check" in content, arm == "J4")
                    self.assertEqual("tool" in record, arm == "J4")
                    self.assertNotIn(row["id"], content)
                    self.assertNotIn("VOTE: A\nVOTE:", content)

    def test_prm(self):
        rows = load(sample())
        tok = MarkerTokenizer()
        prepared = [(row, rm.encode("prm", tok, row)) for row in rows]
        with patch.object(rm, "score", fake_score):
            out = run.rm_votes("prm", prepared, None)
        self.assertEqual((out["input_count"], out["evaluations"]), (1536, 768))
        votes = out["votes"]["prm"]
        for i in range(512):
            self.assertEqual(votes[i]["id"], rows[i]["id"])
            self.assertEqual(votes[i]["inputs"], votes[i + 512]["inputs"][::-1])
            self.assertEqual((votes[i]["vote"], votes[i + 512]["vote"]),
                             ("?", "?") if rows[i]["task"] == "content" else ("A", "B"))

    def test_scalar(self):
        rows = load(sample())
        for role in ("native", "lrec"):
            prepared = [(row, [dict(prompt=c) for c in row["candidates"]]) for row in rows]
            with patch.object(rm, "score", fake_score):
                result = run.rm_votes(role, prepared, None)
            self.assertEqual(result["evaluations"], 2048)
            self.assertEqual(result["votes"][role][0]["vote"], "A")
            self.assertEqual(result["votes"][role][512]["vote"], "B")


if __name__ == "__main__":
    unittest.main()
