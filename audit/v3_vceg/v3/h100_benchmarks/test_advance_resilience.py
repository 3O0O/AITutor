"""Exercise the actual polling, lock and submission boundary without contacting Slurm."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import advance as a
import lt_comparators


def complete(job):
    return f"{job}|COMPLETED|0:0\n{job}.batch|COMPLETED|0:0\n"


def queued(job, name):
    return f"{job}|{name}|PENDING|gres/gpu:nvidia_h100_80gb_hbm3:1|1\n"


def write(path, content=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


@pytest.fixture
def cluster(tmp_path, monkeypatch):
    monkeypatch.setattr(a, "P", tmp_path)
    monkeypatch.delenv("WAVE_WATCH_END_EPOCH", raising=False)
    logs = tmp_path/"logs"
    hold = write(logs/"phase1-hold.json", json.dumps(dict(hold="controls mtb "+a.Q, release=a.MTB_RELEASE)))
    sealed = write(tmp_path/"outputs/eduardo/rollouts"/a.Q/"Eduardo-4b/sealed.jsonl", "fixture")
    monkeypatch.setattr(a, "EDU_PHASE", hashlib.sha256(sealed.read_bytes()).hexdigest())
    lt_dir = tmp_path/"outputs/lt-comparators"/a.Q/a.LT_PHASE
    monkeypatch.setattr(lt_comparators, "output_root", lambda project, model: lt_dir)
    edu_dir = tmp_path/"outputs/eduardo"/a.Q/a.EDU_PHASE
    history = [
        dict(id="114380", key="eduardo post --trajectories "+str(sealed), before=6912, time=1, wave=3),
        dict(id="114382", key="lt-baselines "+a.Q, before=700, time=2, wave=3),
        dict(id="114383", key="controls mtb "+a.Q, before=919, time=3, wave=3),
    ]
    write(logs/"submissions.jsonl", "".join(json.dumps(event)+"\n" for event in history))
    for folder, table, rows in ((edu_dir, "attempts", 6944), (lt_dir, "receipts", 701)):
        folder.mkdir(parents=True)
        with sqlite3.connect(folder/(table+".sqlite")) as db:
            db.execute(f"create table {table}(id integer primary key)")
            db.executemany(f"insert into {table} values(?)", ((row,) for row in range(rows)))
        db.close()
    for arm in ("B0", "strong"):
        write(tmp_path/"outputs/lt"/a.Q/arm/"complete.json")
    write(tmp_path/"data/eduardoRL-transfer-dataset/valid494.parquet")
    (tmp_path/"models"/a.Q).mkdir(parents=True)
    for name in ("wave.sbatch", "eduardo.py", "eduardo_score.py", "lt_comparators.py", "score.py"):
        write(tmp_path/"src/h100_benchmarks"/name)
    monkeypatch.setattr(a, "inspect_model", lambda path: {"complete": True})
    c = SimpleNamespace(
        calls=[], submissions=[], delays=[], now=0, logs=logs, hold=hold, sealed=sealed, lt=lt_dir, edu=edu_dir,
        args=SimpleNamespace(watch_minutes=0, saturation_deadline_minutes=0, phase1=True),
        active="", accounting=complete, ack=lambda: f"{114390+len(c.submissions)}\n",
    )

    def sleep(seconds):
        c.delays.append(seconds)
        c.now += seconds

    def scheduler(args, **kwargs):
        c.calls.append(args)
        assert kwargs["timeout"] > 0
        if args[0] == "squeue":
            return c.active() if callable(c.active) else c.active
        if args[0] == "sacct":
            return c.accounting(args[2])
        assert args[:2] == ["sbatch", "--parsable"]
        intent = json.loads((logs/"dispatch-intent.json").read_bytes())
        assert "--comment="+intent["uuid"] in args and "id" not in intent
        c.submissions.append(args)
        return c.ack()

    monkeypatch.setattr(a.time, "sleep", sleep)
    monkeypatch.setattr(a.time, "monotonic", lambda: c.now)
    monkeypatch.setattr(a.subprocess, "check_output", scheduler)
    return c


def test_transient_socket_recovery_and_occupied_lanes(cluster):
    c = cluster
    c.active = Mock(side_effect=[
        subprocess.CalledProcessError(1, "squeue", stderr="slurm_load_jobs error: Socket timed out"),
        subprocess.TimeoutExpired("squeue", 30),
        queued("114380", "edurl-wave1")+queued("114382", "lt-h100-wave1"),
    ])
    a.coordinate(c.args)
    assert c.delays == [2, 4] and not c.submissions
    c.active = queued("114380", "edurl-wave1")
    c.accounting = Mock(side_effect=[subprocess.TimeoutExpired("sacct", 30), complete("114382")])
    a.coordinate(c.args)
    assert c.delays == [2, 4, 2]
    assert len(c.submissions) == 1 and c.submissions[0][-2:] == ["lt-baselines", a.Q]


@pytest.mark.parametrize("tool", ["squeue", "sacct"])
@pytest.mark.parametrize("failure", ["timeout", "socket", "malformed"])
def test_unknown_survives_multiple_polls_without_submission(cluster, capsys, tool, failure):
    c = cluster
    c.args.watch_minutes = 1

    def unavailable(*args):
        if failure == "timeout":
            raise subprocess.TimeoutExpired(tool, 30)
        if failure == "socket":
            raise subprocess.CalledProcessError(1, tool, stderr="Socket timed out")
        return "truncated|line\n"

    if tool == "squeue":
        c.active = unavailable
    else:
        # The first predecessor is ready. Failure of the second must veto this entire cycle.
        c.accounting = lambda job: complete(job) if job == "114382" else unavailable()
    a.coordinate(c.args)
    assert c.delays[:8] == [2, 4, 8, 12]*2
    assert capsys.readouterr().out.count("UNKNOWN") >= 2
    assert not c.submissions and len(a.load_journal()) == 3


@pytest.mark.parametrize("malformed", [
    "114382|COMPLETED|0:0\n", "", complete("1234"),
    "114382|COMPLETED|x\n114382.batch|COMPLETED|0:0\n",
    complete("114382")+complete("114382"),
])
def test_missing_or_inconsistent_accounting_is_never_empty_success(cluster, malformed, capsys):
    cluster.accounting = lambda job: malformed
    a.coordinate(cluster.args)
    assert cluster.delays == [2, 4, 8] and not cluster.submissions
    assert "UNKNOWN" in capsys.readouterr().out


def test_persistent_hold_allows_both_successors_only(cluster):
    c = cluster
    c.args.phase1 = False  # The on-disk hold also protects a plain restart.
    write(c.logs/"wave3-diagnostic-request.json", '{"sha256":"unused"}')
    a.coordinate(c.args)
    c.active = queued("114391", "lt-h100-wave1")
    a.coordinate(c.args)
    c.active += queued("114392", "edurl-wave1")
    a.coordinate(c.args)
    assert [cmd[-2:] for cmd in c.submissions] == [
        ["lt-baselines", a.Q], ["--trajectories", str(c.sealed)]
    ]
    assert ["eduardo", "post"] == c.submissions[1][-4:-2]
    assert all(cmd[3:5] == ["--time=00:55:00", "--time-min=00:55:00"] for cmd in c.submissions)
    assert all("114383" not in cmd and "controls" not in cmd for cmd in c.calls)
    rows = a.load_journal()[-2:]
    assert [row["before"] for row in rows] == [701, 6944]
    assert len({row["uuid"] for row in rows}) == 2
    assert all(len(row["run_sha256"]) == 64 for row in rows)
    assert not (c.logs/"dispatch-intent.json").exists()


@pytest.mark.parametrize("remaining,expected", [(3300, 3000), (3270, 2970), (3600, 3000), (300, None)])
def test_production_slice_budget(remaining, expected):
    script = Path(a.__file__).with_name("wave.sbatch").read_bytes()
    assert hashlib.sha256(script).hexdigest() == a.WAVE_55_SHA256
    assert b"#SBATCH --time=00:55:00\n" in script
    budget = script.decode().split("\nreserve=", 1)[1].split('\necho "slice=', 1)[0]
    proc = subprocess.run(["bash", "-ec",
                           f'now=1000\nend={1000+remaining}\nreserve={budget}\necho "$WAVE_DEADLINE"'],
                          capture_output=True, text=True)
    if expected is None:
        assert proc.returncode != 0
    else:
        assert proc.returncode == 0 and int(proc.stdout) == 1000 + expected


@pytest.mark.parametrize("name,cmd,old_flags", [
    ("lt-h100-wave1", ["lt-baselines", a.Q], ["--time-min=00:12:00"]),
    ("edurl-wave1", ["eduardo", "post", "--trajectories", "sealed.jsonl"],
     ["--time=00:15:00", "--time-min=00:15:00"]),
    ("mtb-vceg-wave1", ["mtb", a.Q, "direct", "--batch", "16"], ["--time-min=00:04:00"]),
])
def test_only_budget_change_can_migrate_existing_run(cluster, name, cmd, old_flags):
    tail = ["-J", name, str(a.P/"src/h100_benchmarks/wave.sbatch"), *cmd]
    run = dict(key=" ".join(cmd), command=[*a.SLICE_FLAGS, *tail], launcher_sha256=a.WAVE_55_SHA256,
               checkpoint="complete.json", source_sha256={"runner.py": "original"})
    old = dict(run, command=old_flags + tail, launcher_sha256=a.PRIOR_WAVE_SHA256)
    previous = {"run": old}
    assert a.slice_upgrade(previous, run)
    assert not a.slice_upgrade({"run": dict(old, launcher_sha256="different")}, run)
    assert not a.slice_upgrade({"run": dict(old, command=["--time=00:01:00", *tail])}, run)
    for change in (dict(key="another"), dict(command=run["command"] + ["--limit", "1"]),
                   dict(launcher_sha256="different"), dict(checkpoint="other"),
                   dict(source_sha256={"runner.py": "different"})):
        assert not a.slice_upgrade(previous, dict(run, **change))
    assert not a.slice_upgrade({"run": run}, old)


def test_phase1_rejects_missing_hold_and_input_drift(cluster):
    c = cluster
    original = c.hold.read_text()
    c.hold.unlink()
    a.coordinate(c.args)
    c.hold.write_text("{}")
    a.coordinate(c.args)
    c.hold.write_text(original)
    write(c.lt/"complete.json")
    c.sealed.write_text("changed")
    a.coordinate(c.args)
    assert not c.submissions


def test_lock_contention_live_pid_and_stale_owner(cluster, monkeypatch):
    c = cluster
    lock = write(c.logs/"dispatch.lock", str(os.getpid())+"\n")
    initial = lock.stat()
    with lock.open("a") as other:
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        a.coordinate(c.args)
    a.coordinate(c.args)  # live PID, even if flock has been released
    assert (lock.stat().st_ino, lock.stat().st_mtime_ns) == (initial.st_ino, initial.st_mtime_ns)
    assert lock.read_text() == str(os.getpid())+"\n" and not c.calls
    lock.write_text("12345678\n")
    monkeypatch.setattr(a.os, "kill", Mock(side_effect=ProcessLookupError()))
    a.coordinate(c.args)
    assert lock.stat().st_ino == initial.st_ino and lock.read_text() == ""
    assert len(c.submissions) == 1


@pytest.mark.parametrize("failure", ["timeout", "malformed"])
def test_ambiguous_sbatch_persists_and_recovers_by_uuid_once(cluster, failure):
    c = cluster
    c.ack = (Mock(side_effect=subprocess.TimeoutExpired("sbatch", 60))
             if failure == "timeout" else lambda: "unexpected output")
    a.coordinate(c.args)
    pending = c.logs/"dispatch-intent.json"
    intent = json.loads(pending.read_bytes())
    assert len(a.load_journal()) == 3 and len(c.submissions) == 1
    c.accounting = lambda user: ""
    a.coordinate(c.args)  # accounting lag
    assert pending.exists() and len(c.submissions) == 1
    c.accounting = lambda user: "114401|"+intent["uuid"]+"\n"
    a.coordinate(c.args)
    assert a.load_journal()[-1] == dict(intent, id="114401")
    assert not pending.exists()
    a.persist(pending, dict(intent, id="114401"))  # crash after journal fsync, before unlink
    a.coordinate(c.args)
    assert len(a.load_journal()) == 4 and len(c.submissions) == 1


def test_timeout_requires_checkpoint_growth_and_completed_marker_stops_lane(cluster):
    c = cluster
    write(c.edu/"complete.json")
    c.accounting = lambda job: f"{job}|TIMEOUT|0:0\n{job}.batch|CANCELLED|0:15\n"
    with sqlite3.connect(c.lt/"receipts.sqlite") as db:
        db.execute("delete from receipts where id=700")
    db.close()
    a.coordinate(c.args)
    assert not c.submissions
    with sqlite3.connect(c.lt/"receipts.sqlite") as db:
        db.execute("insert into receipts values(700)")
    db.close()
    a.coordinate(c.args)
    assert len(c.submissions) == 1 and "lt-baselines" in c.submissions[0]


def test_expired_watch_and_deadline_crossed_in_query(cluster, monkeypatch):
    c = cluster
    c.args.watch_minutes = 1440
    monkeypatch.setenv("WAVE_WATCH_END_EPOCH", "1")
    a.coordinate(c.args)
    assert not c.calls
    monkeypatch.delenv("WAVE_WATCH_END_EPOCH")

    def delayed():
        c.now = 86401
        return ""

    c.active = delayed
    a.coordinate(c.args)
    assert c.calls and not c.submissions


def test_read_retry_never_accepts_side_effects(cluster):
    with pytest.raises(ValueError):
        a.query("sbatch", parse=str)
    assert not cluster.calls


@pytest.mark.parametrize("line", [
    "\n", "114380|edurl-wave1|UNKNOWN|N/A|1\n", "114382|lt-h100-wave1|PENDING|bad|1\n",
    "114380|edurl-wave1|RUNNING|N/A|0\n", queued("114380", "edurl-wave1")*2,
])
def test_invalid_queue_never_permits_dispatch(cluster, line):
    cluster.active = line
    a.coordinate(cluster.args)
    assert cluster.delays == [2, 4, 8] and not cluster.submissions


def test_run_identity_pinned_across_successive_slices(cluster):
    c = cluster
    write(c.edu/"complete.json")
    a.coordinate(c.args)
    assert len(c.submissions) == 1
    with sqlite3.connect(c.lt/"receipts.sqlite") as db:
        db.execute("insert into receipts values(701)")
    db.close()
    write(a.P/"src/h100_benchmarks/score.py", "unexpected change")
    a.coordinate(c.args)
    assert len(c.submissions) == 1


def test_stderr_and_batch_lag_cannot_allow_a_submission(cluster):
    def wrapper(cmd, **kwargs):
        assert cmd[0] == "squeue" and kwargs["stderr"] == subprocess.STDOUT
        return "slurm_load_jobs error: Socket timed out on send/recv operation\n"

    previous = a.subprocess.check_output
    a.subprocess.check_output = wrapper
    try:
        a.coordinate(cluster.args)
    finally:
        a.subprocess.check_output = previous
    assert cluster.delays == [2, 4, 8]
    cluster.accounting = lambda j: f"{j}|COMPLETED|0:0\n{j}.batch|RUNNING|0:0\n"
    a.coordinate(cluster.args)
    assert cluster.delays == [2, 4, 8]*2 and not cluster.submissions


def test_mutated_submission_identity_stops_both_lanes(cluster, capsys):
    a.coordinate(cluster.args)
    events = a.load_journal()
    events[-1]["run"]["checkpoint"] = "other"
    write(cluster.logs/"submissions.jsonl", "".join(json.dumps(r)+"\n" for r in events))
    a.coordinate(cluster.args)
    assert len(cluster.submissions) == 1
    assert "UNKNOWN" in capsys.readouterr().out


@pytest.mark.parametrize("required", [True, False])
def test_wave18_hold_blocks_legacy_dispatch_even_with_free_slots(cluster, required, capsys):
    c = cluster
    c.args.phase1 = required
    c.args.watch_minutes = 1
    c.hold.write_text(json.dumps(dict(hold=a.ALL_HELD, release=a.MTB_RELEASE)))
    write(c.logs/"wave3-diagnostic-request.json", '{"sha256":"unused"}')
    a.coordinate(c.args)
    assert c.now == 60 and len(c.calls) > 1
    assert all(call[0] == "squeue" for call in c.calls)
    assert not c.submissions and not (c.logs/"dispatch-intent.json").exists()
    assert "phase1 hold all legacy dispatch" in capsys.readouterr().out


def test_wave18_hold_change_during_poll_blocks_sbatch(cluster):
    c = cluster

    def change_policy():
        c.hold.write_text(json.dumps(dict(hold=a.ALL_HELD, release=a.MTB_RELEASE)))
        return ""

    c.active = change_policy
    a.coordinate(c.args)
    assert not c.submissions and not (c.logs/"dispatch-intent.json").exists()
