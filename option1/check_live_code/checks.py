"""Unscored controls. No scored source is rendered until this suite succeeds."""
from collections import Counter
import gc
from protocol import (RUN, OPENER, STOP, chat, digest, ids, message, prefix, read, require,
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
        return [plain] + [chat(clean, prompts, "teacher", arm, "Check the given condition.")
                          for arm in ("C", "P")]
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


def pair_flags(rows, notes, replies):
    from guide import copied
    require(set(replies) == {"C", "P"} and all(len(v) == 4 for v in replies.values()), "sanity count")
    out = []
    for row, a, b in zip(rows, replies["C"], replies["P"]):
        ok = all(r and STOP not in r["text"] and fluent(r["text"]) and r["output_tokens"] < 4192
                 and not copied(r["text"], notes[row["idx"]]) for r in (a, b))
        out.append(bool(ok and a["text"].casefold().split() != b["text"].casefold().split()))
    return out


def pre_score(q, notes):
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
    replies = {a: tr.turns([chat(p, prompts, "teacher", a, notes[r["idx"]])
                           for p,r in zip(cases,rows)], "teacher") for a in ("C","P")}
    save(RUN / "sanity_replies.json", replies)
    flags = pair_flags(rows, notes, replies)
    receipt["distinct_fluent_pairs"] = flags
    require(all(flags), "premature, copied, identical or degenerate guided opening")
    drop_cache()
    trim_cache(13000)
    child = Eduardo()
    child.ready()
    receipt["overlap_free_mib"] = trim_cache(13000)
    require(q.command("overlap") == receipt["student_TR"], "overlap student drift")
    tr.model.to("cpu")
    gc.collect()
    drop_cache()
    probe = child.turns([chat(p, prompts, "teacher") for p in cases[:2]], "teacher")
    require(any(r and r["text"] for r in probe), "Eduardo teacher smoke")
    drop_cache()
    free, total = torch.cuda.mem_get_info()
    receipt["QE_idle_mib"] = (total-free)/2**20
    require(receipt["QE_idle_mib"] >= watch.FLOOR, "unproven handoff floor")
    receipt["student_E"] = q.command("parity")
    require(receipt["student_TR"] == receipt["student_E"], "different student token IDs")
    child.close()
    trim_cache(17408)
    tr.model.to("cuda:0")
    trim_cache()
    receipt.update(passed=True, override_warnings=0, sanity_guides_passed=True)
    save(RUN / "summary/parity.json", receipt)
    return tr
