"""Natural native rollouts. Share only identical public student requests."""
import time
from protocol import ARMS, OPENER, STOP, chat, digest, groups, message, prefix, require, visible


def active(sources, arms, role, guides, prompts):
    unique = {}
    for row in sources:
        for name in arms:
            rec = row["arms"][name]
            if rec["end"]:
                continue
            p = prefix(row["problem"], rec["turns"], role)
            arm = name[-1] if role == "teacher" else "N"
            note = guides[row["idx"]] if arm != "N" else None
            req = chat(p, prompts, role, arm, note)
            key = digest(req)
            if key not in unique:
                unique[key] = (req, digest(p), arm, digest(note) if note else None, [])
            unique[key][-1].append(rec)
    return list(unique.values())


def deliver(rec, role, response, move, stamp, arm, note_hash):
    if response is None:
        rec["end"] = "context_limit"
        return
    raw = response["text"]
    meta = {k:v for k,v in response.items() if k != "text"}
    if role == "teacher":
        rec["decisions"].append(dict(text=raw, prefix_sha256=stamp, call=meta,
                                     guide_sha256=note_hash, arm=arm))
        text = visible(raw)
        if not text:
            rec["end"] = "empty_teacher"
        elif STOP in raw:
            rec["end"] = "natural"
        elif move == 11:
            rec["end"] = "turn_limit"
    else:
        text = raw
        rec["student_calls"].append(meta)
        if not text:
            rec["end"] = "empty_student"
    rec["turns"].append(message(role, text))


def converse(q, tutor, sources, tag, prompts, guides, checkpoint, snapshot=None, timing=None):
    arms = ARMS[tag]
    for row in sources:
        for arm in arms:
            row["arms"][arm] = dict(turns=[message("student", OPENER + row["problem"])],
                                    decisions=[], student_calls=[], end="")
    saved = set()
    for move in range(1, 12):
        start = time.monotonic()
        for role, agent in (("teacher", tutor), ("student", q)):
            blocks = active(sources, arms, role, guides, prompts)
            for batch in groups(blocks, 16):
                records = agent.turns([b[0] for b in batch], role)
                require(len(records) == len(batch), "missing response")
                for (_, stamp, letter, note_hash, owners), reply in zip(batch, records):
                    for rec in owners:
                        deliver(rec, role, reply, move, stamp, letter, note_hash)
            for row in sources:
                for arm in arms:
                    key = (row["idx"], arm)
                    rec = row["arms"][arm]
                    if rec["end"] and key not in saved:
                        checkpoint(*key, rec)
                        saved.add(key)
        if snapshot:
            for group in groups(sources, 6):
                snapshot(group, tag, move)
        if timing:
            timing(tag+"_live", start, complete=len(saved), move=move)
        print(tag, "move", move, "completed", len(saved), flush=True)
        if len(saved) == len(sources)*len(arms):
            break
    require(len(saved) == len(sources)*len(arms), "unfinished dialogue")
