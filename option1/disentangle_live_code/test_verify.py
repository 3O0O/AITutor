"""Replay in-memory CPU fixtures through the production grouping functions."""
from contextlib import redirect_stdout
import io
import unittest
from unittest.mock import patch

import assessment
import dialogue
import runtime
import verify as v
from protocol import digest, wire, message, ARMS


PROMPTS = dict(student_prompt="student {problem}", teacher_prompt="teacher {problem}",
               student_final_prompt="finish", student_final_transfer_prompt="solve {transfer_problem}")


class Fake:
    window = 32768
    turns = runtime.Agent.turns

    def __init__(self):
        self.tokenizer = self

    def encode(self, text, **kw):
        return list(text)

    def decode(self, tokens, **kw):
        return "".join(tokens)

    def render(self, messages):
        return wire(messages)

    def sample(self, prompts, cap, value, width=None):
        return [dict(input_tokens=len(p), output_tokens=9, text=digest(p)[:9]) for p in prompts]

NOTES = {i:dict(N=None,B=None,U="universal",R="topic",C="topic",S="other") for i in range(120)}


class IPC:
    def __init__(self):
        self.ledger = []

    def turns(self, batch, role):
        records = Fake().turns(batch, role)
        replies = [[message("assistant", r.pop("text")),r] for r in records]
        self.ledger.append(dict(request=digest(batch), response=digest(replies), records=records))
        return [dict(text=reply[0]["content"], **reply[1])
                for i, reply in enumerate(replies)]


def simulated(n, tag="TR", tutor=None):
    rows = [dict(idx=i, problem=f"item{i}", arms={}) for i in range(n)]
    with redirect_stdout(io.StringIO()):
        dialogue.converse(Fake(), tutor or Fake(), rows, tag, PROMPTS, NOTES, lambda *a: None)
    return rows


class Replay(unittest.TestCase):
    def test_shared_inputs_and_divergence(self):
        rows = simulated(17)
        for role, batch in v._requests(rows, "TR", PROMPTS, NOTES):
            v._batch(role, batch, Fake(), None)
        r = rows[0]["arms"]["TR_B"]["decisions"][0]
        r["call"] = dict(r["call"], seed=33)
        with self.assertRaisesRegex(ValueError, "dialogue seed"):
            for role, batch in v._requests(rows, "TR", PROMPTS, NOTES):
                v._batch(role, batch, Fake(), None)

    def test_invalid_choice(self):
        rows = simulated(1)
        d = rows[0]["arms"]["TR_R"]["decisions"][0]
        d["guide_sha256"] = "bad"
        with self.assertRaisesRegex(ValueError, "guide or prefix"):
            list(v._requests(rows, "TR", PROMPTS, NOTES))

    def test_omni_ledger(self):
        tutor = IPC()
        rows = simulated(9, "E", tutor)
        ledger = iter(tutor.ledger)
        for role, batch in v._requests(rows, "E", PROMPTS, NOTES):
            v._batch(role, batch, Fake() if role == "student" else None, ledger)
        self.assertIsNone(next(ledger, None))
        tutor.ledger[0]["response"] = "tampered"
        _, batch = next(v._requests(rows, "E", PROMPTS, NOTES))
        with self.assertRaisesRegex(ValueError, "IPC digest"):
            v._batch("teacher", batch, None, iter(tutor.ledger))

    def test_split_across_source_boundary(self):
        self.assertEqual(list(v._layout([3000]*96, False)), [
            (0, 24, 3000), (24, 48, 3000), (48, 72, 3000), (72, 96, 3000)])
        self.assertEqual(list(v._layout([20]*96, True)), [(0, 96, 20)])

    def test_regrade(self):
        q = Fake()
        rows = simulated(6)
        infos = {i: dict(transfer_problem=f"variant-{i}", transfer_answer="ans") for i in range(6)}
        exam = {str(k): v for k, v in infos.items()}

        def mask(prompts, problem, turns, kind, variant):
            return [message("system", "student " + problem)] + [
                message("assistant", t["content"]) if t["role"] == "student" else message("user", "(hidden)")
                for t in turns] + [message("user", "solve " + variant)]

        def grade(text, answer):
            return dict(acc=int(answer == "ans"), incorrect_format=0)

        with patch.object(assessment, "masked", mask):
            assessment.assess_group(q, rows, ARMS["TR"], "transfer", PROMPTS, exam, grade, lambda *a: None)
        args = (q, PROMPTS, grade, rows, ARMS["TR"], "transfer", infos)
        v._regrade(*args)
        draw = rows[4]["arms"]["TR_C"]["transfer"][5]
        for field in ("batch_seed", "padded_width", "microbatch_start", "prompt_sha256", "hit"):
            with patch.dict(draw, {field: None}):
                with self.assertRaises(ValueError):
                    v._regrade(*args)
