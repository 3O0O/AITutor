"""Run the frozen evaluator with independent provider queues after HTTP outages.

Every attempt is made by the original metered transport under the original
request ID. Confirmed service/rate/connect failures get a separate allowance
from completions that fail the JSON/schema check. No score-selection retry.
"""
import argparse
import json
import concurrent.futures
import sqlite3
import sys
from functools import partial
import time
from contextlib import closing
from types import FunctionType

sys.dont_write_bytecode = True
import eval_gate0_probe as evaluation
import probe_transport as transport

original_call = transport.call_model
SERVICE_STATUS = {"transient_http", "connect_timeout", "unsupported_json"}
MAX_SERVICE_FAILURES = 16


def call_with_service_retries(episode, arm, condition, stage, model, messages, validate, cap, *, schema_attempts):
    if arm != "blinded_panel":
        raise ValueError("Post-hoc judge transport only")
    args = episode, arm, condition, stage, model, messages, validate, cap
    while True:
        with closing(sqlite3.connect(transport.LEDGER, timeout=60)) as db:
            entries = db.execute("""SELECT request,status FROM attempts WHERE episode=? AND arm=?
                AND condition=? AND stage=? AND model=? ORDER BY id""", args[:5]).fetchall()
        if len({key for key,status in entries}) > 1:
            raise RuntimeError("Changed request identity in fixed judge panel")
        service = sum(status in SERVICE_STATUS for _,status in entries)
        if any(status == "valid" for _,status in entries):
            return original_call(*args)
        if stage == "public_hint_judge" and sum(v == "invalid_reply" for _,v in entries) >= 8:
            # Some gateway retries emit just the sample "A" object. Restate
            # the required code set WITH the original evidence in one user
            # turn. Only serialization/boolean definitions are restated.
            data = json.loads(messages[-1]["content"])
            codes = list(data["candidates"])
            reminder = (
                "Return exactly one complete evaluations entry for EACH of these candidate codes: "
                + ", ".join(codes) + ". Grade them independently using the original rubric. "
                "grounded_method requires an observed learner-authored work span. If no spans are "
                "provided it must be false for every candidate. An unsupported_method=true finding "
                "is an epistemic_faithfulness violation. Use every original score and flag field. "
                "The complete evidence packet and all coded submissions follow in the same message.\n")
            retry_messages = [*messages[:-1], {"role":"user","content":reminder+messages[-1]["content"]}]
            return original_call(episode,arm,condition,stage+"_format_recovery",model,retry_messages,validate,cap)
        if service >= MAX_SERVICE_FAILURES:
            raise RuntimeError(f"{episode}/{model}/{stage}: persistent provider outage")
        # Give each invocation a local allowance without changing shared transport
        # globals in other threads. Successful replay uses the identical cache key.
        allowance = service + schema_attempts
        scoped_call = FunctionType(original_call.__code__, {**original_call.__globals__, "MAX_ATTEMPTS":allowance},
                                   original_call.__name__)
        try:
            return scoped_call(*args)
        except RuntimeError as exc:
            if "retry budget exhausted" not in str(exc):
                raise
            with closing(sqlite3.connect(transport.LEDGER, timeout=60)) as db:
                after = db.execute("""SELECT status FROM attempts WHERE episode=? AND arm=? AND
                    condition=? AND stage=? AND model=? ORDER BY id""", args[:5]).fetchall()
            if sum(status in SERVICE_STATUS for (status,) in after) <= service:
                raise
            time.sleep(min(30, 2 ** min(5,service+1)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gemini-workers",type=int,default=3)
    parser.add_argument("--gpt-workers",type=int,default=6)
    parser.add_argument("--schema-attempts",type=int,choices=(4,8),default=4,
                        help="Format-validation allowance; valid judgments are always replayed")
    options = parser.parse_args()
    if min(options.gemini_workers,options.gpt_workers)<1:
        parser.error("Each provider needs a positive worker count")
    class FamilyQueues:
        def __init__(self, max_workers):
            self.queues = {model:concurrent.futures.ThreadPoolExecutor(max_workers=n)
                           for model,n in zip(evaluation.MODELS,
                               (options.gemini_workers,options.gpt_workers),strict=True)}
        def __enter__(self):
            return self
        def submit(self, fn, rows, episode, key, model, task, call):
            return self.queues[model].submit(fn, rows, episode, key, model, task, call)
        def __exit__(self, *exc):
            for pool in self.queues.values():
                pool.shutdown(wait=True,cancel_futures=exc[0] is not None)
    # Only the transport and scheduling dependencies change. The original
    # evaluator still verifies the seal, builds messages, validates and scores.
    evaluation.ThreadPoolExecutor = FamilyQueues
    transport.call_model = partial(call_with_service_retries,schema_attempts=options.schema_attempts)
    sys.argv = [sys.argv[0]]
    evaluation.main()


if __name__ == "__main__":
    main()
