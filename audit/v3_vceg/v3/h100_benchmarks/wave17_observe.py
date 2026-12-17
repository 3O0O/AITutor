"""Record native solver results without changing the measured release or its outputs."""
import functools
import hashlib
import json
import os
from pathlib import Path
import sys

def main():
    release = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(release))
    import torch
    import wave3_diagnostic as diagnostic
    assert diagnostic.code_hash() == release.name
    out = diagnostic.P / "outputs/wave6-diagnostics" / os. environ["SLURM_JOB_ID"]
    out.mkdir(parents=True, exist_ok=True)
    evidence = out / "wave17-solvers.jsonl"
    with evidence.open("x") as log:
        def observed(fn):
            @functools.wraps(fn)
            def capture(engine, episode, *args, **kwargs):
                result = fn(engine, episode, *args, **kwargs)
                pairs = {}
                for role in ("target","anchor"):
                    native = result["formal"].get(role)
                    if native:
                        pairs[role] = {"alignment":native["alignment"],
                                       "compilation_attempts":native["compilation_attempts"],
                                       "primary":native.get("primary"),"independent":native.get("independent")}
                replay={}
                if "anchor" in pairs:
                    final=result["releases"][diagnostic.dependencies().FULL]
                    if final["decision"]=="edit":
                        replay={field:final[field] for field in ("ledger","script","projected_work","edit_receipt")}
                stem = episode["target_question_public"]["stem"]
                log.write(json.dumps(dict(key=episode["current_qid"],stem_sha256=hashlib.sha256(stem.encode()).hexdigest(),
                                          pairs=pairs,historical_replay=replay),ensure_ascii=False,default=str)+"\n")
                log.flush()
                return result
            return capture
        diagnostic.current_release = observed(diagnostic.current_release)
        diagnostic.historical_controller = observed(diagnostic.historical_controller)
        torch.manual_seed(42)
        diagnostic.run()

if __name__ == "__main__":
    main()
