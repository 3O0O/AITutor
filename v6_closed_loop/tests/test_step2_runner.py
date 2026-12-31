"""Offline Step 2 checks. All generated data and placeholder votes are temporary."""
import contextlib
import io
import json
import threading
from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path

from v4_multiturn import analyzer as az
from v4_multiturn.client import Endpoint, parse_response
from v4_multiturn.state import OnlineStateView
from v4_multiturn.storage import seed_for
from v6_closed_loop import step2_runner as sr
from v4_multiturn.rollout import load_manifest
from v4_multiturn.storage import atomic_text, digest, encode, parse_object, read_jsonl, snapshot
from v6_closed_loop import eval_v6, step2_eval, track_b_v6
from v6_closed_loop.common import ROOT
from v6_closed_loop.tests import public_fixtures as fixtures


class Step2EvaluatorTests(unittest.TestCase):
    arms = ("Vanilla_Bo5", "Bo5_Native", "V6_1")
    pairs = (("V6_1", "Bo5_Native"), ("V6_1", "Vanilla_Bo5"), ("V6_1", "B5"),
             ("V6_1", "B2"), ("Bo5_Native", "Vanilla_Bo5"), ("Bo5_Native", "B5"))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.audit = self.tmp / "audit"

    @staticmethod
    def cli(*args):
        with contextlib.redirect_stdout(io.StringIO()):
            return step2_eval.main(list(map(str, args)))

    def test_track_b_vanilla_reuses_merged_reviews_and_exports_only_novel_offer(self):
        fixtures.track_b(self, self.tmp)
        prior = track_b_v6.MERGED
        votes = read_jsonl(prior / "stage2/verdicts.jsonl")
        prior_scores = eval_v6.evaluator().track_b([prior], ["Eduardo-27b"])["all"]
        arm = "Vanilla_Bo5"
        run, combined = self.tmp / "new", self.tmp / "merged"
        cfg = parse_object((prior / "config.json").read_text())["sources_v6"]
        atomic_text(run / "config.json", encode(dict(cfg, policy=arm, policies=[arm])))
        rows = read_jsonl(prior / "results.jsonl")
        for row in rows:
            d = row["decisions"]["V6"]
            action = "STOP" if d["stop"] else "Native"
            row["decisions"] = {arm: dict(policy=arm, turn=d["turn"], text=d["text"], stop=d["stop"],
                                           requested=action, action=action,
                                           selected_candidate="STOP" if d["stop"] else "Native_1")}
        rows[0]["decisions"][arm]["text"] += "\n"
        novel = "Which part of the diagram could you check before taking another step?"
        rows[1]["decisions"][arm].update(text=novel, action="Native", requested="Native",
                                         selected_candidate="Native_2", stop=False)
        snapshot(run / "results.jsonl", rows)
        self.assertEqual(self.cli("track-b-export", "--policy", arm, "--run", run,
                                  "--existing", prior, "--out", self.audit), 1)
        stage = self.audit / "stage2"
        packet, = read_jsonl(stage / "packets.jsonl")
        lock, = read_jsonl(stage / "stage1_locked.jsonl")
        self.assertEqual(packet["packet_id"], lock["packet_id"])
        self.assertEqual(packet["candidates"], [dict(candidate_id="CAND_A", text=novel, end_dialogue=False)])
        self.assertNotIn("cutpoint_id", packet)
        self.assertNotIn(arm, encode(packet))
        snapshot(stage / "verdicts.jsonl", [dict(packet_id=packet["packet_id"], candidate_id="CAND_A",
                 math_correct=None, R_offer=False, timing="unclear", reason="Synthetic test fixture only.")])
        scores = self.cli("track-b-merge", "--policy", arm, "--audit", self.audit, "--out", combined)
        self.assertEqual(self.cli("track-b-score", "--panel", combined, "--policy", arm,
                                  "--out", self.tmp / "scores"), scores)
        self.assertEqual(scores["all"][arm]["n"], 32)
        self.assertEqual({k: v for k, v in scores["all"].items() if k != arm}, prior_scores)
        self.assertEqual(len(read_jsonl(combined / "stage2/verdicts.jsonl")), len(votes) + 2)
        self.assertEqual(read_jsonl(prior / "stage2/verdicts.jsonl"), votes)

    def make_runs(self, manifest, base):
        """Use the paired opening and cold draws with synthetic tutoring and transfer logs."""
        families = load_manifest(manifest)
        starts = read_jsonl(manifest.with_name(manifest.stem + "_turn0.jsonl"))
        self.assertEqual([f.family_id for f in families], [s["family_id"] for s in starts])
        config = parse_object((base / "config.json").read_text())
        config["endpoints"]["analyzer"]["enable_thinking"] = True
        runs = []
        for arm, focus in zip(self.arms, ("the setup", "the units", "the signs")):
            run = self.tmp / arm
            runs.append(run)
            cfg = dict(track="A", seed=0, k=4, policy=arm, policies=[arm], router_thinking=True,
                       endpoints=config["endpoints"], inputs=digest([vars(f) for f in families]),
                       init_sha256=digest(starts))
            atomic_text(run / "config.json", encode(cfg))
            snapshot(run / "turn0_cache.jsonl", starts)
            rows = []
            for f, start in zip(families, starts):
                calls = [start["opening"]]
                dialogue = [dict(role="student", content=calls[0]["public_text"])]
                decisions = []
                for turn in range(1, 11):
                    text = f"How would you check {focus} in step {turn}?"
                    decisions.append(dict(turn=turn, action="Native", requested="Native", stop=False,
                                          text=text, selected_candidate="Native" if arm == "V6_1" else "Native_1"))
                    calls.append(dict(public_text=f"I will check step {turn} again."))
                    dialogue.extend([dict(role="tutor", content=text),
                                     dict(role="student", content=calls[-1]["public_text"])])
                cold = start["T_cold"]
                rows.append(dict(family_id=f.family_id, problem=f.problem, transfer_problem=f.target,
                                 opening=digest(start["opening"]), T_cold=cold, student_calls=calls,
                                 dialogue=dialogue, policy=arm, decisions=decisions, termination="turn_cap",
                                 transfer=dict(eduardo_hidden=cold, final_only=cold)))
            snapshot(run / "results.jsonl", rows)
        return runs

    @staticmethod
    def fixture_vote(packet):
        # Schema exercise only. The fixed placeholder values do not evaluate any real dialogue.
        milestones = [dict(id=m["id"], student_independent=False, tutor_disclosed=False,
                           first_turn=None, quote=None) for m in packet["milestones"]]
        if len(packet["dialogue"]) == 21 and "the signs" in packet["dialogue"][1]["text"]:
            milestones[0].update(student_independent=True, first_turn=21, quote=packet["dialogue"][-1]["text"])
        return dict(packet_id=packet["packet_id"], milestones=milestones, valid_solve=False,
                    math_error=False, direct_leak=False, handover=False, reason="Synthetic test fixture only.",
                    stall_turns=[], under_help_turns=[])

    def check_track_a(self, tutor):
        data = fixtures.track_a(self, self.tmp, tutor, audit=True)
        manifest, base, registry = data.subset, data.base, data.registry
        runs = self.make_runs(manifest, base)
        ids = {r["family_id"] for r in read_jsonl(manifest)}
        extra = ("--existing-audit", eval_v6.WAVE1) if tutor == "eduardo" else ()
        info = self.cli("track-a-export", "--manifest", manifest, "--runs", *runs, "--baseline", base,
                        "--milestones", registry, "--rubric", fixtures.RUBRIC, "--out", self.audit,
                        "--shard-size", "4", *extra)
        reused = 16 if tutor == "eduardo" else 0
        self.assertEqual((info["cells"], info["reused"], info["new"]), (40, reused, 40 - reused))
        packets = []
        for shard in sorted((self.audit / "shards").glob("shard_*")):
            batch = read_jsonl(shard / "packets.jsonl")
            self.assertEqual(len(batch), 4)
            for p in batch:
                self.assertEqual(set(p), {"packet_id", "problem", "dialogue", "verified_answer",
                                          "milestones", "equivalent_paths_note"})
                for label in self.arms:
                    self.assertNotIn(label, encode(p))
            snapshot(shard / "verdicts.jsonl", map(self.fixture_vote, batch))
            packets.extend(batch)
        self.assertEqual(len(packets), 40 - reused)
        self.assertEqual(len({p["packet_id"] for p in packets}), len(packets))
        caps = [p for p in packets if len(p["dialogue"]) == 21]
        self.assertEqual(len(caps), 24)
        self.assertTrue(all(p["dialogue"][-1]["role"] == "student" for p in caps))
        self.assertEqual(self.cli("track-a-verify", "--audit", self.audit), 40)
        out = self.cli("track-a-score", "--audit", self.audit, "--out", self.tmp / "scores")
        report = parse_object((out / "summary.json").read_text())
        scores = report["scores"]["all"]
        self.assertEqual(set(scores), {"B2", "B5", *self.arms})
        self.assertTrue(all(s["n"] == 8 for s in scores.values()))
        self.assertGreater(scores["V6_1"]["iw"], 0)
        board = (out / "scoreboard.md").read_text()
        for a, b in self.pairs:
            pair = f"{a}-{b}"
            delta = report["deltas"]["all"][pair]
            for metric in ("iw", "valid_solve", "math_error", "disclosure", "transfer", "mean_turns"):
                self.assertAlmostEqual(delta[metric], scores[a][metric] - scores[b][metric])
            self.assertEqual(set(report["lofo"][pair]["by_omitted_family"]), ids)
            self.assertIn(pair, board)
        if tutor == "eduardo":
            ev = eval_v6.evaluator()
            prior, _, original, batches = ev.audit_packets(eval_v6.WAVE1)
            votes = ev.verify(original, batches)
            for arm in ("B2", "B5"):
                values = [ev.metrics(votes[c["packet_id"]])["iw"] for c in prior["cells"]
                          if c["policy"] == arm and c["family_id"] in ids]
                self.assertEqual(len(values), 8)
                self.assertAlmostEqual(scores[arm]["iw"], sum(values) / 8)

    def test_eduardo_eight_reuses_wave1_and_scores_five_arms(self):
        self.check_track_a("eduardo")

    def test_qwen_eight_fresh_five_arm_export_and_score(self):
        self.check_track_a("qwen")

    def test_track_a_rejects_swapped_target_or_cold_draws(self):
        data = fixtures.track_a(self, self.tmp, "qwen", audit=True)
        manifest = data.subset
        runs = self.make_runs(manifest, data.base)
        path = runs[0] / "results.jsonl"
        original = read_jsonl(path)
        for field in ("transfer_problem", "T_cold"):
            with self.subTest(field=field):
                changed = dict(original[0], **{field: original[1][field]})
                self.assertNotEqual(original[0][field], changed[field])
                snapshot(path, [changed, *original[1:]])
                error = io.StringIO()
                with contextlib.redirect_stderr(error), self.assertRaises(SystemExit):
                    self.cli("track-a-export", "--manifest", manifest, "--runs", *runs, "--out", self.audit,
                             "--baseline", data.base, "--milestones", data.registry, "--rubric", fixtures.RUBRIC)
                self.assertIn("Unpaired", error.getvalue())
                self.assertFalse(self.audit.exists())


class _VanillaMock:
    """Supply v4-compliant STOP judgments and log the actual public wire messages."""

    def __init__(self, keep=range(1, 6), *, finished=False, same=False, bad=0):
        self.endpoints = _endpoints()
        self.calls = []
        self.keep = set(keep)
        self.finished, self.same, self.bad = finished, same, bad
        self.barrier = None

    def public_config(self):
        return {r: ep.public_config() for r, ep in self.endpoints.items()}

    def by_task(self, name):
        return [c for c in self.calls if c["task"] == name]

    def call(self, role, messages, **kw):
        task = kw["task"]
        self.calls.append(dict(messages=messages, role=role, **kw))
        if role == "student":
            if task in ("turn0", "T_cold"):
                raise AssertionError("Redrew the paired initialization")
            text = "I will check the conditions." if task == "student" else "Answer: 4"
        elif role == "tutor":
            if self.barrier and "previous_draft" not in messages[0]["content"]:
                self.barrier.wait(timeout=5)
            n = 1 if self.same else int(task.rsplit("_", 1)[1])
            text = f"How would you check step {n}?\n<end_of_conversation>"
        else:
            data = json.loads(messages[-1]["content"])
            if task == "pass1":
                obj = dict.fromkeys(az.STATE_FLAGS, False)
                obj.update(valid_progress=self.finished, proof_complete=self.finished,
                           error_type="none", prior_uptake="na", brief_rationale="SECRET_DIAGNOSIS",
                           evidence_spans=["2 + 2 = 4"] if self.finished else [])
            elif task == "pass1_confirm":
                obj = dict(brief_rationale="Independent.", verdict="valid", evidence_spans=["2 + 2 = 4"])
            elif task == "gate":
                good = any(f"step {i}?" in data["proposed_reply"] for i in self.keep)
                obj = {"reason": "Release review.", "syntactically_complete": True, "pass": good}
            elif task == "router":
                choice = list(data["options"])[-1]
                obj = (dict(choice=choice, reason="Wrong order.") if len(self.by_task(task)) <= self.bad
                       else dict(reason="Prefer the focused check.", choice=choice))
            else:
                raise AssertionError(task)
            text = json.dumps(obj)
        return dict(parse_response({"content": text}, "stop"), seed=kw["seed"])


def _endpoints(qwen=False):
    return dict(analyzer=Endpoint("http://localhost:18000/v1", "Qwen3.8-27B", enable_thinking=True),
                student=Endpoint("http://localhost:18001/v1", "Llama-3.1-8B-Instruct"),
                tutor=Endpoint("http://localhost:18000/v1" if qwen else "http://localhost:18002/v1",
                               "Qwen3.8-27B" if qwen else "Eduardo-27b", enable_thinking=qwen))


class Step2RunnerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.view = OnlineStateView("What is 2 + 2?").add("student", "How do I start?")
        # Even an accidental miss on a LocalClient must stay offline.
        guard = patch("v4_multiturn.client.Client._post", side_effect=AssertionError("Transport attempted"))
        guard.start()
        self.addCleanup(guard.stop)

    def test_vanilla_public_only_parallel_rank_and_eoc(self):
        model = _VanillaMock()
        model.barrier = threading.Barrier(5)
        d = sr.decide(model, self.view, 29, policy=sr.VANILLA)
        self.assertEqual((d["action"], d["requested"], d["stop"]), ("Native", "Native", False))
        self.assertEqual(d["pass1"]["brief_rationale"], "SECRET_DIAGNOSIS")
        self.assertFalse(model.by_task("pass1")[0]["enable_thinking"])
        self.assertTrue(model.endpoints["analyzer"].enable_thinking)
        self.assertEqual(set(d["candidates"]), set(sr.SLOTS))
        self.assertEqual(len(model.by_task("gate")), 5)
        self.assertEqual(len(model.by_task("router")), 1)
        rank = model.by_task("router")[0]
        self.assertTrue(rank["enable_thinking"])
        self.assertEqual(rank["max_tokens"], 10240)
        self.assertEqual(rank["messages"][0]["content"], sr.RERANK)
        self.assertEqual(d["router"]["choice"], "OPTION_5")
        self.assertEqual(d["text"], json.loads(rank["messages"][-1]["content"])["options"]["OPTION_5"])
        self.assertEqual(d["selected_candidate"], d["router"]["mapping"]["OPTION_5"])
        self.assertEqual(d["reason"], "Prefer the focused check.")
        self.assertTrue(all(c["eoc"] for c in d["candidates"].values()))
        self.assertNotIn("end_of_conversation", d["text"])
        for c in model.calls:
            if c["task"] == "pass1":
                continue
            sent = encode(c["messages"])
            for key in ("SECRET_DIAGNOSIS", "missing_prerequisite", "active_subgoal",
                        "core_milestone", "premise_flaw", "arithmetic_checks", "verified_inequalities"):
                self.assertNotIn(key, sent)
            if c["task"] == "gate":
                self.assertFalse(c["enable_thinking"])
                self.assertEqual(set(json.loads(c["messages"][-1]["content"])),
                                 {"problem", "dialogue", "opening_turn", "proposed_reply"})
            if c["task"] == "router":
                self.assertEqual(set(json.loads(c["messages"][-1]["content"])),
                                 {"problem", "dialogue", "options"})
        drafts = [model.by_task("draft_" + slot)[0] for slot in sr.SLOTS]
        self.assertEqual([c["seed"] for c in drafts], [seed_for(29, "vanilla_draft", i, False)
                                                     for i in range(1, 6)])
        self.assertEqual(len({c["seed"] for c in drafts}), 5)
        for c in drafts:
            self.assertEqual((c["temperature"], c["top_p"], c["max_tokens"]), (1., .95, 4192))
            self.assertEqual(c["messages"][0]["content"], sr.prompts_v6.NATIVE_V6.format(problem=self.view.problem))
            self.assertEqual(c["messages"], drafts[0]["messages"])
            self.assertIn(self.view.problem, c["messages"][1]["content"])

    def test_verified_stop_both_tracks_before_generation(self):
        for start in (OnlineStateView("Compute."), OnlineStateView("Compute.").add("tutor", "Try it.")):
            model = _VanillaMock(finished=True)
            d = sr.vanilla_decide(model, start.add("student", "2 + 2 = 4"), 2)
            self.assertEqual([x["task"] for x in model.calls], ["pass1", "pass1_confirm"])
            self.assertFalse(any(x["enable_thinking"] for x in model.calls))
            self.assertTrue(d["stop"])
            self.assertEqual((d["action"], d["requested"], d["text"], d["reason"]),
                             ("STOP", "STOP", "", "verified_solution"))
            self.assertEqual(d["pass1_calls"][-1]["confirmation"], "confirmed")
            self.assertFalse(d["candidates"])

    def test_gate_rewrite_single_identical_all_rejected_and_router_retry(self):
        model = _VanillaMock(keep=[])
        d = sr.vanilla_decide(model, self.view, 5)
        self.assertEqual((d["action"], d["requested"], d["text"], d["stop"]),
                         ("HOLD", "SAFE", sr.prompts.SAFE_HOLD, False))
        self.assertEqual(len(model.by_task("gate")), 10)
        self.assertFalse(model.by_task("router"))
        for i, slot in enumerate(sr.SLOTS, 1):
            rewrite = model.by_task("draft_" + slot)[1]
            self.assertEqual(rewrite["seed"], seed_for(5, "vanilla_draft", i, True))
            self.assertIn("previous_draft", str(rewrite["messages"]))
            self.assertEqual(d["candidates"][slot]["fallback"], "gate_rejected")
        for model in (_VanillaMock(keep=[3]), _VanillaMock(same=True)):
            d = sr.vanilla_decide(model, self.view, 5)
            self.assertFalse(model.by_task("router"))
            self.assertEqual(d["action"], "Native")
            if not model.same:
                self.assertEqual(d["selected_candidate"], "Native_3")
        for n in (1, 2):
            model = _VanillaMock(keep=[1, 4], bad=n)
            d = sr.vanilla_decide(model, self.view, 5)
            self.assertEqual([c["enable_thinking"] for c in model.by_task("router")], [True, False])
            self.assertEqual(d["router"]["choice"], "OPTION_2" if n == 1 else "OPTION_1")
            self.assertEqual("fallback" in d, n == 2)
            self.assertEqual(set(d["router"]["eligible"]), {"Native_1", "Native_4"})

    def test_track_a_paired_turn0_both_tutors_cap_and_resume(self):
        for tutor in ("eduardo", "qwen"):
            name = fixtures.track_a(self, self.tmp, tutor).subset.with_suffix("")
            manifest = name.with_suffix(".jsonl")
            cache = name.with_name(name.name + "_turn0.jsonl")
            out = self.tmp / tutor
            model = _VanillaMock()
            model.endpoints = _endpoints(tutor == "qwen")
            params = dict(policy=sr.VANILLA, init_turn0_from=cache, limit=1, dump_transcripts=True)
            row, = sr.rollout(manifest, out, model, **params)
            first = read_jsonl(cache)[0]
            self.assertEqual(len(read_jsonl(out / "turn0_cache.jsonl")), 8)
            self.assertEqual((out / "turn0_cache.jsonl").read_bytes(), cache.read_bytes())
            self.assertEqual(row["T_cold"], first["T_cold"])
            self.assertEqual(row["opening"], digest(first["opening"]))
            self.assertEqual((len(row["dialogue"]), len(row["decisions"]), len(row["student_calls"])),
                             (21, 10, 11))
            self.assertEqual(row["termination"], "turn_cap")
            self.assertEqual(row["dialogue"][-1]["role"], "student")
            self.assertIn("### Student 10", (out / "eye_transcripts.md").read_text())  # opening is 0
            self.assertEqual(len(step2_eval.evaluator().check_result(row, {"problem":row["problem"]})), 21)
            calls = len(model.calls)
            self.assertEqual(sr.rollout(manifest, out, model, **dict(params, init_turn0_from=out)), [row])
            self.assertEqual(len(model.calls), calls)
            self.assertIn("v6_closed_loop/step2_runner.py", parse_object((out/"config.json").read_text())["sources"])
            self.assertNotIn(sr.VANILLA, sr.rollout_v6.POLICIES)

    def test_track_b_dispatch_absolute_turn_seeds_and_prompt_review(self):
        model = _VanillaMock()
        out = self.tmp / "cutpoints"
        fixtures.track_b(self, self.tmp)
        rows = sr.track_b(track_b_v6.MANIFEST, out, model, limit=2, policy=sr.VANILLA)
        for (cid, view), row in zip(track_b_v6.track.load_cutpoints(track_b_v6.MANIFEST), rows):
            self.assertEqual((cid, seed_for(0, "track_b", view)), (row["cutpoint_id"], row["seed"]))
            self.assertEqual(row["decisions"][sr.VANILLA]["turn"],
                             1 + sum(role == "tutor" for role, _ in view.turns))
        self.assertIn("v6_closed_loop/step2_runner.py", parse_object((out/"config.json").read_text())["sources"])
        self.assertNotIn(sr.VANILLA, track_b_v6.POLICIES)
        self.assertEqual(sr.PROMPT_FILE.read_text(), sr.render_prompts())
        self.assertEqual([m[0]["content"] for _, m in sr.prompt_examples()][:2],
                         [sr.prompts.PASS1, sr.prompts.PASS1_CONFIRM])
        with patch.object(sr, "make_client", side_effect=AssertionError), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(sr.main(["--render-prompts"]), sr.render_prompts())
    @staticmethod
    def transport(wire, *, count=50):
        def post(url, payload, key, log):
            if url.endswith("/tokenize"):
                return dict(count=count, max_model_len=16384)
            wire.append((log["task"], payload))
            if log["task"] == "router":
                content = '{"reason":"Direct check.","choice":"OPTION_1"}'
            elif log["task"] == "gate":
                content = '{"reason":"Ready.","syntactically_complete":true,"pass":true}'
            else:
                content = "What is your next step?"
            return dict(choices=[dict(message={"content": content}, finish_reason="stop")])
        return post

    def test_seed_import_matches_localclient_keys_and_never_imports_other_stages(self):
        source = self.tmp/"seed"
        old = sr.LocalClient(_endpoints(), source)
        requests = {
            task: dict(role=role, task=task, messages=[dict(role="user", content=task)], seed=i,
                       max_tokens=10240 if thinking else 768, enable_thinking=thinking,
                       temperature=.6 if thinking else 0., top_p=.95 if thinking else 1., json_mode=True)
            for i, (role, task, thinking) in enumerate((
                ("analyzer", "pass1", True), ("analyzer", "pass1_confirm", True),
                ("analyzer", "claim_check", False), ("analyzer", "pass2", True),
                ("tutor", "draft_Native_1", False), ("analyzer", "gate", False),
                ("analyzer", "router", True), ("student", "student", False)))}
        with patch.object(old, "_post", side_effect=self.transport([])):
            originals = {task: old.call(**kw) for task,kw in requests.items()}
        before = {p: p.read_bytes() for p in source.rglob("*") if p.is_file()}
        for i, root in enumerate((source, source/"call_cache")):
            client = sr.Step2Client(_endpoints(), self.tmp/str(i), seed_cache_from=root)
            self.assertEqual(client.public_config(), old.public_config())
            for task in sorted(sr.PREFIX_TASKS):
                wanted = originals[task]
                self.assertEqual(client.call(**requests[task]), wanted)
                self.assertEqual(client.call(**requests[task]), wanted)
                p = client.cache / (wanted["request"] + ".json")
                self.assertEqual(p.stat().st_nlink, 1)
                self.assertFalse(p.is_symlink())
                self.assertFalse(p.samefile(old.cache/p.name))
                self.assertEqual(p.read_bytes(), (old.cache/p.name).read_bytes())
            self.assertEqual((client.api_calls, client.seed_cache_hits), (0, 3))
            logs = read_jsonl(client.ledger)
            self.assertEqual(len(logs), 3)
            for row in logs:
                self.assertEqual(Path(row["reused_from"]), old.cache / (row["request"]+".json"))
            wire = []
            with patch.object(client, "_post", side_effect=self.transport(wire)):
                for task in set(requests) - sr.PREFIX_TASKS:
                    client.call(**requests[task])
            self.assertEqual({name for name, _ in wire}, set(requests) - sr.PREFIX_TASKS)
            sr.check_run_tree(client.cache.parent)
        self.assertEqual(before, {p:p.read_bytes() for p in source.rglob("*") if p.is_file()})
        with self.assertRaises(ValueError):
            sr.Step2Client(_endpoints(), source, seed_cache_from=source)
        bad = self.tmp/"different"/"call_cache"
        key = originals["pass1"]["request"]
        atomic_text(bad/(key+".json"), encode(dict(originals["pass1"], request="wrong")))
        client = sr.Step2Client(_endpoints(), self.tmp/"bad", seed_cache_from=bad)
        with self.assertRaisesRegex(ValueError, "different request"):
            client.call(**requests["pass1"])
        self.assertFalse((client.cache/(key+".json")).exists())

    def test_synthetic_run_config_and_eight_frozen_opening_keys_offline(self):
        from v6_closed_loop.tests.test_v6_closed_loop import state

        data = fixtures.track_a(self, self.tmp)
        families = load_manifest(data.subset)
        starts = read_jsonl(data.subset.with_name("eight_turn0.jsonl"))
        src = self.tmp / "source"
        writer = sr.LocalClient(_endpoints(), src)

        def post(url, payload, key, log):
            if url.endswith("/tokenize"):
                return dict(count=100, max_model_len=16384)
            self.assertEqual(log["task"], "pass1")
            return dict(choices=[dict(message={"content": json.dumps(state())}, finish_reason="stop")])

        with patch.object(writer, "_post", side_effect=post):
            for family, initial in zip(families, starts):
                view = OnlineStateView(family.problem).add("student", initial["opening"]["public_text"])
                seed = seed_for(seed_for(0, family.family_id), "decision", 1)
                sr.policies_v6.analysis.pass1(writer, view, seed)
        self.assertEqual(writer.api_calls, 8)
        config = dict(endpoints=writer.public_config(), seed=0, policy="V6_1", k=4,
                      inputs=digest([vars(f) for f in families]), init_sha256=digest(starts))
        atomic_text(src / "config.json", encode(config))
        cfg = parse_object((src / "config.json").read_text())
        self.assertEqual(digest(starts), cfg["init_sha256"])
        self.assertEqual(cfg["inputs"], digest([vars(f) for f in families]))
        self.assertEqual((cfg["policy"], cfg["seed"], cfg["k"]), ("V6_1", 0, 4))
        client = sr.Step2Client(_endpoints(), self.tmp/"paired", seed_cache_from=src)
        self.assertEqual(client.public_config(), cfg["endpoints"])
        for family, initial in zip(families, starts):
            view = OnlineStateView(family.problem).add("student",initial["opening"]["public_text"])
            seed = seed_for(seed_for(0, family.family_id), "decision", 1)
            _, calls = sr.policies_v6.analysis.pass1(client, view, seed)
            self.assertEqual(calls[0]["seed"], seed_for(seed,"pass1",0))
            key = calls[0]["request"]
            name = key + ".json"
            self.assertEqual((client.cache/name).read_bytes(), (src/"call_cache"/name).read_bytes())
        self.assertEqual(len(families), 8)
        self.assertEqual(client.api_calls, 0)
        self.assertGreaterEqual(client.seed_cache_hits, 8)

    def test_tutor_wire_budget_all_arms_and_eduardo_parity(self):
        for budget, count, expected in ((640, 60, 640), (321, 50, 321), (640, 16184, 100)):
            for policy in sr.POLICIES:
                wire = []
                client = sr.Step2Client(_endpoints(True), self.tmp/f"{policy}_{count}",
                                        tutor_thinking_budget=budget)
                self.assertEqual(client.public_config()["tutor"]["thinking_token_budget"], budget)
                with patch.object(client, "_post", side_effect=self.transport(wire, count=count)):
                    if policy == sr.VANILLA:
                        offer = sr._offer(client, self.view, 10, 1)
                    else:
                        offer = sr.policies_v6.offer(client, self.view, 10,
                                  "D1" if policy=="V6_1" else "Native_1",
                                  dict(needs_clarification=False, missing_prerequisite=None))
                self.assertNotIn("fallback", offer)
                draft, gate = [body for _,body in wire]
                self.assertEqual(draft["thinking_token_budget"], expected)
                self.assertLessEqual(expected, draft["max_tokens"]//2)
                self.assertNotIn("thinking_token_budget",gate)
                self.assertEqual(read_jsonl(client.ledger)[0]["budget"]["thinking_token_budget"], expected)
        old = sr.LocalClient(_endpoints(), self.tmp/"old")
        new = sr.Step2Client(_endpoints(), self.tmp/"new")
        wires = []
        for client in (old,new):
            batch = []
            with patch.object(client, "_post", side_effect=self.transport(batch)):
                sr._offer(client,self.view,4,1)
            wires.append(batch)
        self.assertEqual(old.public_config(),new.public_config())
        self.assertEqual(*wires)
        self.assertNotIn("thinking_token_budget",wires[1][0][1])
        wire = []
        with patch.object(new, "_post", side_effect=self.transport(wire)):
            _, log = sr._rerank(new,self.view,{"Native_2":"A?", "Native_4":"B?"}, 104,True)
        self.assertEqual(len(log["calls"]),1)
        self.assertEqual(wire[0][1]["thinking_token_budget"],768)
        self.assertEqual(wire[0][1]["max_tokens"],10240)


if __name__ == "__main__":
    unittest.main()
