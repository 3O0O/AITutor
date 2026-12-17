"""Record job-start source bytes independently of benchmark checkpoints."""
import hashlib
import json
import os
from pathlib import Path
import sys

P=Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
H=P/"src/h100_benchmarks"
NATIVE=("audit","formal_v3","epistemic_v3","gate1_v3","p1_public_adapter","longtutor_scripts")
BASE=("tasks.py","run.py","port.py","port_grammar.py","english_edit.py","controls.py","rollout.py",
      "eduardo.py","history.py","wave3_hash.py","wave3_diagnostic.py","wave5_wire.py","wave5_cohort.py")
SCORERS=("score.py","dual_summary.py","eduardo_score.py","lt_comparators.py")


def source_record(harness, args):
    files=[harness/name for name in BASE if (harness/name).is_file()]
    files.extend(H/name for name in SCORERS)
    sources={}
    for folder in NATIVE:
        files.extend((P/"src"/folder).rglob("*.py"))
    for f in sorted(set(files)):
        sources[str(f.relative_to(P/"src"))]=hashlib.sha256(f.read_bytes()).hexdigest()
    checksum=hashlib.sha256(json.dumps(sources,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return dict(job=os. environ["SLURM_JOB_ID"],command=args,implementation=str(harness.relative_to(P)),
                source_bundle_sha256=checksum,source_files=sources)


if __name__=="__main__":
    rec=source_record(Path(sys.argv[1]),sys.argv[2:])
    root=P/"outputs/wave5-provenance"
    root.mkdir(parents=True,exist_ok=True)
    key=rec["job"]
    assert key.isdigit()
    dest=root/(key+".json")
    if dest.exists():
        if json.loads(dest.read_bytes())!=rec:
            raise RuntimeError("source changed on job requeue")
    else:
        tmp=dest.with_suffix(".partial")
        tmp.write_text(json.dumps(rec,sort_keys=True,indent=2))
        tmp.replace(dest)
