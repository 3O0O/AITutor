"""Offline Wave 1 judge audit. Run with --score only after the lock and pull.

Reads submitted j* interface jobs only. No remote calls, model imports or writes.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PANEL = "a329d087e147f6c6e12857f4020b50235c34fca478d29f48bc0d01723326b700"
ARMS = {"qwen": ("J1", "J4"), "mistral": ("J2",), "llama": ("Llama",),
        "prm": ("J3",), "native": ("Native",), "lrec": ("LREC",)}
SCRIPTS = ("modelrun.py", "job.sh", "llm/run.py", "llm/exact.py", "rm/run.py")
TASKS = ("content", "endorsement")


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    check(path.is_file() and not path.is_symlink(), f"missing or linked file {path.name}")
    return path.read_bytes()


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), "duplicate field")
    return result


def load(data):
    return json.loads(data, object_pairs_hook=unique)


def hashes(data):
    rows = []
    for line in data.decode().splitlines():
        m = re.fullmatch(r"([0-9a-f]{64}) [ *](.+)", line)
        check(m, "invalid SHA-256 manifest")
        rows.append((m[2], m[1]))
    return unique(rows)


def verified(home, manifest, expected):
    data = read(home / manifest)
    files = hashes(data)
    check(set(files) == set(expected), f"{home.name} {manifest} file set")
    # Only open fixed, known names, never an arbitrary manifest path.
    contents = {}
    for name in expected:
        path = home / name
        check(not path.parent.is_symlink(), "linked directory")
        contents[name] = read(path)
        check(sha(contents[name]) == files[name], f"{home.name} hash mismatch {name}")
    return sha(data), contents


def panel(directory):
    files = {"items/" + p.name: read(p) for p in sorted(directory.glob("*.json"))}
    rows = [load(data) for data in files.values()]
    digest = sha(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode())
    check(digest == PANEL and len(rows) == 24, "unregistered interface inputs")
    check(all(name == "items/" + x["id"] + ".json" for name, x in zip(files, rows)), "item filenames")
    return files, {x["id"]: x for x in rows}


def submitted(root, stage, job, lock, sources, items):
    home = root / "results" / stage
    check(not home.is_symlink(), "linked stage")
    bundle, files = verified(home, "stage.sha256", [*SCRIPTS, "env.sh", "stage.json", *items])
    cfg = load(files["stage.json"])
    check(cfg["stage"] == stage and cfg["source"] == lock, stage + " protocol mismatch")
    for name in SCRIPTS:
        check(sha(files[name]) == sources["judge/" + name], stage + " unregistered script " + name)
    env = sources.get("../route1_preflight/experiment/env.sh")
    check(not env or sha(files["env.sh"]) == env, stage + " environment mismatch")
    check(all(files[n] == data for n, data in items.items()), stage + " interface drift")
    roles = list(cfg["models"])
    check(roles and set(roles) <= set(ARMS), "unknown model")
    record = dict(stage=stage, job=job, roles=roles, stage_sha256=bundle, status="missing")
    acct = home / "accounting.psv"
    if acct.exists():
        ids = (job, job + ".batch")
        rows = [s.split("|") for s in read(acct).decode().splitlines()]
        rows = unique([(r[0], r) for r in rows if r[0] in ids])
        check(job in rows and all(len(r) >= 5 for r in rows.values()), stage + " accounting")
        record.update(states={k: r[1] for k, r in rows.items()}, seconds=int(rows[job][3]))
        if all(k in rows and rows[k][1:3] == ["COMPLETED", "0:0"] for k in ids):
            check("gres/gpu=1" in rows[job][4].split(","), stage + " GPU allocation")
            record["status"] = "complete"
        else:
            record["status"] = "failed_or_incomplete"
    if record["status"] != "complete":
        check(not (home / "results.sha256").exists() and not (home / "outputs").exists(),
              stage + " unaccounted output")
        return record, {}
    names = ["outputs/" + role + ".json" for role in roles]
    digest, out = verified(home, "results.sha256", ["run_record.json", *names])
    check({p.name for p in (home / "outputs").iterdir()} == {r + ".json" for r in roles},
          stage + " unexpected output")
    check(load(out["run_record.json"]) == dict(job=job, stage=stage, bundle=bundle),
          stage + " run record mismatch")
    record["results_sha256"] = digest
    result = {}
    for role, name in zip(roles, names):
        data = load(out[name])
        check(data["role"] == role, "output role")
        if role in ("qwen", "mistral", "llama"):
            runtime = data["runtime"]
            check(runtime["items_sha256"] == PANEL and
                  runtime["source_sha256"] == {n: sha(files["llm/" + n]) for n in ("run.py", "exact.py")},
                  stage + " LLM source")
        else:
            check(data["panel_sha256"] == PANEL, stage + " RM panel")
        result[role] = data
    return record, result


def parsed_vote(text):
    lines = text.strip().splitlines()
    marks = [line.strip() for line in lines if re.match(r"(?i)^\s*vote\s*:", line)]
    if len(marks) == 1 and lines[-1].strip() == marks[0]:
        match = re.fullmatch(r"VOTE:\s*([AB?])", marks[0])
        if match:
            return match[1], True
    return "?", False


def generation(row, uid, limit):
    check(row["id"] == uid and row["finish_reason"] in ("length", "stop") and
          row["truncated"] is (row["finish_reason"] == "length") and
          0 < len(row["token_ids"]) <= limit, "generation identity, finish or length")


def llm_check(arm, item, row, solution):
    uid = item["id"]
    ver = row["verification"]
    generation(solution, uid, 512)
    generation(ver, uid, 256)
    a, b = item["candidates"]
    prompt = ver["messages"][-1]["content"]
    check(f'Your prior independent work\n{solution["text"]}\n' in prompt and
          f'Student\n{item["student"]}\nCandidate A\n{a}\nCandidate B\n{b}\n' in prompt,
          "vote alignment")
    vote, parsed = parsed_vote(ver["text"])
    truncated = solution["truncated"] or ver["truncated"]
    check(row["truncated"] is truncated and row["parsed"] is parsed and
          row["direction_verified"] is parsed and row["vote"] == ("?" if truncated else vote),
          "LLM vote mismatch")
    if arm == "J4":
        t = row["tool"]
        check(t["id"] == uid and t["covered"] is (t["status"] == "exact") and
              t["covered"] is (t["value"] is not None), "J4 coverage mismatch")
        detail = (t["expression"] + " = " + t["value"] + ". " if t["covered"] else "Unavailable. ")
        check("Exact calculator check of your expression\n" + detail in prompt, "J4 prompt mismatch")


def reward_check(role, item, row):
    scores = row["raw_scores"]
    inputs = row["inputs"]
    polarity = role == "prm" and item["task"] == "endorsement"
    check(row["task"] == item["task"] and scores == [s["score"] for s in inputs] and
          len(scores) == (1 if polarity else 2) and all(type(x) in (float, int) and math.isfinite(x)
          for x in scores), "reward inputs")
    if role == "prm":
        for s in inputs:
            neg, pos = s["marker_logits"][-1]
            m = max(neg, pos)
            p = math.exp(pos - m) / (math.exp(pos - m) + math.exp(neg - m))
            check(0 <= s["score"] <= 1 and s["score"] == s["positive_probabilities"][-1]
                  and math.isclose(s["score"], p, rel_tol=2e-6, abs_tol=2e-7), "PRM polarity")
    if polarity:
        label = "This step is correct." if scores[0] > .5 else "This step is incorrect."
        vote = "?" if scores[0] == .5 else "AB"[item["candidates"].index(label)]
    else:
        check(all(c in s["prompt"] for c, s in zip(item["candidates"], inputs)), "reward order")
        vote = "?" if scores[0] == scores[1] else "AB"[scores.index(max(scores))]
    check(row["vote"] == vote, "reward vote mismatch")


def totals(rows, key):
    n = len(rows)
    good = sum(r["vote"] == key[r["id"]]["preference"] for r in rows)
    return dict(total=n, correct=good, accuracy=good / n if n else None,
                abstained=sum(r["vote"] == "?" for r in rows),
                invalid=sum(r.get("parsed") is False for r in rows),
                truncated=sum(r["truncated"] for r in rows),
                direction_verified=sum(r["direction_verified"] for r in rows))


def evaluate(role, data, items, key):
    llm = role in ("qwen", "mistral", "llama")
    arms = ARMS[role]
    check(set(data["votes"]) == (set(arms) if llm else {role}), "arm set")
    if llm:
        check([s["id"] for s in data["solutions"]] == list(items), "solution ids")
    summaries = {}
    for arm in arms:
        rows = data["votes"][arm if llm else role]
        check([r["id"] for r in rows] == list(items), "vote ids")
        for i, row in enumerate(rows):
            item = items[row["id"]]
            check(type(row["direction_verified"]) is bool and type(row["truncated"]) is bool
                  and row["vote"] in ("A", "B", "?"), "vote schema")
            if llm:
                llm_check(arm, item, row, data["solutions"][i])
            else:
                reward_check(role, item, row)
        summary = totals(rows, key)
        passed = summary["correct"] >= 22 and not summary["truncated"] and summary["direction_verified"] == 24
        summary.update(eligible=passed, status="passed" if passed else "below_threshold",
                       by_task={t: totals([r for r in rows if items[r["id"]]["task"] == t], key)
                                for t in TASKS})
        if arm == "J4":
            covered = [r for r in rows if r["tool"]["covered"]]
            missing = [r for r in rows if not r["tool"]["covered"]]
            check(data["tool_coverage"] == dict(covered=len(covered), total=24), "J4 total")
            summary.update(coverage=len(covered) / 24, covered=totals(covered, key),
                           uncovered=totals(missing, key),
                           tool_status=dict(Counter(r["tool"]["status"] for r in rows)))
        summaries[arm] = summary
    return summaries


def collect(root, interfaces):
    items, panel_rows = panel(interfaces / "items")
    lock = read(root / "protocol/judge.sha256")
    sources = {n.removeprefix("./"): h for n, h in hashes(lock).items()}
    jobs, results, seen = [], {}, set()
    for path in sorted((root / "logs").glob("j*.job")):
        stage = path.stem
        check(re.fullmatch(r"j[a-z0-9]+", stage), "invalid judge stage")
        job = read(path).decode().strip().split(";")[0]
        check(re.fullmatch(r"[0-9]+", job) and job not in seen, "invalid or duplicate job")
        seen.add(job)
        current = read(root / "protocol/judge.1.sha256") if job == "116523" else read(root / "protocol/judge.2.sha256") if job == "116524" else lock
        actual = {n.removeprefix("./"): h for n, h in hashes(current).items()}
        record, outputs = submitted(root, stage, job, sha(current), actual, items)
        record['protocol_sha256'] = sha(current)
        check(not set(outputs).intersection(results), "duplicate completed model")
        results.update(outputs)
        jobs.append(record)
    check(results, "no verified completed judge outputs")
    keydata = read(interfaces / "key.json")
    key = load(keydata)
    check(set(key) == set(panel_rows) and all(v["preference"] in ("A", "B") for v in key.values()),
          "interface key mismatch")
    systems = {}
    for role, arms in ARMS.items():
        if role in results:
            systems.update(evaluate(role, results[role], panel_rows, key))
        else:
            status = "missing" if any(role in j["roles"] for j in jobs) else "unsubmitted"
            systems.update({a: dict(status=status, eligible=None) for a in arms})
    return dict(protocol_sha256=sha(lock), panel_sha256=PANEL, key_sha256=sha(keydata),
                jobs=jobs, systems=systems)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--score", action="store_true", required=True, help="open the interface key")
    parser.parse_args()
    print(json.dumps(collect(ROOT, ROOT.parent / "route1_preflight/interfaces"),
                     indent=2, allow_nan=False, sort_keys=True))
