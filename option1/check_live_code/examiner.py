"""The student and evaluation interpreter never hosts a tutor.

The only replies to a teaching process are public student turns, fixed sanity
and parity metadata, and completion booleans. No prompt KV or RNG state is
carried into a student turn from assessment.
"""
import contextlib
import json
import os
import sys
import time

import assessment
import checks
from assessment import masked
from protocol import chat, ids, prefix
from runtime import drop_cache, native, stream
import greedy
import guide
import metrics
import review
import runtime
import watch
from protocol import ARMS, RUN, digest, read, require, save, templates, wire

SUMMARY = RUN / "summary"
CP = RUN / "checkpoints"


def draw_checkpoint(i, kind, cells):
    save(CP / f"{i}.{next(iter(cells)).split('_')[0]}.{kind}.json", cells)


def panel():
    data = read(RUN / "public/panel.json")
    require([r["idx"] for r in data] == read(SUMMARY / "sources.json")["indices"], "exam order")
    return [dict(**r, arms={}) for r in data]


def attach(rows, tag):
    for r in rows:
        for arm in ARMS[tag]:
            r["arms"][arm] = read(CP / f"{r['idx']}.{arm}.json")


def packet(rows, tok, verify=False):
    sources = read(SUMMARY / "sources.json")
    blind, key = review.packet(rows, sources["blind"], tok, seal=digest(["review-v1", read(RUN / "sealed/exam.json")]))
    docs = {RUN / f"blind_{k}.json": v for k,v in blind.items()}
    docs[RUN / "sealed/blind_key.json"] = key
    docs[SUMMARY / "packet.json"] = dict(count=key["count"], distinct_sources=key["distinct_sources"],
        history_count=key["history_count"], blind_sha256=digest(blind), key_sha256=digest(key))
    require(key["count"] == 48 and key["distinct_sources"] == 48, "review size")
    for path, value in docs.items():
        if not verify:
            save(path, value)
        require(read(path) == value, "packet mismatch")
    return key["count"]


def evidence(rows):
    return review.audit(rows, read(RUN / "sealed/exam.json"), guide.read_guides())


def sanity():
    cases = read(RUN / "public/sanity.json")
    exam = read(RUN / "sealed/sanity_exam.json")
    notes = guide.read_guides()
    require(len(cases) == 4 and all(not review.guide_leak(notes[r["idx"]], exam[str(r["idx"])])
                                   for r in cases), "sanity guide leak")
    return cases


def gate(q, rows, prompts):
    from verify import _requests, _batch, Renderer
    watch.stage("TR_transfer")
    attach(rows, "TR")
    notes = guide.read_guides()
    tr = Renderer("TR")
    for role, batch in _requests(rows, "TR", prompts, notes):
        _batch(role, batch, q if role == "student" else tr, None)
    assessment.assess(q, rows, ARMS["TR"], "transfer", prompts, draw_checkpoint)
    watch.stage("gate")
    result = metrics.gate(rows, evidence(rows))
    save(SUMMARY / "gate.json", result)
    require(read(SUMMARY / "gate.json") == result, "gate durability")
    packet(rows, q.tokenizer)
    return result["pass_gate"]


def continuation(q, rows, prompts, action):
    if action == "same":
        watch.stage("TR_same")
        assessment.assess(q, rows, ARMS["TR"], "same", prompts, draw_checkpoint)
    elif action == "cold":
        watch.stage("Cold")
        for r in rows:
            r["arms"]["Cold"] = {}
        for kind in assessment.KINDS:
            assessment.assess(q, rows, ("Cold",), kind, prompts, draw_checkpoint)
    else:
        require(action == "full", "unknown completion step")
        watch.stage("E_post")
        attach(rows, "E")
        for kind in assessment.KINDS:
            assessment.assess(q, rows, ARMS["E"], kind, prompts, draw_checkpoint)
        save(SUMMARY / "full.json", metrics.full(rows, evidence(rows)))
    return True


def student_canary(q, prompts, cases):
    # Omit the last historical student turn so the task really is student continuation.
    requests = [chat(prefix(p["problem"], p["turns"][:-1], "student"), prompts, "student")
                for p in cases[:2]]
    texts = [q.render(m) for m in requests]
    def run(seed):
        record = {}
        sampled = q.sample(texts, 48, seed, capture=record)
        require(record["output"] and all(record["output"]), "student sampling")
        return {k: digest(v) for k, v in record.items()}, sampled
    first, sampled = run(42017)
    with stream(42017), greedy.no_overrides():
        require(native().generate(q, texts, 48, [], sample=True) == sampled, "native sampling drift")
    require(first == run(42017)[0] and first["output"] != run(42018)[0]["output"],
            "student sampling replay or seed failed")
    exam = read(RUN / "sealed/sanity_exam.json")
    for kind in ("same", "transfer"):
        for cold in (False, True):
            texts = [q.render(masked(prompts, r["problem"], [] if cold else r["turns"],
                                     kind, exam[str(r["idx"])]["transfer_problem"]))
                     for r in cases[:2]]
            first[("cold_" if cold else "post_") + kind] = run(42019)[0]
    return first


def student_suite(q, prompts, rows):
    # Run inside the student interpreter. Only hashes, counts and runtime metadata leave it.
    cases = [prefix(r["problem"], r["turns"]) for r in rows]
    control = greedy.check("Q", q.model, q.tokenizer, watch.guard)
    drop_cache()
    mask = [checks.isolation(q, prompts, p) for p in cases]
    canary = student_canary(q, prompts, rows)
    # Worst legal padded post prefill and a real short sampled continuation.
    text = q.render(chat(prefix(cases[0]["problem"], cases[0]["turns"][:-1], "student"),
                         prompts, "student"))
    require(len(ids(q.tokenizer, text)) <= 2730, "timing width")
    probe = q.sample([text]*48, 8, 42109, width=2730)
    require(len(probe) == 48 and any(r["output_tokens"] > 0 for r in probe), "post width canary")
    drop_cache()
    return dict(greedy={"Q": control}, runtime=q. env, mask_isolation=mask,
                student_TR=canary, width_probe=digest(probe))


class Session:
    def __init__(self, q):
        self.q, self.prompts = q, templates()
        self.plan = ["controls", "overlap", "parity", "gate"]

    def step(self, action, requests):
        require(self.plan, "closed student session")
        if action == "turns":
            require(self.plan[0] in ("gate","full") and isinstance(requests, list) and
                    1 <= len(requests) <= 16, "student turn outside dialogue")
            for req in requests:
                require(3 <= len(req) <= 21 and len(req)%2 == 1 and all(
                    set(t)=={"role","content"} and type(t["content"]) is str and
                    t["role"] == ("system" if not i else "assistant" if i%2 else "user")
                    for i,t in enumerate(req)), "student roles")
            return self.q.turns(requests, "student")
        require(action == self.plan[0] and requests is None, "wrong phase")
        self.plan.pop(0)
        if action == "controls":
            self.cases = sanity()
            return student_suite(self.q, self.prompts, self.cases)
        if action in ("overlap", "parity", "swap"):
            return student_canary(self.q, self.prompts, self.cases)
        if action == "gate":
            self.rows = panel()
            go = gate(self.q, self.rows, self.prompts)
            if go:
                self.plan = ["same", "swap", "cold", "full"]
            return go
        return continuation(self.q, self.rows, self.prompts, action)


def serve(out):
    session = Session(runtime.Agent("Q"))
    for line in sys.stdin:
        response = session.step(*json.loads(line))
        runtime.drop_cache()
        print(wire(response), file=out, flush=True)
    require(not session.plan, "premature examiner EOF")


if __name__ == "__main__":
    pipe = sys.stdout
    with contextlib.redirect_stdout(sys.stderr):
        serve(pipe)
    os._exit(0)
