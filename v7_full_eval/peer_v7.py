"""Fixed inference worker. HTTPS with authenticated opaque envelopes.

Only predeclared actions on loopback services. Long calls have content-bound
tickets and durable responses so gateway timeouts do not duplicate inference.
"""
import argparse
import asyncio
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import time
import serve_v7 as serve
from dag_cache_v7 import digest

HERE = Path(__file__).resolve().parent
LINK = HERE / "private/link"
RUNS = HERE / "runs"
ROLES = {name: k for k, (name, port) in serve.MODELS.items()}
PROFILES = {"qwen": (48, .90, 8192, 24576), "edu": (48, .90, 8192, 24576),
            "llama": (256, .90, 8192, 16384)}
PINS = dict(sympy="1.14.0", vllm="0.36.0", transformers="5.27.1")


def check_runtime():
    versions = {p: version(p) for p in PINS}
    if sys.version_info[:2] != (3, 12) or versions != PINS or not __debug__:
        raise RuntimeError("Wrong production interpreter or package versions")
    return dict(versions, python=sys.version.split()[0])


def endpoint(role):
    return f"http://localhost:{serve.MODELS[role][1]}"


def live():
    for r in serve.MODELS:
        path = serve.SERVICES / (r + ".json")
        if path.exists():
            info = json.loads(path.read_bytes())
            if serve.identity(info["pid"]) == info["birth"]:
                yield r, info


def ensure(role):
    """One serving process per physical device. Stop only registered, idle PIDs."""
    desired = PROFILES[role]
    for r, d in list(live()):
        cmd = d["cmd"]
        if (role != r or tuple(d[k] for k in ("seqs","memory","batch","context")) != desired
                or int(cmd[cmd.index("--port")+1]) != serve.MODELS[r][1]
                or not {"--enable-prefix-caching","--enable-chunked-prefill"} <= set(cmd)):
            serve.stop(r)
    if not dict(live()):
        serve.start(role, *desired)
    info = dict(live())[role]
    port = serve.MODELS[role][1]
    serve.request(port, "health")
    meta = json.loads(serve.request(port, "v1/models"))["data"][0]
    if (len(dict(live())) != 1 or meta["id"] != serve.MODELS[role][0]
            or meta["max_model_len"] != desired[-1]):
        raise RuntimeError("Unexpected service configuration")
    return dict(role=role, pid=info["pid"], health=200, profile=list(desired))


def cipher():
    from cryptography.fernet import Fernet
    path = LINK/"channel"
    if path.stat().st_mode & 0o077:
        raise ValueError("Private channel material must be owner-only")
    return Fernet(path.read_bytes().strip())


def pack(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",",":")).encode()


class Peer:
    def __init__(self, session):
        self.session, self.fernet = session, cipher()
        self.url = (LINK/"endpoint").read_text().strip()
        if not self.url.startswith("https://"):
            raise ValueError("HTTPS required")
        self.retries = 0

    async def exchange(self, action, data):
        import aiohttp
        for attempt in range(9):
            nonce = secrets.token_hex(16)
            body = self.fernet.encrypt(pack(dict(action=action,nonce=nonce,data=data)))
            try:
                async with self.session.post(self.url+"/wave", data=body, allow_redirects=False,
                                             timeout=aiohttp.ClientTimeout(total=40)) as resp:
                    if resp.status != 200:
                        raise ConnectionError("Peer HTTP " + str(resp.status))
                    reply = json.loads(self.fernet.decrypt(await resp.read(), ttl=100))
                    if reply.get("echo") != nonce:
                        raise RuntimeError("Unexpected reply")
                    if reply.get("error"):
                        raise RuntimeError(reply["error"])
                    return reply["result"]
            except (OSError, asyncio.TimeoutError, aiohttp.ClientError):
                if attempt == 8:
                    raise ConnectionError("Peer unavailable") from None
                self.retries += 1
                await asyncio.sleep(min(20, 2**attempt))

    async def run(self, action, key, **kwargs):
        ticket = digest([action,key,kwargs])
        for _ in range(150):
            result = await self.exchange(action, dict(ticket=ticket, key=key, **kwargs))
            if not result.get("pending"):
                return result
        raise TimeoutError("Peer task overdue")


def shutdown_if_marked():
    flag = serve.ROOT/"AUTO_SHUTDOWN_ON_COMPLETE"
    if flag.is_file() and not flag.is_symlink():
        import subprocess
        subprocess.Popen(["shutdown", "-h", "+1"], stdin=subprocess.DEVNULL, start_new_session=True)
        return True
    return False


class Worker:
    def __init__(self, session):
        self.fernet, self.session = cipher(), session
        self.pool, self.recent = {}, {}
        self.active = None
        self.store = sqlite3.connect(RUNS / "peer.sqlite")
        self.store.execute("pragma journal_mode=WAL")
        self.store.execute("pragma synchronous=FULL")
        self.store.execute("create table if not exists jobs(ticket text primary key, body blob, checksum text)")
        self.lock = asyncio.Lock()

    async def execute(self, action, task):
        role = task["role"]
        if role not in ("qwen", "edu"):
            raise ValueError("Unknown role")
        if action == "load":
            async with self.lock:
                self.active = await asyncio.to_thread(ensure, role)
                return self.active
        if action != "chat" or not self.active or role != self.active["role"]:
            raise ValueError("Inactive model")
        body = task["body"]
        if body["model"] != serve.MODELS[role][0] or body["max_tokens"] != 10240:
            raise ValueError("Model or cap mismatch")
        async with self.session.post(endpoint(role)+"/v1/chat/completions",json=body,
                                     allow_redirects=False) as resp:
            if resp.status != 200:
                raise RuntimeError("Local inference HTTP "+str(resp.status))
            value = await resp.json()
        raw = pack(value)
        with self.store:
            self.store.execute("insert into jobs values(?,?,?)",
                               (task["ticket"],raw,hashlib.sha256(raw).hexdigest()))
        return value

    async def dispatch(self, action, data):
        if action == "health":
            return dict(runtime=check_runtime(), pid=os.getpid(), service=self.active,
                        inflight=sum(not j.done() for j in self.pool.values()))
        if action == "complete":
            if any(not j.done() for j in self.pool.values()):
                raise RuntimeError("Work still pending")
            return dict(shutdown=shutdown_if_marked())
        if action not in ("load","chat"):
            raise ValueError("Unavailable action")
        token = data["ticket"]
        if token != digest([action,data["key"],{k:v for k,v in data.items() if k not in ("ticket","key")}]):
            raise ValueError("Request changed")
        if action == "chat":
            old = self.store.execute("select body,checksum from jobs where ticket=?",(token,)).fetchone()
            if old:
                if hashlib.sha256(old[0]).hexdigest() != old[1]:
                    raise RuntimeError("Peer cache checksum mismatch")
                self.pool.pop(token,None)
                return json.loads(old[0])
        if token not in self.pool:
            self.pool[token] = asyncio.create_task(self.execute(action, data))
        task = self.pool[token]
        done,_ = await asyncio.wait([task], timeout=16)
        if not done:
            return dict(pending=True)
        self.pool.pop(token, None)
        return task.result()

    async def receive(self, req):
        from aiohttp import web
        from cryptography.fernet import InvalidToken
        try:
            obj = json.loads(self.fernet.decrypt(await req.read(),ttl=60))
            nonce = obj["nonce"]
        except (InvalidToken, KeyError, ValueError):
            raise web.HTTPNotFound()
        now = time.monotonic()
        while self.recent and next(iter(self.recent.values())) < now-130:
            self.recent.pop(next(iter(self.recent)))
        if nonce in self.recent:
            raise web.HTTPConflict()
        self.recent[nonce] = now
        try:
            value = dict(echo=nonce, result=await self.dispatch(obj["action"],obj["data"]))
        except Exception as exc:
            print("worker error",type(exc).__name__,str(exc)[:200],flush=True)
            value = dict(echo=nonce, error="Peer failure "+type(exc).__name__)
        return web.Response(body=self.fernet.encrypt(pack(value)))


async def app():
    from aiohttp import web, ClientSession, ClientTimeout
    server = web.Application(client_max_size=2**20)
    client = ClientSession(timeout=ClientTimeout(total=1800), trust_env=False)
    worker = Worker(client)
    server.router.add_post("/wave",worker.receive)
    async def cleanup(_):
        await client.close()
        worker.store.close()
    server.on_cleanup.append(cleanup)
    return server


if __name__ == "__main__":
    from aiohttp import web
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen",type=int,required=True)
    args = ap.parse_args()
    os.umask(0o077)
    RUNS.mkdir(exist_ok=True)
    print(check_runtime(), flush=True)
    web.run_app(app(),port=args.listen,access_log=None,print=None)
