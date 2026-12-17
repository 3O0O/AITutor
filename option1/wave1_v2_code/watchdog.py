"""Independent, allocation-relative UUID supervisor. No GPU workload of its own."""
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

from forecast import atomic, EXIT_S, LOAD_S, HANDOFF_S, SAVE_S, TOKEN_S

NS = 10**9
WINDOW = 1800 * NS
MEM = 24576
PROJECT = 45 * 60
CHECK = 54 * 60 + 30
ENFORCE = 60 * 60
RESERVE = 30
STALE_PROGRESS = 120


class Window:
    """Nanosecond, sample-and-hold integral with fractional left boundary."""
    def __init__(self):
        self.samples = deque()
        self.integral = 0

    def update(self, now, util):
        if self.samples:
            t, prior = self.samples[-1]
            if not 0 < now - t <= 2.5 * NS:
                raise RuntimeError('telemetry_gap')
            self.integral += (now - t) * prior
        if not 0 <= util <= 100:
            raise RuntimeError('bad_core')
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

    def projected_min(self, horizon_s):
        """Exact lower bound over all future windows.

        Charge ZERO future busy time, including all handoffs and short tails.
        This bound is nonincreasing, so its minimum occurs at the horizon.
        No inference from mean throughput or assumptions on future load.
        """
        if not self.samples or self.samples[-1][0] - self.samples[0][0] < WINDOW:
            return None
        if horizon_s >= WINDOW / NS:
            return 0.0
        cut = self.samples[0][0] + math.ceil(horizon_s * NS)
        value = self.integral
        it = iter(self.samples)
        t, v = next(it)
        for end, after in it:
            value -= (min(end, cut) - t) * v
            if end >= cut:
                break
            t, v = end, after
        return value / WINDOW


def positive(x):
    return type(x) in (int, float) and math.isfinite(x) and x > 0


def guard(elapsed, phase, phase_start, rolling, used, progress, window, recent, now_ns):
    """Continue only with a fresh whole-job horizon or proved headroom.

    Re-evaluate each second, even after admission. A missing handoff, stale
    progress, short margin, or unmeasured tail cannot certify continuation.
    """
    if elapsed >= 5 * 3600 - RESERVE:
        return 'allocation_limit', None
    if elapsed - phase_start >= (14400 if phase == 'mechanism' else 3600) - RESERVE:
        return 'phase_limit', None
    if elapsed < PROJECT:
        return None, None
    if not isinstance(progress, dict) or progress.get('phase') != phase:
        progress = {}
    stamp = progress.get('monotonic_ns')
    age = (now_ns - stamp) / NS if type(stamp) is int else None
    bound = progress.get('remaining_upper_s')
    segments = progress.get('segments', [])
    pending = progress.get('loaded')
    memory = progress.get('parameter_mib', 0)
    valid = (positive(bound) and age is not None and 0 <= age <= STALE_PROGRESS and age < bound
             and type(pending) is int and pending in (0, 1, 2)
             and type(memory) is int and memory >= 0
             and isinstance(segments, list) and bool(segments)
             and all(isinstance(s, dict) and positive(s.get('upper_s'))
                     and s.get('kind') in ('load_q','handoff','load_tr','generation','tail')
                     and type(s.get('floor_mib')) is int and 0 <= s['floor_mib'] <= memory for s in segments)
             and sum(s['upper_s'] for s in segments) == bound
             and segments[-1]['kind'] == 'tail' and segments[-1]['upper_s'] >= EXIT_S)
    if valid:
        kinds = [s['kind'] for s in segments]
        valid = (kinds.count('handoff') == int(pending < 2) and kinds.count('load_tr') == int(pending < 2)
                 and kinds.count('load_q') == int(not pending) and kinds.count('tail') == 1)
    if valid:
        for segment in segments:
            category = segment['kind']
            if category == 'generation':
                terms = ('batches','cap','width','batch','per_token_s','prefill_s','checkpoint_s')
                if not all(positive(segment.get(x)) for x in terms):
                    valid = False
                    break
                minimum = segment['batches'] * (segment['cap'] * max(TOKEN_S,segment['per_token_s'])
                    + max(2 + segment['width']*segment['batch']/10000,segment['prefill_s'])
                    + max(SAVE_S,segment['checkpoint_s']))
                if segment['upper_s'] < minimum:
                    valid = False
                    break
            elif category == 'handoff':
                valid &= segment['upper_s'] >= HANDOFF_S
            elif category.startswith('load_'):
                valid &= segment['upper_s'] >= LOAD_S
    short = valid and elapsed + bound < ENFORCE - RESERVE
    potential = window.projected_min(bound + RESERVE) if valid else None
    # Every possible slot of the remaining timeline must be covered.
    # No credit for predicted future model loads, KV, or reserved blocks.
    projected_memory = min((s['floor_mib'] for s in segments),default=0) if valid else 0
    measured = bool(recent and recent[-1][0] - recent[0][0] >= 120
                    and 0 <= elapsed - recent[-1][0] <= 2.5 and min(x[2] for x in recent) >= MEM)
    safe = (valid and measured and rolling is not None and rolling > 55 and used >= MEM
            and potential is not None and potential > 50 and projected_memory >= MEM)
    info = dict(phase=phase, stage=progress.get('stage'), revision=progress.get('revision'),
                progress_age_s=age, forecast_valid=valid, remaining_upper_s=bound if valid else None,
                handoff_pending=pending != 2, projected_min_core=potential,
                projected_min_mib=projected_memory, short_exit=short, safe_to_cross=safe)
    if elapsed >= ENFORCE and (rolling is None or rolling <= 50 or used < MEM):
        return 'live_threshold', info
    if elapsed >= CHECK and not (safe or short):
        return 'unsafe_or_unverified_tail', info
    return None, info


def driver_uuid():
    cuda = ctypes.CDLL('libcuda.so.1')
    count = ctypes.c_int()
    dev = ctypes.c_int()
    raw = (ctypes.c_ubyte * 16)()
    if (cuda.cuInit(0) or cuda.cuDeviceGetCount(ctypes.byref(count)) or count.value != 1
            or cuda.cuDeviceGet(ctypes.byref(dev), 0)
            or cuda.cuDeviceGetUuid_v2(ctypes.byref(raw), dev)):
        raise RuntimeError('driver_mapping')
    return 'GPU-' + str(uuid.UUID(bytes=bytes(raw)))


def sample(gpu):
    cmd = ['nvidia-smi', '-i', gpu, '--query-gpu=uuid,name,memory.total,memory.used,utilization.gpu',
           '--format=csv,noheader,nounits']
    line = subprocess.check_output(cmd, text=True, timeout=2)
    uid, name, total, used, util = map(str.strip, line.strip().split(','))
    total, used, util = int(total), int(used), int(util)
    if uid != gpu or 'H100' not in name or total < 80000 or not 0 <= used <= total or not 0 <= util <= 100:
        raise RuntimeError('device_or_sample')
    return dict(name=name, total=total, used=used, util=util)


def since_start(job):
    start = os.getenv('SLURM_JOB_START_TIME','')
    if start.isdigit() and 0 < int(start) <= time.time():
        return time.time() - int(start)
    raw = subprocess.check_output(['/usr/local/bin/scontrol','show','job','-o',job],text=True,timeout=5)
    match = re.search(r'\bRunTime=(?:(\d+)-)?(\d+):(\d+):(\d+)\b', raw)
    if not match:
        raise RuntimeError('slurm_clock')
    d, h, m, s = map(int, match.groups('0'))
    return d * 86400 + h * 3600 + m * 60 + s + 1


def read_progress(root):
    try:
        row = json.loads((root / 'progress.json').read_text())
        return row if isinstance(row,dict) else {}
    except (FileNotFoundError,ValueError):
        return {}


def stop_worker(root, worker, reason):
    """Never wait for an unbounded generation to finish."""
    try:
        atomic(root / 'STOP', reason + '\n')
    finally:
        if worker is not None and worker.poll() is None:
            for sig, grace in ((None,8),(signal.SIGTERM,5),(signal.SIGKILL,3)):
                try:
                    if sig is not None:
                        os.killpg(worker.pid,sig)
                    worker.wait(timeout=grace)
                    break
                except subprocess.TimeoutExpired:
                    continue
                except ProcessLookupError:
                    worker.poll()
                    break


def stats(rows,start,end):
    busy = low = covered = 0.0
    uses = []
    for i, r in enumerate(rows):
        t = r['elapsed']
        if start <= t < end:
            uses.append(r['used'])
        until = rows[i+1]['elapsed'] if i+1<len(rows) else end
        dt = max(0,min(end,until)-max(start,t))
        busy += r['util']*dt/100
        low += dt*(r['used']<MEM)
        covered += dt
    return dict(start=start,end=end,wall_s=end-start,samples=len(uses),observed_s=covered,
                estimated_busy_s=busy,below_24576_s=low,mean_util_pct=100*busy/covered if covered else None,
                peak_MiB=max(uses,default=None),minimum_MiB=min(uses,default=None))


def supervise():
    root = Path(os. environ['WAVE1'])
    job = os. environ['SLURM_JOB_ID']
    if not job.isdigit() or not __debug__:
        raise RuntimeError('allocation identity or assertions missing')
    phase = 'mechanism'
    starts = {phase:0.0}
    telemetry, errors = [],[]
    window, recent = Window(),deque()
    gpu = reason = worker = None
    interrupted = []
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,lambda signum,frame:interrupted.append(signum))
    origin = time.monotonic_ns()
    try:
        origin -= round(since_start(job)*NS)
        gpu = driver_uuid()
        with (root/'gpu_samples.jsonl').open('x') as trace:
            due = time.monotonic()
            while True:
                if interrupted:
                    reason = 'external_stop'
                    break
                if worker is not None and worker.poll() is not None:
                    break
                row = sample(gpu)
                now = time.monotonic_ns()
                tick = now-origin
                t = tick/NS
                roll = window.update(tick,row['util'])
                path = root/'phase'
                current = path.read_text().strip() if path.exists() else phase
                if current and current != phase:
                    if phase!='mechanism' or current!='interface':
                        raise RuntimeError('phase_order')
                    starts[current] = t
                    phase = current
                    recent.clear()
                recent.append((t,row['util'],row['used']))
                while len(recent)>1 and recent[1][0] <= t-120:
                    recent.popleft()
                progress = read_progress(root) if t>=PROJECT else {}
                reason,forecast = guard(t,phase,starts[phase],roll,row['used'],progress,window,recent,time.monotonic_ns())
                row.update(elapsed=t,phase=phase,rolling_core_pct=roll,forecast=forecast,uuid=gpu,stop=reason)
                telemetry.append(row)
                print(json.dumps(row,allow_nan=False,separators=(',',':')),file=trace,flush=True)
                if reason:
                    break
                if worker is None:
                    print('WATCH',job,gpu,row['name'],flush=True)
                    worker=subprocess.Popen([sys.executable,'-Bu',str(Path(__file__).with_name('run.py'))],
                                            start_new_session=True)
                due+=1
                try:
                    worker.wait(timeout=max(0,due-time.monotonic()))
                    break
                except subprocess.TimeoutExpired:
                    pass
        if not reason and (worker.returncode!=0 or phase!='interface' or interrupted):
            reason='worker_incomplete'
    except Exception as err:
        reason='supervisor_error'
        errors.append(dict(t=(time.monotonic_ns()-origin)/NS,error=type(err).__name__,
                           detail=str(err) if type(err) is RuntimeError else None))
    if reason:
        stop_worker(root,worker,reason)
    end=(time.monotonic_ns()-origin)/NS
    items=list(starts.items())
    phases={name:stats(telemetry,start,items[i+1][1] if i+1<len(items) else end)
            for i,(name,start) in enumerate(items)}
    late=[r for r in telemetry if r['elapsed']>=ENFORCE]
    gaps=[b['elapsed']-a['elapsed'] for a,b in zip(telemetry,telemetry[1:])]
    forecasts=[r['forecast'] for r in telemetry if r['forecast']]
    result=dict(job=job,host=os.uname().nodename,uuid=gpu,model=telemetry[0]['name'] if telemetry else None,
                total=stats(telemetry,0,end),phases=phases,sampling_errors=errors,
                min_30min_util=min((r['rolling_core_pct'] for r in telemetry if r['rolling_core_pct'] is not None),default=None),
                after_60min_samples=len(late),max_sample_gap_s=max(gaps,default=None),
                min_30min_after_60=min((r['rolling_core_pct'] for r in late),default=None),
                min_memory_after_60=min((r['used'] for r in late),default=None),
                forecasts=len(forecasts),last_forecast=forecasts[-1] if forecasts else None,
                status='incomplete' if reason else 'complete',reason=reason,
                worker_rc=worker.returncode if worker else None)
    atomic(root/'summary/gpu.json',json.dumps(result,indent=2,allow_nan=False)+'\n')
    print('WATCH',result['status'],reason,result['total'],errors,flush=True)
    if reason:
        return 1
    with (root/'complete').open('x') as out:
        out.write(job+'\n')
    return 0


if __name__=='__main__':
    sys.exit(supervise())
