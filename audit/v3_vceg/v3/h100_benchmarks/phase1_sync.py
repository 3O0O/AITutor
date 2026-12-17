"""Pull only Phase I checkpoint files. Publish only a verified, stable snapshot."""
from contextlib import closing
import datetime
import hashlib
import json
import os
from pathlib import Path
import shlex
import sqlite3
import subprocess
import tarfile
import tempfile
import shutil

H = Path(__file__).resolve().parent
R = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
HELPER = "<REPO_ROOT>/scripts/local_connection_adapter.sh"
E = H / "phase1_evidence"
Q = "Qwen2.5-7B-Instruct"
ED = Path("outputs/eduardo") / Q
TR = ED / "f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1"
POST = ED / "d34ba3f1c2a14b51e6564e967b6acb4abef8c24c74be201d3f6ede72896ed65b"
ROLLOUT = Path("outputs/eduardo/rollouts") / Q / "Eduardo-4b"
LT = Path("outputs/lt-comparators") / Q / "530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35-6a4627575d93"
ARMS = ("CLEAR-Mem", "PLCD", "RegulaTutor", "r", "u")
AUDIT = Path("outputs/mtb") / Q / "prefix_audit_919"


def remote(*cmd, target=subprocess.PIPE):
    subprocess.run([HELPER, "ensure", "slurm"], check=True)
    return subprocess.run([HELPER, "exec", "slurm", "--", "bash", "-c",
                           "cd " + str(R) + " && " + shlex.join([str(a) for a in cmd])],
                          stdout=target, check=True).stdout


def hashes(paths):
    result = {}
    for line in remote("sha256sum", *paths).decode().splitlines():
        digest, name = line.split()
        result[Path(name)] = digest
    if set(result) != set(paths):
        raise ValueError("incomplete remote digest list")
    return result


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(paths, stage):
    expected = hashes(paths)
    with tempfile.TemporaryFile(dir=stage) as blob:
        remote("tar", "-czf", "-", "--", *paths, target=blob)
        blob.seek(0)
        with tarfile.open(fileobj=blob, mode="r:gz") as bundle:
            if [Path(m.name) for m in bundle] != paths:
                raise ValueError("unexpected checkpoint list")
            for m in bundle:
                if not m.isfile():
                    raise ValueError(m.name)
                out = stage / m.name
                out.parent.mkdir(parents=True, exist_ok=True)
                with bundle.extractfile(m) as data, out.open("xb") as f:
                    shutil.copyfileobj(data, f)
    actual = {p: sha(stage / p) for p in paths}
    if expected != actual or expected != hashes(paths):
        raise ValueError("source changed or transfer incomplete")
    return expected


def sql(path, query):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        if db.execute("pragma integrity_check").fetchall() != [("ok",)]:
            raise ValueError(path)
        return db.execute(query).fetchall()


def check(stage):
    load = lambda p: json.loads((stage / p).read_bytes())
    tutor = load(TR / "cell-rates.json")
    cold = load(ED / "cold/cell-rates.json")
    post = load(POST / "cell-rates.json")
    if len(tutor) != 988 or tutor.keys() != cold.keys() or not post.keys() <= cold.keys():
        raise ValueError("Eduardo rollout alignment")
    attempts = sql(stage / POST / "attempts.sqlite", "select idx,kind,draw from attempts")
    cells = {f"{idx}/{kind}" for idx, kind, draw in attempts}
    indices = {i for i, _, _ in attempts}
    if (cells != post.keys() or len(indices)*2 != len(cells)
            or len(attempts) != len(indices)*32
            or set(attempts) != {(i,k,d) for i in indices for k in ("same","transfer") for d in range(16)}):
        raise ValueError("incomplete Eduardo post draw grid")
    grades = sql(stage / POST / "grade-cache.sqlite", "select count(*) from grades")[0][0]
    traj = sql(stage / ROLLOUT / "trajectories.sqlite", "select count(*) from trajectories")[0][0]
    if traj != 494 or grades != len(post):
        raise ValueError("inconsistent trajectories or grades")
    lt = sql(stage / LT / "receipts.sqlite", "select key,data from receipts")
    if (len(set(k for k, _ in lt)) != len(lt) or
            any(json.loads(row)["texts"].keys() != set(ARMS) for _, row in lt)
            or any(load(LT / a / "objective-metrics.json")["gold"]["committed"] != len(lt) for a in ARMS)):
        raise ValueError("incomplete LongTutor bundles")
    return dict(tutor_cells=len(tutor), cold_cells=len(cold), eduardo_cells=len(post),
                eduardo_indices=len(indices), eduardo_attempts=len(attempts), grade_keys=grades,
                eduardo_trajectories=traj, lt_bundles=len(lt), lt_texts=5 * len(lt))


def main():
    os.umask(0o077)
    paths = [TR / "cell-rates.json", TR / "objective-metrics.json", ED / "cold/cell-rates.json",
             POST / "attempts.sqlite", POST / "cell-rates.json", POST / "grade-cache.sqlite",
             POST / "objective-metrics.json", ROLLOUT / "trajectories.sqlite", LT / "receipts.sqlite"]
    paths += [LT / a / "objective-metrics.json" for a in ARMS]
    paths += [AUDIT / "preflight.json", AUDIT / "inputs.sha256"]
    # No mutable WAL or rollback journals may be omitted from a byte snapshot.
    command = "for f in " + shlex.join([str(p) for p in paths if p.suffix == ".sqlite"]) + '; do test ! -e "$f-wal" && test ! -e "$f-journal" || exit 1; done'
    remote("bash", "-c", command)
    with tempfile.TemporaryDirectory(dir=E) as tmp:
        stage = Path(tmp)
        expected = fetch(paths, stage)
        remote("bash", "-c", command)
        counts = check(stage)
        result = []
        for p in paths:
            dest = H / p
            if dest.resolve() != dest:
                raise ValueError("refuse symlink")
            dest.parent.mkdir(parents=True, exist_ok=True)
            prev = sha(dest) if dest.exists() else None
            old_keys = len(json.loads(dest.read_bytes())) if prev and p.name == "cell-rates.json" else None
            if prev != expected[p]:
                os.replace(stage / p, dest)
            if sha(dest) != expected[p]:
                raise ValueError("local publish failed")
            result.append(dict(local=str(dest), remote=str(R / p), before_sha256=prev,
                               before_keys=old_keys, local_sha256=sha(dest), remote_sha256=expected[p]))
        snapshot = dict(at=datetime.datetime.now().astimezone().isoformat(), counts=counts, files=result)
        path = E / "sync.json"
        if path.exists() and not (E / "sync-initial.json").exists():
            shutil.copyfile(path, E / "sync-initial.json")
        path.write_text(json.dumps(snapshot, indent=2) + "\n")
        print(counts)


if __name__ == "__main__":
    main()
