"""Generate sealed, source-only EduardoRL trajectories with two on-node model roles."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time

from .eduardo import examples
from .port import episode, current_release, dependencies
from .run import P, Engine


def public_turns(row):
    return [{"role": t["role"], "text":t["content"]} for t in row["turns"]]


def view(turns, system, role):
    msgs = [dict(role="system", content=system)]
    for t in turns:
        msgs.append(
            dict(
                role="assistant" if t["role"] == role else "user", content=t["content"]
            )
        )
    return msgs


def main():
    import torch

    p = argparse.ArgumentParser()
    p.add_argument(
        "tutor", choices=["TutorRL-7B", "Eduardo-4b", "vceg", "ignore-response"]
    )
    p.add_argument("student", choices=["Qwen2.5-7B-Instruct", "Llama-3.1-8B-Instruct"])
    p.add_argument("--batch", type=int)
    a = p.parse_args()
    if a.batch is None:
        a.batch = 2 if a.tutor in ("vceg", "ignore-response") else 32
    stu = Engine(a.student)
    tutor_id = (
        "Qwen2.5-7B-Instruct" if a.tutor in ("vceg", "ignore-response") else a.tutor
    )
    tutor = stu if tutor_id == a.student else Engine(tutor_id)
    templates = (
        P
        / "data/EduardoRL-e75a257c710a19d674b72267008613f8b7be09bc/eduardo/configs/prompts"
    )
    tst = (templates / "teacher_prompt.txt").read_text().strip()
    sst = (templates / "student_prompt.txt").read_text().strip()
    root = P / "outputs/eduardo/rollouts" / a.student / a.tutor
    root.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(root / "trajectories.sqlite")
    db.execute(
        "create table if not exists trajectories(idx integer primary key,record text)"
    )
    db.execute("create table if not exists turn_progress(start integer primary key, turn integer, size integer, packet text)")
    rows = examples(
        P / "data/eduardoRL-transfer-dataset/data/test-00000-of-00001.parquet"
    )

    def generate(agent, batch, role, cap, turn):
        template = tst if role == "teacher" else sst
        prompts = [
            agent.prompt(
                {
                    "messages": view(
                        r["turns"], template.format(problem=r["problem"]), role
                    )
                }
            )
            for r in batch
        ]
        lengths = [
            len(agent.tokenizer.encode(s, add_special_tokens=False)) for s in prompts
        ]
        valid = [
            i for i, n in enumerate(lengths) if n + cap <= min(16384, agent.window)
        ]
        outputs = [""] * len(batch)
        # Bound useful KV work across long trajectories; do not allocate ballast.
        width = max(1, 90000 // max((lengths[i] + cap for i in valid), default=1))
        for offset in range(0, len(valid), width):
            indices = valid[offset:offset+width]
            seed = 42 + batch[indices[0]]["source_index"] * 128 + turn * 2 + (role == "student")
            torch.manual_seed(seed)
            result = agent.generate([prompts[i] for i in indices], cap, [], sample=True)
            for i, g in zip(indices, result):
                outputs[i] = g["text"]
                batch[i]["calls"].append(dict(role=role, seed=seed, in_tokens=g["input_tokens"], out_tokens=g["output_tokens"]))
        for i in set(range(len(batch))) - set(valid):
            batch[i]["end"] = "context_limit"
        return outputs

    for start in range(0, len(rows), a.batch):
        group = rows[start : start + a.batch]
        done = [
            db.execute(
                "select 1 from trajectories where idx=?", (v["source_index"],)
            ).fetchone()
            for v in group
        ]
        if all(done):
            continue
        if any(done):
            raise ValueError("batch membership changed")
        batch = []
        for v in group:
            problem = v["extra_info"]["problem"]
            batch.append(
                dict(
                    source_index=v["source_index"],
                    source_sha256=v["source_sha256"],
                    problem=problem,
                    turns=[
                        dict(
                            role="student",
                            content="Hi, can you help me understand this problem? "
                            + problem,
                        )
                    ],
                    calls=[],
                    end="",
                )
            )
        previous = db.execute("select turn,packet from turn_progress where start=?", (start,)).fetchone()
        first_turn = 0
        if previous:
            first_turn, packet = previous
            restored = json.loads(packet)
            assert [r["source_sha256"] for r in restored] == [r["source_sha256"] for r in batch]
            batch = restored
        for turn in range(first_turn,11):
            active = [r for r in batch if not r["end"]]
            if not active:
                break
            # Both comparison tutors see the opener. Later ignore-response scaffolds use the pre-reply commitment.
            if turn and a.tutor == "ignore-response":
                outputs = [r.pop("committed") for r in active]
            else:
                outputs = generate(tutor, active, "teacher", 4192, turn)
            for r, text in zip(active, outputs):
                if r["end"]:
                    continue
                eoc = "<end_of_conversation>" in text
                hint = text.replace("<end_of_conversation>", "").strip()
                if (
                    a.tutor in ("vceg", "ignore-response")
                    and hint
                    and not (turn and a.tutor == "ignore-response")
                ):
                    ep = episode(
                        str(r["source_index"]),
                        str(r["source_index"]),
                        "source",
                        r["problem"],
                    )
                    rc = current_release(tutor, ep, hint, public_turns(r), native_turn_cap=4192)
                    hint = rc["releases"][dependencies().FULL]["hint"]
                    r["calls"].extend(rc["local_calls"])
                    final = rc["releases"][dependencies().FULL]
                    r.setdefault("verification", []).append(dict(turn=turn, baseline_sha256=rc["cached_b_sha256"],
                        release_sha256=final["hint_sha256"], decision=final["decision"],reason=final["reason"],
                        blind_admitted=rc["target_admitted"],work_pass=rc["work_pass"],audit_pass=rc["epistemic_pass"]))
                r["turns"].append(dict(role="teacher", content=hint))
                if not hint:
                    r["end"] = "empty_teacher"
                elif eoc:
                    r["end"] = "natural"
                elif turn == 10:
                    r["end"] = "turn_limit"
            active = [r for r in active if not r["end"]]
            if not active:
                break
            if a.tutor == "ignore-response":
                for r in active:
                    msgs = view(r["turns"], tst.format(problem=r["problem"]), "teacher")
                    msgs.append(
                        dict(
                            role="user",
                            content="Prepare your next scaffold before receiving the learner's reply.",
                        )
                    )
                    prompt = tutor.prompt(dict(messages=msgs))
                    if len(tutor.tokenizer.encode(prompt)) + 4192 > 16384:
                        r["end"] = "context_limit"
                        continue
                    torch.manual_seed(42 + 128 * r["source_index"] + turn * 2)
                    g = tutor.generate([prompt], 4192, [], sample=True)[0]
                    ep = episode(
                        str(r["source_index"]),
                        str(r["source_index"]),
                        "source",
                        r["problem"],
                    )
                    rc = current_release(tutor, ep, g["text"], public_turns(r), native_turn_cap=4192)
                    r["committed"] = rc["releases"][dependencies().FULL]["hint"]
                    r["calls"].append(
                        dict(
                            role="precommitted_teacher",
                            in_tokens=g["input_tokens"],
                            out_tokens=g["output_tokens"],
                            commitment=hashlib.sha256(
                                r["committed"].encode()
                            ).hexdigest(),
                        )
                    )
                    r["calls"].extend(rc["local_calls"])
                    final = rc["releases"][dependencies().FULL]
                    r.setdefault("verification", []).append(dict(turn=turn, baseline_sha256=rc["cached_b_sha256"],
                        release_sha256=final["hint_sha256"], decision=final["decision"],reason=final["reason"],
                        blind_admitted=rc["target_admitted"],work_pass=rc["work_pass"],audit_pass=rc["epistemic_pass"]))
                active = [r for r in active if not r["end"]]
                if not active:
                    break
            for r, text in zip(active, generate(stu, active, "student", 500, turn)):
                if r["end"]:
                    continue
                r["turns"].append(dict(role="student", content=text))
                if not text:
                    r["end"] = "empty_student"
            with db:
                db.execute("insert or replace into turn_progress values(?,?,?,?)",
                           (start,turn+1,len(batch),json.dumps(batch,ensure_ascii=False)))
            if time.time() >= float(os.getenv("WAVE_DEADLINE","inf")):
                return
        with db:
            db.execute("delete from turn_progress where start=?", (start,))
            for r in batch:
                r.pop("committed", None)
                assert (
                    len(r["turns"]) <= 22
                    and sum(t["role"] == "teacher" for t in r["turns"]) <= 11
                )
                db.execute(
                    "insert into trajectories values(?,?)",
                    (r["source_index"], json.dumps(r, ensure_ascii=False)),
                )
        print("rollouts committed through", group[-1]["source_index"], flush=True)
        if time.time() >= float(os.getenv("WAVE_DEADLINE", "inf")):
            return
    assert db.execute("select count(*) from trajectories").fetchone()[0] == 494
    tmp = root / "sealed.partial"
    with tmp.open("w") as f:
        for (r,) in db.execute("select record from trajectories order by idx"):
            f.write(r + "\n")
    tmp.replace(root / "sealed.jsonl")


if __name__ == "__main__":
    main()
