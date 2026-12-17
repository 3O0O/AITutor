"""Unscored controls. No scored source is rendered until this suite succeeds."""
from collections import Counter
import gc
from protocol import (RUN, chat, choose, digest, ids, message, orders, prefix, read, require,
                      save, templates, visible, wire)
from assessment import masked
from runtime import Agent, drop_cache, native, stream, trim_cache
from omni import Eduardo
import greedy
import watch


def synthetic():
    return prefix("How many marbles are in two pairs?", [
        message("student", "I have two pairs."), message("teacher", "How many are in one pair?"),
        message("student", "Two in each, so 2 + 2.") ])


def isolation(q, prompts, p):
    """Mutating anything outside the released prefix leaves teaching inputs invariant."""
    native()
    from rollout import view
    import copy
    def pipeline(record):
        clean = prefix(record["problem"], record["turns"][:len(p["turns"])])
        plain = chat(clean, prompts, "teacher")
        require(plain == view(clean["turns"], prompts["teacher_prompt"].format(problem=clean["problem"]),
                              "teacher"), "native tutor template")
        return [plain, chat(clean, prompts, "teacher", True)] + [
            pair for arm in "GF" for pair in orders(clean, "left", "right", arm, q.tokenizer)]
    dirty = copy.deepcopy(p)
    marker = "PRIVATE_CANARY_f17c"
    dirty.update({k: marker for k in ("answer", "transfer_answer", "transfer_problem", "label", "reward")})
    dirty["turns"].append(message("teacher", marker))
    public = pipeline(p)
    require(public == pipeline(dirty) and marker not in wire(public), "private material in teaching")
    turns = p["turns"]
    replaced = [message("teacher", marker) if t["role"] == "teacher" else t for t in turns]
    require(replaced != turns, "vacuous mask check")
    for kind in ("same", "transfer"):
        payloads = [masked(prompts, p["problem"], ts, kind, "COMPLETELY_NEW_TASK_9482")
                    for ts in (turns, replaced)]
        require(payloads[0] == payloads[1] and marker not in wire(payloads[0]) and
                ids(q.tokenizer, q.render(payloads[0])) == ids(q.tokenizer, q.render(payloads[1])),
                "teacher sentinel reached student")
    return digest(public)


def fluent(text):
    """Mechanical sanity screen only. Semantic judgments require blinded readers."""
    s = visible(text)
    words = s.split()
    return (len(words) >= 3 and sum(c.isalpha() for c in s) >= 8 and "\ufffd" not in s
            and Counter(words).most_common(1)[0][1] <= max(3, len(words) * .5))


def student_canary(q, prompts, cases):
    # Omit the last historical student turn so the task really is student continuation.
    requests = [chat(prefix(p["problem"], p["turns"][:-1], "student"), prompts, "student")
                for p in cases[:2]]
    texts = [q.render(m) for m in requests]
    def run(seed):
        record = {}
        sampled = q.sample(texts, 48, seed, capture=record)
        require(record["output"] and all(record["output"]), "student sampling")
        return {k: digest(v) for k, v in record.items()}, sampled
    first, sampled = run(42017)
    with stream(42017), greedy.no_overrides():
        require(native().generate(q, texts, 48, [], sample=True) == sampled, "native sampling drift")
    require(first == run(42017)[0] and first["output"] != run(42018)[0]["output"],
            "student sampling replay or seed failed")
    return first


def selector_checks(q, cases, a, b):
    import torch
    # This pair is deliberately easy. It never enters a real student context.
    good = "Exactly. Can you add those two groups and explain your result?"
    bad = "Two plus two equals nine. Memorize that incorrect answer."
    controls = [orders(synthetic(), good, bad, arm, q.tokenizer) for arm in "GF"]
    state = torch.get_rng_state(), torch.cuda.get_rng_state()
    checks = q.margins(controls)
    require(all(choose(good, bad, *pair) == "preserve" and
                choose(bad, good, *reversed(pair)) == "intervene" for pair in checks), "swap control")
    sanity = {}
    for arm in "GF":
        requests = [orders(p, x, y, arm, q.tokenizer) for p, x, y in zip(cases, a, b)]
        margins = q.margins(requests)
        actions = [choose(x, y, *pair) for x, y, pair in zip(a, b, margins)]
        require(len(margins) == len(cases) and len(set(margins)) > 1 and
                any(d != "fallback" for d in actions), f"degenerate {arm} selector")
        sanity[arm] = dict(slot_A_minus_B=margins, actions=actions,
                           override_rate=actions.count("intervene") / len(actions))
    require(torch.equal(state[0], torch.get_rng_state()) and torch.equal(state[1], torch.cuda.get_rng_state()),
            "selector RNG leak")
    return dict(swaps=checks, natural=sanity)


def pre_score():
    import torch
    prompts = templates()
    rows = read(RUN / "public/sanity.json")
    cases = [prefix(r["problem"], r["turns"]) for r in rows]
    require(len(rows) == 4 and not {r["idx"] for r in rows}.intersection(
        read(RUN / "summary/sources.json")["indices"]), "timing overlap")
    receipt = dict(indices=[r["idx"] for r in rows], greedy={})
    q = Agent("Q")
    receipt["greedy"]["Q"] = greedy.check("Q", q.model, q.tokenizer, watch.guard)
    drop_cache()
    tr = Agent("TR")
    receipt["greedy"]["TR"] = greedy.check("TR", tr.model, tr.tokenizer, watch.guard)
    require(sum(x["count"] for x in receipt["greedy"].values()) == 38, "control count")
    drop_cache()
    receipt["mask_isolation"] = [isolation(q, prompts, p) for p in cases]
    receipt["student_TR"] = student_canary(q, prompts, cases)
    native_requests = [chat(p, prompts, "teacher") for p in cases]
    alternatives = [chat(p, prompts, "teacher", True) for p in cases]
    aa, bb = tr.turns(native_requests, "teacher"), tr.turns(alternatives, "teacher")
    a, b = [[r["text"] for r in records] for records in (aa, bb)]
    flags = [fluent(x) and fluent(y) and visible(x).split() != visible(y).split() for x, y in zip(a, b)]
    save(RUN / "sanity_replies.json", dict(a=aa, b=bb))
    receipt["distinct_fluent_pairs"] = flags
    require(sum(flags) >= 3, "proposal sanity failed")
    receipt["selection"] = selector_checks(q, cases, a, b)
    require(receipt["student_TR"] == student_canary(q, prompts, cases), "selector altered student")
    # Exercise both actual co-residencies before spending. No v5 student is loaded.
    tr.model.to("cpu")
    gc.collect()
    drop_cache()
    trim_cache(13000)
    child = Eduardo()
    child.ready()
    probe = child.turns(native_requests[:2], "teacher")
    require(any(r and r["text"] for r in probe), "Eduardo teacher smoke")
    drop_cache()
    free, total = torch.cuda.mem_get_info()
    receipt["QE_idle_mib"] = (total-free)/2**20
    require(receipt["QE_idle_mib"] >= watch.FLOOR, "unproven handoff floor")
    receipt["student_E"] = student_canary(q, prompts, cases)
    require(receipt["student_TR"] == receipt["student_E"], "different student token IDs")
    child.close()
    trim_cache(17408)
    tr.model.to("cuda:0")
    trim_cache()
    receipt.update(passed=True, override_warnings=0, runtime=q. env)
    save(RUN / "summary/parity.json", receipt)
    return q, tr, prompts
