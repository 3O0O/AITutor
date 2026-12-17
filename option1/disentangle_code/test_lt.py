"""LongTutor protocol checks independent of the private reserve and tokenizer."""
from collections import Counter
from copy import deepcopy
import json
from types import SimpleNamespace
import unittest

import lt


def valid(label="Procedural Error"):
    return dict(memory=[dict(id=f"Q{i}", answer="一个例子 " + r"\frac{x}{2}") for i in range(1, 4)],
                diagnosis=label, reason='测试 "ok"', strategy=lt.MAP[label], content="请分步思考。")


class LongTutor(unittest.TestCase):
    def test_frozen_schema(self):
        self.assertEqual(lt.digest(lt.grammar()), lt.GRAMMAR_SHA)
        for label in lt.MAP:
            self.assertTrue(lt.validate(json.dumps(valid(label))))

    def test_strict_json(self):
        x = valid()
        for field, val in [("strategy", "Retrieval Practice"), ("content", " "), ("diagnosis", "bad"),
                           ("content", "<think>"), ("memory", x["memory"][:2]), ("new_key", "bad")]:
            broken = {**x, field: val}
            with self.assertRaises((AssertionError, KeyError)):
                lt.validate(json.dumps(broken))
        with self.assertRaises(AssertionError):
            lt.validate('{"memory": [],' + json.dumps(x)[1:])

    def test_concept_names_only(self):
        self.assertEqual(lt.route(["三角形", "面积公式"]), 3)
        self.assertEqual(lt.route(["未知"]), 0)
        self.assertEqual(lt.concepts(dict(concepts=["面积----比例----速度", "树----速度"])), ["比例", "速度"])
        with self.assertRaises(ValueError):
            lt.route(dict(answer="面积"))
        for i in range(12):
            self.assertTrue(lt.safe(lt.note(i)))
            self.assertEqual(lt.system_prompt("base", "U", i), lt.system_prompt("base", "R", 0))
            self.assertIn(lt.EVIDENCE, lt.system_prompt("base", "strong", i))
            self.assertNotIn(lt.GUIDANCE, lt.system_prompt("base", "strong", i))
            self.assertEqual(lt.system_prompt("base", "U", i) == lt.system_prompt("base", "R", i), not i)

    def test_rule_strict_thresholds(self):
        q = {"a": dict(type="matching", concepts=["root----x"]), "b": dict(type="binary", concepts=["root----x"])}
        target = dict(question="a", timestamp="2026-12-11T00:00:00Z", response=0)
        h = [dict(question="b", timestamp="2026-12-06T00:00:00Z", response=0) for _ in range(100)]
        for n, prediction in [(49, ("C", "C")), (50, ("P", "T")), (80, ("P", "T")), (81, ("R", "R"))]:
            for i, event in enumerate(h):
                event["response"] = int(i < n)
            self.assertEqual(lt.features(h, target, q)[1:], prediction)
        h[80].update(timestamp="2026-12-07T00:00:00Z", question="a")
        self.assertEqual(lt.features(h, target, q)[1:], ("P", "P"))
        with self.assertRaises(ValueError):
            lt.features(h + [target], target, q)

    def test_batch_shapes_and_shared_owners(self):
        cases = [dict(case=i, topic=int(i < 83), arms={a: dict(input_tokens=14231+i) for a in lt.ARMS})
                 for i in range(96)]
        plan = lt.batches(cases)
        self.assertEqual(len(plan), 25)
        self.assertEqual(sorted(i for b in plan for i in b["cases"]), list(range(96)))
        self.assertEqual(sum(len(b["owners"]) * len(b["cases"]) for b in plan), 275)
        self.assertTrue(all(b["width"] % 16 == 0 and len(b["cases"]) <= 4 for b in plan))
        self.assertEqual(set(Counter(tuple(b["order"]) for b in plan).values()), {4, 5})
        cases[2]["arms"]["R"]["input_tokens"] = 32000
        with self.assertRaises(ValueError):
            lt.batches(cases)

    def test_t1_exact_without_semantic_grading(self):
        a, b = ["A\t B", "C", "D"], [" A B", "c", "D"]
        m, v = lt.t1([a], [b], [[False, True, False]])
        self.assertEqual(v, [2/3])
        self.assertEqual(m["without_older_only_citation"]["em"], 1)
        self.assertEqual(m["older_only_citation"]["em"], 0)

    def test_t2_fixed_four(self):
        r, c, p, t = lt.MAP
        m = lt.t2([r, c, p, p], [r, p, p, p])
        self.assertEqual(m["accuracy"], .75)
        self.assertAlmostEqual(m["macro_f1"], .45)
        self.assertEqual(m["f1"][t], 0)

    def test_gates(self):
        m = dict(R=dict(correct=100), strong=dict(correct=100))
        d = {a: dict(accuracy=.51, macro_f1=.42) for a in lt.CONTROLS}
        d.update(R=dict(accuracy=.6, macro_f1=.5))
        self.assertTrue(all(lt.gates(m, d).values()))
        d["type_foil"]["macro_f1"] = .5
        d["rule"]["accuracy"] = .61
        m["strong"]["correct"] = 101
        self.assertFalse(any(lt.gates(m, d).values()))

    def test_blinding(self):
        plan = lt.blind_plan()
        self.assertEqual(len({x["case"] for x in plan}), 24)
        self.assertEqual(sum(x["A"] == "R" for x in plan), 12)
        rows = {(i, a): valid() for i in range(96) for a in lt.ARMS}
        keys = dict(packet=plan, rows=[dict(user="history\n\n### MEMORY QUERIES hidden")] * 96)
        packet = lt.packet(rows, keys)
        self.assertEqual(len(packet["pairs"]), 24)
        for row in packet["pairs"]:
            self.assertEqual(set(row), {"A", "B", "pair", "evidence"})
            self.assertEqual(row["evidence"], "history")

    def test_generation_policy_unchanged(self):
        saved = SimpleNamespace(temperature=.7, do_sample=True, top_k=20, top_p=.95,
                                num_beams=1, repetition_penalty=1.05, validate=lambda: None)
        q = SimpleNamespace(saved=saved, tokenizer=SimpleNamespace(eos_token_id=151645, pad_token_id=151643))
        before = deepcopy(saved)
        greedy = lt.configuration(q)
        self.assertEqual(saved, before)
        self.assertFalse(greedy.do_sample)
        self.assertEqual(greedy.max_new_tokens, 3000)

    def test_memory_headroom(self):
        self.assertLess(lt.reserve_mib(4, 16160) + 2*17408 + 4096, 81559)
        self.assertGreater(lt.reserve_mib(8, 15077), (43122167296 - 15230000000) // 2**20)

    def test_full_synthetic_replay(self):
        cases = [dict(case=i, topic=int(i < 83), arms={a: dict(input_tokens=14000,
                    prompt_sha256=lt.digest([i, "U" if i >= 83 and a == "R" else a])) for a in lt.ARMS})
                 for i in range(96)]
        plan = lt.batches(cases)
        raw = json.dumps(valid())
        pred = json.loads(raw)
        records = []
        for b, block in enumerate(plan):
            for owners in block["owners"]:
                rows = [dict(block=b, slot=j, case=i, width=block["width"], seed=42, owners=owners,
                             ids=[1, 2], raw=raw, forced=0, output_sha256=lt.digest(raw),
                             prompt_sha256=cases[i]["arms"][owners[0]]["prompt_sha256"])
                        for j, i in enumerate(block["cases"])]
                records.append(dict(seconds=12, spare_mib=12000, rows=rows))
        keys = dict(packet=lt.blind_plan(),
                    rows=[dict(case=i, label=pred["diagnosis"], memory=[x["answer"] for x in pred["memory"]],
                               rule="Recall Failure", type_foil="Conceptual Gap", user="history", old_refs=[False]*3)
                          for i in range(96)])
        m = dict(cases=cases, batch_plan=plan, private_sha256=lt.digest(keys), unique_requests=275,
                 routed=83, max_width=14000)
        tok = SimpleNamespace(eos_token_id=2, decode=lambda ids: raw)
        out, _ = lt.evaluate(m, keys, records, tok)
        self.assertFalse(out["gate"])
        self.assertEqual(out["T1"]["R"]["correct"], 288)
        self.assertEqual(out["paired_learner_95pp"]["R-U"]["macro_f1"], [0., 0.])
        records[0]["rows"][0]["prompt_sha256"] = "wrong"
        with self.assertRaises(ValueError):
            lt.evaluate(m, keys, records, tok)
