"""Native masked draws for the evaluation interpreter."""
import time
import cost
from protocol import RUN, digest, groups, ids, read, require
from runtime import native

KINDS = ("transfer", "same")


def masked(prompts, problem, turns, kind, variant):
    native()
    from eduardo import assessment
    require(kind in KINDS and bool(variant), "assessment data")
    messages = assessment(prompts, problem, variant if kind == "transfer" else "", turns)
    for t, m in zip(turns, messages[1:-1]):
        if t["role"] == "teacher":
            require(m == {"role": "user", "content": "(hidden)"}, "teacher leak")
        else:
            require(m == {"role": "assistant", "content": t["content"]}, "student drift")
    require(len(messages) == len(turns) + 2 and
            sum(m["content"].count(variant) for m in messages) == int(kind == "transfer"),
            "variant contamination")
    return messages


def grade(grade_fn, row, answer):
    result = grade_fn(row["text"], answer)
    require(result["acc"] in (0, 1) and result["incorrect_format"] in (0, 1), "nonbinary grade")
    return dict(row, hit=bool(result["acc"]), malformed=bool(result["incorrect_format"]))


def draw_seed(group_seed, start):
    return group_seed if not start else int(digest(f"eduardo:{group_seed}:{start}")[:16], 16)


def layout(indices, kind, cold):
    # Six sources per logical group, native order, each test on a separate pass.
    require(kind in KINDS and len(indices) == 6, "invalid logical draw group")
    return dict(batch_cells=[[i, kind] for i in indices], group_seed=42 + 2*indices[0] + int(kind == "transfer"),
                microbatch=96 if cold else 48)


def chunks(widths, step):
    """Native recursive split, applied once to the widest aligned prompts in all arms."""
    def split(start, end):
        width = max(widths[start:end])
        if (end-start)*width > 131072:
            require(end > start+1, "post token budget")
            mid = (start + end)//2
            yield from split(start, mid)
            yield from split(mid, end)
        else:
            yield start, end, width
    for start in range(0, len(widths), step):
        yield from split(start, min(len(widths), start + step))


def assess_group(q, group, arms, kind, prompts, exam, grader, commit):
    spec = layout([s["idx"] for s in group], kind, arms == ("Cold",))
    inputs, lengths = {}, {}
    for arm in arms:
        texts = []
        for source in group:
            i = source["idx"]
            info = exam[str(i)]
            rec = source["arms"][arm]
            messages = masked(prompts, source["problem"], rec.get("turns", []), kind, info["transfer_problem"])
            texts.append(q.render(messages))
        inputs[arm] = texts
        lengths[arm] = [len(ids(q.tokenizer, text)) for text in texts]
    widths = [max(x[pos] for x in lengths.values()) for pos in range(6) for _ in range(16)]
    require(max(widths) + 800 <= q.window, "masked context overflow")
    results = {a: [] for a in arms}
    for start, end, width in chunks(widths, spec["microbatch"]):
        value = draw_seed(spec["group_seed"], start)
        for arm in arms:
            batch = [inputs[arm][i//16] for i in range(start, end)]
            rows = q.sample(batch, 800, value, width=width)
            require(len(rows) == end-start, "partial draw group")
            for j, item in enumerate(rows, start):
                pos, d = divmod(j, 16)
                require(item["input_tokens"] == lengths[arm][pos] and 0 <= item["output_tokens"] <= 800,
                        "invalid native attempt")
                answer = exam[str(group[pos]["idx"])]["answer" if kind == "same" else "transfer_answer"]
                results[arm].append(grade(grader, dict(
                    item, draw=d, batch_seed=value, microbatch_start=start, microbatch_size=end-start,
                    padded_width=width, group_seed=spec["group_seed"], batch_position=pos,
                    batch_cells=spec["batch_cells"], prompt_sha256=digest(inputs[arm][pos])), answer))
        # A source is resumable as soon as every assigned arm has a complete 16-draw cell.
        for pos in range(start//16, end//16):
            source = group[pos]
            cells = {a: results[a][16*pos:16*(pos+1)] for a in arms}
            require(all(len(v) == 16 for v in cells.values()), "incomplete source")
            commit(source["idx"], kind, cells)
            for arm, records in cells.items():
                source["arms"][arm][kind] = records


def assess(q, sources, arms, kind, prompts, commit):
    native()
    from eduardo_score import grader
    exam = read(RUN / "sealed/exam.json")
    score = grader()
    for block, group in enumerate(groups(sources, 6)):
        start = time.monotonic()
        assess_group(q, group, arms, kind, prompts, exam, score, commit)
        cost.record(RUN, arms[0].split("_")[0]+"_draws", start,
                    first=group[0]["idx"], kind=kind, draws=len(arms)*len(group)*16)
        print(arms, kind, "completed", 6*(block+1), flush=True)
