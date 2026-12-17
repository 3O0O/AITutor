"""Abort only our child on invalid hardware, unsafe utilization or wall-time limit."""
import ctypes,uuid,json,time,subprocess,sys,os,signal
from collections import deque
from pathlib import Path
def device():
    lib=ctypes.CDLL('libcuda.so.1')
    count,ordinal=ctypes.c_int(),ctypes.c_int()
    uid=(ctypes.c_ubyte*16)()
    if (lib.cuInit(0) or lib.cuDeviceGetCount(ctypes.byref(count)) or count.value!=1
        or lib.cuDeviceGet(ctypes.byref(ordinal),0) or lib.cuDeviceGetUuid_v2(ctypes.byref(uid),ordinal)):
        raise RuntimeError('CUDA device count/identity')
    return 'GPU-'+str(uuid.UUID(bytes=bytes(uid)))
def sample(uid):
    rec=subprocess.check_output(['nvidia-smi','-i',uid,'--query-gpu=uuid,name,memory.total,memory.used,utilization.gpu',
                                '--format=csv,noheader,nounits'],text=True,timeout=4)
    seen,name,total,mem,util=map(str.strip,rec.strip().split(','))
    if seen!=uid or 'H100' not in name or int(total)<80000 or not 0<=int(util)<=100 or not 0<=int(mem)<=int(total):
        raise RuntimeError('device or measurement mismatch')
    return int(mem),int(util)
def guard(age,mem,rolling):
    if age>=5340: raise TimeoutError('allocation ending')
    if age>=3500 and (mem<24576 or rolling<=50):
        raise RuntimeError('long-job utilization margin insufficient')
def main():
    start=int(os. environ.get('SLURM_JOB_START_TIME',0)) or int(os. environ['SLURM_JOB_END_TIME'])-5400
    if not -1<=time.time()-start<1800:raise RuntimeError('allocation clock')
    uid=device()
    sample(uid)
    history=deque()
    worker=subprocess.Popen([sys.executable,'-I','-B','-u','stage1/generate_h100.py'],start_new_session=True)
    try:
        with Path('logs/gpu.jsonl').open('x',buffering=1) as log:
            while worker.poll() is None:
                mem,util=sample(uid)
                age=time.time()-start
                if history and age-history[-1][0]>8:raise RuntimeError('telemetry gap')
                history.append((age,util))
                while history[0][0]<age-1800: history.popleft()
                rolling=sum(x[1] for x in history)/len(history)
                log.write(json.dumps(dict(uuid=uid,elapsed=age,mib=mem,util=util,rolling=rolling))+'\n')
                # A finished worker can release CUDA before Python exits.
                if worker.poll() is not None: break
                if age<5330 and Path('external/run/summary.json').is_file():
                    worker.wait(timeout=8)
                    break
                guard(age,mem,rolling)
                try:worker.wait(timeout=1)
                except subprocess.TimeoutExpired:pass
        if worker.returncode:raise RuntimeError('worker failed')
        if not Path('external/run/summary.json').is_file():raise RuntimeError('no summary')
    finally:
        if worker.poll() is None:
            try:os.killpg(worker.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:worker.wait(timeout=8)
            except subprocess.TimeoutExpired:
                os.killpg(worker.pid,signal.SIGKILL)
                worker.wait()
if __name__=='__main__':main()
