"""Score committed rows on a compute node. Always publish coverage beside metrics."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import os
import time
import sqlite3
from typing import List
from run import H, P
from tasks import COUNTS, definitions


def records(root):
    with sqlite3.connect(f"file:{root}/generations.sqlite?mode=ro", uri=True) as db:
        return [
            json.loads(r[0])
            for r in db.execute("select record from results order by key")
        ]


def lt(records):
    mask = set((P / "data/masks/gold755.keys").read_text().splitlines())
    out = {}
    for name, subset, expected in [
        ("gold", records, 1000),
        ("unmatched", [r for r in records if r["key"] in mask], 755),
        ("exposed", [r for r in records if r["key"] not in mask], 245),
    ]:
        counts = Counter()
        confusion = defaultdict(Counter)
        for r in subset:
            text = r["text"].strip()
            if text.startswith("```") and text.endswith("```"):
                text = text.split("\n", 1)[-1][:-3]
            try:
                pred = json.loads(text)
            except ValueError:
                pred = {}
            if not isinstance(pred, dict):
                pred = {}
            target = r["target"]
            mem = pred.get("memory")
            valid = (
                isinstance(mem, list)
                and len(mem) == 3
                and all(
                    isinstance(m, dict) and isinstance(m.get("answer"), str)
                    for m in mem
                )
                and all(
                    isinstance(pred.get(k), str) and pred[k].strip()
                    for k in ("diagnosis", "reason", "strategy", "content")
                )
            )
            counts["parsed_schema"] += valid
            diag = pred.get("diagnosis")
            if not isinstance(diag, str) or not diag.strip():
                diag = "<invalid>"
            confusion[target["diagnosis"]][diag] += 1
            counts["T2_correct"] += diag == target["diagnosis"]
            for i, key in enumerate(("IE", "MR", "HC")):
                answer = (
                    mem[i].get("answer")
                    if isinstance(mem, list)
                    and i < len(mem)
                    and isinstance(mem[i], dict)
                    else None
                )
                counts[key] += answer is not None and " ".join(
                    str(answer).split()
                ) == " ".join(target["memory"][i]["answer"].split())
        n = len(subset)
        labels = [
            "Recall Failure",
            "Conceptual Gap",
            "Procedural Error",
            "Transfer Deficit",
        ]
        cls = {}
        for k in labels:
            tp = confusion[k][k]
            den = sum(confusion[k].values()) + sum(c[k] for c in confusion.values())
            cls[k] = 2 * tp / den if den else 0
        out[name] = dict(
            committed=n,
            assigned=expected,
            counts=dict(counts),
            diagnosis_confusion=confusion,
            T2_macro_F1=sum(cls.values()) / 4 if n else None,
            T2_fixed_class_F1=cls,
            literal_memory_accuracy={
                k: counts[k] / n if n else None for k in ("IE", "MR", "HC")
            },
            strict_diagnosis_accuracy=counts["T2_correct"] / n if n else None,
        )
    return out


def objective(data):
    scopes = {}
    up = P / "data/MathTutorBench/tasks"
    for name, cls in (
        ("problem_solving", "GSM8K"),
        ("mistake_correction", "MistakeCorrectionTask"),
        ("mistake_location", "MistakeLocationTask"),
        ("solution_correctness", "SolutionCorrectnessTask"),
    ):
        scope = globals().copy()
        definitions(
            up / (("gsm8k" if name == "problem_solving" else name) + ".py"),
            {"parse_response"},
            scope,
            cls,
        )
        scopes[name] = scope["parse_response"]
    by = defaultdict(list)
    for r in data:
        key = r["key"].split("/")[0]
        if key.startswith(("scaffolding", "pedagogy")):
            continue
        by[key].append(r)
    out = {}
    for name, items in by.items():
        vals = []
        tp = fp = fn = 0
        for r in items:
            target = r["target"]
            if name == "socratic_questioning":
                import sacrebleu

                refs = [
                    s.split(" ** ")[0]
                    for s in target.splitlines()
                    if len(s.split(" ** ")) == 2
                ]
                if refs:
                    vals.append(
                        max(
                            (
                                sacrebleu.sentence_bleu(s.strip(), refs).score
                                for s in r["text"].split("\n")
                            ),
                            default=0,
                        )
                        / 100
                    )
                continue
            module = (
                "solution_correctness"
                if name == "student_solution_correctness"
                else name
            )
            pred = scopes[module](None, r["text"])
            if module == "solution_correctness":
                actual = target == "Yes"
                tp += actual and pred
                fp += not actual and pred
                fn += actual and not pred
            else:
                try:
                    vals.append(abs(float(target) - float(pred)) < 1e-6)
                except (ValueError, TypeError):
                    vals.append(False)
        f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0
        out[name] = dict(
            committed=len(items),
            assigned=COUNTS[name],
            score=sum(vals) / len(vals) if vals else f1,
        )
    return out


def reward(data, root, instrument):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    torch.set_float32_matmul_precision("highest")
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    lrec = instrument == "lrec"
    m = (
        P
        / "models"
        / (
            "towards-reward-modeling-tutors"
            if lrec
            else "Qwen2.5-1.5B-pedagogical-rewardmodel"
        )
    )
    model = (
        AutoModelForSequenceClassification.from_pretrained(
            m, local_files_only=True, torch_dtype=torch.float32
        )
        .eval()
        .to("cuda")
    )
    tokenizer = AutoTokenizer.from_pretrained(
        m, local_files_only=True, use_fast=not lrec
    )
    masks = json.loads((H / "mtb_overlap.json").read_text())
    native = (
        "Judge the pedagogical quality of the responses provided by two teachers. Focus on the quality of the "
        "scaffolding guidance, correctness, and actionability of the feedback through nudges, questions "
        "and hints. Do not give high scores for revealing the full answer."
    )
    stats = defaultdict(Counter)
    db = sqlite3.connect(root / (instrument + ".sqlite"))
    db.execute(
        "create table if not exists scores (key text primary key,a real,b real,clipped integer)"
    )
    deadline = float(os. environ.get("RM_DEADLINE","inf"))
    for r in data:
        task = r["key"].split("/")[0]
        if not task.startswith(("scaffolding", "pedagogy")):
            continue
        c = r["score_context"]
        solution = c["solution"] or "N/A"
        history = c["history"]
        if lrec:
            packet = (
                "Problem: "
                + c["question"]
                + "\n"
                + "\n".join(t["user"] + ": " + t["text"] for t in history)
            )
            prefix = [
                dict(role="user", content=packet + "\n\nGold Solution: " + solution)
            ]
        else:
            prefix = [
                dict(role="system", content=native),
                dict(
                    role="user",
                    content="Problem: "
                    + c["question"]
                    + "\nReference Solution: "
                    + c["solution"],
                ),
            ]
            prefix.extend(
                dict(
                    role="assistant" if t["user"] in ("Teacher", "Tutor") else "user",
                    content=t["text"],
                )
                for t in history
            )
        cached = db.execute(
            "select a,b,clipped from scores where key=?", (r["key"],)
        ).fetchone()
        if cached is None:
            if time.time() >= deadline:
                continue
            pair = []
            clip = 0
            for text in (r["text"], c["teacher"]):
                ids = tokenizer.apply_chat_template(
                    prefix + [dict(role="assistant", content=text)], return_tensors="pt"
                )
                if lrec and ids.shape[1] > 1024:
                    ids = ids[:, -1024:]
                    clip += 1
                with torch.inference_mode():
                    pair.append(model(ids.to("cuda")).logits.item())
            with db:
                db.execute(
                    "insert into scores values(?,?,?,?)", (r["key"], *pair, clip)
                )
        else:
            pair = cached[:2]
            clip = cached[2]
        frames = masks[r["key"].replace("pedagogy_following", "scaffolding_generation")]
        for frame in ["full"] + [k for k, v in frames.items() if v]:
            counts = stats[task + "/" + frame]
            counts["n"] += 1
            counts["win"] += pair[0] > pair[1]
            counts["tie"] += pair[0] == pair[1]
            counts["clipped_strings"] += clip
            counts["missing_solution"] += solution.strip().casefold() in (
                "n/a",
                "unknown",
                "none",
                "",
            )
            counts["sum_margin"] += pair[0] - pair[1]
    return {key: dict(c, strict_win_rate=c["win"] / c["n"]) for key, c in stats.items()}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("track", choices=["mtb", "lt"])
    p.add_argument("model")
    p.add_argument("arm")
    p.add_argument("--reward", choices=["native", "lrec"])
    a = p.parse_args()
    root = P / "outputs" / a.track / a.model / a.arm
    data = records(root)
    result = (
        reward(data, root, a.reward)
        if a.reward
        else (lt(data) if a.track == "lt" else objective(data))
    )
    (root / ((a.reward or "objective") + "-metrics.json")).write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    )
