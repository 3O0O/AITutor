"""Public-benchmark comparison arms on the same local engine and committed direct rows."""

import argparse
import fcntl
import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

from .run import P, Engine, visible_hint
from .port import LocalTransport, dependencies, episode, release, sha, public_baseline, current_release
from .tasks import public_text, rows
from .history import episodes
from .model_json import loads


def object_from(text):
    obj = loads(text)
    if not isinstance(obj, dict):
        raise ValueError("expected JSON object")
    return obj


def prompt_only(engine, context, base, allowance, stages):
    # Cached histories may include additional scoring metadata on each turn.
    context = {
        "question": public_text(context["question"]),
        "dialogue": [
            {k: public_text(turn[k]) for k in ("user", "text")}
            for turn in context["dialogue"]
        ],
    }
    transport = LocalTransport(engine, allowance)
    hint = public_text(base)
    feedback = ""
    for i in range(stages):
        is_final = i == stages - 1
        edit = is_final or i % 2 == 1
        instruction = (
            "Return an edited reply as JSON with field hint. Use at most two sentences, 128 visible tokens, and leave a substantive step for the student."
            if edit
            else "Critique the draft for one concrete improvement. Return JSON with field critique."
        )
        try:
            obj = transport.ask(
                "ordinary/" + str(i),
                engine.model_id,
                instruction,
                dict(context=context, draft=hint, feedback=feedback),
            )
            if edit:
                text = obj.get("hint")
                if (
                    isinstance(text, str)
                    and text.strip()
                    and visible_hint(text, engine.tokenizer) == text.strip()
                ):
                    hint = text.strip()
            elif isinstance(obj.get("critique"), str):
                feedback = obj["critique"]
        except dependencies().InvalidModelReply:
            continue
    return hint, transport.log


def complete(engine, system, payload, cap=160):
    prompt = engine.prompt(
        {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ]
        }
    )
    return engine.generate([prompt], cap, [])[0]


def reconstruct(engine, ep, clear):
    events = ep["evidence"][:30]
    target = ep["target_question_public"]
    record = [
        {k: r[k] for k in ("event_id", "date", "qid", "kc", "correct")} for r in events
    ]
    if clear is not None:
        admitted = clear["facts"]
        directive = "仅依据获准用于例题选择的记录给出简短提示。"
        trace = clear
    else:
        pool = {r["event_id"]: r for r in record}
        selected = []
        for stage in (
            "Identify relevant evidence",
            "Check the earlier selection and resolve ambiguities",
        ):
            reply = complete(
                engine,
                stage
                + ". Choose from the listed event_id values. Return JSON with ids, an array.",
                dict(target=target, events=record, previous=selected),
                512,
            )
            try:
                ids = object_from(reply["text"])["ids"]
            except (KeyError, ValueError):
                ids = []
            selected = (
                list(dict.fromkeys(i for i in ids if isinstance(i, str) and i in pool))
                if isinstance(ids, list)
                else []
            )
        admitted = [pool[i] for i in selected]
        errors = {}
        for e in admitted:
            if not e["correct"]:
                for kc in set(e["kc"]):
                    errors[kc] = errors.get(kc, 0) + 1
        n = len(admitted)
        success = sum(r["correct"] for r in admitted)
        if any(v >= 2 for v in errors.values()):
            directive = "逐步解释，并就一次有据可查的尝试提出一个问题。"
        elif n >= 2 and success / n >= 0.7:
            directive = "用简短提示引导回忆。"
        else:
            directive = "证据不足，针对当前题提供一个提示。"
        trace = dict(cited=selected, success=success, n=n, directive=directive)
    g = complete(
        engine,
        "你是数学老师。"
        + directive
        + " 不推断学习者未观察到的操作或情绪，不给最终答案。",
        dict(target=target, evidence=admitted),
    )
    return g["text"], trace


def historical_controller(eng, ep, rec):
    arms = dependencies()
    q = ep["target_question_public"]
    transport = LocalTransport(eng, 20480)
    try:
        baseline = public_baseline(eng, ep, transport)
    except (arms.InvalidModelReply, ValueError):
        cached = complete(
            eng,
            "只根据当前数学题写简短提示，保留一个需要学生自己完成的步骤，不给最终答案。",
            q,
        )
        transport.log.append(
            {
                "stage": "target_only_fallback",
                "in": cached["input_tokens"],
                "out": cached["output_tokens"],
            }
        )
        baseline = dict(
            cached_b=cached["text"], cached_b_sha256=sha(cached["text"])
        )
        rec["baseline_fallback"] = True
    b = baseline["cached_b"]
    sim = dict(hint=b, decision="abstain", reason="no admissible anchor")
    if ep["pinned_anchor"]:
        pair = dict(target=q, anchor=ep["pinned_anchor"]["stem"])
        raw = complete(
            eng,
            "Estimate operation similarity. Return JSON with similarity_score on [0,1].",
            pair,
        )
        try:
            score = float(object_from(raw["text"])["similarity_score"])
        except (ValueError, KeyError, TypeError):
            score = None
        if score is not None and 0.70 <= score <= 1:
            delta = complete(
                eng,
                "用学生做对过的题引导当前问题。保留一步，不透露答案。",
                dict(pair, cached_b=b),
            )
            sim = dict(
                hint=b + " " + delta["text"],
                decision="edit",
                reason="similarity threshold",
            )
        rec["similarity_score"] = score
    controller = release(
        eng, ep, b, sim, transport=transport, baseline=baseline
    )
    return controller


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("track", choices=["lt", "mtb"])
    parser.add_argument("model")
    a = parser.parse_args()
    eng = Engine(a.model)
    lt = a.track == "lt"
    folder = P / "outputs" / a.track / a.model
    src = folder / ("B0" if lt else "direct") / "generations.sqlite"
    base = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    eps = (
        {e["episode_id"]: e for e in episodes(P / "data/LongTutor/XES3G5M")}
        if lt
        else {}
    )
    clear = (
        {r["key"]: r for r in rows(P / "data/masks/clear-claims.jsonl")} if lt else {}
    )
    root = folder / "controllers"
    root.mkdir(exist_ok=True)
    lock = (root / "controller.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    db = sqlite3.connect(root / "receipts.sqlite")
    db.execute("create table if not exists receipts(key text primary key, data text)")
    dest = {}
    names = (
        ("vceg", "r", "u", "PLCD", "CLEAR-Mem", "RegulaTutor")
        if lt
        else ("prompt_only", "vceg")
    )
    # Attach DBs to one transaction so every row has matching output and receipts.
    for i, name in enumerate(names):
        folder.joinpath(name).mkdir(exist_ok=True)
        alias = f"arm{i}"
        db.execute(
            f"attach database ? as {alias}",
            (str(folder / name / "generations.sqlite"),),
        )
        db.execute(
            f"create table if not exists {alias}.results(key text primary key,prompt_sha text,record text)"
        )
        dest[name] = alias
    arms = dependencies()
    order = "rowid" if lt else "case when key like 'scaffolding%' or key like 'pedagogy%' then 0 else 1 end, rowid"
    for key, in base.execute("select key from results order by " + order).fetchall():
        if db.execute("select 1 from receipts where key=?", (key,)).fetchone():
            continue
        digest, blob = base.execute("select prompt_sha,record from results where key=?", (key,)).fetchone()
        row = json.loads(blob)
        rec = {}
        if not lt and not key.startswith(("scaffolding", "pedagogy")):
            hints = dict.fromkeys(names, row["text"])
            rec["branch"] = "shared_native"
        elif lt:
            try:
                head = object_from(row["text"])
            except ValueError:
                head = {}
            ep = eps[key]
            controller = historical_controller(eng, ep, rec)
            rec["v3"] = controller
            hints = {
                k: controller["releases"][arm]["hint"]
                for k, arm in (
                    ("r", arms.R),
                    ("u", arms.U),
                    ("PLCD", arms.SIM),
                    ("vceg", arms.FULL),
                )
            }
            for name, governance in (("CLEAR-Mem", clear[key]), ("RegulaTutor", None)):
                hints[name], rec[name] = reconstruct(eng, ep, governance)
            hints = {
                k: json.dumps(dict(head, content=v), ensure_ascii=False)
                for k, v in hints.items()
            }
        else:
            c = row["score_context"]
            question = public_text(c["question"])
            ep = episode(key, key, key, question)
            public = {"question": question, "dialogue": c["history"]}
            turns = [
                {"role": "teacher" if t["user"] in ("Teacher", "Tutor") else "student",
                 "text": public_text(t["text"])}
                for t in c["history"]
            ]
            b = public_text(row["text"])
            rem = 8192 - row["output_tokens"]
            controller = current_release(eng, ep, b, turns, cap=rem)
            rec["v3"] = controller
            control, rec["ordinary_calls"] = prompt_only(
                eng, public, b, rem, len(controller["local_calls"])
            )
            hints = {
                "vceg": controller["releases"][arms.FULL]["hint"],
                "prompt_only": control,
            }
        with db:
            for name, text in hints.items():
                record = dict(
                    row,
                    text=text,
                    shared_head=lt,
                    branch=rec.get("branch", "controller"),
                )
                db.execute(
                    f"insert into {dest[name]}.results values(?,?,?)",
                    (key, digest, json.dumps(record, ensure_ascii=False)),
                )
            db.execute(
                "insert into receipts values(?,?)",
                (key, json.dumps(rec, ensure_ascii=False)),
            )
        print("committed", key, flush=True)
        if time.time() >= float(os.getenv("WAVE_DEADLINE", "inf")):
            break
    expected = 1000 if lt else 10602
    if db.execute("select count(*) from receipts").fetchone()[0] == expected:
        for folder_name in [*names, "controllers"]:
            (folder / folder_name / "complete.json").write_text(
                json.dumps(dict(rows=expected))
            )


if __name__ == "__main__":
    main()


def revision_packet(question, turns, units):
    from .bounded import identity
    return dict(problem=public_text(question),
                history=[dict(role=public_text(t["role"]), text=public_text(t["text"])) for t in turns],
                moves=[dict(**identity(u), draft=u.text) for u in units],
                rule="Choose the smallest local revision to improve tutoring. Keep the draft if already good.")


def unverified_local(writer, question, turns, base, tokenizer):
    """One independent revision of b. Only enforce structure, locality and cost."""
    from .bounded import SYSTEM, parse_response, segment_draft
    try:
        units = segment_draft(base)
        if not units or not base.strip() or len(units) > 2:
            return base, "policy_scope", 0
        packet = revision_packet(question, turns, units)
        # Use the shared move-order and hash checks. Only VCEG needs complete
        # move coverage and licensed realizations after decoding.
        proposal = writer(SYSTEM, packet)
        patches = parse_response(packet, proposal, verified=False)
        replacements = {p["id"]: p["text"] for p in patches}
        spans = []
        for i, unit in enumerate(units):
            old = unit.text
            new = replacements.get(f"U{i+1}")
            spans.append(old if new is None else old[:len(old)-len(old.lstrip())] + new + old[len(old.rstrip()):])
        text = "".join(spans)
        if (visible_hint(text, tokenizer) != text or [u.text for u in segment_draft(text)] != spans):
            return base, "policy_scope", 0
        if text == base:
            return base, "unchanged", 0
        return text, "edit", 2 if len(patches) == 1 else 1
    except Exception as exc:
        from .english_edit import failure_code
        return base, failure_code(str(exc)), 0
