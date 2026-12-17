"""Typed client to the locked 4.51.3 student. No API for prompts or grades of finals."""
import json
import subprocess
import sys

from protocol import HERE, require, wire


class Student:
    def __init__(self):
        self.worker = subprocess.Popen([sys.executable, "-Bu", str(HERE / "examiner.py")],
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       text=True, encoding="utf-8")

    def command(self, action, requests=None):
        print(wire([action, requests]), file=self.worker.stdin, flush=True)
        line = self.worker.stdout.readline()
        require(line, "student process exited")
        return json.loads(line)

    def turns(self, requests, role):
        from runtime import drop_cache
        require(role == "student" and requests, "student turns only")
        drop_cache()
        batch = self.command("turns", requests)
        require(len(batch) == len(requests) and all(
            r is None or set(r) == {"text", "input_tokens", "output_tokens", "seed", "slot",
                                    "batch", "prompt_sha256"} for r in batch), "student IPC")
        return batch

    def close(self):
        self.worker.stdin.close()
        require(self.worker.wait(timeout=8) == 0, "student process failure")
        self.worker.stdout.close()
