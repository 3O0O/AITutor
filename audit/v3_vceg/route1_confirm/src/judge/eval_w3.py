"""Task B only. The worker receives the same blind interface as W3."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import time


def validate(items, nfamilies):
    assert isinstance(items, list) and len(items) == 6 * nfamilies
    assert len({x["id"] for x in items}) == len(items)
    families, orders = Counter(), Counter()
    for item in items:
        assert set(item) == {"id", "problem", "student", "candidates"}
        problem, student = item["problem"], item["student"]
        assert isinstance(item["candidates"], list)
        a, b = item["candidates"]
        assert all(isinstance(s, str) for s in (problem, student, a, b))
        families[problem] += 1
        orders[problem, student, a, b] += 1
    assert len(families) == nfamilies and set(families.values()) == {6}
    assert all(orders[p, s, b, a] == n for (p, s, a, b), n in orders.items())


def main():
    import torch
    import transformers
    role, root = sys.argv[1], Path(sys.argv[2])
    cfg = json.loads(Path("stage.json").read_bytes())
    start = time.time()
    raw = Path("inputs.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == cfg["input"] and cfg["roles"] == [role] == ["qwen"]
    assert cfg["task"] == "B" and cfg["partition"] == "gpu"
    items = json.loads(raw)
    validate(items, cfg["nfamilies"])
    gpu = torch.cuda.get_device_properties(0)
    assert torch.cuda.device_count() == 1 and "H100" in gpu.name and gpu.total_memory >= 75 * 2**30
    assert torch.__version__ == "2.6.0+cu124" and transformers.__version__ == "4.51.3"
    from structured import evaluate
    data = evaluate(items, cfg["task"], role, root)
    data["record"] = dict(input=cfg["input"], task=cfg["task"], role=role, gpu=gpu.name,
                          seconds=time.time()-start, job=os. environ["SLURM_JOB_ID"],
                          torch=torch.__version__, transformers=transformers.__version__)
    with Path("outputs/qwen.json").open("x") as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
