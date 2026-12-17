"""Verify the frozen dev60 slice offline, or run an explicitly approved tutor and judge."""
import argparse
from collections import Counter
from contextlib import contextmanager
from decimal import Decimal
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from unittest.mock import patch

if __name__ == "__main__" and os. environ.get("PYTHONHASHSEED") != "42":
    os. environ["PYTHONHASHSEED"] = "42"
    os.execv(sys.executable, [sys.executable, "-B", __file__, *sys.argv[1:]])
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1] / "third_party/LongTutor"
sys.path.insert(0, str(REPO / "scripts"))
import requests
import eval_ai_tutor as tutor
import compute_ai_tutor_eval_metrics as grader

from baseline_summary import SCORES, summarize
from baseline_transport import (CHATANYWHERE_BASE, OPENROUTER_BASE, MODELS, BearerAuth, CompletionTransport,
                                HaltRun, completion_url, metered_tokens, model_matches, require, strict_json,
                                verify_cap, write_line)

ENV_PATH = ROOT.parents[1] / ".local-config"
DEFAULT_TUTOR_CAP = 3000
JUDGE_CAP = 2500
COMMIT = "ba40af3b9e976f5960c42a15a645c0e9c3a7d718"
SLICE_HASHES = {
    "dev60.manifest.jsonl": "867877418aaaf107002b74e9fbec9001f50ba92646bee17060e91a455e0696f2",
    "dev60.features.jsonl": "c70f75dfb12507c487e34a2925ba89e8ac06656e7c71d5990c4d9918dd673a76",
    "dev60.tests.jsonl": "89ae20b2c9a026331e0528867bceab735a22e8fd5068c67620cc0c4417fd260c",
}
FROZEN = ROOT / "frozen"


def digest(messages):
    data = json.dumps(messages, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def preflight():
    head = subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip()
    require(head == COMMIT and subprocess.run(
        ["git", "-C", str(REPO), "diff", "--quiet", "HEAD", "--", "scripts"]).returncode == 0,
        "Unexpected upstream revision or changed official scripts")
    names = ["manifest", "features", "tests"]
    paths = [FROZEN / f"dev60.{name}.jsonl" for name in names]
    files = [p.read_bytes() for p in paths]
    batches = [[json.loads(line) for line in content.splitlines()] for content in files]
    require(all(len(batch) == 60 for batch in batches), "Frozen inputs must each have 60 records")
    seen = set()
    for entry, sample, gold in zip(*batches):
        key = entry["_key"]
        require(key not in seen and key == tutor._sample_key(sample) == gold["_key"],
                "Duplicate, unjoined or out-of-order frozen record")
        seen.add(key)
        require(len(tutor._extract_mem_queries_from_test_obj(gold)) == len(grader.MEM_TYPES) and
                all(isinstance(item.get("answer"), str) and item["answer"].strip() for item in gold["memory"])
                and gold["diagnosis"] in tutor.DIAGNOSES and gold["content"].strip(),
                "Missing gold evaluation field")
        messages = tutor.build_messages(*tutor._build_prompts(sample, gold))
        require(digest(messages) == entry["prompt_sha256"], "Prompt differs from frozen manifest")
    hashes = {path.name: hashlib.sha256(content).hexdigest() for path, content in zip(paths, files)}
    frozen_hashes = json.loads((ROOT / "prompt_stats.json").read_text())["slices"]["60"]["sha256"]
    require(hashes == frozen_hashes == SLICE_HASHES, "Frozen input hashes differ from the recorded slice")
    return list(zip(*batches)), hashes


def load_env(path, names=("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENROUTER_API_KEY")):
    """Load only supported settings, without shell evaluation or diagnostic values."""
    if all(name in os. environ for name in names) or not path.is_file():
        return
    with path.open(encoding="utf-8-sig") as file:
        for line_no, line in enumerate(file, 1):
            assignment = re.fullmatch(r"(?:export\s+)?(\w+)\s*=\s*(.*)", line.strip())
            if not assignment:
                continue
            name, raw = assignment.groups()
            if name not in names or name in os. environ:
                continue
            if raw.startswith(('"', "'")):
                quote = raw[0]
                quoted = re.fullmatch(rf"{quote}((?:[^{quote}\\]|\\.)*){quote}\s*(?:#.*)?", raw)
                require(quoted, f"Malformed quoted setting in dotenv on line {line_no}")
                value = re.sub(rf"\\([{quote}\\])", r"\1", quoted[1])
            else:
                value = re.split(r"(?:^|\s+)#", raw, maxsplit=1)[0].rstrip()
            os. environ[name] = value


def validate_tutor(obj, gold):
    queries = tutor._extract_mem_queries_from_test_obj(gold)
    require(isinstance(obj.get("diagnosis"), str) and tutor._validate_output(obj, queries) is None,
            "Invalid tutor schema")
    ids = [str(m.get("id") or f"Q{i}").strip().upper() for i, m in enumerate(obj["memory"], 1)]
    require(sorted(ids) == [f"Q{i}" for i in range(1, len(queries) + 1)]
            and all(isinstance(m["answer"], str) and m["answer"].strip() for m in obj["memory"])
            and obj["content"].strip() and obj["reason"].strip(), "Incomplete or duplicate tutor answers")


def validate_scores(scores, reason):
    require(isinstance(scores, dict)
            and all(type(scores.get(k)) is int and 1 <= scores[k] <= 5 for k in SCORES)
            and type(scores.get("overall_score")) in (int, float) and 1 <= scores["overall_score"] <= 5
            and isinstance(reason, str) and reason.strip(), "Invalid teaching judge scores or reason")


def validate_grade(row, pred, gold):
    flags = row.get("memory_correct")
    require(row.get("_key") == pred["_key"] == gold["_key"]
            and isinstance(flags, list) and len(flags) == len(grader.MEM_TYPES)
            and all(type(flag) is bool for flag in flags)
            and type(row.get("diagnosis_correct")) is bool
            and row.get("diagnosis_gold") == gold["diagnosis"] and row.get("diagnosis_pred") == pred["diagnosis"],
            "Invalid grade or grade/prediction join")
    require(all(flag or not grader._exact_match_memory(g, p)
                for flag, g, p in zip(flags, gold["memory"], pred["memory"]))
            and (row["diagnosis_correct"] or pred["diagnosis"] != gold["diagnosis"]),
            "Grade conflicts with an exact match")
    require(type(row.get("rouge_l")) in (int, float) and 0 <= row["rouge_l"] <= 1, "Invalid grade ROUGE-L")
    validate_scores(row.get("content_scores"), row.get("content_reason"))


def jsonl_rows(path):
    if not path.exists():
        return
    with path.open("rb") as file:
        for n, line in enumerate(file, 1):
            try:
                row = strict_json(line)
            except ValueError:
                raise HaltRun(f"Invalid JSON in {path.name} on line {n}") from None
            require(isinstance(row, dict), f"Expected an object in {path.name} on line {n}")
            yield row


def keyed_rows(path):
    rows = {}
    for row in jsonl_rows(path):
        key = row.get("_key")
        require(isinstance(key, str) and key and key not in rows, f"Invalid or duplicate _key in {path.name}")
        rows[key] = row
    return rows


def completed_keys(run, items):
    predictions = keyed_rows(run / "predictions.jsonl")
    grades = keyed_rows(run / "grades.jsonl")
    golds = {entry["_key"]: gold for entry, _, gold in items}
    require(predictions.keys() == grades.keys(), "Unpaired prediction/grade keys; inspect run before resuming")
    require(predictions.keys() <= golds.keys(), "Run contains a key outside the requested frozen prefix")
    for key, pred in predictions.items():
        gold = golds[key]
        validate_tutor(pred, gold)
        require([m.get("id") for m in pred["memory"]] == ["Q1", "Q2", "Q3"], "Unaligned prediction memory")
        validate_grade(grades[key], pred, gold)
    return set(predictions)


def run_items(transport, items, run, protocol):
    tutor_model, judge_model = protocol["tutor"], protocol["judge"]
    tutor_cap = protocol["tutor_output_cap"]
    tutor_cfg = tutor.RunConfig(FROZEN / "dev60.features.jsonl", FROZEN / "dev60.tests.jsonl",
                                run / "predictions.jsonl", tutor_model, 0.0, tutor_cap, len(items), False, False, 1)
    judge_cfg = grader.GradeConfig(judge_model, 0.0, JUDGE_CAP, 1, False)
    for entry, sample, gold in items:
        calls = Counter()

        def completion(*, messages, model, temperature, max_completion_tokens, **_):
            try:
                require(model in (tutor_model, judge_model), "Unexpected model requested by upstream")
                role = "tutor" if model == tutor_model else "judge"
                cap, max_calls = (tutor_cap, 1) if role == "tutor" else (JUDGE_CAP, 5)
                calls[role] += 1
                require(calls[role] <= max_calls and temperature == 0 and max_completion_tokens == cap,
                        "Unexpected repeat request or generation parameters")
                payload = {"model": model, "messages": messages, "temperature": 0.0, "max_tokens": cap,
                           "response_format": {"type": "json_object"}}
                if protocol["provider"] == "openrouter":
                    payload.update(transforms=[], provider={"allow_fallbacks": False, "require_parameters": True})

                def validate(obj):
                    if role == "tutor":
                        validate_tutor(obj, gold)
                    elif messages[-1]["content"].startswith("TASK:"):
                        require(type(obj.get("match")) is bool, "Invalid semantic judge Boolean")
                    else:
                        validate_scores(obj, obj.get("reason"))

                return transport.complete(entry["_key"], role, digest(messages), payload, validate)
            except Exception as exc:
                # The release otherwise converts judge exceptions to plausible-looking scores.
                raise HaltRun(f"Request or reply failed ({type(exc).__name__})") from None

        with patch.object(tutor, "chat_completion_with_retry", completion), \
             patch.object(grader, "chat_completion_with_retry", completion):
            pred = tutor.process_one_sample(tutor_cfg, sample, gold)
            row = grader._process_one_sample(key=entry["_key"], pred=pred, gold=gold, grade_cfg=judge_cfg)
        validate_grade(row, pred, gold)
        # Both are appended only after grading. A crash between appends fails the resume join.
        write_line(run / "predictions.jsonl", pred)
        write_line(run / "grades.jsonl", row)


def write_json(path, obj):
    data = (json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    if path.exists() and path.read_bytes() == data:
        return
    temp = path.with_suffix(".tmp")
    temp.write_bytes(data)
    temp.replace(path)


@contextmanager
def locked_directory(run, resume):
    try:
        run.mkdir(parents=True)
        fresh = True
    except FileExistsError:
        require(resume and run.is_dir(), "Run directory already exists; use --resume to continue it")
        fresh = False
    fd = os.open(run, os.O_RDONLY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise HaltRun("Another invocation is using this run directory") from None
        yield fresh
    finally:
        os.close(fd)


def read_protocol(path, expected):
    try:
        protocol = strict_json(path.read_bytes())
    except (OSError, ValueError):
        raise HaltRun("Missing or invalid protocol.json") from None
    require(isinstance(protocol, dict), "Invalid protocol.json")
    for key, value in expected.items():
        require(json.dumps(protocol.get(key), sort_keys=True) == json.dumps(value, sort_keys=True),
                f"Resume protocol mismatch ({key})")
    elapsed = protocol.setdefault("elapsed_seconds", 0)
    require(type(elapsed) in (int, float) and math.isfinite(elapsed) and elapsed >= 0, "Invalid protocol elapsed time")
    return protocol


def read_ledger(run, items, protocol, done):
    ledger = list(jsonl_rows(run / "requests.jsonl"))
    tutor_prompts = {entry["_key"]: entry["prompt_sha256"] for entry, _, _ in items}
    used = 0
    elapsed = protocol["elapsed_seconds"]
    recorded = {"tutor": set(), "judge": set()}
    for row in ledger:
        role, key = row.get("role"), row.get("_key")
        require(role in ("tutor", "judge") and row.get("requested") == protocol[role]
                and isinstance(key, str) and key in tutor_prompts
                and isinstance(row.get("prompt_sha256"), str) and "http_status" in row
                and type(row.get("valid")) is bool, "Invalid request ledger identity")
        if role == "tutor":
            require(row["prompt_sha256"] == tutor_prompts[key], "Tutor request differs from frozen prompt")
        used += metered_tokens(row)
        if row["valid"]:
            require(row["http_status"] == 200 and row.get("finish_reason") == "stop"
                    and isinstance(row.get("content"), str)
                    and model_matches(protocol["provider"], row["requested"], row.get("model")),
                    "Missing or invalid completion provenance")
            recorded[role].add(key)
        # Recover active time through the last durable attempt if an earlier process was killed.
        seconds = row.get("elapsed_seconds", 0)
        require(type(seconds) in (int, float) and math.isfinite(seconds) and seconds >= 0,
                "Invalid request ledger elapsed time")
        elapsed = max(elapsed, seconds)
    require(all(done <= keys for keys in recorded.values()), "Missing request provenance for a completed item")
    return ledger, used, elapsed


def execute(args, items, hashes):
    def slug(model):
        return re.sub(r"[/:]", "-", model)

    effort = f"-effort-{args.tutor_reasoning_effort}" if args.tutor_reasoning_effort else ""
    run = args.run_dir or ROOT / "runs" / f"dev60-{slug(args.approve_tutor)}{effort}__judge-{slug(args.approve_judge)}"
    expected = {"commit": COMMIT, "slice_seed": 42, "python_hash_seed": 42, "provider": args.provider,
                "tutor": args.approve_tutor, "judge": args.approve_judge, "inputs_sha256": hashes,
                "tutor_reasoning_effort": args.tutor_reasoning_effort,
                "temperature": 0.0, "tutor_output_cap": args.tutor_max_tokens, "judge_output_cap": JUDGE_CAP}
    with locked_directory(run, args.resume) as fresh:
        protocol_path = run / "protocol.json"
        if fresh:
            protocol = dict(expected, elapsed_seconds=0)
            write_json(protocol_path, protocol)
        else:
            protocol = read_protocol(protocol_path, expected)

        done = completed_keys(run, items)
        pending = [item for item in items if item[0]["_key"] not in done]
        ledger, used, previous = read_ledger(run, items, protocol, done)
        target_keys = {entry["_key"] for entry, _, _ in items}
        marker = run / "PARTIAL"
        complete = run / "COMPLETE"
        if pending:
            marker.write_text(f"Target: first {len(items)} frozen items. See requests.jsonl for progress.\n")
            complete.unlink(missing_ok=True)
            (run / "summary.json").unlink(missing_ok=True)
            start = time.monotonic()
            protocol["budget_usd"] = str(args.budget_usd) if args.budget_usd else None
            protocol.setdefault("invocations", []).append({
                "limit": args.limit, "max_tutor_calls": args.max_tutor_calls, "max_judge_calls": args.max_judge_calls,
                "max_total_tokens": args.max_total_tokens, "retries": args.retries, "budget_usd": protocol["budget_usd"],
            })
            write_json(protocol_path, protocol)
            try:
                require(used <= args.max_total_tokens, "Cumulative token cap exceeded")
                if args.provider == "chatanywhere":
                    key_name = "OPENAI_API_KEY"
                    load_env(ENV_PATH, (key_name, "OPENAI_BASE_URL"))
                    base = os. environ.get("OPENAI_BASE_URL") or CHATANYWHERE_BASE
                else:
                    key_name = "OPENROUTER_API_KEY"
                    load_env(ENV_PATH, (key_name,))
                    base = OPENROUTER_BASE
                key = os. environ.get(key_name)
                require(key and key.strip(), f"{key_name} is absent")
                with requests.Session() as client:
                    client.trust_env = True
                    client.auth = BearerAuth(key)
                    transport = CompletionTransport(client, completion_url(base), run, args, ledger, used, previous - start)
                    if args.provider == "openrouter" and args.budget_usd is not None:
                        verify_cap(client, args.budget_usd)
                    run_items(transport, pending, run, protocol)
            finally:
                protocol["elapsed_seconds"] = previous + (time.monotonic() - start)
                write_json(protocol_path, protocol)
            require(completed_keys(run, items) == target_keys, "Incomplete target prefix")
        elif previous > protocol["elapsed_seconds"]:
            protocol["elapsed_seconds"] = previous
            write_json(protocol_path, protocol)
        summary = summarize(run, items, FROZEN / "dev60.tests.jsonl", protocol["elapsed_seconds"])
        write_json(run / "summary.json", summary)
        if not complete.exists():
            complete.write_text(f"Graded {len(items)} frozen items. See summary.json.\n")
        marker.unlink(missing_ok=True)
        print(f"Completed {run / 'summary.json'}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--execute", action="store_true", help="enable explicitly approved model calls")
    ap.add_argument("--provider", choices=MODELS, default="chatanywhere")
    for role in ("tutor", "judge"):
        choices = sorted({m for options in MODELS.values() for m in options[role]})
        ap.add_argument(f"--approve-{role}", choices=choices)
    ap.add_argument("--budget-usd", type=Decimal, help="verify a non-resetting OpenRouter key cap before inference")
    ap.add_argument("--limit", type=int, default=60, help="target the first 1–60 frozen samples")
    ap.add_argument("--tutor-reasoning-effort", choices=["minimal", "low", "medium", "high"])
    ap.add_argument("--tutor-max-tokens", type=int, default=DEFAULT_TUTOR_CAP)
    ap.add_argument("--run-dir", type=Path)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--max-tutor-calls", type=int, help="HTTP attempts per invocation (default: limit)")
    ap.add_argument("--max-judge-calls", type=int, help="HTTP attempts per invocation (default: 5 × limit)")
    ap.add_argument("--max-total-tokens", type=int, default=2_500_000, help="cumulative across all stages")
    ap.add_argument("--retries", type=int, default=2, help="extra attempts on transient transport failures only")
    args = ap.parse_args(argv)
    require(1 <= args.limit <= 60, "--limit must be between 1 and 60")
    require(3000 <= args.tutor_max_tokens <= 16384, "--tutor-max-tokens must be between 3000 and 16384")
    if args.max_tutor_calls is None:
        args.max_tutor_calls = args.limit
    if args.max_judge_calls is None:
        args.max_judge_calls = 5 * args.limit
    require(min(args.max_tutor_calls, args.max_judge_calls, args.max_total_tokens, args.retries) >= 0,
            "Request caps and retries must be nonnegative")
    if args.execute:
        approved = MODELS[args.provider]
        require(args.approve_tutor in approved["tutor"] and args.approve_judge in approved["judge"],
                "Execution requires explicit --approve-tutor and --approve-judge for the selected provider")
        require(args.budget_usd is None or (args.provider == "openrouter" and args.budget_usd.is_finite()
                and args.budget_usd > 0), "--budget-usd requires OpenRouter and a positive finite amount")
    items, hashes = preflight()
    print(f"Verified {len(items)} frozen joined records and prompt hashes, commit {COMMIT}")
    if args.execute:
        execute(args, items[:args.limit], hashes)
    else:
        print("Dry run completed. Model requests: 0")


if __name__ == "__main__":
    try:
        main()
    except HaltRun as exc:
        sys.exit(f"Stopped: {exc}")
    except Exception as exc:
        sys.exit(f"Stopped: {type(exc).__name__}")
