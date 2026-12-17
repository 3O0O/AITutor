"""Freeze the XES3G5M Gate 0 probe. Run with --pool-only for the pre-sampling census."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
import unicodedata


HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "third_party/LongTutor/data/XES3G5M"
SILVER = "pipeline_an_scale.jsonl"
GOLD = "human_an_updated.jsonl"
BANK = "questions.jsonl"
SEQS = "sequences_long.jsonl"
PUBLIC = "gate0_public_inputs.jsonl"
PRIVATE = "gate0_private_key.jsonl"
SHEET = "gate0_inspection_sheet.md"
MANIFEST = "gate0_manifest.json"
SEED = 20261211
LABELS = {"Transfer Deficit": "TD", "Procedural Error": "PE",
          "Recall Failure": "RF", "Conceptual Gap": "CG"}
KC_ROOTS = {"拓展思维", "知识点", "课内题型", "课内知识点", "题型"}
MARKER = re.compile(
    r"(?:question|analysis|answer|option)[_-]\d+[-_]image(?:[-_]\d*)?"
    r"|<\s*(?:img|image|picture|svg)\b|!\s*\[[^\]]*\]\s*\("
    r"|[\[<【{]\s*(?:/?\s*(?:image|img|picture)(?:[_ :#-]*\d+)?|图片|插图|图像)\s*[\]>】}]"
    r"|\b(?:image|img)[_-]\d+|\\includegraphics\b|data:image/|\.(?:png|jpe?g|gif|svg|webp)\b"
    r"|[\ufffc\ufffd]", re.I)
DIAGRAM = re.compile(
    r"如图|下图|上图|图中|阴影|折线图|统计图|条形图|饼图|扇形图"
    r"|左图|右图|各图|此图|该图|看图|读图|图示|图上|图内|图里|图[①-⑳]"
    r"|图\s*[（(]?\s*\$*\s*[0-9一二三四五六七八九十甲乙丙丁]"
    r"|(?:下面|下列|以下|上面|左边|右边|左侧|右侧|下方|上方)(?:的|各个|各|这个|这些|几个|四个|三个|两个)?图"
    r"|(?:图形|图案|图像|图表|示意图|线段图)(?:如下|中|里|所示)|示意图|所示"
    r"|下表|上表|表中|如表|表格|统计表|方阵如下|(?:竖式|算式谜)(?:中|如下)")
SOLUTION = re.compile(r"(?:参考答案|正确答案|本题答案|答案|解析|解答)\s*[:：]|"
                      r"(?:选我|点击|点我).{0,6}(?:答案|解析)|(?m:^\s*(?:解|答)\s*[:：])")
# Public-facing defects discovered by reading disjoint candidate questions.
# The same exclusions apply to targets and every ranked anchor.
ITEM_DEFECTS = {
    "1501": "The requested parity depends on unstated whole-yuan pencil and eraser prices.",
    "1926": "Requested area exceeds the size of the only field unless interpreted as hypothetical capacity.",
    "2522": "Other instruments are allowed by the stem, so the two groups need not cover the club.",
    "2675": "A worked numerical guess is appended to the prompt.",
    "3287": "Nonzero integers admit infinitely many decompositions; positive domain omitted.",
    "3401": "Two ray configurations give different answers; the stem does not fix one.",
    "3500": "Two single-choice options include possible remainders.",
    "3647": "A worked numerical guess is appended to the prompt.",
    "5829": "Two alternatives are true for this single-choice question.",
    "6803": "The givens for both quantities are missing.",
}
# Verified equivalent questions, format variants, or a shared explicit subproblem.
GOLD_TEXT_ALIASES = {"373": "2525", "4117": "2168", "4125": "758", "4647": "1105",
                     "2295": "2428", "4936": "2422", "5186": "2422"}


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(raw):
    return sha256(raw).hexdigest()


def read_rows(name):
    with (DATA / name).open(encoding="utf-8") as source:
        return [json.loads(line) for line in source]


def unique_index(rows, field):
    index = {row[field]: (i, row) for i, row in enumerate(rows, 1)}
    if len(index) != len(rows):
        raise ValueError(f"Ambiguous join on {field}")
    return index


def fingerprint(info):
    def normalize(value):
        value = unicodedata.normalize("NFKC", value)
        value = re.sub(r"[\s$]+", "", value).translate(str.maketrans("。、", ".,"))
        return value.rstrip(".,?!")
    return normalize(info["content"]), tuple(sorted(normalize(v) for v in info["options"].values()))


def screen(qid, info):
    # These checks deliberately ignore KC names, answer keys and worked solutions.
    fields = [info["content"], *info["options"].values()]
    normalized = [unicodedata.normalize("NFKC", value) for value in fields]
    flags = [name for name, pattern in (("explicit_image", MARKER), ("diagram_or_layout", DIAGRAM),
                                        ("embedded_solution", SOLUTION))
             if any(pattern.search(value) for value in normalized)]
    if not all(s.strip() for s in fields) or (info["type"] == "单选" and len(fields) < 3):
        flags.append("incomplete_text_or_choices")
    if qid in ITEM_DEFECTS:
        flags.append("audited_item_defect")
    return flags


def concept_set(info):
    return {p for p in info["concepts"] if p.partition("----")[0] in KC_ROOTS}


def annotation_key(uid, current, info):
    # Reconstruct the upstream XES current-question renderer, including option order.
    segments = dict.fromkeys(t.strip() for path in info["concepts"]
                             for t in path.split("----")[1:] if t.strip())
    parts = [f"[{current['question']}]", f"{info['type']}: {info['content']}"]
    if info["options"]:
        parts.append("; ".join(f"{k}: {v}" for k, v in info["options"].items()))
    outcome = {0: "错误", 1: "正确"}[current["response"]]
    parts.extend([f"知识点: {', '.join(segments) if segments else []}",
                  f"时间: {current['timestamp']}", f"结果: {outcome}"])
    return uid + "||" + digest("\n".join(parts).encode())


@dataclass(frozen=True)
class Episode:
    uid: str
    qid: str
    label: str
    silver_line: int
    key: str


class Corpus:
    def __init__(self):
        questions = unique_index(read_rows(BANK), "id")
        self.info = {qid: row["info"] for qid, (_, row) in questions.items()}
        self.question_lines = {qid: line for qid, (line, _) in questions.items()}
        self.fingerprints = {qid: fingerprint(info) for qid, info in self.info.items()}
        self.kcs = {qid: concept_set(info) for qid, info in self.info.items()}
        self.flags = {qid: screen(qid, info) for qid, info in self.info.items()}
        sequences = unique_index(read_rows(SEQS), "uid")
        self.seqs = {uid: row["sequence"] for uid, (_, row) in sequences.items()}
        self.seq_lines = {uid: line for uid, (line, _) in sequences.items()}
        for uid, seq in self.seqs.items():
            if len(seq) != 200 or seq[-1]["response"] != 0 or any(
                t["question"] not in self.info or t["response"] not in (0, 1)
                or (i and seq[i-1]["timestamp"] > t["timestamp"]) for i, t in enumerate(seq)
            ):
                raise ValueError(f"Invalid source sequence {uid}")
        self.annotation_profile = {}
        self.gold = self.annotations(GOLD)
        self.silver = self.annotations(SILVER)
        if len(self.gold) != 1000:
            raise ValueError("Gold exclusion requires all 1,000 annotations")
        self.gold_uids = {e.uid for e in self.gold}
        self.gold_qids = {e.qid for e in self.gold}
        self.gold_prior_qids = {t["question"] for e in self.gold for t in self.seqs[e.uid][:-1]}
        self.gold_prints = {self.fingerprints[qid] for qid in self.gold_qids}

    def annotations(self, filename):
        rows = read_rows(filename)
        entries = []
        for line, row in enumerate(rows, 1):
            uid = row["_key"].split("||")[0]
            current = self.seqs[uid][-1]
            qid = current["question"]
            if annotation_key(uid, current, self.info[qid]) != row["_key"]:
                raise ValueError(f"Current-question hash mismatch at {filename}:{line}")
            entries.append(Episode(uid, qid, LABELS[row["diagnosis"]], line, row["_key"]))
        if len({e.uid for e in entries}) != len(entries):
            raise ValueError(f"Duplicate annotation UID in {filename}")
        self.annotation_profile[filename] = {
            "top_level_field_counts": dict(Counter(k for r in rows for k in r)),
            "memory_item_field_counts": dict(Counter(k for r in rows for m in r["memory"] for k in m)),
            "draft_diagnosis_differs_from_final": sum(r["_draft"]["diagnosis"] != r["diagnosis"]
                                                       for r in rows if "_draft" in r),
            "class_counts": dict(Counter(e.label for e in entries)),
            "verified_full_annotation_keys": len(entries),
        }
        return entries

    def prior(self, e):
        seq = self.seqs[e.uid]
        return [(i, t) for i, t in enumerate(seq[:-1]) if t["timestamp"] < seq[-1]["timestamp"]
                and self.fingerprints[t["question"]] != self.fingerprints[e.qid]]

    def anchor_indices(self, e):
        seq = self.seqs[e.uid]
        seen = set()
        result = []
        for i in reversed(range(len(seq)-1)):
            t = seq[i]
            q = t["question"]
            if q in seen:
                continue
            seen.add(q)  # A later failure or cutoff-tied event vetoes older successes.
            if (t["response"] == 1 and t["timestamp"] < seq[-1]["timestamp"] and not self.flags[q]
                    and self.fingerprints[q] != self.fingerprints[e.qid]
                    and self.kcs[q] & self.kcs[e.qid]):
                result.append(i)
        return result

    def catalog_profile(self):
        return {
            "question_rows": len(self.info), "question_types": dict(Counter(v["type"] for v in self.info.values())),
            "multi_path_questions": sum(len(v["concepts"]) > 1 for v in self.info.values()),
            "screen_flags_overlapping_question_counts": dict(Counter(f for flags in self.flags.values() for f in flags)),
            "image_marker_stem_questions": sum(bool(MARKER.search(v["content"])) for v in self.info.values()),
            "image_marker_option_only_questions": sum(not MARKER.search(v["content"]) and
                any(MARKER.search(s) for s in v["options"].values()) for v in self.info.values()),
            "sequence_rows": len(self.seqs), "turns_per_sequence": 200, "incorrect_final_turns": len(self.seqs),
            "silver_prior_turn_tied_with_final_timestamp": sum(
                self.seqs[e.uid][-2]["timestamp"] == self.seqs[e.uid][-1]["timestamp"] for e in self.silver),
            "silver_target_previously_attempted": sum(any(t["question"] == e.qid for t in self.seqs[e.uid][:-1])
                                                       for e in self.silver),
        }


def census(entries):
    return {"episodes": len(entries), "distinct_qids": len({e.qid for e in entries}),
            "by_class": {label: {"episodes": sum(e.label == label for e in entries),
                                 "distinct_qids": len({e.qid for e in entries if e.label == label})}
                         for label in LABELS.values()}}


def eligible(c):
    remaining = c.silver
    funnel = {}
    funnel["all_silver"] = census(remaining)
    rules = [
        ("uid_absent_from_gold", lambda e: e.uid not in c.gold_uids),
        ("target_qid_absent_from_gold", lambda e: e.qid not in c.gold_qids),
        ("no_explicit_target_image", lambda e: "explicit_image" not in c.flags[e.qid]),
        ("no_target_diagram_or_layout_cue", lambda e: "diagram_or_layout" not in c.flags[e.qid]),
        ("target_passes_text_quality", lambda e: not c.flags[e.qid]),
        ("target_text_distinct_from_gold", lambda e: c.fingerprints[e.qid] not in c.gold_prints),
        ("no_reviewed_gold_alias", lambda e: e.qid not in GOLD_TEXT_ALIASES),
        ("target_new_to_learner", lambda e: all(c.fingerprints[t["question"]] != c.fingerprints[e.qid]
                                                for t in c.seqs[e.uid][:-1])),
    ]
    for name, rule in rules:
        remaining = [e for e in remaining if rule(e)]
        funnel[name] = census(remaining)
    ranked = {e.uid: c.anchor_indices(e) for e in remaining}
    remaining = [e for e in remaining if e.label == "CG" or ranked[e.uid]]
    funnel["eligible_after_anchor_requirement"] = census(remaining)
    return remaining, ranked, funnel


def seeded_order(domain, value):
    return digest(canonical([SEED, domain, value]))


def select(c, pool, ranked=None):
    # Bipartite matching from quota slots to distinct text fingerprints (hence QIDs).
    # Within a class each distinct text is one candidate, regardless of its frequency.
    groups = defaultdict(lambda: defaultdict(list))
    for e in pool:
        groups[e.label][c.fingerprints[e.qid]].append(e)
    preference = {}
    for label, values in groups.items():
        preference[label] = sorted(values, key=lambda fp: (
            all(e.qid in c.gold_prior_qids for e in values[fp]), seeded_order("target", [label, fp])))

    def match(td_quota):
        slots = ["TD"] * td_quota + ["PE"] * (32-td_quota) + ["RF"] * 4 + ["CG"] * 4
        owners = {}
        def place(i, visited):
            for fp in preference.get(slots[i], []):
                if fp in visited:
                    continue
                visited.add(fp)
                if fp not in owners or place(owners[fp], visited):
                    owners[fp] = i
                    return True
            return False
        for i in range(len(slots)):
            if not place(i, set()):
                return None
        return [min(groups[slots[i]][fp], key=lambda e: (e.qid in c.gold_prior_qids, seeded_order("episode", e.key)))
                for fp, i in owners.items()]

    for quota in [16, *[n for n in range(32, -1, -1) if n != 16]]:
        selected = match(quota)
        if selected is not None:
            break
    else:
        raise ValueError("No assignment supports 32 ambiguous and 4+4 control targets")

    # Keep the optimal quotas; prevent a target reappearing in any peer's public evidence.
    if ranked is None:
        ranked = {e.uid: c.anchor_indices(e) for e in pool}
    evidence = {}
    for e in pool:
        recent = [t["question"] for _, t in c.prior(e)[-10:]]
        anchors = [c.seqs[e.uid][i]["question"] for i in ranked[e.uid][:5]]
        evidence[e.uid] = {c.fingerprints[qid] for qid in recent + anchors}
    release_key = lambda e: seeded_order("release-order", e.key)
    slots = sorted(selected, key=lambda e: (e.qid in c.gold_prior_qids,
                                            ("TD", "RF", "CG", "PE").index(e.label), release_key(e)))
    alternatives = {
        e.uid: [e] + sorted((v for v in pool if v.label == e.label and v != e),
                            key=lambda v: (v.qid != e.qid, seeded_order("cross-episode-replacement", v.key)))
        for e in slots
    }

    def allocate(i, targets, public_evidence):
        if i == len(slots):
            return []
        for e in alternatives[slots[i].uid]:
            fp = c.fingerprints[e.qid]
            if fp in targets or fp in public_evidence or evidence[e.uid] & targets:
                continue
            suffix = allocate(i + 1, targets | {fp}, public_evidence | evidence[e.uid])
            if suffix is not None:
                return [e, *suffix]
        return None

    cohort = allocate(0, set(), set())
    if cohort is None:
        raise ValueError("Cross-episode exposure cannot be eliminated at the optimal quotas")
    return sorted(cohort, key=release_key)


def episode_rows(c, e, indices, episode_id):
    seq = c.seqs[e.uid]
    target = c.info[e.qid]
    prior = c.prior(e)
    related = [t for _, t in prior if c.kcs[t["question"]] & c.kcs[e.qid]]
    history = [{"qid": t["question"], "date": t["timestamp"], "kc": c.info[t["question"]]["concepts"],
                "correct": bool(t["response"])} for _, t in prior[-10:]]
    anchors = []
    pointers = []
    for i in indices[:5]:
        t = seq[i]
        qid = t["question"]
        info = c.info[qid]
        anchors.append({"qid": qid, "date": t["timestamp"], "kc": info["concepts"],
                        "stem": info["content"], "options": info["options"]})
        pointers.append({"qid": qid, "turn_index": i, "question_line": c.question_lines[qid]})
    pin = anchors[0] if anchors else None
    identity = {"episode_id": episode_id, "uid": e.uid, "current_qid": e.qid}
    public = {**identity, "target_question_public": {"stem": target["content"], "options": target["options"],
              "type": target["type"], "kc": target["concepts"]},
              "kc_stats": {"prior_attempts": len(prior), "prior_correct": sum(t["response"] for _, t in prior),
                           "same_kc_attempts": len(related), "same_kc_correct": sum(t["response"] for t in related)},
              "top5_positive_anchors": anchors, "pinned_anchor": pin, "recent_history_compact": history}

    def official(qid):
        return {field: c.info[qid][field] for field in ("answer", "analysis")}
    private = {**identity, "silver_label": e.label, "pinned_anchor_qid": pin["qid"] if pin else None,
               "target_official": official(e.qid), "pinned_anchor_official": official(pin["qid"]) if pin else None,
               "provenance": {"silver_line": e.silver_line, "silver_key": e.key, "sequence_line": c.seq_lines[e.uid],
                              "target_turn_index": len(seq)-1, "target_question_line": c.question_lines[e.qid],
                              "anchors": pointers}}
    return public, private


def receipts(c, pool, selected, public, private):
    targets = {e.qid for e in selected}
    prints = {c.fingerprints[q] for q in targets}
    users = {e.uid for e in selected}
    gold_history = c.gold_prior_qids
    prior_texts = {c.fingerprints[q] for q in gold_history}
    evidence_ids = {t["qid"] for row in public for t in row["top5_positive_anchors"] + row["recent_history_compact"]}
    pins = [row["pinned_anchor"] for row in public if row["pinned_anchor"]]
    all_anchors = [a for row in public for a in row["top5_positive_anchors"]]

    def oracle_keys(obj):
        if isinstance(obj, dict):
            return sum(bool(re.search("answer|analysis|diagnosis|label|gold", k, re.I)) + oracle_keys(v)
                       for k, v in obj.items())
        if isinstance(obj, list):
            return sum(map(oracle_keys, obj))
        return 0

    failures = {
        "gold_uid_overlap": sorted(users & c.gold_uids),
        "gold_target_qid_overlap": sorted(targets & c.gold_qids),
        "gold_normalized_target_text_overlap_qids": sorted(q for q in targets if c.fingerprints[q] in c.gold_prints),
        "reviewed_gold_target_alias_overlap": sorted(targets & GOLD_TEXT_ALIASES.keys()),
        "target_or_clone_in_public_evidence_qids": sorted(q for q in evidence_ids if c.fingerprints[q] in prints),
        "missing_required_pin_episode_ids": [k["episode_id"] for k in private if
                                             k["silver_label"] != "CG" and k["pinned_anchor_qid"] is None],
        "public_oracle_key_occurrences": oracle_keys(public),
        "flagged_target_qids": sorted(q for q in targets if c.flags[q]),
        "flagged_ranked_anchor_qids": sorted({a["qid"] for a in all_anchors if c.flags[a["qid"]]}),
    }
    if any(failures.values()) or not (len(users) == len(targets) == len(prints) == len(public) == len(private) == 40):
        raise ValueError(f"Freeze failed: {failures}")
    counts = Counter(e.label for e in selected)
    if counts["RF"] != 4 or counts["CG"] != 4 or counts["TD"] + counts["PE"] != 32:
        raise ValueError(f"Invalid stratification: {counts}")
    novel_silver = {e.qid for e in c.silver if e.uid not in c.gold_uids} - c.gold_qids
    return {
        **failures, "episodes": len(public), "distinct_uids": len(users), "distinct_target_qids": len(targets),
        "distinct_target_fingerprints": len(prints), "gold_rows": len(c.gold),
        "gold_distinct_uids": len(c.gold_uids), "gold_distinct_target_qids": len(c.gold_qids),
        "gold_history_exposure_scope": "Pre-target turns in Gold students' sequences; a separate exposure audit.",
        "id_disjoint_silver_target_qids_also_absent_from_all_gold_histories": len(novel_silver - gold_history),
        "eligible_target_qids_absent_from_all_gold_history": sorted({e.qid for e in pool} - gold_history, key=int),
        "selected_targets_present_in_gold_prior_history_qids": sorted(targets & gold_history, key=int),
        "selected_targets_absent_from_all_gold_history_qids": sorted(targets - gold_history, key=int),
        "selected_target_fingerprints_absent_from_gold_history_qids": sorted(
            (q for q in targets if c.fingerprints[q] not in prior_texts), key=int),
        "ranked_anchor_entries": len(all_anchors), "pinned_episodes": len(pins),
        "ranked_anchor_count_histogram": dict(sorted(Counter(len(row["top5_positive_anchors"])
                                                             for row in public).items())),
        "pinned_by_class": dict(Counter(k["silver_label"] for k in private if k["pinned_anchor_qid"])),
        "private_target_analyses_with_image_marker": sum(bool(MARKER.search(k["target_official"]["analysis"]))
                                                        for k in private),
        "private_pin_analyses_with_image_marker": sum(bool(MARKER.search(k["pinned_anchor_official"]["analysis"]))
                                                     for k in private if k["pinned_anchor_official"]),
    }


def sheet(public, private):
    def cell(value):
        return value.replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")
    def preview(stem):
        text = " ".join(stem.replace("$$", "").split())
        return cell(text if len(text) <= 65 else text[:64] + "…")
    lines = ["# Gate 0 inspection sheet", "",
             "Restricted to reviewers. This sheet reveals Silver labels. Give inference systems only "
             "`gate0_public_inputs.jsonl`. Each row is one learner’s final incorrect turn.", "",
             "KC entries show distinct source taxonomy leaves. Previews abbreviate the original stems. "
             "The last column covers the target and the pinned anchor, including their answer options. "
             "A dash marks a CG control with no qualifying prior anchor.", "",
             "| episode_id | uid | current_qid | pinned_anchor_qid | silver_label | target_kc | Target preview | "
             "Pinned anchor preview | Diagram cue (target / pin) |", "|---|---|---|---|---|---|---|---|---|"]
    for row, key in zip(public, private, strict=True):
        target, pin = row["target_question_public"], row["pinned_anchor"]
        leaves = dict.fromkeys(p.split("----")[-1].strip() for p in target["kc"])
        columns = [row["episode_id"], row["uid"], row["current_qid"], pin["qid"] if pin else "—",
                   key["silver_label"], cell(" / ".join(leaves)), preview(target["stem"]),
                   preview(pin["stem"]) if pin else "—", "clear / clear" if pin else "clear / n/a"]
        lines.append("| " + " | ".join(columns) + " |")
    return ("\n".join(lines) + "\n").encode()


def manifest(c, funnel, verification, outputs, pool):
    cues = ["如图", "下图", "上图", "如图所示", "图中", "阴影部分", "折线图", "统计图", "条形图"]
    cue_counts = Counter()
    literal_only = 0
    for qid, info in c.info.items():
        fields = [info["content"], *info["options"].values()]
        hits = [cue for cue in cues if any(cue in s for s in fields)]
        cue_counts.update(hits)
        if hits and "explicit_image" not in c.flags[qid]:
            literal_only += 1
    fps = {c.fingerprints[e.qid] for e in pool}
    reverse = defaultdict(set)
    for e in pool:
        reverse[e.qid].add(e.label)
    doc = {
        "dataset": str(DATA.relative_to(HERE.parents[2])), "seed": SEED,
        "schema": {
            "annotations": {
                "common": {"_key": "str(uid||sha256)", "diagnosis": "str", "reason": "str", "strategy": "str",
                           "content": "str", "memory": "list of 3 objects with query/answer strings; id optional in Gold"},
                "optional": {"_draft": "object with _key/diagnosis/reason/strategy/content strings and memory "
                                      "(3 objects with id/query/answer strings)",
                             "key": "str (Silver)", "_optimizer_error": "str (Silver)",
                             "cur_question_error_rate": "float (Gold)", "recent_acc": "float (Gold)",
                             "diagnosis_analysis": "str (Gold)"},
                "observed": c.annotation_profile, "final_diagnosis_mapping": LABELS,
            },
            "questions": {"id": "str", "info": {"content": "str", "options": "dict[str,str]", "type": "str",
                           "concepts": "list[str] of hierarchical paths", "answer": "list[str]", "analysis": "str"}},
            "sequences": {"uid": "str", "sequence": "ordered list of {question:str, timestamp:ISO seconds, response:0|1}"},
            "join": "Annotation _key UID prefix -> unique sequences.uid -> sequence[-1].question -> questions.id. "
                    "All composite keys checked against SHA-256 of the rendered current question, with ordered "
                    "unique non-root XES taxonomy segments. Annotations contain neither uid nor current_qid fields.",
            "provenance_convention": {"line_numbers": "1-based physical JSONL lines", "turn_index": "0-based sequence index",
                "silver_line": SILVER, "sequence_line": SEQS, "target_question_line": BANK, "anchors[].question_line": BANK},
        },
        "source_profile": {**c.catalog_profile(), "literal_cue_question_counts": {v: cue_counts[v] for v in cues},
                           "literal_cue_without_explicit_image_questions": literal_only,
                           "gold_silver_uid_intersection": len(c.gold_uids & {e.uid for e in c.silver}),
                           "gold_silver_target_qid_intersection": len(c.gold_qids & {e.qid for e in c.silver})},
        "eligibility_rules": {
            "public_question_fields_scanned": ["info.content", "each info.options value"],
            "scan_normalization": "Unicode NFKC, per field; conservative exclusion on any match, no chart exemptions.",
            "image_regex_case_insensitive": MARKER.pattern, "diagram_layout_regex": DIAGRAM.pattern,
            "embedded_solution_regex": SOLUTION.pattern, "known_item_defects": ITEM_DEFECTS,
            "structural_quality": "Reject whitespace-only stems/options, and single-choice items with fewer than two alternatives.",
            "fingerprint": "NFKC stem and options. Remove whitespace and dollar delimiters; map 。/、 to ./,; "
                           "rstrip . , ? !; pair stem with sorted normalized option values.",
            "reviewed_silver_to_gold_alias_or_subproblem": GOLD_TEXT_ALIASES,
            "own_history": "Exclude any target QID or normalized text repeated anywhere in the learner's prefix.",
            "same_concept": "At least one identical complete source path rooted in " + ", ".join(sorted(KC_ROOTS)) +
                            ". Shared ancestors or generic ability tags alone do not qualify.",
            "ranking": "Reduce the entire prefix to the last sequence index per QID, then require response=1, "
                       "timestamp strictly less than current, a matching KC, a different target fingerprint, "
                       "and all question screens clear. Rank by descending sequence index, taking up to five "
                       "without padding. Original index breaks earlier timestamp ties.",
            "pin_policy": "Freeze rank 1 in pinned_anchor and private pinned_anchor_qid. Require a pin for TD/PE/RF. "
                          "CG may have a null pin. Compute every evidence field identically for every label.",
            "context": "Count every strictly earlier attempt (including repeats) except own target QID/text. "
                       "Store attempts/correct globally and for the same KC. Last 10 compact attempts in source order, "
                       "without stems or solutions. All date values preserve full source timestamps.",
            "sampling": "Prefer 16 TD + 16 PE, else maximize TD across the 32 ambiguous slots. Match slots to "
                        "distinct text fingerprints with 4 RF and 4 CG. Within quota, prefer target IDs also absent "
                        "from Gold prior histories, then use SHA-256 domain-separated seed ranks for fingerprints "
                        "and Silver episodes. Process the history-absent IDs first, then the other IDs. Within each "
                        "group backtrack in TD/RF/CG/PE order to keep each target out of every other "
                        "episode's released anchors and recent history. Release order is a separate seeded permutation.",
            "freshness_scope": "Gold annotation UIDs and Gold target QIDs, normalized question text, and listed "
                               "reviewed aliases. The source has no semantic family ID. The history exposure "
                               "receipt measures prior appearances outside the Gold target set.",
        },
        "pool_funnel_order": list(funnel), "pool_funnel": funnel,
        "eligible_pool_distinct_target_fingerprints": len(fps),
        "eligible_pool_qids_available_in_multiple_classes": sum(len(labels) > 1 for labels in reverse.values()),
        "verification": verification,
        "input_sha256": {n: digest((DATA / n).read_bytes()) for n in (SILVER, GOLD, BANK, SEQS)},
        "code_sha256": {n: digest((HERE / n).read_bytes()) for n in ("build_gate0_cohort.py", "test_gate0_cohort.py")},
        "output_sha256": {n: digest(raw) for n, raw in outputs.items()},
        "manifest_hash_convention": "manifest_payload_sha256 hashes all other manifest fields as UTF-8 JSON, "
                                    "sorted keys, ensure_ascii=False, compact separators. Other digests hash file bytes. "
                                    "The build also prints the final manifest's raw file SHA-256.",
    }
    doc["manifest_payload_sha256"] = digest(canonical(doc))
    return doc


def freeze(outputs):
    # Stage on the same volume; publish the manifest last so it authenticates each payload.
    with tempfile.TemporaryDirectory(dir=HERE) as staging:
        for filename, raw in outputs.items():
            (Path(staging) / filename).write_bytes(raw)
        for filename in outputs:
            os.replace(Path(staging) / filename, HERE / filename)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pool-only", action="store_true", help="Report the eligible source population and exit")
    args = parser.parse_args()
    c = Corpus()
    pool, ranked, funnel = eligible(c)
    for stage, counts in funnel.items():
        print(stage, json.dumps(counts, ensure_ascii=False), flush=True)
    if args.pool_only:
        return
    selected = select(c, pool, ranked)
    funnel["frozen_cohort"] = census(selected)
    rows = [episode_rows(c, e, ranked[e.uid], f"G0-{i:03d}") for i, e in enumerate(selected, 1)]
    public, private = zip(*rows, strict=True)
    public, private = list(public), list(private)
    verification = receipts(c, pool, selected, public, private)
    outputs = {PUBLIC: b"".join(canonical(r) + b"\n" for r in public),
               PRIVATE: b"".join(canonical(r) + b"\n" for r in private), SHEET: sheet(public, private)}
    doc = manifest(c, funnel, verification, outputs, pool)
    outputs[MANIFEST] = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode()
    freeze(outputs)
    print("frozen_cohort", json.dumps(funnel["frozen_cohort"]))
    print("manifest file SHA-256", digest(outputs[MANIFEST]))


if __name__ == "__main__":
    main()
