"""Offline freeze of Stage 0 assignment, native protocol, and replay evidence."""
from pathlib import Path
import json
import sqlite3
from contextlib import closing
from protocol import (DATA, EDU, H, HERE, NAMES, POLICY, ROOT, RUN, S0, digest, groups, ids,
                      read, require, save, templates)
import assessment
import runtime

SPLIT = "5105d693f13d9ffb85cc5b327b8779e6b53ce4a5a8ee8ad0ca5a1ec07d971114"
MODELS = "948bbab177189be07686e311a37bf6d59c46c2f7ca22bd7e7db076ba9788106b"
TIMING = "089c4177a4ea5aee26a1b84df0106a903612ee50ec09878b29e53c3ae2bc5558"
CPU = "89e0e0704682f6ce27e5ef57c365c4455b3d24656a36c408f0202997d92351b6"


def safe():
    require(__debug__ and HERE == ROOT / "option1-code/live_fast" and RUN.is_dir()
            and not RUN.is_symlink() and not HERE.is_symlink(), "deployment location")
    for p in ("frozen.sha256", "job.id", "started", "submission", "STOP", "complete"):
        require(not (RUN / p).exists(), "namespace already sealed")


def dependency_pins():
    files = [H / (x + ".py") for x in ("run", "tasks", "port", "eduardo", "rollout", "eduardo_score")]
    files += [EDU / "utils.py", DATA, S0 / "edu_split.json", S0 / "edu_prefix_TR.json",
              S0 / "summary/edu_cpu.json", S0 / "summary/edu_timing_TR.json"]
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
    require(digest((S0 / "edu_split.json").read_bytes()) == SPLIT and
            digest((S0 / "edu_prefix_TR.json").read_bytes()) == TIMING and
            digest((S0 / "summary/edu_cpu.json").read_bytes()) == CPU, "Stage 0 drift")
    timing = read(S0 / "summary/edu_timing_TR.json")
    for name in ("eduardo.py", "eduardo_score.py", "rollout.py", "run.py"):
        require(digest((H / name).read_bytes()) == timing["code_hashes"][name], "production code drift")
    s = read(S0 / "edu_split.json")
    indices = s["stage1_natural_96"]
    blocked = set(s["excluded_indices"] + s["invalid_indices"] +
                  [r["idx"] for r in s["stage1_interface_32"] + s["timing"]])
    require(len(set(indices)) == len(indices) == 96 and not blocked.intersection(indices), "assignment drift")
    return s, indices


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
    runtime.native()
    from eduardo import examples
    s, indices = split()
    data = {r["source_index"]: r for r in examples(DATA)}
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
    require(len({r["family"] for r in families}) == 96, "duplicate source family")
    timing = read(S0 / "edu_prefix_TR.json")[:4]
    require([x["idx"] for x in timing] == [162, 467, 427, 352] and
            all(set(x) == {"idx", "move", "problem", "turns"} and len(x["turns"]) == 2*x["move"]-1
                and x["problem"] == data[x["idx"]]["extra_info"]["problem"] for x in timing),
            "timing protocol")
    files, weights = dependency_pins()
    seeds = dict(base=42, live="first 60 bits sha256(canonical JSON [42,role,ordered public messages])",
                 selector="independent torch fork_rng; forward only; no KV reuse",
                 draws="first microbatch uses group_seed; then first 64 bits sha256(eduardo:group_seed:start)",
                 split="halve jointly at 131072 input tokens using widest sibling, matched left padding",
                 groups=[assessment.layout(g, kind, cold) for g in groups(indices, 6)
                         for kind in assessment.KINDS for cold in (False, True)])
    return {"summary/sources.json": dict(indices=indices, stage0_split_sha256=SPLIT,
                                         stage0_timing_sha256=TIMING, sanity=[r["idx"] for r in timing]),
            "summary/families.json": dict(rule="sha256 of verbatim source task", rows=families),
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
