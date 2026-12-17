"""Offline split builder. No inference and no score-based inclusion."""
import os
import sys
from split_utils import assignments, order, roster, RULE, PURPOSE
import json
import sqlite3
from contextlib import closing
from protocol import (DATA, EDU, H, HERE, NAMES, POLICY, ROOT, RUN, S0, digest, ids,
                      read, require, save, templates, wire)

SPLIT = "5105d693f13d9ffb85cc5b327b8779e6b53ce4a5a8ee8ad0ca5a1ec07d971114"
MODELS = "948bbab177189be07686e311a37bf6d59c46c2f7ca22bd7e7db076ba9788106b"
TIMING = "089c4177a4ea5aee26a1b84df0106a903612ee50ec09878b29e53c3ae2bc5558"
CPU = "89e0e0704682f6ce27e5ef57c365c4455b3d24656a36c408f0202997d92351b6"


PRIOR = ROOT / "option1-runs/live_fast_eduardo"
CHECK = ROOT / "option1-runs/check_live_eduardo"
STAGE1_FILES = "2427c1e4c83f2fe5bb358f94e02d79bf687212f085d4b87e3ec28954c31d2fd3"
QUARANTINE_SHA = "6a2552391a3a5e7c8e7060a9472189e4c3281d573ba80e6724827350129f49d7"
EDGE_SHA = "fe268b8b3719d358a0c94c2f254f5dc7b0b3d8193708947c5ce69cce3a4058e4"
TR_SHA = "2f583757f32d40480febbf5665d646f79d71af656541a114ade20794c7e9c447"
E_SHA = "d40d356ca7336594bd5533c92e7e11bdad9360141095724b1577fb63f0cc6c64"
WEIGHT_SHA = "b7b7b3d1874874e794d31ed3eca3ef4172d3808387a26f376389d0789d0e562d"
ANCHORS = [254, 257, 282, 295]
GROUNDED = "61a7d0dbe68914ec7323ac635a66f01078f3986ffc70f9a4efca169239448723"
EXPOSURE = {
    H / "wave3_diagnostic.py": "13370c74772dc71722a870628cc35b85c1b6c28b94f09fa9fc99115afab4c512",
    PRIOR / "summary/sources.json": "3d08be54f2bbca2643b35751611539b4d3166ccc6aa699f9c93aa3cb6096d559",
    PRIOR / "public/panel.json": "5150ea005630964ebdd67bcf3f5c285c4e6ed26ea6849a4a30e7f907807e76b0",
    PRIOR / "public/sanity.json": "5ca884aa32a0c40f16968252c4fa699597c27f5d5ab1e5b55e7617d4b926239f",
    CHECK / "public/panel.json": "4e44e02bde0b311204075943296a1ccb3a8aeb822c30d5c30e9a2642a4ec0739",
    CHECK / "public/sanity.json": "a7e504ff483b4822a1c19c4a6789f3a5a55ae3c26c77e428cc4583b63f6ce36b",
    CHECK / "summary/sources.json": "2ecfa0f4ec2ba61a7eb52ff0ee6a03dc538d7bf56fb0addcd662475dd479c901",
    CHECK / "summary/families.json": "8421ff22e383e168dd4bc1d7e3724894bc4e9564214c1914f4926b5092d9acc5",
    S0 / "edu_prefix_E.json": "d10743e5011127cf9971f1d253ce3b3c68b59dcff542c5f63b31b542a9331c19",
    S0 / "summary/edu_timing_TR.json": "a8e1c1477bb1fc0e4479a90c25e65dc46504ffb6bcd5a96d53a8be63b330612d",
    ROOT / "option1-runs/stage1_wave1_v3/public/grounded.json": GROUNDED,
    ROOT / "option1-runs/stage1_wave1_v3b/public/grounded.json": GROUNDED,
}


def safe():
    require(__debug__ and sys.dont_write_bytecode and os. environ.get("CUDA_VISIBLE_DEVICES") == ""
            and HERE == ROOT / "option1-code/disentangle" and RUN == ROOT / "option1-runs/disentangle_all"
            and RUN.is_dir() and all((RUN/d).is_dir() and not (RUN/d).is_symlink()
                                     for d in ("public", "sealed", "summary"))
            and not RUN.is_symlink() and not HERE.is_symlink(), "deployment location")
    for p in ("frozen.sha256", "job.id", "started", "submission", "STOP", "complete"):
        require(not (RUN / p).exists(), "namespace already sealed")


def wave_files():
    """No new run or changed development fixture may silently enter the quarantine."""
    known = {RUN.name, PRIOR.name, CHECK.name, S0.name, "stage1_wave1", "stage1_wave1_v2",
             "stage1_wave1_v3", "stage1_wave1_v3b"}
    require(not {x.name for x in RUN.parent.iterdir() if x.is_dir()} - known,
            "unreviewed exposure since job 115424")
    files = sorted(RUN.parent.glob("stage1_wave*/public/*.json"))
    require(digest({str(x.relative_to(ROOT)):digest(x.read_bytes()) for x in files}) == STAGE1_FILES,
            "development exposure inventory changed")
    return files


def exposed_tasks(tasks):
    """Reconcile identities on both sides, without loading any checkpoint or grade."""
    def strings(obj):
        if isinstance(obj, dict):
            for x in obj.values():
                yield from strings(x)
        elif isinstance(obj, list):
            for x in obj:
                yield from strings(x)
        elif isinstance(obj, str) and obj:
            yield obj

    public = {v for path in wave_files() for v in strings(read(path))}
    return sorted(i for i, r in tasks.items() if any(v in public for v in r.values()))


def prior_run(base, job, expected, arms, tasks):
    require((base / "job.id").read_text().strip() == job, "historical job ID")
    src = read(base / "summary/sources.json")
    require(src["stage0_split_sha256"] == SPLIT and src["indices"] == expected and
            read(base / "public/panel.json") ==
            [dict(idx=i, problem=tasks[i]["problem"]) for i in expected], job + " membership drift")
    controls = read(base / "public/sanity.json")
    require(len(controls) == 4 and [r["idx"] for r in controls] == src["sanity"] and
            all(tasks[r["idx"]]["problem"] == r["problem"] for r in controls), job + " sanity drift")
    expected_files = {f"{i}.TR_{arm}.json" for i in expected for arm in arms}
    expected_files.update(f"{i}.TR.transfer.json" for i in expected)
    require({p.name for p in (base / "checkpoints").glob("*.json")} == expected_files,
            job + " checkpoint membership")
    return src


def dependency_pins():
    files = [H / (x + ".py") for x in ("run", "tasks", "port", "eduardo", "rollout", "eduardo_score")]
    files += [EDU / "utils.py", DATA, S0 / "edu_split.json", S0 / "edu_prefix_TR.json",
              S0 / "summary/edu_cpu.json", S0 / "summary/edu_timing_TR.json"]
    files.extend(EXPOSURE)
    files.extend(wave_files())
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
    old = CHECK / "summary/weights.json"
    require(len(weights) == 9 and digest(old.read_bytes()) == WEIGHT_SHA and weights == read(old),
            "weight shards changed since 115424")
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
    old = s["stage1_natural_96"]
    prior = prior_run(PRIOR, "115316", old, "NGF", tasks)
    prior_families = read(CHECK / "summary/families.json")
    previous = order(prior_families["eligible"], "panel")[:120]
    check = prior_run(CHECK, "115424", previous, "NCP", tasks)
    require(check["prior_indices"] == old, "historical panel drift")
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
    require(quarantine == check["quarantine"], "115424 exclusion replay")
    fixture_ids = exposed_tasks(tasks)
    require(fixture_ids == sorted(set(anchors + quarantine["interface"])), "new public exposure")
    for tag in ("TR", "E"):
        rows = read(S0 / f"edu_prefix_{tag}.json")
        require([r["idx"] for r in rows] == quarantine["timing"] and
                all(tasks[r["idx"]]["problem"] == r["problem"] for r in rows), "Stage 0 timing drift")
    quarantine.update(check=previous, sanity_prior=prior["sanity"], sanity_check=check["sanity"],
                      development=fixture_ids)
    blocked.update(i for section in quarantine.values() for i in section)
    indices, _, families = roster(tasks, blocked)
    require(families["edges"] == prior_families["edges"] and
            families["eligible"] == sorted(set(prior_families["eligible"]) - set(previous)),
            "independent cross-side screening disagrees with historical exclusions")
    # Keep at least one historical teacher turn for each sentinel check.
    sanity = [r["idx"] for r in s["timing"] if r["move"] >= 2 and
              r["idx"] not in families["duplicate_indices"]][:4]
    require(sanity == check["sanity"] and not set(indices).intersection(sanity), "sanity overlap")
    sources = dict(**assignments(indices), prior_indices=old, check_indices=previous,
                   sanity=sanity, stage0_split_sha256=SPLIT, stage0_timing_sha256=TIMING,
                   wave_public_sha256=STAGE1_FILES,
                   exposure_sha256={str(p.relative_to(ROOT)): h for p, h in EXPOSURE.items()},
                   quarantine=quarantine, sanity_ids_sha256=digest(sanity))
    audit_split(sources, families)
    return s, sources, families, tasks


def grade_replay(data, timing, q, prompts):
    """Regrade only quarantined historical draws against their frozen cache entries."""
    import assessment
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
    import assessment
    import runtime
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
            token_ids = ids(q.tokenizer, prompt)
            require(0 < len(token_ids) + 800 <= q.window and
                    prompt.count(info["transfer_problem"]) == int(kind == "transfer"),
                    "transfer context or variant leak")
            masks[f"{i}/{kind}"] = dict(sha256=digest(prompt), tokens=len(token_ids),
                                         token_ids_sha256=digest(token_ids))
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
                 groups=[assessment.layout(g, "transfer", False) for g in sources["groups"]],
                 e_groups=[assessment.layout(g, "transfer", False) for g in sources["e_groups"]])
    return {"summary/sources.json": sources, "summary/families.json": dict(audit, rows=families),
            "sealed/sanity_exam.json": sanity_exam,
            "summary/masks.json": dict(student="verbatim", teacher="(hidden)", cold=masks,
                                       max_cold_input=max(v["tokens"] for v in masks.values())),
            "summary/seeds.json": seeds, "summary/policy.json": POLICY, "summary/weights.json": weights,
            "summary/replay.json": grade_replay(data, s["timing"], q, prompts),
            "public/panel.json": panel, "sealed/exam.json": exam, "public/sanity.json": timing}


def audit_split(s, f):
    """Also runs locally from compact manifests. Reject any roster, edge or order drift."""
    q = s["quarantine"]
    blocked = set().union(*q.values())
    require(s["wave_public_sha256"] == STAGE1_FILES and s["stage0_split_sha256"] == SPLIT and
            s["stage0_timing_sha256"] == TIMING and digest(q) == QUARANTINE_SHA and
            s["exposure_sha256"] == {str(p.relative_to(ROOT)): v for p, v in EXPOSURE.items()},
            "unfrozen quarantine")
    require(len(blocked) == 350 and s["prior_indices"] == q["prior"] and s["check_indices"] == q["check"]
            and (len(set(q["prior"])), len(set(q["check"]))) == (96, 120)
            and set(q["prior"]).isdisjoint(q["check"]) and s["sanity"] == q["sanity_check"]
            and set(q["sanity_check"] + q["sanity_prior"]) <= set(q["timing"])
            and s["sanity_ids_sha256"] == digest(s["sanity"]), "historical overlap")
    seen = {i for edge in f["edges"] for i in edge[:2]}
    clean = sorted(set(range(500)) - blocked - seen)
    require(digest(f["edges"]) == EDGE_SHA and f["rule"] == RULE and
            f["side_legend"] == ["problem", "transfer_problem"] and f["before_dedup"] == 150
            and f["duplicate_indices"] == sorted(seen) and f["additional_removals"] == sorted(seen - blocked)
            and f["eligible"] == clean and len(clean) == 127, "cross-side family exclusion")
    expected = assignments(order(clean, PURPOSE)[:120])
    require(expected["panel_ids_sha256"] == TR_SHA and expected["e_ids_sha256"] == E_SHA and
            all(s[k] == v for k, v in expected.items()) and
            set(s["indices"]).isdisjoint(blocked | seen), "fresh panel assignment")
    return dict(eligible=len(clean), blocked=len(blocked), duplicate_removals=len(seen-blocked),
                paired_links=len(f["edges"]), overlap=0, tr=len(s["indices"]), e=len(s["e_indices"]),
                s=len(s["s_indices"]), tr_sha256=TR_SHA, e_sha256=E_SHA)


def verify_manifests(directory):
    import assessment
    s, f = read(directory / "sources.json"), read(directory / "families.json")
    result = audit_split(s, f)
    require([r["idx"] for r in f["rows"]] == s["indices"] and
            len({r[k] for r in f["rows"] for k in ("family", "variant_sha256")}) == 240,
            "source/variant hash roster")
    require(digest((directory / "models.sha256").read_bytes()) == MODELS and
            digest((directory / "weights.json").read_bytes()) == WEIGHT_SHA and
            digest(read(directory / "policy.json")) == digest(POLICY), "model/policy pins")
    masks, seeds = read(directory / "masks.json"), read(directory / "seeds.json")
    require(set(masks["cold"]) == {f"{i}/{kind}" for i in s["indices"] for kind in assessment.KINDS}
            and max(v["tokens"] for v in masks["cold"].values()) == masks["max_cold_input"] <= 32768-800
            and all(0 < v["tokens"] and len(v["token_ids_sha256"]) == 64 for v in masks["cold"].values())
            and masks["student"] == "verbatim" and masks["teacher"] == "(hidden)", "mask layout")
    for key in ("groups", "e_groups"):
        require(seeds["base"] == 42 and
                seeds[key] == [assessment.layout(g, "transfer", False) for g in s[key]], "post draw seeds")
    replay = read(directory / "replay.json")
    require(replay["draws"] == 512 and len(replay["cells"]) == 32 and
            {(r["idx"], r["kind"]) for r in replay["cells"]} ==
            {(i, k) for i in s["quarantine"]["timing"] for k in assessment.KINDS},
            "historical replay outside quarantine")
    return result


def prepare():
    safe()
    pinned = (CHECK / "summary/models.sha256").read_bytes()
    require(digest(pinned) == MODELS, "model pin mismatch")
    model_manifest = RUN / "summary/models.sha256"
    require(not model_manifest.is_symlink(), "unsafe model manifest")
    model_manifest.write_bytes(pinned)
    for name, value in design().items():
        save(RUN / name, value)
    return verify_manifests(RUN / "summary")


def preflight():
    safe()
    # Repeat from the raw two-column input before joining the native grader.
    for name, value in design().items():
        require((RUN / name).read_bytes() == (wire(value) + "\n").encode(), "split drift " + name)
    return verify_manifests(RUN / "summary")


if __name__ == "__main__":
    print(wire(prepare()))
