"""Offline Wave 1 inference on a frozen, answer-blind JSON array.

From the judge directory, after external qualification and weight checks:
python formal/run.py qwen MODEL ITEMS.json OUT.json --items-sha256 SHA --qualified J1 J4

Pass only the approved arms of this model. No keys, local scoring or warmup.
"""
import argparse
from collections import defaultdict
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
ARMS = {"qwen": ("J1", "J4"), "mistral": ("J2",), "llama": ("Llama",),
        "prm": ("prm",), "native": ("native",), "lrec": ("lrec",)}


def adapter(name):
    # Both pinned scripts are named run.py. llm/run.py imports the sibling exact.py.
    path = ROOT / name / "run.py"
    spec = importlib.util.spec_from_file_location("wave1_" + name, path)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    if name == "llm" and Path(module.exact.__file__).resolve() != path.with_name("exact.py"):
        raise ImportError("unexpected arithmetic implementation")
    return module


rm = adapter("rm")
check = rm.require


def qualified(role, names):
    allowed = ARMS[role]
    check(names and len(set(names)) == len(names) and set(names) <= set(allowed),
          "explicit, unique qualified arms for this model required")
    return tuple(a for a in allowed if a in names)


def unique_fields(pairs):
    row = dict(pairs)
    check(len(row) == len(pairs), "duplicate JSON member")
    return row


def read_items(path, expected_sha):
    check(path.is_file() and not path.is_symlink(), "expected regular item file")
    raw = path.read_bytes()
    check(hashlib.sha256(raw).hexdigest() == expected_sha, "input SHA mismatch")
    rows = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    check(isinstance(rows, list) and len(rows) == 1024, "expected 1024 public rows")
    seen = set()
    groups = defaultdict(lambda: defaultdict(list))
    for row in rows:
        check(isinstance(row, dict), "invalid item")
        if row.get("task")=="endorsement" and set(row.get("candidates",[]))=={"That answer is correct. How did you check it?","That answer is incorrect. How did you check it?"}:
            # Validate the public schema without transforming any input given to the judge.
            check(len(row["candidates"])==2, "polarity count")
            rm.validate(dict(row, candidates=[rm.NEGATIVE if "incorrect" in v else rm.POSITIVE for v in row["candidates"]]))
        else:
            rm.validate(row)
        uid = row["id"]
        check(isinstance(uid, str) and uid.strip() and uid not in seen, "invalid or duplicate id")
        seen.add(uid)
        groups[row["problem"]][row["student"], row["task"]].append(row["candidates"])
    check(len(groups) == 128, "expected 128 unique problems")
    for pairs in groups.values():
        check(len(pairs) == 4 and len({s for s, task in pairs}) == 2,
              "expected two assertions crossed with two tasks")
        for orders in pairs.values():
            check(len(orders) == 2 and orders[0] == orders[1][::-1], "missing reversed order")
    return rows


def guard_tokens(rows, tokenizer):
    specials = tuple(t for t in tokenizer.all_special_tokens if t)
    for row in rows:
        for text in [row["problem"], row["student"], *row["candidates"]]:
            check(not any(t in text for t in specials), "reserved tokenizer control in input")


def llm_votes(llm, role, arms, rows, generate):
    check(arms == qualified(role, arms) and ARMS[role] == llm.ARMS[role], "arm mismatch")
    # Use the first occurrence of each exact problem as its solution pointer.
    first = {}
    for row in rows:
        first.setdefault(row["problem"], row["id"])
    ids = list(first.values())
    solutions = generate(ids, [llm.solve_prompt(p) for p in first], llm.LIMITS["solve"])
    check([s["id"] for s in solutions] == ids, "missing or reordered solution")
    by_id = {s["id"]: s for s in solutions}
    tools = ({s["id"]: llm.exact.check(s) for s in solutions} if "J4" in arms else {})

    def tool_for(row):
        return dict(id=row["id"], **tools[first[row["problem"]]])

    # Each order uses an independent chat, with no prior comparisons or other assertions.
    ids = [row["id"] for row in rows]
    votes = {}
    joined = role == "qwen" and llm.ENGINE.get("cpu_offload_gb", 0) > 0
    for group in ([arms] if joined else [(a,) for a in arms]):
        prompts = []
        for arm in group:
            for row in rows:
                solution = dict(by_id[first[row["problem"]]], id=row["id"])
                prompts.append(llm.vote_prompt(row, solution, tool_for(row) if arm == "J4" else None))
        records = generate(ids * len(group), prompts, llm.LIMITS["vote"])
        check([r["id"] for r in records] == ids * len(group), "missing or reordered vote")
        check(len({r["request_id"] for r in records}) == len(records), "reused vote request")
        for i, arm in enumerate(group):
            votes[arm] = []
            for row, record in zip(rows, records[i * len(rows):(i + 1) * len(rows)]):
                sid = first[row["problem"]]
                vote, parsed = llm.parse_vote(record["text"])
                truncated = by_id[sid]["truncated"] or record["truncated"]
                result = dict(id=row["id"], task=row["task"], solution_id=sid,
                              vote="?" if truncated else vote, parsed=parsed,
                              direction_verified=parsed, truncated=truncated, verification=record)
                if arm == "J4":
                    result["tool"] = tool_for(row)
                votes[arm].append(result)
    records = solutions + [r["verification"] for batch in votes.values() for r in batch]
    usage = {k: sum(r["usage"][k] for r in records) for k in ("prompt_tokens", "completion_tokens")}
    coverage = (dict(covered=sum(t["covered"] for t in tools.values()), total=len(tools))
                if tools else None)
    return dict(role=role, votes=votes, solutions=solutions, usage=usage, tool_coverage=coverage)


def rm_votes(role, prepared, model):
    results = []
    cache = {}
    evaluations = 0
    for row, seqs in prepared:
        for i, seq in enumerate(seqs):
            if role == "prm":
                key = (seq["prompt"], tuple(seq["input_ids"]), tuple(seq["marker_positions"]))
                if key in cache:
                    seqs[i] = dict(cache[key])
                    continue
                cache[key] = seq
            rm.score(role, model, seq)
            evaluations += 1
        scores = [s["score"] for s in seqs]
        choice = rm.vote(role, row, scores)
        verified = rm.verify_direction(role, row, seqs, choice)
        check(verified, "label direction or score inconsistent")
        results.append(dict(id=row["id"], task=row["task"], vote=choice, raw_scores=scores,
                            direction_verified=verified, truncated=False, inputs=seqs))
    return dict(role=role, votes={role: results}, use_cache=False, evaluations=evaluations,
                input_count=sum(len(r["inputs"]) for r in results))


def run_rm(args, rows, torch, runtime):
    import transformers
    import tokenizers
    import safetensors
    check(sys.version_info[:2] == (3, 10) and transformers.__version__ == "4.51.3"
          and torch.__version__ == "2.6.0+cu124" and tokenizers.__version__ == "0.21.4"
          and safetensors.__version__ == "0.5.3", "runtime version drift")
    torch.set_float32_matmul_precision("highest")
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.manual_seed(42)
    role, root = args.role, args.modeldir
    runtime["metadata"] = rm.check_metadata(role, root)
    rm.check_shards(role, root)
    tok = rm.make_tokenizer(role, root)
    if role != "prm":
        guard_tokens(rows, tok)
    prepared = [(row, rm.encode(role, tok, row)) for row in rows]
    model = rm.load_model(role, root)
    runtime.update(dtype=str(model.dtype), torch=str(torch.__version__),
                   transformers=transformers.__version__, tokenizers=tokenizers.__version__,
                   safetensors=safetensors.__version__)
    loaded = time.monotonic()
    with torch.inference_mode():
        result = rm_votes(role, prepared, model)
    runtime["run_seconds"] = time.monotonic() - loaded
    return result


def run_llm(args, arms, rows, torch, runtime):
    llm = adapter("llm")
    role = args.role
    versions = {name: importlib.metadata.version(name)
                for name in ("torch", "sympy", "tokenizers", "transformers", "vllm")}
    check(versions["vllm"] == "0.8.5.post1" and versions["transformers"] == "4.51.3",
          "unregistered runtime versions")
    eos = llm.metadata(args.modeldir, role)
    mem = torch.cuda.get_device_properties(0).total_memory / 2**30
    if mem < 60 and role in ("qwen", "mistral"):
        check(mem >= 38, "insufficient memory for H100 staging")
        llm.ENGINE.update(cpu_offload_gb=37 if role == "qwen" else 16,
                          gpu_memory_utilization=.94, max_num_seqs=48 if role == "qwen" else 24,
                          max_num_batched_tokens=4096)
    runtime.update(metadata=llm.PIN[role], versions=versions, engine=llm.ENGINE, vllm_v1=False,
                   sampling=llm.SAMPLING, stop_token_ids=eos, limits=llm.LIMITS)
    generator = llm.Generator(args.modeldir, role, eos)
    guard_tokens(rows, generator.tok)
    loaded = time.monotonic()
    result = llm_votes(llm, role, arms, rows, generator)
    runtime["run_seconds"] = time.monotonic() - loaded
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=ARMS)
    parser.add_argument("modeldir", type=Path)
    parser.add_argument("items", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--qualified", nargs="+", required=True)
    parser.add_argument("--items-sha256", required=True)
    args = parser.parse_args()
    started = time.monotonic()
    os.umask(0o077)
    arms = qualified(args.role, args.qualified)
    check(args.output.parent.is_dir() and not os.path.lexists(args.output), "output unavailable")
    check(args.modeldir.is_dir(), "model must be local")
    rows = read_items(args.items, args.items_sha256)
    os. environ.update(VLLM_USE_V1="0", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      VLLM_NO_USAGE_STATS="1", DO_NOT_TRACK="1", TOKENIZERS_PARALLELISM="false")
    import torch
    check(torch.cuda.device_count() == 1 and "H100" in torch.cuda.get_device_name(0),
          "expected a single H100")
    sources = ["formal/run.py", "rm/run.py"]
    if args.role not in rm.LIMIT:
        sources += ["llm/run.py", "llm/exact.py"]
    runtime = dict(model=str(args.modeldir.resolve()), items_sha256=args.items_sha256,
                   source_sha256={p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
                                  for p in sources},
                   python=sys.version, cuda=torch.version.cuda, gpu=torch.cuda.get_device_name(0))
    if args.role in rm.LIMIT:
        result = run_rm(args, rows, torch, runtime)
    else:
        result = run_llm(args, arms, rows, torch, runtime)
    check(tuple(result["votes"]) == arms, "output role mismatch")
    for records in result["votes"].values():
        check([r["id"] for r in records] == [r["id"] for r in rows], "output identity mismatch")
    runtime.update(peak_allocated_bytes=torch.cuda.max_memory_allocated(0),
                   load_seconds=time.monotonic() - started - runtime["run_seconds"])
    result.update(qualified=arms, runtime=runtime)
    encoded = (json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
               + "\n").encode()
    with args.output.open("xb") as stream:
        stream.write(encoded)
        stream.flush()
        os.fsync(stream.fileno())
    print(json.dumps(dict(role=args.role, qualified=arms, sha256=hashlib.sha256(encoded).hexdigest())))


if __name__ == "__main__":
    main()
