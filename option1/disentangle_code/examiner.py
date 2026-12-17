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
from protocol import roster, groups, RUN, digest, read, require, save, templates, wire

SUMMARY = RUN / "summary"
CP = RUN / "checkpoints"


def draw_checkpoint(i, kind, cells):
    save(CP / f"{i}.{next(iter(cells)).split('_')[0]}.{kind}.json", cells)


def attach(tag):
    from live import fresh
    rows = fresh(tag)
    for pos,r in enumerate(rows):
        r["arms"] = {arm:read(CP / f"{r['idx']}.{arm}.json") for arm in roster(tag,pos)}
    return rows


def packet(rows, tag, verify=False):
    s = read(SUMMARY/"sources.json")
    blind, key = review.packet(rows,s["blind" if tag=="TR" else "e_blind"],tag,
                               digest(["paired",tag,read(RUN/"sealed/exam.json")]))
    for path,data in ((RUN/f"blind_{tag}.json",blind),(RUN/f"sealed/{tag}_key.json",key)):
        if not verify:
            save(path,data)
        require(read(path)==data, "review packet")
    return dict(count=len(key), blind_sha256=digest(blind), key_sha256=digest(key))


def report(tag, rows, tok, verify=False, complete=True):
    notes = guide.assigned(tag,rows)
    safety = review.audit(rows,read(RUN/"sealed/exam.json"),notes)
    out = metrics.panel(rows,tag,safety,complete)
    if complete:
        out["routing"] = guide.coverage(tag,rows,notes,tok)
        out["blind"] = packet(rows,tag,verify)
    path = SUMMARY/("tr_disentangle.json" if tag=="TR" else "eduardo4b.json")
    if not verify:
        save(path,out)
    require(read(path)==out, "panel replay")
    return out


def draws(q, tag):
    import cost
    native()
    from eduardo_score import grader
    watch.stage(tag+"_draws")
    rows = attach(tag)
    prompts, exam, grade = templates(), read(RUN/"sealed/exam.json"), grader()
    for j,group in enumerate(groups(rows,6)):
        watch.guard(180)
        start = time.monotonic()
        arms = roster(tag,6*j,rotation=j)
        assessment.assess_group(q,group,arms,"transfer",prompts,exam,grade,draw_checkpoint)
        save(RUN/"groups"/f"done_{tag}_{j:02}.json",group_seal(group,arms))
        cost.record(tag+"_draws",start,group=j,draws=len(arms)*96)
        report(tag,rows[:6*(j+1)],q.tokenizer,complete=6*(j+1)==len(rows))
        print(tag,"sealed group",j+1,flush=True)
    return True


def group_seal(group,arms):
    return dict(indices=[r["idx"] for r in group], order=list(arms),sha256=digest(group))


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
        self.plan = ["controls","overlap","parity","LT","E_parity","E","S","TR"]

    def step(self, action, requests):
        require(self.plan, "closed student session")
        if action == "turns":
            require(self.plan[0] in ("E","TR") and isinstance(requests, list) and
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
            self.cases = read(RUN/"public/sanity.json")
            return student_suite(self.q, self.prompts, self.cases)
        if action == "LT":
            import lt
            cfg = self.q.model.generation_config.to_dict()
            lt.run(self.q)
            require(self.q.model.generation_config.to_dict()==cfg, "LT changed student configuration")
            return True
        if action in ("E","TR"):
            return draws(self.q,action)
        if action == "S":
            guide.self_prep(self.q)
        return student_canary(self.q,self.prompts,self.cases)


def serve(out):
    session = Session(runtime.Agent("Q"))
    for line in sys.stdin:
        response = session.step(*json.loads(line))
        runtime.drop_cache()
        print(wire(response), file=out, flush=True)
    require(not session.plan, "premature examiner EOF")


if __name__ == "__main__":
    pipe = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2,1)  # native extensions may print diagnostics to stdout
    with contextlib.redirect_stdout(sys.stderr):
        serve(pipe)
    os._exit(0)
