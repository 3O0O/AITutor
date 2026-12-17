"""Score five real held-out dialogue candidates with both local RMs in debug."""

import gc
import itertools
import json
from pathlib import Path
import torch
from tasks import mtb
from run import Engine, P, visible_hint
from port import dependencies, episode, release
from score import reward


def main():
    engine = Engine("Qwen2.5-7B-Instruct")
    data = list(
        itertools.islice(
            mtb(
                P / "data/MathTutorBench",
                P / "data/mathtutorbench",
                "scaffolding_generation",
            ),
            5,
        )
    )
    gen = engine.generate([engine.prompt(r) for r in data], 128, data[0]["stop"])
    for r, g in zip(data, gen):
        r.update(g)
        r["text"] = visible_hint(r["text"], engine.tokenizer)
    row = data[0]
    ep = episode(row["key"], row["key"], row["key"], row["score_context"]["question"])
    receipt = release(engine, ep, row["text"], cap=8192 - row["output_tokens"])
    arm = receipt["releases"][dependencies().FULL]
    assert arm["hint"] == row["text"] and arm["decision"] == "abstain"
    (P / "outputs/port-canary.json").write_text(json.dumps(dict(
        key=row["key"], calls=len(receipt["local_calls"]), decision=arm["decision"],
        reason=arm["reason"], hint_sha256=arm["hint_sha256"],
    ), indent=2))
    # The telemetry worker holds the engine object. Drop CUDA weights explicitly.
    del engine.model
    gc.collect()
    torch.cuda.empty_cache()
    out = P / "outputs/canaries/dual-rm"
    out.mkdir(parents=True, exist_ok=True)
    scores = {}
    for name in ("native", "lrec"):
        scores[name] = reward(data, out, name)["scaffolding_generation/full"]
        assert scores[name]["n"] == 5
        gc.collect()
        torch.cuda.empty_cache()
    (P / "outputs/rm-canary.json").write_text(json.dumps(scores, indent=2))
    print(json.dumps(scores))


if __name__ == "__main__":
    main()
