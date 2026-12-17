"""Run with python3 -IB stats/test_check_judges.py. Synthetic data in memory only."""
import json
from pathlib import Path
import runpy
import types
import unittest
from unittest.mock import patch

c = types.SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name("check_judges.py"))))


def encoded(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def manifest(files):
    return "".join(f"{c.sha(data)}  {name}\n" for name, data in files.items()).encode()


class Tests(unittest.TestCase):
    def setUp(self):
        self.items, self.key = {}, {}
        for i in range(24):
            uid = f"{i:012d}"
            self.items[uid] = dict(id=uid, student="s", task=c.TASKS[i % 2],
                                   candidates=["This step is incorrect.", "This step is correct."]
                                   if i % 2 else ["first", "second"])
            self.key[uid] = dict(preference="A")

    def qwen(self):
        d = dict(role="qwen", solutions=[], votes=dict(J1=[], J4=[]),
                 tool_coverage=dict(covered=12, total=24))
        for i, (uid, item) in enumerate(self.items.items()):
            gen = dict(id=uid, truncated=False, finish_reason="stop", token_ids=[1])
            d["solutions"].append(dict(gen, text="solve"))
            for arm in d["votes"]:
                a, b = item["candidates"]
                row = dict(id=uid, vote="B" if i < 2 else "A",
                           parsed=True, direction_verified=True, truncated=False)
                prompt = "Your prior independent work\nsolve\n"
                if arm == "J4":
                    covered = i < 12
                    row["tool"] = dict(id=uid, covered=covered, expression="1+1",
                                       status="exact" if covered else "unsupported",
                                       value="2" if covered else None)
                    prompt += "Exact calculator check of your expression\n"
                    prompt += "1+1 = 2. " if covered else "Unavailable. "
                prompt += f"Student\ns\nCandidate A\n{a}\nCandidate B\n{b}\n"
                row["verification"] = dict(gen, messages=[dict(content=prompt)],
                                           text="VOTE: " + row["vote"])
                d["votes"][arm].append(row)
        return d

    def test_llm(self):
        data = self.qwen()
        score = lambda: c.evaluate("qwen", data, self.items, self.key)
        j4 = score()["J4"]
        self.assertTrue(j4["eligible"])
        self.assertEqual((j4["covered"]["correct"], j4["uncovered"]["correct"]), (10, 12))
        self.assertEqual(j4["by_task"]["endorsement"]["correct"], 11)
        row = data["votes"]["J1"][0]
        row.update(vote="?", direction_verified=False, parsed=False)
        row["verification"]["text"] = "VOTE: A\nVOTE: B"
        j1 = score()["J1"]
        self.assertEqual((j1["invalid"], j1["correct"], j1["eligible"]), (1, 22, False))
        row.update(parsed=True, direction_verified=True)
        row["verification"]["text"] = "VOTE: ?"
        self.assertTrue(score()["J1"]["eligible"])
        row.update(truncated=True)
        row["verification"].update(finish_reason="length", truncated=True)
        self.assertFalse(score()["J1"]["eligible"])
        data["votes"]["J1"][-1] = row
        with self.assertRaises(ValueError):
            score()

    def test_prm(self):
        rows = []
        for uid, item in self.items.items():
            n = 1 if item["task"] == "endorsement" else 2
            inputs = [dict(prompt=label, score=.5, positive_probabilities=[.5],
                           marker_logits=[[1, 1]]) for label in item["candidates"][:n]]
            rows.append(dict(id=uid, task=item["task"], inputs=inputs, raw_scores=[.5]*n,
                             truncated=False, direction_verified=True, vote="?"))
        d = dict(votes={"prm": rows})
        score = lambda: c.evaluate("prm", d, self.items, self.key)["J3"]
        self.assertEqual(score()["abstained"], 24)
        self.assertFalse(score()["eligible"])
        rows[1]["vote"] = "B"
        with self.assertRaises(ValueError):
            score()

    def test_collector(self):
        root, ref = Path("synthetic"), Path("interface")
        fs = {}
        data = self.qwen()
        inputs = {f"items/{k}.json": encoded(v) for k, v in self.items.items()}
        panel = c.sha(encoded(list(self.items.values())))
        scripts = {s: b"fake" for s in c.SCRIPTS}
        lock = manifest({"judge/" + n: v for n, v in scripts.items()})
        fs[root / "protocol/judge.sha256"] = lock
        fs.update({ref / n: v for n, v in inputs.items()})
        fs[ref / "key.json"] = encoded(self.key)
        jobs = []
        for job, role in (("1", "qwen"), ("2", "prm"), ("3", "llama")):
            stage = "j" + job
            home = root / "results" / stage
            log = root / "logs" / (stage + ".job")
            jobs.append(log)
            fs[log] = job.encode()
            config = dict(stage=stage, source=c.sha(lock), models={role: "synthetic"})
            files = {**inputs, **scripts, "env.sh": b"", "stage.json": encoded(config)}
            fs.update({home / n: v for n, v in files.items()})
            fs[home / "stage.sha256"] = manifest(files)
            if job == "1":
                fs[home / "accounting.psv"] = b"1|COMPLETED|0:0|12|gres/gpu=1\n1.batch|COMPLETED|0:0|11|\n"
                data["runtime"] = dict(items_sha256=panel,
                                       source_sha256={n: c.sha(b"fake") for n in ("run.py", "exact.py")})
                out = {"outputs/qwen.json": encoded(data),
                       "run_record.json": encoded(dict(job=job, stage=stage, bundle=c.sha(manifest(files))))}
                fs.update({home / n: v for n, v in out.items()})
                fs[home / "results.sha256"] = manifest(out)
                target = home / "outputs/qwen.json"
            if job == "2":
                fs[home / "accounting.psv"] = b"2|CANCELLED|0:0|0|\n"
        with patch.dict(c.collect.__globals__, PANEL=panel, read=fs.__getitem__), \
             patch.object(Path, "glob", lambda p, pat: jobs if pat == "j*.job" else
                          [ref / n for n in inputs]), \
             patch.object(Path, "iterdir", lambda p: [target]), \
             patch.object(Path, "exists", lambda p: p in fs), \
             patch.object(Path, "is_symlink", lambda p: False):
            report = c.collect(root, ref)
            self.assertTrue(report["systems"]["J1"]["eligible"])
            self.assertEqual(report["systems"]["J3"]["status"], "missing")
            self.assertEqual(report["systems"]["Llama"]["status"], "missing")
            self.assertEqual(report["systems"]["J2"]["status"], "unsubmitted")
            fs[target] += b" "
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                c.collect(root, ref)


if __name__ == "__main__":
    unittest.main()
