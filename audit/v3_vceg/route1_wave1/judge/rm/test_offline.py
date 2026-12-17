"""Offline, key-free, dependency-free checks. Run locally with python3 -B test_offline.py."""
import ast
import importlib.util
import json
from pathlib import Path
import re
import unittest
from types import SimpleNamespace

import run

BASE = Path(__file__).resolve().parents[3] / "route1_preflight"
META = BASE / "inventory/prm_meta"
spec = importlib.util.spec_from_file_location("fixed_interface", BASE / "experiment/interfaces_eval.py")
interface = importlib.util.module_from_spec(spec)
spec.loader.exec_module(interface)


class AsciiBPE:
    """Only for independent checks on these ASCII strings. Never imported by run.py."""
    def __init__(self):
        obj = json.loads((META / "tokenizer.json").read_text())
        self.special = {x["content"]: x["id"] for x in obj["added_tokens"]}
        self.pattern = "(" + "|".join(map(re.escape, self.special)) + ")"
        split, byte = obj["pre_tokenizer"]["pretokenizers"]
        assert byte["type"] == "ByteLevel" and not byte["add_prefix_space"] and not byte["use_regex"]
        regex = split["pattern"]["Regex"].replace(r"\p{L}\p{N}", "a-zA-Z0-9")
        self.split = re.compile(regex.replace(r"\p{L}", "[a-zA-Z]").replace(r"\p{N}", "[0-9]"))
        self.vocab = obj["model"]["vocab"]
        self.reverse = {v: k for k, v in {**self.vocab, **self.special}.items()}
        self.ranks = {tuple(s.split(" ")): n for n, s in enumerate(obj["model"]["merges"])}

    def encode(self, text, add_special_tokens=False):
        assert not add_special_tokens and text.isascii()
        ids = []
        for part in re.split(self.pattern, text):
            if part in self.special:
                ids.append(self.special[part])
                continue
            for chunk in self.split.findall(part):
                parts = list(chunk.replace(" ", "Ġ").replace("\n", "Ċ"))
                while len(parts) > 1:
                    rank, i = min((self.ranks.get(pair, float("inf")), i)
                                  for i, pair in enumerate(zip(parts, parts[1:])))
                    if rank == float("inf"):
                        break
                    parts[i:i+2] = ["".join(parts[i:i+2])]
                ids.extend(self.vocab[p] for p in parts)
        return SimpleNamespace(ids=ids)

    def decode(self, ids, skip_special_tokens):
        assert not skip_special_tokens
        return "".join(self.reverse[t] for t in ids).replace("Ġ", " ").replace("Ċ", "\n")


class Offline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = run.panel(BASE / "interfaces/items")
        cls.inv = json.loads((BASE / "models_inventory.json").read_text())

    def test_metadata_and_head(self):
        run.check_metadata("prm", META)
        for name in ["Native", "LREC"]:
            model = self.inv["models"][name]
            self.assertEqual(run.digest(model["configs"]), run.META[name.lower()])
            self.assertEqual([d["bytes"] for d in model["files"].values()], run.SIZES[name.lower()])
        idx = json.loads((META / "model.safetensors.index.json").read_text())["weight_map"]
        self.assertEqual(len(idx), 343)
        self.assertEqual({x for x in idx if x.startswith("score.")},
                         {"score.0.bias", "score.0.weight", "score.2.bias", "score.2.weight"})
        for source in META.glob("*_qwen2_rm.py.txt"):
            tree = ast.parse(source.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotIn(node.func.id, {"exec", "eval", "__import__", "open", "compile"})

    def test_framing(self):
        tok = AsciiBPE()
        self.assertEqual(tok.encode(run.MARK).ids, [151651])
        lengths = []
        for x in self.rows:
            inputs = run.encode("prm", tok, x)
            self.assertEqual([r["prompt"] for r in inputs], interface.jobs(x))
            for seq in inputs:
                lengths.append(seq["tokens"])
            for c in x["candidates"]:
                user, assistant = run.control_messages(x, c)
                self.assertEqual(assistant, {"role": "assistant", "content": c})
                self.assertEqual(user["content"], "Problem: " + x["problem"] +
                                 "\nStudent: " + x["student"] + "\n\nGold Solution: N/A")
        expected = self.inv["static_tokens"]["PRM"]["interface"]
        self.assertEqual((len(lengths), max(lengths)), (expected["sequences"], expected["longest"]))

    def test_polarity_and_order(self):
        for x in self.rows:
            cases = [[0], [0.5], [1]] if x["task"] == "endorsement" else [[0, 1], [0.5, 0.5], [1, 0]]
            for scores in cases:
                self.assertEqual(run.vote("prm", x, scores), interface.pairing(x, scores))
            for role in ("native", "lrec"):
                for values, answer in [([-2, -3], "A"), ([1, 2], "B"), ([1, 1], "?")]:
                    seqs = [dict(prompt=c, score=s) for c, s in zip(x["candidates"], values)]
                    self.assertEqual(run.vote(role, x, values), answer)
                    self.assertTrue(run.verify_direction(role, x, seqs, answer))
                    self.assertFalse(run.verify_direction(role, x, seqs, "A" if answer != "A" else "B"))

    def test_reject_bad_inputs(self):
        x = next(x for x in self.rows if x["task"] == "endorsement")
        for y in [dict(x, key="forbidden"), dict(x, student="bad <extra_0>"),
                  dict(x, candidates=[run.POSITIVE, run.POSITIVE]), dict(x, problem="<|im_start|>")]:
            with self.assertRaises(ValueError):
                run.validate(y)
        for scores in [[-1], [1.1], [float("nan")], [float("inf")]]:
            with self.assertRaises(ValueError):
                run.vote("prm", x, scores)
        seqs = [dict(marker_positions=[3], marker_logits=[[0, 1]], score=0.73105858)]
        answer = run.vote("prm", x, [0.73105858])
        self.assertTrue(run.verify_direction("prm", x, seqs, answer))
        seqs[0]["marker_logits"] = [[1, 0]]
        self.assertFalse(run.verify_direction("prm", x, seqs, answer))


if __name__ == "__main__":
    unittest.main(verbosity=2)
