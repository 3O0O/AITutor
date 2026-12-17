"""Locked Stage 3 LongTutor arms. The default action is a read-only offline projection."""
import argparse
from collections import Counter
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import unicodedata
from unittest.mock import patch

sys.dont_write_bytecode = True
if __name__ == "__main__" and os. environ.get("PYTHONHASHSEED") != "42":
    os.execve(sys.executable, [sys.executable, "-B", __file__, *sys.argv[1:]],
              dict(os. environ, PYTHONHASHSEED="42"))

import run_m2_dev30 as m2
import stage3_gate as sg
from run_m2_dev30 import base, m1, rivals, summary
from baseline_transport import require

FULL_M2_ARMS = ("M2-v1.0", "M2-soft")
ARMS = ("B0", "R2", *FULL_M2_ARMS, "M2-no-provenance", "M2-td-pe-swap", "M2-dev30-teach-check")
PAIRED = frozenset(("M2-no-provenance", "M2-td-pe-swap"))
CAPS = {"B0": 4096, "R1": 4096, "R2": 2048, "M2-Diag": 4096, "M2-Teach": 4096,
        "memory_judge": base.JUDGE_CAP, "diagnosis_judge": base.JUDGE_CAP, "teaching_judge": base.JUDGE_CAP}
OUTPUT = base.FROZEN / "stage3_runs"
EXPORTS = ("records.jsonl", "predictions.jsonl", "grades.jsonl", "summary.json")
# The previous full-task and skip-task1 protocols pinned these runner hashes.
PRE_SKIP_RUNNER_SHA256 = "7f8f6f0a8812444f61d0f53e0503a98e8168dfa90b90ca8aa189efa565c91e2a"
SKIP_V1_RUNNER_SHA256 = "f6bb97f2eb9182ab6660edbd7acf307f7b9103efb44773143ec3719f6c4cdb07"
COMPATIBLE_RUNNER_SHA256 = "f1e07d3d9f8b57dfa533a6189517b708f1c29e9fa0f3e2ef98e2017450651bd1"
LEGACY_STAGE3_MODULES = {
    "stage3_gate.py": "7256dfe6e27e261dffbd97fa1b133346eba1bbb2ced69d75aaa048cb0a2f22ba",
    "stage3_transport.py": "18392b3fb170d257a80dfb9effe5b4d2da51dd75d2a8d9c20c968ff056768cd1",
}
_UNSET = object()
DIAG_FIELDS = frozenset(("selected_anchor_qid", "anchor_actions", "target_actions", "first_divergence_step",
                         "diagnosis", "strategy", "reason_and_bridge"))
DIAG_SYSTEM = """你诊断小学生当前错题。只用所给题目和可见历史。leaf_stats 是同末级统计，related_stats
是共享任一非根概念的统计。NEW_SUBSKILL_TRANSFER 仅表示一个新末级有相关成功经验，不能决定诊断。
从 positive_anchors 选与当前题在实际操作上最相关的一道已答对旧题；没有共同数学关系就选 null。
recent_wrong_context 只供私下诊断。比较只能基于所选正例与当前题。两题所需的行动是题目要求，
不能当成学生实际用过的方法。anchor_actions 与 target_actions 分别写旧题和当前题要求的具体操作。
first_divergence_step 指明原封不动沿用旧题方案时最早在哪一步行不通。比较算式与生活情境的表征变化、
直接求解与判断等价或动态几何变化的目标差别、正向与逆向或双向的角色变化，以及单技能与两种概念的配合。
若操作与目标相同、仅数字或名字变化，写 "none"。无合适正例时明确标出无法比对的证据。
有扎实的相关基础且存在具体操作断点才支持 Transfer Deficit；只是数字或措辞变化不能判迁移困难。
相同目标和操作方案支持 Procedural Error，计算、符号或漏步骤只能作为可能原因。请勿用一个成人代数式
抹平小学生真正要做的不同操作。四类回退时也权衡概念基础不足与遗忘。reason_and_bridge 简述证据、
竞争解释（只有对错、没有学生演算）和可用于教学的共同数学关系。
仅输出一个 JSON 对象，每个字段只写一次。diagnosis 和 strategy 严格采用本题给定的英文配对。
selected_anchor_qid 为数字字符串或 null。其余字段写为非空简短字符串（同方案的断点用 "none"）。"""
SOFT_GUIDE = """本题允许四种诊断。learned_gate_priors 中 rf_prob 和 cg_prob 分别是两棵训练树在本题所在叶节点中
该类占训练样本的比例；rf_leaf_samples、cg_leaf_samples 是各自的样本数。两者来自不同的树，不是四类概率分布。
先结合旧题记录判断临界情况：若 rf_prob 较高、曾有扎实掌握且距上次相关答对较久（如超过4个整天），
考虑 Remembering/Forgetting（输出 Recall Failure）；若 cg_prob 较高且相关练习少或正确率偏低，
考虑 Concept Gap（输出 Conceptual Gap）。不可仅凭叶概率定类。若这些解释证据不足，按下述操作断点比较
区分 Transfer Deficit 和 Procedural Error，逐项填写 anchor_actions、target_actions、first_divergence_step。
"""
PROVENANCE = ("只陈述记录证实的以往成功；具体方法或推理只有学生的可见演算才可归给学生。这里只有结果对错。\n"
              "可以温暖肯定做对旧题，用老师自己的口吻介绍共同关系或方法，绝不能说孩子以前用过某步骤、诀窍或画过某图。\n")
require(m2.TEACH_SYSTEM.count(PROVENANCE) == 1, "Pinned M2 provenance clause changed")
cited_qids_in_content = m2.cited_qids_in_content


def load_items(split):
    frozen_hashes = base.strict_json((base.FROZEN / "stage3_split_statistics.json").read_bytes())["frozen_sha256"]
    names = (("stage3_train_fit.manifest.jsonl",) if split == "dev30" else
             tuple(f"stage3_holdout.{kind}.jsonl" for kind in ("manifest", "features", "tests")))
    require(all(sha(base.FROZEN / name) == frozen_hashes[name] for name in names), "Frozen Stage 3 data hash mismatch")
    if split == "dev30":
        items = rivals.select_items()
        mismatch = rivals.load_mismatch(items)
        train = list(base.jsonl_rows(base.FROZEN / "stage3_train_fit.manifest.jsonl"))
        qids = {str(e["current_qid"]) for e in train}
        leaves = {e["leaf_kc"] for e in train}
        result = []
        for entry, sample, gold in items:
            cur = rivals._parse_visible_turn(sample["question_info"])
            result.append(({**entry, "kc_mismatch": mismatch.get(entry["_key"]), "current_qid": cur["qid"],
                            "leaf_kc": cur["leaf"], "qid_seen_in_train_fit": cur["qid"] in qids,
                            "leaf_kc_seen_in_train_fit": cur["leaf"] in leaves}, sample, gold))
        return result
    require(split == "stage3_holdout", "Unknown split")
    batches = [list(base.jsonl_rows(base.FROZEN / f"stage3_holdout.{kind}.jsonl"))
               for kind in ("manifest", "features", "tests")]
    items = list(zip(*batches, strict=True))
    seen = set()
    for entry, sample, gold in items:
        key = entry["_key"]
        require(key == gold["_key"] == base.tutor._sample_key(sample) and key not in seen, "Bad frozen join")
        require(len(sample["history_info"]) == 199 and not summary.IMAGE_MARKER.search(sample["question_info"]),
                "Invalid frozen Stage 3 sample")
        require(base.digest(b0_messages(sample, gold)) == entry["prompt_sha256"], "Frozen B0 prompt mismatch")
        seen.add(key)
    require(items, "Stage 3 holdout is empty")
    return items


def b0_messages(sample, gold):
    # The release prompt only needs Task 1 query strings in addition to the visible feature fields.
    queries = base.tutor._extract_mem_queries_from_test_obj(gold)
    return base.tutor.build_messages(*base.tutor._build_prompts(
        sample, {"memory": [{"query": q} for q in queries]}))


def prepare_evidence(sample, gate_mode, gate, arm=None):
    evidence = m2.extract_m2_symbolic_evidence(sample)
    evidence["route"] = sg.route(evidence, gate, gate_mode=gate_mode)
    if arm == "M2-soft":
        require(gate_mode == "learned_gate", "M2-soft requires the frozen S2-LearnedGate")
        if evidence["route"] not in m2.BYPASS_LABELS:
            evidence["route"] = sg.SOFT_ROUTE
            evidence["learned_gate_priors"] = sg.learned_gate_priors(evidence, gate)
    return evidence


def allowed_labels(evidence):
    return tuple(m2.STRATEGIES) if evidence["route"] == sg.SOFT_ROUTE else m2.allowed_labels(evidence)


def diag_messages(sample, evidence):
    context = {k: evidence[k] for k in ("route", "history_available", "leaf_stats", "related_stats",
                                         "NEW_SUBSKILL_TRANSFER", "recent_wrong_context")}
    context["positive_anchors"] = m2.eligible_anchors(evidence)
    context["allowed_pairs"] = {label: m2.STRATEGIES[label] for label in allowed_labels(evidence)}
    system = DIAG_SYSTEM
    if evidence["route"] == sg.SOFT_ROUTE:
        system = SOFT_GUIDE + system
        context["learned_gate_priors"] = evidence["learned_gate_priors"]
    return base.tutor.build_messages(system + "\n字段：" + "、".join(sorted(DIAG_FIELDS)),
                                     sample["question_info"] + "\n\n" + json.dumps(context, ensure_ascii=False))


def validate_m2_diag(obj, evidence):
    m2._validate_fields(obj, DIAG_FIELDS, "Stage 3 M2-Diag")
    label = obj["diagnosis"]
    require(label in allowed_labels(evidence) and obj["strategy"] == m2.STRATEGIES[label],
            "Invalid route diagnosis or paired strategy")
    m2._normalize_anchor(obj, m2.eligible_anchors(evidence))


def symbolic_diagnosis(evidence):
    route = evidence["route"]
    label = m2.BYPASS_LABELS[route]
    stats = evidence["related_stats"]
    # Preserve M2's original rationale with the independently fitted route.
    if stats["count"] == 0:
        reason = "在可见作答历史中，与本题共享知识点的练习共0次。"
    else:
        reason = (f"在共享知识点的{stats['count']}次历史练习中答对{stats['correct']}次，"
                  f"正确率约为{stats['acc_round2']:.0%}。")
        if stats["days_since_last_correct"] is not None:
            reason += f"距最近一次答对已有{stats['days_since_last_correct']}个整天。"
    return {"route": route, "diagnosis": label, "strategy": m2.STRATEGIES[label],
            "reason": reason, "selected_anchor_qid": None}


def permitted_anchors(diag, evidence):
    anchors = m2.eligible_anchors(evidence)
    if evidence["route"] in (m2.COMPARE_ROUTE, sg.SOFT_ROUTE):
        return [a for a in anchors if a["qid"] == diag["selected_anchor_qid"]]
    return anchors


def teach_messages(sample, diag, evidence, *, provenance=True, fixed_anchor_qid=_UNSET):
    anchors = permitted_anchors(diag, evidence)
    if fixed_anchor_qid is not _UNSET:
        anchors = [] if fixed_anchor_qid is None else [a for a in anchors if a["qid"] == fixed_anchor_qid]
    context = {"question_info": sample["question_info"], "diagnosis": diag["diagnosis"],
               "strategy": diag["strategy"], "positive_anchors": anchors}
    instruction = m2.TEACH_GUIDES[diag["diagnosis"]]
    if evidence["route"] in (m2.COMPARE_ROUTE, sg.SOFT_ROUTE) and anchors:
        allowed = {anchors[0]["qid"], evidence["current_qid"]}
        context["comparison_to_verify"] = {
            field: diag[field] for field in ("anchor_actions", "target_actions", "first_divergence_step",
                                              "reason_and_bridge")
            if cited_qids_in_content(diag[field]) <= allowed}
        instruction += "对照两道原题核验给出的操作比较。沿用所选正例的题号，在确认共同关系后搭桥。"
    if fixed_anchor_qid is not _UNSET:
        if fixed_anchor_qid is None:
            instruction += "本次配对对照固定不引用旧题，selected_anchor_qid 填 null。"
        else:
            instruction += f"本次配对对照固定选用正例[{fixed_anchor_qid}]，selected_anchor_qid 必须填 \"{fixed_anchor_qid}\" 并在 content 中用方括号引用[{fixed_anchor_qid}]。"
    system = m2.TEACH_SYSTEM if provenance else m2.TEACH_SYSTEM.replace(PROVENANCE, "")
    return base.tutor.build_messages(system + "\n本次策略：" + instruction, json.dumps(context, ensure_ascii=False))


def validate_m2_teach(obj, diag, evidence):
    m2._validate_fields(obj, m2.TEACH_FIELDS, "Stage 3 M2-Teach")
    m2._normalize_anchor(obj, permitted_anchors(diag, evidence))
    selected = obj["selected_anchor_qid"]
    require(cited_qids_in_content(obj["content"]) == ({selected} if selected is not None else set()),
            "Teaching citations must exactly match the selected anchor")


def eligible_source(row):
    return (row["diag"]["diagnosis"] in m2.COMPARE_LABELS and row["teach"]["selected_anchor_qid"] is not None)


def swapped_diagnosis(diag):
    left, right = m2.COMPARE_LABELS
    require(diag["diagnosis"] in (left, right), "Swap requires a TD/PE source")
    label = right if diag["diagnosis"] == left else left
    return {**diag, "diagnosis": label, "strategy": m2.STRATEGIES[label]}


# Fixed, descriptive surface measures. Cue counts are lexical proxies for teaching behavior.
_CUES = {"comparison": re.compile("相同|相似|不同|对照|类比|对应|对比|迁移|共同|旧题|新题|像.{0,5}一样"),
         "checking": re.compile("检查|核对|验算|复查|检验|看清|仔细|核实|漏掉|漏了|再算")}


def paired_metrics(before, after, source_label, target_label):
    def bigrams(s):
        s = "".join(unicodedata.normalize("NFKC", s).split())
        return set(zip(s, s[1:]))
    a, b = bigrams(before), bigrams(after)
    cues = [{k: len(rx.findall(s)) for k, rx in _CUES.items()} for s in (before, after)]
    shift = (cues[1]["comparison"] - cues[1]["checking"]) - (cues[0]["comparison"] - cues[0]["checking"])
    return {"source_label": source_label, "target_label": target_label,
            "character_bigram_jaccard_distance": 1 - len(a & b) / len(a | b) if a | b else 0.0,
            "source_cues": cues[0], "target_cues": cues[1], "comparison_minus_checking_shift": shift,
            "expected_direction_shift": (shift if target_label == "Transfer Deficit" else -shift)
            if source_label != target_label else None,
            "source_method_attribution_flag": m2.ungrounded_method_attribution_flag(before),
            "target_method_attribution_flag": m2.ungrounded_method_attribution_flag(after)}


def _official_tutor(stage, messages, gold, call):
    def validate(obj):
        base.validate_tutor(obj, gold)
    obj = call(stage, messages, validate)
    validate(obj)
    by_id = {str(m.get("id") or f"Q{i}").strip().upper(): m["answer"] for i, m in enumerate(obj["memory"], 1)}
    return {**obj, "_key": gold["_key"], "memory": [
        {"id": f"Q{i}", "answer": by_id[f"Q{i}"]} for i in range(1, len(by_id) + 1)]}


def skips_task1(args):
    skip = getattr(args, "skip_task1", False)
    require(not skip or args.arm in FULL_M2_ARMS or args.arm in PAIRED,
            f"--skip-task1 is incompatible with --arm {args.arm}")
    return skip


def skipped_memory(gold):
    return [{"id": f"Q{i}", "answer": "[SKIPPED_TASK1]"} for i in range(1, len(gold["memory"]) + 1)]


def grade_item(args, call, pred, gold, source=None, *, skip_task1=None):
    cfg = base.grader.GradeConfig(args.judge_model, 0.0, base.JUDGE_CAP, 1, False)
    skip = skips_task1(args) if skip_task1 is None else skip_task1

    def completion(*, messages, model, max_completion_tokens, temperature, **_):
        require((model, max_completion_tokens, temperature) == (args.judge_model, base.JUDGE_CAP, 0),
                "Unexpected official grader configuration")
        request = messages[-1]["content"]
        if request.startswith("GOLD:\n"):
            stage = "teaching_judge"

            def validate(obj):
                base.validate_scores(obj, obj.get("reason"))
        else:
            require(request.startswith(("TASK:memory:", "TASK:diagnosis\n")), "Unexpected official judge task")
            stage = "memory_judge" if request.startswith("TASK:memory:") else "diagnosis_judge"
            require(not skip or stage != "memory_judge", "Skipped Task 1 reached the memory judge")

            def validate(obj):
                require(type(obj.get("match")) is bool, "Invalid semantic judge response")
        try:
            obj = call(stage, messages, validate)
            validate(obj)
            return json.dumps(obj, ensure_ascii=False)
        except Exception as exc:
            raise base.HaltRun(f"Judge failed at {stage} ({type(exc).__name__})") from exc

    with patch.object(base.grader, "chat_completion_with_retry", completion):
        if source is None:
            # As in the M1 runner, an empty MEM_TYPES disables only the official Task 1 loop.
            with patch.object(base.grader, "MEM_TYPES", ()) if skip else nullcontext():
                grade = base.grader._process_one_sample(key=pred["_key"], pred=pred, gold=gold, grade_cfg=cfg)
            if skip:
                grade.update(task1_skipped=True, memory_correct=[False] * len(gold["memory"]))
            # An explicit judge-only skip can also apply to a full B0 prediction.
            validation_pred = {**pred, "memory": skipped_memory(gold)} if skip else pred
            base.validate_grade(grade, validation_pred, gold)
            return grade
        candidate, reference = map(base.grader._norm_text, (pred["content"], gold["content"]))
        scores, reason, err = base.grader._grade_content_with_gpt(cfg, candidate, reference)
        require(err is None and scores, "Invalid official teaching grade")
        rouge = base.grader.rouge_scorer.RougeScorer(["rougeL"], use_stemmer=True)
        metrics = {"_key": pred["_key"], "content_scores": scores, "content_reason": reason,
                   "rouge_l": rouge.score(reference, candidate)["rougeL"].fmeasure}
        if args.arm == "M2-td-pe-swap":
            if skip:
                metrics["task1_skipped"] = True
            return metrics  # The intervened diagnosis has no accuracy estimand.
        grade = {**source["grade"], **metrics}
        base.validate_grade(grade, pred, gold)
        return grade


def produce_item(args, item, evidence, call, source=None, *, grade=True):
    """Execute one episode with an injected validated JSON backend; never derive tutor inputs from grades."""
    entry, sample, gold = item
    key = entry["_key"]
    diag = teach = paired = None
    arm = args.arm
    skip = skips_task1(args)
    if arm == "B0":
        pred = _official_tutor("B0", b0_messages(sample, gold), gold, call)
    elif arm == "R2":
        profile, meta = rivals.build_normalized_profile(sample)
        r1 = _official_tutor("R1", rivals.r1_messages(sample, gold, profile), gold, call)

        def validate(obj):
            rivals.validate_step2(obj, meta)
        teach = call("R2", rivals.r2_messages(sample, r1, profile, meta), validate)
        validate(teach)
        pred = {**r1, **teach}
    else:
        if arm in FULL_M2_ARMS:
            require(arm != "M2-soft" or evidence["route"] in (*m2.BYPASS_LABELS, sg.SOFT_ROUTE),
                    "Missing soft-prior evidence for M2-soft")
            if skip:
                memory = skipped_memory(gold)
            else:
                profile, _ = rivals.build_normalized_profile(sample)
                memory = _official_tutor("R1", rivals.r1_messages(sample, gold, profile), gold, call)["memory"]
            if evidence["route"] in m2.BYPASS_LABELS:
                diag = symbolic_diagnosis(evidence)
            else:
                def validate(obj):
                    validate_m2_diag(obj, evidence)
                diag = call("M2-Diag", diag_messages(sample, evidence), validate)
                validate(diag)
        else:
            require(source and source["_key"] == key, "Missing joined source prediction")
            diag = source["diag"]
            memory = source["prediction"]["memory"]
            if arm in PAIRED:
                require(source["grade"].get("task1_skipped", False) is skip
                        and (not skip or memory == skipped_memory(gold)), "Source Task 1 mode differs")
            require(source["route"] == evidence["route"], "Source route differs from the active gate")
            if arm == "M2-td-pe-swap":
                require(eligible_source(source), "Swap requires a positive selected anchor and TD/PE diagnosis")
                diag = swapped_diagnosis(diag)

        def validate(obj):
            validate_m2_teach(obj, diag, evidence)
            if arm in PAIRED:
                require(obj["selected_anchor_qid"] == source["teach"]["selected_anchor_qid"],
                        "Paired teaching changed the frozen selected anchor")

        messages = (m2.teach_messages(sample, diag, evidence) if arm == "M2-dev30-teach-check" else
                    teach_messages(sample, diag, evidence, provenance=arm != "M2-no-provenance",
                                   fixed_anchor_qid=source["teach"]["selected_anchor_qid"] if arm in PAIRED else _UNSET))
        teach = call("M2-Teach", messages, validate)
        validate(teach)
        pred = {**diag, **teach, "_key": key, "memory": memory, "route": evidence["route"],
                "diag_selected_anchor_qid": diag["selected_anchor_qid"],
                "reason": diag.get("reason") or diag["reason_and_bridge"]}
        if source is not None:
            paired = paired_metrics(source["prediction"]["content"], pred["content"],
                                    source["diag"]["diagnosis"], diag["diagnosis"])
    base.validate_tutor(pred, gold)
    scores = grade_item(args, call, pred, gold, source) if grade and arm != "M2-dev30-teach-check" else None
    return {"_key": key, "prediction": pred, "grade": scores, "diag": diag, "teach": teach,
            "route": evidence["route"] if arm.startswith("M2") else None, "paired": paired}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_path(args, arm=None):
    def slug(label):
        return re.sub(r"[^A-Za-z0-9_.-]", "-", label)[:60]
    models = (args.tutor_model, args.judge_model, args.reasoning_effort, args.judge_reasoning_effort,
              args.json_mode, args.base_url)
    if skips_task1(args):
        models += ({"skip_task1": True},)  # Preserve the established full-task run identity.
    root = getattr(args, "output_root", None) or OUTPUT
    return root / (f"{args.split}__{arm or args.arm}__{args.gate_mode}__{slug(args.tutor_model)}"
                     f"__judge-{slug(args.judge_model)}__{base.digest(models)[:12]}")


def protocol(args, items, gate, sources):
    scripts = Path(__file__).parent
    skip = skips_task1(args)
    inputs = ["stage3_holdout.manifest.jsonl", "stage3_holdout.features.jsonl", "stage3_holdout.tests.jsonl"]
    if args.split == "dev30":
        inputs = list(base.SLICE_HASHES)
    return {"arm": args.arm, "split": args.split, "gate_mode": args.gate_mode, "tutor_model": args.tutor_model,
            "skip_task1": skip, "task1_skipped": skip,
            "judge_model": args.judge_model, "reasoning_effort": args.reasoning_effort,
            "judge_reasoning_effort": args.judge_reasoning_effort, "json_mode": args.json_mode,
            "endpoint": args.base_url, "output_caps": CAPS, "temperature": 0, "pythonhashseed": 42,
            "inputs_sha256": {f: sha(base.FROZEN / f) for f in inputs},
            "keys_sha256": base.digest([e["_key"] for e, _, _ in items]),
            "gate_sha256": base.digest(gate) if args.gate_mode == "learned_gate" else None,
            "source_sha256": base.digest(sources) if sources else None,
            "release_code_sha256": {m.__name__: sha(Path(m.__file__)) for m in (base.tutor, base.grader)},
            "code_sha256": {name: sha(scripts / name) for name in (
                "run_stage3_longtutor.py", "stage3_transport.py", "stage3_gate.py", "run_m2_dev30.py",
                "run_rivals_dev30.py", "run_m1_dev30.py", "run_baseline.py", "baseline_transport.py")}}


def read_artifact(path):
    try:
        data = base.strict_json(path.read_bytes())
    except (OSError, ValueError):
        raise base.HaltRun(f"Missing or invalid Stage 3 artifact: {path}") from None
    require(isinstance(data, dict), f"Expected an object in {path}")
    return data


def verify_complete(path, n):
    marker = read_artifact(path / "COMPLETE")
    require(type(marker.get("n")) is int and marker["n"] == n and (path / "protocol.json").is_file()
            and marker.get("protocol_sha256") == sha(path / "protocol.json"), "Invalid completed run identity")
    digests = marker.get("exports")
    require(isinstance(digests, dict) and set(digests) == set(EXPORTS)
            and all((path / name).is_file() and sha(path / name) == digests[name] for name in EXPORTS),
            "Completed run export hash mismatch")


def source_skips_task1(protocol_data, summary_data):
    """Full-task runs predate both markers. Every recorded marker must agree."""
    flags = [data[k] for data in (protocol_data, summary_data) for k in ("skip_task1", "task1_skipped") if k in data]
    require(all(type(v) is bool and v == flags[0] for v in flags), "Inconsistent Task 1 flags in protocol/summary")
    return flags[0] if flags else False


def matches_protocol(saved, expected, skip):
    flags = [saved[k] for k in ("skip_task1", "task1_skipped") if k in saved]
    if any(value is not skip for value in flags) or (skip and not flags):
        return False
    normalized = {**saved, "skip_task1": skip, "task1_skipped": skip}
    if normalized == expected:
        return True
    if expected["arm"] not in ("B0", "R2", "M2-v1.0", "M2-dev30-teach-check", *PAIRED):
        return False
    # Historical modules belong to specific protocol generations. Do not mix pins
    # or relax the checks on release code, frozen inputs, source records or settings.
    runner_hash = saved.get("code_sha256", {}).get("run_stage3_longtutor.py")
    if runner_hash == PRE_SKIP_RUNNER_SHA256:
        if flags or skip:
            return False
    elif runner_hash not in (COMPATIBLE_RUNNER_SHA256, SKIP_V1_RUNNER_SHA256):
        return False
    historical = {**expected["code_sha256"], **LEGACY_STAGE3_MODULES, "run_stage3_longtutor.py": runner_hash}
    return normalized == {**expected, "code_sha256": historical}


def load_source(args, items, required=False):
    if args.arm == "M2-dev30-teach-check":
        path = rivals.RUNS / m2.RUN_NAME
        require((path / "COMPLETE").is_file(), "Missing completed archived dev30 M2 run")
        preds, grades = rivals.read_arm(path, items, judge=m2.JUDGE)
        rows = {}
        for key, p in preds.items():
            diag = {k: p[k] for k in m2.DIAG_FIELDS if k in p}
            diag["selected_anchor_qid"] = p["diag_selected_anchor_qid"]
            rows[key] = {"_key": key, "diag": diag, "teach": {k: p[k] for k in m2.TEACH_FIELDS},
                         "route": p["route"], "prediction": p, "grade": grades[key]}
        return rows
    if args.arm not in PAIRED:
        return {}
    requested = getattr(args, "source_run", None)
    path = Path(requested) if requested is not None else run_path(args, arm="M2-v1.0")
    if not (path / "COMPLETE").is_file():
        require(not required and requested is None, f"A completed matching M2-v1.0 source is required at {path}")
        return {}
    verify_complete(path, len(items))
    saved = read_artifact(path / "protocol.json")
    skip = source_skips_task1(saved, read_artifact(path / "summary.json"))
    require(not skips_task1(args) or skip, "--skip-task1 conflicts with the full-task M2-v1.0 source")
    expected_args = argparse.Namespace(**{**vars(args), "arm": "M2-v1.0", "skip_task1": skip})
    expected = protocol(expected_args, items, sg.load_gate(), {})
    require(matches_protocol(saved, expected, skip), "Full-arm source protocol mismatch")
    rows = base.keyed_rows(path / "records.jsonl")
    require(set(rows) == {e["_key"] for e, _, _ in items}, "Incomplete full-arm source")
    for e, _, gold in items:
        row = rows[e["_key"]]
        require(row["prediction"]["selected_anchor_qid"] == row["teach"]["selected_anchor_qid"]
                and row["prediction"]["diag_selected_anchor_qid"] == row["diag"]["selected_anchor_qid"],
                "Inconsistent source anchor")
        base.validate_tutor(row["prediction"], gold)
        base.validate_grade(row["grade"], row["prediction"], gold)
        require(row["grade"].get("task1_skipped", False) is skip and
                (not skip or (row["prediction"]["memory"] == skipped_memory(gold)
                              and not any(row["grade"]["memory_correct"]))), "Inconsistent source Task 1 record")
    args.skip_task1 = skip  # Projection, child run identity and execution all use the verified source mode.
    return rows


def summarize_rows(args, rows, items):
    indexed = {r["_key"]: r for r in rows}
    skip = skips_task1(args)
    result = {"skip_task1": True, "task1_skipped": True} if skip else {}
    for sl, predicate in (("all", lambda e: True), ("clean", lambda e: not e["kc_mismatch"]),
                          ("unseen_qid", lambda e: not e["qid_seen_in_train_fit"])):
        matched = [(indexed[e["_key"]], gold) for e, _, gold in items if e["_key"] in indexed and predicate(e)]
        part = {"n": len(matched)}
        if skip:
            part["memory_acc"] = None
        if not matched:
            result[sl] = part
            continue
        if args.arm not in ("M2-dev30-teach-check", "M2-td-pe-swap"):
            part["official"] = summary._stratum([(r["prediction"], gold, r["grade"]) for r, gold in matched], False)
            if skip:
                part["official"]["task1"] = None
        elif args.arm == "M2-td-pe-swap":
            part["teaching"] = summary._teaching_means([r["grade"] for r, _ in matched])
        if args.arm.startswith("M2"):
            part["routing"] = dict(Counter(r["route"] for r, _ in matched))
            part["selected_anchor"] = sum(r["teach"]["selected_anchor_qid"] is not None for r, _ in matched)
            part["exact_citation_consistency"] = sum(
                cited_qids_in_content(r["teach"]["content"]) ==
                ({r["teach"]["selected_anchor_qid"]} if r["teach"]["selected_anchor_qid"] is not None else set())
                for r, _ in matched)
        if args.arm in PAIRED:
            changes = [r["paired"] for r, _ in matched]
            part["mean_character_bigram_jaccard_distance"] = sum(
                x["character_bigram_jaccard_distance"] for x in changes) / len(changes)
            part["method_attribution_counts"] = {
                who: sum(x[f"{who}_method_attribution_flag"] for x in changes) for who in ("source", "target")}
            if args.arm == "M2-td-pe-swap":
                part["cue_shift_by_intervention"] = {}
                for label in m2.COMPARE_LABELS:
                    scores = [x["expected_direction_shift"] for x in changes if x["target_label"] == label]
                    part["cue_shift_by_intervention"][label] = {
                        "n": len(scores), "expected_direction": sum(s > 0 for s in scores),
                        "unchanged": scores.count(0), "opposite_direction": sum(s < 0 for s in scores),
                        "mean_directional_cue_count_change": sum(scores) / len(scores) if scores else None}
        result[sl] = part
    return result


def _dump(path, obj):
    rivals.atomic_text(path, json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def _jsonl(path, rows):
    rivals.atomic_text(path, "".join(json.dumps(r, ensure_ascii=False, allow_nan=False) + "\n" for r in rows))


def execute(args, items, gate, sources):
    import fcntl
    from contextlib import closing
    from stage3_transport import CachedCalls, new_store
    from urllib.parse import urlsplit

    endpoint = base.completion_url(args.base_url)
    url = urlsplit(endpoint)
    require(url.scheme == "https" and url.hostname and not url.username and not url.password
            and not url.query and not url.fragment, "Expected an HTTPS completion endpoint")
    expected = protocol(args, items, gate, sources)
    run = run_path(args)
    root = run.parent
    resolved_root = root.resolve()
    require(not any((p / "COMPLETE").exists() for p in (resolved_root, *resolved_root.parents)),
            "Output root is inside a completed run")
    require(not any(path.is_symlink() for path in
                    (root, root / ".lock", root / "requests.sqlite3", root / "requests.sqlite3-journal",
                     root / "requests.sqlite3-wal", root / "requests.sqlite3-shm", run)),
            "Refusing linked Stage 3 output paths")
    root.mkdir(parents=True, exist_ok=True)
    # Serialize access to the shared paid-call cache, including cross-judge/arm invocations.
    with (root / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise base.HaltRun("Another Stage 3 invocation is active") from None
        with base.locked_directory(run, args.resume) as fresh:
            require(not any(p.is_symlink() for p in run.iterdir()), "Refusing linked run artifacts")
            if not fresh and (run / "protocol.json").exists():
                saved = read_artifact(run / "protocol.json")
                require(matches_protocol(saved, expected, source_skips_task1(saved, {})),
                        "Existing Stage 3 protocol differs from request")
                if saved != expected and not (run / "COMPLETE").exists():
                    _dump(run / "protocol.json", expected)
            else:
                require(not any(run.iterdir()), "Missing run protocol")
                _dump(run / "protocol.json", expected)
            if (run / "COMPLETE").exists():
                n = sum(eligible_source(s) for s in sources.values()) if args.arm == "M2-td-pe-swap" else len(items)
                verify_complete(run, n)
                return run
            credential = os. environ.get("OPENAI_API_KEY")
            require(credential and credential.strip(), "Set OPENAI_API_KEY for an explicit live run")
            with closing(new_store(root / "requests.sqlite3")) as db, base.requests.Session() as client:
                client.auth = base.BearerAuth(credential)
                transport = CachedCalls(db, client, endpoint, args, run.name, CAPS)
                rows = []
                for item in items:
                    key = item[0]["_key"]
                    source = sources.get(key)
                    if args.arm == "M2-td-pe-swap" and not eligible_source(source):
                        continue
                    evidence = prepare_evidence(item[1], args.gate_mode, gate, arm=args.arm)
                    anchor_lock = (["locked", source["teach"]["selected_anchor_qid"]] if args.arm in PAIRED else None)
                    call = transport.for_item(key, anchor_lock)
                    rows.append(produce_item(args, item, evidence, call, source))
                _jsonl(run / "records.jsonl", rows)
                _jsonl(run / "predictions.jsonl", (r["prediction"] for r in rows))
                _jsonl(run / "grades.jsonl", (r["grade"] for r in rows if r["grade"] is not None))
                _dump(run / "summary.json", summarize_rows(args, rows, items))
                exports = {p: sha(run / p) for p in EXPORTS}
                _dump(run / "COMPLETE", {"n": len(rows), "protocol_sha256": sha(run / "protocol.json"), "exports": exports})
    return run


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arm", choices=ARMS)
    p.add_argument("--skip-task1", action="store_true",
                   help="skip R1 memory generation and grading for M2-v1.0, M2-soft or a matching paired source")
    p.add_argument("--source-run", type=Path, help="completed M2-v1.0 directory for a paired arm")
    p.add_argument("--split", choices=("dev30", "stage3_holdout"))
    p.add_argument("--gate-mode", choices=("learned_gate", "audited_rules"))
    p.add_argument("--tutor-model")
    p.add_argument("--judge-model")
    p.add_argument("--reasoning-effort", "--tutor-reasoning-effort", choices=("none", "minimal", "low", "medium", "high"))
    p.add_argument("--judge-reasoning-effort", choices=("minimal", "low", "medium", "high"))
    p.add_argument("--json-mode", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--base-url", default=os. environ.get("OPENAI_BASE_URL") or base.CHATANYWHERE_BASE)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="offline, read-only plan (default)")
    mode.add_argument("--execute", action="store_true", help="enable live metered requests")
    mode.add_argument("--report-only", action="store_true", help="join completed holdout runs and frozen S1/S2 scores offline")
    mode.add_argument("--agreement-report", type=Path, nargs="+", metavar="RUN",
                      help="compare original and second judge run; optionally append the corresponding B0 pair")
    inputs = p.add_mutually_exclusive_group()
    inputs.add_argument("--cross-judge-from", type=Path, metavar="RUN",
                        help="regrade a completed holdout run with the selected judge")
    inputs.add_argument("--grade-external-predictions", type=Path, metavar="JSONL",
                        help="grade saved tutor predictions, reading arm and Task 1 mode from adjacent protocol.json")
    p.add_argument("--output-root", type=Path, help="destination root for runs (default: stage3_runs)")
    p.add_argument("--runs-dir", type=Path, help="search this directory for completed runs with --report-only")
    p.add_argument("--report-runs", type=Path, nargs="+", metavar="RUN",
                   help="select completed runs for the holdout comparison, optionally including M2-soft")
    p.add_argument("--report-dir", type=Path, help="comparison report destination (default: audit/longtutor)")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--retries", type=int, default=1, help="cumulative additional attempts per logical call")
    p.add_argument("--retry-uncertain", action="store_true", help="allow retry after unknown delivery or billing")
    p.add_argument("--max-requests", type=int, default=1000, help="total HTTP attempts charged to this run")
    p.add_argument("--max-total-tokens", type=int, default=10_000_000, help="halt when metered cumulative tokens reach cap")
    return p


def parse_args(argv=None):
    p = parser()
    args = p.parse_args(argv)
    regrade = args.cross_judge_from or args.grade_external_predictions
    args.judge_model = args.judge_model or ("gpt-5-mini" if args.cross_judge_from else m2.JUDGE)
    if args.cross_judge_from and args.judge_model == "gpt-5-mini" and args.judge_reasoning_effort is None:
        args.judge_reasoning_effort = "low"
    if regrade:
        require(not (args.report_only or args.agreement_report or args.source_run or args.report_runs
                     or args.runs_dir or args.report_dir), "Judge-only grading takes one prediction source")
        require(args.split in (None, "stage3_holdout"), "Judge-only grading requires stage3_holdout")
        require(args.retries >= 0 and min(args.max_requests, args.max_total_tokens) > 0, "Invalid request or token caps")
        return args
    args.arm = args.arm or "M2-v1.0"
    args.tutor_model = args.tutor_model or m2.TUTOR
    skips_task1(args)
    require(args.source_run is None or args.arm in PAIRED, "--source-run requires a paired M2 arm")
    require(args.report_only or not (args.runs_dir or args.report_runs or args.report_dir),
            "--runs-dir, --report-runs and --report-dir require --report-only")
    if args.report_only:
        require(args.split in (None, "stage3_holdout") and not args.skip_task1 and args.source_run is None,
                "--report-only reads completed stage3_holdout runs; select variants with --report-runs")
    if args.arm == "M2-dev30-teach-check":
        if args.split not in (None, "dev30") or args.gate_mode not in (None, "audited_rules"):
            p.error("archived M2 diagnoses require --split dev30 --gate-mode audited_rules")
        args.split, args.gate_mode = "dev30", "audited_rules"
    args.split = args.split or "stage3_holdout"
    args.gate_mode = args.gate_mode or "learned_gate"
    require(args.arm != "M2-soft" or args.gate_mode == "learned_gate", "M2-soft requires --gate-mode learned_gate")
    if args.reasoning_effort is None and re.fullmatch(r"gpt-5(?:[-.].*)?", args.tutor_model):
        args.reasoning_effort = "low"
    if args.reasoning_effort == "none":
        args.reasoning_effort = None
    if args.retries < 0 or min(args.max_requests, args.max_total_tokens) <= 0:
        p.error("request and token caps must be positive and retries nonnegative")
    return args


def main(argv=None):
    args = parse_args(argv)
    if not args.execute and __name__ == "__main__":
        # Cover local tokenizer and upstream imports as well as our own transport.
        def offline(event, _args):
            if event.startswith("socket.") and event != "socket.__new__":
                raise PermissionError(f"Dry run blocked network event {event}")
        sys.addaudithook(offline)
    if args.agreement_report:
        from stage3_regrade import agreement_report
        print(json.dumps(agreement_report(args.agreement_report), indent=2, ensure_ascii=False, allow_nan=False))
        return
    if args.cross_judge_from or args.grade_external_predictions:
        from stage3_regrade import run_judge_only
        result = run_judge_only(args)
        print(result if args.execute else json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
        return
    if args.report_only:
        from stage3_report import write_holdout_comparison
        for path in write_holdout_comparison(args.runs_dir or OUTPUT, args.report_dir or base.ROOT, args.report_runs):
            print(path)
        return
    gate = sg.load_gate()
    items = load_items(args.split)
    sources = load_source(args, items, required=args.execute)
    if not args.execute:
        from stage3_projection import project
        print(json.dumps(project(args, items, gate, sources), indent=2, ensure_ascii=False, allow_nan=False))
        return
    print(execute(args, items, gate, sources))


if __name__ == "__main__":
    try:
        main()
    except base.HaltRun as exc:
        sys.exit(str(exc))
