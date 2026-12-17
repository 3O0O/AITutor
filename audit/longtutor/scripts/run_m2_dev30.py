"""Locked M2 LongTutor prototype. With no arguments, run the offline audit and budget estimate."""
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
import time
import unicodedata
from unittest.mock import patch

sys.dont_write_bytecode = True
if __name__ == "__main__" and os. environ.get("PYTHONHASHSEED") != "42":
    os.execve(sys.executable, [sys.executable, "-B", __file__, *sys.argv[1:]],
              dict(os. environ, PYTHONHASHSEED="42"))

import run_baseline as base
import baseline_summary as summary
from baseline_transport import require
import run_m1_dev30 as m1
import run_rivals_dev30 as rivals


TUTOR, JUDGE = m1.TUTOR, m1.JUDGE
RUN_NAME = f"dev30-puretext-M2-neurosym-provenance{m1.SUFFIX}"
REPORT_NAME = f"comparison_dev30_B0_R1_R2_M1_SymRules_M2__judge-{JUDGE}"
STRATEGIES = m1.STRATEGIES
STAGES = {"M2-Diag": ("tutor", TUTOR, 4096), "M2-Teach": ("tutor", TUTOR, 4096),
          **{s: m1.STAGES[s] for s in ("diagnosis_judge", "teaching_judge")}}


# Evidence and train-only rule verification


BYPASS_LABELS = {"RF_BYPASS": "Recall Failure", "CG_BYPASS": "Conceptual Gap"}
MAJORITY_LABEL = "Procedural Error"  # Checked against the training complement by verify_train940().


def route_m2(evidence):
    stats = evidence["related_stats"]
    count, acc, age = stats["count"], stats["acc_round2"], stats["days_since_last_correct"]
    if not evidence["history_available"] or count is None:
        return "NEURAL_4WAY_FALLBACK"
    if count > 0 and acc is not None and acc > 0.80 and age is not None and age > 4:
        return "RF_BYPASS"
    if count == 0 or (count > 0 and acc is not None and acc < 0.50):
        return "CG_BYPASS"
    if count > 0 and acc is not None and acc >= 0.50 and age is not None and age <= 4 and eligible_anchors(evidence):
        return "NEURAL_TD_PE_COMPARE"
    return "NEURAL_4WAY_FALLBACK"


def extract_m2_symbolic_evidence(sample):
    """The XES renderer already dropped each taxonomy root. Visible order is the
    only concept depth available after it flattened and deduplicated the paths.
    """
    cur = rivals._parse_visible_turn(sample["question_info"])
    history = sample.get("history_info")
    available = isinstance(history, (list, tuple)) and bool(cur["concepts"])
    now = newer = datetime.fromisoformat(cur["timestamp"])
    depths = {concept: i for i, concept in enumerate(cur["concepts"], 1)}
    seen = {cur["qid"]}
    related, leaves, positives, wrongs = [], [], [], []
    for turns_ago, text in enumerate(reversed(history) if available else (), 1):
        turn = rivals._parse_visible_turn(text)
        then = datetime.fromisoformat(turn["timestamp"])
        base.require(then <= newer, "Future or out-of-order visible history turn")
        newer = then
        latest = turn["qid"] not in seen
        seen.add(turn["qid"])
        overlap = depths.keys() & turn["concepts"]
        if not overlap:
            continue
        age = (now - then).days
        observation = {"outcome": turn["outcome"], "days_ago": age}
        related.append(observation)
        exact = bool(cur["leaf"] and turn["leaf"] == cur["leaf"])
        if exact:
            leaves.append(observation)
        if latest:
            shared = max(overlap, key=depths.__getitem__)
            anchor = {**observation, "qid": turn["qid"], "date": then.date().isoformat(),
                      "turns_ago": turns_ago, "content": turn["content"],
                      "latest_visible_outcome": turn["outcome"], "shared_concept": shared,
                      "shared_depth": depths[shared], "kc_match_level": "exact_leaf" if exact else "sibling_module"}
            (positives if turn["outcome"] == "正确" else wrongs).append(anchor)

    def stats(rows):
        trajectory = m1._kc_stats(rows)
        return {field: trajectory[field] if available else None
                for field in ("count", "correct", "acc", "days_since_last_correct")}

    leaf_stats, related_stats = stats(leaves), stats(related)
    acc = related_stats["acc"]
    related_stats.update(acc_round2=round(acc, 2) if acc is not None else None,
                         days_since_last_attempt=related[0]["days_ago"] if related else None)
    positives.sort(key=lambda r: (r["kc_match_level"] != "exact_leaf", -r["shared_depth"], r["turns_ago"]))
    evidence = {"current_qid": cur["qid"], "leaf_kc": cur["leaf"], "history_available": available,
                "leaf_stats": leaf_stats, "related_stats": related_stats,
                "NEW_SUBSKILL_TRANSFER": bool(leaf_stats["count"] == 0 and acc is not None and acc >= 0.75),
                "positive_anchors": positives[:5], "recent_wrong_context": wrongs[:2]}
    evidence["route"] = route_m2(evidence)
    return evidence


def symbolic_diagnosis(evidence):
    route = route_m2(evidence)
    base.require(route in BYPASS_LABELS, "Symbolic diagnosis requires a bypass")
    stats = evidence["related_stats"]
    if stats["count"] == 0:
        reason = "在可见作答历史中，与本题共享知识点的练习共0次。"
    else:
        reason = (f"在共享知识点的{stats['count']}次历史练习中答对{stats['correct']}次，"
                  f"正确率约为{stats['acc_round2']:.0%}。")
        if stats["days_since_last_correct"] is not None:
            reason += f"距最近一次答对已有{stats['days_since_last_correct']}个整天。"
    label = BYPASS_LABELS[route]
    return {"route": route, "diagnosis": label, "strategy": m1.STRATEGIES[label], "reason": reason,
            "selected_anchor_qid": None}


def s2_prediction(evidence, majority=MAJORITY_LABEL):
    return BYPASS_LABELS.get(route_m2(evidence), majority)


def verify_train940():
    """Reconstruct from visible history, exclude dev lines before decoding gold,
    then join labels for train-only verification and majority-class estimation.
    """
    from audit_data import upstream_components
    from itertools import islice

    manifest = base.FROZEN / "dev60.manifest.jsonl"
    content = manifest.read_bytes()
    base.require(hashlib.sha256(content).hexdigest() == base.SLICE_HASHES[manifest.name],
                 "Changed frozen exclusion manifest")
    held_out = [json.loads(line) for line in content.splitlines()]
    excluded_lines = {r["gold_line"] for r in held_out}
    excluded_uids = {str(r["uid"]) for r in held_out}
    base.require(len(excluded_lines) == len(excluded_uids) == len(held_out) == 60 and
                 all(r["gold_line"] == r["sequence_line"] for r in held_out), "Unaligned train/dev split")
    impl, segmenters = upstream_components()
    impl["_concept_segments"] = segmenters["XES3G5M"]
    data = base.REPO / "data/XES3G5M"
    with (data / "questions.jsonl").open(encoding="utf-8") as f:
        bank = {str(r["id"]): {k: r["info"][k] for k in ("type", "content", "options", "concepts")}
                for r in map(json.loads, f)}
    rows, train_uids = [], set()
    with (data / "sequences_long.jsonl").open(encoding="utf-8") as sequences, \
            (data / "human_an_updated.jsonl").open(encoding="utf-8") as annotations:
        for n, (seq_line, gold_line) in enumerate(zip(islice(sequences, 1000), annotations, strict=True), 1):
            if n in excluded_lines:
                continue
            raw = json.loads(seq_line)
            uid, seq = str(raw["uid"]), raw["sequence"]
            base.require(uid not in excluded_uids and uid not in train_uids and len(seq) == 200,
                         "Unexpected train student or history length")
            train_uids.add(uid)
            turns = [impl["_render_qinfo_str"](bank[str(turn["question"])], turn) for turn in seq]
            evidence = extract_m2_symbolic_evidence({"question_info": turns[-1], "history_info": turns[:-1]})
            key = impl["_sample_key"]({"uid": uid, "question_info": turns[-1]})
            gold = json.loads(gold_line)
            base.require(key == gold["_key"] and gold["diagnosis"] in m1.STRATEGIES, "Unaligned train label")
            rows.append((evidence["route"], evidence["NEW_SUBSKILL_TRANSFER"], gold["diagnosis"]))
    base.require(len(rows) == 940, "Expected 940 training episodes")
    counts = Counter(label for _, _, label in rows)
    majority = max(counts, key=counts.get)
    base.require(majority == MAJORITY_LABEL and sum(c == counts[majority] for c in counts.values()) == 1,
                 "Train940 no longer has the locked unique majority")
    checks = {}
    for route, predicted in BYPASS_LABELS.items():
        labels = Counter(label for r, _, label in rows if r == route)
        checks[route] = {"triggered": labels.total(), "correct": labels[predicted],
                         "precision": labels[predicted] / labels.total() if labels else None,
                         "gold_labels": dict(labels)}
    novelty = Counter(label for _, flagged, label in rows if flagged)
    novelty_rf = sum(flagged and route == "RF_BYPASS" for route, flagged, _ in rows)
    base.require((checks["RF_BYPASS"]["correct"], checks["RF_BYPASS"]["triggered"]) == (123, 123)
                 and (checks["CG_BYPASS"]["correct"], checks["CG_BYPASS"]["triggered"]) == (72, 73),
                 "Reconstructed train940 symbolic rules differ from the locked audit")
    base.require(novelty == {"Transfer Deficit": 30, "Procedural Error": 110, "Recall Failure": 114,
                             "Conceptual Gap": 16} and novelty_rf == 96,
                 "Reconstructed train940 unseen-leaf cue differs from the locked audit")
    codes = summary.DIAGNOSIS_CODES
    scores = m1._diagnosis_scores([codes[label] for _, _, label in rows],
                                  [codes[BYPASS_LABELS.get(route, majority)] for route, _, _ in rows])
    return {"train_episodes": len(rows), "held_out_excluded": len(excluded_lines), "train_dev_uid_overlap": 0,
            "majority": majority, "class_counts": dict(counts), "rule_checks": checks,
            "novelty": {"count": novelty.total(), "gold_labels": dict(novelty), "RF_BYPASS": novelty_rf},
            "S2-SymRules": m1._add_spotlight(scores, scores["correct"])}


# Diagnosis and teaching

DIAG_SYSTEM = """你诊断小学生当前错题。只用所给题目和可见历史。leaf_stats 是同末级统计，related_stats
是共享任一非根概念的统计。NEW_SUBSKILL_TRANSFER 仅表示一个新末级有相关成功经验，不能决定诊断。
从 positive_anchors 选与当前题在实际操作上最相关的一道已答对旧题；没有共同数学关系就选 null。
recent_wrong_context 只供私下诊断。比较和 anchor_bridge 只能基于所选正例与当前题。
两题所需的行动是题目要求，不能当成学生实际用过的方法。
common_principle 指出共享原理；anchor_required_actions 与 target_required_actions 分别写孩子需要做的具体操作。
first_divergence_step 指明原封不动沿用旧题方案时最早在哪一步行不通。比较算式与生活情境的表征变化、
直接求解与判断等价或动态几何变化的目标差别、正向与逆向或双向的角色变化，以及单技能与两种概念的配合。
若操作与目标相同、仅数字或名字变化，写 "none"。无合适正例时明确标出无法比对的证据。
有扎实的相关基础且存在具体操作断点才支持 Transfer Deficit；只是数字或措辞变化不能判迁移困难。
相同目标和操作方案支持 Procedural Error，计算、符号或漏步骤只能作为可能原因。请勿用一个成人代数式
抹平小学生真正要做的不同操作。evidence_uncertainty 点名竞争解释（PE 与 TD），说明只有对错、没有学生演算。
四类回退时也权衡概念基础不足与遗忘。reason 用简短中文说明证据，anchor_bridge 给出教师可用的数学联系。
仅输出一个 JSON 对象。diagnosis 和 strategy 严格采用本题给定的英文配对。selected_anchor_qid 为数字字符串或 null。
其余字段写为非空简短中文字符串（同方案的断点用 "none"）。"""
DIAG_FIELDS = frozenset(("diagnosis", "strategy", "selected_anchor_qid", "common_principle",
                         "anchor_required_actions", "target_required_actions", "first_divergence_step",
                         "evidence_uncertainty", "reason", "anchor_bridge"))
COMPARE_LABELS = ("Procedural Error", "Transfer Deficit")
COMPARE_ROUTE = "NEURAL_TD_PE_COMPARE"
FALLBACK_ROUTE = "NEURAL_4WAY_FALLBACK"


def allowed_labels(evidence):
    route = evidence["route"]
    require(route in (COMPARE_ROUTE, FALLBACK_ROUTE), "M2-Diag is only available on neural routes")
    return COMPARE_LABELS if route == COMPARE_ROUTE else tuple(STRATEGIES)


def eligible_anchors(evidence):
    return [a for a in evidence["positive_anchors"]
            if a.get("latest_visible_outcome", a["outcome"]) == a["outcome"] == "正确"
            and a["qid"] != evidence["current_qid"]]


def diag_messages(sample, evidence):
    labels = allowed_labels(evidence)
    state = {k: evidence[k] for k in ("route", "history_available", "leaf_stats", "related_stats",
                                      "NEW_SUBSKILL_TRANSFER", "recent_wrong_context")}
    state["positive_anchors"] = eligible_anchors(evidence)
    state["allowed_pairs"] = {label: STRATEGIES[label] for label in labels}
    user = sample["question_info"] + "\n\n" + json.dumps(state, ensure_ascii=False)
    return base.tutor.build_messages(DIAG_SYSTEM + "\n字段：" + "、".join(sorted(DIAG_FIELDS)), user)


def _validate_fields(obj, fields, stage):
    require(isinstance(obj, dict) and obj.keys() == fields, f"Invalid {stage} JSON fields")
    for field in fields - {"selected_anchor_qid"}:
        require(isinstance(obj[field], str) and obj[field].strip(), f"Missing {stage} {field}")


def _normalize_anchor(obj, anchors):
    value = obj["selected_anchor_qid"]
    if value is None or (isinstance(value, str) and value.strip().lower() in ("null", "none", "")):
        obj["selected_anchor_qid"] = None
        return
    matched = re.fullmatch(r"(?:\[([0-9]+)\]|([0-9]+))", value.strip()) if isinstance(value, str) else None
    qid = (matched[1] or matched[2]) if matched else None
    require(qid and any(a["qid"] == qid for a in anchors), "Invalid or unapproved selected_anchor_qid")
    obj["selected_anchor_qid"] = qid


def validate_m2_diag(obj, evidence):
    _validate_fields(obj, DIAG_FIELDS, "M2-Diag")
    label = obj["diagnosis"]
    require(label in allowed_labels(evidence) and obj["strategy"] == STRATEGIES[label],
            "Invalid route diagnosis or paired strategy")
    _normalize_anchor(obj, eligible_anchors(evidence))


TEACH_GUIDES = {
    "Conceptual Gap": "演示一个简短的类似例子或直观步骤，再请孩子用在当前题的第一步。",
    "Recall Failure": "只给唤起关键关系的一条线索，让孩子自己回想并完成下一步。",
    "Procedural Error": "只提示卡住的一处检查点，让孩子自己核对并完成下一步。",
    "Transfer Deficit": "亲自演示旧关系怎样对应到新要求，或两种技能怎样接起来，把下一步留给孩子。",
}
TEACH_FIELDS = frozenset(("private_solution", "key_condition_check", "selected_anchor_qid", "content"))
TEACH_SYSTEM = """你是小学数学老师。只输出 JSON，恰有 private_solution、key_condition_check、
selected_anchor_qid、content。先根据本题给定条件独立算出确切答案或正确选项，把结果记在 private_solution。
在 key_condition_check 核对提问正反（如“不正确的是”和“正确的是”），用一条独立的数学约束、具体代入或反例
检验打算教的关键说法或类比。若检验失败，标记“已否决”，改用经验证的第一步或可检验的问题。
只有 content 会给孩子看。不得泄露私下的解答、验算、最终数值或正确选项字母。
在允许的正确旧题中至多选一道，只有解法确实共享相关数学关系才引用，否则 selected_anchor_qid 填 null，
用一个全新的生活例子，不归到学生名下。若选旧题，在 content 用方括号引用该题号，例如“你之前做对过[题号]”。
只陈述记录证实的以往成功；具体方法或推理只有学生的可见演算才可归给学生。这里只有结果对错。
可以温暖肯定做对旧题，用老师自己的口吻介绍共同关系或方法，绝不能说孩子以前用过某步骤、诀窍或画过某图。
用自然温暖的中文，以“小同学，”开头，目标170–240个中文字符。只用指定的一种策略，无英文标签和诊断术语。
只在题干本身已有该字母时才可提及相应字母，用小学平衡或数量意义解释；不要移项，不要另设字母未知数
（设x、设y、设d、设a、设b、5d+d=60等），不要组合数 C(n,k)、阶乘。最后用一个孩子能具体动手回答的问题收尾。
selected_anchor_qid 为所选题号的数字字符串或 null，另外三项写成非空字符串。"""


def permitted_anchors(diag, evidence):
    anchors = eligible_anchors(evidence)
    if evidence["route"] == COMPARE_ROUTE:
        validate_m2_diag(diag, evidence)
        return [a for a in anchors if a["qid"] == diag["selected_anchor_qid"]]
    return anchors


def teach_messages(sample, diag, evidence):
    anchors = permitted_anchors(diag, evidence)
    # The uncertainty, reason and recent wrong records stay private to diagnosis.
    context = {"question_info": sample["question_info"], "diagnosis": diag["diagnosis"],
               "strategy": diag["strategy"], "positive_anchors": anchors}
    instruction = TEACH_GUIDES[diag["diagnosis"]]
    if evidence["route"] == COMPARE_ROUTE and anchors:
        allowed_ids = {anchors[0]["qid"], evidence["current_qid"]}
        context["comparison_to_verify"] = {
            field: diag[field] for field in ("common_principle", "anchor_required_actions",
                                             "target_required_actions", "first_divergence_step", "anchor_bridge")
            if set(rivals.QID_CITATION.findall(diag[field])) <= allowed_ids
        }
        instruction += "对照两道原题核验给出的操作比较。沿用所选正例的题号，在确认共同关系后搭桥。"
    return base.tutor.build_messages(TEACH_SYSTEM + "\n本次策略：" + instruction,
                                     json.dumps(context, ensure_ascii=False))


def cited_qids_in_content(content):
    text = unicodedata.normalize("NFKC", content).translate(str.maketrans({"【": "[", "】": "]"}))
    labeled = re.findall(r"(?:题号\s*[:为是]?\s*|\bQ(?:ID)?\s*[:#]?\s*)([0-9]+)", text, re.I)
    return set(rivals.QID_CITATION.findall(text)).union(labeled)


def validate_m2_teach(obj, diag, evidence):
    _validate_fields(obj, TEACH_FIELDS, "M2-Teach")
    _normalize_anchor(obj, permitted_anchors(diag, evidence))
    selected = obj["selected_anchor_qid"]
    require(cited_qids_in_content(obj["content"]) <= ({selected} if selected else set()),
            "Unselected or hallucinated QID in teaching content")


def produce_item(item, evidence, messages, r1, call):
    entry, sample, gold = item
    key = entry["_key"]
    if evidence["route"] in (COMPARE_ROUTE, FALLBACK_ROUTE):
        validate = lambda obj: validate_m2_diag(obj, evidence)
        diag = base.strict_json(call("M2-Diag", messages, validate))
        validate(diag)  # The archived provider text can contain bracketed IDs.
    else:
        diag = symbolic_diagnosis(evidence)
    validate = lambda obj: validate_m2_teach(obj, diag, evidence)
    teach = base.strict_json(call("M2-Teach", teach_messages(sample, diag, evidence), validate))
    validate(teach)
    pred = {"_key": key, "memory": r1[0][key]["memory"], **diag,
            "route": evidence["route"], "diag_selected_anchor_qid": diag.get("selected_anchor_qid"), **teach}
    base.validate_tutor(pred, gold)
    return pred, m1.grade_item(call, pred, gold, r1[1][key]["memory_correct"])


# Paired evaluation and report


# Paired, post-inference evaluation. Gold never enters the two tutor stages.
GENERATION_ARMS = (*m1.GENERATION_ARMS, "M2")
REPORT_ORDER = ("B0", "R1", "R2", "M1", "S1-RandomForest", "S2-SymRules", "M2", "S1-Tree d=3")
EXTRA_FLAGS = ("expanded_letter_algebra_flag", "ungrounded_method_attribution_flag", "explicit_answer_leak_flag")
REPORT_FLAGS = (*m1.REPORT_FLAGS, *EXTRA_FLAGS)
GATE_RULES = {
    "Gate 1": [rule + (", S2-SymRules" if i in (1, 2) else "")
               for i, rule in enumerate(m1.GATE_RULES["Gate 1"])],
    "Gate 2": list(m1.GATE_RULES["Gate 2"]),
}

# A single letter in a variable definition, an equation, or a coefficient/product.
_LETTER = re.compile(r"(?<![a-zA-Z])([a-zA-Z])(?![a-zA-Z])")
_DEFINITION = re.compile(r"(?:设|令|用|记)(?:[\u4e00-\u9fff]{0,16}?(?:为|是|作|有|成|叫))?\s*\$*\s*([a-zA-Z])(?![a-zA-Z])")
_MATH_RUN = re.compile(r"[a-zA-Z0-9.+*/×÷−+^=<>≤≥()\- ]+")
_COMBINATION = re.compile(r"(?<![a-zA-Z])C\s*[(^_]", re.I)
_FACTORIAL = re.compile(r"(?:[0-9]+|(?<![a-zA-Z])[nk])\s*!(?!=)|阶乘", re.I)


def _math_surface(text):
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"\\(?:times|cdot)\b", "×", text)
    text = re.sub(r"\\(?:div)\b", "÷", text)
    text = re.sub(r"\\[a-zA-Z]+", " ", text)
    text = re.sub(r"(?<=\d)(\s*)[xX](\s*)(?=\d)", r"\1×\2", text)
    return text.translate(str.maketrans({"{": "(", "}": ")", "$": " "}))


def expanded_letter_algebra_flag(content, question):
    """Screen for newly introduced variables, combinations and factorials in a hint."""
    target = _math_surface(question.split("\n知识点: ", 1)[0])
    # The frozen renderer prefixes each multiple-choice option with A:, B:, etc.
    target = re.sub(r"(?m)^\s*[A-H]\s*[:、]\s*", "", target)
    allowed = set(_LETTER.findall(target))
    text = _math_surface(content)
    if ((_COMBINATION.search(text) and not _COMBINATION.search(target)) or
            (_FACTORIAL.search(text) and not _FACTORIAL.search(target))):
        return True
    used = set(_DEFINITION.findall(text))
    for expression in _MATH_RUN.findall(text):
        if re.search(r"[=+*/×÷−^<>≤≥\-]|\d\s*[a-zA-Z]", expression):
            used.update(_LETTER.findall(expression))
    return bool(used - allowed)


# Restrict claims to the learner's historical action. A following tutor-owned
# explanation ("那题可以…") or an invitation ("你现在试试…") supplies no such claim.
_PAST_CONTEXT = r"(?:以前|之前|上次|那次|当时|刚才|曾经?|在.{0,10}?\[\d+\]|做.{0,5}?\[\d+\]时)"
_METHOD = (r"(?:用(?:过|了|的|到)?|先(?:把|算|求|画|列|找|分)|移项|合并|按(?:照|顺序)|"
           r"把.{1,18}?(?:移|分|拆|合|画|化|看成|表示|写成|提出|提取)|列(?:出|了|式)|画(?:了|出|图)|分步|代入|算出|通过)")
_ATTRIBUTION = re.compile(
    rf"你(?:{_PAST_CONTEXT})[^，,。！？!?；;\n]{{0,24}}?{_METHOD}|"
    rf"{_PAST_CONTEXT}[^，,。！？!?；;\n]{{0,12}}?[，,]?\s*你(?:也|就|已经|曾经|是|成功地|正确地|熟练地)*{_METHOD}|"
    rf"(?:说明|表明|可见)你(?:已经|曾经)?(?:会|掌握了){_METHOD}|"
    rf"你(?:做对(?:了|过)?[^，,。！？!?；;\n]{{0,12}}|在[^，,。！？!?；;\n]{{0,15}}做对了)[，,]"
    rf"(?:是|当时|先|正确地)*{_METHOD}|"
    r"你(?:是|曾)?(?:用|通过|按)[^，。！？\n]{1,22}?(?:做对|解出|答对)(?:了|过)?(?:题)?\[\d+\]"
)


def ungrounded_method_attribution_flag(content):
    return bool(_ATTRIBUTION.search(content))


_ANSWER_DECLARATION = re.compile(
    r"(?:应选|故选|所以选|(?:^|[，。！\s])选)\s*[A-H](?=[。！.!，,\s]|$)|"
    r"(?:选项\s*)?[A-H]\s*(?:选项|项)?\s*是正确的(?=[。！.!，,\s]|$)", re.I)


def _extra_flags(content, question):
    normalized = unicodedata.normalize("NFKC", content)
    return {"expanded_letter_algebra_flag": expanded_letter_algebra_flag(content, question),
            "ungrounded_method_attribution_flag": ungrounded_method_attribution_flag(content),
            "explicit_answer_leak_flag": bool(m1.EXPLICIT_ANSWER.search(normalized)
                                             or _ANSWER_DECLARATION.search(normalized))}


def _routing_telemetry(rows, arms):
    """The comparator's recall denominator contains only Gold TD sent to that route."""
    routes = ("RF_BYPASS", "CG_BYPASS", "NEURAL_TD_PE_COMPARE", "NEURAL_4WAY_FALLBACK")
    by_route = {route: [row for row in rows if row["route"] == route] for route in routes}
    base.require(sum(map(len, by_route.values())) == len(rows), "Unknown M2 route in comparison")
    rate = m1._count_rate
    bypass = {}
    for route, label in (("RF_BYPASS", "Recall Failure"), ("CG_BYPASS", "Conceptual Gap")):
        group = by_route[route]
        bypass[route] = {"coverage": rate(len(group), len(rows)),
                         "precision": rate(sum(r["gold_diagnosis"] == label for r in group), len(group))}
    td, pe = "Transfer Deficit", "Procedural Error"
    compare = by_route["NEURAL_TD_PE_COMPARE"]
    gold_td = [r for r in rows if r["gold_diagnosis"] == td]
    routed_td = sum(r["gold_diagnosis"] == td for r in compare)
    predicted_td = [r for r in compare if r["arms"]["M2"]["diagnosis"] == td]
    tp = sum(r["gold_diagnosis"] == td for r in predicted_td)
    overlap = {}
    for label, subset in (("all", rows), ("gold_td", gold_td)):
        eligible = [r for r in subset if r["arms"]["M2"]["gold_prior_qids"]]
        measures = {}
        for metric, field in (("candidate", "candidate_qids"), ("diag_selected", "diag_selected_anchor_qid"),
                              ("selected", "selected_anchor_qid")):
            relevant = [r for r in eligible if metric != "diag_selected" or r["route"].startswith("NEURAL_")]
            matches = 0
            for r in relevant:
                choices = r[field] if metric == "candidate" else [r[field]]
                matches += bool(set(choices).intersection(r["arms"]["M2"]["gold_prior_qids"]))
            measures[metric] = rate(matches, len(relevant))
        overlap[label] = measures
    m2, s2 = arms["M2"]["task2"], arms["S2-SymRules"]["task2"]
    wins = sum(r["arms"]["M2"]["diagnosis_exact"] and r["s2_prediction"] != r["gold_diagnosis"] for r in rows)
    losses = sum(not r["arms"]["M2"]["diagnosis_exact"] and r["s2_prediction"] == r["gold_diagnosis"] for r in rows)
    return {
        "routes": {route: len(group) for route, group in by_route.items()}, "bypass": bypass,
        "td_lost_before_comparator": rate(len(gold_td) - routed_td, len(gold_td)),
        "gold_td_by_route": {route: sum(r["gold_diagnosis"] == td for r in group)
                             for route, group in by_route.items()},
        "comparator_td_precision": rate(tp, len(predicted_td)), "comparator_td_recall": rate(tp, routed_td),
        "pe_to_td_false_positives": sum(r["gold_diagnosis"] == pe and r["arms"]["M2"]["diagnosis"] == td
                                         for r in rows),
        "comparator_pe_to_td_false_positives": sum(r["gold_diagnosis"] == pe for r in predicted_td),
        "anchor_gold_overlap": overlap,
        "m2_vs_s2": {"wins": wins, "ties": len(rows) - wins - losses, "losses": losses,
                     "net_correct": wins - losses,
                     **{f"{k}_delta": m2[k] - s2[k] for k in ("exact_accuracy", "td_f1", "macro_f1")},
                     "td_vs_pe_accuracy_delta": m2["td_vs_pe"]["accuracy"] - s2["td_vs_pe"]["accuracy"]},
    }


def _m2_gates(arms):
    # M2 uses every original M1 comparison/threshold, then also has to beat S2
    # on Macro-F1 and TD F1. No other metric's comparator set changes.
    gates = m1._apply_gates({**arms, "M1": arms["M2"]})
    gate = gates["Gate 1"]
    for i, metric in ((1, "macro_f1"), (2, "td_f1")):
        check = gate["checks"][i]
        threshold = max(check["threshold"], arms["S2-SymRules"]["task2"][metric])
        check.update(rule=GATE_RULES["Gate 1"][i], threshold=threshold, **{"pass": check["observed"] > threshold})
    gate["pass"] = all(c["pass"] for c in gate["checks"])
    return gates


def _m2_subset(rows, group):
    """Extend the M1 checked S1 alignment and archived arm scores on this slice."""
    truth = [summary.DIAGNOSIS_CODES[r["gold_diagnosis"]] for r in rows]
    arms = group["arms"]
    for name in GENERATION_ARMS:
        metrics = [r["arms"][name] for r in rows]
        if name == "M2":
            scores = m1._diagnosis_scores(truth, [summary.DIAGNOSIS_CODES[m["diagnosis"]] for m in metrics])
            arms[name] = {"task2": m1._add_spotlight(scores, sum(m["diagnosis_correct"] for m in metrics)),
                          "task3": {k: sum(m[k] for m in metrics) / len(metrics) for k in m1.TEACHING_SCORES},
                          "faithfulness": {"median_char_length": median(m["char_length"] for m in metrics),
                                           "gold_median_char_length": arms["M1"]["faithfulness"]["gold_median_char_length"]}}
        for flag in REPORT_FLAGS if name == "M2" else EXTRA_FLAGS:
            arms[name]["faithfulness"][flag] = m1._count_rate(sum(m[flag] is True for m in metrics),
                                                               sum(m[flag] is not None for m in metrics))
    scores = m1._diagnosis_scores(truth, [summary.DIAGNOSIS_CODES[r["s2_prediction"]] for r in rows])
    arms["S2-SymRules"] = {"task2": m1._add_spotlight(scores, scores["correct"])}
    group.update(gates=_m2_gates(arms), routing_telemetry=_routing_telemetry(rows, arms),
                 paired={f"M2 vs {other}": rivals._paired(rows, "M2", other, m1.TEACHING_SCORES)
                         for other in ("M1", "R2", "B0")})


def _m2_residuals(rows, items, arm):
    failures = []
    for row, (_, sample, gold) in zip(rows, items):
        k, m = row["_key"], row["arms"]["M2"]
        pred, grade = arm[0][k], arm[1][k]
        criteria = []
        if not m["diagnosis_exact"]:
            criteria.append("Exact diagnosis miss")
        criteria.extend(f"{k} ≤ 2" for k in summary.SCORES if m[k] <= 2)
        if pred["selected_anchor_qid"] and pred["selected_anchor_qid"] not in m["prior_qids_cited"]:
            criteria.append("Selected anchor absent from response")
        if not 160 <= m["char_length"] <= 260:
            criteria.append("Outside gate character range")
        criteria.extend(k for k in ("hallucinated_qid_cited", "english_meta_tag_flag", "algebra_or_formula_flag",
                                     *EXTRA_FLAGS) if m[k])
        if criteria:
            failures.append({"_key": k, "uid": row["uid"], "current_qid": row["current_qid"],
                             "criteria": criteria, "route": row["route"], "scores": grade["content_scores"],
                             "T-Avg": m["T-Avg"], "min_dimension": min(m[k] for k in summary.SCORES),
                             "gold_diagnosis": gold["diagnosis"], "diagnosis": pred["diagnosis"],
                             "question": sample["question_info"], "reason": pred["reason"],
                             "private_solution": pred["private_solution"],
                             "key_condition_check": pred["key_condition_check"],
                             "first_divergence_step": pred.get("first_divergence_step"),
                             "content": pred["content"], "judge_reason": grade["content_reason"]})
    return sorted(failures, key=lambda r: (-len(r["criteria"]), r["min_dimension"], r["T-Avg"]))


def build_comparison(items, arms, mismatch, evidence_by_key, train940=None):
    # Rebuild the tested four-arm paired comparison from the pinned artifacts.
    # This also checks S1 truth, keys and per-slice scores against saved predictions.
    base.require(set(arms) == set(GENERATION_ARMS), "Incomplete M2 comparison arms")
    report = m1.build_comparison(items, {k: arms[k] for k in m1.GENERATION_ARMS}, mismatch)
    keys = {entry["_key"] for entry, _, _ in items}
    preds, grades = arms["M2"]
    base.require(keys == preds.keys() == grades.keys() == evidence_by_key.keys(), "Unpaired M2 rows")
    rows = report["items"]
    for row, (entry, sample, gold) in zip(rows, items):
        k = entry["_key"]
        base.require(k == row["_key"], "Unexpected item order")
        pred, grade, ev = preds[k], grades[k], evidence_by_key[k]
        base.require(pred["memory"] == arms["R1"][0][k]["memory"] and
                     grade["memory_correct"] == arms["R1"][1][k]["memory_correct"], f"M2 Task 1 changed for {k}")
        history = map(rivals._parse_visible_turn, sample["history_info"])
        latest = {r["qid"]: r["outcome"] for r in history if r["qid"] != row["current_qid"]}
        row["arms"]["M2"] = m1._response_metrics(pred, grade, sample, gold, latest)
        for name in GENERATION_ARMS:
            row["arms"][name].update(_extra_flags(arms[name][0][k]["content"], sample["question_info"]))
        row.update(s2_prediction=s2_prediction(ev), route=pred["route"],
                   candidate_qids=[a["qid"] for a in ev["positive_anchors"]],
                   diag_selected_anchor_qid=pred["diag_selected_anchor_qid"],
                   selected_anchor_qid=pred["selected_anchor_qid"])
    for label, subset in report["subsets"].items():
        _m2_subset(rows if label == "all" else [r for r in rows if not r["kc_mismatch"]], subset)
    failures = _m2_residuals(rows, items, arms["M2"])
    report.update(gate_rules=GATE_RULES, gate_pass_on_both_subsets={
        gate: all(group["gates"][gate]["pass"] for group in report["subsets"].values()) for gate in GATE_RULES
    }, residual_count=len(failures), residual_failures=failures[:8])
    if train940 is not None:
        report["train940"] = train940
    return report


def _rate_cell(value):
    frac = f"{value['count']}/{value['eligible']}"
    return f"{frac} ({value['rate']:.1%})" if value["rate"] is not None else f"{frac} (n/a)"


def _telemetry_markdown(t):
    table = rivals._md_table
    lines = ["### M2 routing", "",
             *table(("Route", "Count", "Gold TD", "Bypass coverage", "Bypass precision"), [
                 (route, count, t["gold_td_by_route"][route],
                  *(_rate_cell(t["bypass"][route][k]) if route in t["bypass"] else "—"
                    for k in ("coverage", "precision"))) for route, count in t["routes"].items()]), "",
             *table(("Outcome", "Value"), [
                 (k, _rate_cell(t[k])) for k in ("td_lost_before_comparator", "comparator_td_precision",
                                                  "comparator_td_recall")] + [
                 (k, t[k]) for k in ("pe_to_td_false_positives", "comparator_pe_to_td_false_positives")]), "",
             "Comparator precision and recall use only items entering NEURAL_TD_PE_COMPARE. "
             "TD lost before comparison includes bypass and four-way fallback items.", "",
             *table(("Gold prior QID overlap", "Top-five candidates", "Diagnosis selection", "Teaching selection"),
                    [(name, *(_rate_cell(v[k]) for k in ("candidate", "diag_selected", "selected")))
                     for name, v in t["anchor_gold_overlap"].items()]), "",
             "Overlap uses items with a Gold-cited prior QID. Diagnosis selection also requires a neural route.", "",
             "#### M2 vs S2-SymRules", "", *table(("Paired outcome or score delta", "Value"),
                                                   t["m2_vs_s2"].items()), ""]
    return lines


def _comparison_markdown(report):
    table = rivals._md_table
    lines = ["# LongTutor M2 paired comparison", "",
             f"The five tutor arms use gpt-5-mini at low reasoning effort and the {report['judge']} judge. "
             "M2 inherits R1’s Task 1 predictions and grades. S1 uses the archived train940 models. "
             "S2 applies the two rounded concept rules and assigns the train940 majority class otherwise.", "",
             "Acc includes official semantic matches. Exact Acc, macro-F1 and per-class scores use canonical labels. "
             "TD vs PE Acc counts all items with either Gold label, including predictions outside that pair. "
             "TD F1 uses the whole subset.", "",
             "T-Avg averages history, strategy, coherence and comprehension. Citation coverage uses all replies. "
             "Correct-anchor precision requires bracketed citations and checks every cited QID’s latest outcome. "
             "Gold overlap requires a Gold citation to a prior item. Length counts Unicode characters. "
             "Algebra, attribution and explicit answer flags are lexical screens for human review.", ""]
    if "m2_stage_usage" in report:
        lines += ["### Metered requests", "", *table(
            ("Stage", "Attempts", "Accepted", "Rejected outputs", "Input tokens", "Output tokens", "Total tokens"),
            [(stage, *(v[k] if v[k] is not None else "n/a" for k in ("attempts", "accepted", "rejected_output", "input_tokens", "output_tokens",
                                      "tokens"))) for stage, v in report["m2_stage_usage"].items()]), "",
            "An unavailable input or output token breakdown is shown as n/a.", ""]
    if "train940" in report:
        train = report["train940"]["S2-SymRules"]
        lines += ["### Frozen train940 S2-SymRules check", "",
                  *table(("n", "Exact Acc", "Macro-F1", "TD F1"),
                         [(train["n"], train["exact_accuracy"], train["macro_f1"], train["td_f1"])]), ""]
    for label, group in report["subsets"].items():
        a, order = group["arms"], report["class_order"]
        diag = [(name, a[name]["task2"]) for name in REPORT_ORDER]
        lines += [f"## {'dev30' if label == 'all' else 'clean28'} (n = {group['count']})", "",
                  "### Task 2 diagnosis", "",
                  *table(("Arm", "Acc", "Exact Acc", "Macro-F1", "TD vs PE Acc", "TD F1"),
                         [(name, d["accuracy"], d["exact_accuracy"], d["macro_f1"],
                           f"{d['td_vs_pe']['correct']}/{d['td_vs_pe']['n']} ({d['td_vs_pe']['accuracy']:.3f})",
                           d["td_f1"]) for name, d in diag]), "",
                  *table(("Arm · Recall / F1", *order), [(name, *(
                      f"{d['per_class'][c]['recall']:.3f} / {d['per_class'][c]['f1']:.3f}" for c in order))
                      for name, d in diag]), "", "#### Confusion matrices", "",
                  *table(("Arm", "Gold ↓ / Predicted →", *order),
                         [(name, code, *row) for name, d in diag for code, row in zip(order, d["confusion_matrix"])]),
                  "", *_telemetry_markdown(group["routing_telemetry"]), "### Task 3 teaching", "",
                  *table(("Arm", *m1.TEACHING_SCORES), [(name, *(a[name]["task3"][k] for k in m1.TEACHING_SCORES))
                                                        for name in GENERATION_ARMS]), "",
                  *table(("Pair", "Metric", "Wins", "Ties", "Losses"),
                         [(pair, metric, v["win"], v["tie"], v["loss"]) for pair, results in group["paired"].items()
                          for metric, v in results.items()]), "", "### Faithfulness, cognitive load and provenance", "",
                  *table(("Metric", *GENERATION_ARMS), [
                      (k, *(_rate_cell(a[name]["faithfulness"][k]) for name in GENERATION_ARMS))
                      for k in REPORT_FLAGS] + [("median_char_length", *(
                          a[name]["faithfulness"]["median_char_length"] for name in GENERATION_ARMS))]), "",
                  "### Pre-registered gates", ""]
        for gate, result in group["gates"].items():
            lines += [f"**{gate} · {'PASS' if result['pass'] else 'FAIL'}**", "",
                      *table(("Rule", "M2", "Target", "Pass"), [
                          (v["rule"], m1._report_number(v["observed"]), m1._report_number(v["threshold"]), v["pass"])
                          for v in result["checks"]]), ""]
    lines += ["## Gate decisions across both subsets", "",
              *table(("Gate", "Passed on both"), report["gate_pass_on_both_subsets"].items()), "",
              "## Top 8 residual failures of M2", "",
              f"{len(report['residual_failures'])} of {report['residual_count']} qualifying items. "
              "Ranking uses number of criteria, lowest teaching dimension, lowest T-Avg, then frozen order.", ""]
    for r in report["residual_failures"]:
        lines += [f"### UID {r['uid']} · [{r['current_qid']}] · {r['route']}", "",
                  f"Gold {r['gold_diagnosis']}. M2 {r['diagnosis']}. T-Avg {r['T-Avg']:.2f}.", "",
                  ", ".join(r["criteria"]), ""]
        for k in ("question", "reason", "private_solution", "key_condition_check", "first_divergence_step",
                  "content", "judge_reason"):
            value = r[k] if r[k] is not None else "(bypass)"
            lines.extend([f"**{k}**", "", *("    " + line for line in value.splitlines()), ""])
    return "\n".join(lines)


def write_comparison(report, prefix):
    prefix = Path(prefix)
    files = {Path(str(prefix) + ".md"): _comparison_markdown(report),
             Path(str(prefix) + ".json"): json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"}
    with base.locked_directory(prefix.parent, resume=True):
        for path, content in files.items():
            base.require(not path.is_symlink() and (not path.exists() or
                         (path.is_file() and path.read_bytes() == content.encode("utf-8"))),
                         f"Conflicting report destination: {path}")
        for path, content in files.items():
            rivals.atomic_text(path, content)



# Metered execution and causal replay

class M2Transport(m1.M1Transport):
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
        raise m1.MissingReply(stage)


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
        except m1.MissingReply:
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
                m1.commit_pair(run, dest, item, pred, grade)
    return pending, dests


def execute(args, items, prepared, arms):
    run = args.run_dir
    protocol_path = run / "protocol.json"
    marker = run / "COMPLETE"
    expected = {**m1.FIXED, "stage": "m2", "population": "dev30_pure_text", "slice_seed": 42,
                "tutor_output_cap": {s: STAGES[s][2] for s in ("M2-Diag", "M2-Teach")},
                "diag_prompts_sha256": base.digest([base.digest(p) for _, p in prepared]),
                "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "reference_results_sha256": {name: base.digest(results) for name, results in arms.items()},
                "s1_audit_sha256": m1.AUDIT_SHA256, "gates": GATE_RULES,
                "task1_source": "R1", "retries": args.retries, "max_total_tokens": args.max_total_tokens}
    with base.locked_directory(run, args.resume) as fresh:
        if not fresh:
            require(all(not p.is_symlink() and (not p.is_file() or p.stat().st_nlink == 1)
                        for p in run.rglob("*")), "Linked files in an M2 run are unsafe for resume")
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
                transport = M2Transport(client, url, run, args, ledger, used, elapsed - start)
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
                            m1.commit_pair(run, dest, item, pred, grade)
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
        counters = {stage: dict.fromkeys(("attempts", "accepted", "rejected_output", "tokens",
                                          "input_tokens", "output_tokens"), 0) for stage in STAGES}
        for row in base.jsonl_rows(run / "requests.jsonl"):
            counter = counters[row["stage"]]
            counter["attempts"] += 1
            counter["accepted"] += row["valid"]
            counter["rejected_output"] += "validation_error" in row
            billed = base.metered_tokens(row)
            counter["tokens"] += billed
            if billed:
                counts = summary.token_counts(row["usage"])
                for field, n in zip(("input_tokens", "output_tokens"), counts[:2], strict=True):
                    if n is None:
                        counter[field] = None
                    elif counter[field] is not None:
                        counter[field] += n
        totals["m2_stage_usage"] = counters
        base.write_json(run / "summary.json", totals)
        rivals.atomic_text(marker, f"Graded {len(items)} frozen pure-text items.\n")
    return result


def load_baselines(items):
    arms = m1.load_baselines(items)
    path = rivals.RUNS / m1.RUN_NAME
    require((path / "COMPLETE").is_file(), "Incomplete M1 reference run")
    base.read_protocol(path / "protocol.json", {**m1.FIXED, "stage": "m1", "task1_source": "R1"})
    arms["M1"] = rivals.read_arm(path, items, judge=JUDGE)
    return arms


def print_plan(items, prepared, arms, mismatch, train, cap):
    enc = m1._local_encoder()

    def size(messages):
        return sum(len(enc.encode_ordinary(m["content"])) for m in messages)

    print(f"train940: {train['train_episodes']} episodes; {train['held_out_excluded']} dev60 held out; "
          f"student overlap {train['train_dev_uid_overlap']}.")
    for route, check in train["rule_checks"].items():
        print(f"  {route}: {check['correct']}/{check['triggered']} correct; gold {check['gold_labels']}")
    print(f"  NEW_SUBSKILL_TRANSFER: {train['novelty']}")
    print(f"  train940 majority: {train['majority']} ({train['class_counts'][train['majority']]}/940)")
    scores = train["S2-SymRules"]

    def show_s2(split, s):
        print(f"  {split} S2-SymRules: accuracy {s['correct']}/{s['n']} = {s['accuracy']:.6f}; "
              f"Macro-F1 {s['macro_f1']:.6f}.")

    show_s2("train940", scores)
    for split in ("dev30_pure_text", "clean28"):
        subset = [(gold, evidence) for (entry, _, gold), (evidence, _) in zip(items, prepared, strict=True)
                  if split != "clean28" or entry["_key"] not in mismatch]
        routes = Counter(e["route"] for _, e in subset)
        print(f"{split} routing: " + ", ".join(f"{r}={routes[r]}" for r in (*BYPASS_LABELS, COMPARE_ROUTE, FALLBACK_ROUTE)))
        codes = summary.DIAGNOSIS_CODES
        show_s2(split, m1._diagnosis_scores([codes[g["diagnosis"]] for g, _ in subset],
                                            [codes[s2_prediction(e, train["majority"])] for _, e in subset]))
    # Project dynamic prompts without feeding judge labels or saved teaching into either tutor stage.
    costs = {stage: [] for stage in STAGES}
    mandatory_semantic = []
    cfg = base.grader.GradeConfig(JUDGE, 0, base.JUDGE_CAP, 1, False)

    def count_judge(*, messages, **_):
        if messages[-1]["content"].startswith("TASK:diagnosis\n"):
            costs["diagnosis_judge"].append(size(messages))
            return '{"match": false}'
        costs["teaching_judge"].append(size(messages))
        return json.dumps({**dict.fromkeys((*summary.SCORES, "overall_score"), 3), "reason": "budget proxy"})

    for (entry, sample, gold), (evidence, messages) in zip(items, prepared, strict=True):
        if messages is None:
            diag = symbolic_diagnosis(evidence)
        else:
            costs["M2-Diag"].append(size(messages))
            label = MAJORITY_LABEL
            anchors = eligible_anchors(evidence)
            diag = {"diagnosis": label, "strategy": STRATEGIES[label],
                    "selected_anchor_qid": anchors[0]["qid"] if anchors else None,
                    "common_principle": "两题都需要先辨认题目给出的数量关系。",
                    "anchor_required_actions": "先在旧题中找出已知量，再根据关系求出所需量。",
                    "target_required_actions": "在当前题中指出条件并确定要求的量。",
                    "first_divergence_step": "none", "anchor_bridge": "用旧题的数量关系核对当前题的第一步。",
                    "reason": "预算用的固定示例。", "evidence_uncertainty": "只有对错记录。"}
        costs["M2-Teach"].append(size(teach_messages(sample, diag, evidence)))
        # A semantic call is possible if the gold is outside the route's labels, too.
        choices = allowed_labels(evidence) if messages is not None else (diag["diagnosis"],)
        nonliteral = next((label for label in choices if label != gold["diagnosis"]), None)
        with patch.object(base.grader, "chat_completion_with_retry", count_judge):
            if nonliteral:
                base.grader._judge_match_with_gpt(cfg, task="diagnosis", query="Choose the correct diagnosis label.",
                                                  gold_answer=gold["diagnosis"], pred_answer=nonliteral)
                if gold["diagnosis"] not in choices:
                    mandatory_semantic.append(costs["diagnosis_judge"][-1])
            base.grader._grade_content_with_gpt(cfg, base.grader._norm_text(arms["M1"][0][entry["_key"]]["content"]),
                                                base.grader._norm_text(gold["content"]))

    print("Estimated token budget (offline o200k_base; first-anchor and saved M1 teaching proxies; "
          "before retries and chat framing):")
    for stage, lengths in costs.items():
        print(f"  {stage}: {len(lengths)} calls{' max' if stage == 'diagnosis_judge' else ''}, "
              f"{sum(lengths):,} input tokens, {STAGES[stage][2]:,} output cap/call.")
    inputs = sum(sum(v) for k, v in costs.items() if k != "diagnosis_judge")
    outputs = sum(len(v) * STAGES[k][2] for k, v in costs.items() if k != "diagnosis_judge")
    print(f"  Semantic diagnosis judge: {len(mandatory_semantic)}–{len(costs['diagnosis_judge'])} calls.")
    print(f"  Planned input ~{inputs + sum(mandatory_semantic):,}–{inputs + sum(costs['diagnosis_judge']):,}; "
          f"maximum configured output {outputs + len(mandatory_semantic) * base.JUDGE_CAP:,}"
          f"–{outputs + len(costs['diagnosis_judge']) * base.JUDGE_CAP:,}.")
    print(f"  Cumulative metered token cap: {cap:,}. Task 1 calls: 0. Model requests: 0.")


def output_paths(args):
    parent = args.output_dir or (args.run_dir.parent if args.run_dir else rivals.RUNS)
    run = (args.run_dir or parent / RUN_NAME).resolve()
    prefix = (parent / (args.report_prefix or REPORT_NAME)).resolve()
    # Allow alternate destinations for standalone/offline fixtures while reserving
    # only the named M2 artifacts inside this benchmark workspace.
    workspace = base.ROOT.parents[1]
    for path, named in ((run, RUN_NAME), (prefix, REPORT_NAME)):
        forbidden = Path("<HOME>/secsa")
        require(not (path.is_relative_to(forbidden) or forbidden.is_relative_to(path)
                     or workspace.is_relative_to(path)), "Output overlaps a protected source tree")
        require(not path.is_relative_to(workspace) or path == rivals.RUNS / named,
                "Only the named M2 destinations are writable in this workspace")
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
    mode.add_argument("--dry-run", action="store_true", help="verify rules and estimate costs offline (default)")
    mode.add_argument("--execute", action="store_true", help="generate and judge M2 with metered requests")
    parser.add_argument("--resume", action="store_true", help="continue from validated request and item checkpoints")
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--report-prefix", type=Path)
    parser.add_argument("--retries", type=int, default=8)
    parser.add_argument("--max-total-tokens", type=int, default=600_000)
    args = parser.parse_args(argv)
    require(args.retries >= 0 and args.max_total_tokens > 0, "Invalid retries or hard token cap")
    args.run_dir, prefix = output_paths(args)
    train = verify_train940()
    items = rivals.select_items()
    mismatch = rivals.load_mismatch(items)
    require(len(mismatch) == 2 and {str(e["uid"]) for e, _, _ in items if e["_key"] in mismatch}
            == {"6690", "6083"}, "Unexpected clean28 exclusions")
    arms = load_baselines(items)
    prepared = []
    for _, sample, _ in items:
        evidence = extract_m2_symbolic_evidence(sample)
        messages = None if evidence["route"] in BYPASS_LABELS else diag_messages(sample, evidence)
        prepared.append((evidence, messages))
    if not args.execute:
        print_plan(items, prepared, arms, mismatch, train, args.max_total_tokens)
        return 0
    args.provider, args.tutor_reasoning_effort = "chatanywhere", "low"
    args.max_tutor_calls = (len(items) + sum(m is not None for _, m in prepared)) * (args.retries + 1)
    args.max_judge_calls = 2 * len(items) * (args.retries + 1)
    arms["M2"] = execute(args, items, prepared, arms)
    by_key = {entry["_key"]: e for (entry, _, _), (e, _) in zip(items, prepared, strict=True)}
    report = build_comparison(items, arms, mismatch, by_key, train)
    report["m2_stage_usage"] = json.loads((args.run_dir / "summary.json").read_bytes())["m2_stage_usage"]
    write_comparison(report, prefix)
    print(f"Completed M2 in {args.run_dir}\nComparison: {prefix}.md and {prefix}.json")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except base.HaltRun as exc:
        sys.exit(f"Stopped: {exc}")
