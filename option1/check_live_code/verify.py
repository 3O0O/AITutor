"""Read-only CPU replay of the completed allocation, before summary retrieval."""
from collections import defaultdict
import json

import checks
import greedy
import live
import examiner
import guide
import metrics
import runtime
import watch
from protocol import (ARMS, CAP, DATA, NAMES, OPENER, RUN, STOP, chat, digest,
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
            set(p["student_TR"]) == {"input", "mask", "output", "cold_same", "cold_transfer",
                                       "post_same", "post_transfer"} and
            p["QE_idle_mib"] >= watch.FLOOR, "student or mask parity")
    sanity = read(RUN / "sanity_replies.json")
    info = read(SUMMARY / "guide.json")
    guide.check_release(info["before_mib"], info["loaded_mib"], info["after_mib"])
    require(info["count"] == 124 and info["max_tokens"] <= 96 and info["released"] and
            info["model_sha256"] == digest(read(guide.PINS)) and
            info["cache_sha256"] == digest(guide.CACHE.read_bytes()), "guide provenance")
    require(p["sanity_guides_passed"] and p["overlap_free_mib"] >= watch.SPARE, "guided parity")
    flags = checks.pair_flags(examiner.sanity(), guide.read_guides(), sanity)
    require(all(flags) and flags == p["distinct_fluent_pairs"], "guided sanity")


def _requests(rows, tag, prompts, notes):
    """Independent reconstruction of ordered calls, ownership and native stops."""
    calls = defaultdict(dict)

    def add(move, role, p, answer, letter="N", note=None):
        req = chat(p, prompts, role, letter, note)
        key = digest(req)
        record = (req, answer)
        require(calls[move, role].setdefault(key, record) == record, "shared prefix divergence")

    for r in rows:
        for arm in ARMS[tag]:
            rec = r["arms"][arm]
            turns, decisions = rec["turns"], rec["decisions"]
            require(turns[0] == message("student", OPENER + r["problem"]) and
                    len(decisions) == len(turns)//2 and len(rec["student_calls"]) == len(turns[2::2])
                    and len(turns) <= 22, "opening or call count")
            letter = arm[-1]
            note = notes[r["idx"]] if letter != "N" else None
            end = ""
            for j, choice in enumerate(decisions):
                require(not end, "continued after termination")
                p = prefix(r["problem"], turns[:2*j+1])
                require(choice["prefix_sha256"] == digest(p) and choice["arm"] == letter and
                        choice["guide_sha256"] == (digest(note) if note else None), "guide or prefix")
                picked = choice["text"]
                add(j, "teacher", p, (picked, choice["call"]), letter, note)
                require(turns[2*j+1] == message("teacher", visible(picked)), "delivery drift")
                end = ("empty_teacher" if not visible(picked) else "natural" if STOP in picked else
                       "turn_limit" if j == 10 else "")
                if 2*j+2 < len(turns):
                    require(not end, "learner after termination")
                    text = turns[2*j+2]["content"]
                    add(j, "student", prefix(r["problem"], turns[:2*j+2], "student"),
                        (text, rec["student_calls"][j]))
                    if not text:
                        end = "empty_student"
            if not end:
                role = "teacher" if len(turns) % 2 else "student"
                add((len(turns)-1)//2, role, prefix(r["problem"], turns, role), None,
                    letter if role == "teacher" else "N", note if role == "teacher" else None)
                end = "context_limit"
            require(end == rec["end"], "end reason")
    for key in sorted(calls, key=lambda k: (k[0], k[1] == "student")):
        for batch in groups(list(calls[key].values()), 16):
            yield key[1], batch


def _batch(role, batch, engine, omni):
    requests = [x[0] for x in batch]
    records = [x[1][1] if x[1] else None for x in batch]
    if engine is None:
        entry = next(omni)
        replies = [[] if response is None else [message("assistant", response[0]), response[1]]
                   for _, response in batch]
        require(entry["request"] == digest(requests) and entry["response"] == digest(replies)
                and records == entry["records"], "Eduardo IPC digest")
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


def _telemetry(job):
    gpu = read(SUMMARY / "gpu.json")
    rows = _jsonl(RUN / "gpu_samples.jsonl")
    require(gpu["status"] == "complete" and gpu["worker_rc"] == 0 and gpu["job"] == job and
            rows and {r["uuid"] for r in rows} == {gpu["uuid"]}, "telemetry attribution")
    window = watch.Window()
    for r in rows:
        rolling = window.add(r["elapsed"], r["util"])
        require(rolling == r["rolling_pct"], "rolling core replay")
        forecast = window.forecast(sum(watch.remaining_risks(r["phase"]).values())) if r["elapsed"] >= watch.CHECK_FROM else None
        require(r["total"]-r["used"] >= watch.SPARE and r["projected_min_pct"] == forecast,
                "headroom or stress replay")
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
                            dialogues=600 if passed else 360, draws=23040 if passed else 5760), "outcome")
    cost = read(SUMMARY / "cost.json")
    require(sum(r.get("draws", 0) for r in cost["records"]) == outcome["draws"] and
            cost["guide_preparation_s"] == read(SUMMARY / "guide.json")["elapsed_s"], "timing inventory")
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
            for role, batch in _requests(rows, tag, prompts, guide.read_guides()):
                _batch(role, batch, q if role == "student" else tr if tag == "TR" else None, omni)
        for kind in kinds:
            for group in groups(rows, 6):
                _regrade(q, prompts, grade, group, arms, kind, info)
    require(next(omni, None) is None, "unmatched Eduardo request")
    safety = examiner.evidence(rows)
    gate = metrics.gate(rows, safety)
    require(gate["pass_gate"] == passed and gate == read(SUMMARY / "gate.json"), "spending gate replay")
    if passed:
        handoff = read(SUMMARY / "handoff.json")
        require(handoff["before_free_mib"] >= handoff["required_mib"] + watch.SPARE and
                handoff["predicted_floor_mib"] >= watch.FLOOR, "unsafe handoff")
        require(metrics.full(rows, safety) == read(SUMMARY / "full.json"), "full summary replay")
    else:
        require(not (SUMMARY / "full.json").exists(), "phase two after gate miss")
    count = examiner.packet(rows, q.tokenizer, verify=True)
    result = dict(**outcome, passed=True, pass_gate=passed, checkpoints=len(files), greedy=38,
                  native_regrades=outcome["draws"], packet_prefixes=count, gate_sha256=digest(gate),
                  after_60min_work_breaches=0, after_60min_release_breaches=teardown)
    save(SUMMARY / "verified.json", result)
    return result


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
