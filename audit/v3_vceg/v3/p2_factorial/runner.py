"""Shared P2 attempt ledger. Uncertain deliveries retain their whole reservation."""
import contextlib
import fcntl
import hashlib
from http.client import HTTPException, RemoteDisconnected
import json
import re
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
from audit.v3_vceg.v3.gate1_v3 import transport_v3 as gate

CAP = 3_400_000
MODELS = tuple(gate.MODELS)
DB = HERE / "p2.sqlite3"
LOCK = threading.Lock()
def pack(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(",",":"),allow_nan=False)
def sha(data):
    return hashlib.sha256(data).hexdigest()
def save(name,obj):
    path=HERE/name
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    tmp.replace(path)
def read(name):
    return json.loads((HERE/name).read_bytes())
@contextlib.contextmanager
def exclusive():
    with (HERE/"pipeline.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
def connect():
    return sqlite3.connect(DB,timeout=60)
def reserve(db,key,model,wire,amount,host):
    db.execute("BEGIN IMMEDIATE")
    used=db.execute("SELECT COALESCE(SUM(COALESCE(total,reservation)),0) FROM attempts").fetchone()[0]
    if used+amount>CAP:
        db.rollback()
        raise RuntimeError("P2 token circuit open")
    ix=db.execute("INSERT INTO attempts(k,model,prompt_sha,reservation,host,state) VALUES(?,?,?,?,?,'pending')",
                  (key,model,sha(wire),amount,host)).lastrowid
    db.commit()
    return ix
class Runner:
    def __init__(self):
        self.secret,self.primary=gate._env(ROOT/".local-config")
        if self.primary not in (gate.PRIMARY,gate.ALTERNATE):
            raise RuntimeError("Unexpected ChatAnywhere endpoint")
        self.endpoint=self.primary
        self.last={}
        with connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS attempts(
               id INTEGER PRIMARY KEY,k TEXT,model TEXT,prompt_sha TEXT,reservation INTEGER,host TEXT,state TEXT,
               http INTEGER,total INTEGER,usage TEXT,reply TEXT,detail TEXT,returned TEXT)""")
    def ask(self,key,model,system,payload,cap,validate):
        messages=[dict(role="system",content=system+" Return one JSON object."),dict(role="user",content=pack(payload))]
        wire=dict(model=model,messages=messages,response_format=dict(type="json_object"),temperature=0,max_tokens=cap)
        if model==MODELS[1]:
            wire["reasoning_effort"]="low"
        data=pack(wire).encode()
        # Full UTF-8 wire byte count bounds byte-fallback tokenization, plus framing allowance.
        reservation=len(data)+512+cap
        with contextlib.closing(connect()) as db:
            cached=db.execute("SELECT prompt_sha,reply FROM attempts WHERE k=? AND state='valid'",(key,)).fetchone()
            if cached:
                allowed_wires=[data] if key.startswith("gen/") else [pack(wire|{"max_tokens":n}).encode() for n in (cap,1280,1792)]
                if cached[0] not in {sha(w) for w in allowed_wires}:
                    raise RuntimeError("Checkpoint request mismatch: "+key)
                obj=gate._json(cached[1])
                validate(obj)
                return obj
            if key.startswith("gen/"):
                prior=db.execute("SELECT detail,reply FROM attempts WHERE k=? AND (state='invalid' OR (state='unknown_delivery' AND total>0 AND reply IS NOT NULL)) ORDER BY id DESC LIMIT 1",(key,)).fetchone()
                if prior:
                    if prior[1]:
                        try: validate(gate._json(prior[1]))
                        except (CheckError,ValueError) as exc: raise CheckError(str(exc))
                    raise CheckError(prior[0] or "invalid generation")
            previous=db.execute("SELECT count(*) FROM attempts WHERE k=?",(key,)).fetchone()[0]
            for attempt in range(previous,5):
                if not key.startswith("gen/"):
                    invalid=db.execute("SELECT COUNT(*) FROM attempts WHERE k=? AND state='invalid'",(key,)).fetchone()[0]
                    actual_cap=(cap,1280,1792)[min(invalid,2)]
                    data=pack(wire|{"max_tokens":actual_cap}).encode()
                    reservation=len(data)+512+actual_cap
                with LOCK:
                    lag=self.last.get(model,0)+gate.MODELS[model]-time.monotonic()
                    if lag>0: time.sleep(lag)
                    self.last[model]=time.monotonic()
                    host=self.endpoint
                ix=reserve(db,key,model,data,reservation,host)
                http=total=usage=reply=returned=None
                detail=""
                state="unknown_delivery"
                try:
                    req=urllib.request.Request(host,data=data,headers={"Content-Type":"application/json","Authorization":"Bearer "+self.secret})
                    with urllib.request.build_opener(gate._NoRedirect()).open(req,timeout=150) as res:
                        http=res.status
                        body=res.read(2_000_001)
                    if self.secret.encode() in body: raise RuntimeError("Reflected credential")
                    resp=gate._json(body)
                    if self.secret in pack(resp): raise RuntimeError("Reflected credential")
                    _,_,total,_=gate._usage(resp)
                    usage=pack(resp["usage"])
                    if total>reservation: raise RuntimeError("Usage bound violated")
                    returned=resp["model"]
                    if not re.fullmatch(re.escape(model)+r"(?:-\d{4}-\d{2}-\d{2})?",returned):
                        raise RuntimeError("Provider mismatch")
                    choice,=resp["choices"]
                    reply=choice["message"]["content"]
                    if choice["finish_reason"]!="stop": raise ValueError("Incomplete completion")
                    obj=gate._json(reply)
                    validate(obj)
                    state="valid"
                except urllib.error.HTTPError as exc:
                    http=exc.code
                    with exc:
                        error_body=exc.read(16000).decode("utf-8",errors="replace").lower()
                        retry_after=exc.headers.get("Retry-After","")
                    groups={
                        "balance_or_quota":("insufficient_quota","insufficient balance","credit balance","quota exceeded","余额","额度不足","欠费"),
                        "rate_limit":("rate limit","too many requests","频率","限流","请求过于频繁"),
                        "gateway_unavailable":("no available channel","service unavailable","service temporarily unavailable","无可用渠道"),
                        "access_denied":("invalid api key","access denied","permission denied","无权限","未授权","forbidden"),
                        "edge_block":("cloudflare","attention required"),
                    }
                    detail=next((label for label,words in groups.items() if any(w in error_body for w in words)),"unclassified_gateway_error")
                    if not (label_code:=re.search(r'"code"\s*:\s*"([a-z_]{1,35})"',error_body)):
                        label_code=None
                    if label_code and label_code[1] in ("insufficient_user_quota","insufficient_quota","invalid_api_key","rate_limit_exceeded","model_not_found"):
                        detail=label_code[1]
                    throttled=http==403 and detail in ("rate_limit","rate_limit_exceeded")
                    state="retry_http" if throttled or http in (408,425,429,500,502,503,504) else "fatal_http"
                    # A rejected auth/schema request cannot produce completion usage.
                    if http in (400,401,403,404,429): total=0
                except (urllib.error.URLError, OSError,HTTPException) as exc:
                    detail=type(getattr(exc,"reason",exc)).__name__
                    if gate._connect_failure(exc) or isinstance(exc,RemoteDisconnected):
                        with LOCK: self.endpoint=gate.ALTERNATE if host==gate.PRIMARY else gate.PRIMARY
                    if detail in ("gaierror","ConnectionRefusedError"): total=0
                except (ValueError,KeyError,AssertionError,TypeError) as exc:
                    state="invalid"
                    detail=str(exc)[:120] if isinstance(exc,CheckError) else type(exc).__name__
                finally:
                    with db:
                        db.execute("UPDATE attempts SET state=?,http=?,total=?,usage=?,reply=?,detail=?,returned=? WHERE id=?",
                                   (state,http,total,usage,reply,detail,returned,ix))
                if state=="valid": return obj
                if state=="fatal_http": raise RuntimeError(f"{key} HTTP {http}")
                if state=="invalid" and key.startswith("gen/"): raise CheckError(detail)
                time.sleep(min(2**attempt,12))
        raise RuntimeError("Attempt limit for "+key)
class CheckError(ValueError):
    pass
def require(value,label):
    if not value: raise CheckError(label)
