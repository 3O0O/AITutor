"""Rebuild MTB public prompts and freeze exposed families before any new GPU inference."""
import collections
import contextlib
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import sqlite3
import sys
import time
import unicodedata

from jinja2 import StrictUndefined, Template
import yaml

P = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
H = P / "src/h100_benchmarks"
UP = P / "data/MathTutorBench"
OUT = P / "option1-runs/stage0"
SUM = OUT / "summary"
M = P / "models"
GEN = P / "outputs/mtb"
TR = "TutorRL-7B"
Q = "Qwen2.5-7B-Instruct"
NATIVE = "Qwen2.5-1.5B-pedagogical-rewardmodel"
LREC = "towards-reward-modeling-tutors"
TASK = dict(S="scaffolding_generation", SH="scaffolding_generation_hard",
            P="pedagogy_following", PH="pedagogy_following_hard")
REV = {v: k for k, v in TASK.items()}
sys.path.insert(0, str(H))
import run as benchmark
import tasks


def sha(x):
    return hashlib.sha256(x.encode() if isinstance(x, str) else x).hexdigest()


def digest(x):
    return sha(json.dumps(x, separators=(",", ":"), ensure_ascii=False, sort_keys=True))


def read_db(path, query):
    with contextlib.closing(sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True)) as db:
        db.execute("pragma query_only=on")
        return db.execute(query).fetchall()


def unique(rows):
    data = {k: rest for k, *rest in rows}
    assert len(data) == len(rows)
    return data


def public_prompts():
    """Render only from public fields. Independently compare staged task/context creation."""
    prompts, context, stops = {}, {}, {}
    for task in TASK.values():
        config = yaml.safe_load((UP / "configs" / (task + ".yaml")).read_text())
        template = Template(config["system_prompt"], undefined=StrictUndefined)
        source = json.loads((UP / config["dataset_path"]).read_text())
        staged = list(tasks.mtb(UP, P / "data/mathtutorbench", task))
        for i, (row, original) in enumerate(zip(source, staged, strict=True)):
            key = f"{task}/{i}"
            assert key == original["key"] and original["chat"]
            prefix = row["dialog_history"][:-1]
            assert prefix[-1]["user"] == "Student"
            history = "\n".join(("Student: " if x["user"] == "Student" else "Teacher: ")
                                + x["text"] for x in prefix)
            prompts[key] = template.render(question=row["problem"], dialog_history=history)
            assert prompts[key] == original["prompt"]
            stops[key] = config["stop"]
            assert stops[key] == original["stop"]
            ctx = dict(question=row["problem"], solution=row["reference_solution"],
                       history=prefix, teacher=row["dialog_history"][-1]["text"])
            assert ctx == original["score_context"] and ctx["teacher"].strip()
            context[key] = ctx
    assert len(prompts) == 2954
    return prompts, context, stops


def stem(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def prefix_families(context):
    # Both instructions share an index. Link normalized nonblank problems and complete
    # public-prefix identities transitively. Empty stems alone are never a linkage.
    parent, seen = {k: k for k in context}, {}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def link(k, observation):
        a, b = find(k), find(seen.setdefault(observation, k))
        parent[max(a, b)] = min(a, b)

    for k, c in context.items():
        text = stem(c["question"])
        if text:
            link(k, ("stem", text))
        conv = tuple((stem(t["user"]), stem(t["text"])) for t in c["history"])
        link(k, ("visible_history", conv))
    return {k: find(k) for k in context}


def audited(context):
    def keys(p, table):
        return [r[0] for r in read_db(p, "select key from " + table + " order by rowid")]

    prefix = keys(GEN / Q / "controllers/receipts.sqlite", "receipts")
    direct = keys(GEN / Q / "direct/generations.sqlite", "results")
    assert len(prefix) == len(set(prefix)) == 919
    assert prefix == [k for k in direct if k in context][:919]
    for arm in ("vceg", "prompt_only"):
        assert set(prefix) == set(keys(GEN / Q / arm / "generations.sqlite", "results"))
    pre = json.loads((GEN / Q / "prefix_audit_919/preflight.json").read_text())
    assert prefix == [r["key"] for r in pre["rows"]]
    teacher = [[k, sha(context[k]["teacher"])] for k in prefix]
    ctx = [[k, digest(context[k])] for k in prefix]
    assert teacher == [[r["key"], r["teacher_sha256"]] for r in pre["rows"]]
    assert ctx == [[r["key"], r["score_context_sha256"]] for r in pre["rows"]]
    assert digest(teacher) == pre["teacher_digest"] == "cf2d0d60ee07c0a55d69010fd502b73d6a2da38c91502005658752737f793907"
    assert digest(ctx) == pre["context_digest"] == "8a26d9982089c31015e2056a2e3f37b51b498ab57836169124ebff8600d14fcb"

    waves = sorted((P / "wave18-runs").glob("*/tutorrl/TutorRL-7B.sqlite"))
    assert [x.parents[1].name[:8] for x in waves] == ["314491cc", "612b23e9", "f6ba830f"]
    pilot = set(keys(waves[0], "rows"))
    assert len(pilot) == 128
    for p in waves:
        assert set(keys(p, "rows")) == pilot == set(keys(p.parents[1] / "score/pilot128_scores.sqlite", "scores"))
    assert len({("hard" in k, k.split("/")[1]) for k in pilot}) == 99
    extras = set()
    for p in sorted((P / "wave18-runs").glob("*/*/Qwen2.5-7B-Instruct.sqlite")):
        extras.update(keys(p, "rows"))
    ph = [i for i in range(327) if context[TASK["PH"] + "/" + str(i)]["question"].strip()]
    assert len(ph) == 265
    ph40 = random.Random(20261215).sample(ph, 40)
    assert set(ph40) == {182,248,168,118,33,132,47,11,264,141,196,27,135,206,105,203,144,
                         114,193,253,16,15,146,49,65,181,84,134,61,137,68,261,72,63,167,
                         149,192,123,38,178}
    r2 = sorted(context, key=lambda k: sha("r2|" + k))[:32]
    assert len([k for k in r2 if "_hard" in k]) == 3
    for x in "P/997 P/36 S/630 S/678 S/478 S/174 S/166 S/427 SH/91 S/355 S/599 P/767".split():
        cell, idx = x.split("/")
        assert TASK[cell] + "/" + idx in r2
    prior = dict(utility919=prefix, wave18pilot=sorted(pilot), wave18other=sorted(extras - pilot),
                 errorPH40=[TASK["PH"] + "/" + str(i) for i in ph40], blueprintR2=r2)
    # Also quarantine the staged 200 scaffolding replay assignments referenced by the utility audit.
    replay = json.loads((P / "data/mathtutorbench/full_clean320_key.json").read_text())
    prior["old_scaffolding"] = sorted({r["task"] + "/" + str(r["source_index"]) for r in replay.values()
                                       if r["task"].startswith("scaffolding")})
    assert len(prior["old_scaffolding"]) == 200
    assert all(set(v) <= context.keys() for v in prior.values())
    return prior, digest(teacher)


def sample(context, prior):
    rng = random.Random(42)
    fs = prefix_families(context)
    excluded = set().union(*prior.values())
    blocked = {fs[k] for k in excluded}
    pools = {c: collections.defaultdict(list) for c in TASK}
    for k in sorted(context):
        if fs[k] not in blocked:
            pools[REV[k.split("/")[0]]][fs[k]].append(k)
    chosen = {}
    assigned = set()
    # Hard first to avoid losing scarce hard/regular linked items.
    for c in ("SH", "PH", "S", "P"):
        for fam in rng.sample(sorted(set(pools[c]) - assigned), 8):
            k = rng.choice(pools[c][fam])
            assigned.add(fam)
            chosen[k] = fam
    companions = []
    for k in chosen:
        d, idx = k.split("/")
        c = REV[d]
        peer = TASK[("P" if c[0] == "S" else "S") + c[1:]] + "/" + idx
        assert context[k] == context[peer] and fs[peer] == fs[k]
        companions.append(peer)
    keys = list(chosen) + companions
    assert len(assigned) == 32 and len(set(keys)) == 64
    assert not (excluded & set(keys) or assigned & blocked)
    family_stats = {}
    for c in ("S", "SH"):
        options = set(pools[c])
        remaining = options - assigned
        family_stats[c] = dict(before=len(options), remaining=len(remaining),
                               remaining_nonblank=sum(bool(stem(context[pools[c][i][0]]["question"])) for i in remaining),
                               before_nonblank=sum(bool(stem(context[pools[c][i][0]]["question"])) for i in options))
    return keys, dict(seed=42, sources={k: len(v) for k, v in prior.items()}, excluded_keys=len(excluded),
                      all_families=len(set(fs.values())), excluded_families=len(blocked),
                      eligible=family_stats, primary=list(chosen), companions=companions,
                      family_rule="union of NFKC casefolded whitespace-normalized nonblank stems and visible dialogues",
                      primary_family_count=len(assigned), audited_family_overlap=len(assigned & blocked),
                      primary_blank_stems={c: sum(not stem(context[k]["question"]) for k in chosen
                                                  if k.startswith(TASK[c] + "/")) for c in TASK},
                      full_exclusion_digest=digest(prior), panel_digest=digest(keys)), fs


def stopped(raw, stops):
    x = raw.strip()
    for stop in stops:
        x = x.split(stop, 1)[0]
    return x.strip()


def preflight():
    from transformers import AutoTokenizer, AutoConfig
    t = time.perf_counter()
    assert not os. environ.get("CUDA_VISIBLE_DEVICES", "")
    SUM.mkdir(parents=True, exist_ok=True)
    prompts, context, stops = public_prompts()
    prior, pre_sha = audited(context)
    keys, selection, families = sample(context, prior)
    refs = [[k, sha(context[k]["teacher"])] for k in sorted(context)]
    summary = dict(selection=selection, public_only_prompts=len(prompts),
                   historical_919_teacher_digest=pre_sha, verified_prior_hashes=919,
                   all_teacher_digest=digest(refs), all_context_digest=digest(context),
                   private_fields_read_by_prompt_renderer=0,
                   historical_scores_store_context_digests=False, ledgers={})
    (OUT / "mtb_exclusions.json").write_text(json.dumps(dict(exclusions=prior, families=families), sort_keys=True))
    panel = {k: dict(context=context[k], cell=REV[k.split("/")[0]], stop=stops[k],
                     primary=k in selection["primary"], teacher_sha256=sha(context[k]["teacher"]),
                     context_sha256=digest(context[k]), family_sha256=sha(families[k])) for k in keys}
    previous = {}
    targets = {TR: dict(native=[384,124,661,175], lrec=[354,114,474,133]),
               Q: dict(native=[268,89,490,124], lrec=[236,87,382,92])}
    expected = {f"{name}/{i}" for name, n in tasks.COUNTS.items() for i in range(n)}
    for model in (TR, Q):
        root = GEN / model / "direct"
        gen = root / "generations.sqlite"
        assert set(unique(read_db(gen, "select key from results"))) == expected
        records = unique(read_db(gen, """select key,prompt_sha,record from results
                                        where key like 'scaffolding%' or key like 'pedagogy%' order by rowid"""))
        assert records.keys() == context.keys()
        tok = AutoTokenizer.from_pretrained(M / model, padding_side="left", local_files_only=True)
        engine = object.__new__(benchmark.Engine)
        engine.tokenizer, engine.model_id = tok, model
        prompts_per_key = {}
        stats = dict(generation_keys=len(expected), joined_dialogue_keys=len(records), prompt_hashes=0,
                     teacher_hashes=0, context_hashes=0, clamp_checks=0, scores={})
        width = 12 if model == TR else 16
        lengths = {}
        for k, (ph, row) in records.items():
            j = json.loads(row)
            assert k == j["key"] and j["score_context"] == context[k] and j["stop"] == stops[k]
            assert sha(j["score_context"]["teacher"]) == sha(context[k]["teacher"])
            prompt = engine.prompt(dict(chat=True, prompt=prompts[k]))
            assert sha(prompt) == ph
            assert len(tok.encode(prompt, add_special_tokens=False)) == j["input_tokens"]
            assert benchmark.visible_hint(stopped(j["raw"], stops[k]), tok) == j["text"]
            for field in ("teacher_hashes", "context_hashes", "prompt_hashes", "clamp_checks"):
                stats[field] += 1
            lengths[k] = j["input_tokens"]
            if k in panel:
                if model == TR:
                    prompts_per_key[k] = dict(prompt=prompt, digest=ph, stop=stops[k], input_tokens=j["input_tokens"])
                panel[k][model] = dict(raw=stopped(j["raw"], stops[k]), decoded=j["raw"], clamp=j["text"],
                                       input_tokens=j["input_tokens"], output_tokens=j["output_tokens"])
        for name, group in itertools.groupby(records, key=lambda k: k.split("/")[0]):
            batch = list(group)
            assert len(batch) <= width
            if model == TR:
                for i, k in enumerate(batch):
                    if k in panel:
                        prompts_per_key[k]["historical_batch"] = dict(size=len(batch), row=i,
                                                                      padded_width=max(lengths[b] for b in batch))
        if model == TR:
            (OUT / "mtb_public.json").write_text(json.dumps({k: prompts_per_key[k] for k in keys}, ensure_ascii=False))
        for judge in ("native", "lrec"):
            scores = unique(read_db(root / (judge + ".sqlite"), "select key,a,b,clipped from scores"))
            assert scores.keys() == context.keys()
            teachers = {k: v[1] for k, v in scores.items()}
            if judge in previous:
                assert previous[judge] == teachers
            previous[judge] = teachers
            for k in panel:
                panel[k][model][judge] = scores[k]
            by_cell = [sum(a > b for k, (a, b, _) in scores.items() if k.startswith(name + "/")) for name in TASK.values()]
            assert by_cell == targets[model][judge]
            stats["scores"][judge] = dict(wins=by_cell, joined=len(scores),
                                          ties=sum(a == b for a, b, _ in scores.values()),
                                          clipped_strings=sum(n for _, _, n in scores.values()),
                                          teacher_logit_digest=digest(teachers))
        summary["ledgers"][model] = stats
    for model in (NATIVE, LREC):
        config = AutoConfig.from_pretrained(M / model, local_files_only=True)
        assert config.architectures == ["Qwen2ForSequenceClassification"] and config.num_labels == 1
        AutoTokenizer.from_pretrained(M / model, local_files_only=True, use_fast=model != LREC)
    summary["source_hashes"] = {str(p.relative_to(P)): sha(p.read_bytes()) for p in [
        H / "score.py", H / "run.py", H / "tasks.py", UP / "reward_model/compute_scaffolding_score.py",
        *[UP / "configs" / (n + ".yaml") for n in TASK.values()],
        *[UP / "datasets" / ("mathdial_bridge" + s + ".json") for s in ("", "_hard")]]}
    (OUT / "mtb_evaluator.json").write_text(json.dumps(panel, ensure_ascii=False))
    summary["evaluator_sha256"] = sha((OUT / "mtb_evaluator.json").read_bytes())
    summary["public_sha256"] = sha((OUT / "mtb_public.json").read_bytes())
    summary["prep_seconds"] = time.perf_counter() - t
    (SUM / "mtb_prep.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(dict(selection=selection, seconds=summary["prep_seconds"])))


if __name__ == "__main__":
    preflight()
