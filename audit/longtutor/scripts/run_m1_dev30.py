"""Two-stage LongTutor prototype on frozen dev30 pure text. The default is offline."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
from statistics import median
import sys
import tempfile
import time
import unicodedata
from unittest.mock import patch

sys.dont_write_bytecode = True
if __name__ == "__main__" and os. environ.get("PYTHONHASHSEED") != "42":
    os.execve(sys.executable, [sys.executable, "-B", __file__, *sys.argv[1:]],
              dict(os. environ, PYTHONHASHSEED="42"))

import run_baseline as base
import run_rivals_dev30 as rivals
import baseline_summary as summary
from baseline_transport import require


STRATEGIES = base.tutor.strategy_MAP


def _kc_stats(records):
    """Records are newest first. Accuracy is undefined for an empty KC history."""
    correct = [r for r in records if r["outcome"] == "正确"]
    recent = records[:10]
    return {
        "count": len(records), "correct": len(correct),
        "acc": len(correct) / len(records) if records else None,
        "days_since_last_correct": correct[0]["days_ago"] if correct else None,
        "last_attempt_outcome": records[0]["outcome"] if records else None,
        "recent_10_acc": sum(r["outcome"] == "正确" for r in recent) / len(recent) if recent else None,
    }


def _evidence_signals(leaf):
    accuracy, gap = leaf["acc"], leaf["days_since_last_correct"]
    if accuracy is None or accuracy < 0.50:
        mastery = "COLD_OR_LOW"
        hint = "先检验 Conceptual Gap：学生是否缺少这道题所需的概念基础？"
    elif accuracy < 0.65:
        mastery = "MODERATE"
        hint = ("结合最近同末级尝试检验掌握是否不稳定，再看间隔是否支持遗忘；"
                "比较正例与当前题，区分迁移困难和执行失误。")
    else:
        mastery = "ESTABLISHED"
        if gap is not None and gap > 4:
            hint = "先检验 Recall Failure：先前掌握过，距同末级最后一次答对已超过四个整天。"
        else:
            hint = ("STRUCTURAL TRANSFER VS EXECUTION SLIP TEST：比较正例与当前题。"
                    "同原理而情境、求解方向、约束或组合方式变了，考虑 Transfer Deficit；"
                    "解题模板实质相同，计算、符号或步骤可能出错，考虑 Procedural Error。"
                    "只有直接考查以往机械练习未覆盖的抽象定义、性质或从属关系陷阱时才考虑 Conceptual Gap。")
    decay = "NEVER_CORRECT" if gap is None else ("LONG_GAP_FORGETTING" if gap > 4 else "RECENT_ACTIVE")
    return {"MASTERY_SIGNAL": mastery, "TEMPORAL_DECAY_SIGNAL": decay, "ACTIVE_SUBSPACE_HINT": hint}


def _question_content(record):
    # The visible current-question renderer includes the type prefix and LaTeX
    # delimiters. Keep the text, mathematical expressions and all choice wording.
    content = re.sub(r"^[^:\n]+: ", "", record["content"], count=1)
    return " ".join(content.replace("$$", "").split())


def extract_symbolic_evidence(sample):
    """Use only the two visible fields, including all historical attempts in KC counts.

    The XES renderer already removed taxonomy roots and flattened the remaining
    segments. Its final visible segment is the observable leaf. The shared parser
    uses audit_gold_kc_mismatch.normalize independently on each segment.
    """
    current = rivals._parse_visible_turn(sample["question_info"])
    history = sample["history_info"]
    require(len(history) == 199, "Expected exactly 199 visible history turns")
    now = datetime.fromisoformat(current["timestamp"])
    newer_time = now
    segments = set(current["concepts"])
    leaf, siblings, candidates = [], [], []
    seen_qids = {current["qid"]}
    overall_hits = recent_hits = 0
    for turns_ago, raw in enumerate(reversed(history), 1):
        record = rivals._parse_visible_turn(raw)
        then = datetime.fromisoformat(record["timestamp"])
        require(then <= newer_time, "Out-of-order or future visible history turn")
        newer_time = then
        correct = record["outcome"] == "正确"
        overall_hits += correct
        if turns_ago <= 10:
            recent_hits += correct
        exact = bool(current["leaf"] and current["leaf"] == record["leaf"])
        related = exact or not segments.isdisjoint(record["concepts"])
        # Citation metrics resolve repeated QIDs to their latest visible outcome.
        latest_prior = record["qid"] not in seen_qids
        seen_qids.add(record["qid"])
        if related:
            days_ago = (now - then).days
            (leaf if exact else siblings).append({"outcome": record["outcome"], "days_ago": days_ago})
            if latest_prior:
                candidates.append({
                    "qid": record["qid"], "date": then.date().isoformat(), "days_ago": days_ago,
                    "turns_ago": turns_ago, "kc_match_level": "exact_leaf" if exact else "sibling_module",
                    "outcome": record["outcome"], "content": _question_content(record)[:220],
                })
    leaf_stats = _kc_stats(leaf)
    positives = sorted((r for r in candidates if r["outcome"] == "正确"),
                       key=lambda r: (r["kc_match_level"] != "exact_leaf", r["turns_ago"]))
    return {
        "leaf_kc": current["leaf"], "leaf_stats": leaf_stats, "sibling_stats": _kc_stats(siblings),
        "recent_10_acc": recent_hits / 10, "overall_acc": overall_hits / len(history),
        "positive_anchors": positives[:5],
        "recent_wrong_context": [r for r in candidates if r["outcome"] == "错误"][:2],
        **_evidence_signals(leaf_stats),
    }


DIAG_SYSTEM = """你负责诊断小学生这一次错题的主要原因。统计来自该生先前199次作答。leaf_stats 是同末级；
sibling_stats 是仅共享其他概念段；各组 recent_10_acc 取该组最近至多10次，顶层正确率取全科历史或最近10次。
同末级零次或正确率低于50%提示冷启动或低掌握，50%至不足65%提示中等，65%起提示较稳固。
超过4个整天指距上次同末级答对的间隔；从未答对要单独考虑。同末级样本少时可参考旁系题，但要区分证据强弱。
掌握和时间信号只是线索。用旧题内容比较数学结构、表面情境、约束及求解方向，结合样本量权衡，不能机械照搬提示。
若换情境、逆向求解、增加条件或有非常规组合，检验能否迁移。若与已会题是同一套路，检验计算、符号或过程失误。
recent_wrong_context 只作诊断对照，绝不能用作教学榜样。positive_anchors 中选一道最能搭桥的已答对旧题；
只有列表为空才填 null。没有正例时如实说明证据局限，不要虚构学生的解题过程。
只输出 JSON 对象，恰有 diagnosis、strategy、structural_comparison、reason、positive_anchor_qid、anchor_bridge。
diagnosis 和 strategy 必须成对使用下列英文原名。其余说明用精简中文，每项一两句；题号只写在 positive_anchor_qid
中（纯数字字符串或 null）。structural_comparison 点明共同原理、相同或变化之处；reason 解释本次诊断；
anchor_bridge 写出所选旧题到当前题的一处具体联系；无正例时说明没有合适正例。"""


def diag_messages(sample, evidence):
    pairs = "\n".join(f"{label} -> {strategy}" for label, strategy in STRATEGIES.items())
    # Bracket the IDs for display only. The validator uses the original digit strings.
    visible = dict(evidence)
    for name in ("positive_anchors", "recent_wrong_context"):
        visible[name] = [dict(r, qid=f"[{r['qid']}]") for r in evidence[name]]
    user = (f"### CURRENT QUESTION\n{sample['question_info']}\n\n### SYMBOLIC EVIDENCE\n"
            + json.dumps(visible, ensure_ascii=False, separators=(",", ":")))
    return base.tutor.build_messages(DIAG_SYSTEM + "\n" + pairs, user)


DIAG_FIELDS = {"diagnosis", "strategy", "structural_comparison", "reason", "positive_anchor_qid", "anchor_bridge"}


def validate_diag(obj, evidence):
    require(isinstance(obj, dict) and set(obj) == DIAG_FIELDS, "Invalid M1-Diag JSON fields")
    label = obj["diagnosis"]
    require(isinstance(label, str) and label in STRATEGIES and obj["strategy"] == STRATEGIES[label],
            "Invalid diagnosis or official paired strategy")
    for name in ("reason", "structural_comparison"):
        require(isinstance(obj[name], str) and obj[name].strip(), f"Missing diagnosis {name}")
    qid = obj["positive_anchor_qid"]
    permitted = {r["qid"] for r in evidence["positive_anchors"] if r["outcome"] == "正确"}
    if permitted:
        matched = re.fullmatch(r"\[?([0-9]+)\]?", qid.strip()) if isinstance(qid, str) else None
        require(matched is not None and matched.group(1) in permitted,
                "positive_anchor_qid must identify a supplied correct prior problem")
        obj["positive_anchor_qid"] = matched.group(1)
    else:
        require(qid is None, "positive_anchor_qid must be null without a solved candidate")
    require(isinstance(obj["anchor_bridge"], str) and (qid is None or obj["anchor_bridge"].strip()),
            "Missing positive anchor bridge")


TEACH_GUIDES = {
    "Retrieval Practice": "唤起记忆，给一个线索，让孩子自己想起并用到以前的规则。",
    "Conceptual Explanation": "用孩子熟悉的例子说清一个关键概念，再让孩子辨认它。",
    "Stepwise Scaffolding": "把卡住的运算拆成很小的步骤，只带到孩子能亲手做的下一步。",
    "Analogical Transfer": "把已会的思路对应到这一题，具体说明哪里相同、哪里要改变。",
}
TEACH_SYSTEM = """你是小学数学老师。直接对孩子说自然、简洁的中文，以“小同学，”开头。全程只执行指定的一种策略，
不要混用策略，不写诊断、英文策略名、教学法标签或分析标题。若给了已答对的旧题，第一句话就温暖地指出孩子曾做对
的[题号]和具体题意，再搭一座联系当前题的桥。只引用该题。无正例时直接从当前题入手，绝不编造经历。
目标160–260个中文字符，最多约320个字符；若需编号，最多三个短步骤。用小学算术、直观图示或生活语言，
不用x/y列方程、组合数C(n,k)或阶乘。绝不说出最终数值或正确选项字母。只留一个具体而小的下一步让孩子计算
或回答，最后用这一句问句收尾。只输出 JSON 对象 {"content":"对孩子说的话"}。"""


def teach_messages(sample, diag, evidence):
    validate_diag(diag, evidence)
    qid = diag["positive_anchor_qid"]

    def single_anchor_text(text):
        return rivals.QID_CITATION.sub(lambda match: match[0] if match[1] == qid else "旧题", text)

    fixed = {k: single_anchor_text(diag[k]) for k in ("diagnosis", "strategy", "reason", "structural_comparison")}
    if qid is None:
        anchor = "没有可用的已答对相关旧题。"
    else:
        chosen = next(r for r in evidence["positive_anchors"] if r["qid"] == qid)
        record = rivals._parse_visible_turn(sample["history_info"][-chosen["turns_ago"]])
        require(record["qid"] == qid and record["outcome"] == "正确", "Selected prior turn is not a solved anchor")
        anchor = json.dumps({"qid": f"[{qid}]", "date": chosen["date"], "content": _question_content(record),
                             "anchor_bridge": single_anchor_text(diag["anchor_bridge"])}, ensure_ascii=False)
    user = (f"### CURRENT QUESTION\n{sample['question_info']}\n\n### M1-Diag\n"
            + json.dumps(fixed, ensure_ascii=False) + "\n\n### 已核实的正例\n" + anchor)
    return base.tutor.build_messages(TEACH_SYSTEM + "\n本次具体做法：" + TEACH_GUIDES[diag["strategy"]], user)


NUMBERED_STEP = re.compile(
    r"(?m)^[ \t]*(?:[（(][1-9一二三四五六七八九][）)]|[1-9][.．、)）](?![0-9])|"
    r"[一二三四五六七八九]、|第[一二三四五六七八九0-9]步|[①-⑩])")
EXPLICIT_ANSWER = re.compile(
    r"(?:答案|最终结果|正确选项)\s*(?:就是|等于|是|为|[:=])\s*(?:选项\s*)?[-+]?(?:[0-9A-H]|[零〇一二两三四五六七八九十百千])"
    r"|(?:所以|因此|应该|应当)\s*选(?:择|选项)?\s*[A-H](?![a-zA-Z])", re.I)


def validate_teach(obj, diag):
    require(isinstance(obj, dict) and set(obj) == {"content"}
            and isinstance(obj["content"], str) and obj["content"].strip(), "Invalid M1-Teach JSON content")
    text = obj["content"].strip()
    qid = diag["positive_anchor_qid"]
    cited = set(rivals.QID_CITATION.findall(text))
    allowed = {qid} if qid is not None else set()
    require(cited <= allowed, "Teaching cited an unapproved or hallucinated question ID")


def verify_train940():
    """Read-only check of fixed priors on the annotated training complement.

    Exclude frozen dev lines before decoding annotations or rendering student
    episodes. Diagnosis labels enter only the returned train-only cross-tab.
    Never called by either inference stage.
    """
    from audit_data import upstream_components
    from audit_gold_kc_mismatch import normalize
    from itertools import islice

    data = base.REPO / "data" / "XES3G5M"
    manifest = base.FROZEN / "dev60.manifest.jsonl"
    require(hashlib.sha256(manifest.read_bytes()).hexdigest() == base.SLICE_HASHES[manifest.name],
            "Train split exclusion manifest differs from the frozen digest")
    dev = [json.loads(line) for line in manifest.read_bytes().splitlines()]
    excluded = {r["gold_line"] for r in dev}
    require(len(excluded) == 60 and all(r["gold_line"] == r["sequence_line"] for r in dev),
            "Unaligned train/dev split")
    renderers, segmenters = upstream_components()
    segment = segmenters["XES3G5M"]
    renderers["_concept_segments"] = segment
    render = renderers["_render_qinfo_str"]
    with (data / "questions.jsonl").open(encoding="utf-8") as file:
        # The released renderer uses these four public question fields only.
        bank = {str(r["id"]): {k: r["info"][k] for k in ("type", "content", "options", "concepts")}
                for r in map(json.loads, file)}
    leaves = {q: normalize(s[-1]) if (s := segment(info["concepts"])) else "" for q, info in bank.items()}
    mastery, decay, labels_by_signals, keys = Counter(), Counter(), {}, set()
    anchored = 0
    with (data / "sequences_long.jsonl").open(encoding="utf-8") as sequences, \
            (data / "human_an_updated.jsonl").open(encoding="utf-8") as annotations:
        # The 1,000 annotated episodes align with the first 1,000 sequences.
        for n, (seq_line, gold_line) in enumerate(zip(islice(sequences, 1000), annotations, strict=True), 1):
            if n in excluded:
                continue
            raw, gold = json.loads(seq_line), json.loads(gold_line)
            seq = raw["sequence"]
            texts = [render(bank[str(t["question"])], t) for t in seq]
            sample = {"question_info": texts[-1], "history_info": texts[:-1]}
            key = renderers["_sample_key"]({"uid": raw["uid"], "question_info": texts[-1]})
            require(key == gold["_key"] and key not in keys, "Duplicate or misaligned train episode")
            keys.add(key)
            evidence = extract_symbolic_evidence(sample)
            now = seq[-1]
            leaf = leaves[str(now["question"])]
            matched = [t for t in seq[:-1] if leaf and leaf == leaves[str(t["question"])]]
            correct = [t for t in matched if t["response"] == 1]
            gap = ((datetime.fromisoformat(now["timestamp"]) - datetime.fromisoformat(correct[-1]["timestamp"])).days
                   if correct else None)
            stats = evidence["leaf_stats"]
            require((stats["count"], stats["correct"], stats["days_since_last_correct"]) ==
                    (len(matched), len(correct), gap), "Train leaf trajectory disagrees with source turns")
            last_seen = {str(t["question"]): t["response"] for t in seq[:-1]}
            require(all(last_seen[r["qid"]] == expected for name, expected in
                        (("positive_anchors", 1), ("recent_wrong_context", 0)) for r in evidence[name]),
                    "Train candidate outcome disagrees with source turns")
            m, d = evidence["MASTERY_SIGNAL"], evidence["TEMPORAL_DECAY_SIGNAL"]
            mastery[m] += 1
            decay[d] += 1
            anchored += bool(evidence["positive_anchors"])
            labels_by_signals.setdefault(f"{m} / {d}", Counter())[gold["diagnosis"]] += 1
    require(len(keys) == 940, "Expected exactly 940 training episodes")
    return {"train_episodes": len(keys), "held_out_excluded": len(excluded), "positive_anchor_available": anchored,
            "mastery_counts": dict(mastery), "decay_counts": dict(decay),
            "train_labels_by_signals": {k: dict(v) for k, v in labels_by_signals.items()}}


# M1 reporting

GENERATION_ARMS = ("B0", "R1", "R2", "M1")
S1_MODELS = {"S1-RandomForest": "forest", "S1-Tree d=3": "tree3"}
CLASS_ORDER = tuple(summary.DIAGNOSIS_CODES.values())
TEACHING_SCORES = (*summary.SCORES, "overall_score", "T-Avg")
REPORT_FLAGS = ("valid_prior_qid_cited", "correct_anchor_rate", "correct_anchor_precision",
                "hallucinated_qid_cited", "cited_gold_anchor_overlap",
                "english_meta_tag_flag", "algebra_or_formula_flag")
META_LABEL = re.compile("|".join(re.escape(label).replace(r"\ ", r"[\s_-]+")
                                 for label in STRATEGIES.values()), re.I)
# Also detect symbolic equations and factorial notation missed by the older rivals regex.
# A plain multiplication sign between two numbers is ordinary elementary arithmetic.
EXTRA_FORMULA = re.compile(
    r"(?<![a-z])c\s*[(^_]|(?:[0-9]+|(?<![a-z])[nk])\s*!(?!=)|"
    r"(?:设|令|未知数)\s*[xy](?![a-z])|(?<![a-z])[xy](?![a-z])\s*[/÷]\s*[xy](?![a-z])|"
    r"(?<![a-z])[xy](?![a-z])[\s\dxy()+−*/÷×^-]{0,40}[=＝]|"
    r"[=＝][\s\d()+−*/÷×^-]{0,40}[xy](?![a-z])", re.I)


def algebra_or_formula_flag(content):
    text = unicodedata.normalize("NFKC", content)
    # School arithmetic may spell the multiplication sign as a lowercase x.
    text = re.sub(r"(?<=\d)(\s*)[xX](\s*)(?=\d)", r"\1×\2", text)
    text = re.sub(r"\\(?:left|right|times|cdot|div|frac)\b", " ", text)
    text = text.translate(str.maketrans({"{": "(", "}": ")", "\\": " "}))
    return bool(rivals.FORMULA.search(text) or EXTRA_FORMULA.search(text))

# Frozen before M1 execution. Compare unrounded values separately on both nested slices.
GATE_RULES = {
    "Gate 1": [
        "Exact accuracy >= best of B0, R2, S1-RandomForest",
        "Macro-F1 > best of B0, R2, S1-RandomForest",
        "TD F1 > best of B0, R2, S1-RandomForest",
        "TD vs PE accuracy >= best of B0, R2, S1-RandomForest",
    ],
    "Gate 2": [
        "T-Avg > best of B0, R2",
        "Comprehension >= best of B0, R2",
        "Correct-only anchor coverage > best of B0, R2 or equals 100%",
        "Correct-only anchor precision = 100% with at least one citing response",
        "Median teaching length between 160 and 260 characters inclusive",
    ],
}


def _count_rate(count, eligible):
    return {"count": count, "eligible": eligible, "rate": count / eligible if eligible else None}


def _response_metrics(pred, grade, sample, gold, last_outcome):
    metrics = rivals._item_metrics(pred, grade, sample, gold)
    content = pred["content"]
    cited = set(rivals.QID_CITATION.findall(content))
    only_correct = bool(cited) and all(last_outcome.get(qid) == "正确" for qid in cited)
    metrics.update({
        "correct_anchor_rate": only_correct,
        "correct_anchor_precision": only_correct if cited else None,
        "cited_qid_outcomes": {qid: last_outcome.get(qid) for qid in sorted(cited)},
        "english_meta_tag_flag": bool(META_LABEL.search(content)),
        "algebra_or_formula_flag": algebra_or_formula_flag(content),
        "char_length": len(content),
    })
    return metrics


def _diagnosis_scores(gold, predicted):
    require(len(gold) == len(predicted) > 0, "Unaligned diagnosis vectors")
    pairs = Counter(zip(gold, predicted))
    matrix = [[pairs[a, b] for b in CLASS_ORDER] for a in CLASS_ORDER]
    require(sum(map(sum, matrix)) == len(gold), "Unrecognized diagnosis in compared arms")
    per_class = {}
    for i, code in enumerate(CLASS_ORDER):
        tp, support, assigned = matrix[i][i], sum(matrix[i]), sum(row[i] for row in matrix)
        per_class[code] = {"tp": tp, "gold": support, "predicted": assigned,
                           "recall": tp / support if support else 0.0,
                           "f1": 2 * tp / (support + assigned) if support + assigned else 0.0}
    correct = sum(c["tp"] for c in per_class.values())
    return {"n": len(gold), "correct": correct, "accuracy": correct / len(gold),
            "macro_f1": sum(c["f1"] for c in per_class.values()) / len(CLASS_ORDER),
            "per_class": per_class, "confusion_matrix": matrix}


def _add_spotlight(scores, official_correct):
    per_class = scores["per_class"]
    correct = sum(per_class[code]["tp"] for code in ("TD", "PE"))
    n = sum(per_class[code]["gold"] for code in ("TD", "PE"))
    return {**scores, "exact_correct": scores["correct"], "exact_accuracy": scores["accuracy"],
            "correct": official_correct, "accuracy": official_correct / scores["n"],
            "td_vs_pe": {"correct": correct, "n": n, "accuracy": correct / n if n else None},
            "td_f1": per_class["TD"]["f1"]}


def _apply_gates(arms):
    diag = [arms[name]["task2"] for name in ("B0", "R2", "S1-RandomForest")]
    diagnosis = arms["M1"]["task2"]
    measured = []
    for key in ("exact_accuracy", "macro_f1", "td_f1"):
        baseline = max(arm[key] for arm in diag)
        value = diagnosis[key]
        measured.append((value, baseline, value >= baseline if key == "exact_accuracy" else value > baseline))
    value = diagnosis["td_vs_pe"]["accuracy"]
    baseline = max(arm["td_vs_pe"]["accuracy"] for arm in diag)
    measured.append((value, baseline, value >= baseline))
    teaching = []
    for key in ("T-Avg", "comprehension_score"):
        baseline = max(arms[arm]["task3"][key] for arm in ("B0", "R2"))
        value = arms["M1"]["task3"][key]
        teaching.append((value, baseline, value > baseline if key == "T-Avg" else value >= baseline))
    faith = arms["M1"]["faithfulness"]
    coverage = faith["correct_anchor_rate"]["rate"]
    best = max(arms[name]["faithfulness"]["correct_anchor_rate"]["rate"] for name in ("B0", "R2"))
    precision = faith["correct_anchor_precision"]["rate"]
    length = faith["median_char_length"]
    teaching.extend([(coverage, best, coverage > best or coverage == 1.0),
                     (precision, 1.0, precision == 1.0), (length, [160, 260], 160 <= length <= 260)])
    gates = {}
    for name, values in (("Gate 1", measured), ("Gate 2", teaching)):
        checks = [{"rule": rule, "observed": obs, "threshold": threshold, "pass": passed}
                  for rule, (obs, threshold, passed) in zip(GATE_RULES[name], values)]
        gates[name] = {"checks": checks, "pass": all(row["pass"] for row in checks)}
    return gates


def _comparison_subset(rows, archived, slice_name):
    keys = [r["_key"] for r in rows]
    truth = [summary.DIAGNOSIS_CODES[r["gold_diagnosis"]] for r in rows]
    saved_keys = archived["evaluation_keys"][slice_name]
    saved_truth = archived["true_labels"][slice_name]
    require(len(saved_keys) == len(saved_truth) == len(keys) and dict(zip(saved_keys, saved_truth))
            == dict(zip(keys, truth)), f"Frozen keys or labels disagree with S1 on {slice_name}")
    gold_median = median(r["gold_char_length"] for r in rows)
    arms = {}
    for name in GENERATION_ARMS:
        metrics = [row["arms"][name] for row in rows]
        predictions = [summary.DIAGNOSIS_CODES[m["diagnosis"]] for m in metrics]
        task2 = _diagnosis_scores(truth, predictions)
        official = sum(m["diagnosis_correct"] for m in metrics)
        rates = {k: _count_rate(sum(m[k] is True for m in metrics), sum(m[k] is not None for m in metrics))
                 for k in REPORT_FLAGS}
        arms[name] = {
            "task2": _add_spotlight(task2, official),
            "task3": {k: sum(m[k] for m in metrics) / len(metrics) for k in TEACHING_SCORES},
            "faithfulness": {**rates, "median_char_length": median(m["char_length"] for m in metrics),
                             "gold_median_char_length": gold_median},
        }
    for name, saved_name in S1_MODELS.items():
        model = archived["models"]["S1"][saved_name]
        preds = model["predictions"][slice_name]
        scores = model["scores"][slice_name]
        require(scores == _diagnosis_scores(saved_truth, preds), f"S1 scores misaligned for {name}, {slice_name}")
        arms[name] = {"task2": _add_spotlight(scores, scores["correct"])}
        saved_by_key = dict(zip(saved_keys, preds))
        require(all(saved_by_key[row["_key"]] == row["s1_predictions"][name] for row in rows),
                "Inconsistent nested S1 prediction")
    return {"count": len(rows), "arms": arms, "gates": _apply_gates(arms),
            "paired": {f"M1 vs {other}": rivals._paired(rows, "M1", other, TEACHING_SCORES)
                       for other in ("R2", "B0")}}


def _m1_residuals(rows, items, m1):
    failures = []
    for row, (_, sample, gold) in zip(rows, items):
        key = row["_key"]
        metrics, pred, grade = row["arms"]["M1"], m1[0][key], m1[1][key]
        flags = []
        if not metrics["diagnosis_exact"]:
            flags.append("Exact diagnosis miss")
        flags.extend(f"{dim} ≤ 2" for dim in summary.SCORES if metrics[dim] <= 2)
        if metrics["hallucinated_qid_cited"]:
            flags.append("Hallucinated QID")
        if metrics["correct_anchor_precision"] is False:
            flags.append("Citation outside correct prior QIDs")
        if pred.get("positive_anchor_qid") and pred["positive_anchor_qid"] not in metrics["prior_qids_cited"]:
            flags.append("Selected anchor missing from teaching")
        flags.extend(name for name in ("english_meta_tag_flag", "algebra_or_formula_flag") if metrics[name])
        if not 160 <= metrics["char_length"] <= 260:
            flags.append("Outside target character range")
        if flags:
            failures.append({"_key": key, "uid": row["uid"], "current_qid": row["current_qid"],
                             "kc_mismatch": row["kc_mismatch"], "criteria": flags,
                             "gold_diagnosis": gold["diagnosis"], "diagnosis": pred["diagnosis"],
                             "min_dimension": min(metrics[dim] for dim in summary.SCORES),
                             "T-Avg": metrics["T-Avg"], "char_length": metrics["char_length"],
                             "scores": grade["content_scores"], "cited_qid_outcomes": metrics["cited_qid_outcomes"],
                             "question": sample["question_info"], "m1_reason": pred["reason"],
                             "m1_teaching": pred["content"], "judge_reason": grade["content_reason"]})
    # The stable sort preserves frozen order for tied criteria and scores.
    return sorted(failures, key=lambda r: (-len(r["criteria"]), r["min_dimension"], r["T-Avg"]))


def build_comparison(items, arms, mismatch):
    """Join the completed arms and archived S1 references after inference."""
    keys = {entry["_key"] for entry, _, _ in items}
    require(len(items) == len(keys) == 30 and set(arms) == set(GENERATION_ARMS), "Incomplete M1 comparison")
    for name, (preds, grades) in arms.items():
        require(keys == preds.keys() == grades.keys(), f"Unpaired {name} predictions and grades")
    require({str(entry["uid"]) for entry, _, _ in items if entry["_key"] in mismatch} == {"6690", "6083"}
            and len(mismatch) == 2, "Unexpected clean28 exclusions")
    rivals.check_fixed(arms["R1"], arms["R2"])
    source = base.ROOT / "diagnosis_separability_audit.json"
    source_bytes = source.read_bytes()
    archived = json.loads(source_bytes)["models"]
    require(tuple(archived["class_order"]) == CLASS_ORDER, "S1 class order differs from report")
    s1_keys = archived["evaluation_keys"]["dev30_pure_text"]
    s1 = {name: dict(zip(s1_keys, archived["models"]["S1"][model]["predictions"]["dev30_pure_text"]))
          for name, model in S1_MODELS.items()}
    rows = []
    for entry, sample, gold in items:
        key = entry["_key"]
        current = rivals.QID_CITATION.match(sample["question_info"])[1]
        prior = {}
        for turn in sample["history_info"]:
            record = rivals._parse_visible_turn(turn)
            if record["qid"] != current:
                prior[record["qid"]] = record["outcome"]
        require(arms["R1"][0][key]["memory"] == arms["M1"][0][key]["memory"]
                and arms["R1"][1][key]["memory_correct"] == arms["M1"][1][key]["memory_correct"],
                f"M1 Task 1 differs from R1 for {key}")
        rows.append({"_key": key, "uid": entry["uid"], "current_qid": current,
                     "gold_diagnosis": gold["diagnosis"], "gold_char_length": len(gold["content"]),
                     "kc_mismatch": mismatch.get(key), "s1_predictions": {name: by_key[key] for name, by_key in s1.items()},
                     "arms": {name: _response_metrics(preds[key], grades[key], sample, gold, prior)
                              for name, (preds, grades) in arms.items()}})
    failures = _m1_residuals(rows, items, arms["M1"])
    groups = {"all": _comparison_subset(rows, archived, "dev30_pure_text"),
              "clean": _comparison_subset([r for r in rows if not r["kc_mismatch"]], archived, "clean28")}
    return {"judge": "gemini-3-flash-preview", "s1_source": source.name,
            "s1_sha256": hashlib.sha256(source_bytes).hexdigest(), "class_order": CLASS_ORDER,
            "gold_dev30_reference_chars": 228, "gate_rules": GATE_RULES,
            "gate_pass_on_both_subsets": {gate: all(group["gates"][gate]["pass"] for group in groups.values())
                                          for gate in GATE_RULES},
            "subsets": groups, "items": rows, "residual_count": len(failures), "residual_failures": failures[:8]}


def _report_number(value):
    if value is None:
        return "n/a"
    if isinstance(value, list):
        return "–".join(map(str, value))
    return f"{value:.3f}" if isinstance(value, float) else str(value)


def _comparison_markdown(report):
    table = rivals._md_table
    lines = [
        "# Route 1 prototype on frozen dev30 pure text", "",
        f"B0, R1, R2 and M1 use gpt-5-mini at low reasoning effort and the official "
        f"{report['judge']} judge. M1 inherits R1’s Task 1 predictions and grades. "
        "The S1 random forest and depth-3 tree are archived diagnosis references trained on train940.", "",
        "The full slice has 30 students. Clean 28 excludes UIDs 6690 and 6083 under the saved KC mismatch audit. "
        "RF = Recall Failure, CG = Conceptual Gap, PE = Procedural Error, TD = Transfer Deficit.", "",
        "Accuracy includes official semantic matches for generated diagnoses. Exact accuracy, macro-F1 and "
        "class metrics use canonical labels. A prediction outside TD or PE counts as a miss on the TD vs PE slice. "
        "TD F1 includes false positives across the full reported subset.", "",
        "T-Avg averages history, strategy, coherence and comprehension. Every paired comparison uses the same "
        "student in both arms. Only [digits] citations count. Correct-only coverage uses all responses. "
        "Precision uses responses containing at least one bracketed QID. To qualify, every cited QID must "
        "differ from the current QID and its latest visible attempt must be correct. Gold overlap uses "
        "responses with a citable prior QID in Gold. Length counts Unicode characters, including punctuation and "
        "spaces. The supplied Gold dev30 reference is 228 characters.", "",
    ]
    order = ("B0", "R1", "R2", "S1-RandomForest", "M1", "S1-Tree d=3")
    for name, group in report["subsets"].items():
        arms = group["arms"]
        title = "All 30 pure-text items" if name == "all" else "Clean 28 items"
        lines.extend([f"## {title}", "", "### Task 2 diagnosis", ""])
        diagnoses, classes, matrices = [], [], []
        for arm in order:
            d = arms[arm]["task2"]
            spot = d["td_vs_pe"]
            diagnoses.append((arm, d["accuracy"], d["exact_accuracy"], d["macro_f1"],
                              f"{spot['correct']}/{spot['n']} ({spot['accuracy']:.3f})", d["td_f1"]))
            classes.append((arm, *(f"{d['per_class'][code]['recall']:.3f} / {d['per_class'][code]['f1']:.3f}"
                                   for code in CLASS_ORDER)))
            matrices.extend((arm, code, *row) for code, row in zip(CLASS_ORDER, d["confusion_matrix"]))
        lines.extend([*table(("Arm", "Accuracy", "Exact accuracy", "Macro-F1", "TD vs PE accuracy", "TD F1"), diagnoses),
                      "", *table(("Arm · Recall / F1", *CLASS_ORDER), classes),
                      "", "#### Confusion matrices", "", *table(("Arm", "Gold ↓ / Predicted →", *CLASS_ORDER), matrices), "",
                      "### Task 3 teaching", "",
                      *table(("Arm", *TEACHING_SCORES),
                             [(arm, *(arms[arm]["task3"][k] for k in TEACHING_SCORES)) for arm in GENERATION_ARMS]),
                      "", "#### Paired wins, ties and losses", "",
                      *table(("Pair", "Metric", "Wins", "Ties", "Losses"),
                             [(pair, k, counts["win"], counts["tie"], counts["loss"])
                              for pair, metrics in group["paired"].items() for k, counts in metrics.items()]),
                      "", "### Faithfulness and cognitive load", ""])
        flags = []
        for k in REPORT_FLAGS:
            cells = []
            for arm in GENERATION_ARMS:
                v = arms[arm]["faithfulness"][k]
                pct = f"{100*v['rate']:.1f}%" if v["rate"] is not None else "n/a"
                cells.append(f"{v['count']}/{v['eligible']} ({pct})")
            flags.append((k, *cells))
        flags.append(("Median characters", *(arms[a]["faithfulness"]["median_char_length"] for a in GENERATION_ARMS)))
        lines.extend([*table(("Metric", *GENERATION_ARMS), flags), "",
                      f"Gold median on this slice is {arms['M1']['faithfulness']['gold_median_char_length']:g} characters.",
                      "", "### Pre-registered gate evaluation", ""])
        for gate, result in group["gates"].items():
            subject = "Diagnosis + TD" if gate == "Gate 1" else "Teaching, positive anchors and length"
            lines.extend([f"**{gate} · {subject} · {'PASS' if result['pass'] else 'FAIL'}**", "",
                          *table(("Condition", "M1", "Comparator / target", "Result"),
                                 [(c["rule"], _report_number(c["observed"]), _report_number(c["threshold"]),
                                   "Pass" if c["pass"] else "Fail") for c in result["checks"]]), ""])
    lines.extend(["## Gate decisions across both subsets", "",
                  *table(("Gate", "Passed on both subsets"),
                         [(gate, "Yes" if ok else "No") for gate, ok in report["gate_pass_on_both_subsets"].items()]),
                  "", "## Top 8 remaining residual failures of M1", "",
                  f"{len(report['residual_failures'])} shown of {report['residual_count']} items meeting a failure "
                  "criterion. Ranking uses the number of triggered criteria, lowest teaching dimension, lowest "
                  "T-Avg, then frozen order.", ""])
    for i, r in enumerate(report["residual_failures"], 1):
        lines.extend([f"### {i}. UID {r['uid']} · [{r['current_qid']}] · {r['kc_mismatch'] or 'clean'}", "",
                      ", ".join(r["criteria"]), "",
                      f"Gold diagnosis {r['gold_diagnosis']}. M1 diagnosis {r['diagnosis']}. "
                      f"T-Avg {r['T-Avg']:.2f}. Teaching length {r['char_length']} characters.", ""])
        for field, label in (("question", "Question"), ("m1_reason", "Diagnosis reason"),
                             ("m1_teaching", "Teaching"), ("judge_reason", "Judge")):
            lines.extend([f"**{label}**", "", *("    " + line for line in r[field].splitlines()), ""])
    return "\n".join(lines)


def write_comparison(report, prefix):
    prefix = Path(prefix)
    markdown = _comparison_markdown(report)
    serialized = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with base.locked_directory(prefix.parent, resume=True):
        files = {Path(str(prefix) + ".json"): serialized, Path(str(prefix) + ".md"): markdown}
        for path, content in files.items():
            require(not path.is_symlink() and (not path.exists() or
                    (path.is_file() and path.read_bytes() == content.encode("utf-8"))),
                    f"Report destination already contains different data: {path}")
        for path, content in files.items():
            rivals.atomic_text(path, content)


# M1 execution

TUTOR = rivals.TUTOR
JUDGE = "gemini-3-flash-preview"
SUFFIX = f"__{TUTOR}-effort-low__judge-{JUDGE}"
RUN_NAME = f"dev30-puretext-M1-neurosym-posanchor{SUFFIX}"
REPORT_NAME = f"comparison_dev30_B0_R1_R2_M1__judge-{JUDGE}"
BASELINES = {arm: rivals.RUNS / f"dev30-puretext-{slug}{SUFFIX}"
             for arm, slug in (("B0", "B0"), ("R1", "R1-profile"), ("R2", "R2-decoupled"))}
AUDIT_SHA256 = "c33361a3007adc3506d647562abd2b978d10e1581df9991d4cc2fdff848aab01"
STAGES = {"M1-Diag": ("tutor", TUTOR, 2048), "M1-Teach": ("tutor", TUTOR, 1500),
          "diagnosis_judge": ("judge", JUDGE, base.JUDGE_CAP), "teaching_judge": ("judge", JUDGE, base.JUDGE_CAP)}
FIXED = {"commit": base.COMMIT, "inputs_sha256": base.SLICE_HASHES, "python_hash_seed": 42,
         "provider": "chatanywhere", "tutor": TUTOR, "tutor_reasoning_effort": "low", "judge": JUDGE,
         "temperature": 0.0, "judge_output_cap": base.JUDGE_CAP}


def load_baselines(items):
    arms = {}
    for name, path in BASELINES.items():
        require((path / "COMPLETE").is_file(), f"Incomplete reference arm {name}")
        base.read_protocol(path / "protocol.json", {**FIXED, "stage": name.lower()})
        arms[name] = rivals.read_arm(path, items, judge=JUDGE)
    rivals.check_fixed(arms["R1"], arms["R2"])
    require(hashlib.sha256((base.ROOT / "diagnosis_separability_audit.json").read_bytes()).hexdigest()
            == AUDIT_SHA256, "Changed S1 reference audit")
    return arms


def grade_item(call, pred, gold, memory_correct):
    """Use the pinned literal/semantic diagnosis and teaching grader. R1 owns Task 1."""
    def completion(*, messages, model, temperature, max_completion_tokens, **_):
        require((model, temperature, max_completion_tokens) == (JUDGE, 0, base.JUDGE_CAP),
                "Unexpected official judge configuration")
        user = messages[-1]["content"]
        if user.startswith("TASK:diagnosis\n"):
            stage = "diagnosis_judge"

            def validate(obj):
                require(type(obj.get("match")) is bool, "Invalid semantic judge Boolean")
        else:
            require(user.startswith("GOLD:\n"), "Unexpected official judge task")
            stage = "teaching_judge"

            def validate(obj):
                base.validate_scores(obj, obj.get("reason"))
        try:
            return call(stage, messages, validate)
        except Exception as exc:
            # The upstream grader catches Exception and otherwise turns failures into scores.
            raise base.HaltRun(f"Official judge transport failed ({type(exc).__name__})") from exc

    cfg = base.grader.GradeConfig(JUDGE, 0.0, base.JUDGE_CAP, 1, False)
    with patch.object(base.grader, "MEM_TYPES", ()), patch.object(base.grader, "chat_completion_with_retry", completion):
        grade = base.grader._process_one_sample(key=pred["_key"], pred=pred, gold=gold, grade_cfg=cfg)
    grade["memory_correct"] = memory_correct
    base.validate_grade(grade, pred, gold)
    return grade


def produce_item(item, evidence, messages, r1, call):
    entry, sample, gold = item
    key = entry["_key"]
    diag = base.strict_json(call("M1-Diag", messages, lambda obj: validate_diag(obj, evidence)))
    teach = base.strict_json(call("M1-Teach", teach_messages(sample, diag, evidence),
                                  lambda obj: validate_teach(obj, diag)))
    pred = {"_key": key, "memory": r1[0][key]["memory"], **diag, **teach}
    base.validate_tutor(pred, gold)
    return pred, grade_item(call, pred, gold, r1[1][key]["memory_correct"])


class MissingReply(base.HaltRun):
    """Offline replay reached the first as-yet-unanswered request."""


class ItemReplay:
    """Check even partial ledgers against the actual dynamic prompts, in causal order."""
    def __init__(self, rows):
        self.rows = iter(rows)

    def __call__(self, stage, messages, validate):
        role, model, _ = STAGES[stage]
        prompt_hash = base.digest(messages)
        for row in self.rows:
            require((row.get("stage"), row.get("role"), row.get("requested"), row.get("prompt_sha256"))
                    == (stage, role, model, prompt_hash), f"Request provenance mismatch at {stage}")
            if row["valid"]:
                require(row.get("http_status") == 200 and row.get("finish_reason") == "stop"
                        and base.model_matches("chatanywhere", model, row.get("model")), "Invalid completed reply")
                obj = base.strict_json(row["content"])
                require(isinstance(obj, dict), "Ledger reply must be an object")
                validate(obj)
                return row["content"]
        raise MissingReply(stage)


class M1Transport(base.CompletionTransport):
    """Meter each attempt. Transient HTTP and invalid completions share a retry allowance."""
    class InvalidOutput(base.HaltRun):
        pass

    def __init__(self, client, url, run, args, ledger, used, elapsed_offset):
        super().__init__(client, url, run, args, ledger, used, elapsed_offset)
        self.previous_attempts = Counter((r["_key"], r["requested"], r["prompt_sha256"]) for r in ledger)

    def check_reply(self, row, validate):
        def checked(obj):
            try:
                validate(obj)
            except base.HaltRun as exc:
                raise self.InvalidOutput(str(exc)) from exc

        try:
            return super().check_reply(row, checked)
        except base.HaltRun as exc:
            # Credential, model-identity and accounting errors still halt immediately.
            malformed = str(exc) in {"Invalid completion JSON", "Missing completion content",
                                     "Reply must be a JSON object"}
            truncated = row.get("finish_reason") == "length" and base.model_matches(
                self.provider, row["requested"], row.get("model"))
            if isinstance(exc, self.InvalidOutput) or malformed or truncated:
                row["validation_error"] = str(exc)
                raise self.InvalidOutput(str(exc)) from exc
            raise

    def for_item(self, key):
        def request(stage, messages, validate):
            role, model, output_cap = STAGES[stage]
            self.stage = stage
            payload = {"model": model, "messages": messages, "temperature": 0.0, "max_tokens": output_cap,
                       "response_format": {"type": "json_object"}}
            initial_calls = self.remaining[role]
            allowance = self.retries
            prompt_hash = base.digest(messages)
            identity = (key, model, prompt_hash)
            if identity in self.replay:
                return self.complete(key, role, prompt_hash, payload, validate)
            previous = self.previous_attempts[identity]
            try:
                while True:
                    self.attempt_offset = previous + initial_calls - self.remaining[role]
                    self.retries = allowance - self.attempt_offset
                    require(self.retries >= 0, f"Cumulative attempt limit reached for {stage}")
                    try:
                        return self.complete(key, role, prompt_hash, payload, validate)
                    except self.InvalidOutput as exc:
                        if previous + initial_calls - self.remaining[role] > allowance:
                            raise
                        print(f"Retrying {stage} after invalid completion ({exc})", file=sys.stderr)
            finally:
                self.retries = allowance
        return request

    def record(self, row):
        row.update(stage=self.stage, attempt=row["attempt"] + self.attempt_offset)
        super().record(row)


def pending_items(run, items, prepared, r1, ledger, marker):
    checkpoints = run / "items"
    checkpoints.mkdir(exist_ok=True)
    dests = [checkpoints / f"{i:02d}" for i in range(1, len(items) + 1)]
    require(set(checkpoints.iterdir()) <= set(dests), "Unexpected item checkpoint")
    by_key = {item[0]["_key"]: [] for item in items}
    for row in ledger:
        require(isinstance(row.get("_key"), str) and row["_key"] in by_key
                and type(row.get("valid")) is bool and "http_status" in row, "Invalid request ledger")
        by_key[row["_key"]].append(row)
    pending = []
    for item, (evidence, messages), dest in zip(items, prepared, dests, strict=True):
        key = item[0]["_key"]
        replay = ItemReplay(by_key[key])
        try:
            pred, grade = produce_item(item, evidence, messages, r1, replay)
        except MissingReply:
            require(not dest.exists() and not marker.exists(), f"Missing request provenance for {key}")
            pending.append((item, evidence, messages, dest))
        else:
            require(next(replay.rows, None) is None, "Unexpected trailing request for a completed item")
            if dest.exists():
                require(base.keyed_rows(dest / "predictions.jsonl") == {key: pred}
                        and base.keyed_rows(dest / "grades.jsonl") == {key: grade},
                        f"Checkpoint differs from metered replies for {key}")
            else:
                require(not marker.exists(), "Completed run is missing an item checkpoint")
                commit_pair(run, dest, item, pred, grade)
    return pending, dests


def commit_pair(run, dest, item, pred, grade):
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=run) as tmp:
        pair = Path(tmp) / "pair"
        pair.mkdir()
        base.write_line(pair / "predictions.jsonl", pred)
        base.write_line(pair / "grades.jsonl", grade)
        require(base.completed_keys(pair, [item]) == {item[0]["_key"]}, "Invalid item checkpoint")
        pair.rename(dest)


def execute(args, items, prepared, arms):
    run = args.run_dir
    protocol_path = run / "protocol.json"
    marker = run / "COMPLETE"
    expected = {**FIXED, "stage": "m1", "population": "dev30_pure_text", "slice_seed": 42,
                "tutor_output_cap": {s: STAGES[s][2] for s in ("M1-Diag", "M1-Teach")},
                "diag_prompts_sha256": base.digest([base.digest(p) for _, p in prepared]),
                "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "reference_results_sha256": {name: base.digest(results) for name, results in arms.items()},
                "s1_audit_sha256": AUDIT_SHA256, "gates": GATE_RULES,
                "task1_source": "R1", "retries": args.retries, "max_total_tokens": args.max_total_tokens}
    with base.locked_directory(run, args.resume) as fresh:
        if not fresh:
            require(all(not p.is_symlink() and (not p.is_file() or p.stat().st_nlink == 1)
                        for p in run.rglob("*")), "Linked files in an M1 run are unsafe for resume")
        if fresh or set(run.iterdir()) <= {protocol_path.with_suffix(".tmp")}:
            protocol = dict(expected, elapsed_seconds=0)
            base.write_json(protocol_path, protocol)
        else:
            protocol = base.read_protocol(protocol_path, expected)
        ledger = list(base.jsonl_rows(run / "requests.jsonl"))
        used = sum(base.metered_tokens(r) for r in ledger)
        require(used <= args.max_total_tokens, "Cumulative token cap exceeded")
        times = [r["elapsed_seconds"] for r in ledger]
        require(all(type(t) in (float, int) and 0 <= t < float("inf") for t in times), "Invalid ledger elapsed time")
        elapsed = max([protocol["elapsed_seconds"], *times])
        pending, dests = pending_items(run, items, prepared, arms["R1"], ledger, marker)
        if pending:
            base.load_env(base.ENV_PATH, ("OPENAI_API_KEY", "OPENAI_BASE_URL"))
            key = os. environ.get("OPENAI_API_KEY")
            require(key and key.strip(), "OPENAI_API_KEY is absent")
            url = base.completion_url(os. environ.get("OPENAI_BASE_URL") or base.CHATANYWHERE_BASE)
            start = time.monotonic()
            with base.requests.Session() as client:
                client.auth = base.BearerAuth(key)
                transport = M1Transport(client, url, run, args, ledger, used, elapsed - start)
                post = client.post

                def budgeted_post(url, *, json, **kwargs):
                    # A conservative local reservation before every HTTP attempt, including retries.
                    # The provider ledger remains authoritative for actual spend.
                    input_bytes = sum(len(m["content"].encode("utf-8")) for m in json["messages"])
                    require(transport.used + input_bytes + 128 + json["max_tokens"] <= args.max_total_tokens,
                            "Insufficient remaining token cap for this request")
                    return post(url, json=json, **kwargs)

                try:
                    with patch.object(client, "post", budgeted_post):
                        for item, evidence, messages, dest in pending:
                            call = transport.for_item(item[0]["_key"])
                            pred, grade = produce_item(item, evidence, messages, arms["R1"], call)
                            commit_pair(run, dest, item, pred, grade)
                finally:
                    protocol["elapsed_seconds"] = elapsed + time.monotonic() - start
                    base.write_json(protocol_path, protocol)
        elif elapsed > protocol["elapsed_seconds"]:
            protocol["elapsed_seconds"] = elapsed
            base.write_json(protocol_path, protocol)
        for name in ("predictions.jsonl", "grades.jsonl"):
            rivals.atomic_text(run / name, "".join((dest / name).read_text(encoding="utf-8") for dest in dests))
        result = rivals.read_arm(run, items, judge=JUDGE)
        totals = base.summarize(run, items, base.FROZEN / "dev60.tests.jsonl", protocol["elapsed_seconds"])
        counters = {stage: {"attempts": 0, "accepted": 0, "rejected_output": 0, "tokens": 0} for stage in STAGES}
        for row in base.jsonl_rows(run / "requests.jsonl"):
            counter = counters[row["stage"]]
            counter["attempts"] += 1
            counter["accepted"] += row["valid"]
            counter["rejected_output"] += "validation_error" in row
            counter["tokens"] += base.metered_tokens(row)
        totals["m1_stage_usage"] = counters
        base.write_json(run / "summary.json", totals)
        rivals.atomic_text(marker, f"Graded {len(items)} frozen pure-text items.\n")
    return result


def _local_encoder():
    import tiktoken
    cache = base.ROOT / "tokenizers"
    vocab = cache / "fb374d419588a4632f3f557e76b4b70aebbca790"
    require(hashlib.sha256(vocab.read_bytes()).hexdigest()
            == "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d", "Local tokenizer mismatch")
    with patch.dict(os. environ, TIKTOKEN_CACHE_DIR=str(cache)):
        return tiktoken.get_encoding("o200k_base")


def print_plan(items, prepared, arms, cap):
    enc = _local_encoder()

    def size(messages):
        return sum(len(enc.encode_ordinary(m["content"])) for m in messages)

    costs = {stage: [] for stage in STAGES}
    for (entry, sample, gold), (evidence, messages) in zip(items, prepared, strict=True):
        costs["M1-Diag"].append(size(messages))
        # Fixed, label-independent placeholder for unknown first-stage output.
        label = "Procedural Error"
        solved = evidence["positive_anchors"]
        proxy = {"diagnosis": label, "strategy": STRATEGIES[label], "reason": "结合练习记录定位可能卡住的小步骤。",
                 "structural_comparison": "比较两题的已知条件、所求以及需要完成的运算。",
                 "positive_anchor_qid": solved[0]["qid"] if solved else None,
                 "anchor_bridge": "从旧题熟悉的数量关系入手，看看这次哪些条件改变了。"}
        costs["M1-Teach"].append(size(teach_messages(sample, proxy, evidence)))
        # Use the pinned evaluator to measure its actual prompt templates offline.
        # R2 teaching lengths are a proxy only. Count one possible semantic call per item.
        def count_call(*, messages, **_):
            if messages[-1]["content"].startswith("TASK:diagnosis\n"):
                costs["diagnosis_judge"].append(size(messages))
                return '{"match":false}'
            costs["teaching_judge"].append(size(messages))
            return json.dumps({**dict.fromkeys((*summary.SCORES, "overall_score"), 3), "reason": "length proxy"})

        key = entry["_key"]
        cfg = base.grader.GradeConfig(JUDGE, 0.0, base.JUDGE_CAP, 1, False)
        with patch.object(base.grader, "chat_completion_with_retry", count_call):
            base.grader._judge_match_with_gpt(cfg, task="diagnosis", query="Choose the correct diagnosis label.",
                                              gold_answer=gold["diagnosis"], pred_answer=label)
            base.grader._grade_content_with_gpt(cfg, base.grader._norm_text(arms["R2"][0][key]["content"]),
                                                base.grader._norm_text(gold["content"]))
    print("dev30_pure_text: 30 items (RF=6 CG=9 PE=8 TD=7); clean28 excludes 6690, 6083.")
    print("Estimated token budget (local o200k_base, before retries, excluding chat framing):")
    for stage in ("M1-Diag", "M1-Teach"):
        lengths = costs[stage]
        print(f"  {stage}: {sum(lengths):,} input ({sum(lengths)/len(lengths):,.0f}/item); "
              f"{STAGES[stage][2]:,} max output/item" + ("; first-anchor proxy" if stage == "M1-Teach" else ""))
    teaching = sum(costs["teaching_judge"])
    semantics = sum(costs["diagnosis_judge"])
    print(f"  Teaching judge: ~{teaching:,} input (saved R2 content proxy); "
          f"diagnosis judge: 0–~{semantics:,} input (0–30 nonliteral matches).")
    inputs = sum(costs["M1-Teach"]) + sum(costs["M1-Diag"]) + teaching
    outputs = len(items) * (STAGES["M1-Diag"][2] + STAGES["M1-Teach"][2] + base.JUDGE_CAP)
    print(f"  Planned input: ~{inputs:,}–{inputs + semantics:,}; "
          f"maximum configured output: {outputs:,}–{outputs + len(items)*base.JUDGE_CAP:,}.")
    print(f"  M1 metered token cap: {cap:,}; 60 tutor + 30–60 judge calls before retries; Task 1 calls: 0.")
    print("Dry run completed. Model requests: 0")


def output_paths(args):
    # Only the new named M1 artifacts may be published under the existing runs tree.
    # A custom run directory alone also redirects its default report to the same parent.
    parent = args.output_dir or (args.run_dir.parent if args.run_dir else rivals.RUNS)
    run = (args.run_dir or parent / RUN_NAME).resolve()
    prefix = (parent / (args.report_prefix or REPORT_NAME)).resolve()
    forbidden = (base.FROZEN, base.REPO, Path("<HOME>/secsa"))
    for path in (run, prefix):
        require(not any(path.is_relative_to(root) or root.is_relative_to(path) for root in forbidden),
                "Output destination overlaps a protected source tree")
    require(not run.is_relative_to(rivals.RUNS) or run == rivals.RUNS / RUN_NAME,
            "Only the named M1 run is writable under runs")
    require(not prefix.is_relative_to(rivals.RUNS) or prefix == rivals.RUNS / REPORT_NAME,
            "Only the named M1 report is writable under runs")
    require(not prefix.is_relative_to(run) and all(run != Path(str(prefix) + ext) for ext in (".md", ".json")),
            "Keep the report separate from the run")
    if args.execute:
        for ext in (".md", ".json"):
            path = Path(str(prefix) + ext)
            require(not path.is_symlink() and (not path.exists() or
                    (args.resume and (run / "COMPLETE").is_file() and path.is_file())),
                    f"Report destination is already occupied: {path}")
    return run, prefix


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="estimate inputs and caps offline (default)")
    mode.add_argument("--execute", action="store_true", help="run M1 with metered model calls and publish the report")
    parser.add_argument("--resume", action="store_true", help="continue from validated requests and item checkpoints")
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--output-dir", type=Path, help="parent of the default M1 run and report")
    parser.add_argument("--report-prefix", type=Path, help="report basename or absolute path, without extension")
    parser.add_argument("--retries", type=int, default=8, help="extra attempts for transient HTTP or invalid replies")
    parser.add_argument("--max-total-tokens", type=int, default=600_000, help="cumulative across M1 and its judges")
    args = parser.parse_args(argv)
    require(args.retries >= 0 and args.max_total_tokens > 0, "Invalid retries or token cap")
    args.run_dir, prefix = output_paths(args)
    items = rivals.select_items()
    mismatch = rivals.load_mismatch(items)
    require(len(mismatch) == 2 and {str(e["uid"]) for e, _, _ in items if e["_key"] in mismatch}
            == {"6690", "6083"}, "Unexpected clean28 exclusions")
    arms = load_baselines(items)
    prepared = []
    for _, sample, _ in items:
        evidence = extract_symbolic_evidence(sample)
        prepared.append((evidence, diag_messages(sample, evidence)))
    if not args.execute:
        print_plan(items, prepared, arms, args.max_total_tokens)
        return 0
    args.provider, args.tutor_reasoning_effort = "chatanywhere", "low"
    args.max_tutor_calls = args.max_judge_calls = 2 * len(items) * (args.retries + 1)
    arms["M1"] = execute(args, items, prepared, arms)
    write_comparison(build_comparison(items, arms, mismatch), prefix)
    print(f"Completed M1 in {args.run_dir}\nComparison: {prefix}.md and {prefix}.json")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except base.HaltRun as exc:
        sys.exit(f"Stopped: {exc}")
