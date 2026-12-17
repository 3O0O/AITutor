"""Verify the frozen Gate 0 files against the four original XES3G5M releases.

Run with audit/longtutor/.venv/bin/python -B audit/v2_certify/gate0/test_gate0_cohort.py
from the repository root. The verifier only reads files.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import json
import sys
import re
import unittest
import unicodedata

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / "third_party" / "LongTutor" / "data" / "XES3G5M"
sys.dont_write_bytecode = True
if __package__:
    from .build_gate0_cohort import Corpus, GOLD_TEXT_ALIASES, screen
else:
    from build_gate0_cohort import Corpus, GOLD_TEXT_ALIASES, screen

SILVER = "pipeline_an_scale.jsonl"
GOLD = "human_an_updated.jsonl"
QUESTIONS = "questions.jsonl"
SEQUENCES = "sequences_long.jsonl"
PUBLIC = "gate0_public_inputs.jsonl"
PRIVATE = "gate0_private_key.jsonl"
MANIFEST = "gate0_manifest.json"
SHEET = "gate0_inspection_sheet.md"
CODES = {
    "Transfer Deficit": "TD", "Procedural Error": "PE",
    "Recall Failure": "RF", "Conceptual Gap": "CG",
}
PUBLIC_KEYS = {
    "episode_id", "uid", "current_qid", "target_question_public", "kc_stats",
    "top5_positive_anchors", "pinned_anchor", "recent_history_compact",
}
TOPIC_ROOTS = {"拓展思维", "知识点", "课内题型", "课内知识点", "题型"}
ORACLE_KEYS = re.compile(r"answer|analysis|diagnosis|label|gold", re.IGNORECASE)
CORE_CUES = re.compile(
    r"question[_-]?\d+[-_](?:image|img)[-_]?\d+|(?:^|\W)(?:image|img)[_-]\d+|"
    r"<\s*/?\s*(?:img|image|picture)\b|!\[[^\]]*\]\(|"
    r"\[(?:img|image|图像|图片)\b|如图|下图|上图|图中|阴影部分|折线图|统计图|条形图",
    re.IGNORECASE,
)


def jsonlines(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source]


def index(rows, key):
    result = {}
    for row in rows:
        ident = key(row)
        if ident in result:
            raise ValueError(f"Duplicate identifier {ident!r}")
        result[ident] = row
    return result


def annotation_uid(row):
    return row["_key"].split("||", 1)[0]


def forbidden_paths(obj, path=()):
    if isinstance(obj, dict):
        for key, value in obj.items():
            current = path + (key,)
            if ORACLE_KEYS.search(key):
                yield ".".join(current)
            yield from forbidden_paths(value, current)
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            yield from forbidden_paths(value, path + (str(i),))


def normalized_text(value):
    normal = unicodedata.normalize("NFKC", value).replace("。", ".").replace("、", ",")
    return re.sub(r"[\s$]+", "", normal).rstrip(".,?!")


def content_signature(info):
    return (normalized_text(info["content"]), tuple(sorted(
        normalized_text(v) for v in info["options"].values()
    )))


def can_allocate(choices, quotas):
    """Independent bipartite matching from requested class slots to distinct texts."""
    owner = {}

    def match(label, visited):
        for target in choices[label]:
            if target in visited:
                continue
            visited.add(target)
            if target not in owner or match(owner[target], visited):
                owner[target] = label
                return True
        return False

    return all(match(label, set()) for label, amount in quotas.items() for _ in range(amount))


class Gate0Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.silver = index(jsonlines(SOURCE / SILVER), annotation_uid)
        cls.gold = index(jsonlines(SOURCE / GOLD), annotation_uid)
        cls.questions = {r["id"]: r["info"] for r in index(
            jsonlines(SOURCE / QUESTIONS), lambda r: r["id"]
        ).values()}
        cls.sequences = {r["uid"]: r["sequence"] for r in index(
            jsonlines(SOURCE / SEQUENCES), lambda r: r["uid"]
        ).values()}
        cls.public = index(jsonlines(HERE / PUBLIC), lambda r: r["episode_id"])
        cls.private = index(jsonlines(HERE / PRIVATE), lambda r: r["episode_id"])
        cls.manifest = json.loads((HERE / MANIFEST).read_text(encoding="utf-8"))

        cls.lines = {}
        for name, ids in (
            (SILVER, cls.silver), (SEQUENCES, cls.sequences), (QUESTIONS, cls.questions),
        ):
            cls.lines[name] = {ident: n for n, ident in enumerate(ids, start=1)}
        cls.topics = {
            qid: {path for path in q["concepts"] if path.split("----")[0] in TOPIC_ROOTS}
            for qid, q in cls.questions.items()
        }

        cls.signatures = {qid: content_signature(info) for qid, info in cls.questions.items()}
        cls.gold_qids = {cls.sequences[uid][-1]["question"] for uid in cls.gold}
        cls.gold_texts = {cls.signatures[qid] for qid in cls.gold_qids}

        cls.flags = {qid: screen(qid, info) for qid, info in cls.questions.items()}

    def ranked(self, uid):
        seq = self.sequences[uid]
        qid = seq[-1]["question"]
        by_id = {event["question"]: (i, event) for i, event in enumerate(seq[:-1])}
        candidates = []
        for past, (i, event) in by_id.items():
            if (event["response"] == 1 and event["timestamp"] < seq[-1]["timestamp"]
                    and self.topics[past] & self.topics[qid] and not self.flags[past]
                    and self.signatures[qid] != self.signatures[past]):
                candidates.append((i, past))
        return [past for _, past in sorted(candidates, reverse=True)]

    def test_gold_exclusion_and_episode_identity(self):
        self.assertEqual(len(self.gold), 1000)
        self.assertEqual(self.public.keys(), self.private.keys())
        self.assertEqual(list(self.public), [f"G0-{i:03d}" for i in range(1, 41)])
        uids = {p["uid"] for p in self.public.values()}
        targets = {p["current_qid"] for p in self.public.values()}
        self.assertEqual(len(uids), 40)
        self.assertEqual(len(targets), 40)
        self.assertTrue(uids <= self.silver.keys())
        self.assertFalse(uids.intersection(self.gold))
        self.assertFalse(targets & self.gold_qids)
        self.assertFalse(targets.intersection(GOLD_TEXT_ALIASES))
        self.assertTrue(set(GOLD_TEXT_ALIASES.values()) <= self.gold_qids)
        target_texts = {self.signatures[qid] for qid in targets}
        self.assertEqual(len(target_texts), 40)
        self.assertFalse(target_texts & self.gold_texts)
        for episode, row in self.public.items():
            with self.subTest(episode=episode):
                last = self.sequences[row["uid"]][-1]
                self.assertEqual(last["question"], row["current_qid"])
                self.assertEqual(last["response"], 0)
                self.assertTrue(all(
                    self.signatures[e["question"]] != self.signatures[last["question"]]
                    for e in self.sequences[row["uid"]][:-1]
                ))

    def pool_stages(self):
        stages = defaultdict(list)
        for uid, source in self.silver.items():
            seq = self.sequences[uid]
            qid = seq[-1]["question"]
            fp = self.signatures[qid]
            label = CODES[source["diagnosis"]]
            passed = [
                ("all_silver", True),
                ("uid_absent_from_gold", uid not in self.gold),
                ("target_qid_absent_from_gold", qid not in self.gold_qids),
                ("no_explicit_target_image", "explicit_image" not in self.flags[qid]),
                ("no_target_diagram_or_layout_cue", "diagram_or_layout" not in self.flags[qid]),
                ("target_passes_text_quality", not self.flags[qid]),
                ("target_text_distinct_from_gold", fp not in self.gold_texts),
                ("no_reviewed_gold_alias", qid not in GOLD_TEXT_ALIASES),
                ("target_new_to_learner", all(self.signatures[e["question"]] != fp for e in seq[:-1])),
            ]
            for stage, keep in passed:
                if not keep:
                    break
                stages[stage].append((label, qid))
            else:
                if label == "CG" or self.ranked(uid):
                    stages["eligible_after_anchor_requirement"].append((label, qid))
        return stages

    def test_maximum_gold_history_absent_targets(self):
        stages = self.pool_stages()
        gold_history = {e["question"] for uid in self.gold for e in self.sequences[uid][:-1]}
        eligible = {qid for _, qid in stages["eligible_after_anchor_requirement"]}
        raw = {qid for _, qid in stages["target_qid_absent_from_gold"]}
        chosen = {row["current_qid"] for row in self.public.values()}
        receipt = self.manifest["verification"]
        self.assertEqual(receipt["id_disjoint_silver_target_qids_also_absent_from_all_gold_histories"],
                         len(raw - gold_history))
        self.assertEqual(receipt["eligible_target_qids_absent_from_all_gold_history"],
                         sorted(eligible - gold_history, key=int))
        self.assertEqual(receipt["selected_targets_present_in_gold_prior_history_qids"],
                         sorted(chosen & gold_history, key=int))
        self.assertEqual(receipt["selected_targets_absent_from_all_gold_history_qids"],
                         sorted(chosen - gold_history, key=int))
        self.assertEqual(chosen - gold_history, eligible - gold_history)
        self.assertEqual(len(chosen - gold_history), 6)

    def test_pool_funnel_and_optimal_feasible_stratification(self):
        stages = self.pool_stages()
        choices = {label: set() for label in CODES.values()}
        for label, qid in stages["eligible_after_anchor_requirement"]:
            choices[label].add(self.signatures[qid])
        for stage, pairs in stages.items():
            observed = self.manifest["pool_funnel"][stage]
            with self.subTest(stage=stage):
                self.assertEqual(observed["episodes"], len(pairs))
                self.assertEqual(observed["distinct_qids"], len({q for _, q in pairs}))
                for label in CODES.values():
                    class_ids = [qid for code, qid in pairs if code == label]
                    self.assertEqual(observed["by_class"][label], {
                        "episodes": len(class_ids), "distinct_qids": len(set(class_ids)),
                    })
        for td in [16, *range(32, -1, -1)]:
            quotas = {"TD": td, "PE": 32 - td, "CG": 4, "RF": 4}
            if can_allocate(choices, quotas):
                break
        else:
            self.fail("No source-grounded allocation for the required 40 slots")
        actual = Counter(r["silver_label"] for r in self.private.values())
        self.assertEqual(actual, quotas)
        frozen = self.manifest["pool_funnel"]["frozen_cohort"]
        self.assertEqual(frozen, {
            "episodes": 40, "distinct_qids": 40,
            "by_class": {k: {"episodes": n, "distinct_qids": n} for k, n in actual.items()},
        })

    def test_no_peer_targets_in_public_evidence(self):
        targets = {self.signatures[row["current_qid"]] for row in self.public.values()}
        for episode, row in self.public.items():
            with self.subTest(episode=episode):
                released_history = row["top5_positive_anchors"] + row["recent_history_compact"]
                released_texts = {self.signatures[item["qid"]] for item in released_history}
                self.assertFalse(released_texts & targets)

    def test_public_allowlist_and_recursive_oracle_guard(self):
        for episode, row in self.public.items():
            with self.subTest(episode=episode):
                self.assertEqual(set(row), PUBLIC_KEYS)
                self.assertEqual(list(forbidden_paths(row)), [])

    def test_public_projections_and_private_solutions(self):
        for episode, row in self.public.items():
            with self.subTest(episode=episode):
                private = self.private[episode]
                uid = row["uid"]
                qid = row["current_qid"]
                question = self.questions[qid]
                key = self.silver[uid]
                seq = self.sequences[uid]
                self.assertEqual(row["target_question_public"], {
                    "stem": question["content"], "options": question["options"],
                    "type": question["type"], "kc": question["concepts"],
                })
                self.assertEqual((uid, qid), (private["uid"], private["current_qid"]))
                self.assertEqual(private["silver_label"], CODES[key["diagnosis"]])
                self.assertEqual(private["target_official"],
                                 {k: question[k] for k in ("answer", "analysis")})
                ref = private["provenance"]
                self.assertEqual(ref["silver_key"], key["_key"])
                self.assertEqual(ref["silver_line"], self.lines[SILVER][uid])
                self.assertEqual(ref["sequence_line"], self.lines[SEQUENCES][uid])
                self.assertEqual(ref["target_turn_index"], len(seq) - 1)
                self.assertEqual(ref["target_question_line"], self.lines[QUESTIONS][qid])
                latest_idx = {e["question"]: i for i, e in enumerate(seq[:-1])}
                anchors = row["top5_positive_anchors"]
                self.assertEqual(len(ref["anchors"]), len(anchors))
                for a, a_ref in zip(anchors, ref["anchors"]):
                    aq = a["qid"]
                    info = self.questions[aq]
                    i = latest_idx[aq]
                    self.assertEqual(a, {
                        "qid": aq, "date": seq[i]["timestamp"], "kc": info["concepts"],
                        "stem": info["content"], "options": info["options"],
                    })
                    self.assertEqual(a_ref, {
                        "qid": aq, "turn_index": i, "question_line": self.lines[QUESTIONS][aq],
                    })
                    self.assertTrue(self.topics[qid] & self.topics[aq])
                pin = row["pinned_anchor"]
                pin_id = pin["qid"] if pin else None
                self.assertEqual(private["pinned_anchor_qid"], pin_id)
                official = ({k: self.questions[pin_id][k] for k in ("answer", "analysis")}
                            if pin else None)
                self.assertEqual(private["pinned_anchor_official"], official)

    def test_inspection_sheet_covers_each_key_once(self):
        rows = []
        for line in (HERE / SHEET).read_text(encoding="utf-8").splitlines():
            if line.lstrip().startswith("|"):
                cells = re.split(r"(?<!\\)\|", line.strip().strip("|"))
                cells = [cell.strip().strip("`") for cell in cells]
                if cells[0] in self.public:
                    rows.append(cells)
        self.assertCountEqual([cells[0] for cells in rows], self.public.keys())
        for cells in rows:
            episode = cells[0]
            with self.subTest(episode=episode):
                row = self.public[episode]
                private = self.private[episode]
                self.assertEqual(len(cells), 9)
                self.assertEqual(cells[1:3], [row["uid"], row["current_qid"]])
                if row["pinned_anchor"]:
                    self.assertEqual(cells[3], row["pinned_anchor"]["qid"])
                self.assertEqual(cells[4], private["silver_label"])
                self.assertTrue(all(cells[5:]))
                self.assertEqual(cells[-1], "clear / clear" if row["pinned_anchor"] else "clear / n/a")

    def test_input_output_and_code_hashes(self):
        for root, field, expected in (
            (SOURCE, "input_sha256", {SILVER, GOLD, SEQUENCES, QUESTIONS}),
            (HERE, "output_sha256", {PRIVATE, PUBLIC, SHEET}),
            (HERE, "code_sha256", {"test_gate0_cohort.py", "build_gate0_cohort.py"}),
        ):
            recorded = self.manifest[field]
            self.assertEqual(set(recorded), expected)
            for name in expected:
                with self.subTest(file=name):
                    self.assertEqual(recorded[name], sha256((root / name).read_bytes()).hexdigest())
        manifest = self.manifest.copy()
        expected = manifest.pop("manifest_payload_sha256")
        canonical = json.dumps(manifest, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        self.assertEqual(expected, sha256(canonical.encode("utf-8")).hexdigest())

    def test_public_statistics_and_history(self):
        for episode, row in self.public.items():
            with self.subTest(episode=episode):
                seq = self.sequences[row["uid"]]
                target = seq[-1]["question"]
                history = [
                    e for e in seq[:-1]
                    if e["timestamp"] < seq[-1]["timestamp"]
                    and self.signatures[e["question"]] != self.signatures[target]
                ]
                same = [e for e in history if self.topics[e["question"]] & self.topics[target]]
                stats = row["kc_stats"]
                self.assertEqual(stats, {
                    "prior_attempts": len(history), "prior_correct": sum(e["response"] for e in history),
                    "same_kc_attempts": len(same), "same_kc_correct": sum(e["response"] for e in same),
                })
                self.assertTrue(all(type(v) is int for v in stats.values()))
                expected = [{
                    "qid": e["question"], "date": e["timestamp"],
                    "kc": self.questions[e["question"]]["concepts"], "correct": bool(e["response"]),
                } for e in history[-10:]]
                self.assertEqual(row["recent_history_compact"], expected)
                self.assertTrue(all(type(item["correct"]) is bool for item in row["recent_history_compact"]))

    def test_text_only_questions_and_anchor_eligibility(self):
        for episode, row in self.public.items():
            with self.subTest(episode=episode):
                target = row["current_qid"]
                seq = self.sequences[row["uid"]]
                cutoff = seq[-1]["timestamp"]
                # Include every earlier turn when identifying the latest observed
                # result; the winning event must itself precede the target in time.
                latest = {e["question"]: e for e in seq[:-1]}
                anchors = row["top5_positive_anchors"]
                ids = [a["qid"] for a in anchors]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertEqual(ids, self.ranked(row["uid"])[:5])
                self.assertFalse(self.flags[target])
                self.assertLessEqual(len(ids), 5)
                self.assertNotIn(target, ids)
                self.assertEqual(row["pinned_anchor"], anchors[0] if ids else None)
                for qid in [target, *ids]:
                    info = self.questions[qid]
                    for text in (info["content"], *info["options"].values()):
                        self.assertNotRegex(text, CORE_CUES)
                for qid in ids:
                    self.assertEqual(latest[qid]["response"], 1)
                    self.assertLess(latest[qid]["timestamp"], cutoff)
                if CODES[self.silver[row["uid"]]["diagnosis"]] in {"TD", "PE", "RF"}:
                    self.assertTrue(ids)

    def test_retries_tied_timestamps_and_target_clones(self):
        # A same-second retry before the final index vetoes an older success.
        # A same-second attempt strictly before the target uses source-order ties.
        events = [
            ("A", 1, "08:30"), ("B", 1, "08:30"), ("C", 1, "08:30"),
            ("D", 0, "09:00"), ("D", 1, "09:00"), ("A", 0, "09:01"),
            ("E", 1, "09:02"), ("Z_copy", 1, "09:03"), ("Z", 1, "09:04"),
            ("F", 1, "09:05"), ("G", 1, "09:06"), ("B", 1, "10:00"), ("Z", 0, "10:00"),
        ]
        history = [{"question": q, "response": r, "timestamp": t} for q, r, t in events]
        ids = {q for q, _, _ in events}
        fixture = SimpleNamespace(
            seqs={"u": history}, kcs={q: {("other" if q == "F" else "kc")} for q in ids},
            flags={q: (["explicit_image"] if q == "G" else []) for q in ids},
            fingerprints={q: ("Z" if q == "Z_copy" else q) for q in ids},
        )
        indices = Corpus.anchor_indices(fixture, SimpleNamespace(uid="u", qid="Z"))
        self.assertEqual([history[i]["question"] for i in indices], ["E", "D", "C"])

    def test_negative_controls(self):
        bad_public = {"x": [{"nested": {"official_Answer": 7}}]}
        self.assertEqual(list(forbidden_paths(bad_public)), ["x.0.nested.official_Answer"])
        probe_info = {"type": "单选", "options": {"A": "3", "B": "9"}, "content": "计算 1+2"}
        self.assertFalse(screen("probe", probe_info))
        for probe in ("question_42-image_0", "<img src='x'>", "上图", "图中", "阴影部分",
                      "如图所示", "下图", "条形图", "折线图", "统计图"):
            self.assertRegex(probe, CORE_CUES)
            self.assertTrue(screen("probe", {**probe_info, "content": probe}))
            self.assertTrue(screen("probe", {**probe_info, "options": {"A": probe, "B": "9"}}))
        # A blank option or an embedded official solution also invalidates an anchor.
        self.assertTrue(screen("probe", {**probe_info, "options": {"A": "", "B": "9"}}))
        self.assertTrue(screen("probe", {**probe_info, "content": "4×3，正确答案：12。"}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
