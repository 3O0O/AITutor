"""Token-level reconstruction of every fixed opening. Dynamic histories are rechecked at use."""
import json
import subprocess
from protocol import (HERE, RUN, ROOT, OPENER, GUIDANCE, COACH, chat, digest, ids, message,
                      prefix, read, require, save, templates, wire)
from guide_logic import fallback, request, DIRECTIONS, safe
import runtime
import guide_worker

DEST = RUN/"summary/openings.json"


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
            # C/S are runtime-only. Check their exact wrapper and a full 96-token surrogate.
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


def upstream(tok, render, count):
    import guide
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
    tok,_ = guide_worker.setup()
    return dict(env=e. env, E=openings(e), C=upstream(tok,guide_worker.render,120))


def build():
    other = json.loads(subprocess.check_output([str(ROOT/".venv-omni/bin/python"),"-B",__file__,"omni"]))
    require(other["env"]["transformers"]=="5.20.2" and other["env"]["weights"]==724,"omni metadata")
    tr = runtime.Agent("TR", check=True)
    q = runtime.tokenizer("Q")
    return dict(**other,TR=openings(tr), S=upstream(q,guide_worker.render_s,60))


if __name__=="__main__":
    import sys
    if sys.argv[1:] == ["omni"]:
        print(wire(omni()))
    else:
        import prepare
        prepare.safe()
        result=build()
        save(DEST,result)
        print({k:result[k].get("max_input",result[k].get("max_tokens")) for k in ("E","TR","S","C")})
