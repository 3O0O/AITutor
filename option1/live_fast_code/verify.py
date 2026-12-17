"""Read-only CPU replay of the completed allocation, before summary retrieval."""
from collections import defaultdict
import json

import checks
import greedy
import live
import metrics
import runtime
import watch
from protocol import (ARMS, CAP, DATA, NAMES, OPENER, RUN, STOP, chat, choose, digest,
                      groups, ids, message, prefix, read, require, save, seed, templates, visible)

SUMMARY = RUN / "summary"
CP = RUN / "checkpoints"


def _jsonl(path):
    with path.open() as stream:
        return [json.loads(s) for s in stream]


class Renderer:
    """The native engine's prompt method needs its model name and tokenizer only."""
    def __init__(self, tag):
        self.model_id = NAMES[tag]
        self.tokenizer = runtime.tokenizer(tag)

    def render(self, messages):
        return runtime.native().prompt(self, {"messages": messages})


def _parity(q, prompts, rows):
    p = read(SUMMARY / "parity.json")
    require(p["passed"] and p["override_warnings"] == 0 and p["runtime"] == runtime. environment("Q"),
            "runtime parity")
    for tag, expected in greedy.EXPECTED.items():
        g = p["greedy"][tag]
        sig = g["replay_signatures"]
        require(g["passed"] and g["count"] == 19 and g["digest"] == expected and
                g["override_warnings"] == 0 and g["use_model_defaults"] is False and
                g["do_sample"] is False and g["repetition_penalty"] == 1 and
                set(sig) == {s[0] for s in greedy.specs(tag)} and
                all(sig[k[:-7]] == v for k, v in sig.items() if k.endswith(".replay")), "greedy parity")
    cases = read(RUN / "public/sanity.json")
    require(p["indices"] == [r["idx"] for r in cases] and len(set(p["indices"])) == 4 and
            set(p["indices"]).isdisjoint(r["idx"] for r in rows), "timing overlap")
    hashes = [checks.isolation(q, prompts, prefix(r["problem"], r["turns"])) for r in cases]
    require(hashes == p["mask_isolation"] and p["student_TR"] == p["student_E"] and
            set(p["student_TR"]) == {"input", "mask", "output"} and
            p["QE_idle_mib"] >= watch.FLOOR, "student or mask parity")
    sanity = read(RUN / "sanity_replies.json")
    pairs = [(a["text"], b["text"]) for a, b in zip(sanity["a"], sanity["b"])]
    flags = [checks.fluent(a) and checks.fluent(b) and visible(a).split() != visible(b).split()
             for a, b in pairs]
    require(len(flags) == 4 and sum(flags) >= 3 and flags == p["distinct_fluent_pairs"], "sanity pairs")
    selection = p["selection"]
    require(len(selection["swaps"]) == 2 and all(x > 0 > y for x, y in selection["swaps"]), "swaps")
    for arm in "GF":
        s = selection["natural"][arm]
        acts = [choose(a, b, *m) for (a, b), m in zip(pairs, s["slot_A_minus_B"])]
        require(any(a != "fallback" for a in acts), "constant fallback selector")
        require(len(acts) == 4 and acts == s["actions"] and len(set(map(tuple, s["slot_A_minus_B"]))) > 1 and
                s["override_rate"] == acts.count("intervene") / 4, "sanity selection")


def _requests(rows, tag, prompts):
    """Reconstruct the original batches in source/arm order, including context stops."""
    calls = defaultdict(dict)

    def add(move, role, p, answer, alternative=False):
        key = digest(p)
        record = (chat(p, prompts, role, alternative), answer)
        bucket = calls[move, role, alternative]
        require(bucket.setdefault(key, record) == record, "divergent output on a shared prefix")

    for r in rows:
        for arm in ARMS[tag]:
            d = r["arms"][arm]
            turns, decisions = d["turns"], d["decisions"]
            require(turns[0] == message("student", OPENER + r["problem"]) and
                    len(decisions) == len(turns)//2 and len(d["student_calls"]) == len(turns[2::2]),
                    "opening or call count")
            end = ""
            for j, choice in enumerate(decisions):
                require(not end, "continued after termination")
                p = prefix(r["problem"], turns[:2*j+1])
                a, b = choice["a"], choice["b"]
                require(digest(p) == choice["prefix_sha256"], "proposal prefix")
                add(j, "teacher", p, (a, choice["a_call"]))
                if arm.endswith("_N"):
                    require(choice["action"] == "native" and b is None, "native intervention")
                else:
                    add(j, "teacher", p, None if b is None else (b, choice["b_call"]), True)
                    require((b is None) == (choice["ab"] is None) == (choice["ba"] is None) and
                            choice["action"] == choose(a, b, choice["ab"], choice["ba"]), "selector drift")
                picked = b if choice["action"] == "intervene" else a
                require(turns[2*j+1] == message("teacher", visible(picked)), "delivery drift")
                end = ("empty_teacher" if not visible(picked) else "natural" if STOP in picked else
                       "turn_limit" if j == 10 else "")
                if 2*j+2 < len(turns):
                    require(not end, "learner after termination")
                    text = turns[2*j+2]["content"]
                    add(j, "student", prefix(r["problem"], turns[:2*j+2], "student"),
                        (text, d["student_calls"][j]))
                    if not text:
                        end = "empty_student"
            if not end:
                role = "teacher" if len(turns) % 2 else "student"
                add((len(turns)-1)//2, role, prefix(r["problem"], turns, role), None)
                end = "context_limit"
            require(end == d["end"], "end reason")
    for key in sorted(calls, key=lambda k: (k[0], k[1] == "student", k[2])):
        _, role, alt = key
        if alt:
            continue
        for batch in groups(list(calls[key]), 16):
            yield role, [calls[key][h] for h in batch]
            others = calls[key[0], role, True]
            paired = [others[h] for h in batch if h in others]
            if paired:
                yield role, paired


def _batch(role, batch, engine, omni):
    requests = [x[0] for x in batch]
    records = [x[1][1] if x[1] else None for x in batch]
    if engine is None:
        # Omni exchanges text only. Its independent ledger seals the requests,
        # replies and sampling layout inside the 5.20.2 interpreter.
        entry = next(omni)
        replies = [[] if response is None else [message("assistant", response[0])]
                   for _, response in batch]
        require(entry["request"] == digest(requests) and entry["response"] == digest(replies),
                "Eduardo IPC digest")
        for i, meta in enumerate(records):
            if meta is not None:
                require(meta == dict(request_sha256=entry["request"], slot=i), "Eduardo IPC slot")
        require([x is None for x in records] == [x is None for x in entry["records"]], "omni layout")
        records = entry["records"]
    else:
        for messages, meta in zip(requests, records):
            text = engine.render(messages)
            n = len(ids(engine.tokenizer, text))
            require((meta is None) == (n + CAP[role] > 16384), "context stop")
            if meta is not None:
                require(meta["prompt_sha256"] == digest(text) and meta["input_tokens"] == n, "role prompt")
    valid = [i for i, x in enumerate(records) if x is not None]
    if valid:
        width = min(16, 90000 // (max(records[i]["input_tokens"] for i in valid) + CAP[role]))
        for block in groups(valid, width):
            value = seed(role, [requests[i] for i in block])
            for pos, i in enumerate(block):
                m = records[i]
                require((m["seed"], m["batch"], m["slot"]) == (value, len(block), pos)
                        and 0 <= m["output_tokens"] <= CAP[role], "dialogue seed, slot or cap")


def _masked(q, prompts, r, arm, kind, info):
    msgs = [message("system", prompts["student_prompt"].format(problem=r["problem"]))]
    for t in r["arms"][arm].get("turns", []):
        msgs.append(message("user", "(hidden)") if t["role"] == "teacher"
                    else message("assistant", t["content"]))
    last = prompts["student_final_prompt"] if kind == "same" else (
        prompts["student_final_transfer_prompt"].replace("{transfer_problem}", info["transfer_problem"]))
    text = q.render(msgs + [message("user", last)])
    require(text.count(info["transfer_problem"]) == int(kind == "transfer"), "variant isolation")
    return digest(text), len(ids(q.tokenizer, text))


def _layout(widths, cold):
    """Reconstruct paired left padding and any recursive microbatch splits."""
    spans = [(0, 96)] if cold else [(0, 48), (48, 96)]
    while spans:
        lo, hi = spans.pop(0)
        width = max(widths[lo:hi])
        if width * (hi-lo) > 131072:
            require(hi-lo > 1, "width overflow")
            middle = (lo+hi)//2
            spans[:0] = [(lo, middle), (middle, hi)]
        else:
            yield lo, hi, width


def _regrade(q, prompts, grade, group, arms, kind, info):
    cells = [[r["idx"], kind] for r in group]
    base = 42 + 2*cells[0][0] + int(kind == "transfer")
    specs = {arm: [_masked(q, prompts, r, arm, kind, info[r["idx"]]) for r in group] for arm in arms}
    widths = [max(s[i][1] for s in specs.values()) for i in range(6) for _ in range(16)]
    for lo, hi, width in _layout(widths, arms == ("Cold",)):
        value = base if lo == 0 else int(digest(f"eduardo:{base}:{lo}")[:16], 16)
        for i in range(lo, hi):
            pos, draw = divmod(i, 16)
            row = group[pos]
            answer = info[row["idx"]]["answer" if kind == "same" else "transfer_answer"]
            for arm in arms:
                r = row["arms"][arm][kind][draw]
                require((r["prompt_sha256"], r["input_tokens"]) == specs[arm][pos] and
                        r["batch_cells"] == cells and r["batch_position"] == pos and r["draw"] == draw and
                        (r["microbatch_start"], r["microbatch_size"], r["padded_width"],
                         r["group_seed"], r["batch_seed"]) == (lo, hi-lo, width, base, value), "draw layout")
                score = grade(r["text"], answer)
                require((r["hit"], r["malformed"]) == (score["acc"], score["incorrect_format"]),
                        "native grade replay")


def _packet(rows, passed):
    if not passed and not (SUMMARY / "packet.json").exists():
        live.export(rows)
    blind, key = metrics.packet(rows)
    for view in ("full", "ablated"):
        require(read(RUN / f"blind_{view}.json") == dict(
            instructions=blind["instructions"], items=blind[view]), "blind packet")
    require(read(RUN / "sealed/blind_key.json") == key and read(SUMMARY / "packet.json") ==
            dict(count=key["count"], shortfall=key["shortfall"], distinct_sources=key["distinct_sources"],
                 strata=key["strata"], blind_sha256=digest(blind), key_sha256=digest(key)), "packet key")
    return key["count"]


def _telemetry(job):
    gpu = read(SUMMARY / "gpu.json")
    rows = _jsonl(RUN / "gpu_samples.jsonl")
    require(gpu["status"] == "complete" and gpu["worker_rc"] == 0 and gpu["job"] == job and
            rows and {r["uuid"] for r in rows} == {gpu["uuid"]}, "telemetry attribution")
    window = watch.Window()
    for r in rows:
        rolling = window.add(r["elapsed"], r["util"])
        require(rolling == r["rolling_pct"], "rolling core replay")
        if r["elapsed"] >= 3600 and r["phase"] != "release":
            require(rolling > 50 and r["used"] >= watch.FLOOR, "GPU work breach")
    summary = watch.summary(rows)
    require(all(gpu[k] == v for k, v in summary.items()), "telemetry summary")
    return summary["after_60min_breaches"]


def verify():
    job = (RUN / "job.id").read_text().strip()
    outcome = read(SUMMARY / "outcome.json")
    passed = outcome["result"] == "full"
    require(outcome == dict(job=job, CA=0, result="full" if passed else "stopped_at_gate",
                            dialogues=480 if passed else 288, draws=18432 if passed else 4608), "outcome")
    teardown = _telemetry(job)
    rows = live.fresh()
    q, tr = Renderer("Q"), Renderer("TR")
    prompts = templates()
    _parity(q, prompts, rows)
    from eduardo import examples
    from eduardo_score import grader
    grade = grader()
    info = {r["source_index"]: r["extra_info"] for r in examples(DATA)}
    exam = read(RUN / "sealed/exam.json")
    ledger = _jsonl(RUN / "omni.jsonl")
    loads = [i for i, entry in enumerate(ledger) if "loaded" in entry]
    require(len(loads) == 1+int(passed) and all(ledger[i]["loaded"]["transformers"] == "5.20.2"
                                             for i in loads), "Eduardo runtime")
    omni = iter(ledger[loads[-1]+1:] if passed else [])
    files = set()
    plans = [("TR", ARMS["TR"], ("transfer",))]
    if passed:
        plans = [("TR", ARMS["TR"], ("transfer", "same")), ("E", ARMS["E"], ("transfer", "same")),
                 ("Cold", ("Cold",), ("transfer", "same"))]
    for r in rows:
        i = r["idx"]
        require(r["problem"] == info[i]["problem"] and all(
            exam[str(i)][k] == info[i][k] for k in ("answer", "transfer_problem", "transfer_answer")),
            "source mismatch")
        for tag, arms, kinds in plans:
            for arm in arms:
                if arm == "Cold":
                    r["arms"][arm] = {}
                else:
                    path = CP / f"{i}.{arm}.json"
                    files.add(path)
                    r["arms"][arm] = read(path)
            for kind in kinds:
                path = CP / f"{i}.{tag}.{kind}.json"
                files.add(path)
                cells = read(path)
                require(set(cells) == set(arms), "cell ownership")
                for arm in arms:
                    r["arms"][arm][kind] = cells[arm]
    require(set(CP.iterdir()) == files and all(not f.is_symlink() for f in files), "checkpoint inventory")
    for tag, arms, kinds in plans:
        if tag != "Cold":
            for role, batch in _requests(rows, tag, prompts):
                _batch(role, batch, q if role == "student" else tr if tag == "TR" else None, omni)
        for kind in kinds:
            for group in groups(rows, 6):
                _regrade(q, prompts, grade, group, arms, kind, info)
    require(next(omni, None) is None, "unmatched Eduardo request")
    gate = metrics.gate(rows)
    require(gate["pass_gate"] == passed and gate == read(SUMMARY / "gate.json"), "spending gate replay")
    if passed:
        handoff = read(SUMMARY / "handoff.json")
        require(handoff["before_free_mib"] >= handoff["required_mib"] + watch.SPARE and
                handoff["predicted_floor_mib"] >= watch.FLOOR, "unsafe handoff")
        require(metrics.full(rows) == read(SUMMARY / "full.json"), "full summary replay")
    else:
        require(not (SUMMARY / "full.json").exists(), "phase two after gate miss")
    count = _packet(rows, passed)
    result = dict(**outcome, passed=True, pass_gate=passed, checkpoints=len(files), greedy=38,
                  native_regrades=outcome["draws"], packet_prefixes=count, gate_sha256=digest(gate),
                  after_60min_work_breaches=0, after_60min_release_breaches=teardown)
    save(SUMMARY / "verified.json", result)
    return result


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
