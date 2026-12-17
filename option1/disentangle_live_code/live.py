"""One sequential allocation. Tutors see only public requests, never grades or future prompts."""
import gc
import os
import sys
import time

import checks
import cost
import dialogue
import guide
import metrics
import watch
from protocol import RUN, templates, read, require, save, digest
from runtime import Agent, drop_cache, trim_cache
from student import Student

SUMMARY = RUN / "summary"


def fresh(tag):
    panel = read(RUN / "public/panel.json")
    s = read(SUMMARY / "sources.json")
    require([r["idx"] for r in panel] == s["indices"]
            and all(set(r) == {"idx", "problem"} for r in panel), "teaching boundary")
    data = {r["idx"]:r for r in panel}
    return [dict(**data[i], arms={}) for i in s["e_indices" if tag=="E" else "indices"]]


def record_dialogue(i, arm, rec):
    save(RUN / "checkpoints" / f"{i}.{arm}.json", rec)


def snapshot(group, tag, move):
    save(RUN / "groups" / f"{tag}.{group[0]['idx']}.json",
         dict(move=move, rows=[dict(idx=r["idx"], arms=r["arms"]) for r in group]))


def phase(name, fn, *args):
    watch.stage(name)
    start = time.monotonic()
    print("Starting", name, flush=True)
    result = fn(*args)
    cost.record(name,start)
    return result


def run_panel(q, tutor, tag):
    prompts = templates()
    watch.stage(tag+"_live")
    rows = fresh(tag)
    # Entire-panel live batching mirrors 115424, including the shared long-turn tail.
    # Each six-source assessment is then an independent atomic checkpoint.
    dialogue.converse(q,tutor,rows,tag,prompts,guide.assigned(tag,rows),
                      record_dialogue,snapshot,cost.record)
    drop_cache()
    require(q.command(tag) is True, "incomplete panel")


def check_overlap(stats, parity):
    total = parity["total_mib"]
    require(stats["E_pid"] == parity["E_pid"] and
            watch.SPARE + 17408 <= stats["QE_free_mib"] <= total-watch.FLOOR and
            stats["TR_overlap_free_mib"] >= watch.SPARE and
            0 < stats["TR_weights_mib"] <= stats["TR_allocated_mib"] and
            stats["projected_QTR_mib"] == parity["Q_baseline_mib"] + stats["TR_weights_mib"] and
            watch.FLOOR + 256 <= stats["projected_QTR_mib"] <= total-stats["TR_overlap_free_mib"],
            "unsafe E release")


def to_tr(e, parity):
    """Overlap weights only. This ordering is safe on either side of minute 60."""
    import torch
    checks.check_release(parity)
    drop_cache()
    require(e.worker.poll() is None and torch.cuda.memory_reserved() <= 256 * 2**20,
            "unexpected residency at E completion")
    stats = dict(E_pid=e.worker.pid, QE_free_mib=trim_cache(17408))
    tr = Agent("TR")
    drop_cache()
    require(e.worker.poll() is None and all(p.device.type == "cuda" for p in tr.model.parameters()),
            "missing tutor during overlap")
    weights = sum(p.numel()*p.element_size() for p in tr.model.parameters()) / 2**20
    # Never count the E context, KV blocks, or TR allocator slack towards the floor.
    stats.update(TR_overlap_free_mib=trim_cache(), TR_weights_mib=weights,
                 TR_allocated_mib=torch.cuda.memory_allocated() / 2**20,
                 projected_QTR_mib=parity["Q_baseline_mib"] + weights)
    check_overlap(stats, parity)
    e.close()
    gc.collect()
    drop_cache()
    stats["TR_free_mib"] = trim_cache()
    require(parity["total_mib"] - stats["TR_free_mib"] >= watch.FLOOR, "Q+TR residency")
    save(SUMMARY / "handoff.json", stats)
    return tr


def seal(job):
    results = metrics.aggregate({name:read(SUMMARY/(name+".json"))
                for name in ("eduardo4b","tr_disentangle","lt","mtb")})
    save(SUMMARY / "all_results.json",results)
    require(results == read(SUMMARY / "all_results.json"), "seal replay")
    save(SUMMARY / "outcome.json",dict(job=job,prior_job="115647",CA=0,draws=12288,dialogues=768,
            mtb=960,lt=288,results_sha256=digest(results)))


def run():
    import torch
    job = os. environ["SLURM_JOB_ID"]
    require(__debug__ and os. environ["SLURM_JOB_NAME"] == "opt1-disentangle-live", "job identity")
    watch.stage("parity")
    q = Student()
    parity, e = phase("parity",checks.pre_score,q)
    run_panel(q,e,"E")
    tr = phase("handoff",to_tr,e,parity)
    require(phase("S",q.command,"S") == parity["student_TR"], "TR student drift")
    run_panel(q,tr,"TR")
    phase("seal",seal,job)
    torch.cuda.synchronize()
    watch.release_barrier(job)
    q.close()
    # Keep TR reachable through acknowledged shutdown.
    require(tr.model is not None, "early TR release")


if __name__ == "__main__":
    run()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)
