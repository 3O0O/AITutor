"""Slurm allocation clock and one-device supervisor. No model in the sampler."""
from collections import deque
import ctypes
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import uuid

RUN = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/option1-runs/disentangle_live")
LIMIT, WINDOW, FLOOR, SPARE = 10 * 3600 + 1800, 1800, 24576, 4096
CHECK_FROM, DECIDE_BY = 45 * 60, 54 * 60 + 30
# Stress forecast in seconds of *zero* utilization, not waits or extra work.
# Allow 90 s for the overlapping handoff (stage 0 E load + launch was ~25 s).
RISKS = {"handoff": 90, "tail": 75, "release": 15}


def origin():
    """Use Slurm's clock even if verification before this script was slow."""
    start = int(os. environ.get("SLURM_JOB_START_TIME", "0"))
    if not start:
        start = int(os. environ.get("SLURM_JOB_END_TIME", "0")) - LIMIT
    age = time.time() - start
    if not -1 <= age < CHECK_FROM:
        raise RuntimeError("missing Slurm clock or late telemetry start")
    return time.monotonic() - max(0, age)


def device():
    driver = ctypes.CDLL("libcuda.so.1")
    count, ordinal = ctypes.c_int(), ctypes.c_int()
    raw = (ctypes.c_ubyte * 16)()
    if (driver.cuInit(0) or driver.cuDeviceGetCount(ctypes.byref(count))
            or count.value != 1 or driver.cuDeviceGet(ctypes.byref(ordinal), 0)
            or driver.cuDeviceGetUuid_v2(ctypes.byref(raw), ordinal)):
        raise RuntimeError("expected one CUDA device with a driver UUID")
    return "GPU-" + str(uuid.UUID(bytes=bytes(raw)))


def sample(uid):
    raw = subprocess.check_output([
        "nvidia-smi", "-i", uid, "--query-gpu=uuid,name,memory.total,memory.used,utilization.gpu",
        "--format=csv,noheader,nounits"], text=True, timeout=2)
    seen, name, total, used, util = map(str.strip, raw.strip().split(","))
    total, used, util = map(int, (total, used, util))
    if (seen != uid or "H100" not in name or total < 80000
            or not 0 <= used <= total or not 0 <= util <= 100):
        raise RuntimeError("invalid H100 sample or UUID mismatch")
    return dict(uuid=seen, name=name, total=total, used=used, util=util)


def write(path, value):
    tmp = path.with_suffix(".writing")
    with tmp.open("w") as stream:
        print(json.dumps(value, allow_nan=False), file=stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


# Worker API. No nvidia-smi or NFS read per generated token.
_next_check = 0.0


def guard(forecast_s=0):
    global _next_check
    now = time.monotonic()
    elapsed = now - float(os. environ["LIVE_ORIGIN"])
    if not 0 <= elapsed or not 0 <= forecast_s < LIMIT - elapsed - 30:
        raise TimeoutError("allocation reserve")
    if now >= _next_check:
        if (RUN / "STOP").exists():
            raise InterruptedError("retained last complete checkpoint")
        _next_check = now + .25


def stage(name):
    guard()
    write(RUN / "stage.json", dict(name=name, since=time.monotonic()))


def residency(free, total, released_mib):
    """Conservative worker-side floor check before returning GPU memory."""
    if not 0 <= free <= total or not math.isfinite(released_mib) or released_mib < 0:
        raise ValueError("invalid memory measurement")
    projected = (total - free) / 2**20 - released_mib
    elapsed = time.monotonic() - float(os. environ["LIVE_ORIGIN"])
    if elapsed >= DECIDE_BY and projected < FLOOR:
        raise MemoryError(f"unsafe projected GPU residency: {projected:.1f} MiB")
    return projected


def before_free(released_mib):
    import torch
    guard()
    return residency(*torch.cuda.mem_get_info(0), released_mib)


def room(required_mib):
    """Check physical free memory for *additional* allocation, plus 4 GiB."""
    import torch
    guard()
    free, total = torch.cuda.mem_get_info(0)
    residency(free, total, 0)
    free_mib = free / 2**20
    if not 0 <= required_mib <= free_mib - SPARE:
        raise MemoryError(f"free {free_mib:.1f} MiB, require {required_mib} + {SPARE}")
    return free_mib


def remaining_risks(phase):
    if phase == "release":
        return {"release": RISKS["release"]}
    costs = RISKS.copy()
    if phase in ("load","parity"):
        costs["swap_to_E"] = 90
    if phase in ("S","TR_live","TR_draws","seal"):
        del costs["handoff"]
    return costs


def release_barrier(job):
    """Do not allow either model to leave until the sampler has closed its log."""
    stage("release")
    deadline = time.monotonic()+10
    while time.monotonic() < deadline:
        guard()
        if (RUN / "sampler_stopped.json").is_file():
            ack = json.loads((RUN / "sampler_stopped.json").read_bytes())
            if ack["job"] != job or ack["samples"] < 1:
                raise RuntimeError("wrong sampler receipt")
            return
        time.sleep(.02)
    raise TimeoutError("no sampler acknowledgement")


class Window:
    """Left-hold, time-weighted rolling average, including fractional edges."""
    def __init__(self):
        self.rows = deque()
        self.area = 0.0
        self.first = None

    def add(self, now, util):
        if self.rows:
            t, u = self.rows[-1]
            if not 0 < now - t <= 2.5:
                raise RuntimeError("telemetry gap")
            self.area += u * (now - t)
        else:
            self.first = now
        self.rows.append((now, util))
        edge = now - WINDOW
        while self.rows[0][0] < edge:
            t, u = self.rows.popleft()
            end = min(edge, self.rows[0][0])
            self.area -= u * (end - t)
            if end < self.rows[0][0]:
                self.rows.appendleft((end, u))
        if edge >= self.first:
            return self.area / WINDOW

    def forecast(self, outage):
        """Minimum rolling mean over all future windows in a stress scenario.

        Put all outstanding transition and tail costs inside a single window.
        For each mixed window use the actual remaining suffix of the observations,
        then charge as much zero-work time as fits in its future part. Discount
        future busy work by 3 pp and cap it below Stage 0's lower E mean (68%).
        After 1,800 s no observed suffix remains and the bound is stationary.
        """
        if self.first is None or self.rows[-1][0] - self.first < WINDOW:
            raise RuntimeError("no full telemetry window")
        active = max(0., min(62., self.area / WINDOW - 3.))
        remaining = low = self.area
        start, prior = self.rows[0]
        last = start
        for t, u in self.rows:
            # Piecewise linear forecast has corners only at sample times and
            # the end of the outage. Include that instant even between samples.
            if last < start + outage < t:
                low = min(low, remaining - prior * (start + outage - last))
            remaining -= prior * (t - last)
            low = min(low, remaining + active * max(0., t - start - outage))
            last, prior = t, u
        return low / WINDOW


class Unsafe(RuntimeError):
    """A preventive stop before violation, retaining all durable work."""


def enforce(row, release_age=0):
    if row["total"] - row["used"] < SPARE:
        raise MemoryError("observed peak headroom under 4 GiB")
    if row["elapsed"] >= LIMIT - 30:
        raise TimeoutError("10.5 h release reserve")
    if row["phase"] == "release":
        if release_age > 10:
            raise TimeoutError("slow teardown")
    if row["elapsed"] >= 3600 and (row["used"] < FLOOR or row["rolling_pct"] <= 50):
        raise RuntimeError("site limit breached")
    if row["elapsed"] >= DECIDE_BY:
        if row["phase"] in ("parity", "load"):
            raise Unsafe("unproven post-swap residency")
        if row["used"] < FLOOR:
            raise Unsafe("VRAM below floor")
        if row["projected_min_pct"] <= 50:
            raise Unsafe("unsafe rolling utilization forecast")


def stop(worker, reason):
    """Ask for a cooperative stop first, then bound the whole child group."""
    try:
        write(RUN / "STOP", dict(reason=reason, time=time.time()))
    finally:
        if worker is not None:
            try:
                worker.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(worker.pid, sig)
                    worker.wait(timeout=2)
                except ProcessLookupError:
                    break
                except subprocess.TimeoutExpired:
                    continue


def summary(rows):
    gaps = [b["elapsed"] - a["elapsed"] for a, b in zip(rows, rows[1:])]
    after = [r for r in rows if r["elapsed"] >= 3600]
    work = [r for r in after if r["phase"] != "release"]
    readings = [r["rolling_pct"] for r in rows if r["rolling_pct"] is not None]
    breaches = [r for r in after if r["used"] < FLOOR or r["rolling_pct"] <= 50]
    return dict(samples=len(rows), max_gap_s=max(gaps, default=0),
                min_headroom_mib=min((r["total"] - r["used"] for r in rows), default=None),
                peak_mib=max((r["used"] for r in rows), default=None),
                min_30min_util=min(readings, default=None),
                after_60min_samples=len(after),
                after_60min_breaches=len(breaches),
                work_breaches=sum(r["phase"] != "release" for r in breaches),
                release_breaches=sum(r["phase"] == "release" for r in breaches),
                first_breach=next(iter(breaches), None),
                min_30min_after_60=min((r["rolling_pct"] for r in after), default=None),
                min_memory_after_60=min((r["used"] for r in after), default=None),
                min_work_memory_after_60=min((r["used"] for r in work), default=None),
                min_work_forecast_after_60=min((r["projected_min_pct"] for r in work), default=None),
                first_forecast=next((r for r in rows if r["projected_min_pct"] is not None), None))


def supervise():
    job = os. environ["SLURM_JOB_ID"]
    if not __debug__ or not job.isdigit():
        raise RuntimeError("invalid allocation")
    start = origin()
    os. environ["LIVE_ORIGIN"] = str(start)
    rows, pending = [], []
    window = Window()
    worker = gpu = reason = None
    preventive = False
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda number, frame: pending.append(number))
    try:
        gpu = device()
        with (RUN / "gpu_samples.jsonl").open("x") as log:
            due = time.monotonic()
            while True:
                if pending:
                    raise InterruptedError("external stop")
                if worker is not None and worker.poll() is not None:
                    break
                row = sample(gpu)
                now = time.monotonic()
                try:
                    status = json.loads((RUN / "stage.json").read_bytes())
                except FileNotFoundError:
                    status = dict(name="load", since=start)
                phase = status["name"]
                if phase == "release":
                    # Both models are still resident at the final sample.
                    report = json.loads((RUN / "summary/outcome.json").read_bytes())
                    if report["job"] != job or report["prior_job"] != "115647" or (report["draws"],report["dialogues"],report["mtb"],report["lt"],report["CA"]) != (12288,768,960,288,0):
                        raise RuntimeError("premature release")
                elapsed = now - start
                rolling = window.add(elapsed, row["util"])
                risks = remaining_risks(phase)
                projected = window.forecast(sum(risks.values())) if elapsed >= CHECK_FROM else None
                row.update(elapsed=elapsed, phase=phase, rolling_pct=rolling,
                           zero_work_s=risks, projected_min_pct=projected)
                rows.append(row)
                print(json.dumps(row, allow_nan=False), file=log, flush=True)
                enforce(row, now - status["since"])
                if phase == "release":
                    log.flush()
                    os.fsync(log.fileno())
                    break
                if worker is None:
                    worker = subprocess.Popen([sys.executable, "-Bu", str(Path(__file__).with_name("live.py"))],
                                              start_new_session=True)
                due += 1
                try:
                    worker.wait(timeout=max(0., due - time.monotonic()))
                    break
                except subprocess.TimeoutExpired:
                    pass
        if not rows or rows[-1]["phase"] != "release" or pending or worker.poll() is not None:
            raise RuntimeError("missing live release barrier")
        write(RUN / "sampler_stopped.json", dict(job=job, samples=len(rows), at=time.monotonic()))
        if worker.wait(timeout=12) != 0 or pending:
            raise RuntimeError("worker did not finish cleanly")
    except Exception as exc:
        preventive = isinstance(exc, Unsafe)
        reason = f"{type(exc).__name__}: {exc}"
        print("WATCHDOG STOP", reason, flush=True)
        stop(worker, reason)
    write(RUN / "summary/gpu.json", dict(
        job=job, uuid=gpu, host=os.uname().nodename, wall_s=time.monotonic() - start,
        status="incomplete" if reason else "complete", reason=reason,
        worker_rc=worker.returncode if worker else None, **summary(rows)))
    if reason:
        if preventive:
            write(RUN / "summary/stop.json", dict(job=job, phase=rows[-1]["phase"],
                  checkpoint_files=len(list((RUN / "checkpoints").glob("*.json"))),
                  reason=reason, elapsed_s=time.monotonic()-start, CA=0))
            return 0
        return 1
    with (RUN / "complete").open("x") as out:
        print(job, file=out)
    return 0


if __name__ == "__main__":
    sys.exit(supervise())
