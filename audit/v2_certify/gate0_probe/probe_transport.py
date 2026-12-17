"""Stage-3-compatible requests with transactional, per-attempt measurement."""
import hashlib
import json
import os
import sqlite3
import sys
import threading
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[1] / "longtutor" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import run_baseline as base
from baseline_summary import token_counts
from stage3_transport import json_mode_rejected, model_matches, native_reasoning_judge

LEDGER = HERE / "requests.sqlite3"
_local = threading.local()
_init_lock = threading.Lock()
_initialized = False
# A maximum of four wire attempts per logical call, including the first.
MAX_ATTEMPTS = 4


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def initialize():
    global _initialized
    with _init_lock:
        if _initialized:
            return
        base.load_env(base.ENV_PATH, ("OPENAI_API_KEY", "OPENAI_BASE_URL"))
        if not os.getenv("OPENAI_API_KEY", "").strip():
            raise RuntimeError("Stage 3 OPENAI_API_KEY is missing")
        with closing(sqlite3.connect(LEDGER, timeout=60)) as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS attempts (
              id INTEGER PRIMARY KEY, request TEXT NOT NULL, episode TEXT NOT NULL,
              arm TEXT NOT NULL, condition TEXT NOT NULL, stage TEXT NOT NULL, model TEXT NOT NULL,
              attempt INTEGER NOT NULL, status TEXT NOT NULL, http INTEGER, prompt_tokens INTEGER,
              completion_tokens INTEGER, reasoning_tokens INTEGER, total_tokens INTEGER,
              wall_seconds REAL, started_at TEXT NOT NULL, usage_json TEXT, raw TEXT, finish_reason TEXT,
              returned_model TEXT, error TEXT, prompt_sha256 TEXT NOT NULL, cap INTEGER NOT NULL,
              effort TEXT, json_mode INTEGER, response_id TEXT, UNIQUE(request,attempt));
            CREATE TABLE IF NOT EXISTS no_json(endpoint_hash TEXT, model TEXT, PRIMARY KEY(endpoint_hash,model));
            """)
        _initialized = True


def client_settings():
    initialize()
    if not hasattr(_local, "client"):
        _local.client = base.requests.Session()
        _local.client.auth = base.BearerAuth(os. environ["OPENAI_API_KEY"])
    endpoint = base.completion_url(os. environ.get("OPENAI_BASE_URL") or base.CHATANYWHERE_BASE)
    parsed = urlsplit(endpoint)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment):
        raise RuntimeError("Invalid HTTPS completion endpoint configuration")
    return _local.client, endpoint


def parse_body(raw, validate):
    obj = base.strict_json(raw)
    if not isinstance(obj, dict):
        raise ValueError("Expected JSON object")
    validate(obj)
    return obj


def call_model(episode, arm, condition, stage, model, messages, validate, cap):
    if model not in ("gpt-5-mini", "gemini-3-flash-preview"):
        raise ValueError("Unexpected model")
    client, endpoint = client_settings()
    endpoint_hash = digest(endpoint)
    effort = "low" if model == "gpt-5-mini" else None
    payload = {"model":model, "messages":messages, "temperature":0, "max_tokens":cap}
    if native_reasoning_judge(endpoint, model):
        del payload["temperature"]
        payload["max_completion_tokens"] = payload.pop("max_tokens")
    if effort:
        payload["reasoning_effort"] = effort
    request = digest([endpoint_hash, episode, arm, condition, stage, payload])
    with closing(sqlite3.connect(LEDGER, timeout=60)) as db:
        cached = db.execute("SELECT raw FROM attempts WHERE request=? AND status='valid'", (request,)).fetchone()
        if cached:
            return parse_body(cached[0], validate)
        prior = db.execute("SELECT attempt,status,error,finish_reason FROM attempts WHERE request=? ORDER BY attempt", (request,)).fetchall()
        if any(status in ("pending","unknown_delivery","credential_reflected","provider_error") for _,status,_,_ in prior):
            raise RuntimeError(f"{episode}/{arm}/{stage}: prior attempt needs delivery/usage review")
        for attempt in range(len(prior)+1,MAX_ATTEMPTS+1):
            json_mode = not db.execute("SELECT 1 FROM no_json WHERE endpoint_hash=? AND model=?",
                                       (endpoint_hash,model)).fetchone()
            current = dict(payload)
            if prior and prior[-1][1] == "invalid_reply":
                correction = "Return one complete JSON object. Follow every required field, value type and constraint in the original schema."
                if prior[-1][2]:
                    correction += " Validation feedback: " + prior[-1][2]
                current["messages"] = [*messages, {"role":"user","content":correction}]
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
            retry_delay = min(2 ** (attempt-1),8)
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
                if client.auth.key in response.text:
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
                                except (ValueError,KeyError,TypeError,AttributeError,AssertionError,base.HaltRun) as exc:
                                    result = "invalid_reply"
                                    # Errors describe local schema validations; never persist arbitrary exception text.
                                    error = type(exc).__name__
                                    # Hand-written schema validators contain safe structural diagnostics.
                                    if type(exc) is ValueError and exc.__traceback__:
                                        tb = exc.__traceback__
                                        while tb.tb_next:
                                            tb = tb.tb_next
                                        if Path(tb.tb_frame.f_code.co_filename).name in ("arms.py","eval_gate0_probe.py"):
                                            detail = str(exc)[:240]
                                            if client.auth.key not in detail:
                                                error = detail
                        elif json_mode and json_mode_rejected(response):
                            result = "unsupported_json"
                        elif status == 429 or 500 <= status < 600:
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
            if result not in ("unsupported_json","transient_http","invalid_reply","connect_timeout"):
                raise RuntimeError(f"{episode}/{arm}/{stage}: {result} (HTTP {status}, attempt id {rowid})")
            prior.append((attempt,result,error,finish))
            if attempt < MAX_ATTEMPTS:
                time.sleep(retry_delay)
        raise RuntimeError(f"{episode}/{arm}/{stage}: retry budget exhausted; see requests.sqlite3")
