"""Run the live smoke (--limit 2) or full diagnostic as a module from the repository root."""
import argparse
import concurrent.futures
import fcntl
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
from . import replay_io as io

SMOKE = ("G0-040", "G0-021")


def restrict():
    def guard(event, args):
        if event != "open" or not isinstance(args[0], (str, bytes, os.PathLike)):
            return
        dest = Path(os.fsdecode(args[0])).resolve()
        if dest.is_relative_to(io.HERE) or dest == Path("/dev/null"):
            return
        if args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            raise PermissionError("Writes must stay inside gate1_stage1")
        if dest in (io.PUBLIC, io.REPO / ".local-config"):
            return
        if dest.is_relative_to(io.REPO) and dest.suffix.lower() in {
                ".json", ".jsonl", ".db", ".sqlite3", ".tsv", ".csv", ".md", ".parquet"}:
            # requests' package metadata and TLS dependencies live inside the existing venv.
            if dest.is_relative_to(Path(sys.prefix).resolve()):
                return
            raise PermissionError("External episode data is closed during generation")
    sys.addaudithook(guard)


def once(path, make):
    if path.is_file():
        return io.read(path)
    obj = make()
    io.atomic(path, obj)
    return obj


def generate_episode(ep, spans, lock_digest):
    from .formal_generation import build_baseline, build_anchor
    from .arms import build_condition
    eid = ep["episode_id"]
    def ask(e, arm, cond, stage, messages, validate, cap):
        if e != eid:
            raise ValueError("Episode/transport mismatch")
        return io.ask_model(e, arm, cond, stage, "gpt-5-mini", messages, validate, cap)
    public_target = ep["target_question_public"]
    clean_episode = {"episode_id":eid, "current_qid":ep["current_qid"],
                     "target_question_public":{k:public_target[k] for k in ("stem","options")}}
    basefile = io.HERE / "checkpoints/baselines" / (eid+".jsonl")
    baseline = once(basefile, lambda:build_baseline(clean_episode, ask))
    if io.sha(baseline["cached_b"].encode()) != baseline["cached_b_sha256"]:
        raise RuntimeError("Baseline byte fingerprint mismatch")
    ap = ep["pinned_anchor"]
    anchor = None
    if ap:
        anchor_ep = {"episode_id":eid,"pinned_anchor":{k:ap[k] for k in ("qid","stem","options")}}
        anchor = once(io.HERE/"checkpoints/anchors"/(eid+".jsonl"),lambda:build_anchor(anchor_ep,ask))
    for cond, work in [(io.MAIN,[])] + ([(io.OBS,spans[eid])] if eid in spans else []):
        path = io.condition_path(eid,cond)
        def produce():
            generated = build_condition(ep,baseline,anchor,work,cond,ask)
            data = {**generated,"episode_id":eid,"condition":cond,"learner_work_spans":work,
                    "baseline":baseline,"anchor":anchor,"generation_protocol_sha256":lock_digest}
            io.validate_record(data,ep,cond,work)
            return data
        data = once(path,produce)
        io.validate_record(data,ep,cond,work)
        if data["generation_protocol_sha256"] != lock_digest:
            raise ValueError("Stale generation checkpoint")
    return eid


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--limit", type=int, choices=(2,40), default=40)
    p.add_argument("--workers",type=int,default=6)
    args = p.parse_args()
    if args.workers < 1:
        p.error("--workers must be positive")
    with (io.HERE/"generation.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        # The isolated projection process releases only episode IDs and learner work.
        # The generation process cannot open the mixed Gate 0 source.
        proc = subprocess.run([sys.executable,"-B",str(io.HERE/"span_projection.py")],
                              check=True,capture_output=True)
        import json
        projection = json.loads(proc.stdout)
        if io.PROJECTION.exists() and io.read(io.PROJECTION) != projection:
            raise ValueError("Observed spans changed")
        if not io.PROJECTION.exists():
            io.atomic(io.PROJECTION,projection)
        restrict()
        if io.SEAL.exists():
            io.verified_rows()
            print("Existing seal verified for all 236 releases.",flush=True)
            return
        public,spans = io.load_public(),io.load_spans()
        protocol = {"public_sha256":io.PUBLIC_SHA,"spans_sha256":io.sha(io.PROJECTION.read_bytes()),
                    "sources":io.generation_inventory(),"model":"gpt-5-mini","reasoning_effort":"low",
                    "arms":list(io.ARMS),"similarity_threshold":0.70,"uplift_threshold":0.60,
                    "smoke_ids":list(SMOKE),"unknown_math":"conceptual only with aligned target and verified mapping for historical edits",
                    "judge_models":["gemini-3-flash-preview","gpt-5-mini"],
                    "panel":"binary flags in separate calls from randomized anonymous preference; allow ties",
                    "analysis":"each provider and pooled signed votes, union of harm flags, one-sided exact 95% upper bound"}
        if io.PROTOCOL.exists() and protocol != io.read(io.PROTOCOL):
            raise RuntimeError("Generation protocol changed; inspect and version checkpoints before resuming")
        if not io.PROTOCOL.exists():
            io.atomic(io.PROTOCOL,protocol)
        fingerprint = io.sha(io.PROTOCOL.read_bytes())
        smoke_path = io.HERE/"smoke_complete.json"
        if args.limit==40 and (not smoke_path.exists() or io.read(smoke_path)["protocol"] != fingerprint):
            raise RuntimeError("Complete the two-episode smoke test first")
        by_id = {r["episode_id"]:r for r in public}
        selected = [by_id[e] for e in SMOKE] if args.limit==2 else public
        errors = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            jobs = {pool.submit(generate_episode,r,spans,fingerprint):r["episode_id"] for r in selected}
            for job in concurrent.futures.as_completed(jobs):
                try:
                    print("Checkpoint complete",job.result(),flush=True)
                except Exception as exc:
                    # Network exception diagnostics from the transport contain only local codes.
                    import traceback
                    traceback.print_exception(exc)
                    errors.append(jobs[job])
        if errors:
            raise SystemExit("Incomplete episodes: "+", ".join(sorted(errors)))
        if args.limit == 2:
            smoke = {"protocol":fingerprint,"ids":list(SMOKE),
                     "checkpoints":{e:io.sha(io.condition_path(e,io.MAIN).read_bytes()) for e in SMOKE}}
            io.atomic(smoke_path,smoke)
            print("Smoke complete: 2 public episodes, 10 matched releases.",flush=True)
            return
        files,rows = io.inventory()
        counts = {c:sum(len(r["releases"]) for r in rows if r["condition"]==c) for c in (io.MAIN,io.OBS)}
        if counts != {io.MAIN:200,io.OBS:36} or protocol["sources"] != io.generation_inventory():
            raise RuntimeError("Full seal failed provenance or completeness checks")
        io.atomic(io.SEAL,{"public_sha256":io.PUBLIC_SHA,"sources":protocol["sources"],"files":files,
                           "counts":counts,"sealed_utc":datetime.now(timezone.utc).isoformat()})
        io.verified_rows()
        print("Sealed and reverified 200 outcome-only + 36 observed-work releases.",flush=True)


if __name__ == "__main__":
    main()
