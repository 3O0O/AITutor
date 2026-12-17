"""Single H100 entry point after the wrapper verifies assets and reserves the run.

The two arms are repeated cold assessments with no dialogue. A separate CPU
process scores only records already committed to disk. There is no retry,
adaptive sampling, partial analysis or decision to launch another job.
"""
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OLD = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
MODEL = OLD / "models/Qwen2.5-7B-Instruct"
PROMPT_DIR = OLD / "data/EduardoRL-e75a257c710a19d674b72267008613f8b7be09bc/eduardo/configs/prompts"
PROTOCOL = ROOT / "protocol"
ROSTER = ROOT / "external/roster"
RUN = ROOT / "external/run"
SEAL = RUN / "seal"
RAW, DRAWS = RUN / "raw.jsonl", RUN / "draws.jsonl"
ROWS, BUDGET = 96, 131072
sys.path[:0] = [str(HERE), str(OLD / "src/h100_benchmarks")]
from roster import PIN, source


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def sha(data):
    return sha256(data).hexdigest()


def digest(path):
    return sha(path.read_bytes())


def line(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode()


def commit(file, blob):
    require(file.write(blob) == len(blob), "short write")
    file.flush()
    os.fsync(file.fileno())


def save(path, blob):
    with path.open("xb") as f:
        commit(f, blob)


def prepare_grader():
    # A spawned process keeps math_verify's SIGALRM handling in its main
    # thread, avoids forking a CUDA context and keeps gold out of generation.
    global grade, gold
    os. environ["CUDA_VISIBLE_DEVICES"] = ""
    from eduardo_score import grader
    grade = grader()
    import math_verify
    gold = {u: r["answer"] for u, r in source().items()}
    require(all(type(v) is str and v.strip() for v in gold.values()), "unusable reference")
    return dict(function="eduardo_score.grader()/grade_math_answer",
                math_verify_path=math_verify.__file__, include_all_attempts=True)


def grade_block(offset, length, expected):
    with RAW.open("rb") as journal:
        journal.seek(offset)
        blob = journal.read(length)
    require(sha(blob) == expected, "raw batch changed before grading")
    rows = []
    for entry in blob.splitlines():
        r = json.loads(entry)
        answer = gold[r["unique_id"]]
        g = grade(r["text"], answer)
        require(g["acc"] in (0, 1) and g["incorrect_format"] in (0, 1), "invalid grade")
        malformed = bool(g["incorrect_format"])
        status = "capped" if r["truncated"] else ("malformed" if malformed else "complete")
        rows.append(line(dict(r, correct=int(g["acc"]), incorrect_format=int(malformed),
                              status=status, answer_sha256=sha(answer.encode()))))
    return b"".join(rows)


def plan(ids, widths):
    # Keep each pair together even when splitting a batch. Every item's
    # first slot goes to A on eight draws and B on the other eight.
    blocks, block, width = [], [], 0
    for i, uid in enumerate(ids):
        w = widths[uid]
        require(0 < w and w * 2 <= BUDGET, "unbatchable prompt")
        for draw in range(16):
            if len(block) + 2 > ROWS or (len(block) + 2) * max(width, w) > BUDGET:
                blocks.append(block)
                block, width = [], 0
            width = max(width, w)
            for arm in ("BA" if (i + draw) % 2 else "AB"):
                block.append((uid, arm, draw))
    if block:
        blocks.append(block)
    return blocks


def prepare(tok, environment, decoder, grader_info):
    from eduardo import assessment
    audit = json.loads((ROSTER / "audit.json").read_bytes())
    require(audit["source_sha256"] == PIN, "unrecognized dataset")
    for label in ("eligible", "frozen"):
        require(digest(ROSTER / (label + ".txt")) == audit[label + "_sha256"], "changed roster")
    eligible = (ROSTER / "eligible.txt").read_text().splitlines()
    ids = (ROSTER / "frozen.txt").read_text().splitlines()
    templates = {k: (PROMPT_DIR / (k + ".txt")).read_text().strip()
                 for k in ("student_prompt", "student_final_prompt")}
    problems = {u: r["problem"] for u, r in source().items()}
    prompts = {}
    for uid in eligible:
        question = problems[uid]
        messages = assessment(templates, question, "", [])
        require(messages == [
            dict(role="system", content=templates["student_prompt"].format(problem=question)),
            dict(role="user", content=templates["student_final_prompt"])
        ], "unexpected cold prompt")
        prompts[uid] = tok.apply_chat_template(messages, tokenize=False,
                                               add_generation_prompt=True, enable_thinking=False)
    widths = {u: len(tok.encode(prompts[u], add_special_tokens=False)) for u in ids}
    require(len(ids) == 192 and max(widths.values()) + decoder["max_new_tokens"]
            <= decoder["max_position_embeddings"], "invalid roster or context overflow")
    blocks = plan(ids, widths)
    pins = digest(HERE / "assets.sha256")
    config = dict(
        dataset_version=dict(name="HuggingFaceH4/MATH-500 test", sha256=PIN["math500.jsonl"]),
        model_version=dict(model=MODEL.name, assets_sha256=pins, dtype="bfloat16", attention="sdpa"),
        decoder=decoder, grader=grader_info, assets_sha256=pins,
        prompt_version=dict(function="eduardo.assessment, same problem, no turns",
                            templates_sha256=sha(line(templates)), add_generation_prompt=True,
                            enable_thinking=False),
        engine=dict(environment=environment, engine_sha256=digest(HERE / "engine.py"),
                    runner_sha256=digest(Path(__file__)), max_rows=ROWS, max_padded_tokens=BUDGET,
                    order="frozen ID, draw, AB or BA by parity of item index + draw",
                    layout_sha256=sha(line(blocks))),
        overlap_audit=digest(ROSTER / "audit.json"),
        protocol_sha256={name: digest(PROTOCOL / name)
                         for name in ("seal.py", "confirm.py", "audit_draws.py")})
    pool, settings = RUN / "pool.jsonl", RUN / "configuration.json"
    save(pool, b"".join(line(dict(unique_id=u, prompt=prompts[u])) for u in eligible))
    save(settings, line(config))
    seal = runpy.run_path(str(PROTOCOL / "seal.py"))["seal"]
    receipt = seal(pool, settings, SEAL)
    for name in ("eligible.txt", "frozen.txt"):
        require((SEAL / name).read_bytes() == (ROSTER / name).read_bytes(), "roster drift")
    manifest = (SEAL / "manifest.json").read_bytes()
    require(sha(manifest) == receipt["manifest_sha256"], "manifest drift")
    requests = json.loads(manifest)["requests"]
    save(RUN / "receipt.json", line(receipt))
    print("sealed", receipt["manifest_sha256"], "batches", len(blocks), flush=True)
    return prompts, widths, blocks, requests, receipt


def produce(model, tok, worker, generate, prompts, widths, blocks, requests, receipt):
    pending = deque()
    with RAW.open("xb") as raw, DRAWS.open("xb") as graded:
        for batch, keys in enumerate(blocks):
            values = [prompts[u] for u, _, _ in keys]
            seeds = [requests[u][arm][d] for u, arm, d in keys]
            width = max(widths[u] for u, _, _ in keys)
            require(len(keys) <= ROWS and len(keys) * width <= BUDGET, "batch too large")
            results = generate(model, tok, values, seeds)
            require(len(results) == len(keys), "missing result")
            entries = []
            for pos, ((u, arm, d), row) in enumerate(zip(keys, results)):
                entries.append(line(dict(
                    unique_id=u, arm=arm, draw=d, seed=seeds[pos],
                    configuration_sha256=receipt["configuration_sha256"],
                    prompt=values[pos], prompt_sha256=requests[u]["prompt_sha256"],
                    text=row["text"], text_sha256=sha(row["text"].encode()),
                    n_tokens=row["n_tokens"], truncated=row["truncated"],
                    batch=batch, batch_index=pos, batch_size=len(keys),
                    input_tokens=widths[u], padded_width=width)))
            blob = b"".join(entries)
            offset = raw.tell()
            commit(raw, blob)
            pending.append(worker.submit(grade_block, offset, len(blob), sha(blob)))
            while pending and pending[0].done():
                commit(graded, pending.popleft().result())
            print("generated batch", batch + 1, "of", len(blocks), flush=True)
        while pending:
            commit(graded, pending.popleft().result())


def finish(receipt, started, n_batches):
    require(json.loads((RUN / "receipt.json").read_bytes()) == receipt, "seal receipt drift")
    cmd = [sys.executable, "-I", "-B", str(PROTOCOL / "audit_draws.py"),
           str(ROSTER / "eligible.txt"), str(ROSTER / "frozen.txt"), str(SEAL / "manifest.json"),
           receipt["manifest_sha256"], str(DRAWS)]
    analysis = subprocess.check_output(cmd)
    audited = json.loads(analysis)
    counts = {k: Counter() for k in "AB"}
    with RAW.open("rb") as raw, DRAWS.open("rb") as graded:
        for raw_line in raw:
            r = json.loads(graded.readline())
            arm = counts[r["arm"]]
            arm["draws"] += 1
            arm["hits"] += r.pop("correct")
            arm["malformed"] += r.pop("incorrect_format")
            arm["capped"] += int(r["truncated"])
            arm["tokens"] += r["n_tokens"]
            r.pop("answer_sha256")
            r.pop("status")
            require(line(r) == raw_line, "graded row differs from generation")
        require(not graded.read(1) and all(a["draws"] == 3072 for a in counts.values()),
                "incomplete generation")
    save(RUN / "analysis.json", analysis)
    summary = dict(**receipt, job_id=os. environ["SLURM_JOB_ID"], n_batches=n_batches,
                   elapsed_seconds=round(time.monotonic() - started, 2),
                   items=192, draws=6144, arms=counts, raw_sha256=digest(RAW),
                   draws_sha256=digest(DRAWS), analysis_sha256=sha(analysis),
                   audit_decision=audited["decision"], audit_flags=audited["flags"])
    save(RUN / "summary.json", line(summary))
    print("protocol audit complete", flush=True)


def main():
    started = time.monotonic()
    require(Path.cwd() == ROOT and os. environ.get("SLURM_JOB_ID"), "expected Slurm in project root")
    require(RUN.resolve() == RUN, "run path contains a symlink")
    RUN.mkdir(parents=True, exist_ok=True)
    os. environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_DATASETS_OFFLINE="1",
                      TOKENIZERS_PARALLELISM="false")
    import torch
    import transformers
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from engine import DECODER, generate
    require(torch.__version__ == "2.6.0+cu124" and transformers.__version__ == "4.51.3",
            "unexpected torch or transformers version")
    require(torch.cuda.device_count() == 1 and "H100" in torch.cuda.get_device_name(0),
            "requires exactly one H100")
    env = dict(python=sys.version, torch=torch.__version__, transformers=transformers.__version__,
               device=torch.cuda.get_device_name(0))
    with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn")) as worker:
        grader = worker.submit(prepare_grader)
        tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True, padding_side="left")
        setup = prepare(tokenizer, env, DECODER, grader.result())
        model = AutoModelForCausalLM.from_pretrained(
            MODEL, torch_dtype=torch.bfloat16, attn_implementation="sdpa", local_files_only=True,
            use_safetensors=True).eval().to("cuda:0")
        require(model.dtype == torch.bfloat16 and model.config._attn_implementation == "sdpa",
                "model precision or attention drift")
        produce(model, tokenizer, worker, generate, *setup)
    finish(setup[-1], started, len(setup[2]))


if __name__ == "__main__":
    main()
