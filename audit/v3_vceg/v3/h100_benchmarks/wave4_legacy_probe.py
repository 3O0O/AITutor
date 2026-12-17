"""Bounded replay of the archived first Math-compiler call from job 112863, on Slurm."""
import faulthandler
import json
import os
from pathlib import Path
import sys
import signal
import time


def main():
    project=Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
    archive=project/"outputs/wave3-diagnostics/112863"
    sys.path.insert(0,str(archive/"legacy-harness"))
    from port import LocalTransport,dependencies
    from run import Engine
    dependencies()
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import compile_pair
    source=json.loads((archive/"00.json").read_bytes())
    model="Qwen2.5-Math-7B-Instruct"
    os. environ["WAVE3_BLIND_COMPILER"]=model
    engine=Engine(model)
    print("legacy_model_ready",flush=True)
    tokens=[]
    def progress(_model,args,kwargs):
        ids=kwargs.get("input_ids")
        if ids is None and args:
            ids=args[0]
        if ids is None or ids.numel()!=1:
            return
        tokens.append(int(ids.item()))
        if len(tokens)%128==0:
            from collections import Counter
            top=Counter(tokens).most_common(2)
            print("legacy_decode",len(tokens),round(time.monotonic()-started,2),
                  json.dumps([(engine.tokenizer.decode([t]),n) for t,n in top],ensure_ascii=True),
                  json.dumps(engine.tokenizer.decode(tokens[-12:]),ensure_ascii=True),flush=True)
    handle=engine.model.register_forward_pre_hook(progress,with_kwargs=True)
    faulthandler.register(signal.SIGUSR1)
    faulthandler.dump_traceback_later(12,repeat=True)
    transport=LocalTransport(engine)
    started=time.monotonic()
    def ask(key,system,packet):
        tokens.clear()
        print("legacy_call_start",key,time.monotonic()-started,flush=True)
        try:
            return transport.ask(key,model,system,packet)
        finally:
            print("legacy_call_end",key,time.monotonic()-started,transport.log[-1:] or [],flush=True)
    try:
        result=compile_pair(ask,"target",source["public_problem"])
        print("legacy_alignment",result["alignment"]["status"],flush=True)
    finally:
        print("legacy_compiler_seconds",time.monotonic()-started,flush=True)
        handle.remove()
        faulthandler.cancel_dump_traceback_later()


if __name__=="__main__":
    main()
