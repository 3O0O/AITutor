"""Write only after the matching checkpoint has been committed.

Time estimates are deliberately pessimistic budgets for admission, not observed
durations. They are recomputed after each checkpoint. An old estimate never
authorizes an indefinite extension.
"""
import json
import math
import os
from pathlib import Path
import time

MiB = 1024 ** 2
LOAD_S = 300.0
HANDOFF_S = 30.0
EXIT_S = 30.0
SAVE_S = 2.0
TOKEN_S = 0.080


def atomic(path, text):
    path = Path(path)
    temp = path.with_suffix(path.suffix + '.writing')
    with temp.open('w', encoding='utf-8') as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


class DecodeGuard:
    """Cooperate at every decode boundary including during a long response."""
    def __init__(self, root):
        self.stop = Path(root) / 'STOP'

    def __call__(self):
        try:
            self.stop.stat()
        except FileNotFoundError:
            return False
        raise InterruptedError('STOP received, retaining the last durable checkpoint')


def parameter_mib(models):
    """Count unique live parameter payloads only, never reserved memory or KV."""
    seen = set()
    size = 0
    for model in models:
        for param in model.parameters():
            if not param.is_cuda or param.device.index != 0:
                continue
            ident = param.untyped_storage().data_ptr()
            if ident in seen:
                continue
            seen.add(ident)
            size += param.numel() * param.element_size()
    return size // MiB


def estimate(schedule, ledger, loaded, done, memory):
    """Worst scheduled shapes, all optional work until explicitly waived.

    Prefill budgets use the full padded block. Decode costs use the full
    per-call cap and a floor of 80ms per token, or twice the slowest observed
    same-tag seconds/token, including prefill and synchronization if greater.
    Only currently measured parameters retained in service through the handoff
    may support a floor. Never credit an anticipated model or future KV.
    """
    assert loaded in (0, 1, 2)
    done = set(done)
    assert done <= set(schedule)
    stats = {tag: [0, TOKEN_S] for tag in schedule}
    for row in ledger:
        tag = row['tag']
        if tag not in stats:
            raise ValueError('unscheduled operation ' + tag)
        n, cap, width, batch = schedule[tag]
        if row['cap'] > cap or row['width'] > width or row['n'] > batch:
            raise ValueError('unscheduled dimensions ' + tag)
        stats[tag][0] += 1
        if stats[tag][0] > n:
            raise ValueError('unscheduled batch ' + tag)
        sec = float(row['seconds'])
        assert math.isfinite(sec) and sec >= 0
        observed = sec / max(1, max(row['tokens'], default=0))
        stats[tag][1] = max(stats[tag][1], 2 * observed)
    segments = []
    def add(kind, seconds, floor, **meta):
        segments.append(dict(kind=kind, upper_s=math.ceil(seconds), floor_mib=floor, **meta))
    # live_models is the set of models retained by this worker for useful
    # work through the end of the run. Q also does the interface observations
    # and audits. TR adds no extra headroom before it actually exists.
    floor = memory if loaded else 0
    if loaded == 0:
        add('load_q', LOAD_S, 0)
    if loaded < 2:
        add('handoff', HANDOFF_S, floor)
        add('load_tr', LOAD_S, floor)
    for tag, (n, cap, width, batch) in schedule.items():
        left = n - stats[tag][0]
        if tag in done or left == 0:
            continue
        sec = stats[tag][1]
        prefill = 2.0 + width * batch / 10000
        add('generation', left * (cap * sec + prefill + SAVE_S), floor,
            tag=tag, batches=left, cap=cap, width=width, batch=batch,
            per_token_s=sec, prefill_s=prefill, checkpoint_s=SAVE_S)
    # The worker retains the actual serving modules across its final output
    # commit and exits immediately. No dedicated hold, cache, or fake work.
    add('tail', EXIT_S, floor)
    return dict(remaining_upper_s=sum(seg['upper_s'] for seg in segments),
                segments=segments, parameter_mib=memory, loaded=loaded)


class Progress:
    def __init__(self, root, pending):
        self.root = Path(root)
        self.pending = dict(pending)
        self.finished = set()
        self.previous = None
        self.revision = 0
        self.guard = DecodeGuard(root)

    def commit(self, phase, stage, current, total, ledger, loaded=0, done=(), live_models=()):
        self.guard()
        if phase not in ('mechanism', 'interface') or (self.previous == 'interface' and phase != self.previous):
            raise ValueError('bad phase transition')
        self.finished.update([done] if isinstance(done, str) else done)
        memory = parameter_mib(live_models or ())
        budget = estimate(self.pending, ledger, loaded, self.finished, memory)
        self.revision += 1
        plan = dict(phase=phase, stage=stage, current=current, total=total,
                    revision=self.revision, committed_calls=len(ledger),
                    timestamp_ns=time.time_ns(), monotonic_ns=time.monotonic_ns(), **budget)
        if self.previous != phase:
            atomic(self.root / 'phase', phase + '\n')
            self.previous = phase
        atomic(self.root / 'progress.json', json.dumps(plan, allow_nan=False) + '\n')
        return plan
