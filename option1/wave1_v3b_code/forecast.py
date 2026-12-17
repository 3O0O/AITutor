"""Monotonic allocation clock shared with the supervisor. No extra attempts."""
import json
import math
import os
from pathlib import Path
import time

CAPS = dict(load=270, admission=390, mechanism=1350, interface=930, release=165)
LIMIT = 3105
PRIOR_SECONDS = 135
assert sum(CAPS.values()) == LIMIT and PRIOR_SECONDS + LIMIT == 3240
RESERVE = 12
PLAN = tuple(CAPS)
TICK = 10**9


def atomic(path, obj):
    path = Path(path)
    tmp = path.with_suffix('.writing')
    with tmp.open('w') as stream:
        stream.write(json.dumps(obj, allow_nan=False, separators=(',', ':'))+'\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def valid(history):
    keys = tuple(h['name'] for h in history)
    if not keys or (keys != PLAN[:len(keys)] and keys != ('load','admission','release')):
        return False
    prev = None
    for h in history:
        t = h['start_ns']
        if type(t) is not int or (prev and not 0 < t-prev['start_ns'] < CAPS[prev['name']]*TICK):
            return False
        prev = h
    return True


def remaining(history, now):
    last = history[-1]
    return min(history[0]['start_ns']+LIMIT*TICK, last['start_ns']+CAPS[last['name']]*TICK)-now


def project(tag, width, cap, ledger, n=16, model=None):
    """Forecast next batch from worst observed prefill and long-call seconds/token.

    Price decode independently of early EOS, use the entire pending token ceiling.
    The first canary cannot rely on prior measurements. The hard clock supersedes
    estimates. Very short outputs are informative about prefill, not decode rate.
    """
    if not 0 < n <= 16 or min(width,cap) < 1:
        raise ValueError('bad shape')
    if model is None:
        model = next((x['model'] for x in reversed(ledger) if x['tag']==tag),None)
    decode = .040
    warm = 1.0 + width*n/16000
    for row in ledger:
        if row['tag'].startswith('load.') or model and row['model'] != model:
            continue
        tokens = max(row['tokens'],default=0)
        seconds = row['seconds']
        if seconds < 0 or not math.isfinite(seconds):
            raise ValueError('unusable measurement')
        if tokens>=32:
            decode=max(decode, seconds/tokens)
        elif row['width'] and row['n']:
            # Do not extrapolate a first-call JIT cost linearly across the context.
            scale = max(.25,min(2.0, width*n/(row['width']*row['n'])))
            warm = max(warm, seconds*scale)
    return round(1.25*(warm + cap*decode) + 1.0, 6)


class Clock:
    def __init__(self,root,origin,job,now=time.monotonic_ns):
        self.root,self.origin,self.job,self.now = Path(root),origin,job,now
        self.path=self.root/'progress.json'
        self.history=[]
        self.index=0
        self.done=None
        if self.path.exists():
            state=json.loads(self.path.read_bytes())
            if (state['job']!=job or not valid(state['history']) or
                    state['history'][0]['start_ns']!=origin):
                raise RuntimeError('stale checkpoint')
            self.history=state['history']
            self.index=state['last_call']
            self.done=state['done']
            self.guard()

    def guard(self,forecast_s=0):
        if self.done or not self.history:
            raise RuntimeError('clock is closed')
        if (self.root/'STOP').exists():
            raise InterruptedError('retained last checkpoint')
        if not 0 <= forecast_s < LIMIT or remaining(self.history,self.now()) <= (RESERVE+forecast_s)*TICK:
            raise TimeoutError('insufficient remaining time for admitted block')

    def checkpoint(self,tag,forecast_s=0):
        atomic(self.path,dict(job=self.job,history=self.history,updated_ns=self.now(),
               last_call=self.index,done=self.done,tag=tag,forecast_s=forecast_s))

    def phase(self,name):
        if self.history:self.guard()
        row=dict(name=name,start_ns=self.now() if self.history else self.origin)
        if not valid(self.history+[row]):raise RuntimeError('bad phase transition')
        self.history.append(row)
        self.guard()
        self.checkpoint(name)

    def begin(self,tag,forecast_s):
        self.guard(forecast_s)
        self.checkpoint(tag,forecast_s)

    def committed(self,tag):
        self.index+=1
        self.checkpoint(tag)
        self.guard()

    def finish(self,result):
        self.guard()
        names=tuple(h['name'] for h in self.history)
        if not ((names==PLAN and result=='complete') or
                (names==('load','admission','release') and result=='rejected')):
            raise RuntimeError('outcome/phase mismatch')
        self.done=result
        self.checkpoint('exit')


_active=None

def clock():
    global _active
    if _active is None:
        _active=Clock(os. environ['WAVE1'],int(os. environ['V3B_ORIGIN_NS']),os. environ['SLURM_JOB_ID'])
    return _active

def phase(name):
    clock().phase(name)

def finish(result):
    clock().finish(result)

