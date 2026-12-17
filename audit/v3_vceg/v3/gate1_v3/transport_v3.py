"""OpenAI-compatible, proxy-aware JSON transport with a durable per-attempt ledger."""
from __future__ import annotations

import errno
import fcntl
from http.client import HTTPException
import json
import os
import re
import socket
import sqlite3
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing, contextmanager
from datetime import datetime, timezone

from .run_io import HERE, ROOT, encoded, sha, output_path

MODELS = {"gemini-3-flash-preview":1.5, "gpt-5-mini":0.75}
JSON_INSTRUCTION = "Return one JSON object."


PRIMARY = "https://provider.invalid/v1/chat/completions"
ALTERNATE = "https://provider.invalid/v1/chat/completions"


def _connect_failure(exc):
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, ssl.SSLCertVerificationError):
        return False
    if isinstance(reason, (ssl.SSLEOFError, socket.gaierror, ConnectionError, TimeoutError)):
        return True
    if isinstance(reason, ssl.SSLError):
        return reason.reason in {"UNEXPECTED_EOF_WHILE_READING", "EOF_OCCURRED_IN_VIOLATION_OF_PROTOCOL"}
    return isinstance(reason, OSError) and reason.errno in {
        errno.ENETDOWN, errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ETIMEDOUT}


class TransportError(RuntimeError):
    pass


class InvalidModelReply(TransportError):
    """All available completion attempts returned invalid, metered model content."""


class InvalidMetering(TransportError):
    pass


def _env(path):
    """Recognize only the Stage 1 client settings, without sourcing shell code."""
    names = ("OPENAI_API_KEY","OPENAI_BASE_URL","HTTPS_PROXY","HTTP_PROXY","NO_PROXY",
             "https_proxy","http_proxy","no_proxy")
    values = {k:os. environ[k] for k in names if k in os. environ}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            match = re.fullmatch(r"(?:export\s+)?(\w+)\s*=\s*(.*)", line.strip())
            if not match:
                continue
            name, raw = match.groups()
            if name not in names or name in values:
                continue
            if raw.startswith(('"', "'")):
                quote = raw[0]
                quoted = re.fullmatch(rf"{quote}((?:[^{quote}\\]|\\.)*){quote}\s*(?:#.*)?", raw)
                if not quoted:
                    raise TransportError("Malformed quoted transport setting")
                raw = re.sub(rf"\\([{quote}\\])", r"\1", quoted[1])
            else:
                raw = re.split(r"(?:^|\s+)#", raw, maxsplit=1)[0].rstrip()
            values[name] = raw
    for name in names[2:]:
        if name in values:
            os. environ.setdefault(name, values[name])
    key = values.get("OPENAI_API_KEY","").strip()
    if not key or any(ch in key for ch in "\r\n"):
        raise TransportError("Missing or malformed ChatAnywhere credential")
    url = (values.get("OPENAI_BASE_URL") or "https://provider.invalid/v1").rstrip("/")
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
        raise TransportError("Invalid HTTPS completion endpoint")
    if not parts.path:
        url += "/v1"
    if not url.endswith("/chat/completions"):
        url += "/chat/completions"
    return key, url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _unique(pairs):
    obj = {}
    for key, val in pairs:
        if key in obj:
            raise ValueError("Duplicate response field")
        obj[key] = val
    return obj


def _invalid_constant(_value):
    raise ValueError("Nonfinite JSON number")


def _json(raw):
    obj = json.loads(raw, object_pairs_hook=_unique, parse_constant=_invalid_constant)
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    return obj


def _has_oracle_field(value):
    if isinstance(value, dict):
        return any(k in {"target_official_components","official_reference_answer","official_answer",
                         "official_key","target_official_answer"} or _has_oracle_field(v) for k,v in value.items())
    return isinstance(value,(list,tuple)) and any(_has_oracle_field(v) for v in value)


def _usage(data):
    usage = data.get("usage")
    if not isinstance(usage, dict):
        raise InvalidMetering("Missing token usage")
    p,c,t = [usage.get(k) for k in ("prompt_tokens","completion_tokens","total_tokens")]
    if any(type(n) is not int or n < 0 for n in (p,c,t)) or t != p+c or t == 0:
        raise InvalidMetering("Invalid token metering")
    r = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens",usage.get("reasoning_tokens"))
    if r is not None and (type(r) is not int or not 0 <= r <= c):
        raise InvalidMetering("Invalid reasoning metering")
    return p,c,t,r


class Transport:
    def __init__(self, run_dir):
        path = output_path(run_dir)
        if not path.is_relative_to(HERE):
            raise ValueError("Ledger must be under Gate 1 v3")
        self._secret, self._url = _env(ROOT / ".local-config")
        self._opener = urllib.request.build_opener(_NoRedirect())
        self.path = path / "requests.sqlite3"
        self._lock = threading.Lock()
        self._routing = threading.Condition()
        self._probing = self._primary_healthy = False
        self._active_url = self._url
        self._connect_streak = 0
        self._keys, self._next, self._halted = {}, {}, {}
        self._lease = (path / "requests.run.lock").open("a")
        try:
            fcntl.flock(self._lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with closing(self._db()) as db:
                mode = db.execute("PRAGMA journal_mode=WAL").fetchone()[0]
                if mode != "wal":
                    raise TransportError("WAL unavailable")
                db.execute("""CREATE TABLE IF NOT EXISTS attempts (
                  id INTEGER PRIMARY KEY, request TEXT NOT NULL, logical_key TEXT NOT NULL, model TEXT NOT NULL,
                  attempt INTEGER NOT NULL, status TEXT NOT NULL, http INTEGER, started_at TEXT NOT NULL,
                  wall_seconds REAL, prompt_sha256 TEXT NOT NULL, payload_sha256 TEXT NOT NULL,
                  raw TEXT, error TEXT, prompt_tokens INTEGER, completion_tokens INTEGER, total_tokens INTEGER,
                  reasoning_tokens INTEGER, returned_model TEXT, response_id TEXT, finish_reason TEXT,
                  UNIQUE(request, attempt))""")
                columns = {r[1] for r in db.execute("PRAGMA table_info(attempts)")}
                for name, dtype in (("endpoint", "TEXT"), ("route_event", "TEXT"), ("route_seq", "INTEGER")):
                    if name not in columns:
                        db.execute(f"ALTER TABLE attempts ADD COLUMN {name} {dtype}")
                # The attempt ledger is also the durable route journal. Binding
                # replay to the configured origin keeps completed requests resumable.
                self._route_seq = db.execute("SELECT COALESCE(MAX(route_seq),0) FROM attempts").fetchone()[0]
                if self._url == PRIMARY:
                    last = db.execute("SELECT route_event FROM attempts WHERE endpoint=? "
                                      "AND route_event IS NOT NULL ORDER BY route_seq DESC LIMIT 1",
                                      ("primary",)).fetchone()
                    switched = db.execute("SELECT 1 FROM attempts WHERE route_event='failover_after_two' LIMIT 1").fetchone()
                    if switched:
                        self._active_url = ALTERNATE
                    elif last == ("connect_failure_1",):
                        self._connect_streak = 1
                db.execute("UPDATE attempts SET status='interrupted_unknown_delivery' WHERE status='pending'")
                db.commit()
        except BaseException:
            self._lease.close()
            raise

    def _db(self):
        return sqlite3.connect(self.path,timeout=40)

    def close(self):
        try:
            with closing(self._db()) as db:
                busy, *_ = db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                if busy:
                    raise TransportError("Ledger busy on checkpoint")
        finally:
            self._lease.close()

    @contextmanager
    def _route(self):
        # Serialize health probes until the primary yields its first HTTP
        # response. Healthy endpoints retain the configured worker concurrency.
        with self._routing:
            self._routing.wait_for(lambda: not self._probing or self._active_url != PRIMARY)
            endpoint = self._active_url
            probe = endpoint == PRIMARY and not self._primary_healthy
            if probe:
                self._probing = True
        try:
            yield endpoint
        finally:
            if probe:
                with self._routing:
                    self._probing = False
                    self._routing.notify_all()

    def _route_event(self, endpoint, http, connect_failure):
        # Called under the routing lock through commit of the attempt outcome.
        if endpoint != PRIMARY or self._active_url != PRIMARY:
            return None
        if connect_failure:
            self._primary_healthy = False
            self._connect_streak += 1
            if self._connect_streak == 2:
                self._active_url = ALTERNATE
                self._routing.notify_all()
                return "failover_after_two"
            return "connect_failure_1"
        self._connect_streak = 0
        self._primary_healthy = http is not None
        return "primary_reached" if self._primary_healthy else "streak_reset"

    def _pace(self, model):
        while True:
            with self._lock:
                if model in self._halted:
                    raise TransportError(self._halted[model])
                now = time.monotonic()
                delay = self._next.get(model,0) - now
                if delay <= 0:
                    self._next[model] = now + MODELS[model]
                    return
            time.sleep(min(delay,1.0))

    def ask(self, key, model, system, payload, *, validate=None):
        if model not in MODELS or not isinstance(system,str):
            raise ValueError("Unknown transport model or malformed instructions")
        if _has_oracle_field(payload):
            allowed = (re.fullmatch(r"(outcome_only|observed_work)/G0-\d{3}/judge_flags_[0-9a-f]{64}",key)
                       and (self.path.parent / "generation_manifest.json").is_file()
                       and (self.path.parent / "panel_plan.json").is_file())
            if not allowed:
                raise ValueError("Oracle content outside standalone post-seal audit")
        if JSON_INSTRUCTION not in system:
            system = system.rstrip() + "\n" + JSON_INSTRUCTION
        messages = [{"role":"system","content":system},{"role":"user","content":encoded(payload).decode()}]
        wire = {"model":model,"messages":messages,"response_format":{"type":"json_object"}}
        cap = 2200 if ("blinded" in key or "panel" in key or "judge" in key) else 7500
        if model == "gpt-5-mini":
            wire["reasoning_effort"] = "low"
        if model == "gpt-5-mini" and urllib.parse.urlsplit(self._url).hostname == "api.openai.com":
            wire["max_completion_tokens"] = cap
        else:
            wire.update(temperature=0, max_tokens=cap)
        raw_wire = encoded(wire)
        if self._secret.encode() in raw_wire:
            raise TransportError("Credential reflected into request content")
        # The compiler owns the two blind repair attempts. A malformed metered
        # completion consumes a side attempt and is replayed as the same failure.
        compiler_side = tuple(key.split("/")[2:3]) in (("target",), ("anchor",))
        request = sha(encoded([sha(self._url.encode()),key,wire]))
        with self._lock:
            lock = self._keys.setdefault(request,threading.Lock())
        with lock, closing(self._db()) as db:
            for (raw,) in db.execute("SELECT raw FROM attempts WHERE request=? AND status='valid' ORDER BY attempt",(request,)):
                obj = _json(raw)
                if validate is not None:
                    validate(obj)
                return obj
            if compiler_side and db.execute("SELECT 1 FROM attempts WHERE request=? AND status='invalid_reply' "
                                            "AND total_tokens IS NOT NULL", (request,)).fetchone():
                raise InvalidModelReply("Compiler response was incomplete or did not parse as one JSON object")
            prior = db.execute("SELECT COALESCE(MAX(attempt),0) FROM attempts WHERE request=?",(request,)).fetchone()[0]
            outcomes = []
            for index in range(4):
                with self._route() as endpoint:
                    self._pace(model)
                    with self._routing:
                        endpoint = self._active_url
                    label = "primary" if endpoint == PRIMARY else "alternate" if endpoint == ALTERNATE else "configured"
                    connect_failure = False
                    start = time.monotonic()
                    with db:
                        row = db.execute("""INSERT INTO attempts
                          (request,logical_key,model,attempt,status,started_at,prompt_sha256,payload_sha256,endpoint)
                          VALUES(?,?,?,?,'pending',?,?,?,?)""",(request,key,model,prior+index+1,
                          datetime.now(timezone.utc).isoformat(),sha(encoded(messages)),sha(raw_wire),label)).lastrowid
                    http = raw = error = returned = response_id = finish = None
                    p = c = total = reasoning = None
                    delay = 2**(index+1)
                    req = urllib.request.Request(endpoint, data=raw_wire,headers={
                        "Content-Type":"application/json","Authorization":"Bearer "+self._secret,
                        "User-Agent":"VCEG-Gate1-v3/1"})
                    try:
                        with self._opener.open(req,timeout=150) as resp:
                            http = resp.status
                            body = resp.read(2_000_001)
                        if http != 200:
                            raise TransportError("Unexpected success status")
                        if len(body) > 2_000_000:
                            raise ValueError("Oversized response")
                        if self._secret.encode() in body:
                            raise TransportError("Credential reflected by provider")
                        data = _json(body)
                        if self._secret in json.dumps(data,ensure_ascii=False):
                            raise TransportError("Credential reflected by provider")
                        p,c,total,reasoning = _usage(data)
                        returned, response_id = data["model"],data.get("id")
                        if not isinstance(returned,str) or not re.fullmatch(re.escape(model)+r"(?:-\d{4}-\d{2}-\d{2})?",returned):
                            raise TransportError("Provider model identity mismatch")
                        choice, = data["choices"]
                        finish = choice["finish_reason"]
                        raw = choice["message"]["content"]
                        if finish != "stop" or not isinstance(raw,str):
                            raise ValueError("Incomplete response")
                        obj = _json(raw)
                        if validate is not None:
                            validate(obj)
                        status = "valid"
                    except urllib.error.HTTPError as exc:
                        http = exc.code
                        hdr = exc.headers.get("Retry-After","")
                        if hdr.isdigit():
                            delay = max(delay, min(int(hdr),300))
                        with exc:
                            detail = exc.read(16000).lower()
                        throttled = http == 403 and any(term in detail for term in (b"rate limit",b"too many requests","频率".encode()))
                        status = "transient_http" if http in (408,425,429) or http >= 500 or throttled else "failed_http"
                    except (urllib.error.URLError, socket.timeout, HTTPException, OSError) as exc:
                        reason = getattr(exc,"reason",exc)
                        connect_failure = http is None and _connect_failure(exc)
                        error = type(reason).__name__
                        status = "tls_failure" if isinstance(reason,ssl.SSLCertVerificationError) else "unknown_delivery"
                    except TransportError as exc:
                        status,error,raw,returned,response_id,finish = "invalid_provider",str(exc),None,None,None,None
                    except (ValueError,KeyError,TypeError,IndexError,AttributeError,AssertionError) as exc:
                        status,error = "invalid_reply",type(exc).__name__
                    with self._routing, db:
                        self._route_seq += 1
                        event = self._route_event(endpoint, http, connect_failure)
                        db.execute("""UPDATE attempts SET status=?,http=?,wall_seconds=?,raw=?,error=?,prompt_tokens=?,
                           completion_tokens=?,total_tokens=?,reasoning_tokens=?,returned_model=?,response_id=?,finish_reason=?,route_event=?,route_seq=?
                           WHERE id=?""",(status,http,time.monotonic()-start,raw if isinstance(raw,str) else None,error,p,c,total,
                                          reasoning,returned if isinstance(returned,str) else None,
                                          response_id if isinstance(response_id,str) else None,
                                          finish if isinstance(finish,str) else None,event,self._route_seq,row))
                outcomes.append((status,total))
                if status == "valid":
                    return obj
                if compiler_side and status == "invalid_reply" and total is not None:
                    raise InvalidModelReply("Compiler response was incomplete or did not parse as one JSON object")
                message = f"{model} {key}: {status} (HTTP {http}, attempt {row}, {error or 'no detail'})"
                if status in ("failed_http","tls_failure","invalid_provider"):
                    with self._lock:
                        self._halted[model] = message
                    raise TransportError(message)
                if index < 3 and not (endpoint == PRIMARY and connect_failure):
                    with self._lock:
                        self._next[model] = max(self._next.get(model,0),time.monotonic()+delay)
            if all(s == "invalid_reply" and t is not None for s,t in outcomes):
                raise InvalidModelReply(message)
            raise TransportError(message)
