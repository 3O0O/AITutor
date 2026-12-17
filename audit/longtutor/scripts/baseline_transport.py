"""Metered OpenAI-compatible transport for the frozen LongTutor baseline."""
import json
import sys
import time
from decimal import Decimal
from urllib.parse import urlsplit

import requests

from baseline_summary import token_counts


OPENROUTER_BASE = "https://openrouter.ai/api/v1"
CHATANYWHERE_BASE = "https://provider.invalid/v1"
MODELS = {
    "chatanywhere": {
        "tutor": ("deepseek-v3.2", "gpt-5-mini", "gemini-2.5-flash"),
        "judge": ("gemini-3-flash-preview", "gemini-3-flash-preview-nothinking", "gemini-2.5-flash"),
    },
    "openrouter": {
        "tutor": ("deepseek/deepseek-v3.2",),
        "judge": ("google/gemini-3-flash-preview",),
    },
}


class HaltRun(BaseException):
    """Escape upstream 'except Exception' handlers that silently score failures."""


class BearerAuth(requests.auth.AuthBase):
    """Explicit session authentication takes precedence over requests' netrc lookup."""

    def __init__(self, key):
        self.key = key

    def __call__(self, request):
        request.headers["Authorization"] = f"Bearer {self.key}"
        return request


def require(condition, reason):
    if not condition:
        raise HaltRun(reason)


def strict_json(text):
    def unique_fields(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("Duplicate JSON field")
        return obj

    def invalid_constant(_):
        raise ValueError("Non-finite JSON number")

    return json.loads(text, object_pairs_hook=unique_fields, parse_constant=invalid_constant)


def write_line(path, obj):
    data = (json.dumps(obj, ensure_ascii=False, allow_nan=False) + "\n").encode()
    with path.open("a+b") as file:
        # A valid final JSONL record can lack a line terminator. Preserve it on resume.
        if file.tell():
            file.seek(-1, 2)
            if file.read(1) != b"\n":
                data = b"\n" + data
        file.write(data)


def model_matches(provider, requested, returned):
    if not isinstance(returned, str):
        return False
    names = [name for options in MODELS[provider].values() for name in options]
    # A separately approved variant (e.g. -nothinking) takes priority over the
    # shorter model's snapshot prefix. OpenRouter can omit its vendor namespace.
    for name in sorted(names, key=len, reverse=True):
        alias = name.rsplit("/", 1)[-1] if provider == "openrouter" and "/" not in returned else name
        if returned == alias or returned.startswith((alias + "-", alias + ":")):
            return name == requested
    return False


def metered_tokens(row):
    try:
        _, _, total = token_counts(row.get("usage"))
    except ValueError:
        raise HaltRun("Invalid usage in request ledger") from None
    require(row["http_status"] != 200 or total is not None,
            "Successful HTTP response has no metered token total")
    return total or 0


def completion_url(base):
    base = base.rstrip("/")
    if not urlsplit(base).path:
        base += "/v1"
    return base if base.endswith("/chat/completions") else base + "/chat/completions"


def verify_cap(client, approved):
    try:
        response = client.get(OPENROUTER_BASE + "/key", timeout=20, allow_redirects=False)
        require(response.status_code == 200, f"Credit-cap preflight HTTP {response.status_code}")
        data = response.json()["data"]
        limit = Decimal(str(data["limit"]))
        remaining = Decimal(str(data["limit_remaining"]))
        require(limit.is_finite() and remaining.is_finite() and 0 < remaining <= limit <= approved
                and "limit_reset" in data and data["limit_reset"] is None
                and data.get("include_byok_in_limit") is True,
                "Use a positive non-resetting key cap within the approved USD budget, including BYOK")
    except Exception:
        raise HaltRun("Could not verify OpenRouter key cap") from None


class CompletionTransport:
    def __init__(self, client, url, run, args, ledger, used, elapsed_offset):
        self.client = client
        self.url = url
        self.log = run / "requests.jsonl"
        self.provider = args.provider
        self.tutor_reasoning_effort = args.tutor_reasoning_effort
        self.retries = args.retries
        self.remaining = {"tutor": args.max_tutor_calls, "judge": args.max_judge_calls}
        self.token_cap = args.max_total_tokens
        self.used = used
        self.elapsed_offset = elapsed_offset
        self.replay = {(r["_key"], r["requested"], r["prompt_sha256"]): r for r in ledger if r["valid"]}

    def check_secrets(self, row, obj):
        encoded_key = json.dumps(self.client.auth.key, ensure_ascii=False)[1:-1]
        if encoded_key in json.dumps(obj, ensure_ascii=False):
            for key in ("id", "model", "provider", "usage", "finish_reason", "content"):
                row.pop(key, None)
            row.update(valid=False, error="credential reflected")
            raise HaltRun("Credential reflected in response")

    def record(self, row):
        row["elapsed_seconds"] = time.monotonic() + self.elapsed_offset
        try:
            self.check_secrets(row, row)
        finally:
            write_line(self.log, row)

    def check_reply(self, row, validate):
        require(model_matches(self.provider, row["requested"], row.get("model")), "Unexpected returned model")
        require(row.get("finish_reason") == "stop", "Incomplete generation (finish_reason)")
        content = row.get("content")
        require(isinstance(content, str), "Missing completion content")
        try:
            obj = strict_json(content)
        except ValueError:
            raise HaltRun("Invalid completion JSON") from None
        require(isinstance(obj, dict), "Reply must be a JSON object")
        self.check_secrets(row, obj)
        validate(obj)
        return content

    def complete(self, key, role, prompt_hash, payload, validate):
        model = payload["model"]
        prev = self.replay.get((key, model, prompt_hash))
        if prev is not None:
            # Reuse successful calls from an interrupted item after rechecking their schema.
            return self.check_reply(prev, validate)
        if role == "tutor" and self.tutor_reasoning_effort is not None:
            payload["reasoning_effort"] = self.tutor_reasoning_effort
        for attempt in range(self.retries + 1):
            require(self.used < self.token_cap, "Cumulative token cap reached")
            require(self.remaining[role] > 0, f"{role} call cap reached")
            self.remaining[role] -= 1
            row = {"_key": key, "role": role, "requested": model, "prompt_sha256": prompt_hash,
                   "attempt": attempt + 1, "http_status": None, "valid": False}
            try:
                response = self.client.post(self.url, json=payload, timeout=180, allow_redirects=False)
            except (requests.Timeout, requests.ConnectionError) as exc:
                failure = type(exc).__name__
                row["error"] = failure
                transient = True
            except requests.RequestException as exc:
                row["error"] = type(exc).__name__
                self.record(row)
                raise HaltRun("Completion transport failed") from None
            else:
                status = row["http_status"] = response.status_code
                if status == 200:
                    content = self.accept_response(response, row, validate)
                    require(self.used <= self.token_cap, "Cumulative token cap exceeded")
                    return content
                # Some gateways meter rejected requests. Discard their error messages.
                try:
                    data = response.json()
                except ValueError:
                    data = None
                if isinstance(data, dict):
                    row["usage"] = data.get("usage")
                failure = f"HTTP {status}"
                transient = status == 429 or 500 <= status <= 599
            self.record(row)
            self.used += metered_tokens(row)
            require(transient and attempt < self.retries, f"Completion failed ({failure})")
            require(self.used < self.token_cap, f"Cumulative token cap reached after {failure}")
            require(self.remaining[role] > 0, f"{role} call cap reached after {failure}")
            delay = 2 ** min(attempt, 3)
            print(f"Retrying {role} after {failure} in {delay}s (retry {attempt + 1}/{self.retries})",
                  file=sys.stderr)
            time.sleep(delay)

    def accept_response(self, response, row, validate):
        # Keep returned identifiers and usage even if the model, finish reason or schema fails validation.
        try:
            data = response.json()
            require(isinstance(data, dict), "Invalid completion envelope")
            row.update({k: data.get(k) for k in ("model", "provider", "id", "usage")})
            choices = data.get("choices")
            require(isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict),
                    "Invalid completion choices")
            choice = choices[0]
            row["finish_reason"] = choice.get("finish_reason")
            message = choice.get("message")
            row["content"] = message.get("content") if isinstance(message, dict) else None
            self.used += metered_tokens(row)
            content = self.check_reply(row, validate)
            row["valid"] = True
            return content
        finally:
            self.record(row)
