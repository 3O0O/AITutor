"""Drive ready requests on two exclusive devices, with drain-before-swap."""
from __future__ import annotations
import asyncio
from collections import defaultdict, deque
import json
import secrets
import time

from engine_v7 import Engine
from peer_v7 import HERE, Peer, PROFILES, ROLES, check_runtime, endpoint, ensure
from protocol_v7 import EDU

# Queue estimates only, never used as output limits. Unit is generated tokens.
EST = dict(pass1=1640, stop_verify=2180, pass2=1220, router=890, gate=85,
           claim_check=105, plan=820, critique=820, draft=180, student=240, post_test=400)
BREAK_EVEN = 78000


def choose(host, active, other, waits, pending_qwen, busy, age):
    """Keep both cards useful, amortize reloads, drain tails without starvation."""
    q, e, l = (waits[x] for x in ("qwen","edu","llama"))
    if host == 0:
        if active == "llama" and (l or busy):
            return active
        if l and (not q and not busy or (l >= 256 and other=="qwen" and age>180)):
            return "llama"
        if q:
            return "qwen"
        return active
    if active == "edu" and (e or busy):
        return "edu"
    if active == "qwen":
        # An Eduardo wave has a single possible worker. Drain Qwen before
        # switching. A second Qwen worker is useful when the backlog is large.
        if e and (not q or (other=="qwen" and (e>=96 or pending_qwen<BREAK_EVEN or age>240))):
            return "edu"
        return "qwen"
    if e:
        return "edu"
    if q and (pending_qwen >= BREAK_EVEN or other != "qwen"):
        return "qwen"
    return active


class WaveEngine(Engine):
    def __init__(self, out):
        super().__init__(out, {m:endpoint(r) for m,r in ROLES.items()}, timeout=1800.,
                         active=1200, concurrency=384)
        self.queues = {role:deque() for role in PROFILES}
        self.current, self.started = [None,None], [0.,0.]
        self.inflight = [set(),set()]
        self.swaps = [None,None]
        self.tally = defaultdict(int)
        self.closed, self.failure = False, None
        self.epoch = secrets.token_hex(12)

    async def __aenter__(self):
        check_runtime()
        await super().__aenter__()
        try:
            self.peer = Peer(self._session)
            status = await self.peer.exchange("health",{})
            if status["runtime"] != check_runtime():
                raise RuntimeError("Runtime drift between hosts")
            from transformers import AutoTokenizer
            self._tokenizers[EDU] = AutoTokenizer.from_pretrained(
                str(HERE/"private/tokenizers"/EDU), local_files_only=True, trust_remote_code=False)
            self.pump = asyncio.create_task(self._pump())
            return self
        except BaseException:
            await super().__aexit__(None,None,None)
            raise

    async def _local(self, model, messages, template):
        if model == EDU:
            async with self._locks.setdefault(model, asyncio.Lock()):
                return await asyncio.to_thread(self._encode,model,messages,template)
        return await super()._local(model,messages,template)

    async def _post(self, url, payload):
        if url.startswith("peer/"):
            _,role,key,route = url.split("/",3)
            if route != "v1/chat/completions":
                raise RuntimeError("Peer calls require local tokenizer")
            return await self.peer.run("chat",key,role=role,body=payload)
        return await super()._post(url,payload)

    async def switch(self, host, role):
        if self.inflight[host]:
            raise RuntimeError("Swap on busy device")
        begin=time.monotonic()
        if host:
            result = await self.peer.run("load",secrets.token_hex(12),role=role)
        else:
            result = await asyncio.to_thread(ensure,role)
        if result["health"] != 200 or result["role"] != role or tuple(result["profile"]) != PROFILES[role]:
            raise RuntimeError("Wrong serving profile")
        self.current[host], self.started[host] = role,time.monotonic()
        self.tally[f"loads{host}"] += 1
        print("ready",host,role,result["pid"],round(time.monotonic()-begin,2),flush=True)

    async def _schedule(self,url,payload,key,meta,queued):
        if self.failure:
            raise self.failure
        role=ROLES[payload["model"]]
        future=asyncio.get_running_loop().create_future()
        estimate = (2400 if meta["role"]=="draft" and payload["chat_template_kwargs"]["enable_thinking"]
                    else EST[meta["role"]])
        self.queues[role].append((future,estimate,(payload,key,meta,queued)))
        return await future

    async def _issue(self,host,role,job):
        future,_,args=job
        url = f"peer/{role}/{args[1]}" if host else endpoint(role)
        try:
            result=await self._generate(url,*args)
            self.tally[f"{host}_{role}"]+=1
            if not future.done():
                future.set_result(dict(result, host=host))
        except Exception as exc:
            if not future.done():
                future.set_exception(exc)
            if not isinstance(exc,ValueError):
                self.failure=exc

    def status(self):
        return dict(active=self.current, running=[len(s) for s in self.inflight],
                    backlog={k:len(q) for k,q in self.queues.items()}, tally=dict(self.tally),
                    link_retries=self.peer.retries, switches=[x is not None for x in self.swaps])

    async def _pump(self):
        try:
            while not self.closed:
                if self.failure:
                    raise self.failure
                for host in (0,1):
                    swap=self.swaps[host]
                    if swap:
                        if not swap.done():
                            continue
                        swap.result()
                        self.swaps[host]=None
                    current=self.current[host]
                    busy=self.inflight[host]
                    waits={k:len(q) for k,q in self.queues.items()}
                    role=choose(host,current,self.current[1-host],waits,
                                sum(j[1] for j in self.queues["qwen"]),bool(busy),
                                time.monotonic()-self.started[host])
                    if role is None:
                        continue
                    if role!=current:
                        if not busy:
                            self.swaps[host]=asyncio.create_task(self.switch(host,role))
                        continue
                    q=self.queues[role]
                    target=256 if role=="llama" else 64
                    while q and len(busy)<target:
                        task=asyncio.create_task(self._issue(host,role,q.popleft()))
                        busy.add(task)
                        task.add_done_callback(busy.discard)
                await asyncio.sleep(.03)
        except Exception as exc:
            self.failure=exc
            for q in self.queues.values():
                while q:
                    future=q.popleft()[0]
                    if not future.done():
                        future.set_exception(exc)

    async def __aexit__(self,*exc):
        try:
            await super().__aexit__(*exc)
        finally:
            self.closed=True
            await self.pump
            await asyncio.gather(*(t for t in self.swaps if t),return_exceptions=True)
