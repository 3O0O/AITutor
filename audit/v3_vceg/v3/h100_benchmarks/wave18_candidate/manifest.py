"""Freeze an outcome-blind paired pilot and open the sealed direct caches read-only.

Regenerate locally from h100_benchmarks with
../.venv/bin/python -B -m wave18_candidate.manifest --check
The GPU entry points require only this package and the pinned direct caches.
Only load_score_records reads evaluation fields and the original scoring fixtures.
"""
import argparse
from collections import Counter
from contextlib import closing
import gzip
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

from .tasks import COUNTS, public_text


HERE = Path(__file__).resolve().parent
H = HERE.parent
PATH = HERE / "pilot128_manifest.json"
MANIFEST_SHA256 = "377ad3772284cda46f2c33cbafadcfb9d093ece1fbed0428e86efa39b536300f"
Q, T = "Qwen2.5-7B-Instruct", "TutorRL-7B"
PANEL_DIR = {Q: "qwen", T: "tutorrl"}
DIRECT_SHA256 = {
    Q: "5bce3b0912d079c79fad4ba550d6746647dbc9c9cde671442dae45ebbf92c9fd",
    T: "b291f86cb678595f817d283e5745015eae833e80cf0081be3dd5252be784e115",
}
DATA_SHA256 = {
    "mathdial_bridge.json": "96609c808383eea57d16bb24a49f302a9d84ffa323571c5989e57638bbaf2066",
    "mathdial_bridge_hard.json": "29a18632ae1c90395d7871513ff006363c781b955a7cd8ca403688ac1d2edfe4",
}
INPUT_SHA256 = {
    "mtb_overlap.json": "e1979224483f69a38d544ce6cef0c920e1ee1df0b50155b5732ae2d70f2b9b8b",
    "preflight.json": "bc46911b0961d8b258b965683d20cc3c46176670b2c4cea64b511db553436aeb",
    "mtb_discrepancies.json.gz": "cb33628e08a9d445b57495731d83ef6e81a6508642ba8afeb81e1d8d92afdd7d",
    "mtb_edits.json.gz": "59be11ee01ae526910913474d1ea60a20e68431d65cc0f5d0913ec8aabb664e3",
    "GPT63_ASTRA_PROJECT_AUDIT.md": "730eafd74ed889c22d8170a3a8eb623d4a4f495d941f1bb591f19ea424f70d7e",
    "pilot_key.json": "1a057018f07efdc69909a0b42a8422c2893f117931eb71103319f761c83623bf",
    "full_clean320_key.json": "4da77158aaca0adb0f34f4a4ad1c43b71de9a37c9a767ba381f4b76ea8b68dc1",
    "stepverify-default-train.jsonl": "67d0c209ef3d35e754e9fdce47141874dac08d5b3147e26a7659af53bb2992ae",
    "gsm8k-main-test.jsonl": "5f9c0d85d3174547c8960de1fd96c3e777d9a40298771eecd4b0eef9b2f6acd6",
    "gsm8k-socratic-test.jsonl": "3bce546a682ec49edbd6241dac019a9c234974060bb4d5289e4eab42a2f6e190",
}
S, P = "scaffolding_generation", "pedagogy_following"
STRATA = {"Sg": S, "Sh": S + "_hard", "Pg": P, "Ph": P + "_hard"}
PINNED = "Sg10 Sg12 Sh4 Sh5 Sh7 Ph170 Sh215 Pg373 Sg612".split()
SALT = "wave18-pilot128-v1/"
MASKS = ("complete_excluded", "prefix_excluded", "known_unseen", "replay_178", "missing_stem")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode("utf-8")).hexdigest()


def digest(obj):
    return sha(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False))


def pinned(path):
    raw = path.read_bytes()
    require(sha(raw) == (DATA_SHA256 | INPUT_SHA256)[path.name], f"source drift in {path.name}")
    return raw


def canonical(value):
    return " ".join(unicodedata.normalize("NFKC", public_text(value)).casefold().split())


def public_context(question, history):
    """Never propagate raw turn dictionaries, including their dialog_act annotations."""
    require(isinstance(history, list), "invalid conversation")
    turns = []
    for t in history:
        require(isinstance(t, dict) and t.get("user") in ("Teacher", "Tutor", "Student"), "invalid speaker")
        turns.append({"user": t["user"], "text": public_text(t["text"])})
    return dict(question=public_text(question), history=turns)


def key(code):
    return STRATA[code[:2]] + "/" + str(int(code[2:]))


def dialogues(folder):
    result = {}
    for filename in DATA_SHA256:
        suffix = "_hard" if "_hard" in filename else ""
        data = json.loads(pinned(folder / filename))
        for task in (S + suffix, P + suffix):
            require(len(data) == COUNTS[task], "dialogue universe changed")
            for i, row in enumerate(data):
                result[f"{task}/{i}"] = row
    return result


def masks():
    # The Phase I replay view is scaffolding only. The other flags transfer
    # across matched pedagogy dialogues. These are Native RM training masks.
    source = json.loads(pinned(H / "mtb_overlap.json"))
    out = {}
    for k, flags in source.items():
        require(set(flags) == set(MASKS) and all(type(v) is bool for v in flags.values()), "bad mask")
        out[k] = flags
        out[k.replace(S, P)] = dict(flags, replay_178=False)
    return out


def exclusions(data):
    """Return normalized stem groups, ordered old assignments and the old RM panel.

    Legacy development includes M2 pilot72 (ROUTE0_AUDIT), its published examples
    and the distinct StepVerify tasks sharing MathDial questions. Full_clean320
    was an evaluation holdout. Its published examples are excluded by stem.
    """
    legacy = HERE.parents[3] / "mathtutorbench/data"
    plan = json.loads(pinned(H / "outputs/mtb" / Q / "prefix_audit_919/preflight.json"))
    prefix = [r["key"] for r in plan["rows"]]
    edits = [r["key"] for r in plan["rows"] if r["changed"]["vceg"]]
    require(len(prefix) == len(set(prefix)) == 919 and len(edits) == 26, "prefix mismatch")

    def stems(keys):
        return {canonical(data[k]["problem"]) for k in keys} - {""}

    audit = pinned(H.parents[1] / "GPT63_ASTRA_PROJECT_AUDIT.md").decode()
    reviewed = {key(k) for k in re.findall(r"\b(?:Sg|Pg|Sh|Ph)\d+\b", audit)}
    # Count ties in first-seen (receipt) order, matching development inspection.
    frequent = Counter(data[k]["problem"] for k in prefix).most_common(103)
    groups = {
        "pinned_diagnostics_regressions": stems(map(key, PINNED)),
        "prefix_edited": stems(edits),
        "project_audit_including_tutor_screen": stems(reviewed),
        "public_stem_inspection": {canonical(stem) for stem, _ in frequent},
    }
    for name, n in (("mtb_discrepancies", 55), ("mtb_edits", 30)):
        cases = json.loads(gzip.decompress(pinned(HERE / "fixtures" / (name + ".json.gz"))))
        require(len(cases) == n and all(r["stem"] == data[r["key"]]["problem"]
                                        for r in cases.values()), "fixture mismatch")
        groups[name + "_fixtures"] = stems(r["key"] for r in cases.values())
    require(len(groups["prefix_edited"]) == 9 and len(groups["mtb_discrepancies_fixtures"]) == 20,
            "missing development families")

    old = json.loads(pinned(legacy / "pilot_key.json")).values()
    panel = json.loads(pinned(legacy / "full_clean320_key.json")).values()

    def bridge(items):
        return {f"{r['task']}/{r['source_index']}" for r in items if r["task"].startswith(S)}

    step = [json.loads(line)["problem"] for line in
            pinned(legacy / "decoded/stepverify-default-train.jsonl").splitlines()]
    groups["pilot72"] = stems(bridge(old)) | {
        canonical(step[r["source_index"]]) for r in old if r["task"] == "mistake_location"
    }
    # freeze_pilot.ILLUSTRATIONS and the example sections in the three
    # stage3_full320*/stage3_mathtutorbench_report.md files.
    illustrations = "Sg771 Sg1119 Sh10 Sg9 Sg12 Sh7 Sh8 Sg1076 Sg324 Sh191 Sh25 Sg140 Sg701 Sh143 Sh171"
    first_gsm = json.loads(pinned(legacy / "decoded/gsm8k-socratic-test.jsonl").splitlines()[0])
    groups["published_examples"] = stems(map(key, illustrations.split())) | {
        canonical(step[i]) for i in (74, 115, 591, 28, 37)
    } | {canonical(first_gsm["question"])}
    # Prefix of the earlier 26-row controller, including the 5-row dialogue
    # canary. Also reserve GSM8K parity questions across reused source tasks.
    parity = pinned(legacy / "decoded/gsm8k-main-test.jsonl").splitlines()[:10]
    groups["early_diagnostics"] = stems(r["key"] for r in plan["rows"][:26]) | {
        canonical(json.loads(line)["question"]) for line in parity
    }
    return groups, set(prefix), bridge(panel)


def counts(rows):
    return {mask: sum(r["masks"][mask] for r in rows) for mask in MASKS}


def build_manifest():
    data = dialogues(HERE.parents[4] / "third_party/MathTutorBench/datasets")
    flags = masks()
    require(data.keys() == flags.keys(), "overlap keys differ")
    stem = {k: canonical(r["problem"]) for k, r in data.items()}
    require(all(flags[k]["missing_stem"] == (not v) for k, v in stem.items()), "blank mismatch")
    groups, prefix, old_panel = exclusions(data)
    excluded = set().union(*groups.values())
    familiar = {stem[k] for k in prefix}
    old_stems = {stem[k] for k in old_panel} - {""}
    eligible = {k for k in data if stem[k] and stem[k] not in excluded}
    rank = {k: sha(SALT + k) for k in eligible}
    # Ascending SHA within each stratum and exposure tier. Neither cached draft,
    # score, solution, training mask nor outcome of a new policy drives the draw.
    def order(k):
        return (k in prefix, stem[k] in familiar, rank[k], k)

    rows, pure, pools = [], [], {}
    for task in STRATA.values():
        pool = [k for k in eligible if k.startswith(task + "/")]
        require(len(pool) >= 32, "insufficient eligible rows in " + task)
        selected = sorted(pool, key=order)[:32]
        pure.extend(sorted(pool, key=lambda k: (rank[k], k))[:32])
        pools[task] = dict(eligible=len(pool), outside_prefix_keys=len(set(pool) - prefix),
                           outside_prefix_stems=sum(stem[k] not in familiar for k in pool),
                           selected_prefix_keys=len(set(selected) & prefix),
                           selected_prefix_stems_rows=sum(stem[k] in familiar for k in selected))
        for k in selected:
            record = data[k]
            public = public_context(record["problem"], record["dialog_history"][:-1])
            rows.append(dict(key=k, task=task.split("_")[0],
                             difficulty="hard" if task.endswith("_hard") else "normal",
                             stem_sha256=sha(stem[k]), public_sha256=digest(public),
                             rank_sha256=rank[k], masks=flags[k],
                             prefix_919_key=k in prefix, prefix_919_stem=stem[k] in familiar,
                             full320_key=k in old_panel, full320_stem=stem[k] in old_stems))

    rows.sort(key=lambda r: (r["rank_sha256"], r["key"]))
    keys = {r["key"] for r in rows}
    chosen = {stem[k] for k in keys}
    require(len(keys) == 128 and not (chosen & excluded) and "" not in chosen, "assignment leakage")
    return dict(
        salt=SALT, strata=pools, rows=rows, overlap=counts(rows),
        order="Within each stratum prefer new 919 stems, then new keys, then unreviewed keys. "
              "Take 32 by ascending SHA256(salt+key) within tiers. Execute globally by SHA256.",
        normalization="NFKC, casefold, collapse whitespace. Exclude every task and variant of each dev stem.",
        sources_sha256=INPUT_SHA256 | DATA_SHA256, direct_sha256=DIRECT_SHA256,
        dev_sources={name: dict(stems=len(group), commitment=digest(sorted(map(sha, group))),
                               overlap=len(group & chosen)) for name, group in groups.items()},
        exclusions=dict(blank_rows=sum(not s for s in stem.values()),
                        dev_stems=len(excluded & set(stem.values())), dev_rows=sum(s in excluded for s in stem.values()),
                        eligible_rows=len(eligible), selected_dev_stems=len(chosen & excluded)),
        selected=dict(keys=len(keys), stems=len(chosen), public_contexts=len({r["public_sha256"] for r in rows}),
                      prefix_919_keys=sorted(keys & prefix), prefix_919_stems=len(chosen & familiar),
                      prefix_919_stem_rows=sum(r["prefix_919_stem"] for r in rows),
                      full320_keys=len(keys & old_panel), full320_stems=len(chosen & old_stems)),
        pure_hash_sensitivity=dict(prefix_919_keys=len(set(pure) & prefix),
                                   prefix_919_stem_rows=sum(stem[k] in familiar for k in pure),
                                   keys_sha256=digest(sorted(pure))),
        overlap_by_stratum={task: counts([r for r in rows if r["key"].startswith(task + "/")])
                            for task in STRATA.values()},
    )


def load_manifest(path=PATH):
    raw = Path(path).read_bytes()
    require(sha(raw) == MANIFEST_SHA256, "pilot assignment digest mismatch")
    doc = json.loads(raw)
    require(doc["direct_sha256"] == DIRECT_SHA256 and
            Counter(r["key"].split("/")[0] for r in doc["rows"]) == Counter(dict.fromkeys(STRATA.values(), 32))
            and len({r["key"] for r in doc["rows"]}) == 128, "invalid assignment")
    return doc


def _read_cache(root, model, *, scoring):
    require(model in DIRECT_SHA256, "unexpected draft model")
    directory = Path(root).resolve() / "outputs/mtb" / model / "direct"
    path = directory / "generations.sqlite"
    require(path.resolve() == path and json.loads((directory / "complete.json").read_bytes()) ==
            dict(rows=10602, model=model, arm="direct"), "unsealed direct cache")

    def check():
        require(not any(Path(str(path) + suf).exists() for suf in ("-wal", "-journal"))
                and sha(path.read_bytes()) == DIRECT_SHA256[model], "active or altered direct cache")

    check()
    assignments = {r["key"]: r for r in load_manifest()["rows"]}
    expected = {f"{task}/{i}" for task, n in COUNTS.items() for i in range(n)}
    columns = ("key,prompt_sha,json_extract(record,'$.key'),json_extract(record,'$.text'),"
               "json_extract(record,'$.score_context.question'),json_extract(record,'$.score_context.history')")
    if scoring:
        columns += ",json_extract(record,'$.score_context')"
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("pragma query_only=on")
        require(db.execute("pragma quick_check").fetchall() == [("ok",)], "direct database failed")
        all_keys = [k for k, in db.execute("select key from results")]
        require(len(all_keys) == 10602 and set(all_keys) == expected, "incorrect direct universe")
        query = f"select {columns} from results where key in ({','.join('?' for _ in assignments)})"
        records = {k: fields for k, *fields in db.execute(query, tuple(assignments))}
    check()
    require(records.keys() == assignments.keys(), "missing pilot cache records")
    result = {}
    for k, item in assignments.items():
        prompt_sha, identity, text, question, history, *score = records[k]
        ctx = public_context(question, json.loads(history))
        require(k == identity and re.fullmatch("[a-f0-9]{64}", prompt_sha)
                and digest(ctx) == item["public_sha256"]
                and sha(canonical(question)) == item["stem_sha256"], "wrong draft context at " + k)
        if scoring:
            result[k] = dict(key=k, text=public_text(text), prompt_sha=prompt_sha, score_context=json.loads(score[0]))
        else:
            result[k] = dict(key=k, text=public_text(text), prompt_sha=prompt_sha, **ctx)
    return result


def load_direct(root, model):
    """Return only the immutable visible draft, public prompt inputs, key and prompt digest."""
    return _read_cache(root, model, scoring=False)


def load_score_records(root, model):
    """Evaluator only. Require exact independent source parity for every scoring context."""
    records = _read_cache(root, model, scoring=True)
    data = dialogues(Path(root) / "data/MathTutorBench/datasets")
    for k, row in records.items():
        source = data[k]
        *history, teacher = source["dialog_history"]
        expected = dict(question=source["problem"], history=history, teacher=teacher["text"],
                        solution=source["reference_solution"])
        require(teacher["user"] in ("Tutor", "Teacher") and
                digest(row["score_context"]) == digest(expected), "scoring context mismatch at " + k)
    return records


def serialize(doc):
    return (json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n").encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    blob = serialize(build_manifest())
    if args.check:
        require(blob == PATH.read_bytes() and load_manifest() == json.loads(blob), "manifest drift")
    else:
        with PATH.open("xb") as f:
            f.write(blob)
    print(sha(blob))
