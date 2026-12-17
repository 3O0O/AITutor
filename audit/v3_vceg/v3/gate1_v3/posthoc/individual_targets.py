"""Post-seal diagnostic of each unchanged compiler-admitted target graph.

From the repository root, use the v3 virtualenv with -B -m
audit.v3_vceg.v3.gate1_v3.posthoc.individual_targets.
"""
from __future__ import annotations

from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

from ...formal_v3.ir import ExecutableProblemGraph
from ...formal_v3.sandbox_solver import solve_graph
from ..eval_v3 import digest, encoded, require, write
from ..pipeline_v3 import run_lock
from ..run_io import PROTOCOL, SMOKE, V3, frozen_inputs, read
from ..verify_v3 import file_inventory, seal_report, verify_artifacts, verify_run

NAME = "posthoc_individual_targets"
SOURCE = Path(__file__).resolve()
RELATIVE = str(SOURCE.relative_to(V3))
REPORT = "SMOKE_V3_R2_REPORT.md"
METRICS = "smoke_v3_r2_metrics.json"
PATHS = "DELIVERY_PATHS.txt"
MARKER = "\n## Post-hoc diagnostic of individual blind target graphs\n"
LIMIT_MS = 2000


def failed_selectors(db, condition, eid, side):
    """Record exact invalid cell input and its JSON location, without normalizing it."""
    key = f"{condition}/{eid}/target/{side}"
    replies = db.execute("SELECT id, raw FROM attempts WHERE logical_key=? AND status='valid' ORDER BY id", (key,)).fetchall()
    require(len(replies) == 1, "Compiler wire reply is ambiguous or missing")
    rowid, raw = replies[0]
    program = json.loads(raw)["population"]
    cells = [(f"population.measures[{i}].cells", m.get("cells")) for i,m in enumerate(program["measures"])]
    cells.append(("population.requested", program.get("requested")))
    failed = [{"field": loc, "value": value} for loc,value in cells
              if not (isinstance(value, list) and value and all(v in ("00","01","10","11") for v in value)
                      and len(set(value)) == len(value))]
    require(failed, "Compiled truth-cell error lacks its original invalid selector")
    return {"ledger_attempt": rowid, "raw_reply_sha256": digest(raw), "invalid_selectors": failed}


def solve_sides(rows, folder):
    episodes = []
    with closing(sqlite3.connect((folder / "requests.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        for row in rows:
            c,eid = row["condition"],row["episode_id"]
            target = row["formal"]["target"]
            alignment = target["alignment"]
            sides = {}
            for side in ("primary", "independent"):
                graph = target[side]
                errors = [err for err in alignment["conflicts"] if err.get("field") == "compilation" and err.get("side") == side]
                entry = {"graph_sha256": digest(graph) if graph is not None else None,
                         "compiler_admitted": graph is not None, "compilation_errors": errors,
                         "solver_result": None, "wire_selector_evidence": None}
                if graph is not None:
                    original = ExecutableProblemGraph.from_dict(graph)
                    require(original.to_dict() == graph and not errors, "Stored target graph failed exact roundtrip")
                    entry["solver_result"] = solve_graph(original, timeout_ms=LIMIT_MS, backend="auto").to_dict()
                    require(digest(original.to_dict()) == entry["graph_sha256"], "Target graph changed during diagnostic")
                elif any(e["reason"] == "invalid truth-cell selector" for e in errors):
                    entry["wire_selector_evidence"] = failed_selectors(db, c, eid, side)
                sides[side] = entry
            episodes.append({"condition":c,"episode_id":eid,"checkpoint_sha256":row["checkpoint_sha256"],
                             "original_alignment_status":alignment["status"],"original_conflicts":alignment["conflicts"],
                             "sides":sides})
    return episodes


def appendix(result):
    episodes = result["episodes"]
    counts = Counter((side["solver_result"] or {}).get("status", "unadmitted")
                     for ep in episodes for side in ep["sides"].values())
    lines = [MARKER, "Each admitted graph was independently executed from its exact checkpoint projection "
             "after the live panel closed. The official alignment, releases and panel outcomes remain those in the main report.",
             "", f"Out of {2 * len(episodes)} blind compilations, {counts['unadmitted']} supplied no admissible "
             f"target graph. Independent execution returned VERIFIED for {counts['VERIFIED']}.",
             "", "| Episode | Condition | Live alignment | Primary solve | Independent solve |",
             "| --- | --- | --- | --- | --- |"]
    def brief(side):
        res = side["solver_result"]
        if res is None:
            return "Unadmitted (" + ", ".join(e["reason"] for e in side["compilation_errors"]) + ")"
        if res["status"] == "VERIFIED":
            return res["status"] + " " + json.dumps(res["answers"], ensure_ascii=False)
        return res["status"] + " (" + res["reason"] + ")"
    for ep in episodes:
        cols = [ep["episode_id"],ep["condition"],ep["original_alignment_status"],
                *(brief(ep["sides"][s]) for s in ("primary","independent"))]
        lines.append("| " + " | ".join(str(x).replace("|","\\|").replace("\n"," ") for x in cols) + " |")
        if ep["episode_id"] == "G0-040":
            extremum = ep
    lines += ["", "### G0-040 extremum and selector", ""]
    for side, rec in extremum["sides"].items():
        res = rec["solver_result"]
        if res:
            w = res["witness"]
            positions = ("both","first_only","second_only","neither")
            cert = res["certificate"]
            detail = (f" The witness in ({', '.join(positions)}) order is "
                      f"({', '.join(str(w[k]) for k in positions)})." if all(k in w for k in positions) else "")
            lines += [f"The {side} graph returned {res['status']} with answer {res['answers']}. "
                      f"The strict-improvement certificate records {cert.get('strictly_better','no proof')}.{detail}"]
            if res["answers"] == [38] and cert.get("strictly_better") == "UNSAT":
                lines[-1] += " The attaining assignment exceeds 32."
        if rec["wire_selector_evidence"]:
            for failure in rec["wire_selector_evidence"]["invalid_selectors"]:
                original = json.dumps(failure["value"], ensure_ascii=False)
                lines += [f"The {side} compiler received `{original}` at `{failure['field']}`. "
                          f"Its recorded rejection was “{rec['compilation_errors'][0]['reason']}”. "
                          "This side produced no graph or extremum proof."]
    lines += ["", f"Run `audit/v3_vceg/v3/.venv/bin/python -B -m audit.v3_vceg.v3.gate1_v3.posthoc.individual_targets` "
              f"from the repository root. The `{NAME}` field in the metrics JSON contains the graph digests, "
              f"exact witnesses, solver certificates, and original compiler errors. Each solve used the automatic backend "
              f"and a {LIMIT_MS} ms limit."]
    return "\n".join(lines) + "\n"


def revised_outputs(folder, result):
    """Reconstruct original bytes and the prospective amended report, including on retry."""
    current = read(folder / METRICS)
    existing = current.pop(NAME, None)
    require(existing is None or existing == result, "Conflicting supplementary metrics")
    report = (folder / REPORT).read_bytes().decode()
    require(report.count(MARKER) <= 1, "Duplicate supplementary appendix")
    base_report = report.partition(MARKER)[0]
    paths = (folder / PATHS).read_text().splitlines()
    base_paths = [p for p in paths if p != RELATIVE]
    previous = {METRICS:encoded(current) + b"\n", REPORT:base_report.encode(),
                PATHS:("\n".join(base_paths)+"\n").encode()}
    amended = {METRICS:encoded({**current, NAME: result})+b"\n", REPORT:(base_report+appendix(result)).encode(),
               PATHS:("\n".join(sorted({*base_paths, RELATIVE}))+"\n").encode()}
    return previous, amended


def publish(folder, result, original_seal):
    old, new = revised_outputs(folder, result)
    current = file_inventory(folder)
    expected = original_seal["files"]
    require(set(current) == set(expected), "Input artifact inventory changed")
    for name, h in expected.items():
        if name in old:
            require(h == digest(old[name]) and current[name] in {h,digest(new[name])},
                    "Unexpected modification to " + name)
        else:
            require(h == current[name], "Original sealed artifact changed: " + name)
    require(result["original_artifact_manifest_sha256"] == digest(encoded(original_seal) + b"\n"),
            "Original manifest commitment differs")
    manifest = read(folder / "artifact_manifest.json")
    new_seal = {**original_seal, "files":{**expected, **{k:digest(v) for k,v in new.items()}}}
    require(manifest in (original_seal,new_seal), "Unrecognized artifact manifest")
    for name, data in new.items():
        if (folder / name).read_bytes() != data:
            write(folder / name,data)
    if manifest != new_seal:
        seal_report(folder)
    require(read(folder / "artifact_manifest.json") == new_seal, "Unexpected resealed data")
    verify_artifacts(folder)


def run():
    require(sys.dont_write_bytecode, "Use the v3 python interpreter with -B")
    folder = SMOKE
    require((folder / "artifact_manifest.json").is_file() and (folder / "pipeline.lock").is_file(),
            "A completed, sealed smoke run is required")
    with run_lock(folder):
        pending = folder / ".individual_targets.pending.json"
        if not pending.is_file():
            verify_artifacts(folder)
        protocol = read(PROTOCOL)
        items = frozen_inputs(protocol, protocol["smoke"])[2]
        rows = [read(p) for p in sorted(folder.glob("checkpoints/*/*.json"))]
        check = verify_run(folder,rows,items)
        metrics = read(folder / METRICS)
        require(check["episodes_expected"] == check["episodes_generated"] == check["panel_episodes_complete"] == 9 and
                check["panel_complete"] and metrics["status"] == "complete" and metrics["verification"] == check,
                "Post-hoc execution requires a verified complete nine-episode smoke")
        if pending.is_file():
            tx = read(pending)
            result, seal = tx["diagnostic"], tx["original_manifest"]
        elif NAME in metrics:
            result = metrics[NAME]
            old, new = revised_outputs(folder,result)
            require(all((folder / k).read_bytes() == v for k,v in new.items()), "Supplementary output mismatch")
            current = read(folder / "artifact_manifest.json")
            seal = {**current, "files":{**current["files"], **{k:digest(v) for k,v in old.items()}}}
        else:
            seal = read(folder / "artifact_manifest.json")
            result = {"source_sha256":digest(SOURCE.read_bytes()),"generation_sha256":check["generation_sha256"],
                      "original_artifact_manifest_sha256":digest((folder / "artifact_manifest.json").read_bytes()),
                      "original_ledger_sha256":check["ledger"]["logical_sha256"],"timeout_ms":LIMIT_MS,"backend":"auto",
                      "episodes":solve_sides(rows,folder)}
            # A hidden atomic journal permits recovery if a crash separates report and manifest replacements.
            write(pending, {"diagnostic":result,"original_manifest":seal}, immutable=True)
        require(result["source_sha256"] == digest(SOURCE.read_bytes()) and
                result["generation_sha256"] == check["generation_sha256"] and
                result["original_ledger_sha256"] == seal["sqlite_logical_sha256"] == check["ledger"]["logical_sha256"],
                "Supplementary execution fingerprint mismatch")
        publish(folder,result,seal)
        pending.unlink(missing_ok=True)
        return result


if __name__ == "__main__":
    diagnostic = run()
    print(f"Verified the post-hoc individual-target appendix for {len(diagnostic['episodes'])} smoke episodes.")
