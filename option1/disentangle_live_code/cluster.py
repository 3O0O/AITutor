"""Mac client. Only pinned summaries and Slurm receipts leave CLUSTER."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tarfile
import io

import preflight
from protocol import ROOT, RUN, HERE, digest, read, require, save, wire

DEST = preflight.LOCAL
SSH = ["ssh", "-S", str(Path.home()/".ssh/<SSH_SOCKET>"), "-o", "BatchMode=yes",
       "-o", "ControlMaster=no", "-o", "ForwardAgent=no", "-o", "ProxyCommand=false",
       "-o", "StrictHostKeyChecking=yes", "<CLUSTER_USER>@<CLUSTER_HOST>"]


def remote(command):
    return subprocess.check_output(SSH + [f"cd {ROOT} && {command}"])


def fetch(names, area="summary"):
    """No recursive downloads. Never extract tar paths, links or unexpected members."""
    require(area in ("summary", "submission") and all(re.fullmatch(r"[A-Za-z0-9_.-]+", x) for x in names),
            "unexpected artifact name")
    args = " ".join(map(shlex.quote, names))
    payload = remote(f"cd {RUN}/{area} && tar -cf - -- {args}")
    result = {}
    with tarfile.open(fileobj=io.BytesIO(payload)) as bundle:
        for m in bundle:
            require(m.isfile() and m.name in names and m.size < 4*2**20, "unexpected transfer")
            result[m.name] = bundle.extractfile(m).read()
    require(set(names) == set(result), "incomplete transfer")
    return result


def store(artifacts):
    for name, blob in artifacts.items():
        path = DEST / name
        require(path.parent == DEST and not path.is_symlink(), "unsafe local path")
        path.write_bytes(blob)


def matched(a, b):
    require(a["passed"] and b["passed"] and not a["remote"] and b["remote"] and
            a["sources"] == b["sources"] == preflight.sources() and
            a["manifests"] == b["manifests"] == preflight.hashes(DEST) and
            set(a["names"]) < set(b["names"]) and
            all(x[k] == 0 for x in (a, b) for k in ("skips", "failures", "errors")),
            "different deployment, data or tests")


def verify_seal():
    files = fetch(["deployment.json", "preflight.json", "remote_tests.log", *preflight.MANIFESTS])
    matched(read(DEST / "local_preflight.json"), json.loads(files["preflight.json"]))
    for name in preflight.MANIFESTS:
        require(files[name] == (DEST / name).read_bytes(), "manifest mismatch " + name)
    frozen = remote(f"sha256sum --quiet -c {RUN}/frozen.sha256 && cat {RUN}/frozen.sha256")
    frozen_files = {line.split("  ", 1)[1]: line[:64] for line in frozen.decode().splitlines()}
    for name, sha in preflight.sources().items():
        require(frozen_files["option1-code/disentangle_live/" + name] == sha, "code mismatch " + name)
    for name, sha in read(DEST/"inheritance.json")["files"].items():
        require(frozen_files[str(RUN.relative_to(ROOT)/name)] == sha, "unsealed inheritance " + name)
    for name, blob in files.items():
        require(frozen_files[str(RUN.relative_to(ROOT) / "summary" / name)] == digest(blob),
                "summary seal " + name)
    remote_sha = remote(f"sha256sum {RUN}/frozen.sha256").decode().split()[0]
    require(remote_sha == digest(frozen), "remote seal mismatch")
    deploy = json.loads(files["deployment.json"])
    require(not any(deploy["clean"].values()) and deploy["code_sha256"] == digest(preflight.sources()),
            "unclean deployment")
    store(dict(files, **{"frozen.sha256": frozen}))
    result = dict(frozen_sha256=remote_sha, remote=deploy["manifests"], local=preflight.hashes(DEST),
                  code_sha256=deploy["code_sha256"], files=deploy["files"], clean=deploy["clean"],
                  frozen_files=len(frozen_files))
    save(DEST / "verified_deployment.json", result)
    print(wire(result))


def gpu_count(tres):
    """Count aggregate or typed GPUs once, ignoring CPU, billing and memory TRES."""
    total, typed = 0, 0
    for token in tres.split(","):
        token = token.strip()
        if not re.match(r"^(?:gres/)?gpu(?:[:=]|$)", token):
            continue
        match = re.fullmatch(r"(?:gres/)?gpu(?::([\w.-]+))?[:=](\d+)", token)
        require(match, "unrecognized GPU resource " + token)
        n = int(match[2])
        if match[1]:
            typed += n
        else:
            total += n
    return max(total, typed)


def queue_psv(snapshot):
    """Keep only the queue fields needed to audit the decision, with untruncated paths."""
    # Slurm 24.05 emits this one informational warning even on a successful empty query.
    empty = snapshot["jobs"] == [] and snapshot["warnings"] == [
        {"description":"Zero jobs to dump", "source":""}]
    require(not snapshot["errors"] and (not snapshot["warnings"] or empty),
            "incomplete squeue snapshot")
    lines = []
    for j in snapshot["jobs"]:
        require(not j.get("array_task_string"), "unexpanded Slurm array")
        fields = [str(j["job_id"]), j["name"], ",".join(j["job_state"]), j["partition"],
                  j["qos"], j["current_working_directory"], str(j["node_count"]["number"]),
                  j["tres_req_str"], j["tres_alloc_str"], j["tres_per_node"]]
        require(all(isinstance(x, str) and not re.search(r"[|\r\n]", x) for x in fields),
                "ambiguous queue field")
        lines.append("|".join(fields) + "\n")
    return "".join(lines).encode()


def queue_snapshot():
    cmd = ["squeue", "-h", "-r", "-u", "<CLUSTER_USER>"]
    before = queue_psv(json.loads(subprocess.check_output(cmd+["--json"])))
    ids = subprocess.check_output(cmd+["-o", "%i"]).decode().split()
    require(sorted(ids)==sorted(line.split("|")[0] for line in before.decode().splitlines()),
            "queue changed or incomplete")
    return before


def check_prequeue(raw):
    """Identical checks before sbatch and when replaying before.psv on the Mac."""
    jobs = []
    normal = gpus = 0
    for line in raw.decode().splitlines():
        job, name, state, partition, qos, cwd, nodes, req, alloc, gres = line.split("|")
        require(job.isdigit() and name and qos and state and os.path.isabs(cwd), "missing queue identity")
        work = Path(os.path.normpath(cwd))
        require(not name.startswith("opt1-") and all(p != ROOT and ROOT not in p.parents
                for p in (work, work.resolve())), "conflicting project job " + job)
        entry = dict(job=job, name=name, state=state, partition=partition, qos=qos, workdir=cwd)
        if qos == "gpu_queue":
            per_node = gpu_count(gres)
            require(not per_node or int(nodes) > 0, "unknown GPU node count")
            count = max(gpu_count(req), gpu_count(alloc), per_node * int(nodes))
            require(count > 0, "unknown GPU count for " + job)
            normal += 1
            gpus += count
            entry["gpus"] = count
        jobs.append(entry)
    require(normal <= 2 and gpus <= 3, f"insufficient gpu_queue capacity ({normal} jobs, {gpus} GPUs)")
    return dict(prequeue_other_jobs=jobs, prequeue_gpu_normal_jobs=normal, prequeue_gpu_normal_gpus=gpus)


def receipts():
    files = fetch(["time.txt", "before.psv", "sbatch.txt", "job.control", "queue.psv",
                   "start.psv", "pins.sha256"], area="submission")
    job = remote(f"cat {RUN}/job.id")
    store(dict(files, **{"job.id": job}))
    j = job.decode().strip()
    before = check_prequeue(files["before.psv"])
    require(j.isdigit() and files["sbatch.txt"].decode().strip().split(";")[0] == j,
            "submission mismatch")
    require(files["pins.sha256"].decode().split()[0] == digest((DEST / "frozen.sha256").read_bytes()), "job seal")
    queue = files["queue.psv"].decode().strip().split("|")
    start = files["start.psv"].decode().strip().split("|")
    control = files["job.control"].decode()
    require(queue[:2] == [j, "opt1-disentangle-live"] and queue[3:7] == ["gpu", "gpu_queue", "10:30:00", "1"]
            and "nvidia_h100_80gb_hbm3:1" in control and f"JobId={j} " in control
            and all(s in control for s in ("Requeue=0", "NumCPUs=4", "MinMemoryNode=64G",
                                            "TimeLimit=10:30:00", "QOS=gpu_queue")), "resource mismatch")
    ctl_start = re.search(r"\bStartTime=(\S+)", control)
    estimates = [queue[9], start[4] if len(start)>=6 else None, ctl_start[1] if ctl_start else None]
    when = next((x for x in estimates if x and x not in ("N/A", "Unknown", "(null)")), "N/A")
    receipt = dict(job=j, name=queue[1], state=queue[2], partition=queue[3], qos=queue[4],
                   time=queue[5], nodes=queue[6], gres=queue[7], node=queue[8], reason=queue[10],
                   submitted=files["time.txt"].decode().strip(), **before,
                   start=when, prior_job="115647", requested_h100_hours=10.5, CA=0,
                   guides_14b_sha256=read(DEST/"guide.json")["cache_sha256"],
                   scheduled_node=start[5] if len(start)>=6 else None, timezone="Asia/Shanghai",
                   seal=digest((DEST / "frozen.sha256").read_bytes()))
    save(DEST / "submission.json", receipt)
    print(wire({k:receipt[k] for k in ("job","name","state","start","timezone","reason","seal",
                   "prequeue_gpu_normal_jobs","prequeue_gpu_normal_gpus")}))


def finalize():
    job = (DEST / "job.id").read_text().strip()
    require(job.isdigit(), "missing local submission")
    print(remote(f"bash option1-code/disentangle_live/finalize.sh {job}").decode())
    pins = fetch(["transfer.sha256"])
    wanted = {line.split("  summary/", 1)[1]: line[:64] for line in pins["transfer.sha256"].decode().splitlines()}
    allowed = set(preflight.MANIFESTS) | {"accounting.psv", "verified.json", "parity.json", "gpu.json",
              "mtb.json","lt.json","eduardo4b.json","tr_disentangle.json",
              "all_results.json","self_prep.json", "outcome.json", "preflight.json",
              "remote_tests.log", "deployment.json", "handoff.json", "guide.json", "stop.json", "cost.json"}
    require(set(wanted) <= allowed, "unexpected summary member")
    retrieved = fetch(list(wanted))
    require(all(digest(retrieved[k]) == v for k, v in wanted.items()), "transfer digest")
    store({**pins, **retrieved})
    if "verified.json" not in retrieved:
        print("INCOMPLETE", (DEST / "gpu.json").read_text() if "gpu.json" in retrieved else "See accounting.psv")
        raise SystemExit(1)
    result = read(DEST / "verified.json")
    require(result["job"] == job and result["passed"], "wrong job")
    final = read(DEST/"all_results.json")
    require(result["results_sha256"]==digest(final),"aggregate checksum")
    print("Verified",wire(result))
    print("TR contrasts",wire({k:{x:r[x] for x in ("margin_pp","bootstrap","group_bootstrap")}
          for k,r in final["panels"]["tr_disentangle"]["contrasts"].items() if "margin_pp" in r}))
    print("Decision",final["decision"])
    print("Summary directory", DEST)


if __name__ == "__main__":
    os.umask(0o077)
    require(sys.dont_write_bytecode and __debug__ and HERE.name == "disentangle_live_code", "use local python3 -B")
    action, = sys.argv[1:]
    if action == "manifests":
        store(fetch(preflight.MANIFESTS))
    elif action == "seal":
        verify_seal()
    elif action == "submit":
        require(not (DEST / "job.id").exists(), "already submitted")
        matched(read(DEST / "local_preflight.json"), read(DEST / "preflight.json"))
        seal = read(DEST / "verified_deployment.json")["frozen_sha256"]
        require(seal == digest((DEST / "frozen.sha256").read_bytes()), "stale local seal")
        print(remote("bash option1-code/disentangle_live/submit.sh " + seal).decode())
        receipts()
    elif action == "receipts":
        receipts()
    elif action == "finalize":
        finalize()
    else:
        raise SystemExit("expected manifests, seal, submit, receipts or finalize")
