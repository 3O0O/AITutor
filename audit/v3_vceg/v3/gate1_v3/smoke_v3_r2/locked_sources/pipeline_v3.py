"""Run the offline gate, resumable generation, post-seal panel and report, in order.

From the repository root, invoke v3/.venv/bin/python -B -m
audit.v3_vceg.v3.gate1_v3.pipeline_v3 --workers 4 --gemini-workers 3 --gpt-workers 4.
The default cohort is the nine-episode smoke.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import fcntl
import sys

from .offline_v3 import offline
from .run_io import HERE, PROTOCOL, ROOT, SMOKE, V3, atomic, encoded, frozen_inputs, read, sha, check_archive, output_path
from .transport_v3 import Transport


def inventory(protocol):
    from audit.v3_vceg.gate1_stage1_v2.replay_io import generation_inventory
    paths = [p for package in (V3, V3/"formal_v3", V3/"epistemic_v3", HERE)
             for p in package.glob("*.py")]
    paths.extend([V3/"formal_v3/receipt_schemas.json", V3/"formal_v3/env_manifest.json"])
    import scipy
    import sympy
    import z3
    # The separately published policy certificate commits to this digest. Its
    # own hash cannot form part of the pipeline fingerprint it certifies.
    policy = {k:v for k,v in protocol.items() if k != "policy_certificate_sha256"}
    sources = {str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in paths}
    sources.update(generation_inventory())
    for name in ("eval_gate1_stage1.py","posthoc_audit.py"):
        path = V3.parent/"gate1_stage1_v2"/name
        sources[str(path.relative_to(ROOT))] = sha(path.read_bytes())
    return {"sources":sources, "policy":policy,"python":list(sys.version_info[:3]),
            "libraries":{"scipy":scipy.__version__,"sympy":sympy.__version__,"z3":z3.get_version_string()}}


@contextmanager
def run_lock(run_dir):
    run_dir = output_path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    with (run_dir/"pipeline.lock").open("a") as lease:
        try:
            fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another process owns the Gate 1 run") from None
        yield


def freeze(run_dir, protocol):
    packet = inventory(protocol)
    fingerprint = sha(encoded(packet))
    artifact = {"pipeline_sha256":fingerprint, "inventory":packet,
                "protocol_sha256":sha(PROTOCOL.read_bytes())}
    path = run_dir / "protocol_lock.json"
    if path.exists():
        if read(path) != artifact:
            raise ValueError("Sealed protocol, environment or source code changed since run started")
    else:
        atomic(path, artifact)
    return fingerprint


def _checkpoint(path, fingerprint, identity):
    row = read(path)
    claimed = row.pop("checkpoint_sha256",None)
    if (claimed != sha(encoded(row)) or row.get("pipeline_sha256") != fingerprint or
        (row.get("condition"),row.get("episode_id")) != identity):
        raise ValueError("Episode checkpoint commitment mismatch")
    return {**row, "checkpoint_sha256":claimed}


def run(*, cohort="smoke", workers=4, gemini_workers=3, gpt_workers=4):
    from .arms_v3 import build_episode
    from .eval_v3 import evaluate, seal_generation
    from .report_v3 import write_report
    protocol = read(PROTOCOL)
    if (workers,gemini_workers,gpt_workers) != tuple(protocol[k] for k in ("workers","gemini_workers","gpt_workers")):
        raise ValueError("Worker counts differ from the frozen protocol")
    if cohort in ("smoke", "smoke_r2"):
        design = protocol["smoke"]
        run_dir = SMOKE
    elif cohort == "full":
        if not (SMOKE/"smoke_v3_r2_metrics.json").exists() or read(SMOKE/"smoke_v3_r2_metrics.json").get("recommendation") != "Go":
            raise ValueError("Full cohort requires a passed smoke report")
        design = {"outcome_only":[f"G0-{n:03}" for n in range(1,41)],
                  "observed_work":[f"G0-{n:03}" for n in range(1,13)]}
        run_dir = HERE/"full_v3"
    else:
        raise ValueError("Unknown cohort")
    with run_lock(run_dir):
        check_archive(run_dir, initialize=True)
        offline(run_dir)
        fingerprint = freeze(run_dir,protocol)
        public, frozen, items = frozen_inputs(protocol,design)
        cert_pin = protocol.get("policy_certificate_sha256")
        certificate = read(HERE/"policy_certificate.json") if cert_pin else None
        if certificate and (certificate.get("threshold") != protocol["threshold"]
                            or certificate.get("certificate_sha256") != cert_pin):
            raise ValueError("Policy certificate differs from the frozen protocol")
        rows = []
        transport = None
        def generate(k):
            cond,eid = k
            path = run_dir/"checkpoints"/cond/(eid+".json")
            if not path.exists():
                row = build_episode(public[eid],cond,frozen[k],transport,protocol,
                                    pipeline_sha256=fingerprint,policy_certificate=certificate,
                                    certificate_sha256=cert_pin or "")
                row["pipeline_sha256"] = fingerprint
                row["checkpoint_sha256"] = sha(encoded(row))
                atomic(path,row)
            return _checkpoint(path,fingerprint,k)
        try:
            transport = Transport(run_dir)
            failures = []
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {pool.submit(generate,key):key for key in items}
                for fut in as_completed(futures):
                    if fut.cancelled():
                        continue
                    try:
                        row = fut.result()
                    except Exception as exc:
                        failures.append((futures[fut],exc))
                        for pending in futures:
                            pending.cancel()
                    else:
                        rows.append(row)
                        print(f"Checkpoint {row['condition']} {row['episode_id']} ({len(rows)}/{len(items)})",flush=True)
            if failures:
                key, cause = failures[0]
                raise RuntimeError(f"Generation interrupted on {key[0]}/{key[1]}: {cause}") from cause
            rows.sort(key=lambda row:(row["condition"],row["episode_id"]))
            seal_generation(run_dir,rows,items)
            evaluate(run_dir,rows,items,transport,gemini_workers=gemini_workers,gpt_workers=gpt_workers)
        except BaseException as exc:
            if transport is not None:
                transport.close()
            rows = [_checkpoint(path,fingerprint,(path.parent.name,path.stem))
                    for path in sorted(run_dir.glob("checkpoints/*/*.json"))]
            write_report(run_dir,rows,items,error=str(exc) or type(exc).__name__)
            raise
        transport.close()
        return write_report(run_dir,rows,items)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort",choices=("smoke_r2","smoke","full"),default="smoke_r2")
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--gemini-workers",type=int,default=3)
    parser.add_argument("--gpt-workers",type=int,default=4)
    args = parser.parse_args()
    run(**vars(args))


if __name__ == "__main__":
    main()
