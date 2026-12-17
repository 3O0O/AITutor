"""Token-level reconstruction of every fixed opening. Dynamic histories are rechecked at use."""
import json
import subprocess
from protocol import (HERE, RUN, ROOT, OPENER, GUIDANCE, COACH, chat, digest, ids, message,
                      prefix, read, require, templates, wire)
from guide_logic import fallback, request, DIRECTIONS, safe
import runtime
import guide_worker
import guide

DEST = RUN/"summary/openings.json"
OPENINGS_SHA = "348f37f197ba29e33bf7b2e6968e8b434c064d55be9ae069f6c6d0c1228d9193"


def openings(agent):
    tag = agent.tag
    tok = agent.tokenizer
    sources = read(RUN/"summary/sources.json")
    problems = {r["idx"]:r["problem"] for r in read(RUN/"public/panel.json")}
    prompts = templates()
    indices = sources["e_indices" if tag=="E" else "indices"]
    lengths, token_hashes, routed = [], [], []
    for i in indices:
        stem = problems[i]
        require("<|" not in stem and "</think>" not in stem, "reserved chat marker")
        p = prefix(stem,[message("student",OPENER+stem)])
        samples = {}
        for arm in ("NBR" if tag=="E" else "NBURCS"):
            # Replay 115647 surrogate widths. Actual cached C requests are validated separately.
            note = {"N":None,"B":None,"U":fallback(""),"R":fallback(stem)}.get(arm," test"*96)
            m = chat(p,prompts,"teacher",arm,note)
            base = prompts["teacher_prompt"].format(problem=stem)
            require(m[0]["content"] == base + ("" if arm=="N" else "\n\n" + (
                    GUIDANCE+note+"\n" if note else "") + COACH) and
                    m[1:] == [message("user",OPENER+stem)], "opening hygiene")
            if arm in "RU":
                require(safe(note) and 0<len(ids(tok,note))<=96,"invalid fixed guide")
            rendered = agent.render(m)
            v = ids(tok,rendered)
            require(len(v)+4192<=16384 and
                    v==tok.apply_chat_template(m,tokenize=True,return_dict=False,add_generation_prompt=True,enable_thinking=False),
                    "opening token drift")
            samples[arm] = v
        lengths.append({k:len(v) for k,v in samples.items()})
        token_hashes.append(digest(samples))
        routed.append(len(ids(tok,fallback(stem))))
    return dict(rows=len(indices), token_sha256=digest(token_hashes), max_input=max(max(v.values()) for v in lengths),
                lengths=lengths, R_note_tokens=routed, C_S="96 token surrogate, recheck actual at runtime")


def cached_c(tr):
    """Check the actual 120 C notes, including the TR chat template and token IDs."""
    notes = guide.read_guides()
    tok = tr.tokenizer
    prompts = templates()
    cache = read(guide.CACHE)
    lengths, note_lengths = [], []
    for row in guide.public():
        i, stem = row["idx"], row["problem"]
        note = notes[i]
        n = len(ids(tok, note))
        require(0 < n == cache[str(i)]["tokens"] <= 96 and safe(note), "C token count")
        p = prefix(stem, [message("student",OPENER+stem)])
        m = chat(p,prompts,"teacher","C",note)
        expected = prompts["teacher_prompt"].format(problem=stem) + "\n\n" + GUIDANCE + note + "\n" + COACH
        require(m == [message("system", expected), message("user",OPENER+stem)], "C wrapper")
        actual = ids(tok,tr.render(m))
        require(len(actual)+4192 <= 16384 and
                actual == tok.apply_chat_template(m,tokenize=True,return_dict=False,
                    add_generation_prompt=True, enable_thinking=False), "C token drift")
        lengths.append(len(actual))
        note_lengths.append(n)
    return dict(n=len(lengths), max_input=max(lengths), max_note_tokens=max(note_lengths))


def upstream(tok, render, count):
    lengths, hashes = [], []
    for row in guide.public()[:count]:
        for role in DIRECTIONS:
            text = render(tok,*request(role,row["problem"]))
            x = ids(tok,text)
            require(len(x)+1024<=32768, "solve width")
            hashes.append(digest(x))
            lengths.append(len(x))
    return dict(n=len(lengths), max_tokens=max(lengths), token_sha256=digest(hashes))


def omni():
    import greedy
    with greedy.no_overrides():
        e = runtime.Agent("E",check=True)
    require(runtime.check_e_guard_cpu() and runtime.check_e_sampling_cpu(), "E allocator guard")
    return dict(env=e. env, E=openings(e))


def build():
    other = json.loads(subprocess.check_output([str(ROOT/".venv-omni/bin/python"),"-B",__file__,"omni"]))
    require(other["env"]["transformers"]=="5.20.2" and other["env"]["weights"]==724,"omni metadata")
    tr = runtime.Agent("TR", check=True)
    q = runtime.tokenizer("Q")
    original = DEST.read_bytes()
    require(digest(original) == OPENINGS_SHA, "115647 opening manifest drift")
    # C model inputs were already evaluated in 115647. Only their sealed fingerprint is carried over.
    historical = json.loads(original)["C"]
    require(cached_c(tr)["n"] == 120, "C coverage")
    return dict(**other,TR=openings(tr), S=upstream(q,guide_worker.render_s,60), C=historical)


if __name__=="__main__":
    import sys
    if sys.argv[1:] == ["omni"]:
        print(wire(omni()))
    else:
        import prepare
        prepare.safe()
        result=build()
        require(result==read(DEST), "opening replay failed")
        print({k:result[k].get("max_input",result[k].get("max_tokens")) for k in ("E","TR","S","C")})
