"""EduardoRL public test conversion and fresh-context masked/cold attempts."""

import argparse
import hashlib
import itertools
import json
import sqlite3
import subprocess
import os
import time
from pathlib import Path
from .run import P, Engine, monitor

SHA = "109b45cf350cb70414a294ff999d4f545b06e9df91e02ec1a0a3b30783c46ec0"


def examples(path):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == SHA
    try:
        import pyarrow.parquet as pq

        raw = pq.read_table(path).to_pylist()
    except ImportError:
        sql = (
            "SELECT * EXCLUDE(file_row_number) FROM read_parquet('"
            + str(path)
            + "', file_row_number=true) ORDER BY file_row_number"
        )
        raw = json.loads(
            subprocess.check_output(
                [str(P / "scripts/parquet/duckdb"), "-json", "-c", sql]
            )
        )
    clean = []
    for idx, r in enumerate(raw):
        if not all(
            isinstance(r[k], str) and r[k].strip()
            for k in ("transfer_problem", "transfer_answer")
        ):
            continue
        info = {
            k: r[k]
            for k in ("problem", "answer", "transfer_problem", "transfer_answer")
        }
        clean.append(
            dict(
                source_index=idx,
                source_sha256=hashlib.sha256(r["problem"].encode()).hexdigest(),
                extra_info=info,
            )
        )
    assert (len(raw), len(clean), len({r["source_sha256"] for r in clean})) == (
        500,
        494,
        493,
    )
    assert len({r["extra_info"]["transfer_problem"] for r in clean}) == 494
    assert (
        sum(
            r["extra_info"]["answer"].strip()
            == r["extra_info"]["transfer_answer"].strip()
            for r in clean
        )
        == 55
    )
    return clean


def assessment(prompts, problem, variant, turns):
    out = [
        dict(role="system", content=prompts["student_prompt"].format(problem=problem))
    ]
    for t in turns:
        if t["role"] not in ("student", "teacher"):
            raise ValueError("unknown dialogue role")
        teacher = t["role"] == "teacher"
        out.append(
            dict(
                role="user" if teacher else "assistant",
                content="(hidden)" if teacher else t["content"],
            )
        )
    for old, new in zip(turns, out[1:]):
        assert (new["role"], new["content"]) == (
            ("user", "(hidden)")
            if old["role"] == "teacher"
            else ("assistant", old["content"])
        )
    final = (
        prompts["student_final_transfer_prompt"].replace("{transfer_problem}", variant)
        if variant
        else prompts["student_final_prompt"]
    )
    out.append(dict(role="user", content=final))
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "cold", "post"])
    parser.add_argument("--student", default="Qwen2.5-7B-Instruct")
    parser.add_argument("--trajectories", type=Path)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--cells-per-batch", type=int, choices=(1, 2, 3, 4, 6), default=6)
    args = parser.parse_args()
    base = P / "data/eduardoRL-transfer-dataset/data/test-00000-of-00001.parquet"
    code = (
        P
        / "data/EduardoRL-e75a257c710a19d674b72267008613f8b7be09bc/eduardo/configs/prompts"
    )
    prompts = {f.stem: f.read_text().strip() for f in code.glob("*.txt")}
    clean = examples(base)
    if args.mode == "prepare":
        for r in clean:
            problem = r["extra_info"]["problem"]
            r["prompt"] = [
                dict(
                    role="system",
                    content=prompts["teacher_prompt"].format(problem=problem),
                ),
                dict(
                    role="user",
                    content="Hi, can you help me understand this problem? " + problem,
                ),
            ]
        dst = P / "data/eduardoRL-transfer-dataset/valid494.parquet"
        import tempfile

        with tempfile.NamedTemporaryFile(
            mode="w", dir=dst.parent, suffix=".jsonl"
        ) as f:
            for r in clean:
                f.write(json.dumps(r) + "\n")
            f.flush()
            sql = f"COPY (SELECT * FROM read_json_auto('{f.name}',format='newline_delimited',sample_size=-1)) TO '{dst.with_suffix('.partial')}' (FORMAT PARQUET)"
            subprocess.run(
                [str(P / "scripts/parquet/duckdb"), "-batch", "-c", sql], check=True
            )
        dst.with_suffix(".partial").replace(dst)
        print("prepared", len(clean), "rows", flush=True)
        return
    import torch

    trajectories = {}
    tag = "cold"
    if args.mode == "post":
        if not args.trajectories:
            raise ValueError("post requires sealed JSONL trajectories")
        tag = hashlib.sha256(args.trajectories.read_bytes()).hexdigest()
        trajectories = {
            r["source_index"]: r
            for r in map(json.loads, args.trajectories.read_text().splitlines())
        }
        assert len(trajectories) == 494
    root = P / "outputs/eduardo" / args.student / tag
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "attempts.sqlite")
    db.execute(
        "create table if not exists attempts (idx integer, kind text, draw integer, record text, primary key(idx,kind,draw))"
    )
    engine = Engine(args.student)
    count = 0
    def pending():
        for row in clean:
            i = row["source_index"]
            info = row["extra_info"]
            turns = []
            if args.mode == "post":
                traj = trajectories[i]
                assert traj["source_sha256"] == row["source_sha256"] and any(t["role"] == "teacher" for t in traj["turns"])
                turns = traj["turns"]
            for kind, variant in (("same", ""), ("transfer", info["transfer_problem"])):
                draws = db.execute("select draw from attempts where idx=? and kind=? order by draw", (i, kind)).fetchall()
                if draws:
                    assert draws == [(j,) for j in range(16)]
                    continue
                msg = assessment(prompts, info["problem"], variant, turns)
                yield i, kind, engine.prompt(dict(messages=msg))

    # Persist the stochastic batch layout in every row. A transaction commits
    # the entire group, so restarting a slice reconstructs the same next group.
    todo = pending()
    while cells := list(itertools.islice(todo, args.cells_per_batch)):
        generation_batch = [prompt for _, _, prompt in cells for _ in range(16)]
        seed = 42 + 2 * cells[0][0] + int(cells[0][1] == "transfer")
        torch.manual_seed(seed)
        generated = engine.generate(generation_batch, 800, [], sample=True)
        assert len(generated) == 16 * len(cells)
        layout = [[i, kind] for i, kind, _ in cells]
        with db:
            for pos, (i, kind, prompt) in enumerate(cells):
                digest = hashlib.sha256(prompt.encode()).hexdigest()
                for draw, g in enumerate(generated[pos*16:(pos+1)*16]):
                    g.update(batch_seed=seed, batch_cells=layout, batch_position=pos,
                             draw=draw, prompt_sha256=digest)
                    db.execute("insert into attempts values(?,?,?,?)", (i, kind, draw, json.dumps(g)))
        count += len(generated)
        print("committed", layout, "new_attempts", count, flush=True)
        monitor(engine.gpu_uuid)
        if (args.limit and count >= args.limit) or time.time() >= float(os.getenv("WAVE_DEADLINE", "inf")):
            return
    assert db.execute("select count(*) from attempts").fetchone()[0] == 494 * 2 * 16
    (root / "complete.json").write_text(json.dumps({"attempts": 494 * 2 * 16}))


if __name__ == "__main__":
    main()
