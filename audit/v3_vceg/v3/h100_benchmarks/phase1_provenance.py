"""Recheck release evidence and installed prompts. Remote commands read files only."""
import hashlib
import json
from pathlib import Path
import subprocess
from phase1_score import BUILD, BUNDLE, require
from phase1_sync import H, E, HELPER, R, AUDIT, sha
from wave17_build import manifest, sources
from wave3_hash import code_hash


def check():
    old = json.loads((H/"wave17-tested-build.json").read_bytes())["manifest"]
    current = manifest()
    require(len(old["files"]) == 27 and old["code"] == BUILD, "previous build")
    changes = [k for k, v in old["files"].items() if current["files"][k] != v]
    require(set(changes) == {"tasks.py", "controls.py", "run.py"}, "unexpected overlay changes")
    selected = {
        "epistemic_v3": "discourse_rewriter evidence_ledger value_and_risk_gate whole_text_auditor",
        "formal_v3": "dag_solution_graph dual_align_v3 sandbox_solver subgraph_transfer transfer_verify_v3 work_left_guard",
        "gate1_v3": "bridge flat_math_v3 rewrite_gen_v3",
        "p1_public_adapter": "p1_arms",
    }
    deps = {}
    for group, names in selected.items():
        for name in names.split():
            folder = "p1_supply_24" if group == "p1_public_adapter" else group
            deps[f"{group}/{name}.py"] = sha(H.parent/folder/(name+".py"))
    require(len(deps) == 14, "dependency count")
    code = (H / "tasks.py").read_bytes()
    program = r'''
import sys, json, hashlib, platform, yaml, jinja2
from pathlib import Path
root=Path.cwd()
src=root/"src/h100_benchmarks"
sys.path.insert(0,str(src))
import tasks
def digest(content):
    return hashlib.sha256(content).hexdigest()
d=json.load(sys.stdin)
plan=json.loads(Path(d["manifest"]).read_bytes())
assert plan["release"]==d["old"]["code"]
for job in plan["jobs"]:
    p=root/"outputs/wave5-provenance"/(job["job"]+".json")
    data=p.read_bytes()
    assert digest(data)==job["manifest_sha256"]
    info=json.loads(data)
    files=info["source_files"]
    assert info["source_bundle_sha256"]==digest(json.dumps(files,sort_keys=True,separators=(",",":")).encode())==d["bundle"]
    assert all(files[k]==v for k,v in d["deps"].items())
    # wave5_provenance.BASE includes exactly 13 overlay paths. The remaining
    # components were bound by the ordered build, not independently logged.
    recorded={k.split("/")[-1]:v for k,v in files.items()
              if k.startswith("wave5-releases/"+plan["release"]+"/")}
    expected="controls.py eduardo.py english_edit.py history.py port.py port_grammar.py rollout.py run.py tasks.py wave3_diagnostic.py wave3_hash.py wave5_cohort.py wave5_wire.py".split()
    assert recorded=={k:d["old"]["files"][k] for k in expected}
assert Path(tasks.__file__).resolve()==src/"tasks.py"
assert digest((src/"tasks.py").read_bytes())==d["old"]["files"]["tasks.py"]
scope={"__name__":"patched_tasks"}
exec(compile(d["new"],"local_tasks.py","exec"),scope)
fields="answer solution label gold_label teacher reference reference_answer reference_solution gold target history grader_private".split()
original=scope["mtb_prompt"]
def mutate(template, name, row, shots):
    return original(template, name, dict(row, **dict.fromkeys(fields, "HIDDEN_MUTATION")), shots)
streams=[hashlib.sha256() for _ in range(3)]
configs={}
seen=set()
for name,n in tasks.COUNTS.items():
    args=(root/"data/MathTutorBench",root/"data/mathtutorbench",name)
    configs[name]=digest((args[0]/"configs"/(name+".yaml")).read_bytes())
    live=list(tasks.mtb(*args))
    scope["mtb_prompt"]=original
    patched=list(scope["mtb"](*args))
    scope["mtb_prompt"]=mutate
    changed=list(scope["mtb"](*args))
    assert len(live)==n and live==patched==changed
    for record in live:
        assert record["key"] not in seen
        seen.add(record["key"])
    for stream,records in zip(streams,(live,patched,changed)):
        for record in records:
            line=json.dumps([record["key"],record["prompt"]],ensure_ascii=False,separators=(",",":"))
            stream.update((line+"\n").encode())
assert len(seen)==10602 and len({x.hexdigest() for x in streams})==1
print(json.dumps(dict(prompt_streams=dict(zip(("original","patched","mutated"),[s.hexdigest() for s in streams])),
                      logged_release_files=recorded,
                      prior_sources={name:(src/name).read_text() for name in d["changes"]},
                      task_counts=tasks.COUNTS,configs=configs,mutations=fields,
                      python=platform.python_version(),jinja2=jinja2.__version__,pyyaml=yaml.__version__,
                      verified_job_manifests=len(plan["jobs"]),unique_keys=len(seen),
                      standalone_eduardo=digest((src/"eduardo.py").read_bytes()),
                      eduardo_score=digest((src/"eduardo_score.py").read_bytes()),
                      wave_launcher=digest((src/"wave.sbatch").read_bytes()))))
'''
    args = dict(old=old, new=code.decode(), deps=deps, bundle=BUNDLE, changes=changes,
                manifest=str(AUDIT/"preflight.json"))
    subprocess.run([HELPER, "ensure", "slurm"], check=True)
    out = subprocess.run([HELPER, "exec", "slurm", "--", "bash", "-c",
                          'cd "$1" && exec .venv/bin/python -IB -c "$2"', "bash", str(R), program],
                         input=json.dumps(args).encode(), stdout=subprocess.PIPE, check=True)
    verified = json.loads(out.stdout)
    reconstructed = sources()
    reconstructed.update({k:v.encode() for k,v in verified.pop("prior_sources").items()})
    require({k:hashlib.sha256(v).hexdigest() for k,v in reconstructed.items()} == old["files"],
            "individual file mismatch")
    require(hashlib.sha256(b"".join(reconstructed.values())).hexdigest() == BUILD,
            "old ordered release digest")
    verified.update(old=old, local=current, local_wave3=code_hash(), changes=changes,
                    matched_dependencies=deps, script_sha256=sha(Path(__file__)))
    (E/"provenance.json").write_text(json.dumps(verified, indent=2)+"\n")
    print(verified["prompt_streams"], verified["verified_job_manifests"], changes, current["code"], code_hash())


if __name__ == "__main__":
    check()
