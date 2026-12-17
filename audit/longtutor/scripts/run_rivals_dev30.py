"""Paired LongTutor rivals on the frozen pure-text dev30. Defaults to offline planning."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from unittest.mock import patch

sys.dont_write_bytecode = True
if __name__ == "__main__" and os. environ.get("PYTHONHASHSEED") != "42":
    os.execve(sys.executable, [sys.executable, "-B", __file__, *sys.argv[1:]],
              dict(os. environ, PYTHONHASHSEED="42"))

import run_baseline as base
import baseline_summary as summary
from audit_gold_kc_mismatch import normalize
from baseline_transport import require

RUNS = base.ROOT / "runs"
TUTOR = "gpt-5-mini"
DEFAULT_JUDGE = "gemini-2.5-flash"
B0_DIR = RUNS / f"dev60-{TUTOR}-effort-low__judge-{DEFAULT_JUDGE}"
CLASS_COUNTS = {"Recall Failure": 6, "Conceptual Gap": 9, "Procedural Error": 8, "Transfer Deficit": 7}


def select_items():
    # The official system schema depends on the interpreter's startup hash seed.
    with patch.dict(os. environ, GIT_OPTIONAL_LOCKS="0"):
        items, _ = base.preflight()
    selected = [item for item in items if not summary.IMAGE_MARKER.search(item[1]["question_info"])]
    require(len(selected) == 30 and Counter(gold["diagnosis"] for _, _, gold in selected) == CLASS_COUNTS,
            "Unexpected frozen dev30 population or class distribution")
    return selected


def atomic_text(path, text):
    """Publish a derived file only once all its bytes have been written."""
    if path.is_file() and path.read_bytes() == text.encode("utf-8"):
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write(text.encode("utf-8"))
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def read_predictions(path, items):
    preds = base.keyed_rows(path)
    for entry, _, gold in items:
        key = entry["_key"]
        require(key in preds, f"Missing prediction for {key} in {path}")
        pred = preds[key]
        base.validate_tutor(pred, gold)
        require([m.get("id") for m in pred["memory"]] == ["Q1", "Q2", "Q3"], "Unaligned memory")
    return preds


def read_arm(run, items, *, baseline=False, judge=None):
    """Join by frozen keys, accepting the extra 30 image records only for B0."""
    if judge and (run / "protocol.json").is_file():
        base.read_protocol(run / "protocol.json", {"judge": judge})
    preds = read_predictions(run / "predictions.jsonl", items)
    grades = base.keyed_rows(run / "grades.jsonl")
    require(preds.keys() == grades.keys(), f"Incomplete prediction/grade pairs in {run}")
    require(baseline or len(preds) == len(items), f"Unexpected keys in {run}")
    for entry, _, gold in items:
        key = entry["_key"]
        base.validate_grade(grades[key], preds[key], gold)
    return tuple({e["_key"]: rows[e["_key"]] for e, _, _ in items} for rows in (preds, grades))


def _parse_visible_turn(text):
    # The frozen renderer joins already flattened, deduplicated concept segments
    # with ", ". Chinese punctuation inside an individual label is meaningful.
    body, sep, tail = text.rpartition("\n知识点: ")
    base.require(sep and "\n" in body, "Missing visible turn or concept header")
    header, content = body.split("\n", 1)
    qid = re.fullmatch(r"\[(\d+)\]", header)
    fields = re.fullmatch(r"([^\n]*)\n时间: ([^\n]+)\n结果: (正确|错误)", tail)
    base.require(qid and fields, "Invalid visible QID, timestamp, concepts or outcome")
    concepts, timestamp, outcome = fields.groups()
    raw = [segment.strip() for segment in concepts.split(", ") if segment.strip()]
    # The final visible segment is the observable leaf. Original path boundaries
    # cannot be recovered for questions annotated with several flattened paths.
    stem = re.split(r"\n[A-Z]: ", content, maxsplit=1)[0]
    stem = re.sub(r"^[^:\n]+: ", "", stem, count=1)
    return {"qid": qid[1], "content": content, "stem": stem, "timestamp": timestamp, "outcome": outcome,
            "raw_concepts": raw, "concepts": [s for label in raw if (s := normalize(label))],
            "leaf": normalize(raw[-1]) if raw else ""}


def _trajectory(records, now):
    correct = [r for r in records if r["outcome"] == "正确"]

    def age(rows):
        return (now - datetime.fromisoformat(rows[0]["timestamp"])).days if rows else None

    return {"count": len(records), "correct": len(correct),
            "accuracy": len(correct) / len(records) if records else None,
            "days_since_last": age(records), "days_since_last_correct": age(correct)}


def _profile_record(record, *, timestamp=False, stem_chars=45):
    date = record["timestamp"] if timestamp else record["timestamp"][:10]
    snippet = " ".join(record["stem"].split())[:stem_chars]
    return f"[{record['qid']}] {date} {record['outcome']} {record['leaf'] or '无标签'} {snippet}"


def build_normalized_profile(sample):
    """Derive facts from the two visible fields. Count attempts, including repeated QIDs."""
    current = _parse_visible_turn(sample["question_info"])
    history = [_parse_visible_turn(text) for text in sample["history_info"]]
    base.require(len(history) == 199, "Profile requires 199 visible turns")
    now = datetime.fromisoformat(current["timestamp"])
    times = [datetime.fromisoformat(r["timestamp"]) for r in history]
    base.require(times == sorted(times) and times[-1] <= now, "Unexpected visible turn order")
    segments = set(current["concepts"])
    matches = [r for r in reversed(history) if not segments.isdisjoint(r["concepts"])]
    leaf = [r for r in matches if current["leaf"] and r["leaf"] == current["leaf"]]
    leaf_stats, overlap_stats = _trajectory(leaf, now), _trajectory(matches, now)

    # Preserve position at tied timestamps. Separate a historical attempt at the
    # current QID (valid trajectory evidence) from a citable *prior* QID.
    eligible = [r for r in reversed(history) if r["qid"] != current["qid"]]
    related = [r for r in matches if r["qid"] != current["qid"]]
    solved = [r for r in related if r["outcome"] == "正确"]
    cutoff = now - timedelta(days=7)
    recent_solved = [r for r in eligible if r["outcome"] == "正确"
                     and datetime.fromisoformat(r["timestamp"]) >= cutoff]
    # Show recent related successes first. If the seven-day window is empty,
    # distinguish older related successes from unrelated recent successes.
    recent_related = [r for r in solved if datetime.fromisoformat(r["timestamp"]) >= cutoff]
    if recent_related:
        anchors, anchor_label = recent_related[:5], "近7天同概念段答对"
    elif solved:
        anchors, anchor_label = solved[:5], "较早同概念段答对"
    else:
        anchors, anchor_label = recent_solved[:5], "近7天答对（无同概念段）"

    def stats_line(label, stats):
        count, correct = stats["count"], stats["correct"]
        accuracy = f"{correct}/{count}（{correct/count:.0%}）" if count else "0次"
        ages = ["无" if stats[k] is None else str(stats[k]) for k in ("days_since_last", "days_since_last_correct")]
        return f"{label}：{accuracy}；距上次/上次答对（整天）{ages[0]}/{ages[1]}"

    correct = sum(r["outcome"] == "正确" for r in history)
    recent = sum(r["outcome"] == "正确" for r in history[-10:])
    overview = ["### STRUCTURED STUDENT PROFILE (NORMALIZED)",
                f"答对：全程{correct}/199（{correct/199:.0%}），近10次{recent}/10（{recent/10:.0%}）",
                stats_line("同末级“" + (current["leaf"] or "无标签") + "”", leaf_stats),
                stats_line("任一概念段重合", overlap_stats)]
    # Keep whole snippets and both sections inside the profile budget.
    shown_matches, shown_anchors = matches[:5], anchors[:]
    last_leaf = leaf[:1]

    def render():
        lines = [*overview, f"★表示{anchor_label}候选" if shown_anchors else "无相关或近7天答对的旧题",
                 "最近重合记录："]
        lines.extend([("★" if r in shown_anchors else "") + _profile_record(r) for r in shown_matches] or ["无"])
        remaining = [r for r in shown_anchors if r not in shown_matches]
        if remaining:
            lines.extend(["其他答对候选：", *("★" + _profile_record(r) for r in remaining)])
        if last_leaf and last_leaf[0] not in shown_matches + shown_anchors:
            lines.extend(["最近同末级记录：", _profile_record(last_leaf[0])])
        return "\n".join(lines)

    profile = render()
    while len(profile) > 800 and (shown_matches or shown_anchors):
        (shown_matches if len(shown_matches) > len(shown_anchors) else shown_anchors).pop()
        profile = render()

    # Step 2 gets bounded records including a failed example when available.
    # R1 gets exactly the compact profile above and the official long history.
    failures = [r for r in related if r["outcome"] == "错误"]
    if not failures:
        failures = [r for r in eligible if r["outcome"] == "错误"
                    and datetime.fromisoformat(r["timestamp"]) >= cutoff]
    candidates = []
    for r in [*anchors, *shown_matches, *leaf[:1], *failures[:1]]:
        if r["qid"] != current["qid"] and r not in candidates:
            candidates.append(r)
    return profile, {"current": current, "history": history, "leaf_matches": leaf, "overlap_matches": matches,
                     "leaf_stats": leaf_stats, "overlap_stats": overlap_stats, "solved_anchors": anchors,
                     "overall_accuracy": correct / len(history), "recent_10_accuracy": recent / 10,
                     "candidate_records": candidates, "profile_records": shown_matches + shown_anchors + last_leaf}


def r1_messages(sample, gold, profile):
    # Pass only public query text and the two visible fields to the pinned template.
    queries = base.tutor._extract_mem_queries_from_test_obj(gold)
    visible = {k: sample[k] for k in ("history_info", "question_info")}
    system, user = base.tutor._build_prompts(visible, {"memory": [{"query": q} for q in queries]})
    heading = "\n\n### CURRENT QUESTION\n"
    base.require(user.count(heading) == 1, "Unexpected official prompt sections")
    return base.tutor.build_messages(system, user.replace(heading, "\n\n" + profile + heading, 1))


STEP2_SYSTEM = """你是一位温暖、耐心的小学数学老师。用简单中文与小学生对话。沿用给定诊断和策略：
Retrieval Practice：用问题引导孩子回想以前用过的知识；
Conceptual Explanation：用具体例子解释一个概念；
Stepwise Scaffolding：把过程拆成孩子能完成的小步；
Analogical Transfer：联系旧题，说明两题哪一步做法相似、哪里要改变。
从所给历史候选中选一道真实旧题，在 content 中用方括号和题号明确引用，结合题干与当时正误来引导。
仅在确实没有相关或近7天答对的旧题时，可令 anchor_qid 为 null，并在 anchor_rationale 说明原因。
只用适龄的算术、图示或生活例子，不用 x、y 列方程，不用组合数 C(n,k) 或阶乘。
不要直接给出最终数值或选项。结尾请孩子亲自做一个具体的小步骤。
只输出 JSON 对象，字段为 anchor_qid（纯数字字符串或 null）、anchor_rationale（选题依据）和 content（对孩子说的话）。"""


def r2_messages(sample, r1, profile, meta):
    fixed = {k: r1[k] for k in ("diagnosis", "strategy", "reason")}
    # A longer excerpt lets the tutor identify the arithmetic in the old problem.
    # Keep its QID, outcome and exact timestamp on the same line.
    lines = [_profile_record(r, timestamp=True, stem_chars=140) for r in meta["candidate_records"]]
    user = (f"### CURRENT QUESTION\n{sample['question_info']}\n\n### R1\n"
            + json.dumps(fixed, ensure_ascii=False) + "\n\n" + profile
            + "\n\n### 候选旧题及时间\n" + ("\n".join(lines) or "无"))
    return base.tutor.build_messages(STEP2_SYSTEM, user)


def validate_step2(obj, meta):
    base.require(isinstance(obj, dict) and set(obj) == {"anchor_qid", "anchor_rationale", "content"}
                 and all(isinstance(obj[k], str) and obj[k].strip() for k in ("anchor_rationale", "content")),
                 "Invalid anchored tutor reply")
    anchor = obj["anchor_qid"]
    if anchor is None:
        base.require(not meta["solved_anchors"], "Missing anchor despite an available solved candidate")
    else:
        valid = {r["qid"] for r in meta["candidate_records"]}
        base.require(isinstance(anchor, str) and anchor in valid and f"[{anchor}]" in obj["content"],
                     "Anchor must cite a supplied prior QID in the teaching content")


ARM_NAMES = ("B0", "R1", "R2")
QID_CITATION = re.compile(r"\[(\d+)\]")
FORMULA = re.compile(r"设[^。！？\n]*为\s*\$*\s*x|解方程|(?<![A-Za-z])C\s*\(|阶乘", re.I)
CITATION_FLAGS = ("valid_prior_qid_cited", "hallucinated_qid_cited",
                  "cited_gold_anchor_overlap", "algebra_or_formula_flag")


def load_mismatch(items):
    """Tag additions of previously uncounted prior turns in the reviewed audit."""
    audit = json.loads((base.ROOT / "kc_mismatch_and_triage.json").read_bytes())
    base.require(audit["input_sha256"]["dev60.features.jsonl"] == base.SLICE_HASHES["dev60.features.jsonl"],
                 "KC audit and frozen features differ")
    episodes = {r["key"]: r for r in audit["episodes"]}
    base.require(len(episodes) == len(audit["episodes"]), "Duplicate KC audit key")
    mismatch = {}
    for entry, _, gold in items:
        key = entry["_key"]
        row = episodes.get(key)
        base.require(row and row["uid"] == entry["uid"] and row["diagnosis"] == gold["diagnosis"],
                     "Unmatched KC audit episode")
        counts = row["counts"]
        official, l1, reviewed = (counts[k] for k in ("official", "L1", "L1+reviewed_L2"))
        base.require(0 <= official <= l1 <= reviewed <= 199, "Invalid KC audit counts")
        flags = []
        if l1 > official:
            flags.append("L1")
        if reviewed > l1:
            flags.append("reviewed-L2")
        if flags:
            mismatch[key] = " + ".join(flags)
    return mismatch


def citation_metrics(content, sample, gold_content):
    """Only bracketed numeric references in teaching content count as citations."""
    current = QID_CITATION.match(sample["question_info"]).group(1)
    prior = {QID_CITATION.match(turn).group(1) for turn in sample["history_info"]} - {current}
    cited = set(QID_CITATION.findall(content))
    gold_prior = prior.intersection(QID_CITATION.findall(gold_content))
    hallucinated = cited - prior - {current}
    return {
        "valid_prior_qid_cited": bool(cited & prior),
        "hallucinated_qid_cited": bool(hallucinated),
        "cited_gold_anchor_overlap": bool(cited & gold_prior) if gold_prior else None,
        "algebra_or_formula_flag": bool(FORMULA.search(content)),
        "prior_qids_cited": sorted(cited & prior),
        "hallucinated_qids": sorted(hallucinated),
        "gold_prior_qids": sorted(gold_prior),
    }


def _item_metrics(pred, grade, sample, gold):
    scores = grade["content_scores"]
    return {"diagnosis": pred["diagnosis"], "diagnosis_correct": grade["diagnosis_correct"],
            "diagnosis_exact": pred["diagnosis"] == gold["diagnosis"],
            "MR": grade["memory_correct"][summary.MEMORY_CODES.index("MR")],
            **scores, "T-Avg": sum(scores[dim] for dim in summary.SCORES) / len(summary.SCORES),
            **citation_metrics(pred["content"], sample, gold["content"])}


def _paired(rows, a, b, metrics):
    results = {}
    for metric in metrics:
        deltas = [row["arms"][a][metric] - row["arms"][b][metric] for row in rows]
        results[metric] = {"win": sum(d > 0 for d in deltas), "tie": deltas.count(0),
                           "loss": sum(d < 0 for d in deltas)}
    return results


def _subset(rows, arms, golds):
    result = {"count": len(rows), "arms": {}, "confusion": {}, "paired": {}}
    for name in ARM_NAMES:
        preds, grades = arms[name]
        keys = [r["_key"] for r in rows]
        group = summary._stratum([(preds[k], golds[k], grades[k]) for k in keys], False)
        metrics = [r["arms"][name] for r in rows]
        group["diagnosis_exact"] = sum(r["diagnosis_exact"] for r in metrics) / len(rows)
        group["citation_counts"] = {
            flag: {"count": sum(r[flag] is True for r in metrics),
                   "eligible": sum(r[flag] is not None for r in metrics)}
            for flag in CITATION_FLAGS
        }
        group["hallucinated_id_count"] = sum(len(r["hallucinated_qids"]) for r in metrics)
        result["arms"][name] = group
        if name in ("B0", "R1"):
            result["confusion"][name] = summary._confusion([grades[k] for k in keys])
    c0, c1 = (result["confusion"][name]["per_class"] for name in ("B0", "R1"))
    result["RF_TD_shift"] = {
        code: {metric: c1[code][metric] - c0[code][metric] for metric in ("recall", "f1")}
        for code in ("RF", "TD")
    }
    result["paired"]["R1 vs B0"] = _paired(rows, "R1", "B0", ("diagnosis_correct", "diagnosis_exact", "MR"))
    for other in ("B0", "R1"):
        result["paired"][f"R2 vs {other}"] = _paired(
            rows, "R2", other, ("history_score", "strategy_score", "comprehension_score", "T-Avg"))
    return result


def _residual_rows(items, rows, arms):
    failures = []
    for row, (_, sample, gold) in zip(rows, items):
        key = row["_key"]
        r1, r2 = row["arms"]["R1"], row["arms"]["R2"]
        flags = []
        if row["kc_mismatch"] is None and not r1["diagnosis_exact"]:
            flags.append("R1 clean diagnosis miss")
        for dim in ("history_score", "strategy_score"):
            if r2[dim] <= 2:
                flags.append(f"R2 {dim} ≤ 2")
        if r2["hallucinated_qid_cited"]:
            flags.append("R2 hallucinated QID")
        if not flags:
            continue
        teaching = arms["R2"][0][key]["content"]
        # Put the first invented citation in view even if it occurs late in the reply.
        start = 0
        if r2["hallucinated_qids"]:
            first = min(teaching.index(f"[{qid}]") for qid in r2["hallucinated_qids"])
            start = max(0, first - 90)
        failures.append({
            "_key": key, "uid": row["uid"], "current_qid": row["current_qid"],
            "kc_mismatch": row["kc_mismatch"], "criteria": flags, "gold_diagnosis": gold["diagnosis"],
            "R1_diagnosis": r1["diagnosis"], "history_score": r2["history_score"],
            "strategy_score": r2["strategy_score"], "T-Avg": r2["T-Avg"],
            "hallucinated_qids": r2["hallucinated_qids"],
            "excerpts": {"Current question": sample["question_info"][:180], "Gold reason": gold["reason"][:240],
                         "R1 reason": arms["R1"][0][key]["reason"][:240], "Gold teaching": gold["content"][:260],
                         "R2 teaching": teaching[start:start+320],
                         "Teaching judge": arms["R2"][1][key]["content_reason"][:300]},
        })
    # Stable sort uses original frozen order for the final tie break.
    failures.sort(key=lambda f: (-len(f["criteria"]), min(f["history_score"], f["strategy_score"]), f["T-Avg"]))
    return failures


def _md_table(header, rows):
    def fmt(x):
        return f"{x:.3f}" if isinstance(x, float) else str(x)
    return ["| " + " | ".join(fmt(x) for x in row) + " |" for row in
            [header, ["---"] * len(header), *rows]]


def _overview_rows(group):
    columns = []
    for name in ARM_NAMES:
        arm = group["arms"][name]
        column = {f"{k} accuracy (semantic)": arm["task1"][k]["semantic_accuracy"] for k in summary.MEMORY_CODES}
        column.update({"Diagnosis accuracy (official)": arm["task2"]["accuracy"],
                       "Diagnosis accuracy (exact label)": arm["diagnosis_exact"],
                       "Diagnosis macro F1": arm["task2"]["macro_f1"]})
        for metric in (*summary.SCORES, "overall_score"):
            column[metric] = arm["task3"][metric]
        column["T-Avg"] = arm["task3"]["paper_four_dimension_mean"]
        for flag, v in arm["citation_counts"].items():
            column[flag] = f"{v['count']}/{v['eligible']}"
        column["Hallucinated IDs (distinct per item, summed)"] = arm["hallucinated_id_count"]
        columns.append(column)
    return [(k, *(col[k] for col in columns)) for k in columns[0]]


def _report_markdown(report):
    lines = ["# Paired LongTutor rivals on dev30 pure text", "",
             "B0 is the saved long-history baseline. R1 adds the normalized student profile. "
             "R2 keeps R1’s memory, diagnosis, strategy and reason and generates new teaching content. "
             f"All three arms use {TUTOR} at low reasoning effort and the official {report['judge']} judge.",
             "",
             "T-Avg is the arithmetic mean of history, strategy, coherence and comprehension scores. "
             "Citation fractions count items. Gold overlap uses only items whose gold teaching cites a prior QID.",
             "", "The clean subset excludes episodes where L1 or reviewed-L2 adds historical attempts "
             "to the official KC match count.", ""]
    for r in report["items"]:
        if r["kc_mismatch"]:
            lines.append(f"- UID {r['uid']} [{r['current_qid']}] — {r['kc_mismatch']}")
    for label, group in report["subsets"].items():
        title = "All pure-text items" if label == "all" else "Clean subset"
        lines += ["", f"## {title} (n = {group['count']})", "",
                  *_md_table(("Metric", *ARM_NAMES), _overview_rows(group))]
        for name, cm in group["confusion"].items():
            lines += ["", f"### {name} diagnosis confusion", "",
                      *_md_table(("Gold / predicted", *cm["columns"]),
                                 [(k, *(cm["matrix"][k][p] for p in cm["columns"])) for k in cm["rows"]])]
        shifts = []
        for code, deltas in group["RF_TD_shift"].items():
            for metric, delta in deltas.items():
                shifts.append((code, metric, *(group["confusion"][a]["per_class"][code][metric]
                                               for a in ("B0", "R1")), f"{delta:+.6f}"))
        lines += ["", "### Recall Failure (RF) and Transfer Deficit (TD)", "",
                  *_md_table(("Class", "Metric", "B0", "R1", "R1 − B0"), shifts)]
        lines += ["", "### Paired item outcomes", "",
                  *_md_table(("Comparison", "Metric", "Win", "Tie", "Loss"),
                             [(pair, metric, counts["win"], counts["tie"], counts["loss"])
                              for pair, metrics in group["paired"].items() for metric, counts in metrics.items()])]
    residuals = report["residual_failures"]
    lines += ["", "## Top 10 remaining hard residual failures", "",
              f"{len(residuals)} shown of {report['residual_count']} qualifying items. "
              "Ranked by number of criteria met, lower minimum history/strategy score, "
              "lower T-Avg, then frozen order."]
    for i, r in enumerate(residuals, 1):
        lines += ["", f"### {i}. UID {r['uid']} [{r['current_qid']}] ({r['kc_mismatch'] or 'clean'})",
                  "", ", ".join(r["criteria"]), "",
                  f"Diagnosis {r['gold_diagnosis']} (gold), {r['R1_diagnosis']} (R1). "
                  f"R2 history {r['history_score']}, strategy {r['strategy_score']}, T-Avg {r['T-Avg']:.2f}."]
        for source, excerpt in r["excerpts"].items():
            lines.extend(["", f"**{source}**", "", *("    " + line for line in excerpt.splitlines())])
    return "\n".join(lines) + "\n"


def make_report(items, arms, mismatch, prefix, judge=DEFAULT_JUDGE):
    """Require complete paired runs and verify the R1 controls before comparing teaching."""
    rows = []
    golds = {}
    for entry, sample, gold in items:
        key = entry["_key"]
        golds[key] = gold
        for preds, grades in arms.values():
            base.require(key in preds and key in grades, "Report requires complete paired results")
        rows.append({"_key": key, "uid": entry["uid"], "current_qid": QID_CITATION.match(sample["question_info"])[1],
                     "kc_mismatch": mismatch.get(key), "gold_diagnosis": gold["diagnosis"],
                     "arms": {a: _item_metrics(arms[a][0][key], arms[a][1][key], sample, gold) for a in ARM_NAMES}})
    check_fixed(arms["R1"], arms["R2"])
    failures = _residual_rows(items, rows, arms)
    report = {"judge": judge, "items": rows,
              "subsets": {"all": _subset(rows, arms, golds),
                          "clean": _subset([r for r in rows if not r["kc_mismatch"]], arms, golds)},
              "residual_count": len(failures), "residual_failures": failures[:10]}
    prefix = Path(prefix)
    with base.locked_directory(prefix.parent, resume=True):
        atomic_text(Path(str(prefix) + ".json"),
                    json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
        atomic_text(Path(str(prefix) + ".md"), _report_markdown(report))
    return report


def prepared_items(stage, items, source_preds):
    """Bind each metered request to the exact messages for its own arm."""
    prepared = []
    ledger_items = []
    for entry, sample, gold in items:
        profile, meta = build_normalized_profile(sample)
        if stage == "r1":
            messages = r1_messages(sample, gold, profile)
        else:
            messages = r2_messages(sample, source_preds[entry["_key"]], profile, meta)
        ledger_items.append(({**entry, "prompt_sha256": base.digest(messages)}, sample, gold))
        prepared.append((messages, meta))
    return ledger_items, prepared


def seed_r1_ledger(path, run, ledger_items):
    """Import at most one replayable, metered tutor reply per exact R1 prompt."""
    require(path.is_file(), f"Missing R1 tutor seed ledger: {path}")
    prompts = {entry["_key"]: (entry["prompt_sha256"], gold) for entry, _, gold in ledger_items}
    selected = {}
    for row in base.jsonl_rows(path):
        key = row.get("_key")
        elapsed = row.get("elapsed_seconds", 0)
        if not (isinstance(key, str) and key in prompts and key not in selected
                and row.get("prompt_sha256") == prompts[key][0] and row.get("valid") is True
                and row.get("role") == "tutor" and row.get("requested") == TUTOR
                and row.get("http_status") == 200 and row.get("finish_reason") == "stop"
                and base.model_matches("chatanywhere", TUTOR, row.get("model"))
                and isinstance(row.get("content"), str) and type(elapsed) in (int, float)
                and 0 <= elapsed < float("inf")):
            continue
        try:
            obj = base.strict_json(row["content"])
            if not isinstance(obj, dict):
                continue
            base.validate_tutor(obj, prompts[key][1])
            base.metered_tokens(row)
        except (ValueError, base.HaltRun):
            continue
        selected[key] = row
    atomic_text(run / "requests.jsonl", "".join(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n"
                                                for row in selected.values()))


def r2_item(transport, item, messages, meta, r1, judge):
    entry, _, gold = item
    key = entry["_key"]
    source_pred, source_grade = r1[0][key], r1[1][key]
    payload = {"model": TUTOR, "messages": messages, "temperature": 0.0, "max_tokens": 2048,
               "response_format": {"type": "json_object"}}
    raw = transport.complete(key, "tutor", entry["prompt_sha256"], payload, lambda obj: validate_step2(obj, meta))
    pred = {**source_pred, **base.strict_json(raw)}
    cfg = base.grader.GradeConfig(judge, 0.0, base.JUDGE_CAP, 1, False)

    def teaching_completion(*, messages, model, temperature, max_completion_tokens, **_):
        require(model == judge and temperature == 0 and max_completion_tokens == base.JUDGE_CAP
                and messages[-1]["content"].startswith("GOLD:"), "Unexpected R2 judge request")
        judge_payload = {"model": model, "messages": messages, "temperature": temperature,
                         "max_tokens": max_completion_tokens, "response_format": {"type": "json_object"}}
        return transport.complete(key, "judge", base.digest(messages), judge_payload,
                                  lambda obj: base.validate_scores(obj, obj.get("reason")))

    # Use the same whitespace handling, teaching prompt, score conversion, and ROUGE as B0.
    candidate = base.grader._norm_text(pred["content"])
    reference = base.grader._norm_text(gold["content"])
    with patch.object(base.grader, "chat_completion_with_retry", teaching_completion):
        scores, reason, error = base.grader._grade_content_with_gpt(cfg, candidate, reference)
    require(error is None, "Official teaching grade failed")
    scorer = base.grader.rouge_scorer.RougeScorer(["rougeL"], use_stemmer=True)
    grade = {**source_grade, "content_scores": scores, "content_reason": reason,
             "rouge_l": scorer.score(reference, candidate)["rougeL"].fmeasure}
    return pred, grade


def check_fixed(r1, r2):
    for key, pred in r2[0].items():
        require(all(pred[f] == r1[0][key][f] for f in ("memory", "diagnosis", "strategy", "reason")),
                "R2 prediction changed an inherited R1 field")
        require(all(r2[1][key][f] == r1[1][key][f] for f in
                    ("memory_correct", "diagnosis_correct", "diagnosis_pred", "diagnosis_gold")),
                "R2 changed an inherited R1 grade")


def run_stage(stage, args, items, r1=None):
    run = {"b0": args.b0_dir, "r1": args.r1_dir, "r2": args.r2_dir}[stage]
    if stage == "b0":
        frozen_preds = read_predictions(args.b0_source_preds, items)
        ledger_items = items
    else:
        ledger_items, prepared = prepared_items(stage, items, r1[0] if r1 else None)
    # R2 binds to the complete R1 pair as well as the Step 2 prompts (which exclude memory).
    protocol = {"stage": stage, "commit": base.COMMIT, "inputs_sha256": base.SLICE_HASHES,
                "python_hash_seed": 42, "provider": "chatanywhere", "tutor": TUTOR, "judge": args.judge,
                "temperature": 0.0, "tutor_reasoning_effort": "low", "judge_output_cap": base.JUDGE_CAP,
                "tutor_output_cap": {"b0": 0, "r1": 4096, "r2": 2048}[stage],
                "tutor_prompts_sha256": base.digest([e["prompt_sha256"] for e, _, _ in ledger_items])}
    prior_tokens = 0
    if stage == "b0":
        protocol["source_predictions_sha256"] = base.digest([frozen_preds[e["_key"]] for e, _, _ in items])
    elif (args.b0_dir / "items").is_dir():
        # Charge the dev30 regrade, excluding the historical dev60 baseline.
        prior_tokens = sum(base.metered_tokens(row) for row in base.jsonl_rows(args.b0_dir / "requests.jsonl"))
    if r1 is not None:
        protocol["r1_results_sha256"] = base.digest(r1)
        prior_tokens += sum(base.metered_tokens(row) for row in base.jsonl_rows(args.r1_dir / "requests.jsonl"))

    with base.locked_directory(run, args.resume) as fresh:
        protocol_path = run / "protocol.json"
        if fresh or not any(run.iterdir()):
            protocol["elapsed_seconds"] = 0
            base.write_json(protocol_path, protocol)
        else:
            protocol = base.read_protocol(protocol_path, protocol)
        if stage == "r1" and args.seed_r1_tutor_from and not (run / "requests.jsonl").exists():
            seed_r1_ledger(args.seed_r1_tutor_from, run, ledger_items)

        # A checkpoint directory is committed with one rename after both rows validate.
        # The public JSONLs are deterministic projections of those complete pairs.
        checkpoints = run / "items"
        checkpoints.mkdir(exist_ok=True)
        keys = [entry["_key"] for entry, _, _ in items]
        destinations = [checkpoints / f"{i:02d}" for i in range(1, len(keys) + 1)]
        require(set(checkpoints.iterdir()) <= set(destinations), "Unrecognized item checkpoint")
        done = set()
        for dest, item in zip(destinations, items):
            if dest.exists():
                done.update(base.completed_keys(dest, [item]))
                require(item[0]["_key"] in done, "Empty or misplaced item checkpoint")
        ledger, used, previous = base.read_ledger(run, ledger_items, protocol, set() if stage == "b0" else done)
        if stage == "b0":
            require(all(row["role"] == "judge" for row in ledger)
                    and done <= {row["_key"] for row in ledger if row["valid"]},
                    "Invalid B0 judge provenance for frozen predictions")
        require(prior_tokens + used <= args.max_total_tokens, "Cumulative experiment token cap exceeded")
        marker = run / "COMPLETE"
        if len(done) < len(items):
            require(not marker.exists(), "Completed run is missing an item checkpoint")
            base.load_env(base.ENV_PATH, ("OPENAI_API_KEY", "OPENAI_BASE_URL"))
            credential = os. environ.get("OPENAI_API_KEY")
            require(credential and credential.strip(), "OPENAI_API_KEY is absent")
            url = base.completion_url(os. environ.get("OPENAI_BASE_URL") or base.CHATANYWHERE_BASE)
            start = time.monotonic()
            with base.requests.Session() as client:
                client.auth = base.BearerAuth(credential)
                transport = base.CompletionTransport(client, url, run, args, ledger, prior_tokens + used,
                                                     previous - start)
                try:
                    for i, (item, dest) in enumerate(zip(ledger_items, destinations)):
                        if item[0]["_key"] in done:
                            continue
                        # A crashed staging directory is never treated as a committed item.
                        with tempfile.TemporaryDirectory(dir=run, prefix=".staging-") as tmp:
                            pair = Path(tmp) / "pair"
                            pair.mkdir()
                            if stage == "b0":
                                # Supply the frozen tutor result so only the official grader makes requests.
                                pred = frozen_preds[item[0]["_key"]]
                                with patch.object(base.tutor, "process_one_sample", return_value=pred):
                                    base.run_items(transport, [item], pair, protocol)
                            elif stage == "r1":
                                messages, _ = prepared[i]
                                prompts = tuple(m["content"] for m in messages)
                                with patch.object(base.tutor, "_build_prompts", return_value=prompts):
                                    base.run_items(transport, [item], pair, protocol)
                            else:
                                messages, meta = prepared[i]
                                pred, grade = r2_item(transport, item, messages, meta, r1, args.judge)
                                base.write_line(pair / "predictions.jsonl", pred)
                                base.write_line(pair / "grades.jsonl", grade)
                            require(base.completed_keys(pair, [item]) == {item[0]["_key"]}, "Invalid item checkpoint")
                            pair.rename(dest)
                finally:
                    protocol["elapsed_seconds"] = previous + time.monotonic() - start
                    base.write_json(protocol_path, protocol)
        elif previous > protocol["elapsed_seconds"]:
            protocol["elapsed_seconds"] = previous
            base.write_json(protocol_path, protocol)
        # Also repairs a crash during final export without making another request.
        for filename in ("predictions.jsonl", "grades.jsonl"):
            atomic_text(run / filename, "".join((dest / filename).read_text(encoding="utf-8") for dest in destinations))
        result = read_arm(run, items)
        if stage == "b0":
            base.write_json(run / "summary.json",
                            base.summarize(run, items, base.FROZEN / "dev60.tests.jsonl", protocol["elapsed_seconds"]))
        elif stage == "r2":
            check_fixed(r1, result)
        atomic_text(marker, f"Graded {len(items)} frozen pure-text items.\n")
        print(f"Completed {stage.upper()} ({len(items)} pairs) in {run}")
        return result


def print_plan(args, items, mismatch):
    print(f"dev30_pure_text: {len(items)} paired items, {len(items) - len(mismatch)} clean; "
          f"RF=6 CG=9 PE=8 TD=7. Stage: {args.stage}. Local token cap: {args.max_total_tokens:,}.")
    if args.stage == "report":
        print("Report reads saved predictions and grades. Estimated model tokens: 0.")
        return
    if args.stage == "b0" or (args.stage == "all" and args.judge != DEFAULT_JUDGE):
        status = ("already complete" if (args.b0_dir / "COMPLETE").exists() else
                  "30–150 judge calls for a full regrade, before retries")
        print(f"B0: 0 tutor tokens; {args.judge}: {status}.")
        if args.stage == "b0":
            return
    # Use only the shipped tokenizer cache. Verify it before invoking the encoding loader,
    # which would otherwise try to download a missing or damaged vocabulary.
    import tiktoken
    cache = base.ROOT / "tokenizers"
    vocab = cache / "fb374d419588a4632f3f557e76b4b70aebbca790"
    require(hashlib.sha256(vocab.read_bytes()).hexdigest()
            == "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d", "Local tokenizer mismatch")
    with patch.dict(os. environ, TIKTOKEN_CACHE_DIR=str(cache)):
        enc = tiktoken.get_encoding("o200k_base")
    for stage in ("r1", "r2"):
        if args.stage not in (stage, "all"):
            continue
        # A planning proxy only. Actual R2 execution always loads the completed R1 pair.
        source = None
        if stage == "r2":
            path = args.b0_dir / "predictions.jsonl"
            if not path.is_file() or (args.judge != DEFAULT_JUDGE and not (args.b0_dir / "COMPLETE").exists()):
                path = args.b0_source_preds
            source = read_predictions(path, items)
        _, prompts = prepared_items(stage, items, source)
        lengths = [sum(len(enc.encode_ordinary(m["content"])) for m in messages) for messages, _ in prompts]
        details = ("30 tutor + 30–150 judge calls" if stage == "r1" else
                   "30 tutor + 30 teaching judge calls, B0 decisions as length proxy")
        print(f"{stage.upper()}: estimated tutor input tokens {sum(lengths):,} "
              f"({min(lengths):,}–{max(lengths):,}/item, excluding chat framing); {details}, before replay or retries.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("b0", "r1", "r2", "report", "all"), default="all")
    parser.add_argument("--judge", choices=(DEFAULT_JUDGE, "gemini-3-flash-preview"), default=DEFAULT_JUDGE)
    parser.add_argument("--execute", action="store_true", help="execute the selected stage")
    parser.add_argument("--report-only", action="store_true", help="write the offline report from completed JSONLs")
    parser.add_argument("--resume", action="store_true", help="reuse validated checkpoints and metered replies")
    parser.add_argument("--retries", type=int, default=5)
    parser.add_argument("--max-total-tokens", type=int, default=1_500_000,
                        help="cumulative metered tokens across the B0 regrade, R1 and R2, including retries")
    parser.add_argument("--out-dir", type=Path, default=RUNS, help="parent of default rival runs and report")
    parser.add_argument("--r1-dir", type=Path)
    parser.add_argument("--r2-dir", type=Path)
    parser.add_argument("--b0-dir", type=Path)
    parser.add_argument("--b0-source-preds", type=Path, default=B0_DIR / "predictions.jsonl")
    parser.add_argument("--seed-r1-tutor-from", type=Path, help="reuse matching tutor replies from this requests.jsonl")
    parser.add_argument("--report-prefix", type=Path,
                        help="report basename or path, relative to --out-dir unless absolute")
    args = parser.parse_args(argv)
    require(args.retries >= 0 and args.max_total_tokens > 0, "Invalid retries or token allowance")
    args.provider = "chatanywhere"
    args.tutor_reasoning_effort = "low"
    args.max_tutor_calls = 30 * (args.retries + 1)
    args.max_judge_calls = 150 * (args.retries + 1)
    model_suffix = f"{TUTOR}-effort-low__judge-{args.judge}"
    default_b0 = B0_DIR if args.judge == DEFAULT_JUDGE else args.out_dir / f"dev30-puretext-B0__{model_suffix}"
    args.b0_dir = (args.b0_dir or default_b0).resolve()
    args.r1_dir = (args.r1_dir or args.out_dir / f"dev30-puretext-R1-profile__{model_suffix}").resolve()
    args.r2_dir = (args.r2_dir or args.out_dir / f"dev30-puretext-R2-decoupled__{model_suffix}").resolve()
    dirs = [args.b0_dir, args.r1_dir, args.r2_dir]
    require(not any(a.is_relative_to(b) for i, a in enumerate(dirs) for j, b in enumerate(dirs) if i != j),
            "Arm directories must be distinct and non-nested")
    suffix = "" if args.judge == DEFAULT_JUDGE else f"__judge-{args.judge}"
    prefix = (args.out_dir / (args.report_prefix or Path(f"comparison_dev30_B0_R1_R2{suffix}"))).resolve()
    require(not any(prefix.is_relative_to(d) for d in dirs), "Report must be outside arm directories")
    items = select_items()
    mismatch = load_mismatch(items)
    if not args.execute and not args.report_only:
        print_plan(args, items, mismatch)
        print("Dry run completed. Model requests: 0")
        return 0
    regrade_b0 = args.stage == "all" and args.judge != DEFAULT_JUDGE and not (args.b0_dir / "COMPLETE").exists()
    if not args.report_only and (args.stage == "b0" or regrade_b0):
        b0 = run_stage("b0", args, items)
    elif args.report_only or args.stage in ("r2", "all", "report"):
        b0 = read_arm(args.b0_dir, items, baseline=True, judge=args.judge)
    if not args.report_only and args.stage in ("r1", "all"):
        run_stage("r1", args, items)
    if args.report_only or args.stage in ("r2", "all", "report"):
        r1 = read_arm(args.r1_dir, items, judge=args.judge)
        if not args.report_only and args.stage in ("r2", "all"):
            run_stage("r2", args, items, r1)
        r2 = read_arm(args.r2_dir, items, judge=args.judge)
        make_report(items, {"B0": b0, "R1": r1, "R2": r2}, mismatch, prefix, args.judge)
        print(f"Wrote paired reports {prefix}.md and {prefix}.json")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except base.HaltRun as exc:
        sys.exit(f"Stopped: {exc}")
