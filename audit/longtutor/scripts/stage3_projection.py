"""Offline Stage 3 call and token projections through the production prompt builders."""
from collections import Counter, defaultdict
from copy import copy
import json
import re

import run_m1_dev30 as m1
import stage3_gate as sg

# Visible-output surrogates are fixed across splits. Gold enters the official judge only.
TEXT = (
    "小同学，先看看题目告诉了你哪些数量，把它们分别写下来。读一读最后那句话，"
    "找出要算的量，再想想这些条件是怎样联系起来的。你可以画一个简单的图，"
    "标出已知的部分，然后用自己的话说说第一步想做什么。做完这一小步，"
    "再对照题目检查一下，你选的数量和问题问的是同一件事吗？"
)
REASON = "先找出已知量，再核对题目要求的数量关系。只有对错记录，具体错因仍需核实。"
JUDGE_STAGES = ("memory_judge", "diagnosis_judge", "teaching_judge")


def surrogate(stage, messages):
    """Generate a deterministic budget-only reply without credentials, labels or model I/O."""
    label = "Procedural Error"
    selected = None
    if stage in ("B0", "R1"):
        return {"memory": [{"id": f"Q{i}", "answer": "预算示例", "explain": "依据可见历史。"}
                           for i in range(1, 4)], "diagnosis": label, "strategy": m1.STRATEGIES[label],
                "reason": REASON, "content": TEXT}
    if stage == "R2":
        candidates = messages[-1]["content"].rsplit("### 候选旧题及时间", 1)[-1]
        matched = re.search(r"^\[(\d+)\]", candidates, re.M)
        selected = matched[1] if matched else None
        return {"anchor_qid": selected, "anchor_rationale": REASON,
                "content": TEXT + (f"[{selected}]" if selected else "")}
    if stage == "M2-Diag":
        # The current question can contain line breaks. The JSON state follows the final blank line.
        state = json.loads(messages[-1]["content"].rsplit("\n\n", 1)[-1])
        if state["positive_anchors"]:
            selected = state["positive_anchors"][0]["qid"]
        return {"selected_anchor_qid": selected, "anchor_actions": "在旧题中找出已知量和关系。",
                "target_actions": "在本题中根据条件确定要求的量。", "first_divergence_step": "none",
                "diagnosis": label, "strategy": m1.STRATEGIES[label], "reason_and_bridge": REASON}
    if stage == "M2-Teach":
        state = json.loads(messages[-1]["content"])
        if state["positive_anchors"]:
            selected = state["positive_anchors"][0]["qid"]
        return {"private_solution": "预算用的私下解答。", "key_condition_check": "核对条件。",
                "selected_anchor_qid": selected, "content": TEXT + (f"[{selected}]" if selected else "")}
    if stage in ("memory_judge", "diagnosis_judge"):
        return {"match": False}
    if stage == "teaching_judge":
        return {**dict.fromkeys((*m1.summary.SCORES, "overall_score"), 3), "reason": "评分理由长度示例。"}
    raise ValueError(f"Unknown projected stage {stage}")


def project(args, items, gate, sources):
    import run_stage3_longtutor as runner

    enc = m1._local_encoder()
    counts = defaultdict(Counter)
    fields = ("calls", "prompt_tokens", "completion_tokens_proxy", "completion_token_cap")
    skip_task1 = getattr(args, "skip_task1", False)
    if skip_task1:
        for stage in ("R1", "memory_judge"):
            counts[stage] = Counter(dict.fromkeys(fields, 0))
    conditional = Counter()
    routes = Counter()
    paired = args.arm in ("M2-no-provenance", "M2-td-pe-swap", "M2-dev30-teach-check")
    missing_source = paired and not sources
    full = copy(args)
    full.arm = "M2-v1.0"
    n_items = 0

    for item in items:
        entry, sample, gold = item
        evidence = runner.prepare_evidence(sample, args.gate_mode, gate, arm=args.arm)
        source = (sources or {}).get(entry["_key"])
        forced_anchor = None

        def call(stage, messages, validate, *, record=True):
            obj = surrogate(stage, messages)
            # Child arms replay the actual selected anchor, including a deliberate null.
            if stage == "M2-Teach" and paired and source is not None and args.arm != "M2-dev30-teach-check":
                obj.update(selected_anchor_qid=forced_anchor,
                           content=TEXT + (f"[{forced_anchor}]" if forced_anchor else ""))
            validate(obj)
            if record:
                row = counts[stage]
                row["calls"] += 1
                row["prompt_tokens"] += sum(len(enc.encode_ordinary(m["content"])) for m in messages)
                row["completion_tokens_proxy"] += len(enc.encode_ordinary(
                    json.dumps(obj, ensure_ascii=False, separators=(",", ":"))))
                row["completion_token_cap"] += runner.CAPS[stage]
            return obj

        if missing_source:
            if args.arm == "M2-dev30-teach-check":
                raise ValueError("dev30 teach check requires the frozen completed M2 source")
            source = runner.produce_item(full, item, evidence, lambda *a: call(*a, record=False))
        if paired:
            if source is None:
                raise ValueError("Incomplete paired source")
            forced_anchor = source["teach"]["selected_anchor_qid"]
            if args.arm == "M2-td-pe-swap":
                possible = (evidence["route"] not in runner.m2.BYPASS_LABELS
                            and bool(runner.m2.eligible_anchors(evidence)))
                conditional["swap_max"] += possible if missing_source else runner.eligible_source(source)
                if not runner.eligible_source(source):
                    continue
        n_items += 1
        runner.produce_item(args, item, evidence, call, source)
        if args.arm in runner.FULL_M2_ARMS:
            route = evidence["route"]
            routes[route] += 1
            choices = ((runner.m2.BYPASS_LABELS[route],) if route in runner.m2.BYPASS_LABELS
                       else runner.allowed_labels(evidence))
            conditional["diag_min"] += gold["diagnosis"] not in choices
            conditional["diag_max"] += any(label != gold["diagnosis"] for label in choices)

    totals = dict(sum((Counter(v) for v in counts.values()), Counter()))
    totals = {k: totals.get(k, 0) for k in fields}
    tutors = sum(v["calls"] for k, v in counts.items() if k not in JUDGE_STAGES)
    judges = totals["calls"] - tutors
    low = high = totals["calls"]
    cap_low = cap_high = totals["completion_token_cap"]
    n = len(items)
    if args.arm in ("B0", "R2", *runner.FULL_M2_ARMS):
        diag_bounds = ((conditional["diag_min"], conditional["diag_max"])
                       if args.arm in runner.FULL_M2_ARMS else (0, n))
        fixed = tutors + n
        memory_max = 0 if skip_task1 else sum(len(gold["memory"]) for _, _, gold in items)
        low, high = fixed + diag_bounds[0], fixed + diag_bounds[1] + memory_max
        tutor_budget = sum(v["completion_token_cap"] for k, v in counts.items() if k not in JUDGE_STAGES)
        cap_low = tutor_budget + (low - tutors) * runner.CAPS["teaching_judge"]
        cap_high = tutor_budget + (high - tutors) * runner.CAPS["teaching_judge"]
    elif args.arm == "M2-td-pe-swap" and missing_source:
        low, high = 0, 2 * conditional["swap_max"]
        cap_low, cap_high = 0, conditional["swap_max"] * (runner.CAPS["M2-Teach"] + runner.CAPS["teaching_judge"])
    warm = None
    if args.arm in ("R2", *runner.FULL_M2_ARMS) and not skip_task1:
        # Identical per-student R1 memory and the matching judge requests are reusable.
        shared = counts.get("R1", Counter()) + counts.get("memory_judge", Counter())
        warm = {k: v - shared[k] for k, v in totals.items()}
    metrics = sg.offline_report()["subsets"][args.split]
    return {"arm": args.arm, "split": args.split, "gate_mode": args.gate_mode,
            "tutor_model": args.tutor_model, "judge_model": args.judge_model,
            "tutor_reasoning_effort": getattr(args, "reasoning_effort", None),
            "judge_reasoning_effort": getattr(args, "judge_reasoning_effort", None),
            "json_mode": args.json_mode, "skip_task1": skip_task1,
            "items_in_split": n, "items_in_projection": n_items, "live_requests": 0,
            **({"routes": dict(routes)} if routes else {}),
            "source": ("synthetic full-arm outputs for planning only" if missing_source else
                       "completed paired source" if paired else "cold cache"),
            "tokenizer": "local o200k_base, message contents only; excludes provider framing and hidden reasoning",
            "basis": ("One accepted response per logical call. PE and the first offered anchor are fixed "
                      "budget surrogates. Matching skips, downstream prompt lengths, swap eligibility, "
                      "and actual output usage depend on future replies. Paired-arm budgets exclude the "
                      "separately listed full arm. R1 and identical memory judges can be shared across arms. "
                      "A paired teaching judge can also replay when the generated teaching text is identical. "
                      "Call ranges count logical requests before replay and retries."),
            "stages": dict(sorted(counts.items())), "projection": {
                **totals, "tutor_calls": tutors, "judge_calls": judges,
                "total_tokens_at_completion_cap": totals["prompt_tokens"] + totals["completion_token_cap"]},
            "possible_calls_before_retries": [low, high],
            "possible_completion_caps_before_retries": [cap_low, cap_high],
            "if_R1_and_memory_grades_already_cached": warm,
            "offline_scores": metrics}
