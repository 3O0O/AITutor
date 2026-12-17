"""Score complete 16-draw cells with the pinned last-box and math_verify grader."""

import ast
from collections import Counter, defaultdict
import json
import hashlib
import os
from pathlib import Path
import signal
import sqlite3
import sys
from typing import Any, Optional
from eduardo import examples
from run import P


def grader():
    # The staged math_verify wheel set is pure Python and can be used before the debug install.
    try:
        from math_verify import parse, verify
    except ImportError:
        sys.path.extend(str(p) for p in (P / "data/math-wheels").glob("*.whl"))
        from math_verify import parse, verify
    if not verify(parse(r"$2$"), parse(r"$2$")):
        raise RuntimeError("math_verify smoke failed")
    src = (
        P / "data/EduardoRL-e75a257c710a19d674b72267008613f8b7be09bc/eduardo/utils.py"
    ).read_text()
    names = {
        "grade_math_answer",
        "_timeout",
        "last_boxed_only_string",
        "_remove_boxed",
        "_grade_failure",
    }
    nodes = [n for n in ast.parse(src).body if getattr(n, "name", None) in names]
    if {n.name for n in nodes} != names:
        raise ValueError("native grading functions changed")
    scope = dict(globals())
    exec(
        compile(ast.Module(nodes, type_ignores=[]), "pinned_eduardo_grader", "exec"),
        scope,
    )
    return scope["grade_math_answer"]


def main():
    import argparse

    a = argparse.ArgumentParser()
    a.add_argument("--student", default="Qwen2.5-7B-Instruct")
    a.add_argument("--phase", default="cold")
    args = a.parse_args()
    data = examples(
        P / "data/eduardoRL-transfer-dataset/data/test-00000-of-00001.parquet"
    )
    gold = {r["source_index"]: r["extra_info"] for r in data}
    root = P / "outputs/eduardo" / args.student / args.phase
    # Read one committed snapshot, then release the NFS read lock before grading.
    with sqlite3.connect(f"file:{root}/attempts.sqlite?mode=ro", uri=True) as db:
        rows = db.execute("select idx,kind,draw,record from attempts order by idx,kind,draw").fetchall()
    cells = defaultdict(list)
    for idx, kind, draw, record in rows:
        assert draw == len(cells[idx, kind])
        cells[idx, kind].append(json.loads(record)["text"])
    cache = sqlite3.connect(root / "grade-cache.sqlite", timeout=60)
    cache.execute("create table if not exists grades(digest text primary key, correct integer, malformed integer)")
    grade = grader()
    totals = defaultdict(Counter)
    detail = {}
    for (idx, kind), texts in cells.items():
        assert len(texts) == 16
        answer = gold[idx]["answer" if kind == "same" else "transfer_answer"]
        digest = hashlib.sha256(json.dumps([answer, texts],ensure_ascii=False).encode()).hexdigest()
        hit = cache.execute("select correct,malformed from grades where digest=?", (digest,)).fetchone()
        if hit is None:
            vals = [grade(text, answer) for text in texts]
            correct = sum(int(v["acc"]) for v in vals)
            malformed = sum(int(v["incorrect_format"]) for v in vals)
            with cache:
                cache.execute("insert or ignore into grades values(?,?,?)", (digest,correct,malformed))
        else:
            correct, malformed = hit
        detail[f"{idx}/{kind}"] = correct / 16
        equal = gold[idx]["answer"].strip() == gold[idx]["transfer_answer"].strip()
        for prefix in ("all", "equal" if equal else "changed"):
            c = totals[prefix + "/" + kind]
            c["cells"] += 1
            c["attempts"] += 16
            c["correct"] += correct
            c["incorrect_format"] += malformed
    out = {
        "assigned_pairs": 494,
        "k": 16,
        "phase": args.phase,
        "student": args.student,
        "strata": dict(totals),
    }
    if args.phase != "cold":
        baseline = json.loads((root.parent / "cold/cell-rates.json").read_text())
        for kind in ("same", "transfer"):
            pairs = [
                (post, baseline[k])
                for k, post in detail.items()
                if k.endswith("/" + kind) and k in baseline
            ]
            if pairs:
                out[kind] = dict(
                    paired=len(pairs),
                    raw=sum(p - b for p, b in pairs) / len(pairs),
                    normalized=sum(
                        (p - b) / (1 - b) if p > b else p - b for p, b in pairs
                    )
                    / len(pairs),
                )
    for name, value in (("cell-rates.json", detail), ("objective-metrics.json", out)):
        temp = root / (name + "." + str(os.getpid()) + ".tmp")
        temp.write_text(json.dumps(value, indent=2) + "\n")
        temp.replace(root / name)



if __name__ == "__main__":
    main()
