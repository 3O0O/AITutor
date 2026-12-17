"""Breadth-first natural dialogues. Group identical prefixes before each generation."""
from protocol import ARMS, OPENER, STOP, chat, choose, digest, groups, message, orders, prefix, require, visible


def generate(agent, requests, role):
    result = []
    for batch in groups(requests, 16):
        records = agent.turns(batch, role)
        require(len(records) == len(batch), "missing call")
        result.extend(records)
    return result


def group_active(rows, arms, role):
    grouped = {}
    for source in rows:
        for arm in arms:
            rec = source["arms"][arm]
            if rec["end"]:
                continue
            public = prefix(source["problem"], rec["turns"], role)
            key = digest(public)
            if key not in grouped:
                grouped[key] = (public, [])
            grouped[key][1].append((arm[-1], rec))
    return list(grouped.values())


def deliver(record, decision, move):
    record["decisions"].append(decision)
    picked = decision["b"] if decision["action"] == "intervene" else decision["a"]
    text = visible(picked)
    record["turns"].append(message("teacher", text))
    if not text:
        record["end"] = "empty_teacher"
    elif STOP in picked:
        record["end"] = "natural"
    elif move == 11:
        record["end"] = "turn_limit"


def propose(q, tutor, blocks, prompts, move):
    for batch in groups(blocks, 16):
        a_rows = generate(tutor, [chat(p, prompts, "teacher") for p, _ in batch], "teacher")
        need = [i for i, (_, owners) in enumerate(batch)
                if a_rows[i] and any(arm != "N" for arm, _ in owners)]
        b_rows = dict(zip(need, generate(tutor, [chat(batch[i][0], prompts, "teacher", True)
                                               for i in need], "teacher")))
        comparisons, targets = [], []
        for i, (p, owners) in enumerate(batch):
            a, b = a_rows[i], b_rows.get(i)
            for arm, record in owners:
                if a is None:
                    record["end"] = "context_limit"
                    continue
                d = dict(a=a["text"], b=None, action="native", ab=None, ba=None,
                         prefix_sha256=digest(p), a_call={k: v for k, v in a.items() if k != "text"})
                if arm != "N":
                    d["action"] = "fallback"
                    if b is not None:
                        d.update(b=b["text"], b_call={k: v for k, v in b.items() if k != "text"})
                        comparisons.append(orders(p, d["a"], d["b"], arm, q.tokenizer))
                        targets.append((record, d))
                        continue
                    d["reason"] = "alternative_context_limit"
                deliver(record, d, move)
        if comparisons:
            outcomes = q.margins(comparisons)
            require(len(outcomes) == len(targets), "missing comparison")
            for (record, d), (ab, ba) in zip(targets, outcomes):
                d.update(ab=ab, ba=ba, action=choose(d["a"], d["b"], ab, ba))
                deliver(record, d, move)


def converse(q, tutor, sources, tag, prompts, checkpoint):
    arms = ARMS[tag]
    for row in sources:
        for arm in arms:
            row["arms"][arm] = dict(turns=[message("student", OPENER + row["problem"])],
                                    decisions=[], student_calls=[], end="")
    saved = set()

    def flush():
        for row in sources:
            for arm in arms:
                key = (row["idx"], arm)
                rec = row["arms"][arm]
                if rec["end"] and key not in saved:
                    checkpoint(*key, rec)
                    saved.add(key)

    for move in range(1, 12):
        active = group_active(sources, arms, "teacher")
        if not active:
            break
        propose(q, tutor, active, prompts, move)
        flush()
        for batch in groups(group_active(sources, arms, "student"), 16):
            answers = generate(q, [chat(p, prompts, "student") for p, _ in batch], "student")
            for (_, owners), response in zip(batch, answers):
                for _, record in owners:
                    if response is None:
                        record["end"] = "context_limit"
                        continue
                    record["student_calls"].append({k: v for k, v in response.items() if k != "text"})
                    record["turns"].append(message("student", response["text"]))
                    if not response["text"]:
                        record["end"] = "empty_student"
            flush()
        print(tag, "move", move, "completed", len(saved), flush=True)
    require(len(saved) == len(sources) * len(arms), "unfinished dialogue")
