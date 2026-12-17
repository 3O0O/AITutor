"""Replay stored blind-compiler responses through the native LongTutor verifier."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import sys


def main(folder, index):
    from audit.v3_vceg.v3.gate1_v3 import flat_math_v3 as native

    source = folder / f"{index:02d}.json"
    row = json.loads(source.read_bytes())
    assert row["track"] == "lt" and row["pinned_anchor"]
    wires = {
        call["stage"].split(row["key"] + "/", 1)[1]: call["compiler_wire"]
        for call in row["calls"] if "compiler_wire" in call
    }
    results = []
    for part, stem in (("target", row["public_problem"]), ("anchor", row["pinned_anchor"])):
        for label, attempts in row[part + "_attempts"].items():
            system = native.DECLARATIVE if label == "primary" else native.RELATIONAL
            _, _, replay = native._side(lambda key, *_: wires[key], part, label, system, stem, None)
            assert replay == attempts, (part, label, replay, attempts)
            results.append(dict(part=part, side=label, trace=replay))

    dest = folder / f"lt{index:02d}-solver-replay.json"
    result = dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                  platform=platform.system(), python=platform.python_version(),
                  allocation=os.getenv("SLURM_JOB_ID"), sides=results)
    tmp = dest.with_suffix(".partial")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2))
    tmp.replace(dest)
    print(dest, len(results), "blind compiler traces reproduced")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("index", type=int)
    args = parser.parse_args()
    harness = Path(__file__).resolve().parent
    project_root = harness.parents[3] if harness.parent.name == "v3" else harness.parent
    sys.path.insert(0, str(project_root))
    if sys.version_info < (3, 11):
        # Import the production compatibility shim before loading the native verifier.
        import port
    main(args.folder, args.index)
