"""Verify all three Qwen3.5 checkpoints sequentially on the allocated device."""
import argparse
import json
import os
import subprocess
import sys
from importlib import metadata
from run import Engine, P

MODELS = ("Omni-Edu-4B", "Omni-Edu-9B", "Eduardo-4b")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=MODELS)
    args = parser.parse_args()
    if args.model:
        engine = Engine(args.model)
        prompt = engine.prompt({"messages": [{"role": "user", "content": "Reply with the number for two plus two."}]})
        result = engine.generate([prompt], 64, [])[0]
        if not result["text"]:
            raise ValueError("empty visible response for "+args.model)
        print("MODEL_RECEIPT "+json.dumps(dict(model=args.model,window=engine.window,
                                               generated_tokens=result["output_tokens"])), flush=True)
        return
    receipts = []
    for model in MODELS:
        # A process per checkpoint releases CUDA memory and its telemetry worker.
        output = subprocess.check_output([sys.executable, "-Bu", __file__, "--model", model], text=True)
        print(output, end="", flush=True)
        receipts.append(json.loads(next(line.removeprefix("MODEL_RECEIPT ") for line in output.splitlines() if line.startswith("MODEL_RECEIPT "))))
    out = dict(job=os. environ["SLURM_JOB_ID"], models=receipts, versions={
        k:metadata.version(k) for k in ("torch","transformers","sympy","z3-solver")})
    path = P/"outputs/omni-canary.json"
    temp = path.with_suffix(".partial")
    temp.write_text(json.dumps(out, indent=2))
    temp.replace(path)


if __name__ == "__main__":
    main()
