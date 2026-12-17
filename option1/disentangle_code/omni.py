"""An isolated Eduardo teacher. Only role-tagged requests and native replies with sampling metadata."""
import contextlib
import json
import os
import subprocess
import sys
from protocol import HERE, ROOT, RUN, digest, message, require, wire


def validate(batch):
    require(isinstance(batch, list) and len(batch) <= 16, "teacher batch")
    for chat in batch:
        require(isinstance(chat, list) and 2 <= len(chat) <= 22 and len(chat) % 2 == 0, "teacher history")
        for i, t in enumerate(chat):
            expected = "system" if not i else ("user" if i % 2 else "assistant")
            require(set(t) == {"role", "content"} and t == message(expected, t["content"]),
                    "non-public request")


class Eduardo:
    def __init__(self):
        self.worker = subprocess.Popen([str(ROOT / ".venv-omni/bin/python"), "-Bu", str(HERE / "omni.py")],
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       text=True, encoding="utf-8")

    def receive(self):
        line = self.worker.stdout.readline()
        require(line, "Eduardo child exited")
        return json.loads(line)

    def ready(self):
        require(self.receive() == [], "Eduardo handshake")

    def turns(self, requests, role):
        require(role == "teacher" and requests, "teacher only")
        validate(requests)
        # The tutor has its own allocator. A previous long Qwen batch can
        # otherwise leave far less usable headroom in the other process.
        from runtime import drop_cache
        drop_cache()
        print(wire(requests), file=self.worker.stdin, flush=True)
        batch = self.receive()
        require(isinstance(batch, list) and len(batch) == len(requests), "Eduardo cardinality")
        rows = []
        for response in batch:
            if response == []:  # no generation when the native context gate closes
                rows.append(None)
            else:
                t, meta = response
                require(t == message("assistant", t["content"]), "non-text response")
                rows.append(dict(text=t["content"], **meta))
        return rows

    def close(self):
        self.worker.stdin.close()
        require(self.worker.wait(timeout=8) == 0, "Eduardo child failure")
        self.worker.stdout.close()


def serve(out):
    from runtime import Agent, drop_cache
    agent = Agent("E")
    with (RUN / "omni.jsonl").open("a", encoding="utf-8") as ledger:
        print(wire(dict(loaded=agent. env, pid=os.getpid())), file=ledger, flush=True)
        print("[]", file=out, flush=True)
        for line in sys.stdin:
            batch = json.loads(line)
            validate(batch)
            records = agent.turns(batch, "teacher")
            replies = [[] if r is None else [message("assistant", r.pop("text")), r] for r in records]
            print(wire(dict(request=digest(batch), response=digest(replies), records=records)),
                  file=ledger, flush=True)
            # The other process cannot reuse our KV allocator. Return idle blocks
            # before the next Qwen call, while both sets of weights stay loaded.
            drop_cache()
            print(wire(replies), file=out, flush=True)


if __name__ == "__main__":
    pipe = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2,1)
    with contextlib.redirect_stdout(sys.stderr):
        serve(pipe)
    os._exit(0)
