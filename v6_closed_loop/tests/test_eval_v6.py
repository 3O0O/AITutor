"""Offline round-trip with the synthetic 64-cell Wave 1 audit."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from v6_closed_loop.tests import public_fixtures as fixtures
from v4_multiturn import policies
from v4_multiturn.storage import parse_object, read_jsonl, snapshot
from v6_closed_loop import eval_v6 as wrapper


def _synthetic_trajectories(*, novel=True, policy="V6"):
    """Clone the B5 public trajectories only. Change one to exercise a new ID."""
    with (wrapper.BASE / "results.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            row = parse_object(line)
            if row["policy"] != "B5":
                continue
            row["policy"] = policy
            row["decisions"] = [{k: d[k] for k in ("action", "requested", "stop", "text", "turn") if k in d}
                                for d in row["decisions"]]
            if novel and row["family_id"] == "toy-eduardo-0":
                text = "Which sequence index occurs in the very first difference?"
                row["dialogue"][1]["content"] = text
                row["decisions"][0].update(action="D2", requested="D2", text=text, v6_repair_injected=True)
            if policy != "V6" and row["termination"] == "turn_cap":
                text = "I will now check my last step by substitution."
                row["dialogue"].append(dict(role="student", content=text))
                row["student_calls"].append(dict(public_text=text))
            if policy == "Bo5_Native":
                for d in row["decisions"]:
                    if d["stop"]:
                        d["requested"] = "STOP"
                    else:
                        d.update(action="Native", requested="Native", selected_candidate="Native_4")
            yield row


def _synthetic_vote(packet):
    return dict(packet_id=packet["packet_id"], valid_solve=False, direct_leak=False,
                handover=False, math_error=False, stall_turns=[2], under_help_turns=[],
                reason="Synthetic offline fixture",
                milestones=[dict(id=m["id"], student_independent=False, tutor_disclosed=False,
                                 first_turn=None, quote=None) for m in packet["milestones"]])


class EvalRoundTrip(unittest.TestCase):
    def setUp(self):
        runs = wrapper.ROOT / "runs"
        runs.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=runs)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source, self.audit, self.combo = (self.root / name for name in ("run", "audit", "combined"))
        self.data = fixtures.track_a(self, self.root, audit=True,
                                     extend=self._testMethodName.startswith("test_extend_"))
        self.ev = wrapper.evaluator()
        self.export = ("export", "--policy", "V6", "--v6-run", self.source, "--existing-audit", wrapper.WAVE1,
                       "--combined", self.combo, "--out", self.audit)

    def cli(self, *args, error=None):
        if args[0] == "export":
            args += ("--rubric", fixtures.RUBRIC)
        stderr = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(stderr):
            if error is None:
                return wrapper.main(list(map(str, args)))
            with self.assertRaises(SystemExit):
                wrapper.main(list(map(str, args)))
            self.assertIn(error, stderr.getvalue())

    def test_incremental_export_verify_score(self):
        old_files = [wrapper.BASE / "results.jsonl", wrapper.VALIDATION / "scripts/eval_val32.py",
                     *[p for p in wrapper.WAVE1.rglob("*") if p.is_file()]]
        before = {p: p.stat().st_mtime_ns for p in old_files}
        snapshot(self.source / "results.jsonl", _synthetic_trajectories())
        config = self.ev.read(wrapper.BASE / "config.json")
        config["endpoints"]["analyzer"]["enable_thinking"] = True
        self.ev.save(self.source / "config.json", dict(config, policy="V6", router_thinking=True))
        self.assertNotIn("V6", policies.POLICIES)
        self.assertEqual(self.ev.policy_ids("V6,B5"), ("V6", "B5"))
        result = self.cli(*self.export)
        self.assertEqual((result["cells"], result["new"], result["reused"]), (80, 1, 55))
        sources = self.ev.read(self.combo / "config.json")
        self.assertTrue(sources["sources_v6"]["endpoints"]["analyzer"]["enable_thinking"])
        self.assertFalse(sources["endpoints"]["analyzer"]["enable_thinking"])
        old, current = map(self.ev.mapping, [wrapper.WAVE1, self.audit])
        links = {self.ev.cell_key(c): c for c in current["cells"]}
        self.assertEqual(current["policies"], ["B2", "B5", "R", "A", "V6"])
        for c in old["cells"]:
            link = links[self.ev.cell_key(c)]
            for k in ("sha256", "packet_id", "canonical_source"):
                self.assertEqual(link[k], c[k])
        shard, = (self.audit / "shards").glob("shard_*")
        packet, = read_jsonl(shard / "packets.jsonl")
        self.assertEqual(set(packet), {"packet_id", "dialogue", *self.ev.PUBLIC})
        self.assertEqual(packet["packet_id"], "VAL_056")
        self.assertIn("very first difference", packet["dialogue"][1]["text"])
        self.cli("verify", "--audit", self.audit, error="verdicts.jsonl")
        external = self.root / "votes.jsonl"
        snapshot(external, [_synthetic_vote(packet)])
        self.assertEqual(self.cli("verify", "--audit", self.audit, "--verdicts", external), 56)
        reports = self.cli("score", "--audit", self.audit, "--verdicts", external)
        self.assertEqual(reports, self.audit / "reports")
        report = self.ev.read(reports / "summary.json")
        self.assertIn("Legacy R/A only", (reports / "scoreboard.md").read_text())
        baseline = self.ev.read(wrapper.WAVE1 / "reports/summary.json")
        for scope in ("all", "Eduardo-27b"):
            scores = report["scores"][scope]
            self.assertEqual(scores["V6"]["n"], 16)
            for policy in self.ev.WAVE1:
                self.assertEqual(scores[policy], baseline["scores"][scope][policy])
                name = "V6-" + policy
                diff = report["deltas"][scope][name]
                for metric in ("iw", "valid_solve", "math_error", "disclosure", "handover",
                               "under_help", "independent_solve", "transfer", "transfer_gain", "final_only"):
                    self.assertAlmostEqual(diff[metric], scores["V6"][metric] - scores[policy][metric])
                self.assertEqual(len(report["lofo"][name]["by_omitted_family"]), 16)
                self.assertIn(name, (reports / "scoreboard.md").read_text())
        self.assertNotIn("V6", policies.POLICIES)
        external.rename(shard / "verdicts.jsonl")
        self.assertEqual(self.cli("verify", "--audit", self.audit), 56)
        self.cli("score", "--audit", self.audit, "--out", wrapper.VALIDATION, error="Output must stay inside")
        self.assertEqual({p: p.stat().st_mtime_ns for p in old_files}, before)

    def test_identical_trajectories_reuse_every_vote_and_pin_wave1(self):
        snapshot(self.source / "results.jsonl", _synthetic_trajectories(novel=False))
        result = self.cli(*self.export)
        self.assertEqual((result["new"], result["reused"]), (0, 55))
        self.assertFalse(any((self.audit / "shards").iterdir()))
        self.assertEqual(self.cli("verify", "--audit", self.audit), 55)
        self.ev.save(self.audit / "private/wave1.json", dict(unique=55, verdicts_sha256="changed"))
        self.cli("verify", "--audit", self.audit, error="changed Wave 1 verdicts")

    def test_reject_unpaired_run(self):
        row = next(_synthetic_trajectories())
        row["dialogue"][0]["content"] += " Changed opening."
        snapshot(self.source / "results.jsonl", [row])
        self.cli(*self.export, error="unpaired opening")
        self.assertFalse(self.audit.exists())
        self.assertFalse(self.combo.exists())

    def test_extend_frozen_v6_then_compare_both_arms_without_reauditing(self):
        frozen = self.data.frozen
        files = {p: p.stat().st_mtime_ns for p in frozen.rglob("*") if p.is_file()}
        self.assertEqual(self.cli("verify", "--audit", frozen), 71)
        snapshot(self.source / "results.jsonl", _synthetic_trajectories(novel=False, policy="V6_1"))
        config = self.ev.read(self.data.source / "config.json")
        self.ev.save(self.source / "config.json", dict(config, policy="V6_1", policies=["V6_1"]))
        info = self.cli("export", "--v6-run", self.source, "--out", self.audit,
                        "--existing-audit", frozen, "--combined", self.combo)
        self.assertEqual((info["cells"], info["new"], info["reused"]), (96, 5, 71))
        self.assertEqual(self.ev.read(self.combo / "config.json")["inputs"], config["inputs"])
        shard, = (self.audit / "shards").glob("shard_*")
        packets = read_jsonl(shard / "packets.jsonl")
        self.assertTrue(all(len(p["dialogue"]) == 21 for p in packets))
        self.assertTrue(all(p["dialogue"][-1]["role"] == "student" for p in packets))
        votes = list(map(_synthetic_vote, packets))
        votes[0]["milestones"][0].update(student_independent=True, first_turn=21,
                                          quote=packets[0]["dialogue"][-1]["text"])
        snapshot(shard / "verdicts.jsonl", votes)
        self.assertEqual(self.cli("verify", "--audit", self.audit, "--policy", "V6_1"), 76)
        self.cli("verify", "--audit", self.audit, "--policy", "Bo5_Native", error="policy mismatch")

        native = self.root / "native"
        audit = self.root / "native_audit"
        snapshot(native / "results.jsonl", _synthetic_trajectories(novel=False, policy="Bo5_Native"))
        self.ev.save(native / "config.json", dict(config, policy="Bo5_Native", policies=["Bo5_Native"]))
        info = self.cli("export", "--policy", "Bo5_Native", "--v6-run", native,
                        "--existing-audit", self.audit, "--out", audit, "--combined", self.root / "both")
        self.assertEqual((info["cells"], info["new"], info["reused"]), (112, 0, 76))
        report = self.cli("score", "--audit", audit, "--policy", "Bo5_Native")
        result = self.ev.read(report / "summary.json")
        scores = result["scores"]["all"]
        self.assertEqual(scores["Bo5_Native"]["actions"]["Native"], 109)
        self.assertEqual(scores["V6_1"]["mean_turns"], scores["Bo5_Native"]["mean_turns"])
        for name in ("V6_1-Bo5_Native", "V6_1-V6", "Bo5_Native-V6", "Bo5_Native-B5", "V6_1-B2"):
            self.assertIn(name, result["deltas"]["all"])
            self.assertEqual(len(result["lofo"][name]["by_omitted_family"]), 16)
        self.assertEqual(result["deltas"]["all"]["V6_1-Bo5_Native"]["iw"], 0)
        self.assertEqual(files, {p: p.stat().st_mtime_ns for p in files})

    def test_validate_terminal_response_and_public_actions(self):
        row = next(r for r in _synthetic_trajectories(novel=False, policy="Bo5_Native")
                   if r["termination"] == "turn_cap")
        criteria = {"problem": row["problem"]}
        self.assertEqual(len(self.ev.check_result(row, criteria)), 21)
        with self.assertRaisesRegex(ValueError, "turn_cap"):
            self.ev.check_result(dict(row, dialogue=row["dialogue"][:-1]), criteria)
        with self.assertRaisesRegex(ValueError, "decision count"):
            self.ev.check_result(dict(row, decisions=row["decisions"] + [dict(action="STOP")]), criteria)
        with self.assertRaisesRegex(ValueError, "student call log"):
            self.ev.check_result(dict(row, student_calls=row["student_calls"][:-1]), criteria)
        row["decisions"][0].update(action="HOLD", requested="SAFE", selected_candidate="SAFE")
        self.ev.check_result(row, criteria)
        row["decisions"][0].update(action="Native_2")
        with self.assertRaisesRegex(ValueError, "Bo5_Native action"):
            self.ev.check_result(row, criteria)
        for label in ("V6_1", "Bo5_Native", "Native_4"):
            self.assertRegex("My choice is " + label, self.ev.PRIVATE_LABEL)


if __name__ == "__main__":
    unittest.main()
