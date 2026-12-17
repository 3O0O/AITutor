"""Durable per-request replay for the Stage 3 CLI. No client or database is opened on import."""
import hashlib
import json
import re
import sqlite3
from urllib.parse import urlsplit

import run_baseline as base
from baseline_transport import require


def digest(obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def model_matches(requested, returned):
    return isinstance(returned, str) and (returned == requested or bool(re.fullmatch(
        re.escape(requested) + r"-[0-9]{4}-[0-9]{2}-[0-9]{2}", returned)))


def native_reasoning_judge(endpoint, model):
    return urlsplit(endpoint).hostname == "api.openai.com" and model_matches("gpt-5-mini", model)


def json_mode_rejected(response):
    if response.status_code not in (400, 415, 422):
        return False
    try:
        error = response.json().get("error")
    except (ValueError, AttributeError):
        return False
    # Many APIs put the parameter name in a separate field, and the rejection in the message.
    message = json.dumps(error, ensure_ascii=False).lower()
    return (("response_format" in message or "json_object" in message)
            and any(s in message for s in ("unsupported", "not supported", "does not support",
                                          "not available", "not permitted", "unknown parameter",
                                          "unrecognized", "not allowed", "extra_forbidden")))


def new_store(path):
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS attempts (
            id INTEGER PRIMARY KEY, run TEXT NOT NULL, request TEXT NOT NULL,
            episode TEXT NOT NULL, stage TEXT NOT NULL, model TEXT NOT NULL,
            prompt_sha256 TEXT NOT NULL, json_mode INTEGER NOT NULL,
            status TEXT NOT NULL, http INTEGER, usage TEXT, raw TEXT, returned_model TEXT,
            response_id TEXT, finish_reason TEXT, tokens INTEGER NOT NULL DEFAULT 0);
        CREATE INDEX IF NOT EXISTS by_request ON attempts(request);
        CREATE TABLE IF NOT EXISTS unsupported_json (endpoint TEXT, model TEXT, PRIMARY KEY(endpoint, model));
    """)
    return db


class CachedCalls:
    def __init__(self, db, client, endpoint, args, run, caps):
        parsed = urlsplit(endpoint)
        require(parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password
                and not parsed.query and not parsed.fragment, "Expected an HTTPS completion endpoint")
        self.db, self.client, self.endpoint = db, client, endpoint
        self.args, self.run, self.caps = args, run, caps
        count, tokens = db.execute("SELECT count(*),coalesce(sum(tokens),0) FROM attempts WHERE run=?",
                                   (run,)).fetchone()
        require(count <= args.max_requests and tokens <= args.max_total_tokens,
                "Cumulative run request or token cap exceeded")

    def for_item(self, key, anchor_lock=None):
        def call(stage, messages, validate):
            judge = stage.endswith("_judge")
            model = self.args.judge_model if judge else self.args.tutor_model
            effort = self.args.judge_reasoning_effort if judge else self.args.reasoning_effort
            payload = {"model": model, "messages": messages, "max_tokens": self.caps[stage], "temperature": 0}
            if judge and native_reasoning_judge(self.endpoint, model):
                # The native reasoning endpoint uses a completion budget (including
                # reasoning) and its default sampling. Preserve proxy/cache payloads.
                payload["max_completion_tokens"] = payload.pop("max_tokens")
                del payload["temperature"]
            if effort:
                payload["reasoning_effort"] = effort
            request = digest([self.endpoint, key, stage, payload, self.args.json_mode,
                              anchor_lock if stage == "M2-Teach" else None])
            cached = self.db.execute("SELECT raw FROM attempts WHERE request=? AND status='valid'", (request,)).fetchone()
            if cached:
                obj = base.strict_json(cached[0])
                validate(obj)
                return obj

            while True:
                prev = self.db.execute("SELECT status FROM attempts WHERE request=?", (request,)).fetchall()
                failures = [r[0] for r in prev if r[0] != "unsupported_json"]
                require(self.args.retry_uncertain or not any(s in ("pending", "unknown") for s in failures),
                        "A prior request has unknown billing or delivery. Inspect attempts before --retry-uncertain.")
                require(len(failures) <= self.args.retries, f"Retry allowance exhausted for {stage}")
                count, tokens = self.db.execute("SELECT count(*),coalesce(sum(tokens),0) FROM attempts WHERE run=?",
                                                (self.run,)).fetchone()
                require(count < self.args.max_requests and tokens < self.args.max_total_tokens,
                        "Cumulative run request or token cap reached")
                unsupported = self.db.execute("SELECT 1 FROM unsupported_json WHERE endpoint=? AND model=?",
                                              (self.endpoint, model)).fetchone()
                json_mode = self.args.json_mode and not unsupported
                current = dict(payload)
                if json_mode:
                    current["response_format"] = {"type": "json_object"}
                with self.db:
                    row_id = self.db.execute("""
                        INSERT INTO attempts(run,request,episode,stage,model,prompt_sha256,json_mode,status)
                        VALUES(?,?,?,?,?,?,?,'pending')""", (self.run, request, key, stage, model,
                                                            base.digest(messages), int(bool(json_mode)))).lastrowid
                try:
                    response = self.client.post(self.endpoint, json=current, timeout=180, allow_redirects=False)
                except base.requests.RequestException:
                    with self.db:
                        self.db.execute("UPDATE attempts SET status='unknown' WHERE id=?", (row_id,))
                    raise base.HaltRun("Request delivery is uncertain; inspect attempts before retrying") from None

                try:
                    data = response.json()
                except ValueError:
                    data = {}
                if not isinstance(data, dict):
                    data = {}
                usage = data.get("usage")
                status = response.status_code
                raw = returned = response_id = finish = None
                tokens_used = 0
                try:
                    tokens_used = base.metered_tokens({"http_status": status, "usage": usage})
                    if status == 200:
                        returned, response_id = data.get("model"), data.get("id")
                        require(model_matches(model, returned), "Unexpected returned model identity")
                        choices = data.get("choices")
                        require(isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict),
                                "Invalid completion choices")
                        finish = choices[0].get("finish_reason")
                        raw = (choices[0].get("message") or {}).get("content")
                        require(isinstance(raw, str) and finish == "stop", "Incomplete completion")
                        obj = base.strict_json(raw)
                        require(isinstance(obj, dict), "Completion must be a JSON object")
                        validate(obj)
                        result = "valid"
                    elif json_mode and json_mode_rejected(response):
                        result = "unsupported_json"
                    else:
                        result = "transient_http" if status == 429 or 500 <= status < 600 else "failed_http"
                except (base.HaltRun, ValueError, TypeError, AttributeError) as exc:
                    result = "invalid_reply"
                    if str(exc) == "Unexpected returned model identity" or "metered" in str(exc) or "usage" in str(exc):
                        result = "provider_error"
                if self.client.auth.key in json.dumps([raw, usage, returned, response_id, finish], ensure_ascii=False):
                    result, raw, usage, returned, response_id, finish = "credential_reflected", None, None, None, None, None
                with self.db:
                    self.db.execute("""
                        UPDATE attempts SET status=?,http=?,usage=?,raw=?,returned_model=?,response_id=?,
                                            finish_reason=?,tokens=? WHERE id=?""",
                                    (result, status, json.dumps(usage), raw, returned, response_id, finish, tokens_used, row_id))
                    if result == "unsupported_json":
                        self.db.execute("INSERT OR IGNORE INTO unsupported_json VALUES(?,?)", (self.endpoint, model))
                require(tokens + tokens_used <= self.args.max_total_tokens, "Cumulative run token cap exceeded")
                if result == "valid":
                    return obj
                require(result in ("unsupported_json", "invalid_reply", "transient_http"),
                        f"Completion halted at {stage} ({result}, HTTP {status})")
        return call
