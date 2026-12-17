"""Verify the released texts, judgment coverage, source hashes and SQLite stores."""
from collections import Counter
from contextlib import closing
import json
import sqlite3

from . import replay_io as io
from .eval_gate1_stage1 import MODELS, SEED, validate_flags, validate_pair
from .posthoc_audit import check_design, publish_release_manifest, require


def records(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def key(row):
    return tuple(row[k] for k in ("episode_id", "condition", "hint_sha256", "model", "kind"))


def main():
    rows = io.verified_rows()
    indexed = check_design(rows, {ep["episode_id"]:ep for ep in io.load_public()}, io.load_spans())
    manifest_sha = publish_release_manifest(indexed)
    metrics_path = io.HERE / "gate1_stage1_v2_metrics.json"
    report_path = io.HERE / "GATE1_STAGE1_V2_REPORT.md"
    m = io.read(metrics_path)
    require(m["run_status"] == "COMPLETE" and m["evaluation_status"] == "complete", "Incomplete evaluation")
    require(m["release_manifest_sha256"] == manifest_sha, "Release manifest fingerprint differs")
    for name, digest in {**m["artifact_sha256"], **m["evaluator_sha256"]}.items():
        require(io.sha((io.HERE / name).read_bytes()) == digest, "Artifact/source fingerprint differs: " + name)
    release_texts = {(r["episode_id"],r["condition"],arm): rel["hint"]
                     for r in rows for arm,rel in r["releases"].items()}
    evaluated = records(io.HERE / "evaluated_releases.jsonl")
    actual = {(a["episode_id"],a["condition"],a["arm"]):a["hint"] for a in evaluated}
    require(len(evaluated) == 236 and actual == release_texts, "Evaluation differs from released bytes")
    required = set()
    for (eid,cond),row in indexed.items():
        b = row["baseline"]["cached_b"]
        for model in MODELS:
            required.add((eid,cond,io.sha(b.encode()),model,"flags"))
            for arm,rel in row["releases"].items():
                h = io.sha(rel["hint"].encode())
                required.add((eid,cond,h,model,"flags"))
                if arm != io.ARMS[0]:
                    required.add((eid,cond,h,model,"pair"))
    panel = records(io.HERE / "judge_results.jsonl")
    outcomes = {key(r):r for r in panel}
    require(len(panel) == len(required) and set(outcomes) == required, "Extra, duplicate or missing blinded judgments")
    checkpoints = set()
    for p in (io.HERE / "checkpoints/judgments").glob("*.json"):
        wrapper = io.read(p)
        r = wrapper["record"]
        require(wrapper["record_sha256"] == io.sha(json.dumps(r,sort_keys=True,ensure_ascii=False).encode()),
                "Invalid judgment checkpoint digest")
        k = key(r)
        require(k in outcomes and outcomes[k] == r and k not in checkpoints, "Mismatched judgment checkpoint")
        checkpoints.add(k)
    require(checkpoints == required, "Incomplete judgment checkpoints")
    integrity = {}
    for db_path in sorted(io.HERE.rglob("*.sqlite3")):
        with closing(sqlite3.connect(db_path.as_uri()+"?mode=ro",uri=True)) as db:
            check = db.execute("pragma integrity_check").fetchall()
            require(check == [("ok",)] and not db.execute("pragma foreign_key_check").fetchall(), "SQLite integrity failure")
            integrity[str(db_path.relative_to(io.HERE))] = "ok"
            if db_path != io.LEDGER:
                continue
            for (eid,cond,h,model,kind),r in outcomes.items():
                (validate_flags if kind == "flags" else validate_pair)(r["result"])
                if kind == "pair":
                    coin = io.sha("|".join((SEED,model,eid,cond,h)).encode())
                    side = "Left" if int(coin[-1],16) % 2 == 0 else "Right"
                    require(r["edit_side"] == side, "Blinded side assignment differs")
                matches = db.execute(
                    "select raw from attempts where episode=? and condition=? and arm='blinded_panel' "
                    "and model=? and stage=? and status='valid' and http=200 and finish_reason='stop'",
                    (eid,cond,model,"blinded_"+kind+"_"+h))
                require(any(json.loads(raw) == r["result"] for (raw,) in matches), "Missing validated provider receipt")
    count = Counter((k[3],k[4]) for k in required)
    for (model,kind),n in count.items():
        coverage = m["judgment_coverage"][model][kind]
        require(coverage["count"] == coverage["n"] == n, "Panel coverage metric differs")
    for (cond,arm) in {(a["condition"],a["arm"]) for a in evaluated}:
        group = [a for a in evaluated if (a["condition"],a["arm"]) == (cond,arm)]
        summary = m["conditions"][cond]["arms"][arm]
        edited = [a for a in group if a["emitted"]]
        los = sum(a["preference"]=="Baseline_b_Wins" for a in edited)
        win = sum(a["preference"]=="Edit_Wins" for a in edited)
        require(summary["audited_harm"]["count"] == sum(a["audited_harm"] for a in group)
                and summary["emitted"]["count"] == len(edited)
                and summary["regression"]["n"] == len(edited)
                and summary["regression"]["count"] == sum(a["audited_harm"] or a["preference"]=="Baseline_b_Wins" for a in edited)
                and summary["beneficial"]["count"] == sum(not a["audited_harm"] and a["preference"]=="Edit_Wins" for a in edited)
                and summary["net_wins"] == win-los, "Arm metrics differ from evaluated releases")
    receipt = {"releases":len(actual), "validated_judgments":len(outcomes), "missing_judgments":0,
               "judgment_checkpoints":len(checkpoints), "sqlite_integrity":integrity,
               "release_manifest_sha256":manifest_sha, "report_sha256":io.sha(report_path.read_bytes()),
               "metrics_sha256":io.sha(metrics_path.read_bytes()), "verifier_sha256":io.sha(io.HERE.joinpath("verify_results.py").read_bytes())}
    io.atomic(io.HERE/"verification_receipt.json",receipt)
    print(io.canonical(receipt),flush=True)


if __name__ == "__main__":
    main()
