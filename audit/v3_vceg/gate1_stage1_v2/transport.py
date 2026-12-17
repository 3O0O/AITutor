"""Metered, checkpointed calls for this replay. Raw response bodies on errors are never persisted."""
import fcntl
import json
import os
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timezone

from audit.v2_certify.gate0_probe import probe_transport as shared
from . import replay_io as io

base = shared.base
digest = shared.digest
parse_body = shared.parse_body
model_matches = shared.model_matches
native_reasoning_judge = shared.native_reasoning_judge
token_counts = shared.token_counts
json_mode_rejected = shared.json_mode_rejected
_lock = threading.Lock()
_next_start = {}
_cooldown = {}
_halted = set()
_run_leases = {}
_request_locks = {}
_schema_failures = {}
# Thread-local Sessions retain their own headers/cookies/auth. Sharing only the
# adapter lets a worker reuse a verified TLS connection returned by a peer.
_https = base.requests.adapters.HTTPAdapter(pool_connections=8, pool_maxsize=7,
                                           pool_block=True, max_retries=0)
_MAX_REPAIR_BYTES = 24000
_PARSE_ERRORS = (ValueError, KeyError, TypeError, AttributeError, AssertionError, base.HaltRun)


def _parser_diagnostic(exc, secret):
    """Expose wire syntax, grounding and schema errors, without verifier outcomes."""
    tb = exc.__traceback__
    while tb.tb_next:
        tb = tb.tb_next
    origin = tb.tb_frame
    if origin.f_code.co_name == "validate_for_transport" and exc.__context__ is not None:
        return _parser_diagnostic(exc.__context__, secret)
    if isinstance(exc, json.JSONDecodeError):
        return f"JSON syntax: {exc.msg}, line {exc.lineno}, column {exc.colno}"
    filename = os.path.basename(origin.f_code.co_filename)
    function = origin.f_code.co_name
    if (filename == "spec.py" and origin.f_globals.get("__name__") == "audit.v3_vceg.formal.spec"
            or filename in ("arms.py", "baseline_transport.py", "probe_transport.py", "posthoc_audit.py")
            and function in ("_obj", "_score", "_string", "_mapping_reply", "validate", "unique_fields",
                             "invalid_constant", "parse_body", "require")
            or filename == "formal_generation.py" and function in ("_bound_spec", "_check_baseline")):
        detail = str(exc)
        # _check_baseline also runs a semantic hint check, outside this repair channel.
        if secret not in detail and not detail.startswith("In cached_b ask a concrete"):
            return detail[:300]
    return None


def _repair_messages(messages, prior_invalid, validate, secret, blinded):
    # Only the same request's own last invalid attempt is eligible. Re-run its
    # parser to recover exact structural feedback even from an older ledger.
    # Never pass peer drafts, verifier verdicts, or truncated model output.
    if prior_invalid is None:
        return messages
    finish, raw = prior_invalid
    turns = list(messages)
    instruction = "Return one complete JSON object matching all fields and types of the original schema."
    if (finish == "stop" and isinstance(raw, str) and 0 < len(raw.encode("utf-8")) <= _MAX_REPAIR_BYTES
            and secret not in raw):
        try:
            parse_body(raw, validate)
        except _PARSE_ERRORS as exc:
            detail = _parser_diagnostic(exc, secret)
            if detail:
                turns.append({"role":"assistant", "content":raw})
                instruction += (" Correct the schema error in your previous reply, keep the other required"
                                " fields, and return the full replacement. Parser diagnostic: " + detail)
    if finish == "length":
        instruction += " The previous output was truncated. Use concise field values and finish the JSON."
    if blinded:
        instruction += (" Use the original rubric's exact field names and permitted verdict values,"
                        " a brief JSON string reason, and no markdown or extra text.")
    return [*turns, {"role":"user", "content":instruction}]


def pace(model):
    while True:
        with _lock:
            if model in _halted:
                raise RuntimeError("Provider refused authorization or quota for this run")
            now = time.monotonic()
            delay = max(_next_start.get(model, 0), _cooldown.get(model, 0)) - now
            if delay <= 0:
                _next_start[model] = now + (1.5 if model.startswith("gemini") else 0.75)
                return
        time.sleep(min(delay, 30))


def delay_provider(model, seconds):
    with _lock:
        _cooldown[model] = max(_cooldown.get(model, 0), time.monotonic() + seconds)


def call_model(episode, arm, condition, stage, model, messages, validate, cap):
    if model not in ("gpt-5-mini", "gemini-3-flash-preview"):
        raise ValueError("Unexpected model")
    logical = digest([str(io.LEDGER), episode, arm, condition, stage, model, messages, cap])
    with _lock:
        if io.LEDGER not in _run_leases:
            # The kernel drops this exclusive lease on exit, including SIGKILL.
            lease = io.LEDGER.with_suffix(".run.lock").open("a")
            try:
                fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                lease.close()
                raise RuntimeError("Another live process owns this request ledger") from None
            _run_leases[io.LEDGER] = lease
        request_lock = _request_locks.setdefault(logical, threading.Lock())
    # A duplicate in this invocation waits for the original call's receipt.
    with request_lock:
        return _call_model(episode, arm, condition, stage, model, messages, validate, cap)


def _call_model(episode, arm, condition, stage, model, messages, validate, cap):
    shared.LEDGER = io.LEDGER
    client, endpoint = shared.client_settings()
    if client.get_adapter(endpoint) is not _https:
        client.mount("https://", _https)
    endpoint_hash = digest(endpoint)
    effort = "low" if model == "gpt-5-mini" else None
    payload = {"model":model, "messages":messages, "temperature":0, "max_tokens":cap}
    if native_reasoning_judge(endpoint, model):
        del payload["temperature"]
        payload["max_completion_tokens"] = payload.pop("max_tokens")
    if effort:
        payload["reasoning_effort"] = effort
    request = digest([endpoint_hash, episode, arm, condition, stage, payload])
    with closing(sqlite3.connect(io.LEDGER, timeout=60)) as db:
        rejected_cache = None
        for number, raw in db.execute("SELECT attempt,raw FROM attempts WHERE request=? AND status='valid' "
                                      "ORDER BY attempt", (request,)):
            try:
                return parse_body(raw, validate)
            except _PARSE_ERRORS:
                # An old validator accepted it. Preserve that evidence; select
                # the first reply that passes the validator actually in use.
                rejected_cache = (number, "stop", raw)
        with db:
            # There is no live owner of this logical task. Preserve the row,
            # timestamp and null metering: the previous delivery is unknown.
            db.execute("UPDATE attempts SET status='interrupted_unknown_delivery' "
                       "WHERE request=? AND status='pending'", (request,))
        prior = db.execute("SELECT attempt,status,error,finish_reason FROM attempts WHERE request=? ORDER BY attempt", (request,)).fetchall()
        if any(status == "credential_reflected" for _,status,_,_ in prior):
            raise RuntimeError(f"{episode}/{arm}/{stage}: prior response reflected a credential")
        # A new invocation may resume after a corrected authorization/quota failure.
        blinded = arm == "blinded_panel" and stage.startswith(("blinded_flags_", "blinded_pair_"))
        # A fresh process, including one resuming with an upgraded schema or
        # repair protocol, has a bounded allowance. Other callers sharing this
        # logical request in this process do not reset its quota.
        failure_key = (io.LEDGER, request)
        invalid_count = _schema_failures.get(failure_key, 0)
        for attempt in range(len(prior)+1, len(prior)+13):
            if invalid_count >= 5:
                break
            pace(model)
            json_mode = not db.execute("SELECT 1 FROM no_json WHERE endpoint_hash=? AND model=?",
                                       (endpoint_hash,model)).fetchone()
            current = dict(payload)
            prior_invalid = db.execute("SELECT attempt, finish_reason, raw FROM attempts "
                                       "WHERE request=? AND status='invalid_reply' AND http=200 "
                                       "ORDER BY attempt DESC LIMIT 1", (request,)).fetchone()
            if rejected_cache and (not prior_invalid or rejected_cache[0] > prior_invalid[0]):
                prior_invalid = rejected_cache
            current["messages"] = _repair_messages(messages, prior_invalid[1:] if prior_invalid else None,
                                                   validate, client.auth.key, blinded)
            cap_key = "max_completion_tokens" if "max_completion_tokens" in current else "max_tokens"
            if any(p[3] == "length" for p in prior):
                current[cap_key] = min(cap * 2, 16000)
            if json_mode:
                current["response_format"] = {"type":"json_object"}
            with db:
                rowid = db.execute("""INSERT INTO attempts
                (request,episode,arm,condition,stage,model,attempt,status,started_at,prompt_sha256,cap,effort,json_mode)
                VALUES(?,?,?,?,?,?,?,'pending',?,?,?,?,?)""",
                (request,episode,arm,condition,stage,model,attempt,datetime.now(timezone.utc).isoformat(),
                 digest(current["messages"]),current[cap_key],effort,json_mode)).lastrowid
            start = time.monotonic()
            usage = raw = returned = finish = error = status = response_id = None
            prompt = completion = total = reasoning = None
            retry_delay = min(2 ** min(attempt, 6), 60)
            obj = None
            try:
                response = client.post(endpoint,json=current,timeout=180,allow_redirects=False)
                status = response.status_code
                if response.headers.get("Retry-After","").isdigit():
                    retry_delay = max(retry_delay, int(response.headers["Retry-After"]))
                try:
                    data = response.json()
                except ValueError:
                    data = {}
                if not isinstance(data,dict):
                    data = {}
                if client.auth.key in response.text or client.auth.key in json.dumps(data, ensure_ascii=False):
                    result = "credential_reflected"
                else:
                    usage = data.get("usage")
                    try:
                        prompt,completion,total = token_counts(usage)
                        base.metered_tokens({"http_status":status,"usage":usage})
                        if usage:
                            details = usage.get("completion_tokens_details") or {}
                            reasoning = details.get("reasoning_tokens",usage.get("reasoning_tokens"))
                            if reasoning is not None and (type(reasoning) is not int or reasoning < 0):
                                raise ValueError("Invalid token count")
                    except (base.HaltRun,ValueError,AttributeError):
                        result = "provider_error"
                    else:
                        if status == 200:
                            returned,response_id = data.get("model"),data.get("id")
                            choices = data.get("choices")
                            choice = choices[0] if isinstance(choices,list) and len(choices)==1 and isinstance(choices[0],dict) else {}
                            finish = choice.get("finish_reason")
                            msg = choice.get("message")
                            raw = msg.get("content") if isinstance(msg,dict) else None
                            if not model_matches(model,returned):
                                result = "provider_error"
                                error = "model_identity"
                            elif finish != "stop" or not isinstance(raw,str):
                                result = "invalid_reply"
                                error = "finish_or_empty"
                            else:
                                try:
                                    obj = parse_body(raw,validate)
                                    result = "valid"
                                except _PARSE_ERRORS as exc:
                                    result = "invalid_reply"
                                    error = _parser_diagnostic(exc, client.auth.key) or type(exc).__name__
                        elif json_mode and json_mode_rejected(response):
                            result = "unsupported_json"
                        elif (status in (408, 425, 429) or 500 <= status < 600 or
                              (status == 403 and any(term in response.text.casefold() for term in
                               ("rate limit", "too many requests", "requests per minute", "频率限制", "请求过于频繁")))):
                            result = "transient_http"
                        else:
                            result = "failed_http"
            except base.requests.RequestException as exc:
                error = type(exc).__name__
                # ConnectTimeout explicitly denotes a failure to establish a connection.
                result = "connect_timeout" if isinstance(exc,base.requests.ConnectTimeout) else "unknown_delivery"
            elapsed = time.monotonic()-start
            with db:
                db.execute("""UPDATE attempts SET status=?,http=?,prompt_tokens=?,completion_tokens=?,
                reasoning_tokens=?,total_tokens=?,wall_seconds=?,usage_json=?,raw=?,finish_reason=?,
                returned_model=?,error=?,response_id=? WHERE id=?""",
                (result,status,prompt,completion,reasoning,total,elapsed,json.dumps(usage) if usage is not None else None,
                 raw if isinstance(raw,str) else None,finish,returned,error,response_id,rowid))
                if result == "unsupported_json":
                    db.execute("INSERT OR IGNORE INTO no_json VALUES(?,?)",(endpoint_hash,model))
            if result == "valid":
                return obj
            if result == "failed_http" and status in (401, 402, 403):
                with _lock:
                    _halted.add(model)
            if result not in ("unsupported_json","transient_http","invalid_reply","connect_timeout","unknown_delivery"):
                raise RuntimeError(f"{episode}/{arm}/{stage}: {result} (HTTP {status}, attempt id {rowid})")
            prior.append((attempt,result,error,finish))
            if result in ("transient_http", "connect_timeout", "unknown_delivery"):
                delay_provider(model, retry_delay)
            elif result == "invalid_reply":
                invalid_count += 1
                _schema_failures[failure_key] = invalid_count
        if invalid_count >= 5:
            raise RuntimeError(f"{episode}/{arm}/{stage}: schema retry budget exhausted")
        raise RuntimeError(f"{episode}/{arm}/{stage}: transient service unavailable after paced retries")
