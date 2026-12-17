"""CPU tests. Run with python -B llm/test_llm.py. No model files required."""
from pathlib import Path
from types import SimpleNamespace
import unittest

import exact
import run


def record(text, uid="synthetic", truncated=False):
    return dict(id=uid, text=text, truncated=truncated, usage=dict(prompt_tokens=2, completion_tokens=1))


class CalculatorTests(unittest.TestCase):
    def test_numeric(self):
        for expr, expected in (
            ("3/7 + 1/3", "16/21"), ("isqrt(80)", "8"), ("sqrt(121)", "11"),
            ("factorial(7)/factorial(5)", "42"), ("binomial(8,3)", "56"),
            ("divisor_count(24)", "8"), ("ilog(81,3)", "4"), ("floor(-5/2)", "-3"),
            ("ceil(7/3)", "3"), ("lcm(9,6)", "18"), ("gcd(28,12)", "4"),
            ("-2%7", "5"), ("abs(3-5)", "2"), ("2**6", "64"),
            ("solve(2*x/3+7/6)", "-7/4"), ("coeff((x-3)*(x+7),1)", "4"),
        ):
            with self.subTest(expr=expr):
                self.assertEqual(exact.evaluate(expr), expected)

    def test_reject(self):
        for expr in ("", "NA", "18", "-19", "1/0", "1<<2", "2^3", "0x10+2", "1.5/3",
                     "x+1", "solve(x*x-1)", "10**(10**5)", "factorial(1000000000)",
                     "binomial(1,100)", "divisor_count(10**20)", "ilog(11,2)",
                     "2**(-5)", "sqrt(-3)", "sqrt(13)", "0**0", "x(x)", "x.__class__",
                     "open('file')", "__import__('sys')", "1+"*100+"1", "x/(x+1)",
                     "ceil()", "solve(2)", "x%2", "foo(3)", "lambda:42", "1/2 # comment"):
            with self.subTest(expr=expr):
                self.assertFalse(exact.check(record("EXPR: " + expr))["covered"])

    def test_extraction(self):
        self.assertTrue(exact.check(record("work\nEXPR: 3+4\n"))["covered"])
        self.assertFalse(exact.check(record("EXPR: 3+4", truncated=True))["covered"])
        for s in ("EXPR: 3+4\nEXPR: 2+5", "EXPR: 3+4\nmore", "Reason. EXPR: 4+3"):
            self.assertFalse(exact.check(record(s))["covered"])


class ProtocolTests(unittest.TestCase):
    def test_vote(self):
        for label in ("A", "B", "?"):
            self.assertEqual(run.parse_vote("Reason\nVOTE: " + label + "\n"), (label, True))
        for s in ("", "A", "VOTE: AB", "VOTE: A\nVOTE: B", "VOTE: B\nmore", "My VOTE: A"):
            self.assertEqual(run.parse_vote(s), ("?", False))

    def test_stages(self):
        item = dict(id="example", task="content", problem="An original question",
                    student="STUDENT_SENTINEL", candidates=["FIRST_SENTINEL", "SECOND_SENTINEL"])

        def generate(ids, prompts, limit):
            prompt, = prompts
            body = prompt[-1]["content"]
            self.assertIn(item["problem"], body)
            if not stages:
                self.assertEqual(limit, run.LIMITS["solve"])
                self.assertNotIn("SENTINEL", body)
                text = "PRIOR\nEXPR: 3**2"
            else:
                self.assertEqual(limit, run.LIMITS["vote"])
                self.assertIn("PRIOR", body)
                self.assertIn("STUDENT_SENTINEL", body)
                self.assertIn("Candidate A\nFIRST_SENTINEL\nCandidate B\nSECOND_SENTINEL", body)
                self.assertEqual("3**2 = 9" in body, len(stages) == 2 and stop != 1)
                text = "VOTE: B" if len(stages) == 1 else "VOTE: A"
                self.assertNotIn("VOTE: B\n", body)
            stages.append(body)
            return [record(text, ids[0], truncated=len(stages) == stop)]

        for role, arms in run.ARMS.items():
            for stop in (None, 1, 2):
                stages = []
                result = run.run(role, [item], generate)
                self.assertEqual(len(stages), 1 + len(arms))
                self.assertEqual(list(result["votes"]), list(arms))
                row, = result["votes"][arms[0]]
                self.assertEqual(row["vote"], "?" if stop else "B")
                self.assertEqual(row["truncated"], bool(stop))
                self.assertEqual(result["usage"]["prompt_tokens"], 2 * len(stages))
                if role == "qwen":
                    tool_row, = result["votes"]["J4"]
                    self.assertEqual(tool_row["vote"], "?" if stop == 1 else "A")
                    self.assertEqual(result["tool_coverage"]["covered"], int(stop != 1))

    def test_generation_alignment(self):
        gen = run.Generator.__new__(run.Generator)
        gen.tok = SimpleNamespace(
            apply_chat_template=lambda m, **opts: "<s>[SYSTEM_PROMPT]S[/SYSTEM_PROMPT][INST]U[/INST]",
            encode=lambda *a, **kw: [1, 2])
        gen.role, gen.eos, gen.sampling = "mistral", [3], dict
        completion = SimpleNamespace(token_ids=[42, 3], text="x", finish_reason="stop", stop_reason=3)
        output = SimpleNamespace(outputs=[completion], finished=True, prompt_token_ids=[1, 2], request_id="0")
        gen.model = SimpleNamespace(generate=lambda *a, **kw: [output])
        args = (["id"], [[dict(content="U")]], 4)
        self.assertEqual(gen(*args)[0]["token_ids"], [42, 3])
        output.prompt_token_ids.reverse()
        with self.assertRaises(ValueError):
            gen(*args)
        output.prompt_token_ids.reverse()
        with self.assertRaises(ValueError):
            gen(args[0], args[1], run.ENGINE["max_model_len"])

    def test_local_public_items_if_available(self):
        path = Path(__file__).resolve().parents[3] / "route1_preflight/interfaces/items"
        if not path.is_dir():
            self.skipTest("run beside the original public interface package")
        rows = run.read_items(path)
        self.assertEqual(len(rows), 24)
        for item in rows:
            prompt = run.solve_prompt(item["problem"])[-1]["content"]
            self.assertNotIn(item["student"], prompt)
            for candidate in item["candidates"]:
                self.assertNotIn(candidate, prompt)


if __name__ == "__main__":
    unittest.main()
