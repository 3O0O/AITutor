"""Offline split builder. No inference and no score-based inclusion."""
import os
import sys
from split_utils import roster
import json
import sqlite3
from contextlib import closing
from protocol import (DATA, EDU, H, HERE, NAMES, POLICY, ROOT, RUN, S0, digest, groups, ids,
                      read, require, save, templates, wire)
import assessment
import runtime

SPLIT = "5105d693f13d9ffb85cc5b327b8779e6b53ce4a5a8ee8ad0ca5a1ec07d971114"
MODELS = "948bbab177189be07686e311a37bf6d59c46c2f7ca22bd7e7db076ba9788106b"
TIMING = "089c4177a4ea5aee26a1b84df0106a903612ee50ec09878b29e53c3ae2bc5558"
CPU = "89e0e0704682f6ce27e5ef57c365c4455b3d24656a36c408f0202997d92351b6"


PRIOR = ROOT / "option1-runs/live_fast_eduardo"
ANCHORS = [254, 257, 282, 295]
GROUNDED = "61a7d0dbe68914ec7323ac635a66f01078f3986ffc70f9a4efca169239448723"
EXPOSURE = {
    H / "wave3_diagnostic.py": "13370c74772dc71722a870628cc35b85c1b6c28b94f09fa9fc99115afab4c512",
    PRIOR / "summary/sources.json": "3d08be54f2bbca2643b35751611539b4d3166ccc6aa699f9c93aa3cb6096d559",
    PRIOR / "public/panel.json": "5150ea005630964ebdd67bcf3f5c285c4e6ed26ea6849a4a30e7f907807e76b0",
    ROOT / "option1-runs/stage1_wave1_v3/public/grounded.json": GROUNDED,
    ROOT / "option1-runs/stage1_wave1_v3b/public/grounded.json": GROUNDED,
}


def safe():
    require(__debug__ and sys.dont_write_bytecode and os. environ.get("CUDA_VISIBLE_DEVICES") == ""
            and HERE == ROOT / "option1-code/check_live" and RUN == ROOT / "option1-runs/check_live_eduardo"
            and RUN.is_dir() and all((RUN/d).is_dir() and not (RUN/d).is_symlink()
                                     for d in ("public", "sealed", "summary"))
            and not RUN.is_symlink() and not HERE.is_symlink(), "deployment location")
    for p in ("frozen.sha256", "job.id", "started", "submission", "STOP", "complete"):
        require(not (RUN / p).exists(), "namespace already sealed")


def dependency_pins():
    files = [H / (x + ".py") for x in ("run", "tasks", "port", "eduardo", "rollout", "eduardo_score")]
    files += [EDU / "utils.py", DATA, S0 / "edu_split.json", S0 / "edu_prefix_TR.json",
              S0 / "summary/edu_cpu.json", S0 / "summary/edu_timing_TR.json"]
    files.extend(EXPOSURE)
    files.extend(EDU / "configs/prompts" / (k + ".txt") for k in templates())
    pins = RUN / "summary/models.sha256"
    require(digest(pins.read_bytes()) == MODELS, "weight seal")
    weights = {}
    for line in pins.read_text().splitlines():
        expected, path = line.split("  ")
        f = ROOT / path
        if f.suffix == ".safetensors":
            weights[path] = [f.stat().st_size, f.stat().st_mtime_ns]
        else:
            require(digest(f.read_bytes()) == expected, "model metadata changed")
            files.append(f)
    require(len(weights) == 9, "weight shards")
    return files, weights


def split():
    import pyarrow.parquet as pq
    require(digest((S0 / "edu_split.json").read_bytes()) == SPLIT and
            digest((S0 / "edu_prefix_TR.json").read_bytes()) == TIMING and
            digest((S0 / "summary/edu_cpu.json").read_bytes()) == CPU, "Stage 0 drift")
    timing = read(S0 / "summary/edu_timing_TR.json")
    for name in ("eduardo.py", "eduardo_score.py", "rollout.py", "run.py"):
        require(digest((H / name).read_bytes()) == timing["code_hashes"][name], "production code drift")
    s = read(S0 / "edu_split.json")
    for path, sha in EXPOSURE.items():
        require(digest(path.read_bytes()) == sha, "exposure inventory drift")
    # Only public and transfer stems participate in the family test. The six
    # invalid records have no variant but still anchor duplicate public stems.
    tasks = dict(enumerate(pq.read_table(DATA, columns=["problem", "transfer_problem"],
                                         use_threads=False).to_pylist()))
    require(len(tasks) == 500 and sorted(i for i, r in tasks.items() if not
            (r["transfer_problem"] or "").strip()) == s["invalid_indices"], "dataset roster drift")
    prior = read(PRIOR / "summary/sources.json")
    old = s["stage1_natural_96"]
    require(prior["stage0_split_sha256"] == SPLIT and prior["indices"] == old and
            read(PRIOR / "public/panel.json") ==
            [dict(idx=i, problem=tasks[i]["problem"]) for i in old], "115316 membership drift")
    exposed = {r["problem"] for path in EXPOSURE if path.name == "grounded.json" for r in read(path)}
    anchors = sorted(i for i, row in tasks.items() if row["problem"] in exposed)
    require(anchors == ANCHORS, "grounded assignments changed")
    # The earlier H100 diagnostic panel (waves 3 through 17) reviewed the
    # first four valid trajectories by raw index. Index 2 also appears in 115316.
    require("select idx,record from trajectories order by idx limit 4" in
            (H / "wave3_diagnostic.py").read_text(), "diagnostic selection drift")
    diagnostics = sorted(tasks.keys() - set(s["invalid_indices"]))[:4]
    quarantine = dict(excluded=s["excluded_indices"], invalid=s["invalid_indices"],
                      interface=[r["idx"] for r in s["stage1_interface_32"]],
                      timing=[r["idx"] for r in s["timing"]], prior=old, grounded=anchors,
                      diagnostics=diagnostics)
    blocked = {i for section in quarantine.values() for i in section}
    require([len(v) for v in quarantine.values()] == [73, 6, 32, 16, 96, 4, 4] and len(blocked) == 230
            and diagnostics == [0, 1, 2, 3] and set(diagnostics).intersection(old) == {2}
            and {207, 51, 236, 196} <= set(quarantine["excluded"]) and
            {264, 263, 253, 271, 275, 257, 282, 285, 265, 295, 267, 272, 254} <= blocked,
            "quarantine drift")
    indices, blind, families = roster(tasks, blocked)
    # Keep at least one historical teacher turn for each sentinel check.
    sanity = [r["idx"] for r in s["timing"] if r["move"] >= 2 and
              r["idx"] not in families["duplicate_indices"]][:4]
    require(len(sanity) == 4 and not set(indices).intersection(sanity), "sanity overlap")
    sources = dict(indices=indices, prior_indices=old, seed=42, groups=list(groups(indices, 6)),
                   sanity=sanity, blind=blind, stage0_split_sha256=SPLIT, stage0_timing_sha256=TIMING,
                   exposure_sha256={str(p.relative_to(ROOT)): h for p, h in EXPOSURE.items()},
                   quarantine=quarantine, panel_ids_sha256=digest(indices), sanity_ids_sha256=digest(sanity),
                   blind_ids_sha256=digest(blind))
    return s, sources, families, tasks


def grade_replay(data, timing, q, prompts):
    """Regrade only quarantined historical draws against their frozen cache entries."""
    from eduardo_score import grader
    score = grader()
    base = ROOT / "outputs/eduardo" / NAMES["Q"] / "cold"
    replay = read(S0 / "summary/edu_cpu.json")["replay"]["Cold"]
    def db(name, key):
        p = base / name
        require(digest(p.read_bytes()) == replay[key], "cold ledger changed")
        return closing(sqlite3.connect(p.as_uri() + "?mode=ro&immutable=1", uri=True))
    cells = []
    with db("attempts.sqlite", "attempts_sha256") as attempts, db("grade-cache.sqlite", "grades_sha256") as cache:
        for r in timing:
            i = r["idx"]
            info = data[i]["extra_info"]
            for k in assessment.KINDS:
                query = "select record from attempts where idx=? and kind=? order by draw"
                rows = [json.loads(s) for s, in attempts.execute(query, (i, k))]
                text = q.render(assessment.masked(prompts, info["problem"], [], k, info["transfer_problem"]))
                require(len(rows) == 16 and all(x["draw"] == j and x["prompt_sha256"] == digest(text)
                                               for j, x in enumerate(rows)), "cold prompt parity")
                ans = info["answer" if k == "same" else "transfer_answer"]
                h = digest(json.dumps([ans, [x["text"] for x in rows]], ensure_ascii=False))
                actual = [assessment.grade(score, x, ans) for x in rows]
                counts = (sum(x["hit"] for x in actual), sum(x["malformed"] for x in actual))
                expected = cache.execute("select correct,malformed from grades where digest=?", (h,)).fetchone()
                require(counts == expected, "last-box grade replay")
                cells.append(dict(idx=i, kind=k, sha256=h, hits=counts[0], malformed=counts[1]))
    return dict(draws=16*len(cells), source="quarantined timing indices, historical cold", cells=cells)


def design():
    s, sources, audit, tasks = split()
    indices = sources["indices"]
    # Materialize answers and replay only after source, sanity and review
    # assignments are final. Only excluded timing rows enter historical replay.
    runtime.native()
    from eduardo import examples
    data = {r["source_index"]: r for r in examples(DATA)}
    cpu = read(S0 / "summary/edu_cpu.json")
    require(cpu["split"]["blocked_indices"] == s["excluded_indices"] and
            cpu["split"]["manifest_sha256"] == SPLIT and cpu["source_sha256"] == digest(DATA.read_bytes())
            and set(data) == tasks.keys() - set(s["invalid_indices"]) and all(
            tasks[i] == {k: r["extra_info"][k] for k in tasks[i]} for i, r in data.items()),
            "native dataset row order or split drift")
    panel, exam, families = [], {}, []
    prompts = templates()
    q = runtime.Agent("Q", check=True)
    masks = {}
    for i in indices:
        info = data[i]["extra_info"]
        problem = info["problem"]
        require(digest(problem) == data[i]["source_sha256"], "source identity")
        panel.append(dict(idx=i, problem=problem))
        exam[str(i)] = {k: info[k] for k in ("answer", "transfer_problem", "transfer_answer")}
        families.append(dict(idx=i, family=digest(problem), variant_sha256=digest(info["transfer_problem"])))
        for kind in assessment.KINDS:
            m = assessment.masked(prompts, problem, [], kind, info["transfer_problem"])
            prompt = q.render(m)
            masks[f"{i}/{kind}"] = dict(sha256=digest(prompt), tokens=len(ids(q.tokenizer, prompt)))
    require(len({r[k] for r in families for k in ("family", "variant_sha256")}) == 240,
            "duplicate stem or variant")
    timing = [x for x in read(S0 / "edu_prefix_TR.json") if x["idx"] in sources["sanity"]]
    require([x["idx"] for x in timing] == sources["sanity"] and
            all(set(x) == {"idx", "move", "problem", "turns"} and len(x["turns"]) == 2*x["move"]-1
                and x["problem"] == tasks[x["idx"]]["problem"] for x in timing), "timing protocol")
    sanity_exam = {str(i): {k: data[i]["extra_info"][k]
                            for k in ("answer", "transfer_problem", "transfer_answer")}
                   for i in sources["sanity"]}
    sources.update(panel_sha256=digest(wire(panel)+"\n"), sanity_sha256=digest(wire(timing)+"\n"),
                   exam_sha256=digest(wire(exam)+"\n"), sanity_exam_sha256=digest(wire(sanity_exam)+"\n"))
    _, weights = dependency_pins()
    seeds = dict(base=42, live="first 60 bits sha256(canonical JSON [42,role,ordered public messages])",
                 draws="first microbatch uses group_seed; then first 64 bits sha256(eduardo:group_seed:start)",
                 split="halve jointly at 131072 input tokens using widest sibling, matched left padding",
                 groups=[assessment.layout(g, kind, cold) for g in groups(indices, 6)
                         for kind in assessment.KINDS for cold in (False, True)])
    return {"summary/sources.json": sources, "summary/families.json": dict(audit, rows=families),
            "sealed/sanity_exam.json": sanity_exam,
            "summary/masks.json": dict(student="verbatim", teacher="(hidden)", cold=masks,
                                       max_cold_input=max(v["tokens"] for v in masks.values())),
            "summary/seeds.json": seeds, "summary/policy.json": POLICY, "summary/weights.json": weights,
            "summary/replay.json": grade_replay(data, s["timing"], q, prompts),
            "public/panel.json": panel, "sealed/exam.json": exam, "public/sanity.json": timing}


if __name__ == "__main__":
    safe()
    for name, value in design().items():
        save(RUN / name, value)
        print(name, digest((RUN / name).read_bytes()))
