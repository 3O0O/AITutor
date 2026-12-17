"""Gate 1 generation with immutable per-episode checkpoints.

Stage B1: --cohort full --skip-judges --workers 4. A separate stage consumes
the sealed releases for blinded judging. The R1–R6 development runs are archived.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import fcntl
import sys

from .offline_v3 import offline
from .run_io import HERE, PROTOCOL, ROOT, MICRO_R6, SMOKE_R5, V3, atomic, encoded, frozen_inputs, read, sha, check_archive, output_path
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


def run(*, cohort="micro_r6", skip_judges=False, workers=4, gemini_workers=3, gpt_workers=4):
    from .arms_v3 import build_episode
    from .eval_v3 import evaluate, seal_generation, write
    from .report_v3 import write_report
    protocol = read(PROTOCOL)
    if (workers,gemini_workers,gpt_workers) != tuple(protocol[k] for k in ("workers","gemini_workers","gpt_workers")):
        raise ValueError("Worker counts differ from the frozen protocol")
    if skip_judges and cohort not in ("full", "micro_r6"):
        raise ValueError("This cohort has no generation-only protocol")
    if cohort == "micro_r6":
        from .micro_v3 import write_report
        design = protocol["micro_r6"]
        run_dir = MICRO_R6
    elif cohort in ("smoke", "smoke_r5"):
        design = protocol["smoke"]
        run_dir = SMOKE_R5
    elif cohort == "full":
        from .b1_authorization import authorize_full_b1
        from .b1_seal import full_design
        from .micro_v3 import generation_requests
        authorization = authorize_full_b1(inventory(protocol))
        design = full_design()
        run_dir = HERE/"full_v3"
    else:
        raise ValueError("Unknown cohort")
    with run_lock(run_dir):
        check_archive(run_dir, initialize=True)
        if cohort == "full":
            generation_requests(run_dir, design, protocol["generation_model"])
            write(run_dir/"b1_authorization.json", authorization, immutable=True)
        fingerprint = freeze(run_dir,protocol)
        offline(run_dir)
        public, frozen, items = frozen_inputs(protocol,design)
        cert_pin = protocol.get("policy_certificate_sha256")
        certificate = read(HERE/"policy_certificate.json") if cert_pin else None
        if certificate and (certificate.get("threshold") != protocol["threshold"]
                            or certificate.get("certificate_sha256") != cert_pin):
            raise ValueError("Policy certificate differs from the frozen protocol")
        rows = []
        transport = None
        sealed = any((run_dir/name).is_file() for name in
                     ("generation_manifest.json", "generation_freeze.json", "release_sha256_manifest.json"))
        expected_paths = {run_dir/"checkpoints"/cond/(eid+".json") for cond, eid in items}
        existing = set(run_dir.glob("checkpoints/*/*.json"))
        if not existing <= expected_paths or (sealed and existing != expected_paths):
            raise ValueError("Checkpoint inventory differs from the locked cohort or existing freeze")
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
            if existing != expected_paths:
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
            if cohort == "full":
                from .b1_seal import seal_full_generation
                seal_full_generation(run_dir, rows, items)
            else:
                seal_generation(run_dir,rows,items)
            if cohort not in ("micro_r6", "full"):
                evaluate(run_dir,rows,items,transport,gemini_workers=gemini_workers,gpt_workers=gpt_workers)
        except BaseException as exc:
            if cohort == "full":
                # Leave the ledger and checkpoints resumable. Post-hoc reporting
                # can only begin after both immutable full-cohort seals exist.
                raise
            rows = [_checkpoint(path,fingerprint,(path.parent.name,path.stem))
                    for path in sorted(run_dir.glob("checkpoints/*/*.json"))]
            write_report(run_dir,rows,items,error=str(exc) or type(exc).__name__)
            raise
        finally:
            if transport is not None:
                transport.close()
        if cohort == "full":
            from .verify_v3 import verify_run, verify_release_audits, seal_report, verify_artifacts
            from .b1_audit import write_audit
            count = generation_requests(run_dir, design, protocol["generation_model"])
            verification = verify_run(run_dir, rows, items)
            verification["raw_release_audit_replay"] = verify_release_audits(rows, items, frozen)
            if verification["ledger"]["attempts"] != count or verification["panel_jobs_complete"]:
                raise ValueError("Unexpected B1 request or judgment")
            summary = write_audit(run_dir, rows, items, verification)
            seal_report(run_dir)
            verify_artifacts(run_dir)
            return summary
        return write_report(run_dir,rows,items)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort",choices=("micro_r6","smoke_r5","smoke","full"),default="micro_r6")
    parser.add_argument("--skip-judges", action="store_true", help="Generation and deterministic audits only")
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--gemini-workers",type=int,default=3)
    parser.add_argument("--gpt-workers",type=int,default=4)
    args = parser.parse_args()
    run(**vars(args))


if __name__ == "__main__":
    main()
