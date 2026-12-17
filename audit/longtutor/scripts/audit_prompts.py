"""Build release-faithful prompts, freeze nested dev inputs and estimate tokens locally."""
import contextlib
import hashlib
import inspect
import json
import math
import os
import statistics
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

AUDIT = Path(__file__).resolve().parents[1]
UPSTREAM = AUDIT.parents[1] / "third_party" / "LongTutor"
DS_SHA = "cd050be35cae877f8f0aa847f45aa87e23835a56ca32b29b28545597852784e5"
sys.dont_write_bytecode = True
sys.path.insert(0, str(UPSTREAM / "scripts"))
os. environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "longtutor-mpl"))
os. environ["TIKTOKEN_CACHE_DIR"] = str(AUDIT / "tokenizers")

import tiktoken
from tokenizers import Tokenizer

import compute_ai_tutor_eval_metrics as grader
import compute_history_stats as history
import eval_ai_tutor as tutor
import gpt_memory_diagnose as schema
from openai_helper import _iter_jsonl, build_messages


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_line(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def quartiles(values):
    ordered = sorted(values)
    return dict(min=ordered[0], median=statistics.median(ordered),
                p90=ordered[math.ceil(0.9 * len(ordered)) - 1], max=ordered[-1])


def xes_segmenter():
    # Load the actual commented XES function in the pinned release.
    source = inspect.getsource(history)
    start = source.index("# def _concept_segments(")
    end = source.index("\ndef _concept_segments(", start)
    lines = [line.removeprefix("# ") for line in source[start:end].splitlines()]
    scope = vars(history).copy()
    exec("\n".join(lines), scope)
    return scope["_concept_segments"]


def select_gold(annotations, size):
    # Rank within diagnosis × original file half. Alternate the odd seat.
    groups = defaultdict(list)
    for line, row in enumerate(annotations, 1):
        half = int(line > len(annotations) // 2)
        digest = sha(("42|" + row["_key"]).encode())
        groups[row["diagnosis"], half].append((digest, row["_key"]))
    selected = set()
    for index, label in enumerate(schema.DIAGNOSES):
        quota = size // len(schema.DIAGNOSES)
        for half in (0, 1):
            n = quota // 2 + int(quota % 2 and half == index % 2)
            selected.update(key for _, key in sorted(groups[label, half])[:n])
    assert len(selected) == size
    return selected


def tutor_reference(row):
    return {"memory": [{"id": f"Q{i}", "answer": m["answer"]}
                       for i, m in enumerate(row["memory"], 1)],
            **{k: row[k] for k in ("diagnosis", "reason", "strategy", "content")}}


def judge_estimate(row, enc):
    """Replay only judge prompt construction using the released draft as a proxy prediction."""
    counters = Counter()

    def capture(*, messages, **kwargs):
        system, user = (message["content"] for message in messages)
        if user.startswith("TASK:memory:"):
            task = "memory"
        elif user.startswith("TASK:diagnosis"):
            task = "diagnosis"
        elif user.startswith("GOLD:"):
            task = "teaching"
        else:
            raise ValueError("Unexpected judge prompt")
        counters[task + "_calls"] += 1
        counters[task + "_input"] += sum(len(enc.encode_ordinary(m)) for m in (system, user))
        # Assumed output allowance for a rationale; match decisions use compact JSON.
        counters[task + "_output"] += (128 if task == "teaching" else
                                      max(len(enc.encode_ordinary(x)) for x in
                                          ('{"match":true}', '{"match":false}')))
        if task != "teaching":
            return '{"match":false}'
        fields = ("history_score", "strategy_score", "coherence_score",
                  "comprehension_score", "overall_score")
        return json.dumps(dict.fromkeys(fields, 1) | {"reason": "mock"})

    cfg = grader.GradeConfig("offline", 0, 2500, 1, False)
    with patch.object(grader, "chat_completion_with_retry", capture):
        scored = grader._process_one_sample(key=row["_key"], pred=row["_draft"],
                                            gold=row, grade_cfg=cfg)
    assert counters["teaching_calls"] == 1 and scored["content_scores"] is not None
    return counters


def main():
    if os.getenv("PYTHONHASHSEED") != "42":
        sys.exit("Run with PYTHONHASHSEED=42 (official system prompt uses a set).")
    tokenizer_dir = AUDIT / "tokenizers"
    deepseek_file = tokenizer_dir / "deepseek-v3.2.json"
    o200k_file = tokenizer_dir / "fb374d419588a4632f3f557e76b4b70aebbca790"
    # All tokenizer data must be local and hash-pinned before encoding.
    expected = {o200k_file: "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d",
                deepseek_file: DS_SHA}
    for file, digest in expected.items():
        if sha(file.read_bytes()) != digest:
            raise ValueError(f"Tokenizer digest mismatch for {file.name}")
    o200k = tiktoken.get_encoding("o200k_base")
    ds = Tokenizer.from_file(str(deepseek_file))
    ds.no_truncation()
    ds.no_padding()

    def token_lengths(text):
        return (len(ds.encode(text, add_special_tokens=False).ids),
                len(o200k.encode_ordinary(text)))

    source_dir = UPSTREAM / "data"
    gold = list(_iter_jsonl(source_dir / "XES3G5M/human_an_updated.jsonl"))
    slices = {n: select_gold(gold, n) for n in (60, 100)}
    assert slices[60] <= slices[100]
    saved = {n: [] for n in slices}
    stats = {"tokenizer_sha256": {f.name: d for f, d in expected.items()}, "corpora": {}, "slices": {}}
    corpus_records = defaultdict(list)
    system_cache = {}
    with tempfile.TemporaryDirectory(prefix="longtutor-hist-") as work:
        for source, splits in (("XES3G5M", ("human_an_updated", "pipeline_an_scale")),
                               ("MOOCRadar", ("pipeline_an",))):
            lookup = {}
            for split in splits:
                for line, row in enumerate(_iter_jsonl(source_dir / source / (split + ".jsonl")), 1):
                    assert row["_key"] not in lookup
                    lookup[row["_key"]] = (source + "/" + split, line, row)
            features_file = Path(work) / (source + ".jsonl")
            qbank = history.load_questions_map(source_dir / source / "questions.jsonl")
            seqs = source_dir / source / "sequences_long.jsonl"
            segment = xes_segmenter() if source == "XES3G5M" else history._concept_segments
            with patch.object(history, "_concept_segments", segment), open(os.devnull, "w") as devnull:
                with contextlib.redirect_stdout(devnull):
                    history.build_history_features(seqs, qbank, history.compute_global_error_rates(seqs),
                                                   features_file, recent_k=10)
            for seq_line, sample in enumerate(_iter_jsonl(features_file), 1):
                key = schema._sample_key(sample)
                corpus, gold_line, row = lookup.pop(key)
                system, user = tutor._build_prompts(sample, row)
                if system not in system_cache:
                    system_cache[system] = token_lengths(system)
                sys_ds, sys_o = system_cache[system]
                user_ds, user_o = token_lengths(user)
                n_ds, n_o = token_lengths(json_line(tutor_reference(row)))
                measurement = dict(_key=key, annotation_line=gold_line, sequence_line=seq_line,
                                   chars=len(system) + len(user),
                                   ds_input=sys_ds + user_ds, o200k_input=sys_o + user_o,
                                   ds_reference_output=n_ds, o200k_reference_output=n_o)
                corpus_records[corpus].append(measurement)
                if source == "XES3G5M" and key in slices[100]:
                    oracle = judge_estimate(row, o200k)
                    prompt_hash = sha(json_line(build_messages(system, user)).encode())
                    manifest = dict(_key=key, uid=sample["uid"], source=source,
                                    diagnosis=row["diagnosis"], gold_line=gold_line,
                                    sequence_line=seq_line, prompt_sha256=prompt_hash)
                    for n, selected in slices.items():
                        if key in selected:
                            saved[n].append((manifest, sample, row, measurement, oracle))
            assert not lookup, f"Unmatched annotations in {source}"
            print(f"Checked {source} joins and prompts", flush=True)
    with (AUDIT / "prompt_lengths.jsonl").open("w") as out:
        for corpus, rows in corpus_records.items():
            stats["corpora"][corpus] = {
                "rows": len(rows), **{field: quartiles([r[field] for r in rows]) for field in
                                     ("chars", "ds_input", "o200k_input", "ds_reference_output", "o200k_reference_output")}}
            for r in rows:
                out.write(json_line({"corpus": corpus, **r}) + "\n")
    frozen = AUDIT / "frozen"
    frozen.mkdir(exist_ok=True)
    for n, records in saved.items():
        assert len(records) == n
        records.sort(key=lambda x: x[0]["gold_line"])
        sums, judge = Counter(), Counter()
        hist = Counter()
        for m, _, _, metrics, fees in records:
            hist[m["diagnosis"], 1 + int(m["gold_line"] > len(gold) // 2)] += 1
            for field in ("chars", "ds_input", "o200k_input", "ds_reference_output", "o200k_reference_output"):
                sums[field] += metrics[field]
            judge.update(fees)
        hashes = {}
        for i, kind in enumerate(("manifest", "features", "tests")):
            file = frozen / f"dev{n}.{kind}.jsonl"
            with file.open("w") as out:
                for rec in records:
                    out.write(json_line(rec[i]) + "\n")
            hashes[file.name] = sha(file.read_bytes())
        stats["slices"][n] = dict(tutor=sums, judge_draft_proxy=judge,
                                  infer_output_cap_one_pass=3000 * n,
                                  judge_max_calls_one_pass=5 * n,
                                  judge_output_cap_one_pass=5 * n * 2500,
                                  strata={f"{lab} half {h}": v for (lab, h), v in sorted(hist.items())},
                                  sha256=hashes)
    (AUDIT / "prompt_stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
