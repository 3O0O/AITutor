"""Unscored controls. No scored source is rendered until this suite succeeds."""
import gc
from protocol import (RUN, OPENER, chat, digest, ids, message, prefix, read, require,
                      save, templates, visible, wire)
from assessment import masked
from runtime import Agent, drop_cache, native, trim_cache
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
        return [plain, chat(clean, prompts, "teacher","B")] + [chat(clean, prompts, "teacher", arm, "Check the given condition.")
                          for arm in ("C","S","U","R")]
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


def check_release(receipt):
    require(0 <= receipt["parent_allocated_mib"] <= receipt["parent_reserved_mib"] <= 256
            and 13000 <= receipt["Q_baseline_mib"] <= 21000
            and receipt["Q_baseline_mib"] + receipt["parent_reserved_mib"] +
                receipt["Q_free_mib"] == receipt["total_mib"]
            and receipt["Q_free_mib"] >= 13000 + watch.SPARE,
            "parity TR still resident or missing student")


def probe_record(requests, replies):
    records = [None if r is None else {k:v for k,v in r.items() if k != "text"}
               for r in replies]
    wire_replies = [[] if r is None else [message("assistant", r["text"]), meta]
                    for r, meta in zip(replies, records)]
    return dict(request=digest(requests), response=digest(wire_replies), records=records)


def pre_score(q):
    import torch
    rows = read(RUN / "public/sanity.json")
    prompts = templates()
    require(len(rows) == 4 and not {r["idx"] for r in rows}.intersection(
        read(RUN / "summary/sources.json")["indices"]), "timing overlap")
    tr = Agent("TR")
    receipt = q.command("controls")
    receipt["indices"] = [r["idx"] for r in rows]
    receipt["greedy"]["TR"] = greedy.check("TR", tr.model, tr.tokenizer, watch.guard)
    require(sum(x["count"] for x in receipt["greedy"].values()) == 38, "control count")
    drop_cache()
    # Probe openings, where a stop is unambiguously premature. Historical prefixes
    # exercised above may already contain a complete learner solution.
    cases = [prefix(r["problem"], [message("student", OPENER + r["problem"])]) for r in rows]
    from guide_logic import fallback
    requests = [chat(p, prompts, "teacher", "R", fallback(p["problem"])) for p in cases]
    replies = tr.turns(requests, "teacher")
    from guide import copied
    require(all(r and visible(r["text"]) and r["output_tokens"]<4192 and
                not copied(r["text"],fallback(p["problem"])) for p,r in zip(cases,replies)), "TR sampling smoke")
    save(RUN / "sanity_replies.json", replies)
    # The parity tutor must be gone before allocating even the E CUDA context.
    del tr
    gc.collect()
    drop_cache()
    total = torch.cuda.mem_get_info(0)[1] / 2**20
    free = trim_cache(13000)
    reserved = torch.cuda.memory_reserved() / 2**20
    receipt.update(total_mib=total, Q_free_mib=free, parent_reserved_mib=reserved,
                   parent_allocated_mib=torch.cuda.memory_allocated() / 2**20,
                   Q_baseline_mib=total-free-reserved)
    check_release(receipt)
    child = Eduardo()
    child.ready()
    requests = [chat(p, prompts, "teacher") for p in cases[:2]]
    probe = child.turns(requests, "teacher")
    require(any(r and r["text"] for r in probe), "Eduardo teacher smoke")
    receipt.update(E_probe_sha256=digest(probe_record(requests,probe)), E_pid=child.worker.pid)
    receipt["student_E"] = q.command("parity")
    require(receipt["student_TR"] == receipt["student_E"], "different student token IDs")
    # Q and E both flush idle cache before every response. Measure after both
    # controls, with the same two resident models used for all E trajectories.
    drop_cache()
    receipt["QE_idle_mib"] = total - trim_cache()
    receipt["QE_alone_safe"] = receipt["QE_idle_mib"] >= watch.FLOOR + 256
    require(receipt["QE_alone_safe"] and receipt["QE_idle_mib"] < total - 40960,
            "unsafe idle Q+E residency or headroom")
    receipt.update(passed=True, override_warnings=0)
    save(RUN / "summary/parity.json", receipt)
    return receipt, child
