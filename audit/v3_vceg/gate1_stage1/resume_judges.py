"""Resume the sealed panel through the original metered transport, at a shared wire rate."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import math
import re
import sqlite3
import sys
import threading
import time
from types import FunctionType

from audit.v2_certify.gate0_probe import probe_transport as transport
from . import eval_gate1_stage1 as evaluation
from . import replay_io as io
from .arms import validate_for_transport
from .resume_generation import wire_identity

CLARIFICATION = "Return one JSON object."
SUFFIX = "_json_instruction"
UNKNOWN_PRIOR_403 = "historical_403_unclassified"
MISSING = "no_http_category"
FATAL = {"auth", "quota", "forbidden", "unclassified_403", "refusal", "endpoint_policy_block"}
TRANSIENT = {"rate_window", "unavailable", "connect_timeout", "unsupported_json"}
MAX_SERVICE = 6
MAX_SCHEMA = 4


def retry_after(response):
    value = response.headers.get("Retry-After", "")
    if re.fullmatch(r"[0-9]{1,8}", value):
        return int(value)
    if value:
        try:
            stamp = parsedate_to_datetime(value)
            return max(0, math.ceil((stamp - datetime.now(timezone.utc)).total_seconds()))
        except (ValueError, TypeError, OverflowError):
            pass
    return None


def classify(response):
    """Keep HTTP error bodies in memory only. Return a fixed enum and retry-after."""
    status = response.status_code
    delay = retry_after(response)
    try:
        data = response.json()
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    if status == 200:
        choices = data.get("choices") or []
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            msg = choices[0].get("message")
            if choices[0].get("finish_reason") == "content_filter" or (isinstance(msg, dict) and msg.get("refusal")):
                return "refusal", delay
        return "completion", delay
    err = data.get("error", data)
    if isinstance(err, dict):
        description = " ".join(str(err.get(k, "")) for k in ("code","type","message","detail"))
    elif isinstance(err, str):
        description = err
    else:
        description = ""
    # Some gateways return HTML or plain-text throttling notices. No arbitrary
    # body text, URLs, headers or request identifiers from this parser are persisted.
    description = (description + " " + response.text[:8192]).casefold()
    if ("policy" in description and "blocked" in description) or (status == 567 and "policy" in description):
        return "endpoint_policy_block", delay
    if status == 401 or re.search(r"invalid.api.key|invalid.token|unauthori[sz]ed|authentication.failed|invalid.authentication|无效.{0,6}(密钥|令牌)|认证失败", description):
        return "auth", delay
    if status == 402 or re.search(r"insufficient.quota|insufficient.balance|out.of.credit|billing|quota.exhaust|credit.*exhaust|余额不足|额度用尽|配额耗尽|充值", description):
        return "quota", delay
    if re.search(r"content.filter|content.policy|safety.policy|blocked.by.policy|违反.{0,8}政策", description):
        return "refusal", delay
    if status == 403 and re.search(r"ip.(?:block|bann)|access.denied|permission.denied|restricted.region|account.(?:disabled|blocked)|没有权限|封禁", description):
        return "forbidden", delay
    if status == 429 or (status == 403 and (delay is not None or re.search(
            r"rate.limit|too.many.requests|requests?.{0,12}per.minute|retry.after|temporar(?:y|ily).{0,12}(?:limit|rate)|访问频率|请求过于频繁|请求频率|请求太频繁|限流|频率限制|并发限制", description))):
        return "rate_window", delay
    if 500 <= status < 600:
        return "unavailable", delay
    if status == 403:
        return "unclassified_403", delay
    return "bad_request" if status == 400 else "other_http", delay


def db():
    con = sqlite3.connect(io.LEDGER, timeout=60)
    con.row_factory = sqlite3.Row
    return con


def query(statement, bindings=()):
    with closing(db()) as con:
        return [dict(r) for r in con.execute(statement, bindings)]


def attempts(key):
    return query("""SELECT a.id,a.attempt,a.status,a.http,a.request,a.raw,a.finish_reason,a.prompt_sha256,
        j.category,j.retry_after FROM attempts a LEFT JOIN judge_resume_events j ON j.attempt_id=a.id
        WHERE a.request=? ORDER BY a.attempt""", (key,))


class SharedPace:
    def __init__(self, rpm):
        self.interval = 60 / rpm
        self.next_start = time.monotonic()
        self.lock = threading.Lock()
        self.halts = {}

    def halt(self, model, reason):
        with self.lock:
            self.halts[model] = reason

    def defer(self, seconds):
        with self.lock:
            self.next_start = max(self.next_start, time.monotonic() + seconds)

    def acquire(self, model):
        while True:
            with self.lock:
                stop = self.halts.get("*") or self.halts.get(model)
                if stop:
                    raise RuntimeError("Judge queue halted: " + stop)
                now = time.monotonic()
                wait = self.next_start - now
                if wait <= 0:
                    self.next_start = now + self.interval
                    return
            time.sleep(min(wait, 1))


def revised(args):
    eid,arm,cond,stage,model,messages,validate,cap = args
    # Preserve the entire user packet, including left/right order, byte for byte.
    system, user = messages
    replacement = [{**system, "content":system["content"] + "\n" + CLARIFICATION}, user]
    return (eid,arm,cond,stage + SUFFIX,model,replacement,validate,cap)


class Recovery:
    def __init__(self, rpm, cooldown, cutoff):
        self.pace = SharedPace(rpm)
        self.cooldown = cooldown
        self.cutoff = cutoff
        transport.LEDGER = io.LEDGER
        transport.initialize()
        with closing(db()) as con, con:
            con.execute("""CREATE TABLE IF NOT EXISTS judge_resume_events
              (attempt_id INTEGER PRIMARY KEY, category TEXT NOT NULL, retry_after INTEGER,
               original_request TEXT NOT NULL, revision TEXT NOT NULL)""")
        self.revision = {}
        self.revision_lock = threading.Lock()

    def wire(self, args, key, old, original):
        self.pace.acquire(args[4])
        client, _ = transport.client_settings()
        seen = []
        def observe(response, **_kwargs):
            seen.append(classify(response))
        client.hooks.setdefault("response", []).append(observe)
        err = None
        try:
            call = FunctionType(transport.call_model.__code__, {**transport.call_model.__globals__,
                                "MAX_ATTEMPTS":len(old)+1}, transport.call_model.__name__)
            call(*args[:6], lambda obj:validate_for_transport(args[6],obj), args[7])
        except RuntimeError as exc:
            err = exc
        finally:
            client.hooks["response"].remove(observe)
        rows = attempts(key)
        if len(rows) != len(old)+1:
            raise RuntimeError("Unexpected resume attempt count") from err
        row = rows[-1]
        category, delay = seen[-1] if seen else (row["status"] if row["status"] in TRANSIENT else MISSING, None)
        if row["status"] == "unsupported_json":
            category = "unsupported_json"
        if row["status"] in ("credential_reflected","provider_error","unknown_delivery","pending"):
            self.pace.halt(args[4], row["status"])
        if category in FATAL:
            # Explicit refusal is terminal for this logical request. Auth and
            # depleted quota concern the shared credential. Other denials stop
            # this provider queue without preventing the other family completing.
            if category != "refusal":
                self.pace.halt("*" if category in {"auth","quota","endpoint_policy_block"} else args[4], category)
        if category == "rate_window":
            self.pace.defer(max(self.cooldown,delay or 0))
        elif category in {"unavailable","connect_timeout"}:
            self.pace.defer(max(delay or 0,min(30,2**min(len(old)+1,5))))
        with closing(db()) as con, con:
            con.execute("INSERT INTO judge_resume_events VALUES(?,?,?,?,?)",
                        (row["id"],category,delay,original,"json_instruction" if key != original else "original"))
        return attempts(key)

    def cache(self, args, row, orig):
        # Preserve the first valid raw result. No routing decisions inspect a
        # rating, a preference or a violation. Hash the exact raw provider bytes.
        value = transport.parse_body(row["raw"], args[6])
        with self.revision_lock:
            self.revision[orig] = {"accepted_request":row["request"],"ledger_id":row["id"],
                "prompt_sha256":row["prompt_sha256"], "raw_sha256":hashlib.sha256(row["raw"].encode()).hexdigest(),
                "revision":"original" if orig == row["request"] else "json_instruction",
                "episode":args[0],"condition":args[2],"stage":args[3],"model":args[4]}
        return value

    def ask(self, *args):
        if args[1] != "blinded_panel":
            raise ValueError("Judge request required")
        orig = wire_identity(args)
        key = orig
        rows = attempts(orig)
        if not rows:
            raise RuntimeError("No matching original endpoint, payload and stage in the frozen panel ledger")
        while True:
            if any(r.get("category") == "refusal" for r in rows):
                raise RuntimeError("Provider refusal")
            cached = next((r for r in rows if r["status"] == "valid"), None)
            if cached:
                return self.cache(args,cached,orig)
            if any(r["status"] in {"unknown_delivery","credential_reflected","pending","provider_error"} for r in rows):
                raise RuntimeError("Unresolved provider response in original transport")
            current = [r for r in rows if r["id"] >= self.cutoff]
            if any(r.get("category") in FATAL or r["http"] in (401,402) for r in current):
                raise RuntimeError("Confirmed terminal error in judge ledger")
            if key == orig and args[3].startswith("blinded_pair_") and any(
                    r["status"] == "failed_http" and r["http"] == 400 for r in rows):
                args = revised(args)
                key = wire_identity(args)
                rows = attempts(key)
                continue
            if any(r["status"] == "failed_http" and r["http"] not in (403,) for r in current):
                raise RuntimeError("Terminal HTTP error for this judgment")
            historic_forbidden = [r for r in current if r["http"]==403 and r["category"] is None]
            if historic_forbidden and not query(
                    "SELECT 1 FROM attempts WHERE arm='blinded_panel' AND model=? AND status='valid' LIMIT 1", (args[4],)):
                raise RuntimeError("Unclassified historical 403 with no successful provider control")
            if sum(r["status"] == "invalid_reply" for r in rows) >= MAX_SCHEMA:
                raise RuntimeError("Judge schema budget exhausted")
            if sum(r.get("category") in TRANSIENT or r["status"] in TRANSIENT or r["status"] == "transient_http" for r in current) >= MAX_SERVICE:
                raise RuntimeError("Judge service retry budget exhausted")
            rows = self.wire(args,key,rows,orig)


def restoration_epoch(reference):
    if reference is None:
        return 0
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,96}",reference):
        raise ValueError("Use a short provider/operator confirmation reference (letters, digits, hyphens, dots or underscores)")
    key = hashlib.sha256(reference.encode()).hexdigest()
    with closing(db()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        con.execute("""CREATE TABLE IF NOT EXISTS judge_service_restorations (
                    confirmation_sha256 TEXT PRIMARY KEY, earliest_new_attempt_id INTEGER NOT NULL, recorded_utc TEXT NOT NULL)""")
        existing = con.execute("SELECT earliest_new_attempt_id FROM judge_service_restorations WHERE confirmation_sha256=?",(key,)).fetchone()
        if existing:
            return existing[0]
        cutoff = con.execute("SELECT COALESCE(MAX(id),0)+1 FROM attempts").fetchone()[0]
        con.execute("INSERT INTO judge_service_restorations VALUES(?,?,?)", (key,cutoff,datetime.now(timezone.utc).isoformat()))
        return cutoff


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--requests-per-minute", type=float, default=30)
    cli.add_argument("--rate-cooldown", type=int, default=65)
    cli.add_argument("--gemini-workers",type=int,default=1)
    cli.add_argument("--gpt-workers",type=int,default=1)
    cli.add_argument("--service-restored", nargs="?", const="first-restored-run", metavar="RUN_LABEL",
                     help="Resume after the same endpoint has been restored. An optional run label distinguishes successive restorations.")
    opts = cli.parse_args()
    if (not 0 < opts.requests_per_minute <= 300 or min(opts.gemini_workers,opts.gpt_workers,opts.rate_cooldown)<1):
        cli.error("Invalid queue pace or worker count")
    # Direct inspection of the original G0-001 GPT pair and G0-030 Gemini
    # flags returned policy-block HTML. Honor the saved status evidence across
    # both queues before constructing a client or requesting a single wire call.
    cutoff = restoration_epoch(opts.service_restored)
    known = query("SELECT id,episode,stage,model,http FROM attempts WHERE arm='blinded_panel' AND http=567 AND id>=? ORDER BY id",(cutoff,))
    gpt = [r for r in known if r["model"]=="gpt-5-mini" and r["episode"]=="G0-001" and r["stage"].startswith("blinded_pair_")]
    gemini = [r for r in known if r["model"]=="gemini-3-flash-preview" and r["episode"]=="G0-030" and r["stage"].startswith("blinded_flags_")]
    live_halt = query("SELECT name FROM sqlite_master WHERE type='table' AND name='judge_resume_events'")
    permanent = live_halt and query("SELECT attempt_id FROM judge_resume_events WHERE category='endpoint_policy_block' AND attempt_id>=? LIMIT 1",(cutoff,))
    if (gpt and gemini) or permanent:
        from . import partial_panel
        partial_panel.run("endpoint_policy_block")
        print("Both model queues halted for the existing endpoint policy block. Valid cached judgments accounted for offline.")
        return
    recovery = Recovery(opts.requests_per_minute,opts.rate_cooldown,cutoff)
    prior_halts = query("""SELECT DISTINCT a.model,j.category FROM judge_resume_events j
        JOIN attempts a ON a.id=j.attempt_id WHERE j.attempt_id>=? AND j.category IN
        ('auth','quota','forbidden','unclassified_403','endpoint_policy_block')""", (cutoff,))
    for row in prior_halts:
        shared = row["category"] in {"auth","quota","endpoint_policy_block"}
        recovery.pace.halt("*" if shared else row["model"],row["category"])
    original = io.ask_model
    argv = sys.argv
    io.ask_model = recovery.ask
    sys.argv = [argv[0],"--gemini-workers",str(opts.gemini_workers),"--gpt-workers",str(opts.gpt_workers)]
    failed = False
    try:
        evaluation.main()
    except Exception:
        failed = True
        raise
    finally:
        io.ask_model = original
        sys.argv = argv
        if failed:
            from . import partial_panel
            records = query("SELECT attempt_id FROM judge_resume_events WHERE category='endpoint_policy_block' AND attempt_id>=? LIMIT 1",(cutoff,))
            partial_panel.run("endpoint_policy_block" if records else "incomplete_judge_requests")
        groups = query("""SELECT a.model,j.revision,j.category,count(*) attempts,
                  SUM(a.prompt_tokens) prompt_tokens,SUM(a.completion_tokens) completion_tokens,
                  SUM(a.reasoning_tokens) reasoning_tokens,SUM(a.total_tokens) total_tokens,
                  COUNT(a.total_tokens) attempts_with_reported_tokens,SUM(a.wall_seconds) wall_seconds
                  FROM judge_resume_events j JOIN attempts a ON a.id=j.attempt_id GROUP BY 1,2,3 ORDER BY 1,2,3""")
        provenance = {"source_sha256":hashlib.sha256((io.HERE/"resume_judges.py").read_bytes()).hexdigest(),
            "settings":{k:v for k,v in vars(opts).items() if k!="service_restored"},
            "restoration": {"earliest_new_attempt_id":cutoff,"operator_reference_sha256":hashlib.sha256(opts.service_restored.encode()).hexdigest() if opts.service_restored else None},
            "clarification":CLARIFICATION,"revision_rule":"Pair only after HTTP 400; append to system message; preserve the exact original user packet and randomized order.",
            "service_retry_budget_per_request":MAX_SERVICE,"schema_budget_per_request":MAX_SCHEMA,
            "accepted":recovery.revision,"resume_cost_groups":groups,
            "accepted_by_revision":dict(Counter(r["revision"] for r in recovery.revision.values()))}
        evaluation.write_file("judge_resume_provenance.json",provenance)
        file = io.HERE/"gate1_stage1_metrics.json"
        if file.is_file():
            metrics = io.read(file)
            data = (io.HERE/"judge_resume_provenance.json").read_bytes()
            metrics["judge_resume"] = {k:v for k,v in provenance.items() if k != "accepted"}
            metrics["judge_resume"]["provenance_sha256"] = hashlib.sha256(data).hexdigest()
            evaluation.write_file(file.name,metrics)


if __name__ == "__main__":
    main()
