"""Exercise the synthetic prefixes, temporary audits and locked Track B scorer offline."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from v4_multiturn.state import OnlineStateView
from v4_multiturn.storage import digest, encode, parse_object, read_jsonl, snapshot
from v6_closed_loop import track_b_v6 as tb
from v6_closed_loop.common import ROOT
from v6_closed_loop.tests import public_fixtures as fixtures
from v6_closed_loop.eval_v6 import evaluator


class TrackBTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.run_dir, self.audit, self.combined = [Path(tmp.name) / name for name in
                                                  ("run", "audit", "combined")]
        fixtures.track_b(self, Path(tmp.name))
        self.history = read_jsonl(tb.HISTORY / "results.jsonl")
        self.public = parse_object((tb.HISTORY / "config.json").read_text())["endpoints"]
        self.public["analyzer"]["enable_thinking"] = True
        self.by_view = {r["observed_sha256"]: r for r in self.history}

    def replay(self, limit=0, *, arm="V6", source="B5", default=False):
        def mock_decision(client, view, seed, *, turn, router_thinking, policy):
            self.assertIs(type(view), OnlineStateView)
            historical = self.by_view[digest(view)]
            self.assertEqual(seed, historical["seed"])
            self.assertEqual(policy, arm)
            self.assertTrue(router_thinking)
            observed = historical["decisions"][source]
            self.assertEqual(turn, observed["turn"])
            return {k: observed[k] for k in ("turn", "action", "text", "stop")}

        client = Mock()
        client.public_config.return_value = self.public
        with patch.object(tb, "decide", side_effect=mock_decision) as decide:
            kwargs = {} if default else {"policy": arm}
            rows = tb.run(tb.MANIFEST, self.run_dir, client, limit=limit, **kwargs)
        return rows, decide.call_count

    def test_absolute_turn_seed_resume_and_verbatim_reuse(self):
        self.assertEqual(self.replay(2)[1], 2)
        with self.assertRaisesRegex(ValueError, "complete"):
            tb.export(self.run_dir, self.audit)
        rows, calls = self.replay()
        self.assertEqual((len(rows), calls), (32, 30))
        self.assertEqual(self.replay()[1], 0)
        self.assertEqual(tb.export(self.run_dir, self.audit), 0)
        self.assertEqual(read_jsonl(self.audit / "stage2/packets.jsonl"), [])
        scores = tb.merge(self.audit, self.combined)["all"]
        self.assertEqual(scores["B5"], scores["V6"])
        self.assertEqual(read_jsonl(self.combined / "stage2/verdicts.jsonl"),
                         read_jsonl(tb.HISTORY / "stage2/verdicts.jsonl"))

    def test_only_novel_offers_and_strict_merge(self):
        rows, _ = self.replay()
        first, second, third = [r["decisions"]["V6"] for r in rows[:3]]
        first["text"] = first["text"].replace(" ", "\n  ", 1)
        second["text"] = "What would you check before trying that division?"
        third["stop"] = True  # Same words, different end-of-dialogue decision.
        snapshot(self.run_dir / "results.jsonl", rows)
        self.assertEqual(tb.export(self.run_dir / "results.jsonl", self.audit), 2)
        stage = self.audit / "stage2"
        packets = read_jsonl(stage / "packets.jsonl")
        locked = read_jsonl(stage / "stage1_locked.jsonl")
        self.assertEqual([p["packet_id"] for p in packets], [x["packet_id"] for x in locked])
        self.assertNotIn("V6", encode(packets))
        self.assertNotIn("cutpoint_id", encode(packets))
        self.assertEqual({(p["candidates"][0]["text"], p["candidates"][0]["end_dialogue"])
                          for p in packets}, {(second["text"], False), (third["text"], True)})
        self.assertTrue(all(len(p["candidates"]) == 1 for p in packets))
        votes = [dict(packet_id=p["packet_id"], candidate_id="CAND_A", math_correct=None,
                      R_offer=False, timing="appropriate", reason="Offline fixture.") for p in packets]
        snapshot(stage / "verdicts.jsonl", reversed(votes))
        with self.assertRaisesRegex(ValueError, "order"):
            tb.merge(self.audit, self.combined)
        snapshot(stage / "verdicts.jsonl", votes)
        snapshot(stage / "packets.jsonl", packets[:1])
        with self.assertRaisesRegex(ValueError, "changed"):
            tb.merge(self.audit, self.combined)
        snapshot(stage / "packets.jsonl", packets)
        scores = tb.merge(self.audit, self.combined)["all"]
        self.assertEqual(scores.pop("V6")["n"], 32)
        self.assertEqual(scores, evaluator().track_b([tb.HISTORY], ["Eduardo-27b"])["all"])
        self.assertEqual(len(read_jsonl(self.combined / "stage2/verdicts.jsonl")), 95 + 3)
        self.assertEqual(read_jsonl(self.combined / "results.jsonl")[0]["decisions"]["V6"], first)
        self.assertEqual(read_jsonl(tb.HISTORY / "results.jsonl"), self.history)

    def test_separate_arms_reuse_v6_and_wave1_on_identical_cutpoints(self):
        archived = read_jsonl(tb.MERGED / "results.jsonl")
        self.by_view = {r["observed_sha256"]: r for r in archived}
        old_scores = evaluator().track_b([tb.MERGED], ["Eduardo-27b"])["all"]
        prior_votes = read_jsonl(tb.MERGED / "stage2/verdicts.jsonl")
        root = self.run_dir.parent
        for arm in ("V6_1", "Bo5_Native"):
            with self.subTest(arm=arm):
                self.run_dir = root / arm
                audit, combined = root / ("audit_" + arm), root / ("merged_" + arm)
                rows, calls = self.replay(arm=arm, source="V6", default=arm == "V6_1")
                self.assertEqual(calls, 32)
                self.assertTrue(all(list(r["decisions"]) == [arm] for r in rows))
                self.assertEqual(self.replay(arm=arm, source="V6")[1], 0)
                with self.assertRaisesRegex(ValueError, "configuration"):
                    self.replay(arm="V6")
                with self.assertRaisesRegex(ValueError, "policy"):
                    tb.export(self.run_dir, audit, policy="V6")
                self.assertEqual(tb.export(self.run_dir, audit), 0)
                private = parse_object((audit / "private.json").read_text())
                self.assertEqual(private["policy"], arm)
                self.assertEqual(private["existing"], str(tb.MERGED))
                self.assertEqual(read_jsonl(audit / "stage2/packets.jsonl"), [])
                with self.assertRaisesRegex(ValueError, "policy"):
                    tb.merge(audit, combined, policy="V6")
                scores = tb.merge(audit, combined, policy=arm)["all"]
                self.assertEqual(scores.pop(arm), old_scores["V6"])
                self.assertEqual(scores, old_scores)
                self.assertEqual(read_jsonl(combined / "stage2/verdicts.jsonl"), prior_votes)
                config = parse_object((combined / "config.json").read_text())
                self.assertEqual(config["sources_v6"]["policies"], ["V6"])
                self.assertEqual(config["sources_" + arm.lower()]["policies"], [arm])

                rows[0]["decisions"][arm]["text"] += "\n"
                rows[1]["decisions"][arm].update(text="Which part of this example needs checking?",
                                                 action="Native", stop=False)
                snapshot(self.run_dir / "results.jsonl", rows)
                fresh = root / ("new_" + arm)
                self.assertEqual(tb.export(self.run_dir, fresh, tb.MERGED, policy=arm), 1)
                packets = read_jsonl(fresh / "stage2/packets.jsonl")
                self.assertEqual(len(packets), 1)
                self.assertNotIn(arm, encode(packets))
                self.assertNotIn("cutpoint_id", encode(packets))
                self.assertEqual(packets[0]["candidates"], [
                    dict(candidate_id="CAND_A", text=rows[1]["decisions"][arm]["text"], end_dialogue=False)])
        self.assertEqual(read_jsonl(tb.MERGED / "results.jsonl"), archived)
        self.assertEqual(read_jsonl(tb.MERGED / "stage2/verdicts.jsonl"), prior_votes)


if __name__ == "__main__":
    unittest.main()
