"""Validate the blind stage and launch one worker with sealed Qwen shards."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import modelrun


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    cfg = json.loads(Path("stage.json").read_bytes())
    assert cfg["stage"] == Path.cwd().name and cfg["input"] == sha("inputs.json")
    assert cfg["stage"] in {"j0", "j1", "j2", "j3", "j4"}
    assert cfg["task"] == "B" and cfg["partition"] == "gpu" and cfg["roles"] == ["qwen"]
    assert type(cfg["nfamilies"]) is int and cfg["nfamilies"] > 0 and cfg["nfamilies"] % 8 == 0
    source = Path(json.loads(Path("models.json").read_bytes())["qwen"])
    shards = sorted(source.glob("*.safetensors"))
    assert shards == sorted(map(Path, modelrun.WEIGHTS)) and len(shards) == 17
    print("START", "qwen", time.time(), flush=True)
    path, fds = modelrun.stage_memory(source, shards)
    try:
        subprocess.run([sys.executable, "-Bu", "eval_w3.py", "qwen", path],
                       check=True, pass_fds=fds)
    finally:
        for fd in fds:
            os.close(fd)
    print("DONE", "qwen", time.time(), flush=True)
    assert {x.name for x in Path("outputs").iterdir()} == {"qwen.json"}
    with open("run_record.json", "x") as stream:
        json.dump(dict(stage=cfg["stage"], job=os. environ["SLURM_JOB_ID"],
                       bundle=sha("stage.sha256")), stream)


if __name__ == "__main__":
    main()
