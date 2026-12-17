"""Admit only the registered Wave 2 diagnostic roles on a full H100."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import modelrun
from formal import run

MODELS = modelrun.MODELS
STAGES = {"j" + role: (role,) for role in MODELS}
STAGES.update(jrm=("prm", "native", "lrec"), jold=("native", "lrec"))
FIELDS = {"stage", "models", "items_sha256", "wall_s", "prior"}


def validate(cfg, stage):
    check = run.check
    check(type(cfg) is dict and set(cfg) == FIELDS, "unexpected stage fields")
    check(cfg["stage"] == stage and stage in STAGES, "wrong stage")
    roles = STAGES[stage]
    check(cfg["models"] == {role: MODELS[role] for role in roles}, "unregistered model or group")
    check(isinstance(cfg["items_sha256"], str) and
          re.fullmatch("[0-9a-f]{64}", cfg["items_sha256"]), "invalid SHA")
    wall, prior = cfg["wall_s"], cfg["prior"]
    check(type(wall) is int and wall > 0 and type(prior) is int and
          0 <= prior <= 1980 - wall, "Wave 2 budget")
    return roles


def main():
    run.check(__debug__ and re.fullmatch(r"[0-9]+", os. environ.get("SLURM_JOB_ID", "")),
              "expected Slurm job with assertions enabled")
    cfg = json.loads(Path("stage.json").read_bytes(), object_pairs_hook=run.unique_fields)
    roles = validate(cfg, Path.cwd().name)
    run.check(cfg["items_sha256"] + "  inputs.json" in Path("stage.sha256").read_text().splitlines(),
              "input manifest mismatch")
    subprocess.run(["/usr/bin/sha256sum", "--quiet", "-c", "stage.sha256"], check=True)
    # Release the probe CUDA context before starting model workers.
    subprocess.run([sys.executable, "-B", "-c", """
import torch
assert torch.cuda.device_count() == 1
gpu = torch.cuda.get_device_properties(0)
assert 'H100' in gpu.name and 'MIG' not in gpu.name and gpu.total_memory >= 75 * 2**30
"""], check=True)
    for role in roles:
        source = Path(MODELS[role])
        shards = sorted(source.glob("*.safetensors"))
        expected = sorted(Path(p) for p in modelrun.WEIGHTS if Path(p).parent == source)
        run.check(shards == expected and len(shards) ==
                  {"mistral": 10, "llama": 4, "prm": 4, "native": 2, "lrec": 1}[role],
                  "weight inventory mismatch")
        print("BEGIN", role, time.time(), flush=True)
        model, fds = modelrun.stage_memory(source, shards)
        try:
            print("WEIGHTS_PAGED", role, time.time(), flush=True)
            subprocess.run([sys.executable, "-Bu", "formal/run.py", role, model, "inputs.json",
                            f"outputs/{role}.json", "--items-sha256", cfg["items_sha256"]],
                           check=True, pass_fds=fds)
        finally:
            for fd in fds:
                os.close(fd)
        print("DONE", role, time.time(), flush=True)


if __name__ == "__main__":
    main()
