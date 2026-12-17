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

from common import HERE, ROOT, encoded, sha
from audit.v3_vceg.v3.gate1_v3.transport_v3 import InvalidModelReply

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
    if (finish == "stop" and isinstance(raw, str) and 0 < len(raw.encode("utf-8")) <= 24000
            and secret not in raw):
        try:
            validate(_json(raw))
        except (ValueError, KeyError, TypeError, AttributeError, AssertionError) as exc:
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


def generation_limit():
    """Release unused judging allocation as immutable family checkpoints accumulate.

    Each unresolved six-arm family can contribute six standalone and six paired
    tasks per judge. The Gate 1 same-model ledger maxima for standalone flags
    are 2263 and 2147, and for pairs 2912 and 1663. Allow a 25% retry margin
    on those task specific maxima, with a 300k minimum judging reservation.
    All judging attempts additionally pass the global transaction breaker.
    """
    from audit.v3_vceg.v3.gate1_v3.eval_v3 import release_comparisons
    complete = list((HERE / 'checkpoints').glob('*.json'))
    counts = dict.fromkeys(('flags','pair'), 6 * (24 - len(complete)))
    for path in complete:
        comparisons = release_comparisons(json.loads(path.read_bytes())['releases'])
        for kind,candidate,comparator in comparisons:
            if kind == 'flags' or candidate != comparator:
                counts[kind] += 1
    upper = counts['flags'] * (2263+2147) + counts['pair'] * (2912+1663)
    reserve = min(435_000, max(300_000, (upper * 5 + 3) // 4))
    return 1_400_000 - reserve

class Transport:
    def __init__(self, run_dir):
        path = run_dir.resolve()
        if path != HERE:
            raise ValueError("Ledger must be under Gate 1 v3")
        self._secret, self._url = _env(ROOT / ".local-config")
        if self._url not in (PRIMARY, ALTERNATE):
            raise TransportError("Unexpected route")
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
                db.execute("""CREATE TABLE IF NOT EXISTS reservations (
                    attempt_id INTEGER PRIMARY KEY REFERENCES attempts(id), provider TEXT, episode_id TEXT,
                    stage TEXT, arm TEXT, phase TEXT, maximum INTEGER NOT NULL)""")
                db.execute("""CREATE VIEW IF NOT EXISTS token_usage AS SELECT r.*, a.model, a.prompt_tokens AS input_tokens,
                    a.completion_tokens AS output_tokens_inclusive, a.completion_tokens-a.reasoning_tokens AS output_tokens,
                    a.reasoning_tokens,a.total_tokens,a.status FROM attempts a JOIN reservations r ON r.attempt_id=a.id""")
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

    def ask(self, key, model, system, payload, *, validate=None, max_tokens=None):
        if model not in MODELS or not isinstance(system,str):
            raise ValueError("Unknown transport model or malformed instructions")
        if _has_oracle_field(payload):
            allowed = (re.fullmatch(r"(outcome_only|observed_work)/P1-\d{3}/judge_flags_[0-9a-f]{64}",key)
                       and (self.path.parent / "generation_freeze.json").is_file()
                       and (self.path.parent / "panel_plan.json").is_file())
            if not allowed:
                raise ValueError("Oracle content outside standalone post-seal audit")
        if JSON_INSTRUCTION not in system:
            system = system.rstrip() + "\n" + JSON_INSTRUCTION
        messages = [{"role":"system","content":system},{"role":"user","content":encoded(payload).decode()}]
        wire = {"model":model,"messages":messages,"response_format":{"type":"json_object"}}
        cap = 2200 if ("blinded" in key or "panel" in key or "judge" in key) else 7500
        cap = max_tokens or cap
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
            legacy_base = "/base/" in key
            max_attempts = 5 if legacy_base else 4
            if prior >= max_attempts:
                last = db.execute("SELECT status,total_tokens FROM attempts WHERE request=? ORDER BY attempt DESC LIMIT 1",(request,)).fetchone()
                if last[0]=="invalid_reply" and last[1] is not None:
                    raise InvalidModelReply("Bounded response attempts exhausted")
                raise TransportError("Bounded transport attempts exhausted")
            for index in range(max_attempts-prior):
                if legacy_base and prior+index:
                    previous=db.execute("SELECT finish_reason,raw FROM attempts WHERE request=? AND status='invalid_reply' ORDER BY attempt DESC LIMIT 1",(request,)).fetchone()
                    wire["messages"]=_repair_messages(messages,previous,validate,self._secret,False)
                    if previous:
                        wire["messages"]=[*wire["messages"],{"role":"user","content":
                            "Use concise fields. The clean hint should ask about an intermediate action in Chinese words. Avoid symbols, equations, derived numbers, placeholder labels and digits in the hint. Use other_unsupported if the complete problem cannot be expressed."}]
                    raw_wire=encoded(wire)
                with self._route() as endpoint:
                    self._pace(model)
                    with self._routing:
                        endpoint = self._active_url
                    label = "primary" if endpoint == PRIMARY else "alternate" if endpoint == ALTERNATE else "configured"
                    connect_failure = False
                    start = time.monotonic()
                    with db:
                        phase = "judging" if "/judge_" in key else "generation"
                        # Each text byte bounds a byte-token; allow framing and hidden role overhead.
                        maximum = len(raw_wire) + 1024 + cap
                        ceiling = 1_400_000 if phase == "judging" else generation_limit()
                        db.execute("BEGIN IMMEDIATE")
                        charged = db.execute("""SELECT COALESCE(SUM(COALESCE(total_tokens,maximum)),0)
                            FROM token_usage""").fetchone()[0]
                        if charged + maximum > ceiling:
                            raise TransportError(f"P1 budget breaker: {phase}, charged/reserved={charged}, next={maximum}, limit={ceiling}")
                        row = db.execute("""INSERT INTO attempts
                          (request,logical_key,model,attempt,status,started_at,prompt_sha256,payload_sha256,endpoint)
                          VALUES(?,?,?,?,'pending',?,?,?,?)""",(request,key,model,prior+index+1,
                          datetime.now(timezone.utc).isoformat(),sha(encoded(wire["messages"])),sha(raw_wire),label)).lastrowid
                        _, episode_id, stage = key.split("/", 2)
                        arm = ("SimGate" if stage.startswith("sim/") else "Cached_b" if stage.startswith("base/") else
                               "NoHistory_Rewrite" if "no_history" in stage else "Unfamiliar_Analogy" if "unfamiliar" in stage
                               else "AlwaysVerified+Full" if stage.startswith("rewrite/") else "shared")
                        db.execute("INSERT INTO reservations VALUES (?,?,?,?,?,?,?)",
                                   (row,"ChatAnywhere",episode_id,stage,arm,phase,maximum))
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
