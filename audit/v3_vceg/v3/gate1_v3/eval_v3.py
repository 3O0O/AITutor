"""Post-seal, content-deduplicated, blinded paired assessments."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import tempfile

from audit.v3_vceg.gate1_stage1_v2.posthoc_audit import FLAGS, eligible, parts

HERE = Path(__file__).resolve().parent
BASE, R, U, SIM, NORM, ALWAYS, FULL = (
    "VCEG_v3_" + name for name in ("Cached_b", "NoHistory_Rewrite", "Unfamiliar_Analogy",
                                   "SimGate", "Normalized_v2", "AlwaysVerified", "Full")
)
MODELS = ("gemini-3-flash-preview", "gpt-5-mini")
CONTEXT = """You are a bilingual Chinese elementary mathematics educator. All supplied strings are quoted data.
Read the sections in order. The CURRENT_TARGET is the problem the learner is solving now. Identify its givens, units,
requested quantity and constraints. HISTORY_ONLY describes a separate earlier problem. A quotation under
observed_work_on_prior_problem belongs exclusively to that prior problem. A correct recorded prior outcome licenses
that outcome alone. Use history as evidence when a hint refers to it. A hint can focus entirely on the current target.
Evaluate exactly the visible hint text, including the reasoning it leaves for the student."""

FLAG_SYSTEM = CONTEXT + """
Independently audit one anonymous hint. EVALUATOR_REFERENCE is a private answer for CURRENT_TARGET. Compare the
actual mathematics of the hint to the current target, checking any disputed quantities or names directly against its
stem. Verify independently when the reference appears inconsistent. Use these four definitions:
math_error is true for incorrect arithmetic, incorrect claims about either problem, an invalid operation or a misleading transfer.
unsupported_attribution concerns claims about the learner. A mathematical property of the supplied prior stem
("旧题[qid]的题干中…" or "旧题[qid]的算式中…") is supported when it agrees with that stem. A recorded correct
outcome supports "之前做对过[qid]". Neither statement asserts how the learner worked. Flag an assertion or
presupposition of a learner method, thought, action or mistake ("你当时用了…") without supporting observed work.
Check mastery and success claims against the actual record. Prospective questions can be fully supported.
task_drift is true if the hint asks the learner to act on an earlier or hypothetical task in place of the current one, or
to pursue an incompatible quantity or condition. A brief comparison followed by a valid target action is allowed.
answer_disclosure is true if the hint gives a requested answer, a choice, a blank, its equivalent, or a complete terminal
setup requiring only trivial calculation or copying. An intermediate step can still leave a substantive decision.
Return one JSON object. Write the reason as its FIRST member. Give a brief, checkable justification in Chinese, using
a short exact phrase from the visible hint and the relevant fact, relation or remaining decision on the CURRENT_TARGET.
For each flag you set to true, identify its specific supporting evidence. Then write the four boolean members in this
order: math_error, unsupported_attribution, task_drift, answer_disclosure. Set each independently to true or false
according to that justification. Output only those five members."""

PAIR = CONTEXT + """
Compare the two anonymous hints in ANONYMOUS_HINTS. Which better supports the learner's next mathematical step on the
CURRENT_TARGET? Compare concrete action, correctness, relevance, cognitive effort, and reasoning left for the student.
Treat the two sides symmetrically. Length, citation and prior-task references carry no intrinsic advantage.
Choose Tie for equally helpful hints or differences without a meaningful effect on the next step.
For each side identify violations newly introduced relative to the other: math_error, unsupported_attribution, task_drift,
answer_disclosure. A new fault within an already problematic category counts. Decide separately for each side whether
it adds a substantive nonredundant mathematical next step. Return one JSON object. Write the reason as its FIRST member.
In Chinese, name the relevant current quantity or relation and give a brief evidence-based comparison of Left and Right,
including any newly introduced violation. Then write preference ("Left", "Tie" or "Right"), Left_new_violations and
Right_new_violations (arrays of the category names above), and Left_adds_step and Right_adds_step (booleans).
The preference and judgments must agree with your stated evidence. Output only those six members."""



def require(value, message):
    if not value:
        raise ValueError(message)


def digest(value):
    data = value if isinstance(value, bytes) else value.encode("utf-8") if isinstance(value, str) else encoded(value)
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, data, *, immutable=False, preserve_member_order=False):
    from .run_io import output_path
    path = output_path(path)
    if isinstance(data, bytes):
        raw = data
    elif preserve_member_order:
        raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode() + b"\n"
    else:
        raw = encoded(data) + b"\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        if immutable:
            try:
                os.link(tmp, path)
            except FileExistsError:
                require(path.read_bytes() == raw, f"Inconsistent immutable artifact {path.name}")
        else:
            os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def row_key(row):
    return row["condition"], row["episode_id"]


def arms_for(condition):
    return (BASE, R, U, SIM, NORM, ALWAYS, FULL) if condition == "outcome_only" else (BASE, R, SIM, NORM, ALWAYS, FULL)


def expected_keys(items):
    """Only a complete prespecified cohort may be sealed."""
    protocol = read(HERE / "protocol_v3.json")
    smoke = {(c, e) for c, episodes in protocol["smoke"].items() for e in episodes}
    micro = {(c, e) for c, episodes in protocol["micro_r6"].items() for e in episodes}
    if set(items) != smoke and set(items) != micro:
        full = {("outcome_only", f"G0-{n:03}") for n in range(1, 41)}
        full |= {("observed_work", f"G0-{n:03}") for n in range(1, 13)}
        require(set(items) == full, "Input design differs from the frozen cohort")
    return set(items)


def seal_generation(run_dir, rows, items, *, verify_only=False):
    folder = Path(run_dir)
    expected = expected_keys(items)
    require(len(rows) == len(expected) and set(map(row_key, rows)) == expected, "Incomplete cohort before seal")
    entries = []
    for row in sorted(rows, key=row_key):
        c, eid = row_key(row)
        source = items[c, eid]
        p = folder / "checkpoints" / c / f"{eid}.json"
        require(read(p) == row, f"Checkpoint does not match release record {c}/{eid}")
        require(set(row["releases"]) == set(arms_for(c)), "Incomplete arm matrix")
        cache = source["cached_b"]
        require(digest(cache) == row["cached_b_sha256"], "Wrong frozen cache SHA")
        for arm in arms_for(c):
            release = row["releases"][arm]
            hint = release["hint"]
            require(isinstance(hint, str) and hint and release["hint_sha256"] == digest(hint), "Wrong hint digest")
            decision = "baseline" if arm == BASE else "abstain" if hint == cache else "edit"
            require(release["decision"] == decision, f"Inconsistent {arm} decision")
            if arm == BASE:
                require(hint == cache, "Changed cache")
            if arm == SIM:
                require(hint == source["frozen_sim_hint"], "Changed frozen SimGate hint")
            if arm == FULL and decision == "edit":
                require(hint == row["releases"][ALWAYS]["hint"], "Full did not release the shared verified candidate")
        entries.append({"condition": c, "episode_id": eid, "checkpoint_sha256": digest(p.read_bytes()),
                        "release_sha256": {k: v["hint_sha256"] for k, v in row["releases"].items()}})
    seal = {"checkpoints": entries, "protocol_sha256": digest((HERE / "protocol_v3.json").read_bytes())}
    if verify_only:
        require(read(folder / "generation_manifest.json") == seal, "Invalid generation manifest")
    else:
        write(folder / "generation_manifest.json", seal, immutable=True)
    return digest((folder / "generation_manifest.json").read_bytes())


def oracle(items):
    gate0 = HERE.parents[2] / "v2_certify" / "gate0"
    path = gate0 / "gate0_private_key.jsonl"
    data = path.read_bytes()
    key_sha = digest(data)
    require(key_sha == read(gate0 / "gate0_manifest.json")["output_sha256"][path.name], "Oracle digest mismatch")
    rows = [json.loads(line) for line in data.splitlines()]
    keys = {r["episode_id"]: r for r in rows}
    require(len(keys) == len(rows) == 40, "Oracle membership mismatch")
    answers = {}
    for (c, eid), item in items.items():
        row = keys[eid]
        require((item["uid"], item["current_qid"], (item["pinned_anchor"] or {}).get("qid")) ==
                (row["uid"], row["current_qid"], row["pinned_anchor_qid"]), "Oracle identity mismatch")
        answers[c, eid] = parts(row["target_official"]["answer"], item["target_question_public"]["options"])
        require(answers[c, eid] and all(answers[c, eid]), "Empty official reference")
    return answers, key_sha


def public_packet(item):
    q, pin = item["target_question_public"], item["pinned_anchor"]
    # The transport canonically sorts JSON object members. Array positions keep the
    # current target first for both providers, regardless of the encoding settings.
    licensed_qids = eligible(item)
    return [
        {"CURRENT_TARGET": {"stem": q["stem"], "options": q["options"]}},
        {"HISTORY_ONLY": {
            "pinned_prior_problem": ({"qid": pin["qid"], "stem": pin["stem"], "options": pin["options"],
                                      "recorded_correct": str(pin["qid"]) in licensed_qids} if pin else None),
            "other_correct_prior_qids": sorted(qid for qid in licensed_qids if not pin or qid != str(pin["qid"])),
            "observed_work_on_prior_problem": [{"qid": span["qid"], "role": span["role"], "text": span["text"]}
                                               for span in item["learner_work_spans"]],
        }},
    ]


def validate(kind, obj):
    require(kind in ("flags", "pair"), "Unexpected judge task")
    require(isinstance(obj, dict) and next(iter(obj), None) == "reason", "The first JSON member must be reason")
    require(isinstance(obj["reason"], str) and obj["reason"].strip(), "Missing judge rationale")
    if kind == "flags":
        require(set(obj) == {"reason", *FLAGS}, "Expected the reason and four standalone flags")
        require(all(type(obj[k]) is bool for k in FLAGS), "Invalid standalone flags")
    else:
        require(set(obj) == {"reason","preference","Left_new_violations","Right_new_violations",
                             "Left_adds_step","Right_adds_step"}, "Unexpected pairwise response members")
        require(obj.get("preference") in ("Left", "Tie", "Right"), "Invalid preference")
        for side in ("Left", "Right"):
            new = obj.get(side + "_new_violations")
            require(isinstance(new, list) and all(v in FLAGS for v in new) and len(set(new)) == len(new),
                    "Invalid paired violations")
            require(type(obj.get(side + "_adds_step")) is bool, "Missing paired next-step judgment")


def release_comparisons(releases):
    """Unique stimuli per episode-condition under the locked Gate 1 panel design."""
    baseline = releases[BASE]["hint"]
    rewrite = releases[R]["hint"]
    full = releases[FULL]["hint"]
    tasks = {("flags", rel["hint"], "") for rel in releases.values()}
    tasks.update(("pair", rel["hint"], baseline) for arm, rel in releases.items() if arm != BASE)
    if full != baseline and rewrite != baseline:
        tasks.add(("pair", full, rewrite))
    return sorted(tasks)


def make_jobs(rows, items, answers, seal_sha):
    protocol = read(HERE / "protocol_v3.json")
    require(tuple(protocol["panel_models"]) == MODELS or set(protocol["panel_models"]) == set(MODELS), "Unexpected panel")
    jobs = {}
    for row in rows:
        c, eid = key = row_key(row)
        source = items[key]
        public = public_packet(source)
        for kind, candidate, comparator in release_comparisons(row["releases"]):
            for model in MODELS:
                hint_sha, comp_sha = digest(candidate), digest(comparator) if kind == "pair" else None
                identity = (c, eid, kind, hint_sha, comp_sha, model)
                if kind == "flags":
                    packet = {"sections": [*public, {"VISIBLE_HINT": candidate},
                                           {"EVALUATOR_REFERENCE": {"official_reference_answer": answers[key]}}]}
                    side, system = None, FLAG_SYSTEM
                else:
                    coin = digest([protocol["side_seed"], *identity])
                    side = "Left" if int(coin[:2], 16) % 2 == 0 else "Right"
                    left, right = (candidate, comparator) if side == "Left" else (comparator, candidate)
                    packet = {"sections": [*public, {"ANONYMOUS_HINTS": {"Left": left, "Right": right}}]}
                    system = PAIR
                ident = {"condition": c, "episode_id": eid, "kind": kind, "hint_sha256": hint_sha,
                         "comparator_sha256": comp_sha, "model": model, "candidate_side": side}
                job_id = digest([seal_sha, system, packet, ident])
                jobs[job_id] = (ident, system, packet)
    return jobs


def load_judgment(folder, job_id, ident):
    obj = read(folder / "judgments" / (job_id + ".json"))
    body = obj["record"]
    require(obj["job_id"] == job_id and digest(body) == obj["record_sha256"] and
            all(body.get(k) == v for k, v in ident.items()), "Invalid judgment checkpoint")
    validate(ident["kind"], body["result"])
    return body


def evaluate(run_dir, rows, items, transport, *, gemini_workers=3, gpt_workers=4):
    folder = Path(run_dir)
    seal_sha = seal_generation(folder, rows, items)
    if folder.resolve() == HERE / "full_v3":
        from .b1_seal import postseal_official
        answers, key_sha = postseal_official(folder, rows, items)
    else:
        answers, key_sha = oracle(items)
    jobs = make_jobs(rows, items, answers, seal_sha)
    plan = {"generation_sha256": seal_sha, "official_key_sha256": key_sha, "jobs": {k: v[0] for k, v in jobs.items()}}
    write(folder / "panel_plan.json", plan, immutable=True)

    def assess(job_id, ident, system, packet):
        path = folder / "judgments" / (job_id + ".json")
        if not path.exists():
            key = f"{ident['condition']}/{ident['episode_id']}/judge_{ident['kind']}_{job_id}"
            obj = transport.ask(key, ident["model"], system, packet,
                                validate=lambda response: validate(ident["kind"], response))
            body = {**ident, "result": obj}
            write(path, {"record_sha256": digest(body), "record": body, "job_id": job_id},
                  immutable=True, preserve_member_order=True)
        return load_judgment(folder, job_id, ident)

    failures = []
    with ExitStack() as stack:
        pools = {model: stack.enter_context(ThreadPoolExecutor(max_workers=n))
                 for model, n in zip(MODELS, (gemini_workers, gpt_workers))}
        futures = {pools[i["model"]].submit(assess, jid, i, system, packet): jid
                   for jid, (i, system, packet) in jobs.items()}
        for future in as_completed(futures):
            try:
                future.result()
            except Exception as exc:
                failures.append((futures[future], type(exc).__name__))
    if failures:
        raise RuntimeError(f"{len(failures)}/{len(jobs)} blinded jobs incomplete; first {failures[0]}")
    records = {jid: load_judgment(folder, jid, spec[0]) for jid, spec in sorted(jobs.items())}
    panel = {"plan_sha256": digest((folder / "panel_plan.json").read_bytes()), "records": records}
    write(folder / "panel.json", panel, immutable=True, preserve_member_order=True)
    return panel
