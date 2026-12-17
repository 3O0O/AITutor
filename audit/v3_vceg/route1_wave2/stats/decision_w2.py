"""Offline discovery alpha only. Run with python3 -B decision_w2.py after full release."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
import report_gate as report

HERE = Path(__file__).resolve().parent
WAVE = HERE.parent
PRE = WAVE.parent / "route1_preflight/experiment"
W1 = WAVE.parent / "route1_wave1"
TEACH = W1 / "results/teach"
FROZEN = PRE.parent / "frozen/discovery"
REPLAY = W1 / "stats/discovery.py"
ROSTER = WAVE / "inventory/roster64.json"
RELEASE = WAVE / "logs/full_release.json"
BLOCKS = [f"b{i:02}" for i in range(8)]
PINS = {
    "gate": "35b78477f5b9145993cdf0fcaf5225bddbc639c01be4c6cfebe85571ae254eec",
    "decision": "6aa249fad9d4c8e682ce4a3c84661ceb66cdf76d52507e66c96d3944c7943460",
    "lineage": "044e41bc068ce87e5cc1280bd13a7d445f8b9b7114e1ad092f2872ffa89fb332",
    "package": "74c30779b9dbe014d06d92695ac794e0f89b2e5f4e40b4bad46498c8b3a60d07",
    "probe": "20d49df88cda8b03e497e6354920c4a105f8d81aa381186ecdb94ad1641f052e",
    "worker": "b8fb262e5e1bad05103d3b20294b914381c45c3ad6e8e482ce695cff67dffd65",
}
ANALYSIS = "65f0101e6af8a1f5fd676b19b2bc8b148fa67768778be2b593940aa20805af1f"
TEACH_SEAL = "86df7a5b5e0d10c804b0e5c2bd4c89489d82017b7fcfa9445f7e73f54343a585"
AMENDMENT = "001599b86cc63ff3d6275df19dc446e4ab51233225a3a7f9be992dddf4855399"
check = report.check


def unique(pairs):
    value = dict(pairs)
    check(len(pairs) == len(value), "Duplicate JSON key")
    return value


def plain(path):
    check(path.resolve() == path and path.is_file(), "Missing or redirected file")
    return path


def digest(path):
    h = hashlib.sha256()
    with plain(path).open("rb") as f:
        for part in iter(lambda: f.read(4 << 20), b""):
            h.update(part)
    return h.hexdigest()


def read(path, expected=None):
    raw = plain(path).read_bytes()
    if expected is not None:
        check(hashlib.sha256(raw).hexdigest() == expected, "File changed after seal")
    return json.loads(raw, object_pairs_hook=unique)


def partition(stages):
    layouts = [
        {"probe": BLOCKS[:1], "s1": BLOCKS[1:5], "s2": BLOCKS[5:]},
        {"probe": BLOCKS[:1], "s1": BLOCKS[1:4], "s2": BLOCKS[4:6], "s3": BLOCKS[6:]},
    ]
    check(stages in layouts, "Need all eight discovery blocks in the locked split")
    return layouts[layouts.index(stages)]


def release_status():
    # The release is the first data access. No search, fallback, or prefix scoring.
    seal = digest(RELEASE)
    doc = read(RELEASE, seal)
    check(doc["passed"] is True and type(doc["seconds"]) is int and
          0 < doc["seconds"] <= 2520, "Full release absent or over cap")
    stages = partition(doc["stages"])
    hashes = doc["results_sha256"]
    check(set(hashes) == set(stages) and all(re.fullmatch("[0-9a-f]{64}", h)
          for h in hashes.values()), "Release seal roster")
    return doc, seal


def frozen_code():
    check(__debug__, "Python assertions must be enabled")
    for module, h in PINS.items():
        check(digest(PRE / (module + ".py")) == h, "Preflight module revision")
    check(digest(REPLAY) == ANALYSIS and
          digest(WAVE / "protocol/amendment.sha256") == AMENDMENT, "Protocol revision")
    sys.path.insert(0, str(PRE))
    try:
        import decision, gate, lineage, probe
        for name in ("decision", "gate", "lineage", "probe", "package"):
            check(Path(sys.modules[name].__file__) == PRE / (name + ".py"), "Module path")
        return decision, gate, lineage, probe
    finally:
        sys.path.pop(0)


def manifest(path, name, expected):
    entries = unique([line.split("  ", 1)[::-1]
                      for line in plain(path / name).read_text().splitlines()])
    check(set(entries) == expected, "Unexpected manifest members")
    for item, sha in entries.items():
        check(digest(path / item) == sha, "Manifest mismatch")
    return entries


def files_under(root):
    check(root.resolve() == root and root.is_dir(), "Missing or redirected directory")
    entries = list(root.rglob("*"))
    check(not any(t.is_symlink() for t in entries), "Link in sealed directory")
    return {str(t.relative_to(root.parent)) for t in entries if t.is_file()}


def stage_seal(stage, blocks, expected, probe):
    root = WAVE / "results" / stage
    check(digest(root / "results.sha256") == expected, "Stage outside parent seal")
    outputs = {"outputs/" + b + ".json" for b in blocks}
    inputs = {f"in/{b}/{name}.json" for b in blocks for name in ("history", "alpha")}
    check(files_under(root / "outputs") == outputs and files_under(root / "in") == inputs,
          "Unexpected inputs or outputs")
    items = outputs | {"run_record.json"}
    if stage == "probe":
        items.add("probe_metrics.json")
    stamps = manifest(root, "results.sha256", items)
    common = {"gate.py", "env.sh", "student_prompt.txt",
              "student_final_transfer_prompt.txt", "weights.json"}
    locked = manifest(root, "stage.sha256", common | inputs |
                      {"discovery.sbatch", "stage.json", "worker.py"})
    check(all(digest(PRE / n) == locked[n] for n in common), "Exam settings changed")
    cfg = read(root / "stage.json", locked["stage.json"])
    check(cfg["stage"] == stage and cfg["blocks"] == blocks and cfg["amendment"] == AMENDMENT and
          cfg["upstream"] == {n: digest(TEACH / n) for n in ("stage.sha256", "results.sha256")},
          "Stage lineage")
    limit = cfg["ceiling_seconds"]
    check(type(limit) is int and 0 < limit <= 1740 and limit % 60 == 0, "Wall time")
    # W1 probe limit was 240 s. Reuse its accounting parser with the larger
    # generic ceiling, then apply the Wave 2 limit separately.
    acct = probe.sacct(root / "accounting.psv", "remaining")
    job = plain(WAVE / "logs" / (stage + ".job")).read_text().strip().split(";")[0]
    bundle = digest(root / "stage.sha256")
    check(job == acct["job"] and job not in ("116517", "116521", "116541") and
          acct["seconds"] <= limit and read(root / "run_record.json", stamps["run_record.json"]) ==
          {"job": job, "stage": stage, "bundle": bundle}, "Job accounting or bundle")
    w = (PRE / "worker.py").read_text()
    w = w.replace("cfg['stage']in ['probe','remaining']", "cfg['stage']in ['probe','s1','s2','s3']")
    w = (w[:w.index(" assert 'confirmation' not in cfg")] +
         " assert 'confirmation' not in cfg and cfg['blocks']==" + repr(blocks) +
         " and torch.cuda.get_device_properties(0).total_memory>=75*2**30\n" +
         w[w.index(" engine=student()"):])
    check((root / "worker.py").read_text() == w, "Worker mismatch")
    sbatch = (PRE / "discovery.sbatch.in").read_text().replace("@LIMIT@", "00:%02d:00" % (limit//60))
    sbatch = sbatch.replace("<=2120", "<=2520").replace("if s=='remaining':", "if s!='probe':")
    sbatch = sbatch.replace("#SBATCH --job-name=route1-discovery", "#SBATCH --job-name=w2-" + stage)
    check((root / "discovery.sbatch").read_text() == sbatch, "Batch settings")
    return cfg, dict(acct, bundle=bundle, results_sha256=expected), stamps


def check_accounting(doc, cfgs, jobs):
    stages = partition(doc["stages"])
    spent = jobs["probe"]["seconds"]
    check(len({a["job"] for a in jobs.values()}) == len(stages) and
          sum(a["seconds"] for a in jobs.values()) == doc["seconds"], "Duplicated job or total")
    check(cfgs["probe"]["ceiling_seconds"] == 480 and cfgs["probe"]["spent"] == 0 and
          cfgs["probe"]["probe_data"] is None, "Probe configuration")
    gate = cfgs["s1"]["probe_data"]
    check(gate["passed"] is True and gate["blocks"] == {k:v for k,v in stages.items() if k != "probe"}
          and set(gate["wall_s"]) == set(gate["blocks"]) and spent + sum(gate["wall_s"].values()) <= 2520,
          "Probe release or budget")
    check(gate == read(WAVE / "logs/probe_gate.json") and gate["p"] == spent and
          gate["job"] == jobs["probe"]["job"] and gate["probe_sha"] == jobs["probe"]["results_sha256"] and
          doc["seconds"] <= gate["reserved"] == spent + sum(gate["wall_s"].values()) <= 2460,
          "Probe seal or reserve mismatch")
    for name in stages:
        if name == "probe":
            continue
        cfg = cfgs[name]
        check(cfg["probe_data"] == gate and cfg["ceiling_seconds"] == gate["wall_s"][name] and
              cfg["spent"] == spent, "Shard schedule")
        # flow.go reserves all earlier sibling ceilings before submitting this job.
        spent += cfg["ceiling_seconds"]
    check(spent == gate["reserved"], "Total reservation")


def inputs(b, root):
    check(b in BLOCKS, "Invalid discovery block")
    q = read(FROZEN / b / "source.json")
    check(len(q) == 8 and digest(root / "in" / b / "alpha.json") ==
          read(FROZEN / b / "checkpoint.json")["alpha"], "Alpha input")
    t = TEACH / "outputs" / b
    cold, rooms = read(t / "cold.json"), read(t / "room.json")
    rr = {(m["k"], m["a"], m["t"]): [m["x"]["text"], m["y"]["text"]] for m in rooms}
    check(len(rr) == len(rooms) == 64 and set(cold) == set(q), "Teaching room roster")
    history = {k: {"source": u, "prior": cold[k]["text"],
                   "rooms": {a+str(i): rr[k,a,i] for a in "ABCR" for i in range(2)}}
               for k,u in q.items()}
    check(read(root / "in" / b / "history.json") == history, "Classroom history")
    return sorted(q)


def validate_ids(row, cap):
    check(row["cap"] == cap and type(row["ids"]) is list and len(row["ids"]) <= cap and
          all(type(i) is int and i >= 0 for i in row["ids"]) and
          row["finish"] in ("stop", "length") and type(row["n_in"]) is int and
          0 < row["n_in"] <= 6144-cap and re.fullmatch("[a-f0-9]{64}", row["input_sha"]),
          "Invalid token IDs or sampling metadata")


def validate_row(row, key, gate):
    check(gate.code(row["key"]) == gate.code(key) and type(row["seed"]) is int and
          row["seed"] == key[-1], "Unexpected position, order or seed")
    validate_ids(row, 1600)
    n = len(row["ids"])
    check(type(row["closed_n"]) is int and 0 <= row["closed_n"] <= 800 and
          all(type(row[m]) is str for m in report.MODES) and ("redo" in row) == (n > 736),
          "Invalid closure metadata")
    if n <= 800:
        check(row["n800"] == row["n1600"], "Short natural decode changed")
    if n <= 736:
        check(row["closed_n"] == n and row["closed"] == row["n1600"], "Short closure changed")
        return None
    redo = row["redo"]
    cap = redo["cap"]
    check(type(cap) is int and 0 < cap < 64 and redo["seed"] == gate.seed(key[-1], "close") and
          row["closed_n"] == 800 - cap + len(redo["ids"]) and
          redo["n_in"] == row["n_in"] + 800 - cap, "Invalid closure plan")
    validate_ids(redo, cap)
    return cap


def audit(doc, seal, gate, lineage, probe):
    configs, jobs, stamps, sources = {}, {}, {}, {}
    stages = partition(doc["stages"])
    for stage, blocks in stages.items():
        configs[stage], jobs[stage], stamps[stage] = stage_seal(
            stage, blocks, doc["results_sha256"][stage], probe)
        for b in blocks:
            sources[b] = (WAVE / "results" / stage, stamps[stage]["outputs/" + b + ".json"])
    check_accounting(doc, configs, jobs)
    check(digest(TEACH / "results.sha256") == TEACH_SEAL, "Wrong teaching run")
    lineage.check_stage(TEACH, "teach", FROZEN)
    check(probe.audit_run(TEACH, "teach")["job"] == "116517", "Wrong teaching job")
    roster_hash = digest(ROSTER)
    roster = read(ROSTER, roster_hash)
    family = {b: inputs(b, sources[b][0]) for b in BLOCKS}
    check(type(roster) is list and all(type(k) is str and k for k in roster) and
          len(roster) == len(set(roster)) == 64 and
          sorted(k for v in family.values() for k in v) == roster, "Discovery roster mismatch")
    # Validate every position before marking a single response.
    capacities = set()
    for b in BLOCKS:
        root, stamp = sources[b]
        rows = read(root / "outputs" / (b + ".json"), stamp)
        check(type(rows) is list and len(rows) == 960, "Incomplete block")
        for row, key in zip(rows, gate.schedule(family[b])):
            capacities.add(validate_row(row, key, gate))
        if b == "b00":
            metrics = read(root / "probe_metrics.json", stamps["probe"]["probe_metrics.json"])
            check(metrics == configs["s1"]["probe_data"]["metrics"] and
                  metrics["sha256"] == stamp and metrics["n"] == 960 and
                  metrics["truncated"] == sum(x["finish"] == "length" for x in rows) and
                  metrics["closed"] == sum("redo" in x for x in rows) and
                  metrics["tokens"] == sum(len(x["ids"]) + len(x.get("redo", {}).get("ids", []))
                                           for x in rows), "Probe metrics mismatch")
        del rows
    check(len(capacities - {None}) <= 1, "Closure cue length changed")
    check(digest(RELEASE) == seal and digest(ROSTER) == roster_hash, "Release changed")
    record = dict(release_sha256=seal, roster_sha256=roster_hash, teach_sha256=TEACH_SEAL,
                  amendment_sha256=AMENDMENT, seconds=doc["seconds"], stages=stages, jobs=jobs)
    return family, sources, record


def score(family, sources, gate, decision):
    actions, rows = {}, []
    for b in BLOCKS:
        frozen, t = FROZEN / b, TEACH / "outputs" / b
        keys = family[b]
        a, c, demo = read(t / "A.json"), read(t / "B.json"), read(frozen / "demo.json")
        check(set(a) == set(c) == set(demo) == set(keys), "Action IDs")
        actions.update({k: {"A": a[k]["text"], "B": c[k]["text"], "C": demo[k]} for k in keys})
        truth = read(frozen / "keys.json", read(frozen / "checkpoint.json")["keys"])
        root, stamp = sources[b]
        for item in read(root / "outputs" / (b + ".json"), stamp):
            key = item["key"]
            rows.append({"key": key, **{m: decision.mark(item[m], truth[key[0]]["alpha"])
                                          for m in report.MODES}})
    check(len(rows) == 7680 and len(actions) == 64, "Incomplete decision")
    return {"result": gate.decide(rows, sorted(actions), actions), "rows": rows}


def publish(payload, audit_record, gate, roster_path, out):
    with TemporaryDirectory(dir=out.parent, prefix=".stats-") as td:
        tmp = Path(td)
        decision, stats = tmp / "decision.json", tmp / "discovery.json"
        gate.store(decision, payload)
        check(digest(REPLAY) == ANALYSIS, "Wave 1 statistical CLI revision")
        subprocess.run([sys.executable, "-I", "-B", str(REPLAY), str(decision),
                        str(roster_path), str(stats)], check=True)
        data = read(stats)
        check(data["sha256"] == {"decision": digest(decision), "roster": audit_record["roster_sha256"],
                                 "script": ANALYSIS, "gate": PINS["gate"]}, "Replay provenance")
        summary = report.summarize(payload["result"], data, audit_record)
        gate.store(tmp / "report_gate.json", summary)
        (tmp / "REPORT.md").write_text(report.render(summary, data), encoding="utf-8")
        sums = "".join(digest(p) + "  " + p.name + "\n" for p in sorted(tmp.iterdir()))
        (tmp / "SHA256SUMS").write_text(sums, encoding="ascii")
        check(not out.exists(), "Refusing to overwrite")
        tmp.rename(out)


def main():
    doc, seal = release_status()
    out = HERE / "scored"
    check(not out.exists() and not out.is_symlink(), "Output already exists")
    decision, gate, lineage, probe = frozen_code()
    family, sources, record = audit(doc, seal, gate, lineage, probe)
    payload = score(family, sources, gate, decision)
    check(digest(RELEASE) == seal, "Release changed")
    publish(payload, record, gate, ROSTER, out)
    print("Complete discovery report at", out / "REPORT.md")


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("Usage: python3 -B decision_w2.py")
    main()
