"""Public teaching process. Only a GO bit returns from the assessment path."""
import gc
import os
import sys
import time

import checks
import cost
import dialogue
import guide
import watch
from omni import Eduardo
from protocol import RUN, templates, read, require, save
from runtime import drop_cache, trim_cache
from student import Student

SUMMARY = RUN / "summary"


def fresh():
    panel = read(RUN / "public/panel.json")
    require([r["idx"] for r in panel] == read(SUMMARY / "sources.json")["indices"]
            and all(set(r) == {"idx", "problem"} for r in panel), "teaching boundary")
    return [dict(**r, arms={}) for r in panel]


def record_dialogue(i, arm, rec):
    save(RUN / "checkpoints" / f"{i}.{arm}.json", rec)


def snapshot(group, tag, move):
    save(RUN / "groups" / f"{tag}.{group[0]['idx']}.json",
         dict(move=move, rows=[dict(idx=r["idx"], arms=r["arms"]) for r in group]))


def handoff(q, tr):
    import torch
    watch.stage("handoff")
    start = time.monotonic()
    drop_cache()
    free = trim_cache(13000)
    # Only weights overlap. No concurrent post-test KV peak during a model load.
    e = Eduardo()
    e.ready()
    lower = watch.before_free(torch.cuda.memory_reserved()/2**20)
    require(lower >= watch.FLOOR, "unsafe tutor unload")
    del tr.model
    gc.collect()
    drop_cache()
    after = trim_cache(13000)
    save(SUMMARY / "handoff.json", dict(before_free_mib=free, required_mib=13000,
         predicted_floor_mib=lower, after_free_mib=after, elapsed_s=time.monotonic()-start))
    require(q.command("swap") == read(SUMMARY / "parity.json")["student_E"], "handoff token drift")
    return e


def timing(*args, **kwargs):
    cost.record(RUN, *args, **kwargs)


def run():
    require(__debug__ and os. environ["SLURM_JOB_NAME"] == "opt1-check-eduardo", "job identity")
    watch.stage("guide")
    notes = guide.prepare()
    watch.stage("parity")
    q = Student()
    tr = checks.pre_score(q, notes)
    prompts = templates()
    watch.stage("TR_live")
    dialogue.converse(q, tr, fresh(), "TR", prompts, notes, record_dialogue, snapshot, timing)
    drop_cache()
    passed = q.command("gate")
    require(type(passed) is bool, "invalid continuation signal")
    print("Phase 1 GO", passed, flush=True)
    e = None
    if passed:
        require(q.command("same") is True, "incomplete TR same")
        e = handoff(q, tr)
        require(q.command("cold") is True, "incomplete cold")
        watch.stage("E_live")
        dialogue.converse(q, e, fresh(), "E", prompts, notes, record_dialogue, snapshot, timing)
        drop_cache()
        require(q.command("full") is True, "incomplete full")
    save(SUMMARY / "outcome.json", dict(job=os. environ["SLURM_JOB_ID"], CA=0,
         result="full" if passed else "stopped_at_gate", dialogues=600 if passed else 360,
         draws=23040 if passed else 5760))
    watch.stage("release")
    if e:
        e.worker.stdin.close()
    q.close()
    if e:
        e.close()


if __name__ == "__main__":
    run()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)
