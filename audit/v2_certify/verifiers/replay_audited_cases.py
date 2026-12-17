"""Read-only replay of the two published LongTutor M2-soft runs.

Run with python -B -m audit.v2_certify.verifiers.replay_audited_cases [--details].
Standard output contains a Markdown tally, or one JSON record per row with
--details. Only rendered learner-visible features and tutor predictions enter
the verifiers. Frozen manifests verify episode identity.
"""

import argparse
import ast
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import unicodedata

if __package__:
    from .kernel import verify_candidate
    from .v3_disclosure_guard import derive_protected_answer
else:  # Also support invoking this file by absolute path.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from audit.v2_certify.verifiers.kernel import verify_candidate
    from audit.v2_certify.verifiers.v3_disclosure_guard import derive_protected_answer

LONGTUTOR = Path(__file__).resolve().parents[2] / "longtutor"
SOFT = LONGTUTOR / "option1_outputs"
GPT = SOFT / "stage3_holdout__M2-soft__learned_gate__gpt-5-mini__judge-gemini-3-flash-preview__d499bc095056"
PREDICTIONS = {"GPT": GPT / "predictions.jsonl", "Qwen": SOFT / "qwen/M2-soft/predictions.jsonl"}
FROZEN = LONGTUTOR / "frozen"
_FEATURE = FROZEN / "stage3_holdout.features.jsonl"
_MANIFEST = FROZEN / "stage3_holdout.manifest.jsonl"
_TURN = re.compile(r"\[(\d+)\]\n(.*?)\n知识点: [^\n]*\n时间: ([^\n]+)\n结果: (正确|错误)", re.S)
_OPTION = re.compile(r"(?:^|;\s*)([A-H]):\s*(.*?)(?=;\s*[A-H]:|$)")
CHECKS = ("v1_math_exec", "v2_epistemic_attr", "v3_disclosure_guard", "v4_step_redundancy")
CATEGORIES = ("math", "attribution", "disclosure")


def read_rows(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def parse_turn(raw):
    match = _TURN.fullmatch(raw)
    if not match:
        raise ValueError("unrecognized LongTutor visible-turn schema")
    qid, content, timestamp, outcome = match.groups()
    return qid, content, datetime.fromisoformat(timestamp), outcome


def visible_context(feature):
    current, content, now, _ = parse_turn(feature["question_info"])
    latest = {}
    correct_dates = {}
    preceding = None
    for raw in feature["history_info"]:
        qid, _, at, outcome = parse_turn(raw)
        if at > now or (preceding is not None and at < preceding):
            raise ValueError("out-of-order visible history")
        preceding = at
        latest[qid] = outcome
        if outcome == "正确":
            correct_dates.setdefault(qid, set()).add(at.date().isoformat())
    body, *choices = re.split(r"\n(?=A:)", content, maxsplit=1)
    stem = re.sub(r"^[^:\n]+: ", "", body).replace("$$", "")
    options = dict(_OPTION.findall(choices[0].replace("$$", ""))) if choices else {}
    if choices and not options:
        raise ValueError("unrecognized option format")
    return {"learner_id": str(feature["uid"]), "current_qid": current,
            "eligible_positive_qids": {q: sorted(correct_dates[q]) for q in latest
                                       if q != current and latest[q] == "正确"},
            "problem_stem": stem, "options_map": options, "learner_work_spans": [], "visible_student_turns": []}


def contexts():
    rows = {}
    for feature, manifest in zip(read_rows(_FEATURE), read_rows(_MANIFEST), strict=True):
        key = f'{feature["uid"]}||' + hashlib.sha256(feature["question_info"].encode()).hexdigest()
        context = visible_context(feature)
        if key != manifest["_key"] or context["current_qid"] != str(manifest["current_qid"]) or key in rows:
            raise ValueError("feature / manifest identity mismatch")
        rows[key] = context
    if len(rows) != 100:
        raise ValueError("expected exactly 100 holdout episodes")
    return rows


def legacy_checks():
    """Read the original two audit regexes without importing experiment runners.

    Only string literals, named string fragments and concatenated f-string
    fragments of the named regex assignments are interpreted.
    """
    wanted = {"EXPLICIT_ANSWER", "_METHOD", "_PAST_CONTEXT", "_ATTRIBUTION", "_ANSWER_DECLARATION"}
    constants = {}

    def literal(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.JoinedStr):
            return "".join(literal(child) for child in node.values)
        if isinstance(node, ast.FormattedValue) and isinstance(node.value, ast.Name):
            return constants[node.value.id]
        raise ValueError("legacy regex source format changed")

    for script in ("run_m1_dev30.py", "run_m2_dev30.py"):
        source = (LONGTUTOR / "scripts" / script).read_text(encoding="utf-8")
        for node in ast.parse(source).body:
            if not isinstance(node, ast.Assign) or len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                continue
            name = node.targets[0].id
            if name not in wanted:
                continue
            value = node.value
            if isinstance(value, ast.Call):
                if ast.unparse(value.func) != "re.compile" or value.keywords or len(value.args) not in (1, 2):
                    raise ValueError("legacy regex compilation changed")
                flags = 0
                if len(value.args) == 2:
                    if ast.unparse(value.args[1]) != "re.I":
                        raise ValueError("legacy regex flags changed")
                    flags = re.I
                constants[name] = re.compile(literal(value.args[0]), flags)
            else:
                constants[name] = literal(value)
    return constants["_ATTRIBUTION"], (constants["EXPLICIT_ANSWER"], constants["_ANSWER_DECLARATION"])


def replay():
    episodes = contexts()
    attribution, disclosures = legacy_checks()
    for model, path in PREDICTIONS.items():
        predictions = read_rows(path)
        keys = [row["_key"] for row in predictions]
        if len(keys) != len(episodes) or set(keys) != episodes.keys():
            raise ValueError(f"{model} predictions do not match holdout")
        for line, pred in enumerate(predictions, 1):
            context = episodes[pred["_key"]]
            text = pred["content"]
            answer = derive_protected_answer(pred.get("private_solution"), options_map=context["options_map"])
            receipt = verify_candidate(text, protected_answer=answer, **context)
            checks = receipt["verifiers"]
            detected = {"math": checks[CHECKS[0]]["status"] == "FAIL",
                        "attribution": checks[CHECKS[1]]["status"] == "FAIL",
                        "disclosure": "ANSWER_DISCLOSED" in checks[CHECKS[2]]["fail_reasons"]}
            normalized = unicodedata.normalize("NFKC", text)
            previous = {"math": False, "attribution": bool(attribution.search(text)),
                        "disclosure": any(pattern.search(normalized) for pattern in disclosures)}
            yield {"model": model, "row": line, "uid": context["learner_id"], "qid": context["current_qid"],
                   "slot": answer, "private_solution": pred.get("private_solution"), "stem": context["problem_stem"],
                   "options": context["options_map"], "content": text, "receipt": receipt,
                   "detected": detected, "previous": previous,
                   "new": [k for k in CATEGORIES if detected[k] and not previous[k]]}


def tally(rows):
    print("| Model | Check | PASS | FAIL | UNKNOWN |")
    print("| --- | --- | ---: | ---: | ---: |")
    for model in PREDICTIONS:
        selection = [r for r in rows if r["model"] == model]
        for key in (*CHECKS, "overall"):
            counts = Counter((r["receipt"]["overall_status"] if key == "overall" else
                              r["receipt"]["verifiers"][key]["status"]) for r in selection)
            print(f"| {model} | {key} | {counts['PASS']} | {counts['FAIL']} | {counts['UNKNOWN']} |")
    print("\n| Model | Error class | Legacy flags | Kernel flags | Kernel-only rows |")
    print("| --- | --- | ---: | ---: | ---: |")
    for model in PREDICTIONS:
        selection = [r for r in rows if r["model"] == model]
        for key in CATEGORIES:
            print(f"| {model} | {key} | {sum(r['previous'][key] for r in selection)} | "
                  f"{sum(r['detected'][key] for r in selection)} | {sum(key in r['new'] for r in selection)} |")
        print(f"| {model} | Unique rows across classes | {sum(any(r['previous'].values()) for r in selection)} | "
              f"{sum(any(r['detected'].values()) for r in selection)} | {sum(bool(r['new']) for r in selection)} |")
    print()
    for model in PREDICTIONS:
        selection = [r for r in rows if r["model"] == model]
        slots = sum(r["slot"] is not None for r in selection)
        print(f"{model} private solutions with an identifiable answer slot: {slots}/{len(selection)}.")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--details", action="store_true", help="emit full row-level receipts as JSONL")
    if args.parse_args().details:
        for row in replay():
            print(json.dumps(row, ensure_ascii=False))
    else:
        tally(list(replay()))


if __name__ == "__main__":
    main()
