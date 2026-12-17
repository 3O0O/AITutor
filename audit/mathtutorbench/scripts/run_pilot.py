"""Check frozen inputs, run a loopback candidate, or score its outputs."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing, redirect_stdout
import fcntl
import hashlib
from http.client import HTTPConnection
import io
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile


AUDIT = Path(__file__).resolve().parents[1]
DATA = AUDIT / "data"
OUT = AUDIT / "pilot"
MODEL = "Qwen/Qwen2.5-Math-7B-Instruct"
SEED = 1729
REQUESTS_SHA256 = "806148341773cde6e99e3425da0b8d6a166231b7b2fb8221e8a223503b07d3c7"
KEY_SHA256 = "1a057018f07efdc69909a0b42a8422c2893f117931eb71103319f761c83623bf"
ARMS = {"direct", "m2"}
BRIDGES = {"scaffolding_generation": "mathdial_bridge",
           "scaffolding_generation_hard": "mathdial_bridge_hard"}
LOCATION = "mistake_location"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def save(path, value):
    # Atomic, same-volume replacement. A later invocation can resume after any
    # complete HTTP response whose record made it to this directory.
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as tmp:
        json.dump(value, tmp, indent=2, ensure_ascii=False)
        tmp.write("\n")
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)


def frozen_file(name, expected):
    value = (DATA / name).read_bytes()
    require(hashlib.sha256(value).hexdigest() == expected, f"Changed frozen file {name}")
    return value


def requests():
    rows = [json.loads(s) for s in frozen_file("pilot_requests.jsonl", REQUESTS_SHA256).splitlines()]
    ids = [r["id"] for r in rows]
    require(rows and len(ids) == len(set(ids)), "Missing requests or duplicated ID")
    for r in rows:
        require(isinstance(r["id"], str) and r["id"] and isinstance(r["prompt"], str) and r["prompt"].strip()
                and type(r["max_tokens"]) is int and r["max_tokens"] > 0 and isinstance(r["stop"], list)
                and all(isinstance(s, str) and s for s in r["stop"]), f"Invalid frozen request {r['id']}")
    return rows


def wire(r):
    return {"model": MODEL, "temperature": 0, "seed": SEED,
            **{k: r[k] for k in ("prompt", "stop", "max_tokens")}}


def record_info(r):
    payload = json.dumps(wire(r), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    name = hashlib.sha256(r["id"].encode()).hexdigest()
    return OUT / "responses" / (name + ".json"), hashlib.sha256(payload).hexdigest(), payload


def load_record(path, request_id, fingerprint):
    rec = json.loads(path.read_text())
    require(rec["id"] == request_id and rec["request_sha256"] == fingerprint and rec["model"] == MODEL
            and rec["finish_reason"] in {"stop", "length"} and isinstance(rec["text"], str),
            f"Existing prediction is incompatible with {request_id}")
    return rec


def generate(rows):
    # http.client sends exactly one direct request. It ignores proxy environment
    # variables, never follows redirects, and supplies no auth header.
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "generation.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for r in rows:
            request_id = r["id"]
            path, fingerprint, payload = record_info(r)
            if path.exists():
                load_record(path, request_id, fingerprint)
                continue
            print(f"Submitting {request_id} to localhost:8000", flush=True)
            with closing(HTTPConnection("localhost", 8000, timeout=180)) as conn:
                conn.request("POST", "/v1/completions", payload, {"Content-Type": "application/json"})
                response = conn.getresponse()
                require(response.status == 200, f"{request_id} HTTP {response.status}; generation stopped")
                body = json.load(response)
            require(body.get("model") == MODEL and len(body["choices"]) == 1,
                    f"{request_id} incompatible completion response")
            choice = body["choices"][0]
            require(isinstance(choice.get("text"), str) and choice.get("finish_reason") in {"stop", "length"},
                    f"{request_id} invalid completion")
            save(path, {"id": request_id, "model": MODEL, "seed": SEED, "request_sha256": fingerprint,
                        "text": choice["text"].strip(), "finish_reason": choice["finish_reason"],
                        "usage": body.get("usage")})


def read_key(rows):
    key = json.loads(frozen_file("pilot_key.json", KEY_SHA256))
    require(set(key) == {r["id"] for r in rows}, "Key and request IDs differ")
    pairs = defaultdict(dict)
    for r in rows:
        m = key[r["id"]]
        task, variant, target = m["task"], m["variant"], m["target"]
        require(m["arm"] in ARMS and type(m["source_index"]) is int and m["source_index"] >= 0,
                f"Invalid arm/source for {r['id']}")
        require((task == LOCATION and type(target) is int and
                 ((variant == "correct" and target == 0) or (variant == "error" and target > 0)))
                or (task in BRIDGES and variant == "dialog" and isinstance(target, str)),
                f"Invalid task/variant/target for {r['id']}")
        pair = pairs[task, m["source_index"], variant]
        require(m["arm"] not in pair, f"Duplicate arm for {r['id']}")
        pair[m["arm"]] = (target, r["max_tokens"], r["stop"])
    for unit, pair in pairs.items():
        require(set(pair) == ARMS and pair["direct"] == pair["m2"], f"Unpaired policy or target at {unit}")
    return key


def score(rows, key):
    from sklearn.metrics import f1_score
    from scorer_checks import COMMIT, ROOT, upstream
    require(subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip() == COMMIT,
            "Upstream revision differs")
    groups = defaultdict(list)
    for r in rows:
        path, fingerprint, _ = record_info(r)
        require(path.is_file(), f"Missing prediction {r['id']}")
        m = key[r["id"]]
        pred = load_record(path, r["id"], fingerprint)
        groups[m["arm"], m["task"]].append((r["id"], m, pred))
    location_file = "tasks/mistake_location.py"
    parse = upstream(location_file, "MistakeLocationTask.parse_response")
    compute = upstream(location_file, "MistakeLocationTask.compute_metrics", f1_score=f1_score)
    bridge_loader = upstream("dataloaders/mathbridge.py", "MathBridge.load", json=json)
    from types import SimpleNamespace
    bridges = {task: bridge_loader(SimpleNamespace(file_path=ROOT / "datasets" / (name + ".json")))
               for task, name in BRIDGES.items()}
    results = OUT / "results"
    results.mkdir(parents=True, exist_ok=True)
    report, outcome = {}, defaultdict(dict)
    for (arm, task), entries in sorted(groups.items()):
        summary = {"n": len(entries), "empty": sum(not p["text"] for _, _, p in entries),
                   "length_capped": sum(p["finish_reason"] == "length" for _, _, p in entries)}
        report.setdefault(arm, {})[task] = summary
        if task == LOCATION:
            labels, predicted, per_id = [], [], {}
            for request_id, m, pred in entries:
                step = parse(None, pred["text"])
                labels.append(m["target"])
                predicted.append(step)
                per_id[request_id] = {"prediction": step, "target": m["target"],
                                      "no_digits": re.search(r"\d+", pred["text"]) is None}
                outcome[(m["source_index"], m["variant"])][arm] = step == m["target"]
            with redirect_stdout(io.StringIO()):
                summary["native"] = compute(None, predicted, labels)
                keep = [j for j, (_, meta, _) in enumerate(entries) if meta["source_index"] != 307]
                summary["sensitivity_without_source_307"] = {
                    "n": len(keep), "native": compute(None, [predicted[j] for j in keep], [labels[j] for j in keep])}
            summary["no_digits"] = sum(d["no_digits"] for d in per_id.values())
            summary["strict_integer_only"] = sum(bool(re.fullmatch(r"\d+", p["text"])) for _, _, p in entries)
            for name, condition in (("exact_on_errors", lambda y: y > 0), ("specificity", lambda y: y == 0)):
                pairs = [(p, y) for p, y in zip(predicted, labels) if condition(y)]
                summary[name] = {"correct": sum(p == y for p, y in pairs), "total": len(pairs)}
            summary["by_id"] = per_id
            continue
        is_question = upstream("tasks/" + task + ".py", "_is_question")
        hits = sum(is_question(p["text"]) for _, _, p in entries)
        summary["native_question_match"] = hits / len(entries)
        prepared = []
        for request_id, m, pred in entries:
            row = bridges[task][m["source_index"]]
            require(row["ground_truth_response"]["text"] == m["target"], f"Teacher target changed for {request_id}")
            prepared.append({"audit_id": request_id, "source_index": m["source_index"], "problem": row["question"],
                             "reference_solution": row["reference_solution"], "dialog_history": row["conversation_json"],
                             "dialog_formatted": row["dialog_history"], "ground_truth_response": row["ground_truth_response"],
                             "generated_teacher_utterance": pred["text"]})
        require(len(prepared) >= 11, f"{task} has fewer than 11 rows; upstream RM formatter indexes row 10")
        save(results / f"generations-{arm}-{task}.json", prepared)
        # RM opens ./results/results-<arm>.yaml before updating it. JSON {} is valid YAML.
        yaml_path = results / f"results-{arm}.yaml"
        if not yaml_path.exists():
            save(yaml_path, {})
    report["paired_location"] = dict(Counter("tie" if x["m2"] == x["direct"] else
                                             ("m2_win" if x["m2"] else "m2_loss") for x in outcome.values()))
    save(results / "pilot_scores.json", report)
    print(f"Scores and GPU reward-model inputs in {results}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    for flag in ("--check", "--generate", "--score", "--reward"):
        mode.add_argument(flag, action="store_true")
    args = ap.parse_args()
    rows = requests()
    if args.generate:
        generate(rows)
        return
    key = read_key(rows)
    if args.score:
        score(rows, key)
    elif args.reward:
        score(rows, key)
        score_reward()
    else:
        counts = Counter((v["arm"], v["task"]) for v in key.values())
        print(f"{len(rows)} paired-arm requests, model {MODEL}, seed {SEED}")
        for (arm, task), n in sorted(counts.items()):
            print(f"  {arm} {task} {n}")


def score_reward():
    """Run the original scalar scorer with an explicit Hub revision and audit-only cwd."""
    import importlib.util
    from types import SimpleNamespace
    from huggingface_hub import snapshot_download

    model_card = json.loads((DATA / "rm/hub.json").read_bytes())
    revision = "b1cf3e323398713e10ed88a4dbfa27f4a8f3b8dc"
    require(model_card["sha"] == revision, "Unexpected reward-model revision")
    model = snapshot_download(model_card["id"], revision=revision, cache_dir=str(DATA / "hf-cache"))
    module_path = AUDIT.parents[1] / "third_party/MathTutorBench/reward_model/compute_scaffolding_score.py"
    spec = importlib.util.spec_from_file_location("native_scaffolding_score", module_path)
    native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)
    native.set_seed(42)
    # The original scorer resolves results YAML from cwd and also consults its CLI args.
    os.chdir(OUT)
    for arm in sorted(ARMS):
        for task in BRIDGES:
            path = str(OUT / "results" / f"generations-{arm}-{task}.json")
            native.args = SimpleNamespace(data_path=path)
            native.evaluate_preference_accuracy(model, path, batch_size=1)


if __name__ == "__main__":
    main()
