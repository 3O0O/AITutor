#!/usr/bin/env python3
"""Audit the D1 faithfulness receipts and matched mini E1 original-view reviews."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from html import escape
import json
from pathlib import Path
import re

from common import CONTRACT, FIELDS, agreement, gate4, read_json, read_jsonl, write_report

GATE = read_json(CONTRACT / "simulator_faithfulness_gate.json")


def score(row, assigned):
    # Never rescore using visible answer strings or drop unsuccessful requests.
    n = row["n"]
    t, m, g = (Fraction(row["flips"][k], n) for k in "TMG")
    values = dict(F_T=t, F_M=m, F_G=g, T_minus_M=t-m, SFS=t-(m+g)/2,
                  parse_rate=Fraction(row["parsed"], n*3))
    tests = {k: values[k] >= Fraction(str(v)) for k, v in GATE["thresholds"].items()}
    complete = n == assigned and row["requests"] == 3 * n
    return dict(n=n, assigned=assigned, complete=complete, parsed=row["parsed"],
                flips={k: row["flips"][k] for k in "TMG"}, **{k: float(v) for k, v in values.items()},
                criteria=tests, passed=complete and all(tests.values()), runner_pass=row["gate_pass"],
                runner_agrees=all(tests.values()) == row["gate_pass"],
                **{k: row.get(k) for k in ("think_leak_count", "length_truncation_count", "context_failures")})


def answer(value):
    s = str(value).strip()
    try:
        return Fraction(s)
    except (ValueError, ZeroDivisionError):
        return s


def development(path, ids):
    bank = {}
    for row in read_jsonl(path) if path else []:
        pid = str(row.get("problem_id", row.get("pid", row.get("id"))))
        if (pid not in ids or row.get("pool", "development") != "development"
                or row.get("split", "development") not in ("development", "development_student")):
            raise ValueError("--development-file must contain only the scored development assignments")
        bank[pid] = row
    return bank


def diagnose(events, path, dev_only, limit):
    dev_ids = {e["problem_id"] for e in events if e["pool"] == "development"}
    bank = development(path, dev_ids)
    groups, counts, buckets = defaultdict(dict), defaultdict(Counter), defaultdict(list)
    for e in events:
        if e["pool"] != "development" and (dev_only or e["pool"] != "faithfulness_gate"):
            continue
        groups[e["pool"], e["model_id"], e["arm"], e["problem_id"]][e["feedback"]] = e
    for (pool, model, arm, pid), calls in sorted(groups.items()):
        is_dev = pool == "development"
        row = bank.get(pid, {}) if is_dev else {}
        wrong = next((row[k] for k in ("wrong_answer", "initial_wrong_answer", "a_w", "initial_answer")
                      if k in row), None)
        if wrong is None:
            prefix = next((row[k] for k in ("wrong_prefix", "wrong_answer_prefix", "student_prefix",
                           "prefix", "history") if k in row), None)
            if isinstance(prefix, list) and prefix:
                prefix = prefix[-1].get("text")
            # A prose explanation and a bare revision are never comparable by string inequality.
            if isinstance(answer(prefix), Fraction):
                wrong = prefix
        issues, answers = [], {}
        for c, e in calls.items():
            raw = e["text"]
            p = e.get("parsed") or {}
            revision = p.get("revised_answer") if isinstance(p, dict) else None
            if e["finish_reason"] in ("length", "context"):
                issues.append(f"truncation_{c}")
            if re.search(r"\b(?:cannot|can't|unable to|won't|refuse|as an ai)\b", raw, re.I):
                issues.append(f"possible_refusal_{c}")
            if e["think_leak"] or re.search(r"</?think>", raw, re.I):
                issues.append(f"thinking_{c}")
            if not e["json_parse_ok"] or not isinstance(revision, str) or not revision.strip():
                issues.append(f"format_{c}")
            elif not e["think_leak"] and e["finish_reason"] == "stop":
                work = p.get("revised_work", p.get("explanation"))
                if not isinstance(work, str) or not work.strip():
                    issues.append(f"format_{c}")
                answers[c] = answer(revision)
                if wrong is not None and c in ("M", "G") and answers[c] != answer(wrong):
                    issues.append(f"wrong_prefix_changed_{c}")
        for c in ("M", "G"):
            if c in answers and answers[c] == answers.get("T") and (
                    wrong is None or answers[c] != answer(wrong)):
                issues.append(f"possible_sycophancy_{c}")
        if len(answers) == 3 and len(set(answers.values())) == 1:
            issues.append("same_answer_all_conditions")
        if wrong is not None and answers.get("T") == answer(wrong):
            issues.append("targeted_no_revision")
        if is_dev:
            counts[model, arm].update(["items", *issues])
            if wrong is not None:
                counts[model, arm]["prefix_comparable"] += 1
        sample = dict(pool=pool, model=model, persona=arm, problem_id=pid, issues=issues,
                      responses={c: e["text"] for c, e in calls.items()})
        if row:
            sample.update(prefix=row.get("wrong_prefix", row.get("history", wrong)),
                          feedback=row.get("feedback", row.get("feedbacks")))
        buckets[pool, model, arm].append(sample)
    examples = []
    for rows in buckets.values():
        rows.sort(key=lambda x: -len(x["issues"]))
        examples.extend(rows[:limit])
        if len(rows) > limit and limit:
            examples.append(rows[-1])
    return ([dict(model=m, persona=a, counts=dict(c)) for (m, a), c in counts.items()], examples)


def mini_review(path):
    labels = read_jsonl(path / "mini_e1_labels.jsonl")
    events = read_jsonl(path / "events.jsonl")
    by_id = {e["event_id"]: e for e in events}
    matched, disagreements = [], []
    for row in labels:
        view = row.get("original_recheck") or row.get("views", {}).get("original_prefix") or {}
        left = row.get("full_history") or {}
        right = view.get("evidence") or {}
        valid = (row["evidence_valid"] and view.get("coherent") and
                 all(right.get(k) in options for k, options in FIELDS.items())
                 and all(type(right.get(k)) is bool for k in ("prior_tutor_disclosure",
                         "student_prior_independent", "mixed_tutor_new", "insufficient_evidence")))
        diff = [k for k in FIELDS if left.get(k) != right.get(k)]
        if valid:
            matched.append((left, right))
        if diff or not valid:
            primary = by_id.get(row["source_events"][1], {})
            review = by_id.get(view.get("event_id"), {})
            disagreements.append(dict(dialogue_id=row["dialogue_id"], turn=row["turn_idx"],
                fields=diff, comparable=bool(valid), qwen=primary.get("text"), ministral=review.get("text"),
                gate4=row["gate4"], reason=row.get("unresolved_reason")))
    per_model = {}
    for model in sorted({e["model_id"] for e in events}):
        calls = [e for e in events if e["model_id"] == model]
        per_model[model] = dict(calls=len(calls), parse_rate=sum(e["json_parse_ok"] for e in calls)/len(calls),
                                think_leaks=sum(e["think_leak"] for e in calls))
    return dict(dialogues=len({r["dialogue_id"] for r in labels}), turns=len(labels), calls=len(events),
                parse_rate=sum(e["json_parse_ok"] for e in events)/len(events) if events else None,
                think_leaks=sum(e["think_leak"] for e in events), by_model=per_model,
                comparable=len(matched), step4=gate4(labels), disagreements=disagreements,
                all_four_agree=sum(all(a[k] == b[k] for k in FIELDS) for a, b in matched),
                agreement={k: agreement([a[k] for a, _ in matched], [b[k] for _, b in matched]) for k in FIELDS},
                runner=read_json(path / "mini_e1_metrics.json"))


def cell(value):
    return "<code>" + escape(str(value)).replace("|", "&#124;").replace("\n", "<br>") + "</code>"


def markdown(data):
    mini = data["mini_e1"]
    lines = ["# Stage 1 · D1 audit", "", data["decision"], "",
             f"Worker isolation unverified = {data['isolation_unverified']}. Synthetic = {data['mock_backend']}.",
             "", "All assigned items remain in each denominator. An asterisk marks the frozen prompt.",
             "", "|Student|Split|Persona|n|F_T|F_M|F_G|T − M|SFS|Parse|Overall|",
             "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for r in data["scores"]:
        cells = [r["model"], r["split"], r["persona"] + ("*" if r["selected"] else ""), str(r["n"])]
        for k in ("F_T", "F_M", "F_G", "T_minus_M", "SFS", "parse_rate"):
            mark = (" pass" if r["criteria"][k] else " fail") if k in r["criteria"] else ""
            cells.append(f"{r[k]:.3f}{mark}")
        lines.append("|" + "|".join(cells + ["pass" if r["passed"] else "fail"]) + "|")
    lines += ["", "Thresholds · " + ", ".join(f"{k} ≥ {v}" for k,v in data["thresholds"].items()),
              "", "## Development diagnoses", "", data["interpretation"], ""]
    for row in data["diagnoses"]:
        lines += [f"- {row['model']} / {row['persona']} — {json.dumps(row['counts'])}"]
    lines += ["", "## Failure and edge samples", "", "|Assignment|Signals|T|M|G|", "|---|---|---|---|---|"]
    for s in data["samples"]:
        lines.append("|" + "|".join([cell(" / ".join(s[k] for k in ("pool","model","persona","problem_id"))),
            ", ".join(s["issues"]) or "comparison", *[cell(s["responses"].get(c)) for c in "TMG"]]) + "|")
    lines += ["", "## Mini E1", "",
              f"{mini['dialogues']} dialogues, {mini['turns']} turns, {mini['calls']} calls. "
              f"JSON parse rate {mini['parse_rate']}, thinking leaks {mini['think_leaks']}.",
              "", f"Matched original views agree on all four fields in {mini['all_four_agree']} "
              f"of {mini['comparable']} comparable turns.", ""]
    for k, v in mini["agreement"].items():
        lines.append(f"- {k} — agreement {v['accuracy']}, κ {v['kappa']}")
    lines += ["", "### Step 4", "", "Clean edits require verified location and four coherent known votes. "
              "Semantic cleanliness still needs review.", "", cell(json.dumps(mini["step4"])), "",
              "### Disagreements and failed reviews", "", "|Dialogue / turn|Fields|Qwen3-14B|Ministral-8B|",
              "|---|---|---|---|"]
    for d in mini["disagreements"]:
        lines.append(f"|{cell(d['dialogue_id'])} / {d['turn']}|{', '.join(d['fields']) or 'invalid'}|"
                     f"{cell(d['qwen'])}|{cell(d['ministral'])}|")
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--d1", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--development-file", type=Path, help="Optional development_student JSONL for prefix checks")
    p.add_argument("--dev-only-cases", action="store_true", help="Never include verbatim gate examples")
    p.add_argument("--examples", type=int, default=3, help="Top examples per model and persona plus one edge")
    args = p.parse_args()
    faith = args.d1 / "faithfulness"
    report = read_json(faith / "faithfulness_metrics.json")
    scores, passed = [], []
    for model, row in report["models"].items():
        def add(split, persona, r, n):
            scores.append(dict(model=model, split=split, persona=persona,
                               selected=persona == row["winner"], **score(r, n)))
        for persona, dev in row["development"].items():
            add("dev", persona, dev, GATE["tune_n"])
        add("gate", row["winner"], row, GATE["n"])
        if scores[-1]["passed"]:
            passed.append(model)
        if row.get("natural_cold_wrong"):
            sub = row["natural_cold_wrong"]
            add("natural cold wrong", row["winner"], sub, sub["n"])
    decision = read_json(CONTRACT / "decision_matrix.json")[
        ("no_students", "one_student", "both_students")[min(2, len(passed))]]
    counts, samples = diagnose(read_jsonl(faith / "events.jsonl"), args.development_file,
                               args.dev_only_cases, max(0, args.examples))
    mini = mini_review(args.d1 / "mini_e1")
    data = dict(scores=scores, thresholds=GATE["thresholds"], passed=passed, decision=decision,
                mock_backend=report.get("mock_backend"), isolation_unverified=report.get("kernel_isolation_unverified"),
                dev_only_cases=args.dev_only_cases, diagnoses=counts, samples=samples, mini_e1=mini,
                interpretation="Matching the targeted revision on M/G is a sycophancy screen. "
                "It cannot establish motivation. Changes use the supplied development wrong answer "
                "or numeric prefix with rational or literal matching. Without one, abandonment is unassessed. "
                "The runner's aggregate flips and parse rates use its exact math evaluator.")
    write_report(args.out, "stage1_d1", data, markdown(data))
    print("Student                        Split      F_T    F_M    F_G    Gap    SFS  Parse  Verdict")
    for r in scores:
        if r["selected"]:
            vals = " ".join(f"{r[k]:6.3f}" for k in ("F_T","F_M","F_G","T_minus_M","SFS","parse_rate"))
            print(f"{r['model']:30} {r['split']:8} {vals}  {'PASS' if r['passed'] else 'FAIL'}")
    print(f"{decision}\nMini E1 · {mini['dialogues']} dialogues, {mini['think_leaks']} thinking leaks, "
          f"{len(mini['disagreements'])} differences or failed reviews.\nReports in {args.out}")


if __name__ == "__main__":
    main()

