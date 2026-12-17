"""One allocation. Use a fresh interpreter and CUDA context per independent workload."""
import ctypes
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import threading
import time
import uuid

root=Path(os. environ["STAGE0"])
job=os. environ["SLURM_JOB_ID"]
summary=root/"summary"
plan=[
    ("A","mtb",".venv","mtb_gpu.py",[]),
    ("B","json",".venv-vllm","lt_b.py",["json"]),
    ("B","judge",".venv-omni","lt_b.py",["judge"]),
    ("C","edu_E",".venv-omni","edu_gpu.py",["E"]),
    ("C","edu_TR",".venv","edu_gpu.py",["TR"]),
]


def gpu_uuid():
    driver=ctypes.CDLL("libcuda.so.1")
    device=ctypes.c_int()
    raw=(ctypes.c_ubyte*16)()
    count=ctypes.c_int()
    if (driver.cuInit(0) or driver.cuDeviceGetCount(ctypes.byref(count)) or count.value!=1
        or driver.cuDeviceGet(ctypes.byref(device),0)
        or driver.cuDeviceGetUuid_v2(ctypes.byref(raw),device)):
        raise RuntimeError("Expected exactly one GPU and a resolvable CUDA driver UUID")
    return "GPU-"+str(uuid.UUID(bytes=bytes(raw)))


def write(path,data):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,indent=2)+"\n")
    tmp.replace(path)


def sample():
    raw=subprocess.check_output(["nvidia-smi","-i",gpu,"--query-gpu=uuid,name,memory.total,memory.used,utilization.gpu",
                                 "--format=csv,noheader,nounits"],text=True,timeout=8)
    uid,name,total,used,util=map(str.strip,raw.strip().split(","))
    assert gpu==uid and "H100" in name and int(total)>80000
    return dict(elapsed=time.monotonic()-zero,name=name,total=int(total),used=int(used),util=int(util))


def telemetry():
    with (root/"gpu_samples.jsonl").open("x") as out:
        while not stop.is_set():
            start=time.monotonic()
            try:
                row=sample()
                samples.append(row)
                print(json.dumps(row),file=out,flush=True)
            except Exception as ex:
                errors.append([start-zero,type(ex).__name__])
            stop.wait(max(.02,1-(time.monotonic()-start)))


def report(t0,t1):
    # Zero-order hold over irregular sampling times. Busy-equivalent time is a proxy.
    data=[s for s in samples if s["elapsed"]<=t1]
    wall=t1-t0
    slices=[(s,max(0,(data[i+1]["elapsed"] if i+1<len(data) else t1)-max(t0,s["elapsed"])))
            for i,s in enumerate(data)]
    busy=sum(s["util"]*dt/100 for s,dt in slices)
    relevant=[x for x in data if x["elapsed"]>=t0]
    return dict(wall_s=wall,allocated_gpu_s=wall,estimated_busy_s=busy,mean_util_pct=100*busy/wall,
                peak_MiB=max([s["used"] for s in relevant],default=0),samples=len(relevant),
                below_24576_s=sum(dt for s,dt in slices if s["used"]<24576))


if __name__=="__main__":
    zero=time.monotonic()
    (root/"started").mkdir()
    gpu=gpu_uuid()
    samples=[sample()]
    print("ALLOCATED",job,gpu,samples[0],flush=True)
    errors=[]
    stop=threading.Event()
    thread=threading.Thread(target=telemetry,daemon=True)
    thread.start()
    stages={}
    tasks={}
    results=dict(job=job,host=os.uname().nodename,uuid=gpu,model=samples[0]["name"],tasks=tasks,phases=stages)
    for phase in "ABC":
        ts=time.monotonic()-zero
        for group,name,venv,program,args in plan:
            if group!=phase:
                continue
            start=time.monotonic()-zero
            print("BEGIN",name,round(start,2),flush=True)
            (root/"current").write_text(name)
            rc=subprocess.run([venv+"/bin/python","-Bu","option1-code/"+program,*args]).returncode
            end=time.monotonic()-zero
            tasks[name]=dict(rc=rc,start=start,end=end,**report(start,end))
            print("END",name,tasks[name],flush=True)
            write(summary/"gpu.json",results)
        stages[phase]=report(ts,time.monotonic()-zero)
    stop.set()
    thread.join(10)
    duration=time.monotonic()-zero
    rolling=[report(s["elapsed"]-1800,s["elapsed"])["mean_util_pct"] for s in samples if s["elapsed"]>=1800]
    enforced=[s for s in samples if s["elapsed"]>=3600]
    results.update(total=report(0,duration),sampling_errors=errors,
                   min_30min_util=min(rolling,default=None),after_60min_samples=len(enforced),
                   min_30min_after_60=min(rolling[-len(enforced):],default=None) if enforced else None,
                   min_memory_after_60=min((x["used"] for x in enforced),default=None),
                   max_sample_gap_s=max((b["elapsed"]-a["elapsed"] for a,b in zip(samples,samples[1:])),default=None))
    write(summary/"gpu.json",results)
    print("FINISHED",results["total"],flush=True)
    if any(x["rc"] for x in tasks.values()) or not all(s["samples"] for s in stages.values()):
        sys.exit(1)
    (root/"complete").write_text(job+"\n")
    (root/"current").write_text("complete")

