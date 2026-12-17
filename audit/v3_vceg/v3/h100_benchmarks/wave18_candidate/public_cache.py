"""Content-addressed read-through cache for public verifier generations only.

Controlled spec prompts are reconstructed below. Open-domain calls are built
inside the public-only compiler. Writers and dialogue are never cached here.
"""
from contextlib import closing
import hashlib
import json
import sqlite3

from .wave9_compiler import MATH, SPEC, LITERALS, ROLES, sha
from .request_contract import extract_request

ROLE = "primary/spec"
SCHEMA = """CREATE TABLE IF NOT EXISTS specs(
 public_prompt_sha256 TEXT, model_id TEXT, tokenizer_sha256 TEXT, role TEXT,
 decode_params_sha256 TEXT, spec TEXT NOT NULL, tokens INTEGER NOT NULL,
 commitment TEXT NOT NULL, PRIMARY KEY(public_prompt_sha256,model_id,tokenizer_sha256,
 role,decode_params_sha256)) WITHOUT ROWID"""
SELECT = """SELECT spec,tokens,commitment FROM specs WHERE
 public_prompt_sha256=? AND model_id=? AND tokenizer_sha256=? AND role=? AND decode_params_sha256=?"""


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def file_sha(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
        return h.hexdigest()


class PublicSpecCache:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path, timeout=30)) as db, db:
            db.execute(SCHEMA)

    def specification(self, model, public_json, instruction, prompt, cap):
        """Reconstruct the allowlisted prompt before even looking up a key."""
        packet = json.loads(public_json)
        if set(packet) != {"problem", "choices"} or packet["choices"] != {}:
            raise ValueError("MTB public question only")
        extract_request(packet["problem"])
        expected_instruction = ROLES["primary"] + " " + SPEC + LITERALS
        body = json.dumps(packet, ensure_ascii=False, sort_keys=True)
        if (model.model_id != MATH or instruction != expected_instruction or body != public_json
                or type(cap) is not int or not 1 <= cap <= 384):
            raise ValueError("not a public specification")
        expected = model.prompt(dict(messages=[dict(role="system", content=expected_instruction),
                                               dict(role="user", content=body)]))
        if expected != prompt:
            raise ValueError("nonpublic prompt")
        return self._read_through(model, ROLE, expected, cap)

    def _read_through(self, model, role, expected, cap, *, telemetry=None, policy=None):
        """Internal transport. Callers construct prompts from the typed public pipeline."""
        decode = dict(do_sample=False, num_beams=1, max_new_tokens=cap, stops=[],
                      seed=42, model_config_sha256=model.config_sha256, dtype="bfloat16")
        if policy is not None:
            decode.update(policy=policy, schema="open/back-v4" if role=="open/back" else None)
        key = (sha(expected), model.model_id, model.tokenizer_sha256, role, sha(canonical(decode)))
        with closing(sqlite3.connect(self.path, timeout=30)) as db, db:
            if policy is not None:
                db.execute("CREATE TABLE IF NOT EXISTS transport (commitment TEXT PRIMARY KEY, evidence TEXT NOT NULL)")
            saved = db.execute(SELECT, key).fetchone()
            if saved is None:
                if policy is not None:
                    text, n, evidence = public_generation(model, role, expected, cap, telemetry)
                    record = (text, n, sha(canonical([key, text, n, evidence])))
                    db.execute("INSERT OR IGNORE INTO specs VALUES(?,?,?,?,?,?,?,?)", key + record)
                    db.execute("INSERT OR IGNORE INTO transport VALUES(?,?)",(record[2], canonical(evidence)))
                    if db.execute(SELECT, key).fetchone() != record:
                        raise ValueError("nondeterministic public response")
                    return text, n, False
                result = model.generate([expected], cap, [])[0]
                if telemetry is not None:
                    telemetry["finish_reason"] = result.get("finish_reason", "unknown")
                text, n = result["text"].strip(), result["output_tokens"]
                if not text or type(n) is not int or not 0 < n <= cap:
                    raise ValueError("missing specification")
                record = (text, n, sha(canonical([key, text, n])))
                db.execute("INSERT OR IGNORE INTO specs VALUES(?,?,?,?,?,?,?,?)", key + record)
                if db.execute(SELECT, key).fetchone() != record:
                    raise ValueError("nondeterministic specification")
                return text, n, False
            text, n, checksum = saved
            if policy is not None:
                row = db.execute("SELECT evidence FROM transport WHERE commitment=?", (checksum,)).fetchone()
                if not row:
                    raise ValueError("missing generation evidence")
                evidence = json.loads(row[0])
                if checksum != sha(canonical([key,text,n,evidence])):
                    raise ValueError("invalid public specification cache")
                verify_transport(model, role, text, n, cap, evidence)
                if telemetry is not None:
                    telemetry.update(finish_reason=evidence["finish_reason"], cache_hit=True)
                return text,n,True
            if not text or not 0 < n <= cap or checksum != sha(canonical([key, text, n])):
                raise ValueError("invalid public specification cache")
            if telemetry is not None:
                telemetry["finish_reason"] = "cache"
            return text, n, True


def verify_transport(model, role, text, n, cap, evidence):
    if not text or type(n) is not int or not 0 < n <= cap:
        raise ValueError("invalid public generation")
    if role != "open/back":
        return
    from .sealed_projection import validate_back
    validate_back(text, evidence["finish_reason"], n)
    tok = model.tokenizer
    ids = evidence.get("token_ids")
    if ids is None:
        # Portable CPU doubles expose only a canonical round-trip encoding.
        if hasattr(tok, "eos_token_id") or len(tok.encode(text,add_special_tokens=False))+1 != n:
            raise ValueError("missing reverse token evidence")
    else:
        if (len(ids)!=n or any(type(i) is not int for i in ids)
                or ids[-1] != tok.eos_token_id or set(ids[:-1]) & set(tok.all_special_ids)
                or tok.decode(ids[:-1], skip_special_tokens=False, clean_up_tokenization_spaces=False)!=text):
            raise ValueError("invalid reverse token evidence")


def public_generation(model, role, expected, cap, telemetry):
    options = {"schema":"open/back-v4"} if role=="open/back" else {}
    result, = model.generate([expected], cap, [], **options)
    text, n = result["text"], result["output_tokens"]
    evidence = dict(finish_reason=result.get("finish_reason","unknown"))
    if telemetry is not None:
        telemetry.update(out=n, response_sha256=sha(text), **evidence)
        # Preserve even denied bytes for the private post-commit audit.
        telemetry.update(raw=result.get("raw",text), response=text)
    if role=="open/back":
        if text != result.get("raw",text):
            raise ValueError("reverse post-processing forbidden")
        evidence.update(token_ids=result.get("token_ids"))
    verify_transport(model, role, text, n, cap, evidence)
    return text, n, evidence
