import json
import os
import platform
from importlib import metadata
from pathlib import Path
import torch
import sympy
import z3
from transformers import AutoTokenizer, AutoModelForCausalLM

p = Path.cwd()
versions = {"python": platform.python_version(),"job":os. environ["SLURM_JOB_ID"]}
for package in ("torch", "transformers", "sympy", "z3-solver", "vllm", "pyarrow"):
    try:
        versions[package] = metadata.version(package)
    except metadata.PackageNotFoundError:
        versions[package] = None
m = p / "models/Qwen2.5-7B-Instruct"
tok = AutoTokenizer.from_pretrained(m, local_files_only=True, padding_side="left")
model = (
    AutoModelForCausalLM.from_pretrained(
        m, local_files_only=True, torch_dtype=torch.bfloat16
    )
    .eval()
    .to("cuda")
)
x = tok([f"What is {n} + 1?" for n in range(5)], return_tensors="pt", padding=True).to(
    "cuda"
)
y = model.generate(**x, do_sample=False, max_new_tokens=8)
assert len(y) == 5 and y.shape[1] > x.input_ids.shape[1]
import transformers

versions.update(
    gpu=torch.cuda.get_device_name(0),
    cuda_mem_peak=torch.cuda.max_memory_allocated(),
    qwen35=hasattr(transformers, "Qwen3_5ForConditionalGeneration"),
    rows=len(y),
)
print(json.dumps(versions))
(p / "outputs" / "canary.json").write_text(json.dumps(versions, indent=2))
