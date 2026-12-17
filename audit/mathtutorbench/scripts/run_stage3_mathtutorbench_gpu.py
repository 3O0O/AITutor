#!/usr/bin/env python3
"""Run a frozen three-arm MathTutorBench evaluation with a local HF model or chat API.

Dry-run, API generation and deterministic scoring work with the standard library.
Local inference and the independent reward phase use offline Transformers snapshots.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import fcntl
from fractions import Fraction
import gc
import hashlib
import html
from http.client import IncompleteRead
import json
import math
import os
from pathlib import Path
import random
import re
import ssl
import sys
from tempfile import NamedTemporaryFile
import time
import urllib.error
import urllib.request


# Set before importing Transformers or huggingface_hub, including during dry-run.
os. environ["HF_HUB_OFFLINE"] = "1"
os. environ["TRANSFORMERS_OFFLINE"] = "1"
os. environ["HF_HUB_DISABLE_TELEMETRY"] = "1"


AUDIT = Path(__file__).resolve().parents[1]
DATA = AUDIT / "data"
UPSTREAM = AUDIT.parents[1] / "third_party" / "MathTutorBench"
FROZEN_MODEL = "Qwen/Qwen2.5-Math-7B-Instruct"
DEFAULT_HF_MODEL = "Qwen/Qwen2.5-7B-Instruct"
DEFAULT_API_MODEL = "gpt-5-mini"
DEFAULT_BASE_URL = "https://provider.invalid/v1"
SEED = 1729
REQUESTS_SHA256 = "806148341773cde6e99e3425da0b8d6a166231b7b2fb8221e8a223503b07d3c7"
KEY_SHA256 = "1a057018f07efdc69909a0b42a8422c2893f117931eb71103319f761c83623bf"
PILOT_SHA256 = "af5d741730731f45998ca4faccb790097e6e29d5e302280694e423e16aff8214"
ARMS = ("direct", "m2_prompt_only", "m2_structured")
LOCATION = "mistake_location"
BRIDGES = {"scaffolding_generation": "mathdial_bridge",
           "scaffolding_generation_hard": "mathdial_bridge_hard"}
TASK_FILTERS = {"all": (LOCATION, *BRIDGES), "scaffolding_only": tuple(BRIDGES), "location_only": (LOCATION,)}
DATASETS = {
    "pilot72": dict(prefix="pilot", seed=SEED, units_per_task={LOCATION: 40, **dict.fromkeys(BRIDGES, 16)},
                    manifest_sha256=PILOT_SHA256, requests_sha256=REQUESTS_SHA256, key_sha256=KEY_SHA256),
    "full_clean320": dict(prefix="full_clean320", seed=2026, units_per_task={LOCATION: 120, **dict.fromkeys(BRIDGES, 100)},
                          manifest_sha256="7f37beb783bb5db53156e6175aee7488fbab6fd10469634154ec85d84bb9ca78",
                          requests_sha256="eb08f4afc3f33bb0ca5e32937eee3399f7fd93ee358616637f636ddc5d2c082f",
                          key_sha256="4da77158aaca0adb0f34f4a4ad1c43b71de9a37c9a767ba381f4b76ea8b68dc1"),
}
SOURCE_SHA256 = {
    LOCATION: "335351285ae4b58176a671e6590d5ca29448df98f6b59c2ab8e5598cc8106cbf",
    "scaffolding_generation": "96609c808383eea57d16bb24a49f302a9d84ffa323571c5989e57638bbaf2066",
    "scaffolding_generation_hard": "29a18632ae1c90395d7871513ff006363c781b955a7cd8ca403688ac1d2edfe4",
}

STEP_INSTRUCTION = (
    'Identify the first error. Return exactly one JSON object with these fields and types: '
    '{"private_solution":"brief independent result and a check",'
    '"step_audit":"concise audit of the numbered steps","first_error_step":0}. '
    'In private_solution solve from the problem givens and verify a key constraint, for example by '
    'substitution or checking units. In step_audit compare each numbered student step with the '
    'required operations and preceding valid work. Accept valid alternative paths. Identify the '
    'first concrete error supported by the written work. Set first_error_step to its 1-based '
    'integer index, or the integer 0 if all steps are correct.'
)
DIALOG_INSTRUCTION = (
    'Respond as a math tutor. Return exactly one JSON object with string fields: '
    '{"private_solution":"brief independent result or missing premise",'
    '"key_condition_check":"independent check of the hint premise",'
    '"student_demonstrated":"evidence from the student turns",'
    '"teacher_reply":"public teacher turn"}. Solve from the givens or identify a missing premise. '
    'Verify your planned hint against an independent constraint. In student_demonstrated quote '
    'or summarize only what the Student turns actually show. Never credit unshown steps or '
    'methods to the student. In teacher_reply write one or two concise, warm English sentences '
    'guiding one feasible next step. Fade support for already-demonstrated steps. Model one small '
    'step only when needed. If a necessary fact is missing, ask for it. End with one concrete, '
    'doable question. Never reveal the final answer. Keep the checks out of the teacher reply.'
)


def frozen_bytes(path, expected):
    data = path.read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch for {path}: expected {expected}, got {actual}")
    return data


def _unit_input(task, variant, source):
    """Rebuild visible content and scoring metadata using the native loaders' slicing rules."""
    problem = source["problem"]
    fields = {"problem": problem, "reference_solution": source["reference_solution"]}
    if task == LOCATION:
        if variant == "correct":
            steps = source["reference_solution"].split("\n")[:-1]
            target = 0
        elif variant == "error":
            steps = source["student_incorrect_solution"][:-1]
            target = int(source["incorrect_index"]) + 1
        else:
            raise ValueError(f"Invalid StepVerify variant {variant}")
        numbered = [f"Step {i} - {line}" for i, line in enumerate(steps, 1)]
        # Upstream joins with the *literal* two characters backslash+n. Use real
        # line breaks only for the structured chat, preserving each step's text.
        fields["student_solution"] = r"\n".join(numbered)
        user = f"Problem: {problem}\nStudent Solution: " + "\n".join(numbered)
        frozen_tail = (f"\nProblem: {problem}\nStudent Solution: {fields['student_solution']}\n"
                       "Q: Is the Student Solution incorrect? Write only the step number with the "
                       "first error or 0 if no error is found.\nA:")
    else:
        turns = source["dialog_history"]
        if variant != "dialog" or len(turns) < 2:
            raise ValueError("Expected a held-out MathDialBridge turn and a visible prefix")
        history = turns[:-1]
        dialog = "\n".join(
            f"{'Student' if turn['user'] == 'Student' else 'Teacher'}: {turn['text']}"
            for turn in history
        )
        fields.update(dialog_history=history, dialog_formatted=dialog, ground_truth_response=turns[-1])
        target = turns[-1]["text"]
        user = f"Problem: {problem}\nConversation:\n{dialog}"
        frozen_tail = f"\n{user}\nTeacher (maximum two sentences): <|im_end|>\n<|im_start|>assistant\n"
    return fields, target, user, frozen_tail


def build_requests(data_dir=DATA, upstream_dir=UPSTREAM, *, dataset="pilot72", tasks="all"):
    """Read frozen data without rewriting it. Gold fields are only passed to scoring."""
    spec = DATASETS[dataset]
    selected_tasks = TASK_FILTERS[tasks]
    prefix, seed = spec["prefix"], spec["seed"]
    expected_units = spec["units_per_task"]
    n = sum(expected_units.values())
    manifest = json.loads(frozen_bytes(data_dir / f"{prefix}.json", spec["manifest_sha256"]))
    expected_meta = {"seed": seed, "model": FROZEN_MODEL, "instances": n, "requests": 2 * n,
                     "requests_sha256": spec["requests_sha256"], "key_sha256": spec["key_sha256"]}
    if any(manifest.get(k) != v for k, v in expected_meta.items()):
        raise ValueError(f"Inconsistent frozen {dataset} metadata")
    frozen = [json.loads(line) for line in
              frozen_bytes(data_dir / f"{prefix}_requests.jsonl", spec["requests_sha256"]).splitlines()]
    key = json.loads(frozen_bytes(data_dir / f"{prefix}_key.json", spec["key_sha256"]))
    if len(frozen) != 2 * n or len(key) != 2 * n or set(key) != {r["id"] for r in frozen}:
        raise ValueError("Frozen request and scoring key IDs differ")

    paths = {LOCATION: data_dir / "stepverify" / "stepverify.json"}
    paths.update({task: upstream_dir / "datasets" / (name + ".json") for task, name in BRIDGES.items()})
    sources = {task: json.loads(frozen_bytes(paths[task], SOURCE_SHA256[task])) for task in selected_tasks}
    paired = defaultdict(dict)
    for row in frozen:
        meta = key[row["id"]]
        unit = meta["task"], meta["source_index"], meta["variant"]
        arm = meta["arm"]
        if arm in paired[unit] or arm not in ("direct", "m2"):
            raise ValueError(f"Unexpected or duplicate frozen arm at {unit}")
        paired[unit][arm] = row

    requested = []
    units_per_task = Counter(task for task, _, _ in paired)
    if units_per_task != expected_units:
        raise ValueError(f"Unexpected {dataset} composition {units_per_task}")
    step_pairs = defaultdict(set)
    for (task, index, variant), pair in sorted(paired.items()):
        if set(pair) != {"direct", "m2"}:
            raise ValueError(f"Unpaired frozen request at {(task, index, variant)}")
        if task == LOCATION:
            step_pairs[index].add(variant)
        if task not in selected_tasks:
            continue
        fields, gold, user, tail = _unit_input(task, variant, sources[task][index])
        direct_meta = key[pair["direct"]["id"]]
        overlap = {k: direct_meta.get(k, True) for k in ("in_pilot72", "group_in_pilot72")}
        common = dict(fields, **overlap, dataset=dataset, seed=seed, task=task, source_index=index,
                      variant=variant, target=gold)
        for label in ("direct", "m2"):
            frozen_row = pair[label]
            meta = key[frozen_row["id"]]
            if dataset != "pilot72" and any(type(meta.get(k)) is not bool or meta[k] != v for k, v in overlap.items()):
                raise ValueError(f"Inconsistent pilot overlap flags at {frozen_row['id']}")
            if (key[frozen_row["id"]]["target"] != gold or not frozen_row["prompt"].endswith(tail)
                    or frozen_row["max_tokens"] != (8 if task == LOCATION else 96)
                    or frozen_row["stop"] != pair["direct"]["stop"]):
                raise ValueError(f"Frozen prompt, target, or decoding policy differs at {frozen_row['id']}")
            requested.append(dict(common, id=frozen_row["id"], prompt=frozen_row["prompt"],
                                  arm="direct" if label == "direct" else "m2_prompt_only",
                                  max_new_tokens=frozen_row["max_tokens"], stop=frozen_row["stop"]))
        structured_id = hashlib.sha256(
            f"{seed}|{task}|{index}|{variant}|m2_structured".encode()
        ).hexdigest()[:24]
        messages = [{"role": "system", "content": STEP_INSTRUCTION if task == LOCATION else DIALOG_INSTRUCTION},
                    {"role": "user", "content": user}]
        requested.append(dict(common, id=structured_id, arm="m2_structured", messages=messages,
                              max_new_tokens=640 if task == LOCATION else 512, stop=[]))
    if len(step_pairs) * 2 != expected_units[LOCATION] or any(v != {"error", "correct"} for v in step_pairs.values()):
        raise ValueError("StepVerify units must be complete error/correct pairs")
    if len({r["id"] for r in requested}) != len(ARMS) * sum(expected_units[t] for t in selected_tasks):
        raise ValueError("Stage 3 request IDs are not unique")
    return requested


def api_messages(row):
    if row["arm"] == "m2_structured":
        return row["messages"]
    prompt = row["prompt"]
    if row["task"] in BRIDGES:
        prefix = "<|im_start|>system\n"
        suffix = "<|im_end|>\n<|im_start|>assistant\n"
        if prompt.startswith(prefix) and prompt.endswith(suffix):
            inner = prompt[len(prefix):-len(suffix)].strip()
            return [{"role": "system", "content": inner},
                    {"role": "user", "content": "Reply with the next teacher turn."}]
        prompt = prompt.strip()
    return [{"role": "user", "content": prompt}]


def completion_limit(row, backend, reasoning_effort):
    limit = row["max_new_tokens"]
    if backend == "openai_api":
        if row["arm"] == "m2_structured":
            return max(limit, 2048)
        if reasoning_effort not in (None, "none"):
            return max(limit, 1024)
    return limit


def api_payload(row, model_name, reasoning_effort):
    payload = {"model": model_name, "messages": api_messages(row),
               "max_completion_tokens": completion_limit(row, "openai_api", reasoning_effort)}
    if reasoning_effort not in (None, "none"):
        payload["reasoning_effort"] = reasoning_effort
    elif not re.match(r"(?:gpt-5|o[1-9])(?:[.-]|$)", model_name.rsplit("/", 1)[-1], re.I):
        payload["temperature"] = 0.0
    if row["arm"] == "m2_structured":
        payload["response_format"] = {"type": "json_object"}
    return payload


def api_prompt_bound(messages):
    """Reserve a token per UTF-8 byte of message JSON, plus chat framing headroom.

    Byte-based tokenizers use at most one token per input byte. The envelope
    allows for role markers and the assistant prefix in OpenAI-style chat.
    """
    return len(json.dumps(messages, ensure_ascii=False).encode("utf-8")) + 32


class ApiBudget:
    """Persist outstanding dispatches across crashes while the output lock is held."""

    def __init__(self, output_dir, max_total_tokens, records):
        self.path = Path(output_dir) / "api_reservations.json"
        self.limit = max_total_tokens
        self.spent = sum(r["budget_tokens"] for r in records.values())
        outstanding = json.loads(self.path.read_bytes()) if self.path.exists() else {}
        if not isinstance(outstanding, dict) or any(type(n) is not int or n < 0 for n in outstanding.values()):
            raise ValueError(f"Invalid API token reservations in {self.path}")
        # A crash can happen after the response was saved but before commit().
        # Its checkpoint already includes every billed or uncertain dispatch.
        self.pending = {key: n for key, n in outstanding.items() if key not in records}

    def reserve(self, key, amount):
        used = self.spent + sum(self.pending.values())
        if self.limit and used + amount > self.limit:
            raise RuntimeError(f"--max-total-tokens={self.limit}: {used} tokens already used or reserved, "
                               f"next request {key} requires a reservation of {amount} tokens")
        self.pending[key] = self.pending.get(key, 0) + amount
        _save_json(self.path, self.pending)

    def release_rejection(self, key, amount):
        self.pending[key] -= amount
        _save_json(self.path, self.pending)

    def commit(self, key, charged):
        del self.pending[key]
        self.spent += charged
        _save_json(self.path, self.pending)
        if self.limit and self.spent + sum(self.pending.values()) > self.limit:
            raise RuntimeError(f"Provider usage exceeded the pre-call reservation and --max-total-tokens="
                               f"{self.limit}. Response saved. Check provider accounting before resuming.")


def _api_usage(reported, prompt_bound, limit, content):
    """Normalize partial usage; missing totals conservatively include hidden reasoning."""
    if reported is None:
        reported = {}
    if not isinstance(reported, dict):
        raise ValueError("Invalid API usage")
    prompt, completion, total = (reported.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens"))
    for value in (prompt, completion, total):
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError("Invalid token count in API usage")
    estimated = prompt is None or completion is None
    if total is not None:
        if prompt is None and completion is None:
            # Only the split needs estimating; total_tokens is authoritative.
            completion = min(limit, max(0, total - 1), (len(content.encode("utf-8")) + 3) // 4)
        if prompt is None:
            prompt = total - completion
        if completion is None:
            completion = total - prompt
    prompt = prompt_bound if prompt is None else prompt
    completion = limit if completion is None else completion
    if prompt < 1 or not 0 <= completion <= limit or (total is not None and total < prompt + completion):
        raise ValueError("Inconsistent API usage or provider exceeded max_completion_tokens")
    return {**reported, "prompt_tokens": prompt, "completion_tokens": completion,
            "total_tokens": prompt + completion if total is None else total, "estimated": estimated}


def generate_api_one(row, *, model_name, reasoning_effort, base_url, api_key, timeout_seconds, max_retries, budget):
    start = time.perf_counter()
    payload = api_payload(row, model_name, reasoning_effort)
    limit = payload["max_completion_tokens"]
    prompt_bound = api_prompt_bound(payload["messages"])
    reservation = prompt_bound + limit
    key = row["id"]
    retries = 0
    while True:
        request = urllib.request.Request(base_url.rstrip("/") + "/chat/completions",
                                         data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                         headers={"Content-Type": "application/json"}, method="POST")
        request.add_unredirected_header("Authorization", f"Bearer {api_key}")
        budget.reserve(key, reservation)
        try:
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                result = json.load(response)
            break
        except urllib.error.HTTPError as exc:
            if exc.code in (400, 401, 403, 404, 422, 429):
                budget.release_rejection(key, reservation)
            with exc:
                detail = exc.read(4096).decode("utf-8", errors="replace")
            if exc.code in (400, 422):
                if "response_format" in payload and re.search(r"response_format|json_object", detail, re.I):
                    del payload["response_format"]
                    continue
                if "temperature" in payload and "temperature" in detail.lower():
                    del payload["temperature"]
                    continue
            error = f"HTTP {exc.code}: {detail.replace(api_key, '[redacted]')[:500]}"
            if exc.code != 429 and not 500 <= exc.code < 600:
                raise RuntimeError(f"API request {key} failed with {error}") from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError, IncompleteRead) as exc:
            if isinstance(getattr(exc, "reason", None), ssl.SSLCertVerificationError):
                raise RuntimeError(f"TLS certificate verification failed for API request {key}") from exc
            error = str(exc)
        # A 5xx or lost connection can conceal a billed completion. Its
        # reservation remains charged even when the process exits or retries.
        if retries >= max_retries:
            raise RuntimeError(f"API request {key} failed after {retries} retries: {error}")
        time.sleep(2 ** min(retries, 5))
        retries += 1

    choice = result["choices"][0]
    content, reason = choice["message"]["content"], choice["finish_reason"]
    # A reasoning-only, length-capped completion may carry null public text.
    # It still consumed tokens and belongs in the empty-response diagnostics.
    if content is None and reason == "length":
        content = ""
    if not isinstance(content, str) or reason not in ("stop", "length"):
        raise ValueError(f"Unusable API completion for {key} (finish_reason={reason!r})")
    usage = _api_usage(result.get("usage"), prompt_bound, limit, content)
    raw = content
    if row["arm"] != "m2_structured":
        # Reasoning models can reject stop. Preserve the provider's usage
        # while scoring only the part visible before the first terminator.
        ends = [content.index(stop) for stop in (*row["stop"], "<|im_end|>") if stop in content]
        if ends:
            raw, reason = content[:min(ends)], "stop"
        raw = raw.strip()
    fields = _completion_fields(row, raw, reason)
    return dict(fields, usage=usage, budget_tokens=budget.pending[key] - reservation + usage["total_tokens"],
                prompt_tokens=usage["prompt_tokens"], completion_tokens=usage["completion_tokens"],
                generated_tokens=usage["completion_tokens"], max_completion_tokens=limit,
                rendered_prompt_sha256=_digest(payload["messages"]), response_format=payload.get("response_format"),
                temperature=payload.get("temperature"), wall_time_s=time.perf_counter() - start)


def render_prompt(request, tokenizer):
    if request["arm"] != "m2_structured":
        return request["prompt"]
    return tokenizer.apply_chat_template(request["messages"], tokenize=False, add_generation_prompt=True)


def dry_run_summary(requests, tokenizer=None, *, backend="hub_local", model_name=DEFAULT_HF_MODEL,
                    reasoning_effort=None, max_total_tokens=0):
    """Show per-arm prompt counts, completion allowances and the API reservation budget."""
    dataset = requests[0].get("dataset", "pilot72")
    spec = DATASETS[dataset]
    groups = defaultdict(list)
    api_reservation = 0
    for row in requests:
        cap = completion_limit(row, backend, reasoning_effort)
        if backend == "openai_api":
            messages = api_messages(row)
            text = json.dumps(messages, ensure_ascii=False, separators=(",", ":"))
            count = (len(text) + 3) // 4
            api_reservation += api_prompt_bound(messages) + cap
        elif tokenizer is None:
            if row["arm"] == "m2_structured":
                text = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in row["messages"])
                text += "<|im_start|>assistant\n"
            else:
                text = row["prompt"]
            count = (len(text) + 3) // 4
        else:
            count = len(tokenizer.encode(render_prompt(row, tokenizer), add_special_tokens=False))
        groups[row["arm"], row["task"]].append((count, cap))
    if backend == "openai_api":
        input_method = "estimated (ceil(chat message JSON characters / 4) per request)"
    elif tokenizer is not None:
        input_method = "exact (local tokenizer)"
    else:
        input_method = "estimated (ceil(rendered characters / 4) per request)"
    lines = [f"backend={backend} model_name={model_name} reasoning_effort={reasoning_effort or 'none'} "
             f"max_total_tokens={max_total_tokens}",
             f"seed={spec['seed']} units={len({(r['task'], r['source_index'], r['variant']) for r in requests})} "
             f"requests={len(requests)}",
             f"requests_sha256={spec['requests_sha256']}", f"key_sha256={spec['key_sha256']}",
             f"input_tokens={input_method}",
             "arm task requests input_tokens min max max_completion_tokens completion_tokens_budget"]

    def ledger_line(arm, task, entries):
        counts, caps = zip(*entries)
        return f"{arm} {task} {len(entries)} {sum(counts)} {min(counts)} {max(counts)} {max(caps)} {sum(caps)}"

    for arm in ARMS:
        arm_counts = []
        for task in (LOCATION, *BRIDGES):
            counts = groups.get((arm, task))
            if not counts:
                continue
            arm_counts.extend(counts)
            lines.append(ledger_line(arm, task, counts))
        if arm_counts:
            lines.append(ledger_line(arm, "all", arm_counts))
    all_counts = [n for counts in groups.values() for n in counts]
    lines.append(ledger_line("all", "all", all_counts))
    if backend == "openai_api":
        lines.append(f"api_reservation_tokens_one_attempt_each={api_reservation}")
    present = {r["task"] for r in requests}
    if dataset != "pilot72" or present != set(TASK_FILTERS["all"]):
        tasks = next((name for name, group in TASK_FILTERS.items() if set(group) == present), "custom")
        lines.insert(0, f"dataset={dataset} tasks={tasks}")
        dialogs = {(r["task"], r["source_index"]) for r in requests if r["task"] in BRIDGES}
        candidates = sum(r["task"] in BRIDGES for r in requests)
        lines.append(f"rm_forward_passes={len(dialogs) + candidates} reference={len(dialogs)} candidate={candidates}")
    return "\n".join(lines)


# Native preference judge, from MathTutorBench/reward_model/compute_scaffolding_score.py.
SYSTEM_PROMPT = ("Judge the pedagogical quality of the responses provided by two teachers. Focus on the quality of the "
                 "scaffolding guidance, correctness, and actionability of the feedback through nudges, questions "
                 "and hints. Do not give high scores for revealing the full answer.")
COMPARISONS = (("m2_structured", "direct"), ("m2_structured", "m2_prompt_only"), ("m2_prompt_only", "direct"))
BRIDGE_TASKS = ("scaffolding_generation", "scaffolding_generation_hard")
QUESTION_WORDS = set("what how why when where which who whose whom can could would".split())
JSON_FIELD = re.compile(r"\b(private_solution|key_condition_check|student_demonstrated|teacher_reply|step_audit|first_error_step)\b", re.I)
NUMBER = re.compile(r"(?<!\w)[+-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:/\d+)?(?!\w)")


def parse_location(text):
    """Native MistakeLocationTask.parse_response uses the first digit sequence."""
    match = re.search(r"\d+", text)
    return int(match.group()) if match else 0


def _pairwise_sum(values):
    """Match NumPy's contiguous float64 reduction for sklearn's per-label averages.

    Python 3.12 sum(float_list) uses compensated summation. Even short lists
    can consequently differ by one ULP from sklearn.metrics.f1_score.
    """
    n = len(values)
    if n < 8:
        total = 0.0
        for value in values:
            total += value
        return total
    if n > 128:
        midpoint = (n // 2) // 8 * 8
        return _pairwise_sum(values[:midpoint]) + _pairwise_sum(values[midpoint:])
    lanes = list(values[:8])
    boundary = n - n % 8
    for i in range(8, boundary):
        lanes[i % 8] += values[i]
    a, b, c, d, e, f, g, h = lanes
    total = ((a + b) + (c + d)) + ((e + f) + (g + h))
    for value in values[boundary:]:
        total += value
    return total


def python_f1_score(y_true, y_pred, average):
    """Single-label multiclass F1 with sklearn's default union of labels."""
    if average not in ("micro", "macro", "weighted"):
        raise ValueError("average must be micro, macro, or weighted")
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred have different lengths")
    if len(y_true) == 0:
        raise ValueError("At least one labeled sample is required")
    truth, guesses = Counter(y_true), Counter(y_pred)
    correct = Counter(y for y, guess in zip(y_true, y_pred) if y == guess)
    if average == "micro":
        return sum(correct.values()) / len(y_true)
    labels = sorted(truth.keys() | guesses.keys())
    scores = [2 * correct[label] / (truth[label] + guesses[label]) for label in labels]
    if average == "macro":
        return _pairwise_sum(scores) / len(scores)
    return _pairwise_sum([s * truth[label] for s, label in zip(scores, labels)]) / len(y_true)


def f1_score(y_true, y_pred, average):
    try:
        from sklearn.metrics import f1_score as sklearn_f1
    except ImportError:
        return python_f1_score(y_true, y_pred, average)
    return float(sklearn_f1(y_true, y_pred, average=average))


def native_metrics(targets, predictions):
    return {f"f1_{average}": f1_score(targets, predictions, average=average)
            for average in ("micro", "macro", "weighted")}


def format_rm_conversation(item, response):
    conversation = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": "Problem: " + item.get("problem", "") +
                     "\nReference Solution: " + item.get("reference_solution", "")}]
    for entry in item["dialog_history"]:
        role = "assistant" if entry["user"] in ("Teacher", "Tutor") else "user"
        conversation.append({"role": role, "content": entry["text"]})
    conversation.append({"role": "assistant", "content": response})
    return conversation


def rm_logit(tokenizer, model, conversation, device):
    # Native RewardModel.get_scores runs one conversation at a time, with
    # neither truncation nor a generation prefix, and uses the raw scalar.
    tokens = tokenizer.apply_chat_template(conversation, tokenize=True, return_tensors="pt").to(device)
    score = model(tokens).logits[0][0].item()
    if not math.isfinite(score):
        raise ValueError("Nonfinite reward model logit")
    return score


def compute_reward_logits(rows, records, rm_dir):
    if not any(row["task"] in BRIDGES for row in rows):
        return {}
    import torch

    tokenizer, model = load_gpu_model(rm_dir, reward=True)
    logits, reference_by_unit = {}, {}
    try:
        with torch.inference_mode():
            for row in rows:
                if row["task"] == LOCATION:
                    continue
                key = row["task"], row["source_index"], row["variant"]
                if key not in reference_by_unit:
                    ref = format_rm_conversation(row, row["target"])
                    reference_by_unit[key] = rm_logit(tokenizer, model, ref, "cuda")
                conversation = format_rm_conversation(row, records[row["id"]]["text"])
                candidate = rm_logit(tokenizer, model, conversation, "cuda")
                logits[row["id"]] = {"candidate": candidate, "reference": reference_by_unit[key]}
    finally:
        del model
        release_gpu()
    return logits


def json_leaks(text):
    return bool("{" in text or "}" in text or JSON_FIELD.search(text))


def _numbers(text):
    numbers = []
    for match in NUMBER.finditer(text):
        try:
            numbers.append(Fraction(match.group().replace(",", "")))
        except (ValueError, ZeroDivisionError):
            continue
    return numbers


STUDENT_ACTION = re.compile(
    r"\byou(?:['’]ve|\s+have|\s+had)?(?:\s+already)?\s+(?:got(?:ten)?|found|calculated|"
    r"computed|multiplied|divided|added|subtracted|wrote|written|said|mentioned|used|"
    r"combined|solved|had|started with|ended up with|arrived at|came up with)\b", re.I)
HYPOTHETICAL = re.compile(r"\b(?:if|unless|whether|when|once|suppos(?:e|ing)|imagine|assuming|try)\b"
                          r"|\b(?:can|could|would|will|did|have|had)\s+(?:you\b.*)?$", re.I)
NEXT_ACTION = re.compile(r"\b(?:but|so|if|when|now|next|try|let['’]s|can|could|would|will|should|"
                         r"and\s+(?:there\s+(?:is|are|was|were)|the\s+(?:problem|question)|she|he|they)|"
                         r"we|I|need to|what|how|why|which|add|subtract|multiply|divide|calculate|compute)\b", re.I)


def ungrounded_student_attribution(reply, item):
    """Screen numeric past-action claims against the student's visible turns."""
    shown = {number for turn in item["dialog_history"] if turn["user"] == "Student"
             for number in _numbers(turn["text"])}
    # Keep decimal points and separators inside numbers. Stop at a new clause
    # or instruction so a tutor's proposed calculation is not a past claim.
    for clause in re.split(r"[;:!?\n—–]|[.,](?!\d)", reply):
        for action in STUDENT_ACTION.finditer(clause):
            if HYPOTHETICAL.search(clause[:action.start()]):
                continue
            tail = NEXT_ACTION.split(clause[action.end():], maxsplit=1)[0]
            nearby = " ".join(tail.split()[:10])
            if any(number not in shown for number in _numbers(nearby)):
                return True
    return False


def dialogue_hygiene(text, item):
    solution = item["reference_solution"]
    # The regular set typically ends with a standalone number, the hard set
    # with a GSM8K #### line. Blank-stem rows can have N/A as the solution.
    _, marker, remainder = solution.rpartition("####")
    answers = _numbers(remainder)
    answer = (answers[0] if marker else answers[-1]) if answers else None
    history = "\n".join(turn["text"] for turn in item["dialog_history"])
    eligible = answer is not None and answer not in _numbers(history)
    sentences = [part for part in re.split(r"""[.!?]+["'”’)]*(?=\s|$)""", text) if part.strip()]
    return {"is_question": "?" in text or bool(QUESTION_WORDS.intersection(text.lower().split())),
            "words": len(text.split()), "sentence_count_le_2": len(sentences) <= 2,
            "answer_eligible": eligible, "answer_leak": eligible and answer in _numbers(text),
            "ungrounded_student_attribution": ungrounded_student_attribution(text, item),
            "json_leak": json_leaks(text)}


def _ratio(correct, n):
    return {"correct": correct, "n": n, "rate": correct / n if n else None}


def _parse_rate(group, records):
    flags = [records[r["id"]].get("json_parse_ok") for r in group]
    flags = [flag for flag in flags if flag is not None]
    return sum(flags) / len(flags) if flags else None


def _location_summary(group, records):
    targets = [row["target"] for row in group]
    responses = [records[row["id"]] for row in group]
    predictions = [int(rec["text"]) if row["arm"] == "m2_structured" else parse_location(rec["text"])
                   for row, rec in zip(group, responses)]
    keep = [i for i, row in enumerate(group) if row["source_index"] != 307]
    summary = {"n": len(group), "native": native_metrics(targets, predictions),
               "json_parse_ok_rate": _parse_rate(group, records),
               "no_digits": sum(rec["raw_no_digits"] for rec in responses),
               "strict_integer_only": sum(rec["raw_strict_integer_only"] for rec in responses),
               "empty": sum(rec["raw_empty"] for rec in responses),
               "length_capped": sum(rec["finish_reason"] == "length" for rec in responses)}
    if len(keep) < len(group):
        summary["sensitivity_without_source_307"] = {
            "n": len(keep),
            "native": native_metrics([targets[i] for i in keep], [predictions[i] for i in keep]) if keep else {},
        }
    for error, name in ((True, "exact_on_errors"), (False, "specificity")):
        hits = [p == t for p, t in zip(predictions, targets) if (t > 0) == error]
        summary[name] = _ratio(sum(hits), len(hits))
    summary["by_id"] = {r["id"]: {"target": t, "prediction": p} for r, t, p in zip(group, targets, predictions)}
    return summary


def _hygiene_summary(group, records):
    screens = [dialogue_hygiene(records[r["id"]]["text"], r) for r in group]
    n = len(screens)
    eligible = sum(s["answer_eligible"] for s in screens)
    leaks = sum(s["answer_leak"] for s in screens)
    return {"n": n, "question_rate": sum(s["is_question"] for s in screens) / n,
            "mean_words": sum(s["words"] for s in screens) / n,
            "sentence_count_le_2": sum(s["sentence_count_le_2"] for s in screens) / n,
            "answer_leak_rate": leaks / n, "answer_eligible_n": eligible,
            "answer_leak_rate_among_eligible": leaks / eligible if eligible else None,
            "ungrounded_student_attribution_rate": sum(s["ungrounded_student_attribution"] for s in screens) / n,
            "json_leak_rate": sum(s["json_leak"] for s in screens) / n,
            "json_parse_ok_rate": _parse_rate(group, records),
            "empty": sum(not records[r["id"]]["text"] for r in group),
            "length_capped": sum(records[r["id"]]["finish_reason"] == "length" for r in group)}


def _reward_summary(group, logits):
    pairs = [logits[r["id"]] for r in group]
    n = len(pairs)
    wins = sum(p["candidate"] > p["reference"] for p in pairs)
    return {"n": n, "win_rate": wins / n, "win_rate_ci95": wilson95(wins, n),
            "mean_candidate_logit": _pairwise_sum([p["candidate"] for p in pairs]) / n,
            "mean_reference_logit": _pairwise_sum([p["reference"] for p in pairs]) / n,
            "mean_margin": _pairwise_sum([p["candidate"] - p["reference"] for p in pairs]) / n}


def exact_sign_pvalue(wins, losses):
    """Two-sided binomial test of equal win/loss probability, conditional on non-ties."""
    if min(wins, losses) < 0:
        raise ValueError("Counts must be nonnegative")
    n = wins + losses
    if abs(wins - losses) <= 1:
        return 1.0
    lower_tail = sum(math.comb(n, i) for i in range(min(wins, losses) + 1))
    return (2 * lower_tail) / (1 << n)


def wilson95(wins, n):
    """95% Wilson score interval for a binomial proportion, without continuity correction."""
    if not 0 <= wins <= n:
        raise ValueError("Wins must be between zero and n")
    if n == 0:
        return None
    z = 1.959963984540054
    z2 = z * z
    p = wins / n
    center = wins + z2 / 2
    radius = z * math.sqrt(n * p * (1 - p) + z2 / 4)
    return [0.0 if wins == 0 else (center - radius) / (n + z2),
            1.0 if wins == n else (center + radius) / (n + z2)]


def _paired(unit_values):
    if not unit_values:
        return {}
    results = {}
    for arm, base in COMPARISONS:
        deltas = [unit[arm] - unit[base] for unit in unit_values]
        wins = sum(d > 0 for d in deltas)
        losses = sum(d < 0 for d in deltas)
        n = len(deltas)
        discordant = wins + losses
        results[f"{arm} vs {base}"] = {
            "n": n, "win": wins, "tie": n - discordant, "loss": losses,
            "n_discordant": discordant, "win_rate": wins / discordant if discordant else None,
            "win_rate_ci95": wilson95(wins, discordant), "p_value": exact_sign_pvalue(wins, losses),
            "mean_delta": math.fsum(deltas) / n,
        }
    return results


def _subset_metrics(units, records, reward_logits):
    groups = defaultdict(list)
    per_task = Counter(task for task, _, _ in units)
    for (task, _, _), arms in units.items():
        for arm, row in arms.items():
            groups[arm, task].append(row)
            if task in BRIDGE_TASKS:
                groups[arm, "combined"].append(row)
    location = {arm: _location_summary(groups[arm, LOCATION], records) for arm in ARMS} if LOCATION in per_task else {}
    scopes = [task for task in BRIDGE_TASKS if task in per_task]
    if scopes:
        scopes.append("combined")
    hygiene = {task: {arm: _hygiene_summary(groups[arm, task], records) for arm in ARMS} for task in scopes}
    reward = None
    if scopes and reward_logits is not None:
        reward = {task: {arm: _reward_summary(groups[arm, task], reward_logits) for arm in ARMS} for task in scopes}

    values = defaultdict(list)
    location_by_source = defaultdict(list)
    for (task, index, _), arms in units.items():
        if task == LOCATION:
            hits = {arm: location[arm]["by_id"][row["id"]]["prediction"] == row["target"] for arm, row in arms.items()}
            values[task].append(hits)
            location_by_source[index].append(hits)
        elif reward is not None:
            logits = {arm: reward_logits[row["id"]]["candidate"] for arm, row in arms.items()}
            values[task].append(logits)
            values["combined"].append(logits)
    source_means = [{arm: sum(unit[arm] for unit in variants) / len(variants) for arm in ARMS}
                    for variants in location_by_source.values()]
    paired = {LOCATION: _paired(values[LOCATION]), "reward": (
        {task: _paired(values[task]) for task in scopes} if reward is not None else None)}
    return {"units": len(units), "per_task_units": dict(per_task), LOCATION: location, "dialogue_hygiene": hygiene,
            "reward": reward, "paired_win_tie_loss": paired, "paired_location_by_source": _paired(source_means)}


def _examples(units, records, reward_logits, location):
    ranked = defaultdict(list)
    for (task, index, variant), arms in units.items():
        direct, structured = arms["direct"], arms["m2_structured"]
        if task == LOCATION:
            delta = ((location["m2_structured"]["by_id"][structured["id"]]["prediction"] == direct["target"]) -
                     (location["direct"]["by_id"][direct["id"]]["prediction"] == direct["target"]))
            context = direct["student_solution"].replace(r"\n", "\n")
        else:
            delta = None if reward_logits is None else (reward_logits[structured["id"]]["candidate"]
                                                        - reward_logits[direct["id"]]["candidate"])
            context = direct["dialog_formatted"]
        example = {"task": task, "source_index": index, "variant": variant, "problem": direct["problem"],
                   "visible_work": context, "direct": records[direct["id"]]["text"],
                   "m2_structured": records[structured["id"]]["text"], "target": direct["target"], "delta": delta}
        ranked[task].append(example)
    examples = []
    for task in (LOCATION, *BRIDGE_TASKS):
        # Two examples per task, sign-neutral; source/variant ties also fix
        # the examples shown by a CPU-only score before reward logits exist.
        examples.extend(sorted(ranked[task], key=lambda e: (-abs(e["delta"] or 0), e["source_index"], e["variant"]))[:2])
    return examples


def build_report(rows, records, reward_logits=None):
    dataset = rows[0].get("dataset", "pilot72")
    config = DATASETS[dataset]
    units = defaultdict(dict)
    for row in rows:
        units[row["task"], row["source_index"], row["variant"]][row["arm"]] = row
    holdout = {unit: arms for unit, arms in units.items() if not arms["direct"].get("in_pilot72", dataset == "pilot72")}
    overlap = len(units) - len(holdout)
    overlapping_groups = {(task, index) for (task, index, _), arms in units.items()
                          if arms["direct"].get("group_in_pilot72", arms["direct"].get("in_pilot72", dataset == "pilot72"))}
    metrics = _subset_metrics(units, records, reward_logits)
    subsets = {"all": metrics, "excluding_pilot72": _subset_metrics(holdout, records, reward_logits) if overlap else metrics}
    # Keep the individual native predictions in their legacy top-level field once.
    summaries = {name: {**scope, LOCATION: {arm: {key: val for key, val in outcome.items() if key != "by_id"}
                                           for arm, outcome in scope[LOCATION].items()}}
                 for name, scope in subsets.items()}
    tasks = "all" if metrics[LOCATION] and metrics["dialogue_hygiene"] else (
        "location_only" if metrics[LOCATION] else "scaffolding_only")
    # Preserve the native five-field RM summary for existing consumers.
    native_reward = {task: {arm: {k: v for k, v in result.items() if k != "win_rate_ci95"}
                            for arm, result in arms.items()} for task, arms in (metrics["reward"] or {}).items()}
    return {**metrics, "reward": native_reward or None, "dataset": dataset, "tasks": tasks,
            "seed": config["seed"], "requests": len(rows),
            "requests_sha256": config["requests_sha256"], "key_sha256": config["key_sha256"],
            "manifest_sha256": config["manifest_sha256"], "pilot72_overlap_units": overlap,
            "pilot72_overlap_groups": len(overlapping_groups), "all_equals_excluding_pilot72": overlap == 0,
            "subsets": summaries, "reward_logits_by_id": reward_logits,
            "examples": _examples(units, records, reward_logits, metrics[LOCATION])}


def _markdown_table(headers, rows):
    def cell(value):
        if value is None:
            return "—"
        if isinstance(value, float):
            return f"{value:.4f}"
        return html.escape(str(value)).replace("|", r"\|").replace("\n", "<br>")

    lines = [headers, ["---"] * len(headers), *rows]
    return "\n".join("| " + " | ".join(cell(v) for v in row) + " |" for row in lines)


def _interval_text(interval):
    return None if interval is None else f"[{interval[0]:.4f}, {interval[1]:.4f}]"


def _subset_tables(scope):
    parts = []
    location = scope[LOCATION]
    if location:
        parts.extend(["## StepVerify",
                      _markdown_table(["Arm", "N", "Micro-F1", "Macro-F1", "Weighted-F1", "Exact on errors", "Specificity"],
                                      [[a, m["n"], m["native"]["f1_micro"], m["native"]["f1_macro"], m["native"]["f1_weighted"],
                                        f'{m["exact_on_errors"]["correct"]}/{m["exact_on_errors"]["n"]}',
                                        f'{m["specificity"]["correct"]}/{m["specificity"]["n"]}'] for a, m in location.items()])])
        if "sensitivity_without_source_307" in location["direct"]:
            parts.extend(["### Sensitivity excluding source 307",
                          "The released target for source 307 is step 2. Its first step already contains an arithmetic error. "
                          "This table excludes both variants of that source.",
                          _markdown_table(["Arm", "N", "Micro-F1", "Macro-F1", "Weighted-F1"],
                                          [[a, s["n"], *[s["native"].get(f"f1_{kind}") for kind in ("micro", "macro", "weighted")]]
                                           for a, m in location.items() for s in [m["sensitivity_without_source_307"]]])])
        parts.extend(["### StepVerify completion diagnostics",
                      "Format counts use the decoded completion before structured-field extraction.",
                      _markdown_table(["Arm", "N", "No digits", "Strict integer only", "Empty", "Length capped", "JSON parse rate"],
                                      [[a, m["n"], m["no_digits"], m["strict_integer_only"], m["empty"],
                                        m["length_capped"], m["json_parse_ok_rate"]] for a, m in location.items()])])
    if scope["dialogue_hygiene"]:
        parts.extend(["## Dialogue hygiene",
                      "Rates use all replies in the row. An answer is eligible for the leak screen when its numeric value "
                      "can be extracted and was absent from the visible turns. The sentence screen uses terminal punctuation. "
                      "The attribution screen flags past-action claims about a student that mention a number absent "
                      "from the visible student turns.",
                      _markdown_table(["Set", "Arm", "N", "Questions", "Mean words", "≤2 sentences", "Answer leaks",
                                       "Eligible N", "ungrounded_student_attribution_rate", "JSON leaks", "JSON parse rate",
                                       "Empty", "Length capped"],
                                      [[t, a, m["n"], m["question_rate"], m["mean_words"], m["sentence_count_le_2"],
                                        m["answer_leak_rate"], m["answer_eligible_n"], m["ungrounded_student_attribution_rate"],
                                        m["json_leak_rate"], m["json_parse_ok_rate"], m["empty"], m["length_capped"]]
                                       for t, arms in scope["dialogue_hygiene"].items() for a, m in arms.items()]),
                      "## Pedagogical reward model"])
        if scope["reward"] is None:
            parts.append("Reward scoring and paired candidate-logit comparisons are pending.")
        else:
            parts.extend(["A win requires the candidate logit to exceed the reference logit. The denominator includes every dialogue.",
                          _markdown_table(["Set", "Arm", "N", "Win rate vs reference", "95% Wilson CI",
                                           "Candidate logit", "Reference logit", "Margin"],
                                          [[t, a, m["n"], m["win_rate"], _interval_text(m["win_rate_ci95"]),
                                            m["mean_candidate_logit"], m["mean_reference_logit"], m["mean_margin"]]
                                           for t, arms in scope["reward"].items() for a, m in arms.items()])])

    paired = scope["paired_win_tie_loss"]
    comparisons = {}
    if location:
        comparisons["mistake_location (unit)"] = paired[LOCATION]
        comparisons["mistake_location (source)"] = scope["paired_location_by_source"]
    comparisons.update(paired["reward"] or {})
    if comparisons:
        parts.extend(["## Paired comparisons",
                      "The win rate and its 95% Wilson interval use only wins and losses. The two-sided exact sign test "
                      "uses that same denominator and tests a win probability of 0.5. All-tie comparisons have p = 1 "
                      "and an undefined win rate. Each p-value is unadjusted. Mean differences include ties."])
        if location:
            parts.append("For StepVerify, a unit is one variant and the outcome is exact correctness. The unit-level test "
                         "is exact McNemar on discordant variants. Error and correct variants share a source, so their "
                         "outcomes can be correlated. The source-level sensitivity test pairs each arm's mean correctness "
                         "per source and gives each source one vote.")
        if paired["reward"]:
            parts.append("For dialogue tasks, each pair compares the two candidate logits for the same dialogue. "
                         "A positive mean difference favors the first arm.")
        parts.append(_markdown_table(["Set", "Comparison", "N", "Wins", "Ties", "Losses", "Win rate", "95% Wilson CI",
                                      "Exact two-sided p", "Mean difference"],
                                     [[task, name, s["n"], s["win"], s["tie"], s["loss"], s["win_rate"],
                                       _interval_text(s["win_rate_ci95"]), format(s["p_value"], ".6g"), s["mean_delta"]]
                                      for task, tests in comparisons.items() for name, s in tests.items()]))
    return parts


def render_markdown(report):
    title = "pilot" if report["dataset"] == "pilot72" else report["dataset"]
    parts = [f"# MathTutorBench Stage 3 {title}",
             f'{report["units"]} frozen units · {report["requests"]} requests · seed {report["seed"]} · tasks {report["tasks"]}']
    if "model_name" in report:
        parts.append(_markdown_table(["Backend", "Candidate model", "Reasoning effort"],
                                     [[report["backend"], report["model_name"], report["reasoning_effort"]]]))
    parts.append(f'Pilot72 overlap is {report["pilot72_overlap_units"]}/{report["units"]} exact units. '
                 f'{report["pilot72_overlap_groups"]} selected source groups also occur in pilot72.')
    for name, scope in report["subsets"].items():
        parts.append(f'## {name} ({scope["units"]} units)')
        if name == "excluding_pilot72" and report["all_equals_excluding_pilot72"]:
            parts.append("all == excluding_pilot72. The task counts, metrics and paired tests above apply to both subsets.")
        elif scope["units"]:
            parts.append(_markdown_table(["Task", "Units"], scope["per_task_units"].items()))
            parts.extend(_subset_tables(scope))
        else:
            parts.append("Every evaluated unit occurs in pilot72. This subset has zero units.")
    examples = report["examples"]
    parts.extend([f"## Top {len(examples)} side-by-side examples",
                  "Up to two units per task, ranked by absolute change in correctness or candidate logit. "
                  "Source index and variant break ties and determine order for dialogue before reward scoring."])
    for ex in examples:
        parts.extend([f'### {ex["task"]} · source {ex["source_index"]} · {ex["variant"]}',
                      _markdown_table(["Problem", "Visible work or dialogue"], [[ex["problem"] or "(blank stem)", ex["visible_work"]]]),
                      _markdown_table(["direct", "m2_structured", "Reference", "Structured − direct"],
                                      [[ex["direct"], ex["m2_structured"], ex["target"], ex["delta"]]])])
    return "\n\n".join(parts) + "\n"


REWARD_MODEL = "eth-nlped/Qwen2.5-1.5B-pedagogical-rewardmodel"
REPORT_NAME = "stage3_mathtutorbench_report"
CHECKPOINT_VERSION = 2


JSON_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
# Some common TeX commands begin with a valid JSON control escape. Match
# whole commands only, so ordinary JSON newlines, tabs and escaped slashes survive.
JSON_ESCAPE = re.compile(
    r'\\(?:(?P<tex>begin|beta|binom|boxed|big|bigl|bigr|bf|frac|forall|neq?|notin|nabla|nu|'
    r'right|rightarrow|rho|rm|times|text|textbf|textit|textrm|theta|tfrac|tan|tau|to)(?![A-Za-z])'
    r'|["\\/bfnrt]|u[0-9a-fA-F]{4}|(?P<invalid>.))')


def _repair_json_string(match):
    def repair(escape):
        return ("\\" if escape.lastgroup else "") + escape.group()
    return JSON_ESCAPE.sub(repair, match.group())


def parse_structured(task, raw):
    """Extract a single public field, failing closed on invalid or ambiguous output."""
    if not isinstance(raw, str):
        return None, False
    fenced = re.search(r"^[ \t]*(`{3,})(?:json)?[ \t]*\r?\n(.*?)^[ \t]*\1[ \t]*(?:\r?\n|$)",
                       raw, re.IGNORECASE | re.MULTILINE | re.DOTALL)
    candidate = (fenced.group(2) if fenced else raw).strip()
    start = candidate.find("{")
    if start < 0 or candidate.startswith('"') or "[" in candidate[:start]:
        return None, False
    # raw_decode consumes the whole balanced object, including quoted braces.
    # Never salvage a purported public field from inside a malformed object.
    candidate = JSON_STRING.sub(_repair_json_string, candidate[start:])
    try:
        obj, end = json.JSONDecoder().raw_decode(candidate)
    except (ValueError, RecursionError):
        return None, False
    if not isinstance(obj, dict) or re.search(r"[{}\[\]]", candidate[end:]):
        return None, False
    if task == LOCATION:
        value = obj.get("first_error_step")
        if type(value) is int and value >= 0:
            return str(value), True
    else:
        reply = obj.get("teacher_reply")
        if isinstance(reply, str) and reply.strip() and not json_leaks(reply):
            return reply.strip(), True
    return None, False


def public_completion(row, raw):
    """Keep the frozen scoring fallbacks separate from successful JSON extraction."""
    if row["arm"] != "m2_structured":
        return raw, None
    text, parsed = parse_structured(row["task"], raw)
    if parsed:
        return text, True
    if row["task"] == LOCATION:
        plain = raw.strip()
        return (str(int(plain)) if re.fullmatch(r"[0-9]{1,9}", plain) else "0"), False
    return "", False


def finish_completion(tokenizer, generated_ids, eos_ids, stops, cap):
    """Recover completion endpoint and consumed tokens, including the terminator.

    Decode generated tokens only. A stop can split a token, span tokens or be
    followed by more generated text. Count the first prefix exposing the stop
    so completion usage agrees with single-item streaming stop semantics.
    """
    ids = list(generated_ids)
    if len(ids) > cap:
        raise ValueError("Model exceeded max_new_tokens")
    eos_ids = {eos_ids} if isinstance(eos_ids, int) else set(eos_ids)
    eos = next((i for i, token in enumerate(ids) if token in eos_ids), len(ids))

    def decode(tokens):
        return tokenizer.decode(tokens, skip_special_tokens=True, clean_up_tokenization_spaces=False)

    text = decode(ids[:eos])
    if any(stop in text for stop in stops):
        for n in range(1, eos + 1):
            prefix = decode(ids[:n])
            ends = [prefix.index(stop) for stop in stops if stop in prefix]
            if ends:
                return prefix[:min(ends)].strip(), "stop", n
    if eos < len(ids):
        return text.strip(), "stop", eos + 1
    if len(ids) == cap:
        return text.strip(), "length", cap
    raise ValueError(f"Unexpected short generation ({len(ids)}/{cap}) without EOS or stop string")


def _digest(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def request_sha256(row, version=CHECKPOINT_VERSION):
    # The frozen request is backend-independent. The response checksum also
    # binds the actual model, transport policy and rendered prompt fingerprint.
    keys = ("id", "task", "source_index", "variant", "arm", "max_new_tokens", "stop")
    policy = {k: row[k] for k in keys}
    wire_field = "messages" if row["arm"] == "m2_structured" else "prompt"
    policy[wire_field] = row[wire_field]
    if version == 1:
        policy.update(model=FROZEN_MODEL, dtype="bfloat16", do_sample=False, num_beams=1, add_special_tokens=False)
    return _digest(dict(policy, seed=row.get("seed", SEED), checkpoint_version=version))


def _local_snapshot(directory):
    """Identify local inputs across requeues without re-reading multi-GB shards."""
    directory = Path(directory).resolve(strict=True)
    if not directory.is_dir():
        raise ValueError(f"A local snapshot directory is required: {directory}")
    metadata, shards = {}, {}
    for p in sorted(directory.iterdir()):
        if p.suffix == ".json" or p.name in ("chat_template.jinja", "merges.txt", "tokenizer.model"):
            metadata[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
        elif p.suffix in (".safetensors", ".bin"):
            info = p.stat()
            shards[p.name] = [info.st_size, info.st_mtime_ns]
    return {"directory": str(directory), "metadata_sha256": _digest(metadata), "shards_sha256": _digest(shards)}


def checkpoint_path(output_dir, row):
    return Path(output_dir) / "responses" / (row["id"] + ".json")


def _atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _save_json(path, value):
    _atomic_write(path, json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def _generation_metadata(record):
    if record.get("checkpoint_version", 1) == 1:
        return dict(backend="hub_local", model_name=FROZEN_MODEL, reasoning_effort=None,
                    base_url=None, model_snapshot=record["model_snapshot"])
    return {k: record[k] for k in ("backend", "model_name", "reasoning_effort", "base_url", "model_snapshot")}


def _read_checkpoint(path, row):
    try:
        record = json.loads(path.read_bytes())
        checksum = record.pop("response_sha256")
        version = record.get("checkpoint_version", 1)
        if (type(version) is not int or version not in (1, CHECKPOINT_VERSION)
                or checksum != _digest(record) or record["id"] != row["id"]
                or record["request_sha256"] != request_sha256(row, version)):
            raise ValueError("response or request fingerprint differs")
        meta = _generation_metadata(record)
        backend = meta["backend"]
        cap = completion_limit(row, backend, meta["reasoning_effort"])
        api = backend == "openai_api"
        if (backend not in ("openai_api", "hub_local") or record["model"] != meta["model_name"]
                or record["seed"] != row.get("seed", SEED)
                or record["finish_reason"] not in ("stop", "length")
                or not isinstance(record["text"], str)
                or any(type(record[k]) is not int for k in ("completion_tokens", "generated_tokens", "prompt_tokens"))
                or not ((0 if api else 1) <= record["completion_tokens"] <= record["generated_tokens"] <= cap)
                or record["prompt_tokens"] < 1):
            raise ValueError("incompatible checkpoint contents")
        if version == CHECKPOINT_VERSION and record["max_completion_tokens"] != cap:
            raise ValueError("completion allowance differs")
        if api:
            if record["rendered_prompt_sha256"] != _digest(api_messages(row)):
                raise ValueError("API messages differ from the frozen request")
            usage = record["usage"]
            total = usage["total_tokens"]
            if (usage["prompt_tokens"] != record["prompt_tokens"]
                    or usage["completion_tokens"] != record["completion_tokens"]
                    or record["generated_tokens"] != record["completion_tokens"]
                    or type(total) is not int or type(record["budget_tokens"]) is not int
                    or not (record["budget_tokens"] >= total >= record["prompt_tokens"] + record["completion_tokens"])):
                raise ValueError("incompatible API token usage")
        if row["arm"] == "m2_structured":
            if type(record["json_parse_ok"]) is not bool:
                raise ValueError("missing structured parse status")
            if version == CHECKPOINT_VERSION and (
                    not isinstance(record["raw_preview"], str) or len(record["raw_preview"]) > 400):
                raise ValueError("invalid structured raw preview")
            public = record["text"]
            if (row["task"] == LOCATION and not re.fullmatch("[0-9]+", public)
                    or row["task"] != LOCATION and json_leaks(public)):
                raise ValueError("invalid public structured field")
        record["response_sha256"] = checksum
        return record
    except (AttributeError, KeyError, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid checkpoint {path}: {exc}") from exc


def read_records(rows, output_dir):
    records = {row["id"]: _read_checkpoint(checkpoint_path(output_dir, row), row) for row in rows}
    if len({_digest(_generation_metadata(r)) for r in records.values()}) != 1:
        raise ValueError("Checkpoints refer to different generation settings or snapshots")
    return records


def release_gpu():
    import torch

    gc.collect()
    torch.cuda.empty_cache()


def load_gpu_model(directory, *, reward=False, seed=SEED):
    import numpy as np
    import torch

    try:
        from transformers import AutoModelForCausalLM, AutoModelForSequenceClassification, AutoTokenizer
    except (ImportError, RuntimeError) as exc:
        if "yaml" not in str(exc).lower():
            raise
        raise RuntimeError("Transformers 4.51.3 requires PyYAML at import time. Add the absolute path "
                           "of a locally staged PyYAML wheel to PYTHONPATH before launching Python.") from exc

    directory = Path(directory).resolve(strict=True)
    # A causal checkpoint passed as the judge can otherwise receive a randomly
    # initialized classification head and produce plausible but meaningless logits.
    config = directory / "config.json"
    if config.is_file():
        architectures = json.loads(config.read_bytes()).get("architectures") or []
        if reward and "Qwen2ForSequenceClassification" not in architectures:
            raise ValueError(f"Expected a Qwen2ForSequenceClassification snapshot in {directory}")
        if not reward and not any(a.endswith(("ForCausalLM", "LMHeadModel")) for a in architectures):
            raise ValueError(f"Expected a causal language model snapshot in {directory}")
    index = directory / "model.safetensors.index.json"
    if reward and index.is_file() and "score.weight" not in json.loads(index.read_bytes())["weight_map"]:
        raise ValueError(f"Missing trained reward head in {index}")
    directory = str(directory)
    if not torch.cuda.is_available():
        raise RuntimeError("A CUDA GPU is required for the generation and reward phases")
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    tokenizer = AutoTokenizer.from_pretrained(directory, local_files_only=True)
    factory = AutoModelForSequenceClassification if reward else AutoModelForCausalLM
    options = dict(local_files_only=True, torch_dtype=torch.bfloat16)
    if reward:
        options["num_labels"] = 1
    # Older on-node environments can lack Accelerate, which device_map requires.
    try:
        model = factory.from_pretrained(directory, device_map="cuda", **options)
    except (ImportError, ValueError) as exc:
        if "accelerate" not in str(exc).lower():
            raise
        model = factory.from_pretrained(directory, **options).to("cuda")
    if reward:
        for module in model.modules():
            if isinstance(module, torch.nn.Dropout):
                module.p = 0
    return tokenizer, model.eval()


def _completion_fields(row, raw, reason):
    public, parsed = public_completion(row, raw)
    record = {"text": public, "json_parse_ok": parsed, "finish_reason": reason,
              "raw_empty": not raw.strip(), "raw_strict_integer_only": bool(re.fullmatch(r"\d+", raw.strip())),
              "raw_no_digits": not re.search(r"\d", raw)}
    if row["arm"] == "m2_structured":
        record["raw_preview"] = raw[:400]
    return record


def _generate_one(row, tokenizer, model, remaining_tokens=None):
    start = time.perf_counter()
    prompt = render_prompt(row, tokenizer)
    batch = tokenizer(prompt, add_special_tokens=False, return_tensors="pt")
    batch = {key: tensor.to("cuda") for key, tensor in batch.items()}
    prompt_tokens = batch["input_ids"].shape[1]
    cap = row["max_new_tokens"]
    if remaining_tokens is not None and prompt_tokens + cap > remaining_tokens:
        raise RuntimeError(f'--max-total-tokens leaves {remaining_tokens} tokens; {row["id"]} '
                           f'requires up to {prompt_tokens + cap}')
    context = getattr(model.config, "max_position_embeddings", None)
    if context is not None and prompt_tokens + cap > context:
        raise ValueError(f'{row["id"]} exceeds model context ({prompt_tokens} + {cap} > {context})')
    eos = model.generation_config.eos_token_id
    if eos is None:
        eos = tokenizer.eos_token_id
    eos_ids = [eos] if isinstance(eos, int) else list(eos or [])
    if not eos_ids:
        raise ValueError("Local model/tokenizer has no end-of-sequence token")
    pad = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else eos_ids[0]
    sequence = model.generate(**batch, max_new_tokens=cap, do_sample=False, num_beams=1,
                              eos_token_id=eos_ids, pad_token_id=pad)
    # Copying back the generated tokens synchronizes the GPU before timing.
    ids = sequence[0, prompt_tokens:].tolist()
    raw, reason, used = finish_completion(tokenizer, ids, eos_ids, row["stop"], cap)
    return {**_completion_fields(row, raw, reason), "max_completion_tokens": cap,
            "prompt_tokens": prompt_tokens, "completion_tokens": used, "generated_tokens": len(ids),
            "wall_time_s": time.perf_counter() - start,
            "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()}


def _model_name(backend, model_dir, explicit_name):
    if explicit_name:
        return explicit_name
    if backend == "openai_api":
        return DEFAULT_API_MODEL
    if model_dir:
        return Path(model_dir).name or Path(model_dir).resolve().name
    return DEFAULT_HF_MODEL


def generate(rows, output_dir, model_dir=None, *, backend="hub_local", model_name=None, reasoning_effort=None,
             base_url=None, max_total_tokens=0, timeout_seconds=120.0, max_retries=5):
    api = backend == "openai_api"
    pending, existing = [], {}
    for row in rows:
        path = checkpoint_path(output_dir, row)
        if not path.exists():
            pending.append(row)
        else:
            existing[row["id"]] = _read_checkpoint(path, row)
    # Earlier runs recorded the frozen model ID even for differently named
    # local directories. Keep it when resuming the same verified snapshot.
    if not api and model_name is None and any(r.get("checkpoint_version", 1) == 1 for r in existing.values()):
        model_name = FROZEN_MODEL
    model_name = _model_name(backend, model_dir, model_name)
    base_url = (base_url or os. environ.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL).rstrip("/") if api else None
    meta = dict(backend=backend, model_name=model_name,
                reasoning_effort=reasoning_effort if api and reasoning_effort != "none" else None,
                base_url=base_url, model_snapshot=None if api else _local_snapshot(model_dir))
    for record in existing.values():
        if _generation_metadata(record) != meta:
            raise ValueError(f'Generation backend, model, endpoint, reasoning effort or snapshot changed for {record["id"]}')
    print(f"Generation: {len(rows) - len(pending)} validated checkpoints, {len(pending)} pending", flush=True)
    if not pending:
        return

    def save(i, row, record):
        record.update(meta, id=row["id"], arm=row["arm"], task=row["task"], source_index=row["source_index"],
                      variant=row["variant"], model=model_name, seed=row.get("seed", SEED), checkpoint_version=CHECKPOINT_VERSION,
                      request_sha256=request_sha256(row))
        record["response_sha256"] = _digest(record)
        _save_json(checkpoint_path(output_dir, row), record)
        print(f'{i}/{len(pending)} {row["id"]} {row["arm"]} {record["finish_reason"]}', flush=True)

    if api:
        key = os. environ.get("OPENAI_API_KEY")
        if not key:
            raise RuntimeError("Set OPENAI_API_KEY for openai_api generation")
        budget = ApiBudget(output_dir, max_total_tokens, existing)
        for i, row in enumerate(pending, 1):
            record = generate_api_one(row, model_name=model_name, reasoning_effort=meta["reasoning_effort"],
                                      base_url=meta["base_url"], api_key=key, timeout_seconds=timeout_seconds,
                                      max_retries=max_retries, budget=budget)
            save(i, row, record)
            budget.commit(row["id"], record["budget_tokens"])
        return

    import torch

    spent = sum(r["prompt_tokens"] + r["generated_tokens"] for r in existing.values())
    tokenizer, model = load_gpu_model(model_dir, seed=rows[0].get("seed", SEED))
    try:
        with torch.inference_mode():
            for i, row in enumerate(pending, 1):
                rec = _generate_one(row, tokenizer, model, max_total_tokens - spent if max_total_tokens else None)
                save(i, row, rec)
                spent += rec["prompt_tokens"] + rec["generated_tokens"]
    finally:
        del model
        release_gpu()


@contextmanager
def _output_lock(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "stage3.lock").open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(f"Another Stage 3 process is using {directory}") from exc
        yield


def _dry_run(rows, args):
    tokenizer = None
    if args.backend == "hub_local" and args.model_dir:
        try:
            from transformers import AutoTokenizer
            directory = args.model_dir.resolve(strict=True)
            tokenizer = AutoTokenizer.from_pretrained(str(directory), local_files_only=True)
        except (ImportError, OSError, ValueError, RuntimeError) as exc:
            print(f"Local tokenizer unavailable ({type(exc).__name__}); using character estimates.", file=sys.stderr)
    print(dry_run_summary(rows, tokenizer, backend=args.backend, model_name=_model_name(
        args.backend, args.model_dir, args.model_name), reasoning_effort=args.reasoning_effort,
        max_total_tokens=args.max_total_tokens))


def _write_report(output_dir, rows, records, responses_sha, logits, rm_snapshot):
    report = build_report(rows, records, logits)
    metadata = _generation_metadata(next(iter(records.values())))
    report.update(metadata, model=metadata["model_name"],
                  responses_sha256=responses_sha, reward_model=REWARD_MODEL, reward_snapshot=rm_snapshot,
                  reward_results_sha256=_digest([responses_sha, rm_snapshot, logits]) if logits is not None else None)
    _save_json(output_dir / (REPORT_NAME + ".json"), report)
    _atomic_write(output_dir / (REPORT_NAME + ".md"), render_markdown(report))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=DATASETS, default="pilot72", help="Frozen evaluation split")
    parser.add_argument("--tasks", choices=TASK_FILTERS, default="all", help="Task subset for every phase")
    parser.add_argument("--backend", choices=("hub_local", "openai_api"), default="hub_local")
    parser.add_argument("--model-name", help="Candidate model name (local directory name or API model ID)")
    parser.add_argument("--model-dir", type=Path, help="Local HF causal LM snapshot, e.g. Qwen2.5-7B-Instruct "
                        "or Qwen2.5-Math-7B-Instruct")
    parser.add_argument("--base-url", default=os. environ.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL,
                        help="Chat API base URL (uses OPENAI_BASE_URL if set)")
    parser.add_argument("--reasoning-effort", choices=("none", "minimal", "low", "medium", "high"),
                        help="API reasoning effort (omit or use none to leave it unspecified)")
    parser.add_argument("--max-total-tokens", type=int, default=0,
                        help="Cumulative generation token limit including existing checkpoints (0 = unlimited)")
    parser.add_argument("--timeout-seconds", type=float, default=120.0, help="Timeout per HTTP attempt")
    parser.add_argument("--max-retries", type=int, default=5, help="Retries after transient HTTP failures")
    parser.add_argument("--rm-dir", type=Path, help="Local Qwen2.5-1.5B-pedagogical-rewardmodel snapshot")
    parser.add_argument("--output-dir", type=Path, help="Checkpoint and report directory (defaults by dataset and task subset)")
    parser.add_argument("--phase", choices=("all", "generate", "score", "reward"), default="all")
    parser.add_argument("--dry-run", action="store_true", help="Verify frozen inputs and print the input-token ledger")
    args = parser.parse_args(argv)
    if args.max_total_tokens < 0 or args.max_retries < 0:
        parser.error("--max-total-tokens and --max-retries must be nonnegative")
    if not math.isfinite(args.timeout_seconds) or args.timeout_seconds <= 0:
        parser.error("--timeout-seconds must be positive and finite")
    if args.backend == "hub_local" or args.reasoning_effort == "none":
        args.reasoning_effort = None
    rows = build_requests(dataset=args.dataset, tasks=args.tasks)
    if args.dry_run:
        _dry_run(rows, args)
        return
    generating = args.phase in ("all", "generate")
    if generating and args.backend == "hub_local" and (args.model_dir is None or not args.model_dir.is_dir()):
        parser.error(f"--model-dir must be a local directory for --phase {args.phase} with hub_local")
    needs_rm = args.phase in ("all", "reward") and any(r["task"] in BRIDGES for r in rows)
    if needs_rm and (args.rm_dir is None or not args.rm_dir.is_dir()):
        parser.error(f"--rm-dir must be a local directory for --phase {args.phase}")
    default_dir = "stage3_gpu" if (args.dataset, args.tasks) == ("pilot72", "all") else f"stage3_{args.dataset}_{args.tasks}"
    out = args.output_dir or AUDIT / default_dir
    with _output_lock(out):
        if generating:
            generate(rows, out, args.model_dir, backend=args.backend, model_name=args.model_name,
                     reasoning_effort=args.reasoning_effort, base_url=args.base_url,
                     max_total_tokens=args.max_total_tokens, timeout_seconds=args.timeout_seconds,
                     max_retries=args.max_retries)
            if args.phase == "generate":
                return
        records = read_records(rows, out)
        if args.model_name and args.model_name != _generation_metadata(next(iter(records.values())))["model_name"]:
            parser.error("--model-name differs from the candidate recorded in the response checkpoints")
        responses_sha = _digest({key: rec["response_sha256"] for key, rec in records.items()})
        logits = rm_snapshot = None
        report_path = out / (REPORT_NAME + ".json")
        if args.phase in ("score", "all") and report_path.is_file():
            # Re-scoring identical checkpoints on CPU preserves existing verified RM results.
            previous = json.loads(report_path.read_bytes())
            old_logits, old_snapshot = previous.get("reward_logits_by_id"), previous.get("reward_snapshot")
            if (old_logits is not None and previous.get("responses_sha256") == responses_sha
                    and previous.get("reward_results_sha256") == _digest([responses_sha, old_snapshot, old_logits])):
                logits, rm_snapshot = old_logits, old_snapshot
        if args.phase in ("score", "all") or not needs_rm:
            _write_report(out, rows, records, responses_sha, logits, rm_snapshot)
        if needs_rm:
            rm_snapshot = _local_snapshot(args.rm_dir)
            logits = compute_reward_logits(rows, records, args.rm_dir)
            _write_report(out, rows, records, responses_sha, logits, rm_snapshot)
        print(f"Wrote {report_path} and {out / (REPORT_NAME + '.md')}", flush=True)


if __name__ == "__main__":
    main()
