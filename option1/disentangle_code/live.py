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
from omni import Eduardo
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


def to_eduardo(tr):
    import torch
    watch.stage("load_E")
    drop_cache()
    before = trim_cache(13000)
    e = Eduardo()
    e.ready()
    overlap = trim_cache(0)
    # Use physical occupancy, discounting ALL of this process's torch reservations.
    residual = (torch.cuda.mem_get_info()[1]/2**20 - overlap - torch.cuda.memory_reserved()/2**20)
    offload = residual >= watch.FLOOR + 256 and read(SUMMARY/"parity.json")["QE_alone_safe"]
    if offload:
        watch.before_free(torch.cuda.memory_reserved()/2**20)
        tr.model.to("cpu")
        gc.collect()
        drop_cache()
    after = trim_cache(0)
    stats = dict(before_free_mib=before, E_overlap_free_mib=overlap, predicted_QE_mib=residual,
                 TR_offloaded=offload, E_free_mib=after)
    return e,stats


def to_tr(tr, e, stats):
    import torch
    drop_cache()
    stats["reload_free_mib"] = trim_cache(17408 if stats["TR_offloaded"] else 0)
    if stats["TR_offloaded"]:
        tr.model.to("cuda:0")
    stats["TR_overlap_free_mib"] = trim_cache()
    # Count only the new TR weights plus the measured, resident Q baseline from before E.
    total = torch.cuda.mem_get_info()[1]/2**20
    require(total - stats["before_free_mib"] >= watch.FLOOR and
            all(p.device.type == "cuda" for p in tr.model.parameters()), "unsafe E release")
    e.close()
    stats["TR_free_mib"] = trim_cache()
    require(total - stats["TR_free_mib"] >= watch.FLOOR, "Q+TR residency")
    save(SUMMARY / "handoff.json", stats)


def seal(job):
    results = metrics.aggregate({name:read(SUMMARY/(name+".json"))
                for name in ("eduardo4b","tr_disentangle","lt","mtb")})
    save(SUMMARY / "all_results.json",results)
    require(results == read(SUMMARY / "all_results.json"), "seal replay")
    save(SUMMARY / "outcome.json",dict(job=job,CA=0,draws=12288,dialogues=768,
            mtb=960,lt=288,results_sha256=digest(results)))


def run():
    import mtb
    import torch
    job = os. environ["SLURM_JOB_ID"]
    require(__debug__ and os. environ["SLURM_JOB_NAME"] == "opt1-disentangle-all", "job identity")
    watch.stage("parity")
    q = Student()
    parity = phase("parity",checks.pre_score,q)
    phase("guide",guide.prepare)
    watch.stage("MTB")
    tr = Agent("TR")
    cfg = tr.model.generation_config.to_dict()
    phase("MTB",mtb.run,tr)
    require(cfg == tr.model.generation_config.to_dict(), "MTB altered tutor configuration")
    drop_cache()
    require(phase("LT",q.command,"LT") is True, "incomplete LT")
    e, stats = to_eduardo(tr)
    require(q.command("E_parity") == parity["student_E"], "E student drift")
    run_panel(q,e,"E")
    phase("handoff",to_tr,tr,e,stats)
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
