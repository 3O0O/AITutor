"""One allocation. No dependency jobs, score-dependent retries or human waits."""
import gc
import os
import sys
import assessment
import checks
import dialogue
import metrics
import watch
from omni import Eduardo
from protocol import ARMS, RUN, digest, read, require, save
from runtime import drop_cache, trim_cache, working_mib

SUMMARY = RUN / "summary"
CHECKPOINT = RUN / "checkpoints"


def record_dialogue(i, arm, rec):
    save(CHECKPOINT / f"{i}.{arm}.json", rec)


def record_draws(i, kind, cells):
    save(CHECKPOINT / f"{i}.{next(iter(cells)).split('_')[0]}.{kind}.json", cells)


def export(rows):
    blind, key = metrics.packet(rows)
    for view in ("full", "ablated"):
        save(RUN / f"blind_{view}.json", dict(instructions=blind["instructions"], items=blind[view]))
    save(RUN / "sealed/blind_key.json", key)
    save(SUMMARY / "packet.json", dict(count=key["count"], shortfall=key["shortfall"],
                                      distinct_sources=key["distinct_sources"], strata=key["strata"],
                                      blind_sha256=digest(blind), key_sha256=digest(key)))


def spend(rows, q, prompts):
    watch.stage("TR_transfer")
    assessment.assess(q, rows, ARMS["TR"], "transfer", prompts, record_draws)
    watch.stage("gate")
    gate = metrics.gate(rows)
    save(SUMMARY / "gate.json", gate)
    require(read(SUMMARY / "gate.json") == gate, "gate durability")
    print("gate", gate["hits"], "margin", gate["margin_hits"], "pass", gate["pass_gate"], flush=True)
    return gate["pass_gate"]


def fresh():
    public = read(RUN / "public/panel.json")
    require([r["idx"] for r in public] == read(SUMMARY / "sources.json")["indices"]
            and all(set(r) == {"idx", "problem"} for r in public), "teaching boundary")
    return [dict(**r, arms={}) for r in public]


def complete(q, tr, rows, prompts):
    import torch
    watch.stage("TR_same")
    incoming = []

    def overlap():
        # Overlap E with the final scored TR same-task group. Bound prefill
        # across all 48 rows, including splits for long histories.
        watch.stage("handoff")
        drop_cache()
        peak = torch.cuda.max_memory_allocated()/2**20
        measured = peak - torch.cuda.memory_allocated()/2**20
        extra = 13000 + max(measured, working_mib(48, 2731, 800))
        free = trim_cache(extra)
        save(SUMMARY / "handoff.json", dict(before_free_mib=free, required_mib=extra, spare_mib=4096,
                                             measured_peak_mib=peak, measured_transient_mib=measured))
        incoming.append(Eduardo())

    assessment.assess(q, rows, ARMS["TR"], "same", prompts, record_draws, overlap)
    e, = incoming
    e.ready()
    drop_cache()
    # Lower bound surviving memory by excluding all parent allocator blocks
    # except the still-active student weights. The child's weights remain live.
    qbytes = sum(p.numel()*p.element_size() for p in q.model.parameters())
    floor = watch.before_free((torch.cuda.memory_reserved() - qbytes)/2**20)
    require(floor >= watch.FLOOR, "unsafe tutor unload")
    del tr.model
    gc.collect()
    drop_cache()
    free = trim_cache(13000)
    save(SUMMARY / "handoff.json", dict(read(SUMMARY / "handoff.json"),
         predicted_floor_mib=floor, after_free_mib=free))
    check = checks.student_canary(q, prompts, read(RUN / "public/sanity.json"))
    require(check == read(SUMMARY / "parity.json")["student_E"], "handoff token drift")
    watch.stage("Cold")
    for r in rows:
        r["arms"]["Cold"] = {}
    for kind in assessment.KINDS:
        assessment.assess(q, rows, ("Cold",), kind, prompts, record_draws)
    watch.stage("E_live")
    new = fresh()
    dialogue.converse(q, e, new, "E", prompts, record_dialogue)
    watch.stage("E_post")
    for kind in assessment.KINDS:
        assessment.assess(q, new, ARMS["E"], kind, prompts, record_draws)
    for r, s in zip(rows, new):
        require(r["idx"] == s["idx"], "panel alignment")
        r["arms"].update(s["arms"])
    save(SUMMARY / "full.json", metrics.full(rows))
    export(rows)
    return e


def main():
    import torch
    require(__debug__ and os. environ["SLURM_JOB_NAME"] == "opt1-live-eduardo", "job identity")
    watch.stage("parity")
    q, tr, prompts = checks.pre_score()
    rows = fresh()
    watch.stage("TR_live")
    dialogue.converse(q, tr, rows, "TR", prompts, record_dialogue)
    torch.cuda.reset_peak_memory_stats()
    passed = spend(rows, q, prompts)
    e = complete(q, tr, rows, prompts) if passed else None
    save(SUMMARY / "outcome.json", dict(job=os. environ["SLURM_JOB_ID"], CA=0,
         result="full" if passed else "stopped_at_gate", dialogues=480 if passed else 288,
         draws=18432 if passed else 4608))
    watch.stage("release")
    if e:
        e.close()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
