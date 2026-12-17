"""Local-only synthetic contracts. No production release, roster, or data are read."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
import decision_w2 as w
sys.path.insert(0, str(w.PRE))
import gate, decision, lineage, probe
sys.path.pop(0)

SPLIT = {"probe": ["b00"], "s1": ["b01", "b02", "b03", "b04"], "s2": ["b05", "b06", "b07"]}
METADATA = {"n_in": 100, "finish": "stop", "input_sha": "1" * 64}


def put(root, name, obj):
    path = root / name
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(obj if isinstance(obj, bytes) else gate.code(obj))


def fake_row(key):
    x = r"\boxed{1}"
    y = r"\boxed{2}"
    changed = key[1] in ("A", "C")
    ans = (x if key[1] == "C" else y) if changed else (x if key[3] % 2 else y)
    row = dict(METADATA, key=list(key), seed=key[-1], ids=[1] * (737 if changed else 1),
               cap=1600, closed_n=1, n800=ans, n1600=ans, closed=ans)
    if changed:
        row.update(closed_n=751, closed=x if key[1] == "A" else y,
                   redo=dict(METADATA, seed=gate.seed(key[-1], "close"), ids=[0], cap=50))
        row["redo"]["n_in"] = 850
    return row


def seal(root, name, files):
    text = "".join(w.digest(root / n) + "  " + n + "\n" for n in sorted(files))
    put(root, name, text.encode())
    return w.digest(root / name)


def stage_fixture(root, cfg, job, seconds, metrics=None):
    name = cfg["stage"]
    put(root, "stage.json", cfg)
    for n in ("env.sh", "weights.json", "student_prompt.txt", "student_final_transfer_prompt.txt",
              "gate.py", "teacher_prompt.txt"):
        if n == "teacher_prompt.txt" and name != "teach":
            continue
        put(root, n, (w.PRE / n).read_bytes())
    worker = (w.PRE / "worker.py").read_text()
    batch = ("00:%02d:00" % (cfg["ceiling_seconds"]//60)).encode()
    if name != "teach":
        worker = worker.replace("cfg['stage']in ['probe','remaining']", "cfg['stage']in ['probe','s1','s2','s3']")
        worker = (worker[:worker.index(" assert 'confirmation' not in cfg")] +
                  " assert 'confirmation' not in cfg and cfg['blocks']==" + repr(cfg["blocks"]) +
                  " and torch.cuda.get_device_properties(0).total_memory>=75*2**30\n" +
                  worker[worker.index(" engine=student()"):])
        put(w.WAVE, "logs/" + name + ".job", job.encode())
    put(root, "worker.py", worker.encode())
    put(root, "discovery.sbatch", batch)
    files = {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()}
    result = {p for p in files if p.startswith("outputs/")}
    bundle = seal(root, "stage.sha256", files - result)
    put(root, "run_record.json", dict(job=job, stage=name, bundle=bundle))
    put(root, "accounting.psv", "".join(
        f"{job}{part}|COMPLETED|0:0|{seconds}|gres/gpu=1\n" for part in ("", ".batch")).encode())
    result.add("run_record.json")
    if metrics:
        put(root, "probe_metrics.json", metrics)
        result.add("probe_metrics.json")
    return seal(root, "results.sha256", result)


def synthetic_run():
    family = {}
    for b in w.BLOCKS:
        keys = [f"fake-{b}-{i}" for i in range(8)]
        family[b] = keys
        checks = {}
        for tag, data in (("source", dict.fromkeys(keys, "q")), ("demo", dict.fromkeys(keys, "c")),
                          ("alpha", dict.fromkeys(keys, "variant")),
                          ("keys", {k: {"alpha": "1"} for k in keys})):
            path = tag + ".json"
            put(w.FROZEN / b, path, data)
            checks[tag] = w.digest(w.FROZEN / b / path)
            if tag in ("source", "demo"):
                put(w.TEACH / "in" / b, path, data)
        put(w.FROZEN / b, "checkpoint.json", checks)
        out = w.TEACH / "outputs" / b
        for tag in ("A", "B", "cold"):
            put(out, tag + ".json", {k: {"text": tag} for k in keys})
        put(out, "room.json", [{"k": k, "a": a, "t": t, "x": {"text": "x"}, "y": {"text": "y"}}
                               for k in keys for a in "ABCR" for t in (0, 1)])
    put(w.WAVE, "inventory/roster64.json", sorted(k for v in family.values() for k in v))
    frozen = gate.sha(gate.code({b: w.digest(w.FROZEN / b / "checkpoint.json") for b in w.BLOCKS}))
    teach = stage_fixture(w.TEACH, dict(stage="teach", blocks=w.BLOCKS, upstream=None,
                                      ceiling_seconds=900, frozen_sha=frozen), "116517", 2)
    plan = dict(passed=True, blocks={k: SPLIT[k] for k in ("s1", "s2")}, wall_s={"s1": 960, "s2": 900})
    seals = {}
    for i, (stage, blocks) in enumerate(SPLIT.items()):
        root = w.WAVE / "results" / stage
        for b in blocks:
            put(root, f"in/{b}/alpha.json", dict.fromkeys(family[b], "variant"))
            put(root, f"in/{b}/history.json",
                {k: dict(source="q", prior="cold", rooms={a+str(t): ["x", "y"]
                         for a in "ABCR" for t in (0,1)}) for k in family[b]})
            rows = [fake_row(key) for key in gate.schedule(family[b])]
            put(root, f"outputs/{b}.json", rows)
        metrics = None if i else dict(
            sha256=w.digest(root / "outputs/b00.json"), n=960, truncated=0, closed=384,
            tokens=sum(len(x["ids"]) + len(x.get("redo", {}).get("ids", [])) for x in rows))
        cfg = dict(stage=stage, blocks=blocks, upstream=lineage.other_hash(w.TEACH), amendment=w.AMENDMENT,
                   ceiling_seconds=plan["wall_s"].get(stage, 480), spent=(0, 100, 1060)[i],
                   probe_data=plan if i else None)
        seals[stage] = stage_fixture(root, cfg, str(90000+i), 100, metrics)
        if stage == "probe":
            plan.update(job="90000", p=100, probe_sha=seals["probe"], reserved=1960, metrics=metrics)
            put(w.WAVE, "logs/probe_gate.json", plan)
    put(w.WAVE, "logs/full_release.json", dict(passed=True, seconds=300, stages=SPLIT, results_sha256=seals))
    return teach


class Synthetic(unittest.TestCase):
    def test_release(self):
        with TemporaryDirectory(dir=w.HERE) as temp, patch.object(w, "RELEASE", Path(temp) / "fake"):
            with self.assertRaises(ValueError):
                w.release_status()
            h = {s: "0"*64 for s in SPLIT}
            doc = dict(passed=True, stages=SPLIT, results_sha256=h, seconds=100)
            for bad in (dict(passed=False), dict(passed=1), dict(seconds=2521), dict(seconds=True),
                        dict(stages={"probe": ["b00"]}), dict(stages=dict(SPLIT, s2=["b06", "b07"])),
                        dict(results_sha256={})):
                put(Path(temp), "fake", dict(doc, **bad))
                with self.assertRaises(ValueError):
                    w.release_status()
            put(Path(temp), "fake", doc)
            self.assertEqual(w.release_status()[0], doc)
            three = dict(probe=["b00"], s1=w.BLOCKS[1:4], s2=w.BLOCKS[4:6], s3=w.BLOCKS[6:])
            self.assertEqual(w.partition(three), three)

    def test_closure(self):
        key = ("xx", "A", 1, 5, "Y", 5)
        row = fake_row(key)
        self.assertEqual(w.validate_row(row, key, gate), 50)
        for bad in (dict(seed=1), dict(key=list(key)[:2]+[True,5,"Y",5]), dict(closed_n=0),
                    dict(redo=dict(row["redo"], seed=12)), dict(redo=dict(row["redo"], cap=0)),
                    dict(ids=[1]*736), dict(n1600="wrong")):
            with self.assertRaises(ValueError):
                w.validate_row(dict(row, **bad), key, gate)
        short = fake_row(("xx", "R", 1, 5, "Y", 5))
        short["closed"] = "altered"
        with self.assertRaises(ValueError):
            w.validate_row(short, tuple(short["key"]), gate)

    def test_e2e(self):
        source = (w.PRE / "worker.py").read_bytes()
        with TemporaryDirectory(dir=w.HERE) as td:
            tmp = Path(td)
            pre = tmp / "preflight"
            put(pre, "worker.py", source)
            put(pre, "discovery.sbatch.in", b"@LIMIT@")
            for n in ("gate.py", "env.sh", "student_prompt.txt", "teacher_prompt.txt",
                      "student_final_transfer_prompt.txt", "weights.json"):
                put(pre, n, b"synthetic")
            with patch.multiple(w, HERE=tmp, PRE=pre, WAVE=tmp, FROZEN=tmp / "frozen",
                                TEACH=tmp / "teach", RELEASE=tmp / "logs/full_release.json",
                                ROSTER=tmp / "inventory/roster64.json"), patch.object(lineage, "ROOT", pre):
                expected = synthetic_run()
                with patch.object(w, "TEACH_SEAL", expected), patch.object(
                     w, "frozen_code", return_value=(decision,gate,lineage,probe)):
                    w.main()
                    scored = tmp / "scored"
                    result = w.read(scored / "report_gate.json")
                    self.assertEqual((result["decision"]["L"], result["decision"]["P"]), ("C","A"))
                    self.assertTrue(result["decision"]["advance"])
                    self.assertEqual(len(result["counts"]), 9)
                    self.assertEqual(result["counts"]["closed/all"]["A"]["n"], 1536)
                    text = (scored / "REPORT.md").read_text()
                    self.assertIn("七项发现条件全部通过", text)
                    self.assertIn("C-A", text)
                    self.assertEqual(text.count(" → "), 25)
                    with self.assertRaises(ValueError):
                        w.main()
                    payload = w.read(scored / "decision.json")
                    for row in payload["rows"]:
                        row.update(n800="H", n1600="H", closed="H")
                    keys = w.read(w.ROSTER)
                    payload["result"] = gate.decide(payload["rows"], keys, {k: dict(A="a", B="b", C="c") for k in keys})
                    tied = tmp / "tied"
                    w.publish(payload, result["lineage"], gate, w.ROSTER, tied)
                    summary = w.read(tied / "report_gate.json")
                    self.assertFalse(summary["decision"]["advance"])
                    self.assertIn("unique", summary["failed"])
                    self.assertIn("0（同臂）", (tied / "REPORT.md").read_text())
                    doc, seal_hash = w.release_status()
                    put(tmp, "results/s2/outputs/b07.json", [])
                    with self.assertRaisesRegex(ValueError, "Manifest mismatch"):
                        w.audit(doc, seal_hash, gate, lineage, probe)


if __name__ == "__main__":
    unittest.main(verbosity=2)
