"""One-device 1 Hz supervisor. Bounds include setup, evaluator and process teardown."""
import ctypes
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import uuid

from forecast import CAPS, LIMIT, RESERVE, TICK, atomic, remaining, valid


def device():
    driver=ctypes.CDLL('libcuda.so.1')
    count,ordinal=ctypes.c_int(),ctypes.c_int()
    raw=(ctypes.c_ubyte*16)()
    if (driver.cuInit(0) or driver.cuDeviceGetCount(ctypes.byref(count)) or count.value!=1
        or driver.cuDeviceGet(ctypes.byref(ordinal),0)
        or driver.cuDeviceGetUuid_v2(ctypes.byref(raw),ordinal)):
        raise RuntimeError('driver mapping')
    return 'GPU-'+str(uuid.UUID(bytes=bytes(raw)))


def sample(uid):
    row=subprocess.check_output(['nvidia-smi','-i',uid,
          '--query-gpu=uuid,name,memory.total,memory.used,utilization.gpu',
          '--format=csv,noheader,nounits'],timeout=2,text=True)
    seen,name,total,used,util=map(str.strip,row.strip().split(','))
    total,used,util=map(int,(total,used,util))
    if seen!=uid or 'H100' not in name or total<80000 or not 0<=used<=total or not 0<=util<=100:
        raise RuntimeError('invalid hardware sample')
    return dict(uuid=seen,name=name,total=total,used=used,util=util)


def origin(job):
    start=os. environ.get('SLURM_JOB_START_TIME','')
    if start.isdigit() and 0<int(start)<=time.time():
        elapsed=time.time()-int(start)
    else:
        row=subprocess.check_output(['/usr/local/bin/scontrol','show','job','-o',job],
                                    text=True,timeout=3)
        m=re.search(r'\bRunTime=(?:(\d+)-)?(\d+):(\d+):(\d+)\b',row)
        if not m:raise RuntimeError('allocation start unavailable')
        d,h,m,s=map(int,m.groups('0'))
        elapsed=d*86400+h*3600+m*60+s+1
    return time.monotonic_ns()-round(elapsed*TICK)


def progress(root,job,start):
    path=root/'progress.json'
    if not path.exists():return [dict(name='load',start_ns=start)],None
    state=json.loads(path.read_bytes())
    hs=state['history']
    if not valid(hs) or state['job']!=job or hs[0]['start_ns']!=start:
        raise RuntimeError('bad phase receipt')
    return hs,state['done']


def stop(root,worker,reason):
    try:
        atomic(root/'STOP',dict(reason=reason,ns=time.monotonic_ns()))
    finally:
        if worker is not None and worker.poll() is None:
            for sig,timeout in ((None,3),(signal.SIGTERM,2),(signal.SIGKILL,1)):
                try:
                    if sig is not None:os.killpg(worker.pid,sig)
                    worker.wait(timeout=timeout)
                    return
                except subprocess.TimeoutExpired:pass
                except ProcessLookupError:
                    worker.poll()
                    return


def measure(history,end):
    edges=[h['start_ns'] for h in history]+[end]
    return {row['name']:dict(wall_s=(edges[i+1]-edges[i])/TICK,limit_s=CAPS[row['name']])
            for i,row in enumerate(history)}


def check(history,now,prior=None):
    if prior is not None and not 0<now-prior<=2.5*TICK:
        raise RuntimeError('telemetry gap')
    if remaining(history,now)<=RESERVE*TICK:
        raise TimeoutError('phase or allocation reserve')


def supervise():
    root=Path(os. environ['WAVE1'])
    job=os. environ['SLURM_JOB_ID']
    if not __debug__ or not job.isdigit():raise RuntimeError('invalid allocation')
    start=origin(job)
    os. environ['V3B_ORIGIN_NS']=str(start)
    signals=[]
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,lambda number,frame:signals.append(number))
    rows,errors=[],[]
    gpu=worker=result=reason=last=None
    phases=[dict(name='load',start_ns=start)]
    try:
        gpu=device()
        with (root/'gpu_samples.jsonl').open('x') as log:
            due=time.monotonic()
            while True:
                if signals:raise RuntimeError('external stop')
                if worker is not None and worker.poll() is not None:break
                row=sample(gpu)
                now=time.monotonic_ns()
                phases,_=progress(root,job,start)
                row.update(elapsed=(now-start)/TICK,phase=phases[-1]['name'])
                rows.append(row)
                print(json.dumps(row,separators=(',',':')),file=log,flush=True)
                check(phases,now,last)
                last=now
                if worker is None:
                    worker=subprocess.Popen([sys.executable,'-Bu',str(Path(__file__).with_name('run.py'))],
                                             start_new_session=True)
                due+=1
                try:
                    worker.wait(timeout=max(0,due-time.monotonic()))
                    break
                except subprocess.TimeoutExpired:pass
        phases,result=progress(root,job,start)
        if worker.returncode or result not in ('complete','rejected') or phases[-1]['name']!='release' or signals:
            raise RuntimeError('incomplete worker')
        check(phases,time.monotonic_ns())
    except Exception as exc:
        reason=type(exc).__name__
        if type(exc) in (TimeoutError,RuntimeError):reason+=' '+str(exc)
        errors.append(dict(elapsed=(time.monotonic_ns()-start)/TICK,reason=reason))
        stop(root,worker,reason)
    end=time.monotonic_ns()
    gaps=[b['elapsed']-a['elapsed'] for a,b in zip(rows,rows[1:])]
    total_s=(end-start)/TICK
    stats=measure(phases,end)
    status='incomplete' if reason or total_s>=LIMIT or any(
        x['wall_s']>=x['limit_s'] for x in stats.values()) else result
    atomic(root/'summary/gpu.json',dict(job=job,uuid=gpu,host=os.uname().nodename,
           status=status,worker_rc=worker.returncode if worker else None,sampling_errors=errors,
           reason=reason,total=dict(wall_s=total_s,samples=len(rows),max_gap_s=max(gaps,default=0),
           peak_mib=max((r['used'] for r in rows),default=None)),phases=stats,paid_calls=0))
    if status=='incomplete':return 1
    with (root/'complete').open('x') as sink:
        sink.write(job+'\n')
    return 0


if __name__=='__main__':
    sys.exit(supervise())

