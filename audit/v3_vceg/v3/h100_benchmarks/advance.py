"""Dispatch resumable, capacity-limited benchmark slices on the <CLUSTER_HOST> node."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import time
import uuid
from inventory import P, inspect_model

Q = "Qwen2.5-7B-Instruct"
A = "Qwen2.5-Math-7B-Instruct"


# A Phase I hold is intentionally narrower than the historical Wave 6 gate.
MTB_RELEASE = "48ee7b955685d9610940c3cd45dd2c8512e729f90389bc7b3b6240454b1c9505"
EDU_PHASE = "d34ba3f1c2a14b51e6564e967b6acb4abef8c24c74be201d3f6ede72896ed65b"
LT_PHASE = "530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35-6a4627575d93"
SLICE_FLAGS = ("--time=00:55:00", "--time-min=00:55:00")
PRIOR_WAVE_SHA256 = "b6c9d8f9bc6797a5e7b214c21937a86d79ff14e6625cbc46400b5e9e861e5af4"
WAVE_55_SHA256 = "867b230b550fab956a2bb53c4c6f48bc6909ebab7c3e6c180b6c9a2dbdeaad7f"
USER = "<CLUSTER_USER>"
STATES = set("""PENDING RUNNING SUSPENDED COMPLETING CONFIGURING COMPLETED CANCELLED
    FAILED TIMEOUT NODE_FAIL PREEMPTED BOOT_FAIL DEADLINE OUT_OF_MEMORY REQUEUED
    REQUEUE_FED REQUEUE_HOLD RESIZING REVOKED SIGNALING SPECIAL_EXIT STAGE_OUT STOPPED""".split())


class UnknownState(Exception):
    """No usable scheduler snapshot. There must be no dispatch in this poll."""


def query(*args, parse):
    """Only idempotent reads may enter this retry loop. Validate inside each try."""
    if args[0] not in {"squeue", "sacct"}:
        raise ValueError("only scheduler reads are retryable")
    for attempt, delay in enumerate((2, 4, 8, None), 1):
        try:
            # A wrapper may print a diagnostic to stderr but exit successfully.
            # Never accept that as an empty queue.
            output = subprocess.check_output(args, text=True, stderr=subprocess.STDOUT, timeout=30)
            return parse(output)
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            print(f"{args[0]} read {attempt}/4 failed: {type(exc).__name__}", flush=True)
            if delay is None:
                raise UnknownState(f"{args[0]} failed all attempts") from exc
            time.sleep(delay)


def parse_queue(lines):
    result = {}
    for line in lines.splitlines():
        j, name, state, gres, n = line.split("|")
        if (not re.fullmatch(r"[1-9]\d*", j) or j in result or not name.strip() or state not in STATES
                or not n.isdigit() or int(n) < 1 or not gres.strip()):
            raise ValueError("invalid squeue record")
        units = 0
        for token in gres.split(","):
            if token not in ("N/A", "(null)"):
                match = re.fullmatch(r"(?:gres/)?gpu(?::[\w.-]+)?:(\d+)(?:\(.*\))?", token)
                if match is None or int(match[1]) < 1:
                    raise ValueError("unrecognized resource request")
                units += int(match[1]) * int(n)
        result[j] = (name, state, units)
    return result


def queue():
    return query("squeue", "-hu", USER, "-o", "%i|%j|%T|%b|%D", parse=parse_queue)


def parse_accounting(lines, ids, elapsed=False):
    result = {}
    for line in lines.splitlines():
        job, state, status, *rest = line.split("|")
        parent, _, step = job.partition(".")
        if (parent not in ids or job in result or (job != parent and not re.fullmatch(r"batch|extern|\d+", step))
                or (state not in STATES and not re.fullmatch(r"CANCELLED by \d+", state))
                or not re.fullmatch(r"\d+:\d+", status)
                or (elapsed and (len(rest) != 1 or not re.fullmatch(r"(?:\d+-)?\d+:\d+:\d+", rest[0])))
                or (not elapsed and rest)):
            raise ValueError("invalid accounting record")
        result[job] = (state, status)
    for job in ids:
        if job not in result or (result[job][0] in ("COMPLETED", "TIMEOUT") and job+".batch" not in result):
            raise ValueError("accounting not yet complete")
        if (result[job][0] in ("COMPLETED", "TIMEOUT")
                and result[job+".batch"][0] in ("PENDING", "RUNNING", "COMPLETING", "CONFIGURING")):
            raise ValueError("batch accounting is still in flight")
    return result


def receipt(j):
    return query("sacct", "-j", j, "-nP", "-o", "JobIDRaw,State,ExitCode",
                 parse=lambda lines: parse_accounting(lines, {j}))


def phase1_tasks():
    """No unrelated rollouts, diagnostics or releases enter this watch."""
    from lt_comparators import output_root

    lt_root = output_root(P, Q)
    if lt_root != P/"outputs/lt-comparators"/Q/LT_PHASE:
        raise UnknownState("LT implementation differs from the committed phase")
    yield "lt-h100-wave1", ["lt-baselines", Q], lt_root/"complete.json", Q
    sealed = P/"outputs/eduardo/rollouts"/Q/"Eduardo-4b/sealed.jsonl"
    yield ("edurl-wave1", ["eduardo", "post", "--trajectories", str(sealed)],
           P/"outputs/eduardo"/Q/EDU_PHASE/"complete.json", Q)


ALL_HELD = "all legacy dispatch"


def phase1_mode(required):
    """Only the original hold authorizes the two Phase I continuations.

    An older coordinator rejects ALL_HELD as an unknown hold, so a rollback
    cannot accidentally refill the three slots reserved for Wave 18.
    """
    path = P/"logs/phase1-hold.json"
    if not required and not path.exists():
        return None
    doc = json.loads(path.read_bytes())
    if doc.get("hold") not in ("controls mtb "+Q, ALL_HELD) or doc.get("release") != MTB_RELEASE:
        raise UnknownState("invalid Phase I hold")
    return doc["hold"]


def tasks():
    yield (
        "edurl-wave1",
        ["eduardo", "cold"],
        P / "outputs/eduardo" / Q / "cold/complete.json",
        Q,
    )
    for model in (Q, A, "TutorRL-7B", "Omni-Edu-4B", "TutorRL-7B-think", "Omni-Edu-9B"):
        yield (
            "mtb-vceg-wave1",
            ["mtb", model, "direct", "--batch", ("16" if model == Q else "12")],
            P / "outputs/mtb" / model / "direct/complete.json",
            model,
        )
    for model, arm in (
        (Q, "B0"),
        (Q, "strong"),
        ("Omni-Edu-4B", "B0"),
        ("Omni-Edu-9B", "B0"),
    ):
        yield (
            "lt-h100-wave1",
            ["lt", model, arm, "--batch", "2"],
            P / "outputs/lt" / model / arm / "complete.json",
            model,
        )
    from lt_comparators import output_root
    yield ("lt-h100-wave1", ["lt-baselines", Q], output_root(P,Q)/"complete.json", Q)
    for track in ("mtb", "lt"):
        yield (
            "mtb-vceg-wave1" if track == "mtb" else "lt-h100-wave1",
            ["controls", track, Q],
            P / "outputs" / track / Q / "controllers/complete.json",
            Q,
        )
    for tutor in ("TutorRL-7B", "Eduardo-4b", "vceg", "ignore-response"):
        yield (
            "edurl-wave1",
            ["rollout", tutor, Q],
            P / "outputs/eduardo/rollouts" / Q / tutor / "sealed.jsonl",
            Q if tutor in ("vceg", "ignore-response") else tutor,
        )

    for model, arm in [
        (m, "direct")
        for m in (Q, A, "TutorRL-7B", "TutorRL-7B-think", "Omni-Edu-4B", "Omni-Edu-9B")
    ] + [(Q, "prompt_only"), (Q, "vceg")]:
        yield (
            "acl-mtb-rewards",
            ["rm", model, arm],
            P / "outputs/mtb" / model / arm / "dual-rm-complete.json",
            model,
        )
    for tutor in ("TutorRL-7B", "Eduardo-4b", "vceg", "ignore-response"):
        sealed = P / "outputs/eduardo/rollouts" / Q / tutor / "sealed.jsonl"
        if sealed.is_file():
            import hashlib

            tag = hashlib.sha256(sealed.read_bytes()).hexdigest()
            yield (
                "edurl-wave1",
                ["eduardo", "post", "--trajectories", str(sealed)],
                P / "outputs/eduardo" / Q / tag / "complete.json",
                Q,
            )


def count_outputs(cmd, marker):
    if cmd[0] == "rm":
        pair = marker.parent
        return sum(
            table_count(pair / (name + ".sqlite"), "scores")
            for name in ("native", "lrec")
        )
    basename, table = {
        "mtb": ("generations.sqlite", "results"),
        "lt": ("generations.sqlite", "results"),
        "eduardo": ("attempts.sqlite", "attempts"),
        "controls": ("receipts.sqlite", "receipts"),
        "lt-baselines": ("receipts.sqlite", "receipts"),
        "rollout": ("trajectories.sqlite", "trajectories"),
    }[cmd[0]]
    n = table_count(marker.parent / basename, table)
    if cmd[0] != "rollout":
        return n
    db_path = marker.parent / basename
    if not db_path.exists():
        return 0
    with sqlite3.connect(db_path.as_uri()+"?mode=ro", uri=True) as db:
        progress = db.execute("select 1 from sqlite_master where name='turn_progress'").fetchone()
        return 12*n + (db.execute("select coalesce(sum(turn*size),0) from turn_progress").fetchone()[0] if progress else 0)


def table_count(path, table):
    if not path.is_file():
        return 0
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
        if not db.execute("select 1 from sqlite_master where type='table' and name=?", (table,)).fetchone():
            return 0
        return db.execute("select count(*) from " + table).fetchone()[0]


def lane(cmd):
    if cmd[0] == "lt-baselines":
        return "lt"
    if cmd[0] == "controls":
        return cmd[1]
    return {"rm":"mtb","mtb":"mtb","lt":"lt","eduardo":"eduardo","rollout":"eduardo"}[cmd[0]]


def priority(cmd):
    """Global main-table order, with a separate occupied-lane check in dispatch."""
    track = lane(cmd)
    if track == "eduardo":
        if cmd[:2] == ["eduardo","cold"]:
            return 0
        tutor = cmd[1] if cmd[0] == "rollout" else Path(cmd[-1]).parent.name
        return {"TutorRL-7B":1,"vceg":40,"Eduardo-4b":42,"ignore-response":44}[tutor] + (cmd[0]=="eduardo")
    if track == "lt":
        if cmd[0]=="lt-baselines":
            return 32
        if cmd[0]=="controls":
            return 33
        return {(Q,"B0"):30,(Q,"strong"):31,("Omni-Edu-4B","B0"):104,("Omni-Edu-9B","B0"):105}[tuple(cmd[1:3])]
    if cmd[0]=="controls":
        return 20
    model,arm=cmd[1:3]
    if arm in ("prompt_only","vceg"):
        return 21 if arm=="prompt_only" else 22
    if model in (Q,A,"TutorRL-7B"):
        return 10+(cmd[0]=="rm")
    return {"Omni-Edu-4B":100,"Omni-Edu-9B":102,"TutorRL-7B-think":106}[model]+(cmd[0]=="rm")


def verified_diagnostic(track):
    if (P/"logs/wave6-mtb-hold.json").is_file():
        from wave6_gate import approved
        return bool(approved(track,receipt))
    from wave5_gate import release
    if release(track, receipt):
        return True
    from wave3_hash import code_hash
    path = P / "outputs/vceg-12item-canary.json"
    if not path.is_file():
        return False
    doc = json.loads(path.read_bytes())
    job = doc["job"]
    items = doc.get("items", [])
    tracks = ("mtb","lt","eduardo")
    if (track not in tracks or doc.get("code_sha256") != code_hash()
            or len(items) != 12 or len({(r["track"],r["key"]) for r in items}) != 12):
        return False
    for name in tracks:
        group = [r for r in items if r["track"] == name]
        if len(group) != 4 or (name == track and not any(r.get("emitted") for r in group)):
            return False
        for row in group:
            if row.get("emitted"):
                if (row["output"] == row["baseline"] or row["decision"] != "edit"
                        or not all(row.get(k) for k in ("blind_admitted","work_pass","audit_pass",
                                                         "edit_receipt","work_receipt","audit_receipt"))):
                    return False
                proof = row["edit_receipt"]
                if (proof.get("cached_b_sha256") != hashlib.sha256(row["baseline"].encode()).hexdigest()
                        or proof.get("candidate_sha256") != hashlib.sha256(row["output"].encode()).hexdigest()
                        or row["audit_receipt"].get("passed") is not True or row["audit_receipt"].get("findings")
                        or row["work_receipt"].get("status") != "MEANINGFUL_WORK_PRESERVED"):
                    return False
                if name == "lt" and (not row.get("transfer_proof") or row.get("transfer_status") != "VERIFIED"):
                    return False
            elif row["baseline"] != row["output"]:
                return False
    states = receipt(job)
    return all(states.get(j)==("COMPLETED","0:0") for j in (job,job+".batch"))


def ready(cmd):
    root = P / "outputs"
    if cmd[0] == "rm":
        return (root/"mtb"/cmd[1]/cmd[2]/"complete.json").is_file()
    if cmd[0]=="lt-baselines":
        folder = root/"lt"/Q
        return (all((folder/arm/"complete.json").is_file() for arm in ("B0","strong"))
                and not (folder/"controllers/complete.json").is_file()
                )
    if cmd[0]=="controls":
        track = cmd[1]
        predecessors = ([root/"mtb/TutorRL-7B/direct/dual-rm-complete.json", root/"mtb"/Q/"direct/complete.json"]
                        if track=="mtb" else [root/"lt"/Q/arm/"complete.json" for arm in ("B0","strong")])
        if track=="lt":
            from lt_comparators import output_root
            predecessors.append(output_root(P,Q)/"complete.json")
        return all(p.is_file() for p in predecessors) and verified_diagnostic(track)
    if cmd[0]=="rollout" and cmd[1] in ("vceg","ignore-response"):
        return verified_diagnostic("eduardo")
    return True


def persist(path, doc):
    tmp = path.with_suffix(".partial")
    with tmp.open("w") as file:
        json.dump(doc, file, sort_keys=True)
        file.flush()
        os.fsync(file.fileno())
    tmp.replace(path)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def load_journal():
    history = P/"logs/submissions.jsonl"
    if not history.is_file():
        return []
    events = [json.loads(line) for line in history.read_text().splitlines()]
    for row in events:
        if (not re.fullmatch(r"[1-9]\d*", row["id"]) or not row["key"].strip()
                or type(row["before"]) is not int or row["before"] < 0):
            raise UnknownState("invalid submission journal entry")
        if "run" in row:
            digest = hashlib.sha256(json.dumps(row["run"], sort_keys=True).encode()).hexdigest()
            if row["run_sha256"] != digest or row["run"]["key"] != row["key"]:
                raise UnknownState("journal run identity mismatch")
    if len({row["id"] for row in events}) != len(events):
        raise UnknownState("duplicate submission journal ID")
    return events


def recover_id(intent):
    """Correlate a lost acknowledgement by exact scheduler comment, never by name."""
    def matches(lines):
        found = set()
        for line in lines.splitlines():
            job, comment = line.split("|", 1)
            if not job.isdigit():
                raise ValueError("invalid job ID")
            if comment == intent["uuid"]:
                found.add(job)
        return found

    active = query("squeue", "-hu", USER, "-o", "%i|%k", parse=matches)
    start = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(intent["time"] - 120))
    accounted = query("sacct", "-u", USER, "-X", "-S", start, "-nP", "-o",
                      "JobIDRaw,Comment", parse=matches)
    ids = active | accounted
    if len(ids) != 1:
        raise UnknownState("ambiguous sbatch acceptance, unresolved intent "+intent["uuid"])
    return ids.pop()


def acknowledge(intent, job):
    root = P/"logs"
    pending = root/"dispatch-intent.json"
    if not re.fullmatch(r"[1-9]\d*", job) or intent["key"] != intent["run"]["key"]:
        raise UnknownState("invalid acknowledgement or mismatched key")
    intent["id"] = job
    persist(pending, intent)
    if "request_sha256" in intent:
        path = root/"wave3-diagnostic-request.json"
        raw = path.read_bytes()
        doc = json.loads(raw)
        if doc.get("submitted") != job:
            if hashlib.sha256(raw).hexdigest() != intent["request_sha256"]:
                raise UnknownState("diagnostic request changed during submission")
            doc.update(submitted=job, epoch=intent["time"], uuid=intent["uuid"],
                       run_sha256=intent["run_sha256"])
            persist(path, doc)
    else:
        matches = [row for row in load_journal() if row["id"] == job or row.get("uuid") == intent["uuid"]]
        if not matches:
            with (root/"submissions.jsonl").open("a") as file:
                file.write(json.dumps(intent)+"\n")
                file.flush()
                os.fsync(file.fileno())
        elif matches != [intent]:
            raise UnknownState("submission conflicts with existing journal")
    pending.unlink()
    print("acknowledged", job, intent["key"], intent["uuid"], flush=True)


def slice_upgrade(previous, run):
    """Allow only the pinned scheduling change at an existing checkpoint."""
    argv = run["command"]
    if (run["launcher_sha256"] != WAVE_55_SHA256 or not run["checkpoint"]
            or argv[:3] != [*SLICE_FLAGS, "-J"] or len(argv) < 6
            or argv[4] != str(P/"src/h100_benchmarks/wave.sbatch")):
        return False
    # Reconstruct the complete old command, including every non-timing flag.
    if argv[3] == "edurl-wave1":
        old_flags = ["--time=00:15:00", "--time-min=00:15:00"]
    else:
        old_flags = ["--time-min=00:04:00" if argv[5] == "mtb" else "--time-min=00:12:00"]
    old_run = dict(run, launcher_sha256=PRIOR_WAVE_SHA256, command=old_flags + argv[2:])
    return previous.get("run") == old_run


def submit(args, key, launcher, argv, *, before=None, marker=None, previous=None, request=None):
    """Persist intent before exactly one sbatch. Any uncertainty blocks redispatch."""
    root = P/"logs"
    pending = root/"dispatch-intent.json"
    if pending.exists():
        raise UnknownState("unresolved submission")
    mode = phase1_mode(args.phase1)
    if mode == ALL_HELD or (mode is not None) != args.phase1:
        raise UnknownState("hold changed during poll")
    run = dict(key=key, command=argv, launcher_sha256=hashlib.sha256(launcher.read_bytes()).hexdigest(),
               checkpoint=str(marker) if marker else None)
    if args.phase1:
        if key.startswith("eduardo "):
            if hashlib.sha256(Path(argv[-1]).read_bytes()).hexdigest() != EDU_PHASE:
                raise UnknownState("Eduardo-4b trajectory digest mismatch")
            sources = ("eduardo.py", "eduardo_score.py")
        else:
            sources = ("lt_comparators.py", "score.py")
        run["source_sha256"] = {name: hashlib.sha256((launcher.parent/name).read_bytes()).hexdigest()
                                for name in sources}
    digest = hashlib.sha256(json.dumps(run, sort_keys=True).encode()).hexdigest()
    if (previous and previous.get("run_sha256", digest) != digest
            and not slice_upgrade(previous, run)):
        raise UnknownState("run identity changed at checkpoint")
    intent = dict(uuid=str(uuid.uuid4()), key=key, time=time.time(), before=before, wave=3,
                  run=run, run_sha256=digest)
    if request is not None:
        intent["request_sha256"] = hashlib.sha256(request.read_bytes()).hexdigest()
    if time.monotonic() >= args.deadline:
        return False
    persist(pending, intent)
    if time.monotonic() >= args.deadline:
        pending.unlink()  # No side effect has been attempted.
        return False
    try:
        reply = subprocess.check_output(
            ["sbatch", "--parsable", "--comment="+intent["uuid"], *argv],
            text=True, stderr=subprocess.PIPE, timeout=60,
        ).strip()
    except (subprocess.SubprocessError, OSError, UnicodeError) as exc:
        raise UnknownState("sbatch acknowledgement lost, intent "+intent["uuid"]) from exc
    if not re.fullmatch(r"[1-9]\d*(?:;[\w.-]+)?", reply):
        raise UnknownState("malformed sbatch acknowledgement for "+intent["uuid"])
    acknowledge(intent, reply.split(";")[0])
    return True


def record_triple(triple, known_ids):
    def parse_evidence(lines):
        seen = set()
        full = []
        for line in lines.splitlines():
            job, partition, state, gres, reason = line.split("|")
            if not job.isdigit() or job in seen or not partition or state not in STATES or not gres or not reason:
                raise ValueError("invalid running evidence")
            seen.add(job)
            if (job in known_ids and partition == "gpu" and state == "RUNNING"
                    and gres == "gres/gpu:nvidia_h100_80gb_hbm3:1"):
                full.append(line)
        return full

    full = query("squeue", "-hu", USER, "-o", "%i|%P|%T|%b|%R", parse=parse_evidence)
    if len(full) == 3:
        ids = [line.split("|")[0] for line in full]
        def parse_elapsed(lines):
            parse_accounting(lines, set(ids), elapsed=True)
            return lines
        accounting = query("sacct", "-j", ",".join(ids), "-nP", "-o",
                           "JobIDRaw,State,ExitCode,Elapsed", parse=parse_elapsed)
        persist(triple, dict(epoch=time.time(), jobs=ids, squeue=full, accounting=accounting))


def poll(args):
    root = P/"logs"
    mode = phase1_mode(args.phase1)
    args.phase1 = mode is not None
    active = queue()
    if args.phase1:
        status = (mode, sorted((j, state) for j, (_, state, _) in active.items()))
        if status != getattr(args, "last_status", None):
            print("phase1 hold", mode, MTB_RELEASE, "queue", status[1], flush=True)
            args.last_status = status
        if mode == ALL_HELD:
            return False
    pending = root/"dispatch-intent.json"
    if pending.exists():
        intent = json.loads(pending.read_bytes())
        if hashlib.sha256(json.dumps(intent["run"], sort_keys=True).encode()).hexdigest() != intent["run_sha256"]:
            raise UnknownState("corrupt pending intent")
        acknowledge(intent, intent.get("id") or recover_id(intent))
        return False

    journal = load_journal()
    latest = {r["key"]: r for r in journal if not (root/f"deferred-pending-{r['id']}.json").is_file()}
    if not args.phase1 and (root/"wave6-mtb-hold.json").exists():
        retired = json.loads((root/"wave6-mtb-hold.json").read_bytes())["epoch"]
        latest = {k:r for k,r in latest.items() if k!="controls mtb "+Q or r["time"]>retired}
    triple = P/"outputs/wave3-three-running.json"
    live_ids = {j for j, (_,state,units) in active.items() if state=="RUNNING" and units==1}
    known_ids = {r["id"] for r in journal if r.get("wave")==3}
    if not args.phase1 and not triple.exists() and len(live_ids & known_ids)==3:
        record_triple(triple, known_ids)

    # If a debug repair fails, retain one slot for its corrected retry.
    stages = ("canary.json","port-canary.json","rm-canary.json","omni-canary.json","vllm-canary.json")
    debug_queued = any(r[0] == "acl-vceg-canary" for r in active.values())
    limit = 3 if debug_queued or all((P/"outputs"/f).is_file() for f in stages) else 2
    w6_hold = (root/"wave6-mtb-hold.json").is_file()
    request = root/"wave3-diagnostic-request.json"
    if not args.phase1 and w6_hold and (not request.is_file() or not json.loads(request.read_bytes()).get("wave6")):
        limit=min(limit,2)
    if len(active) < limit and sum(r[2] for r in active.values()) < 4:
        if not args.phase1 and request.is_file() and not any(r[0]=="vceg-diag12" for r in active.values()):
            from wave3_hash import code_hash
            wanted = json.loads(request.read_bytes())
            if wanted.get("isolated_wave5") and not wanted.get("submitted"):
                fingerprint = wanted["sha256"]
                if wanted.get("campaign") != 4 or not re.fullmatch("[0-9a-f]{64}",fingerprint):
                    raise ValueError("invalid Wave 5 request")
                src = P/"src/wave5-releases"/fingerprint
                actual = subprocess.check_output(["python3","-B","-c","from wave3_hash import code_hash; print(code_hash())"],cwd=src,text=True).strip()
                if actual != fingerprint:
                    raise ValueError("Wave 5 deployment digest mismatch")
                launcher = "wave6_debug.sbatch" if wanted.get("wave6") else "wave5_debug.sbatch"
                if wanted.get("wave8"):
                    if not wanted.get("wave6") or fingerprint != "863fe8ab0fe2d32d3b7d9761b6662cd7538e0f2f3354917a7a29880c54ea2656":
                        raise ValueError("unexpected Wave 8 diagnostic build")
                    launcher = "wave8_gpu.sbatch"
                if wanted.get("wave9"):
                    if not wanted.get("wave6") or fingerprint != "14ff123069062ca358f4fc96bc8db517af8a5839241d74be8bf04bae44a09395":
                        raise ValueError("unexpected Wave 9 diagnostic build")
                    launcher = "wave9_gpu.sbatch"
                if wanted.get("wave10"):
                    if not wanted.get("wave6") or fingerprint != "fc194e949465a2d1c022b84f42913f0c0dc3b5626ab8d2a768ac2b004a672bc6":
                        raise ValueError("unexpected Wave 10 diagnostic build")
                    launcher = "wave10_gpu.sbatch"
                script = P/"src/h100_benchmarks"/launcher
                return submit(args, "diagnostic "+fingerprint, script, [str(script), fingerprint], request=request)
            if wanted["sha256"] == code_hash() and not wanted.get("submitted"):
                script = P/"src/h100_benchmarks/wave4_debug.sbatch"
                return submit(args, "diagnostic "+wanted["sha256"], script,
                              ["--time-min=00:25:00", str(script)], request=request)
        candidates = sorted(phase1_tasks() if args.phase1 else tasks(), key=lambda task: priority(task[1]))
        # Resolve *both* allowed predecessor states before submitting either successor.
        accounting = {}
        if args.phase1:
            for name, cmd, marker, model in candidates:
                prev = latest.get(" ".join(cmd))
                if prev is None:
                    raise UnknownState("missing Phase I predecessor")
                job = prev["id"]
                if job in active:
                    if active[job][0] != name:
                        raise UnknownState("scheduler and journal disagree")
                elif not marker.is_file():
                    states = receipt(job)
                    if states[job][0] in ("PENDING", "RUNNING", "COMPLETING", "CONFIGURING"):
                        raise UnknownState("queue and accounting disagree")
                    accounting[job] = states
        for name, cmd, marker, model in candidates:
            occupied = {lane(r["key"].split()) for r in journal if r["id"] in active}
            if lane(cmd) in occupied or name in {r[0] for r in active.values()} or marker.is_file() or not ready(cmd):
                continue
            key = " ".join(cmd)
            if key in latest:
                prev = latest[key]
                states = accounting.get(prev["id"]) or receipt(prev["id"])
                fixed_failure = prev["id"] in ("112499", "112533", "112545", "112588", "112591", "112593", "112840")
                timeout_with_checkpoint = (states.get(prev["id"],("",))[0] == "TIMEOUT"
                                           and count_outputs(cmd, marker) > prev["before"])
                if not fixed_failure and not timeout_with_checkpoint and any(
                    states.get(i) != ("COMPLETED", "0:0")
                    for i in (prev["id"], prev["id"] + ".batch")
                ):
                    continue
                if prev["id"] not in ("112588","112593","112840") and count_outputs(cmd, marker) <= prev["before"]:
                    continue
            if (
                not (P / "models" / model).is_dir()
                or not inspect_model(P / "models" / model)["complete"]
            ):
                continue
            if (
                model.startswith(("Omni", "Eduardo"))
                and not (P / "outputs/omni-canary.json").is_file()
            ):
                continue
            if cmd[0] == "controls":
                track = cmd[1]
                direct = (
                    P
                    / "outputs"
                    / track
                    / Q
                    / ("direct" if track == "mtb" else "B0")
                )
                if (
                    not (P / "outputs/canary.json").exists()
                    or table_count(direct / "generations.sqlite", "results") <= count_outputs(cmd, marker)
                ):
                    continue
            if cmd[0] in ("controls", "rollout") and not (P / "outputs/port-canary.json").exists():
                continue
            if cmd[0] == "rm":
                if (
                    not (P / "outputs/rm-canary.json").exists()
                    or not (marker.parent / "generations.sqlite").is_file()
                ):
                    continue
                with sqlite3.connect((marker.parent / "generations.sqlite").as_uri() + "?mode=ro", uri=True) as db:
                    available = db.execute("select count(*) from results where key like 'scaffolding%' or key like 'pedagogy%'").fetchone()[0]
                if 2 * available <= count_outputs(cmd, marker):
                    continue
            if cmd[0] == "eduardo" and "post" in cmd and not Path(cmd[-1]).exists():
                continue
            if (
                cmd[0] == "eduardo"
                and not (
                    P / "data/eduardoRL-transfer-dataset/valid494.parquet"
                ).exists()
            ):
                continue
            script = "rm.sbatch" if cmd[0] == "rm" else "wave.sbatch"
            dispatch = cmd[1:] if cmd[0] == "rm" else cmd
            if cmd[:2] in (["controls","lt"],["rollout","vceg"],["rollout","ignore-response"]):
                from wave5_gate import release
                candidate = release("lt" if cmd[0]=="controls" else "eduardo",receipt)
                if candidate:
                    dispatch = ["--release",candidate,*dispatch]
            if w6_hold and (cmd[0]=="controls" or cmd[:2] in (["rollout","vceg"],["rollout","ignore-response"])):
                from wave6_gate import approved
                fingerprint=approved(cmd[1] if cmd[0]=="controls" else "eduardo",receipt)
                if not fingerprint: continue
                dispatch=["--release",fingerprint,*cmd]
            before = count_outputs(cmd, marker)
            # Do not let backfill shorten a production checkpoint allocation.
            allocation = SLICE_FLAGS if script == "wave.sbatch" else ()
            launcher = P / "src/h100_benchmarks" / script
            argv = [*allocation, "-J", name, str(launcher), *dispatch]
            return submit(args, key, launcher, argv, before=before, marker=marker, previous=latest.get(key))
    return False


def watch(args):
    epoch = time.time()
    start = time.monotonic()
    duration = 60 * max(args.watch_minutes, args.saturation_deadline_minutes)
    args.deadline = start + duration if duration else float("inf")
    if os.getenv("WAVE_WATCH_END_EPOCH"):
        args.deadline = min(args.deadline, start + float(os. environ["WAVE_WATCH_END_EPOCH"]) - epoch)
    until = min(args.deadline, start + args.watch_minutes * 60)
    print("coordinator", os.getpid(), "start_epoch", epoch, "end_epoch", epoch + (until - start),
          "phase1", args.phase1, flush=True)
    while time.monotonic() < args.deadline:
        try:
            submitted = poll(args)
        except (UnknownState, OSError, sqlite3.Error, subprocess.SubprocessError,
                ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            # Never use an earlier snapshot to override a failed read or an uncertain write.
            detail = str(exc) if isinstance(exc, UnknownState) else type(exc).__name__
            print("UNKNOWN, dispatch blocked until next poll:", detail, flush=True)
            submitted = False
        now = time.monotonic()
        if not duration or now >= args.deadline or (
            now >= until and (P/"outputs/wave3-three-running.json").exists()
        ):
            return
        if not submitted:
            time.sleep(min(12, args.deadline - now))


def coordinate(args):
    # Keep a single inode. Never unlink or truncate a competing owner's lock.
    with (P/"logs/dispatch.lock").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("dispatch.lock already held, exiting", flush=True)
            return
        lock.seek(0)
        prior = lock.read().strip()
        if prior:
            if not prior.isdigit() or not 0 < int(prior) < 2**31:
                print("invalid dispatch.lock owner, exiting", flush=True)
                return
            try:
                os.kill(int(prior), 0)
            except ProcessLookupError:
                print("reclaiming dead dispatch.lock owner", prior, flush=True)
            except PermissionError:
                return
            else:
                print("live dispatch.lock owner", prior, "exiting", flush=True)
                return
        lock.truncate(0)
        lock.write(f"{os.getpid()}\n")
        lock.flush()
        try:
            watch(args)
        finally:
            lock.truncate(0)
            lock.flush()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch-minutes", type=int, default=0)
    parser.add_argument("--saturation-deadline-minutes", type=int, default=0)
    parser.add_argument("--phase1", action="store_true",
                        help="Require logs/phase1-hold.json. Respect a full pause or allow only Eduardo post and LT baselines.")
    args = parser.parse_args()
    if os.uname().nodename != "<CLUSTER_HOST>":
        parser.error("dispatch is restricted to <CLUSTER_HOST>")
    if args.watch_minutes < 0 or args.saturation_deadline_minutes < 0:
        parser.error("negative watch interval")
    coordinate(args)


if __name__ == "__main__":
    main()
