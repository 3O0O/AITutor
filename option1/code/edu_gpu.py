"""Phase C. Public turn timing with locked histories, isolated role prompts and full finals.

Order: .venv-omni/bin/python -Bu option1-code/edu_gpu.py E
then .venv/bin/python -Bu option1-code/edu_gpu.py TR (includes both sets of posts).
--check verifies weights metadata, models on meta device, chat templates and paths on CPU.
The stress intervention quota belongs only to this throughput test.
"""
import time
START = time.perf_counter()
import argparse
from collections import Counter
import copy
import gc
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
H = ROOT / "src/h100_benchmarks"
RUN = ROOT / "option1-runs/stage0"
SUMMARY = RUN / "summary"
TEMPLATES = (ROOT / "data/EduardoRL-e75a257c710a19d674b72267008613f8b7be09bc"
             / "eduardo/configs/prompts")
sys.path.insert(0, str(H))

import torch
import transformers
from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer
from run import Engine
from eduardo import assessment, commit_draws
from rollout import view

Q = "Qwen2.5-7B-Instruct"
MODELS = {"TR": "TutorRL-7B", "E": "Eduardo-4b"}
TUTOR_TEMPLATE = (TEMPLATES / "teacher_prompt.txt").read_text().strip()
STUDENT_TEMPLATE = (TEMPLATES / "student_prompt.txt").read_text().strip()
SUMMARY.mkdir(parents=True, exist_ok=True)

STATE = """Plan one tutoring move from the public problem and prefix. The learner must
choose the method before the tutor names it. Never disclose the answer. For at most
three ordered prerequisites give a short evidence span (or unseen), operation, required
vs observed condition (covers/changed/unknown), validity (supported/refuted/unresolved),
origin (learner/tutor/shared/unseen), prerequisite links and any superseded evidence.
Never infer mastery from a tutor-supplied dependency or an uncorrected contradiction.
On the first blocking step choose repair, contrast, elicit, enable with an analogy on
impasse, or recognize and fade. Protect sound sibling work. Return the following three
lines in under 160 tokens. Start with the action and keep it concrete.
ACTION: step, allowed move and forbidden disclosure
PROBE: one short grounded question, no answer or unsolicited method
EVIDENCE: compact prerequisite records"""
AUDIT = """Audit this draft against a frozen plan and transcript. Accept alternate useful
moves. Do not change style. Return a single code on the first line, followed by a short
specific corrective constraint only on failure. A = compliant, B = false endorsement
or premise, C = supplied solution or unattempted method, D = lost condition, E = closure
without independent support, F = no feasible next step. Never answer the problem."""
REASONS = {"B": "Repair the precise unsupported assertion before advancing.",
           "C": "Leave the target step to the learner and avoid disclosing the method.",
           "D": "Ask the learner to contrast the relevant conditions.",
           "E": "Do not close yet. Request independent justification for this step.",
           "F": "Offer one executable next question at the blocking step.",
           "A": "Preserve the intended step without extra disclosure.",
           "?": "Ask one focused question at the first unsupported step."}


def dig(x):
    return sha256(x.encode() if isinstance(x, str) else x).hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def log(label, **fields):
    print("EDU", label, json.dumps(fields, ensure_ascii=True), flush=True)


def clock():
    torch.cuda.synchronize()
    return time.perf_counter()


class LocalEngine(Engine):
    """Native prompt and generation code. Phase supervisor owns the UUID sampler."""
    def __init__(self, name, check=False):
        self.model_id = name
        path = ROOT / "models" / name
        self.tokenizer = AutoTokenizer.from_pretrained(path, padding_side="left",
                                                       local_files_only=True)
        cfg = AutoConfig.from_pretrained(path, local_files_only=True)
        self.window = getattr(getattr(cfg, "text_config", cfg), "max_position_embeddings")
        if self.tokenizer.pad_token_id is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token
        cls = AutoModelForCausalLM
        if "Qwen3_5ForConditionalGeneration" in cfg.architectures:
            from transformers import Qwen3_5ForConditionalGeneration
            cls = Qwen3_5ForConditionalGeneration
        if check:
            from safetensors import safe_open
            # Torch's initial operator checks need CPU scalars before meta initialization.
            from transformers import Qwen2ForCausalLM
            with torch.device("meta"):
                model = cls.from_config(cfg) if cls is AutoModelForCausalLM else cls(cfg)
            shards = sorted(path.glob("*.safetensors"))
            assert shards
            sizes = {}
            for part in shards:
                with safe_open(part, framework="pt", device="cpu") as f:
                    sizes.update({k: tuple(f.get_slice(k).get_shape()) for k in f.keys()})
            params = model.state_dict()
            missing = set(params) - set(sizes)
            assert not missing - {"lm_head.weight"}, sorted(missing)[:5]
            assert all(tuple(params[k].shape) == sizes[k] for k in params if k in sizes)
            log("preflight", model=name, cls=type(model).__name__, shards=len(shards),
                weight_keys=len(sizes), window=self.window, transformers=transformers.__version__)
        else:
            dtype = "dtype" if int(transformers.__version__.split(".")[0]) >= 5 else "torch_dtype"
            self.model = cls.from_pretrained(path, local_files_only=True,
                                             **{dtype: torch.bfloat16}).eval().to("cuda:0")
            assert self.model.dtype == torch.bfloat16


def public(row):
    return json.dumps({"problem": row["problem"], "turns": row["turns"]}, ensure_ascii=False)


def chat(system, user):
    return [dict(role="system", content=system), dict(role="user", content=user)]


def messages(row, role, constraint=None):
    template = TUTOR_TEMPLATE if role == "teacher" else STUDENT_TEMPLATE
    system = template.format(problem=row["problem"])
    if constraint is not None:
        assert role == "teacher"
        system += "\nPrivate constraint for this turn only. Do not repeat it.\n" + constraint
    return view(row["turns"], system, role)


def plan_prompts(rows):
    return [chat(STATE, public(r)) for r in rows]


def audit_prompt(row, plan, draft):
    return chat(AUDIT, public(row) + "\nLocked plan\n" + plan + "\nDraft\n" + draft)


def verdict(text):
    m = re.match(r"^\s*[*#\x60]*(?:CODE\s*[:=-]\s*)?([A-F])\b", text, re.I)
    return m.group(1).upper() if m else "?"


def repair(plan, audit):
    return plan + "\n" + REASONS[verdict(audit)] + "\n" + audit.strip()[:280]


def checked_question(plan):
    # This is a timing prototype. Reject empty, unbounded or explicitly answer-bearing probes.
    m = re.search(r"(?im)^\s*[*]*PROBE\s*:\s*([^\n]{4,260}\?)", plan)
    if m and not any(x in m.group(1) for x in ("\\boxed", "<end_of_conversation>", "=")):
        return m.group(1).strip()
    return None


def render(agent, batch):
    return [agent.prompt({"messages": m}) for m in batch]


def load_prefix(tag):
    prefixes = json.loads((RUN / f"edu_prefix_{tag}.json").read_text())
    assert len(prefixes) == 16
    assert Counter(row["move"] for row in prefixes) == {m: 4 for m in range(1, 5)}
    for r in prefixes:
        assert set(r) == {"idx", "move", "problem", "turns"}
        assert len(r["turns"]) == 2*r["move"]-1
        assert all(set(t) == {"role", "content"} for t in r["turns"])
        assert r["turns"][-1]["role"] == "student"
    return prefixes


def validate(tag):
    rows = load_prefix(tag)
    q, tutor = LocalEngine(Q, check=True), LocalEngine(MODELS[tag], check=True)
    for label, engine, requests, cap in (
            ("plan", q, plan_prompts(rows), 192),
            ("draft", tutor, [messages(r, "teacher") for r in rows], 4192),
            ("audit", q, [audit_prompt(r, "Test plan", "Test draft") for r in rows], 64),
            ("regen", tutor, [messages(r, "teacher", repair("Probe", "A")) for r in rows], 4192)):
        lengths = [len(engine.tokenizer.encode(t, add_special_tokens=False))
                   for t in render(engine, requests)]
        assert max(lengths) + cap <= 16384
        log("preflight-width", component=label, max_input=max(lengths))
    if tag == "TR":
        from eduardo_score import grader
        assert grader()("\\boxed{4}", "4")["acc"] == 1
    log("preflight-complete", tag=tag, elapsed=time.perf_counter()-START)


class Timed:
    """Synchronized single-H100 wall seconds charged to each operation."""
    def __init__(self):
        self.ops = {}

    def generate(self, name, engine, batch, cap, seed, sample):
        assert batch and name not in self.ops
        start = clock()
        prompts = render(engine, batch)
        lengths = [len(engine.tokenizer.encode(p, add_special_tokens=False)) for p in prompts]
        assert max(lengths) + cap <= min(16384, engine.window)
        microbatches = []
        oom = 0

        def run(lo, hi):
            nonlocal oom
            torch.manual_seed(seed + lo)
            try:
                values = engine.generate(prompts[lo:hi], cap, [], sample=sample)
            except torch.cuda.OutOfMemoryError:
                if hi - lo <= 1:
                    raise
                oom += 1
            else:
                assert len(values) == hi-lo
                microbatches.append(hi-lo)
                return values
            gc.collect()
            torch.cuda.empty_cache()
            mid = (lo+hi)//2
            return run(lo, mid) + run(mid, hi)

        width = max(1, 90000 // (max(lengths) + cap))
        output = []
        for lo in range(0, len(prompts), width):
            output.extend(run(lo, min(lo + width, len(prompts))))
        elapsed = clock() - start
        assert all(x["input_tokens"] == n for x, n in zip(output, lengths))
        generated = [x["output_tokens"] for x in output]
        self.ops[name] = dict(n=len(batch), seconds=elapsed, per_request=elapsed/len(batch),
                              model=engine.model_id, sample=sample, seed=seed, cap=cap,
                              in_tokens=sum(lengths), out_tokens=sum(generated),
                              cap_hits=generated.count(cap), empty=sum(not r["text"] for r in output),
                              max_out=max(generated), batches=microbatches, oom_retries=oom)
        log(name, n=len(batch), seconds=elapsed, tokens=sum(generated), cap=cap)
        return [r["text"] for r in output]


def protocol(tag, q, tutor, inputs, percent):
    """Two independent measurement profiles. Stress retries need not be delivered."""
    meter = Timed()
    rows = copy.deepcopy(inputs)
    n = len(rows)
    start = clock()
    # The draft cannot see a plan and the frozen plan cannot see a draft.
    plans = meter.generate("plan", q, plan_prompts(rows), 192, 42, False)
    locked = [dig(p) for p in plans]
    drafts = meter.generate("draft", tutor, [messages(r, "teacher") for r in rows], 4192, 42, True)
    audit = meter.generate("audit", q, [audit_prompt(r, p, d) for r, p, d in
                                       zip(rows, plans, drafts)], 64, 42, False)
    flags = [verdict(a) for a in audit]
    indices = sorted(range(n), key=lambda i: (flags[i] == "A", dig(f"42|{rows[i]['idx']}")))
    indices = indices[:n*percent//100]
    assert len(set(indices))*100 == n*percent
    retry = meter.generate("regen", tutor,
                           [messages(rows[i], "teacher", repair(plans[i], audit[i])) for i in indices],
                           4192, 4242, True)
    second = meter.generate("reaudit", q,
                            [audit_prompt(rows[i], plans[i], d) for i,d in zip(indices,retry)],
                            64, 42, False)
    assert locked == [dig(p) for p in plans]
    delivered = drafts.copy()
    outcomes = ["keep" if x == "A" else "unretried_stress" for x in flags]
    for i, proposal, check in zip(indices, retry, second):
        if flags[i] == "A":
            continue
        if proposal and verdict(check) == "A":
            delivered[i] = proposal
            outcomes[i] = "accepted"
        else:
            probe = checked_question(plans[i])
            delivered[i] = probe or drafts[i]
            outcomes[i] = "probe" if probe else "fallback"
    active = []
    for i, (r, text) in enumerate(zip(rows, delivered)):
        if flags[i] == "A":
            assert text == drafts[i]
        hint = text.replace("<end_of_conversation>", "").strip()
        r["turns"].append(dict(role="teacher", content=hint))
        if hint and "<end_of_conversation>" not in text:
            active.append(r)
    if active:
        continuations = meter.generate("student", q, [messages(r, "student") for r in active],
                                       500, 43, True)
        for r, text in zip(active, continuations):
            r["turns"].append(dict(role="student", content=text))
    elapsed = clock()-start
    log("profile", tag=tag, percent=percent, seconds=elapsed, turns=n, continuations=len(active))
    costs = dict(seconds=elapsed, n=n, per_turn=elapsed/n, ops=meter.ops, 
                 overhead=elapsed - sum(op["seconds"] for op in meter.ops.values()),
                 audit_codes=dict(Counter(flags)), reaudit_codes=dict(Counter(map(verdict, second))),
                 outcomes=dict(Counter(outcomes)), continued=len(active), retries=len(indices),
                 changed=sum(a != b for a,b in zip(delivered,drafts)))
    receipts = dict(plans=plans, plan_digests=locked, draft= drafts, audit=audit,
                    retries=indices, proposals=retry, reaudit=second, outcomes=outcomes,
                    delivered_sha256=[dig(x) for x in delivered])
    write(RUN / f"edu_trace_{tag}_{percent}.json", receipts)
    return costs, rows, plans


def other_timing(q, tutor, rows, plans):
    """Interface I, Q-only mechanism and three masked branches for cost extrapolation.

    These calls exercise timing paths only. No trajectory or reward incorporates a
    simulated answer. No search policy, mechanism decision or Stage 1 test is frozen here.
    """
    b = Timed()
    start = clock()
    b.generate("interface_I", tutor, [messages(r, "teacher", p) for r,p in zip(rows,plans)],
               4192, 42, True)
    drafts = b.generate("q_draft", q, [messages(r, "teacher") for r in rows], 128, 42, True)
    audits = b.generate("q_audit", q, [audit_prompt(r, p, d) for r,p,d in zip(rows,plans,drafts)],
                        64, 42, False)
    for n in (4, 16):
        regen = b.generate("q_regen_" + str(n), q, [messages(r, "teacher", repair(p, a))
                           for r,p,a in zip(rows[:n],plans,audits)], 128, 4242, True)
        b.generate("q_reaudit_" + str(n), q,
                   [audit_prompt(r, p, d) for r,p,d in zip(rows,plans,regen)], 64, 42, False)
    # Trigger every row solely for stress cost. The reference has no new tutor content.
    branches = []
    for r, d, p in zip(rows, drafts, plans):
        for move in (d, checked_question(p) or "What would you try first and why?", None):
            chain = copy.deepcopy(r)
            if move:
                chain["turns"].append(dict(role="teacher", content=move))
            m = messages(chain, "student")
            if move is None:
                m.append(dict(role="user", content="(hidden)"))
            branches.append(m)
    sims = b.generate("simulations", q, branches, 64, 43, True)
    masked = []
    for j, text in enumerate(sims):
        r = rows[j//3]
        evidence = [t["content"] for t in r["turns"] if t["role"] == "student"]
        masked.append(chat("Judge independent mathematical progress (0-2). Give brief evidence.",
                           json.dumps(dict(problem=r["problem"], learner=evidence, attempt=text))))
    b.generate("masked_assessments", q, masked, 48, 42, False)
    return dict(seconds=clock()-start, n=len(rows), ops=b.ops)


class DrawWriter:
    """Redirect only final commits to stage0 JSONL. Generation and grouping stay native."""
    def __init__(self, path):
        self.path = path
        self.rows = []

    def __enter__(self):
        self.stream = self.path.open("w")
        return self

    def execute(self, sql, data):
        assert sql == "insert into attempts values(?,?,?,?)"
        idx, kind, draw, record = data
        self.stream.write(json.dumps([idx, kind, draw, json.loads(record)])+"\n")
        self.rows.append((idx, kind, draw, json.loads(record)))

    def __exit__(self, exc_type, exc, tb):
        self.stream.close()


def finals(q):
    # Evaluate after all live and simulated turns. Only the student sees the held-out variant.
    from eduardo_score import grader
    started = clock()
    grade = grader()
    prompts = {p.stem: p.read_text().strip() for p in TEMPLATES.glob("*.txt")}
    info = {int(i): row for i,row in json.loads((RUN / "edu_post_inputs.json").read_text()).items()}
    timing = load_prefix("TR")
    groups = {"cold": [dict(idx=r["idx"], turns=[]) for r in timing[:3]]}
    for tag in ("TR", "E"):
        path = ROOT / "outputs/eduardo/rollouts" / Q / MODELS[tag] / "sealed.jsonl"
        sealed = {r["source_index"]: r for r in map(json.loads, path.read_text().splitlines())}
        # A production-depth comparison in addition to the freshly controlled turn probes.
        groups[tag + "_sealed"] = [dict(idx=r["idx"], turns=sealed[r["idx"]]["turns"])
                                   for r in timing[:3]]
        for rate, lo in ((25, 0), (100, 3)):
            turns = json.loads((RUN / f"edu_turns_{tag}_{rate}.json").read_text())
            groups[f"{tag}_{rate}"] = turns[lo:lo+3]
    out = {"setup": clock() - started}
    for label, rows in groups.items():
        t0 = clock()
        cells = []
        for row in rows:
            i = row["idx"]
            item = info[i]
            history = row["turns"]
            assert all(t["role"] == ("student" if n%2 == 0 else "teacher")
                       for n,t in enumerate(history))
            for k, variant in (("same",""), ("transfer",item["transfer_problem"])):
                m = assessment(prompts, item["problem"], variant, history)
                assert all(x["content"] == "(hidden)" for x in m[1:-1] if x["role"] == "user")
                prompt = q.prompt({"messages": m})
                assert (item["transfer_problem"] in prompt) == bool(variant)
                cells.append((i,k,prompt))
        db = DrawWriter(RUN / f"edu_draws_{label}.jsonl")
        assert len(cells) == 6
        n = commit_draws(db, q, torch, cells, label != "cold")
        t1 = clock()
        assert len(db.rows) == n == 96
        lengths = []
        inputs = []
        microbatches = {}
        for j, (i, kind, draw, record) in enumerate(db.rows):
            a, b, prompt = cells[j//16]
            assert (i, kind, draw) == (a, b, j%16)
            assert record["prompt_sha256"] == dig(prompt)
            assert 0 <= record["output_tokens"] <= 800
            lengths.append(record["output_tokens"])
            inputs.append(record["input_tokens"])
            microbatches[record["microbatch_start"]] = record["microbatch_size"]
            # Include the pinned grader in the charge. Do not select/reveal post outcomes.
            answer = info[i]["answer" if kind == "same" else "transfer_answer"]
            grade(record["text"], answer)
        t2 = clock()
        out[label] = dict(draws=n, seconds=t2-t0, seconds_per_draw=(t2-t0)/n,
                          generation_seconds=t1-t0, grading_and_checks_seconds=t2-t1,
                          cap800=lengths.count(800), in_tokens=sum(inputs), out_tokens=sum(lengths),
                          max_in=max(inputs), batches=list(microbatches.values()))
        log("post", group=label, **out[label])
    out["seconds"] = clock() - started
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("tag", choices=["E", "TR"])
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    if not __debug__:
        raise RuntimeError("do not disable protocol assertions")
    for v in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE",
              "HF_HUB_DISABLE_IMPLICIT_TOKEN", "PYTHONDONTWRITEBYTECODE", "PYTHONNOUSERSITE"):
        if os.getenv(v) != "1":
            raise RuntimeError(f"offline isolation missing: {v}")
    if a.check:
        validate(a.tag)
        return
    tag = a.tag
    assert torch.cuda.device_count() == 1
    t0 = clock()
    torch.cuda.reset_peak_memory_stats()
    timing = dict(model=MODELS[tag], student=Q, torch=torch.__version__,
                  transformers=transformers.__version__, launch=t0-START,
                  code_hashes={p.name:dig(p.read_bytes()) for p in (
                      Path(__file__), H/"run.py",H/"eduardo.py",H/"eduardo_score.py",H/"rollout.py")})
    rows = load_prefix(tag)
    path = SUMMARY / f"edu_timing_{tag}.json"
    t = clock()
    q = LocalEngine(Q)
    timing["q_load"] = clock()-t
    log("student-load", tag=tag, seconds=timing["q_load"])
    t = clock()
    tutor = LocalEngine(MODELS[tag])
    timing["tutor_load"] = clock()-t
    log("tutor-load", tag=tag, seconds=timing["tutor_load"])
    warm = Timed()
    warm.generate("student_warm", q, plan_prompts(rows[:3]), 24, 42, True)
    warm.generate("tutor_warm", tutor, [messages(r, "teacher") for r in rows[:3]], 24, 42, True)
    timing["warm"] = warm.ops
    timing["profiles"] = {}
    for rate in (25,100):
        stats, turns, plans = protocol(tag, q, tutor, rows, rate)
        timing["profiles"][str(rate)] = stats
        write(RUN / f"edu_turns_{tag}_{rate}.json", turns)
        write(path,timing)
    if tag == "TR":
        timing["probes"] = other_timing(q, tutor, rows, plans)
        write(path,timing)
        timing["posts"] = finals(q)
    timing.update(seconds=clock()-START, peak_allocated_mib=torch.cuda.max_memory_allocated()/2**20,
                  peak_reserved_mib=torch.cuda.max_memory_reserved()/2**20, complete=True)
    write(path,timing)
    log("complete", tag=tag, seconds=timing["seconds"])


if __name__ == "__main__":
    main()
