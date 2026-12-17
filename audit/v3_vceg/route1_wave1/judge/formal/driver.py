"""Admit one prequalified formal model on a full H100. Runs from the staged root."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import modelrun
from formal import run

MODELS = {
    "qwen": "<MODEL_ROOT>/Qwen3-32B",
    "mistral": "<CLUSTER_DATA_ROOT>/projects/acl-route1-models/Mistral-Small-24B-Instruct-2501",
    "llama": "<MODEL_ROOT>/Llama-3.1-8B-Instruct",
}
FIELDS = {"stage", "role", "model", "items_sha256", "qualified", "wall_s", "prior"}


def validate(cfg, stage):
    check = run.check
    check(type(cfg) is dict and set(cfg) == FIELDS, "unexpected stage fields")
    check(cfg["stage"] == stage and re.fullmatch(r"f[a-z0-9]+", stage), "wrong stage")
    role = cfg["role"]
    check(role in MODELS and cfg["model"] == MODELS[role], "unregistered model")
    check(isinstance(cfg["qualified"], list), "expected explicit arm list")
    arms = run.qualified(role, cfg["qualified"])
    check(re.fullmatch("[0-9a-f]{64}", cfg["items_sha256"]), "invalid SHA")
    wall, prior = cfg["wall_s"], cfg["prior"]
    check(type(wall) is int and 0 < wall <= 1200 and type(prior) is int and
          0 <= prior <= 4320 - wall, "Wave 1 budget")
    return arms


def main():
    run.check(__debug__ and re.fullmatch(r"[0-9]+", os. environ.get("SLURM_JOB_ID", "")),
              "expected Slurm job with assertions enabled")
    cfg = json.loads(Path("stage.json").read_bytes(), object_pairs_hook=run.unique_fields)
    arms = validate(cfg, Path.cwd().name)
    role = cfg["role"]
    source = Path(cfg["model"])
    shards = sorted(source.glob("model-*.safetensors"))
    expected = sorted(Path(p) for p in modelrun.WEIGHTS if Path(p).parent == source)
    run.check(shards == expected and len(shards) == {"qwen": 17, "mistral": 10, "llama": 4}[role],
              "weight inventory mismatch")
    # Probe in a short-lived process to release its CUDA context before loading vLLM.
    subprocess.run([sys.executable, "-B", "-c", """
import torch
assert torch.cuda.device_count() == 1
gpu = torch.cuda.get_device_properties(0)
assert 'H100' in gpu.name and 'MIG' not in gpu.name and gpu.total_memory >= 75 * 2**30
"""], check=True)
    subprocess.run(["/usr/bin/sha256sum", "--quiet", "-c", "stage.sha256"], check=True)
    run.check(cfg["items_sha256"] + "  inputs.json" in Path("stage.sha256").read_text().splitlines(),
              "input manifest mismatch")
    print("BEGIN", role, time.time(), flush=True)
    model, fds = modelrun.stage_memory(source, shards)
    try:
        print("WEIGHTS_PAGED", role, time.time(), flush=True)
        subprocess.run([sys.executable, "-Bu", "formal/run.py", role, model, "inputs.json",
                        f"outputs/{role}.json", "--items-sha256", cfg["items_sha256"],
                        "--qualified", *arms], check=True, pass_fds=fds)
    finally:
        for fd in fds:
            os.close(fd)
    print("DONE", role, time.time(), flush=True)


if __name__ == "__main__":
    main()
