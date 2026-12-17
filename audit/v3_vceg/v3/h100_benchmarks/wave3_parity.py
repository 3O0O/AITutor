"""Measure matched greedy outputs and wall time across two isolated environments."""
import hashlib
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from run import Engine, P
from tasks import mtb

Q = "Qwen2.5-7B-Instruct"
OUT = P / "outputs"
CAP = 96


def write(path, record):
    tmp = path.with_suffix(".partial")
    tmp.write_text(json.dumps(record, indent=2))
    tmp.replace(path)


def worker(kind, path):
    import torch
    samples = list(itertools.islice(mtb(P/"data/MathTutorBench", P/"data/mathtutorbench", "problem_solving"), 10))
    assert all(not r["chat"] and r["stop"] == samples[0]["stop"] for r in samples)
    prompts = [r["prompt"] for r in samples]
    stop = samples[0]["stop"]
    if kind == "hf":
        engine = Engine(Q)
        def evaluate(p):
            return [r["text"] for r in engine.generate(p, CAP, stop)]
    else:
        from vllm import LLM, SamplingParams
        model = str(P/"models"/Q)
        engine = LLM(model=model, tokenizer=model, dtype="bfloat16", gpu_memory_utilization=0.75,
                     max_model_len=4096, enforce_eager=True, seed=42)
        params = SamplingParams(temperature=0, max_tokens=CAP, stop=stop, seed=42)
        def evaluate(p):
            return [r.outputs[0].text.strip() for r in engine.generate(p, params, use_tqdm=False)]
    evaluate(prompts[:1])
    torch.cuda.synchronize()
    start = time.monotonic()
    outputs = evaluate(prompts)
    torch.cuda.synchronize()
    duration = time.monotonic() - start
    free, total = torch.cuda.mem_get_info()
    digest = lambda s: hashlib.sha256(s.encode()).hexdigest()
    write(path, dict(keys=[r["key"] for r in samples], prompt_hashes=list(map(digest,prompts)),
                     visible_hashes=list(map(digest,outputs)), seconds=duration,
                     used_mib_after=(total-free)//2**20, capacity_mib=total//2**20,
                     device=torch.cuda.get_device_name(0),max_tokens=CAP))


def main():
    job = os. environ["SLURM_JOB_ID"]
    root = OUT/"wave3-diagnostics"/job
    result = dict(job=job, production_engine="transformers", model=Q,greedy_rows=10)
    for kind, env in (("hf",".venv"),("vllm",".venv-vllm")):
        path = root/(kind+"-parity.json")
        child_env = dict(os. environ,VLLM_WORKER_MULTIPROC_METHOD="spawn",VLLM_NO_USAGE_STATS="1",DO_NOT_TRACK="1",
                         TRITON_CACHE_DIR=str(OUT/"cache/triton"),TORCHINDUCTOR_CACHE_DIR=str(OUT/"cache/inductor"),
                         VLLM_CACHE_ROOT=str(OUT/"cache/vllm"),VLLM_CONFIG_ROOT=str(OUT/"cache/vllm-config"))
        if kind=="vllm":
            wheel = P/"data/wave3-parity-wheels/setuptools-75.8.2-py3-none-any.whl"
            expected="558e47c15f1811c1fa7adbd0096669bf76c1d3f433f58324df69f3f5ecac4e8f"
            assert hashlib.sha256(wheel.read_bytes()).hexdigest()==expected
            site=root/"parity-packages"
            install=subprocess.run([str(P/env/"bin/python"),"-m","pip","--isolated","install","--no-cache-dir","--no-deps",
                                    "--no-index","--no-compile","--target",str(site),str(wheel)],env=child_env)
            if install.returncode:
                result["failure"]=dict(engine=kind,stage="offline wheel setup",exit_code=install.returncode)
                break
            child_env["PYTHONPATH"]=str(site)+os.pathsep+child_env.get("PYTHONPATH","")
        rc = subprocess.run([str(P/env/"bin/python"), "-Bu", __file__,kind,str(path)],env=child_env).returncode
        if rc:
            result["failure"] = dict(engine=kind,exit_code=rc)
            break
        result[kind] = json.loads(path.read_bytes())
    if "vllm" in result:
        a,b=result["hf"],result["vllm"]
        assert a["keys"]==b["keys"] and a["prompt_hashes"]==b["prompt_hashes"]
        result["exact_visible_matches"]=sum(x==y for x,y in zip(a["visible_hashes"],b["visible_hashes"]))
        result["hub_to_vllm_speedup"]=a["seconds"]/b["seconds"]
    write(root/"parity.json",result)
    write(OUT/"wave3-vllm-parity.json",result)


if __name__=="__main__":
    if len(sys.argv)>1:
        worker(sys.argv[1],Path(sys.argv[2]))
    else:
        main()
