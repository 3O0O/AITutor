"""Phase A. Fresh native-stop TutorRL outputs, matched surface ablation and frozen FP32 byte replay."""
import time
START = time.perf_counter()
import csv
from collections import Counter
import inspect
import itertools
import json
import math
import os
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mtb_prep import (TR, Q, NATIVE, LREC, OUT, SUM, M, P, UP, TASK, benchmark,
                      sha, digest, tasks, stopped)
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer, AutoModelForCausalLM, AutoConfig

SCORE_TYPES = ("bf16", "fp32", "lrec")
VIEWS = ("raw", "clamp", "old_raw", "old_clamp")
TIMES = {}


def clock(name, callback):
    torch.cuda.synchronize()
    before = time.perf_counter()
    result = callback()
    torch.cuda.synchronize()
    elapsed = time.perf_counter() - before
    TIMES[name] = elapsed
    print("mtb", name, "seconds", round(elapsed, 4), "MiB", round(torch.cuda.memory_allocated()/2**20), flush=True)
    return result


def read_inputs():
    for v in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE",
              "HF_HUB_DISABLE_IMPLICIT_TOKEN", "PYTHONDONTWRITEBYTECODE", "PYTHONNOUSERSITE"):
        assert os. environ.get(v) == "1", v
    report = json.loads((SUM / "mtb_prep.json").read_text())
    for name, val in report["source_hashes"].items():
        assert sha((P/name).read_bytes()) == val
    public = (OUT / "mtb_public.json").read_bytes()
    assert sha(public) == report["public_sha256"]
    inputs = json.loads(public)
    assert len(inputs) == 64 and digest(list(inputs)) == report["selection"]["panel_digest"]
    assert all(set(x) == {"prompt", "digest", "stop", "input_tokens", "historical_batch"}
               and sha(x["prompt"]) == x["digest"] for x in inputs.values())
    assert len({tuple(x["stop"]) for x in inputs.values()}) == 1
    return inputs, report


def references(inputs, report):
    private = (OUT / "mtb_evaluator.json").read_bytes()
    assert sha(private) == report["evaluator_sha256"]
    rows = json.loads(private)
    assert list(inputs) == list(rows)
    for r in rows.values():
        assert sha(r["context"]["teacher"]) == r["teacher_sha256"]
        assert digest(r["context"]) == r["context_sha256"]
    return rows


def load_engine():
    # Only attach the pure render/decode methods of the staged class. The parent owns UUID sampling.
    e = object.__new__(benchmark.Engine)
    e.model_id = TR
    e.tokenizer = AutoTokenizer.from_pretrained(M/TR, padding_side="left", local_files_only=True)
    if e.tokenizer.pad_token_id is None:
        e.tokenizer.pad_token = e.tokenizer.eos_token
    e.window = AutoConfig.from_pretrained(M/TR, local_files_only=True).max_position_embeddings
    e.model = AutoModelForCausalLM.from_pretrained(M/TR, local_files_only=True,
                                                   torch_dtype=torch.bfloat16).eval().to("cuda:0")
    return e


def load_rm(name):
    lrec = name == "lrec"
    loc = M / (LREC if lrec else NATIVE)
    typ = torch.bfloat16 if name == "bf16" else torch.float32
    model = AutoModelForSequenceClassification.from_pretrained(
        loc, local_files_only=True, torch_dtype=typ).eval().to("cuda")
    assert model.dtype == typ
    tok = AutoTokenizer.from_pretrained(loc, local_files_only=True, use_fast=not lrec)
    return model, tok


def native_formatter():
    src = UP / "reward_model/compute_scaffolding_score.py"
    env = {}
    tasks.definitions(src, {"SYSTEM_PROMPT"}, env)
    tasks.definitions(src, {"_format_conversation"}, env, "PreferenceDataLoader")
    return env["_format_conversation"]


NATIVE_FORMAT = native_formatter()


def packets(c, text, lrec):
    if not lrec:
        return NATIVE_FORMAT(None, {"problem": c["question"], "dialog_history": c["history"],
                                    "reference_solution": c["solution"]}, text)
    packet = "Problem: " + c["question"] + "\n" + "\n".join(
        t["user"] + ": " + t["text"] for t in c["history"])
    return [{"role": "user", "content": packet + "\n\nGold Solution: " + (c["solution"] or "N/A")},
            {"role": "assistant", "content": text}]


def ids_for(c, text, tokenizer, name):
    ids = tokenizer.apply_chat_template(packets(c, text, name == "lrec"), return_tensors="pt")
    orig = ids.shape[1]
    if name == "lrec" and orig > 1024:
        ids = ids[:, -1024:]
    return ids, orig


def generate(e, inputs):
    gen = {}
    ks = list(inputs)
    stops = inputs[ks[0]]["stop"]
    for off in range(0, len(ks), 32):
        batch = ks[off:off+32]
        out = e.generate([inputs[k]["prompt"] for k in batch], 2048, stops)
        for k, row in zip(batch, out, strict=True):
            assert row["input_tokens"] == inputs[k]["input_tokens"]
            assert row["text"] == stopped(row["raw"], stops)
            gen[k] = dict(raw=row["text"], clamp=benchmark.visible_hint(row["text"], e.tokenizer),
                          decoded=row["raw"], output_tokens=row["output_tokens"])
    return gen


def check_batch_shape(engine, inputs, mismatches):
    """Diagnostic only. Recover the old pad shape on changed keys without feeding any excluded example."""
    out = {}
    tok = engine.tokenizer
    for k in mismatches:
        item = inputs[k]
        shape = item["historical_batch"]
        # Hold batch width/row and left padding fixed. Duplicate only the assigned public prompt.
        enc = tok([item["prompt"]] * shape["size"], padding="max_length", max_length=shape["padded_width"],
                  add_special_tokens=False, return_tensors="pt").to("cuda")
        with torch.inference_mode():
            y = engine.model.generate(**enc, do_sample=False, max_new_tokens=128, pad_token_id=tok.pad_token_id,
                                      stop_strings=item["stop"], tokenizer=tok)
        raw = tok.decode(y[shape["row"], shape["padded_width"]:], skip_special_tokens=True)
        out[k] = benchmark.visible_hint(stopped(raw, item["stop"]), tok)
    return out


def measure_rm(model_tok, name, rows, texts, metrics):
    model, tok = model_tok
    n = 0
    for k, r in rows.items():
        c = r["context"]
        variants = {"teacher": c["teacher"], **texts[k]}
        if name != "bf16":
            variants["q_clamp"] = r[Q]["clamp"]
        for view, text in variants.items():
            ids, orig = ids_for(c, text, tok, name)
            with torch.inference_mode():
                score = model(ids.to("cuda")).logits.item()
            assert math.isfinite(score)
            n += 1
            col = f"{name}_{view}"
            metrics[k][col + "_score"] = score
            metrics[k][col + "_input_tokens"] = orig
            metrics[k][col + "_clipped_tokens"] = orig - ids.shape[1]
            if view != "teacher":
                ref = metrics[k][name + "_teacher_score"]
                metrics[k][col + "_result"] = "W" if score > ref else "T" if score == ref else "L"
    return n


def replay(rows, metrics):
    out = {}
    for model, view in ((TR, "old_clamp"), (Q, "q_clamp")):
        for judge, field in (("native", "fp32"), ("lrec", "lrec")):
            errs, terrs, flips, clips = [], [], [], []
            wins = fresh = 0
            for k, row in rows.items():
                original, teacher, clipping = row[model][judge]
                res = metrics[k]
                col = field + "_" + view
                errs.append(abs(original - res[col + "_score"]))
                terrs.append(abs(teacher - res[field + "_teacher_score"]))
                wins += int(original > teacher)
                fresh += int(res[col + "_result"] == "W")
                res[col + "_stored_score"] = original
                res[col + "_stored_teacher"] = teacher
                res[col + "_stored_result"] = "W" if original > teacher else "T" if teacher == original else "L"
                res[col + "_stored_clips"] = clipping
                if res[col + "_result"] != res[col + "_stored_result"]:
                    flips.append(k)
                if int(res[col + "_clipped_tokens"] > 0) + int(res[field + "_teacher_clipped_tokens"] > 0) != clipping:
                    clips.append(k)
            out[model + "/" + judge] = dict(n=len(rows), stored=wins, replay=fresh, flips=flips, clip_errors=clips,
                                           max_teacher_delta=max(terrs), max_candidate_delta=max(errs),
                                           exact_logits=sum(e == 0 for e in errs + terrs),
                                           ok=not flips and not clips and max(errs + terrs) < 1e-5)
    return out


def distribution(nums):
    vals = sorted(nums)
    return dict(min=vals[0], median=statistics.median(vals), mean=statistics.mean(vals),
                p95=vals[math.ceil(len(vals)*.95)-1], max=vals[-1])


def pairs_to_compare():
    for n in SCORE_TYPES:
        for era in ("", "old_"):
            yield n+"_"+era+"clamp", n+"_"+era+"raw"
        for surface in ("raw", "clamp"):
            yield n+"_old_"+surface, n+"_"+surface
    for view in VIEWS:
        yield "fp32_"+view, "bf16_"+view
        yield "fp32_"+view, "lrec_"+view
        yield "bf16_"+view, "lrec_"+view


def summarize(metrics):
    summary = {}
    for scope in ("primary", "both_instructions"):
        part = [v for v in metrics.values() if scope != "primary" or v["primary"]]
        grid = {}
        for c in list(TASK) + ["total"]:
            group = [v for v in part if c == "total" or v["cell"] == c]
            count = dict(n=len(group), blank_stems=sum(v["blank_stem"] for v in group))
            for n, view in itertools.product(SCORE_TYPES, VIEWS):
                field = n+"_"+view
                count[field] = sum(v[field+"_result"] == "W" for v in group)
                count[field+"_ties"] = sum(v[field+"_result"] == "T" for v in group)
            for era in ("", "old_"):
                count[era+"changed"] = sum(v[era+"changed"] for v in group)
                count[era+"question_lost"] = sum(v[era+"question_lost"] for v in group)
                count[era+"question_marks_removed"] = sum(v[era+"question_marks_removed"] for v in group)
            grid[c] = count
        comparisons = {}
        for a, b in pairs_to_compare():
            changes = Counter(v[a+"_result"] + v[b+"_result"] for v in part)
            comparisons[a+"__"+b] = dict(changes)
        lengths = {v: distribution([r[v+"_tokens"] for r in part]) for v in VIEWS}
        summary[scope] = dict(counts=grid, transitions=comparisons, lengths=lengths)
    return summary


def write_csv(name, fields, rows):
    with (SUM/name).open("w", newline="") as f:
        table = csv.DictWriter(f, fieldnames=fields)
        table.writeheader()
        table.writerows(rows)


def all_flips(metrics):
    for k, r in metrics.items():
        for a, b in pairs_to_compare():
            x, y = r[a+"_result"], r[b+"_result"]
            if x != y:
                yield dict(key=k, primary=r["primary"], before=a, after=b, source=x, target=y)
        for rm in ("fp32", "lrec"):
            for v in ("old_clamp", "q_clamp"):
                col = rm+"_"+v
                x, y = r[col+"_stored_result"], r[col+"_result"]
                if x != y:
                    yield dict(key=k, primary=r["primary"], before=col+"_stored", after=col, source=x, target=y)


def validate_no_gpu(inputs, report):
    rows = references(inputs, report)
    assert len(inputs) == 64
    tokenizer = AutoTokenizer.from_pretrained(M/TR, local_files_only=True, padding_side="left")
    for item in inputs.values():
        shape = item["historical_batch"]
        padded = tokenizer([item["prompt"]], add_special_tokens=False, padding="max_length",
                           max_length=shape["padded_width"], return_tensors="pt")
        assert padded.attention_mask.sum().item() == item["input_tokens"]
        assert 0 <= shape["row"] < shape["size"] <= 12
    for name, model in (("fp32", NATIVE), ("lrec", LREC)):
        tok = AutoTokenizer.from_pretrained(M/model, local_files_only=True, use_fast=name != "lrec")
        for row in rows.values():
            ctx = row["context"]
            for text in [ctx["teacher"], row[TR]["clamp"], row[Q]["clamp"]]:
                ids, _ = ids_for(ctx, text, tok, name)
                assert ids.shape[0] == 1 and 0 < ids.shape[1] <= (1024 if name == "lrec" else 32768)
    print("MTB CPU verification of 64 public prompts, exact pad shapes, both reference serializers passed")


def main():
    inputs, report = read_inputs()
    if "--check" in sys.argv:
        validate_no_gpu(inputs, report)
        return
    assert os. environ.get("SLURM_JOB_ID") and torch.cuda.device_count() == 1
    torch.set_float32_matmul_precision("highest")
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.manual_seed(42)
    torch.cuda.reset_peak_memory_stats()
    # Retain the generator and all three scorer weight sets across the tightly packed matrix.
    engine = clock("load_tutor", load_engine)
    scorers = {name: clock("load_"+name, lambda: load_rm(name)) for name in SCORE_TYPES}
    clock("warm_tutor", lambda: engine.generate(["2+2="]*4, 8, []))
    fresh = clock("generate64", lambda: generate(engine, inputs))
    (OUT / "mtb_generated.json").write_text(json.dumps(fresh, ensure_ascii=False))
    # Neither references nor cached rewards have been read by generation.
    rows = references(inputs, report)
    changed = [k for k in rows if fresh[k]["clamp"] != rows[k][TR]["clamp"]]
    pad = clock("pad_diagnostic", lambda: check_batch_shape(engine, inputs, changed))
    metrics, texts = {}, {}
    for k, row in rows.items():
        item, old = fresh[k], row[TR]
        d = dict(key=k, primary=row["primary"], cell=row["cell"], teacher_sha256=row["teacher_sha256"],
                 family_sha256=row["family_sha256"], context_sha256=row["context_sha256"],
                 blank_stem=not row["context"]["question"].strip(), prompt_sha256=inputs[k]["digest"],
                 output_tokens=item["output_tokens"], old_output_tokens=old["output_tokens"],
                 raw_repeated=item["raw"]==old["raw"], clamp_repeated=item["clamp"]==old["clamp"],
                 historical_shape_recovery=pad[k] == old["clamp"] if k in pad else None)
        texts[k] = dict(raw=item["raw"], clamp=item["clamp"], old_raw=old["raw"], old_clamp=old["clamp"])
        for view, text in texts[k].items():
            d[view+"_tokens"] = len(engine.tokenizer.encode(text, add_special_tokens=False))
            d[view+"_sha256"] = sha(text)
        for era, x in (("", item), ("old_", old)):
            d[era+"changed"] = x["raw"] != x["clamp"]
            d[era+"question_lost"] = "?" in x["raw"] and "?" not in x["clamp"]
            d[era+"question_marks_removed"] = x["raw"].count("?") - x["clamp"].count("?")
        metrics[k] = d
    forwards = {}
    for name, model_tok in scorers.items():
        forwards[name] = clock("score_"+name, lambda: measure_rm(model_tok, name, rows, texts, metrics))
    checks = replay(rows, metrics)
    result = summarize(metrics)
    result.update(replay=checks, parity_ok=all(x["ok"] for x in checks.values()), wall_seconds=TIMES,
                  gpu_seconds_per_generated_reply=TIMES["generate64"]/64,
                  gpu_seconds_per_rm_string={n: TIMES["score_"+n]/forwards[n] for n in forwards},
                  rm_strings=forwards, slurm_job=os. environ["SLURM_JOB_ID"],
                  fp32_precision=torch.get_float32_matmul_precision(), allow_tf32=torch.backends.cuda.matmul.allow_tf32,
                  max_allocated_mib=torch.cuda.max_memory_allocated()/2**20,
                  max_reserved_mib=torch.cuda.max_memory_reserved()/2**20,
                  panel_digest=report["selection"]["panel_digest"],
                  generation=dict(batch=32, max_new_tokens=2048, stored_max_new_tokens=128, greedy=True,
                                  capped=sum(x["output_tokens"]==2048 for x in fresh.values()),
                                  originally_capped=sum(r[TR]["output_tokens"]==128 for r in rows.values()),
                                  raw_mismatches=[k for k, r in metrics.items() if not r["raw_repeated"]],
                                  clamped_mismatches=changed,
                                  original_shape_recovered=[k for k in changed if metrics[k]["historical_shape_recovery"]],
                                  input_tokens=sum(x["input_tokens"] for x in inputs.values()),
                                  output_tokens=sum(x["output_tokens"] for x in fresh.values())),
                  lrec_clipped={v: sum(x["lrec_"+v+"_clipped_tokens"] > 0 for x in metrics.values())
                                for v in ("teacher", *VIEWS, "q_clamp")})
    write_csv("mtb_rows.csv", list(next(iter(metrics.values()))), metrics.values())
    write_csv("mtb_flips.csv", ("key","primary","before","after","source","target"), all_flips(metrics))
    result["phase_script_seconds"] = time.perf_counter()-START
    (SUM/"mtb_gpu.json").write_text(json.dumps(result, indent=2))
    print("mtb completed", json.dumps(dict(parity_ok=result["parity_ok"], n=len(rows),
          clamped_mismatches=len(changed), recoveries=len(result["generation"]["original_shape_recovered"]))), flush=True)


if __name__ == "__main__":
    main()
