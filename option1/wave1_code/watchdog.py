"""One worker, driver-resolved single device, online 1 Hz allocation guard.

All time-weighted intervals use sample-and-hold, including fractional endpoints.
The worker durably checkpoints each completed block and checks STOP between blocks.
No GPU work is generated here. Ordinary phase changes, model unloads and short
final batches have no certified VRAM floor, so their lower bound is zero.
"""
from collections import deque
import ctypes
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import uuid

NANO = 10**9
WINDOW = 1800 * NANO
MEM = 24576
PROJECT = 45 * 60
ENFORCE = 60 * 60
RESERVE = 30  # stop request, worker grace, bounded TERM/KILL, summary and release
LAST_SAFE = 55 * 60 - RESERVE


class Window:
    """Exact integral of integer utilization percent over nanosecond ticks."""
    def __init__(self):
        self.samples = deque()
        self.integral = 0

    def update(self, now, util):
        if self.samples:
            t, prior = self.samples[-1]
            if not 0 < now - t <= 2.5 * NANO:
                raise RuntimeError("telemetry_gap")
            self.integral += (now - t) * prior
        self.samples.append((now, util))
        start = now - WINDOW
        while len(self.samples) > 1 and self.samples[1][0] <= start:
            t, v = self.samples.popleft()
            self.integral -= (self.samples[0][0] - t) * v
        t, v = self.samples[0]
        if t > start:
            return None
        self.integral -= (start - t) * v
        self.samples[0] = (start, v)
        return self.integral / WINDOW

    def projected_min(self, floor):
        """Worst future window if the supplied floor continues indefinitely."""
        if not self.samples or self.samples[-1][0] - self.samples[0][0] < WINDOW:
            return None
        value = lowest = self.integral
        it = iter(self.samples)
        t, v = next(it)
        for end, after in it:
            value += (end - t) * (floor - v)
            lowest = min(lowest, value)
            t, v = end, after
        return lowest / WINDOW


def healthy(rolling, used):
    return rolling is not None and rolling > 50 and used >= MEM


def guard(elapsed, phase, phase_start, rolling, used, progress, window, recent):
    """Request a stop before minute 55 unless the remaining work is bounded.

    A remaining_upper_s must bound *all* remaining work through exit. An optional
    fixed_through_exit certificate must cover the last batch too. Never infer
    either from a mean per-batch time or the use of memory earlier in the job.
    """
    if elapsed >= 5 * 3600 - RESERVE:
        return "allocation_limit", None
    if elapsed - phase_start >= (14400 if phase == "mechanism" else 3600) - RESERVE:
        return "phase_limit", None
    if elapsed < PROJECT:
        return None, None
    if progress.get("phase") != phase:
        progress = {}
    bound = progress.get("remaining_upper_s")
    if type(bound) not in (int, float) or not math.isfinite(bound) or bound <= 0:
        bound = None
    short = bound is not None and elapsed + bound < ENFORCE - RESERVE
    # A model handoff, a different shape or an unverified tail invalidates the
    # projection. Actual floor observations must be from this job and stage.
    fixed = (phase == "interface" and progress.get("fixed_through_exit") is True
             and bool(progress.get("stage")) and recent
             and recent[-1][0] - recent[0][0] >= 120)
    floor = min(r[1] for r in recent) if fixed else 0
    vram = min(r[2] for r in recent) if fixed else 0
    projected = window.projected_min(floor)
    live = healthy(rolling, used)
    safe_long = live and healthy(projected, vram)
    info = dict(current_ok=live, stage=progress.get("stage"), current=progress.get("current"),
                total=progress.get("total"), remaining_upper_s=bound,
                possible_crossing=not short, handoff_pending=phase == "mechanism",
                measured_fixed_tail=bool(fixed), tail_memory_floor_MiB=vram,
                projected_min_core=projected, safe_to_cross=safe_long)
    if elapsed >= ENFORCE and not live:
        return "live_threshold", info
    if elapsed >= LAST_SAFE and not (short or safe_long):
        return "unsafe_or_unverified_tail", info
    return None, info


def driver_uuid():
    cuda = ctypes.CDLL("libcuda.so.1")
    count = ctypes.c_int()
    dev = ctypes.c_int()
    raw = (ctypes.c_ubyte * 16)()
    if (cuda.cuInit(0) or cuda.cuDeviceGetCount(ctypes.byref(count)) or count.value != 1
            or cuda.cuDeviceGet(ctypes.byref(dev), 0)
            or cuda.cuDeviceGetUuid_v2(ctypes.byref(raw), dev)):
        raise RuntimeError("driver_mapping")
    return "GPU-" + str(uuid.UUID(bytes=bytes(raw)))


def sample(gpu):
    cmd = ["nvidia-smi", "-i", gpu,
           "--query-gpu=uuid,name,memory.total,memory.used,utilization.gpu",
           "--format=csv,noheader,nounits"]
    line = subprocess.check_output(cmd, text=True, timeout=2)
    uid, name, total, used, util = map(str.strip, line.strip().split(","))
    total, used, util = int(total), int(used), int(util)
    if (uid != gpu or "H100" not in name or total < 80000 or not 0 <= used <= total
            or not 0 <= util <= 100):
        raise RuntimeError("device_or_sample")
    return dict(name=name, total=total, used=used, util=util)


def since_start(job):
    """Count setup against allocation limits, even before this supervisor."""
    start = os.getenv("SLURM_JOB_START_TIME", "")
    if start.isdigit() and int(start):
        return max(0, time.time() - int(start))
    # Slurm may omit this variable with --export=NONE.
    row = subprocess.check_output(["/usr/local/bin/scontrol", "show", "job", "-o", job],
                                  text=True, timeout=5)
    m = re.search(r"\bRunTime=(?:(\d+)-)?(\d+):(\d+):(\d+)\b", row)
    if not m:
        raise RuntimeError("slurm_clock")
    days, hh, mm, ss = map(int, m.groups("0"))
    return days * 86400 + hh * 3600 + mm * 60 + ss + 1


def read_progress(root):
    try:
        result = json.loads((root / "progress.json").read_text())
        return result if isinstance(result, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def stop_worker(root, worker, reason):
    """A completed block is already durable. Allow a bounded graceful exit."""
    try:
        (root / "STOP").write_text(reason + "\n")
    finally:
        if worker is not None and worker.poll() is None:
            for sig, grace in ((None, 8), (signal.SIGTERM, 5), (signal.SIGKILL, 3)):
                try:
                    if sig is not None:
                        os.killpg(worker.pid, sig)
                    worker.wait(timeout=grace)
                    break
                except subprocess.TimeoutExpired:
                    continue
                except ProcessLookupError:
                    worker.poll()
                    break


def stats(rows, start, end):
    busy = low = covered = 0.0
    uses = []
    for i, r in enumerate(rows):
        t = r["elapsed"]
        if start <= t < end:
            uses.append(r["used"])
        until = rows[i + 1]["elapsed"] if i + 1 < len(rows) else end
        dt = max(0, min(end, until) - max(start, t))
        busy += r["util"] * dt / 100
        low += dt * (r["used"] < MEM)
        covered += dt
    return dict(start=start, end=end, wall_s=end - start, samples=len(uses),
                observed_s=covered, estimated_busy_s=busy, below_24576_s=low,
                mean_util_pct=100 * busy / covered if covered else None,
                peak_MiB=max(uses, default=None), minimum_MiB=min(uses, default=None))


def supervise():
    job = os. environ["SLURM_JOB_ID"]
    root = Path(os. environ["WAVE1"])
    summary = root / "summary" / "gpu.json"
    phase = "mechanism"
    starts = {phase: 0.0}
    telemetry, errors = [], []
    window, recent = Window(), deque()
    stage = None
    gpu = reason = worker = None
    interrupted = []
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda signum, frame: interrupted.append(signum))
    origin = time.monotonic_ns()
    try:
        origin = time.monotonic_ns() - round(since_start(job) * NANO)
        gpu = driver_uuid()
        with (root / "gpu_samples.jsonl").open("x") as trace:
            due = time.monotonic()
            while True:
                if interrupted:
                    reason = "external_stop"
                    break
                if worker is not None and worker.poll() is not None:
                    break
                row = sample(gpu)
                tick = time.monotonic_ns() - origin
                t = tick / NANO
                roll = window.update(tick, row["util"])
                path = root / "phase"
                current = path.read_text().strip() if path.exists() else phase
                if current and current != phase:
                    if phase != "mechanism" or current != "interface":
                        raise RuntimeError("phase_order")
                    starts[current] = t
                    phase = current
                progress = read_progress(root) if t >= PROJECT else {}
                context = (phase, progress.get("stage"))
                if context != stage:
                    stage = context
                    recent.clear()
                recent.append((t, row["util"], row["used"]))
                while len(recent) > 1 and recent[1][0] <= t - 120:
                    recent.popleft()
                reason, forecast = guard(t, phase, starts[phase], roll, row["used"],
                                         progress, window, recent)
                row.update(elapsed=t, phase=phase, rolling_core_pct=roll, forecast=forecast,
                           uuid=gpu, stop=reason)
                telemetry.append(row)
                print(json.dumps(row, separators=(",", ":")), file=trace, flush=True)
                if reason:
                    break
                if worker is None:
                    print("WATCH", job, gpu, row["name"], flush=True)
                    worker = subprocess.Popen([sys.executable, "-Bu", str(Path(__file__).with_name("run.py"))],
                                              start_new_session=True)
                due += 1
                try:
                    worker.wait(timeout=max(0, due - time.monotonic()))
                    break
                except subprocess.TimeoutExpired:
                    pass
        if not reason and (worker.returncode != 0 or phase != "interface" or interrupted):
            reason = "worker_incomplete"
    except Exception as exc:
        reason = "supervisor_error"
        errors.append(dict(t=(time.monotonic_ns() - origin) / NANO, error=type(exc).__name__,
                           detail=str(exc) if type(exc) is RuntimeError else None))
    if reason:
        stop_worker(root, worker, reason)
    end = (time.monotonic_ns() - origin) / NANO
    items = list(starts.items())
    phases = {name: stats(telemetry, start, items[i + 1][1] if i + 1 < len(items) else end)
              for i, (name, start) in enumerate(items)}
    late = [r for r in telemetry if r["elapsed"] >= ENFORCE]
    gaps = [b["elapsed"] - a["elapsed"] for a, b in zip(telemetry, telemetry[1:])]
    forecasts = [r["forecast"] for r in telemetry if r["forecast"]]
    report = dict(job=job, host=os.uname().nodename, uuid=gpu,
                  model=telemetry[0]["name"] if telemetry else None,
                  total=stats(telemetry, 0, end), phases=phases, sampling_errors=errors,
                  min_30min_util=min((r["rolling_core_pct"] for r in telemetry
                                     if r["rolling_core_pct"] is not None), default=None),
                  after_60min_samples=len(late), max_sample_gap_s=max(gaps, default=None),
                  min_30min_after_60=min((r["rolling_core_pct"] for r in late), default=None),
                  min_memory_after_60=min((r["used"] for r in late), default=None),
                  forecasts=len(forecasts), last_forecast=forecasts[-1] if forecasts else None,
                  status="incomplete" if reason else "complete", reason=reason,
                  worker_rc=worker.returncode if worker else None)
    tmp = summary.with_suffix(".tmp")
    tmp.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    tmp.replace(summary)
    print("WATCH", report["status"], reason, report["total"], errors, flush=True)
    if reason:
        return 1
    with (root / "complete").open("x") as marker:
        marker.write(job + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(supervise())
