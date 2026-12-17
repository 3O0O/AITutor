"""Stage 0. Split preparation, Q constrained generation and frozen T3 evaluation."""
import ast
import hashlib
import json
import random
import re
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Optional, List, Dict, Any, Tuple

OUT = Path("option1-runs/stage0")
SUM = OUT / "summary"
DATA = Path("data/LongTutor/XES3G5M")
SCRIPTS = Path("src/longtutor_scripts")
Q = "Qwen2.5-7B-Instruct"
J = "Omni-Edu-9B"
DIM = ("history_score","strategy_score","coherence_score","comprehension_score")
MAP = dict(zip(("Recall Failure","Conceptual Gap","Procedural Error","Transfer Deficit"),
               ("Retrieval Practice","Conceptual Explanation","Stepwise Scaffolding","Analogical Transfer")))
CAP = 3000


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def read(p):
    return json.loads(p.read_text())


def save(p, x):
    tmp = p.with_suffix(".part")
    tmp.write_text(json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False))
    tmp.replace(p)


def lines(p):
    with p.open() as f:
        for line in f:
            yield json.loads(line)


def tokenizer(name):
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(Path("models")/name, padding_side="left", local_files_only=True)


def inventory():
    models = []
    for p in sorted(Path("..").glob("*/models/*"))+[Path("data/mathtutorbench/pilot-model")]:
        if not (p/"config.json").is_file() or p.name.startswith("."):
            continue
        cfg = read(p/"config.json")
        weights = {w.name:w.stat().st_size for w in p.iterdir() if w.suffix in (".safetensors",".bin")}
        models.append(dict(path=str(p), resolved=str(p.resolve()), architectures=cfg.get("architectures"),
                           bytes=sum(weights.values()), shards=len(weights), config_sha=sha((p/"config.json").read_text())))
    assert {Q,J,"Eduardo-4b","TutorRL-7B","towards-reward-modeling-tutors",
            "Qwen2.5-1.5B-pedagogical-rewardmodel"} <= {Path(m["path"]).name for m in models if m["bytes"]}
    save(SUM/"inventory.json", models)


def concepts(info):
    return list(dict.fromkeys(p.strip() for c in info.get("concepts") or []
                               for p in c.split("----")[1:] if p.strip()))


def render_functions():
    sys.path.insert(0,"src/h100_benchmarks")
    from tasks import definitions
    scope = dict(globals(), _concept_segments=lambda c: concepts({"concepts":c}))
    definitions(SCRIPTS/"compute_history_stats.py", {"_render_qinfo_str"},scope)
    definitions(SCRIPTS/"gpt_memory_diagnose.py",{"_get_history_slice_text","_format_features_values",
                 "DIAGNOSTIC_SCHEMA","FEATURES_DESC_MAP"},scope)
    definitions(SCRIPTS/"eval_ai_tutor.py",{"_build_prompts"},scope)
    # Avoid the transductive population item error rate and the corresponding instruction.
    scope["FEATURES_DESC_MAP"].pop("cur_question_error_rate",None)
    return scope["_render_qinfo_str"],scope["_build_prompts"]


def stamp(t):
    return datetime.fromisoformat(t["timestamp"].replace("Z","+00:00"))


def prepare():
    inventory()
    tok = tokenizer(Q)
    cases = read(OUT/"lt_cpu_inputs.json")["stress"]
    uids = {x["uid"] for x in cases}
    assert len(uids)==len(cases)==32
    q = {r["id"]:{k:r["info"].get(k) for k in ("type","content","options","concepts")}
         for r in lines(DATA/"questions.jsonl")}
    g = {r["_key"].split("||")[0]: (r["_key"], [m["query"] for m in r["memory"]])
         for r in lines(DATA/"human_an_updated.jsonl")}
    seq = {r["uid"]:r["sequence"] for r in lines(DATA/"sequences_long.jsonl") if r["uid"] in uids}
    fmt, build = render_functions()
    jobs = []
    for n in [100,199]:
        for i,case in enumerate(cases):
            uid = case["uid"]
            s = seq[uid]
            assert len(s)==200
            target = s[-1]
            history = s[-n-1:-1]
            assert len(history)==n and [i for i in range(199)][-n:]==list(range(199-n,199))
            items = [fmt(q[h["question"]],h) for h in history]
            stem = fmt(q[target["question"]],target)
            k,queries = g[uid]
            assert uid+"||"+sha(stem)==k and len(queries)==3
            cs = set(concepts(q[target["question"]]))
            rel = [h for h in history if cs.intersection(concepts(q[h["question"]]))]
            pos = [h for h in rel if h["response"]==1]
            last = pos[-1] if pos else None
            features = dict(related_concept_acc=round(len(pos)/len(rel),2) if rel else 0.0,
                            related_concept_count=len(rel),
                            related_last_correct_interval_days=(stamp(target)-stamp(last)).days if last else None,
                            recent_acc=round(mean(h["response"] for h in history[-20:]),2), recent_count=20)
            system,user = build(dict(history_info=items,question_info=stem,features=features),
                                  {"memory":[{"query":v} for v in queries]},"long",True,True)
            system = system.replace('}]\n  "diagnosis"', '}],\n  "diagnosis"')
            system = re.sub(r'  "strategy": ".*? \(mapped', '  "strategy": "'+" / ".join(MAP.values())+' (mapped',system)
            assert '}],\n  "diagnosis"' in system
            shown = user.split("### INTERACTION HISTORY\n")[1].split("\n\n### STATISTICAL FEATURES")[0]
            assert shown=="\n\n".join(items) and all(t in user for t in queries)
            # Independent positional read-back guards against off-by-one or related-only selection.
            positions = re.findall(r"(?m)^\[(\d+)\]\n",shown)
            assert positions==[h["question"] for h in s[199-n:199]]
            prompt = tok.apply_chat_template([dict(role="system",content=system),dict(role="user",content=user)],
                                             tokenize=False,add_generation_prompt=True)
            ids = tok.encode(prompt,add_special_tokens=False)
            assert len(ids)+CAP<=32768 and tok.decode(ids)==prompt
            jobs.append(dict(case=i+1,window=n,prior=case["failure"],ids=ids,prompt_sha=sha(prompt),
                             input_tokens=len(ids),visible=len(positions),history_sha=sha(shown)))
    save(OUT/"lt_prompts.json",jobs)
    stats = [{k:v for k,v in row.items() if k!="ids"} for row in jobs]
    save(SUM/"lt_visibility.json",stats)
    print("prepared",len(jobs),"max input",max(x["input_tokens"] for x in jobs))


def rubric():
    # Read only the upstream text literal. No client code is imported or called.
    tree = ast.parse((SCRIPTS/"compute_ai_tutor_eval_metrics.py").read_text())
    fn = next(node for node in tree.body if getattr(node,"name","")=="_grade_content_with_gpt")
    assignment = next(node for node in fn.body if isinstance(node,ast.Assign)
                      and getattr(node.targets[0],"id","")=="system_prompt")
    instructions = ast.literal_eval(assignment.value).split("Output ONLY")[0]
    return instructions+"Output ONLY the five integer scores as JSON in this order: "+", ".join(DIM+("overall_score",))+"."


def prepare_judge():
    tok = tokenizer(J)
    calibration = read(OUT/"lt_cpu_inputs.json")["calibration"]
    refs = {r["_key"].split("||")[0]:r["content"] for r in lines(DATA/"human_an_updated.jsonl")}
    jobs = []
    text_hashes = set()
    for pair in calibration:
        assert pair["A"].strip()!=pair["B"].strip()
        ref = refs[pair["uid"]]
        for arm in ("A","B"):
            text = pair[arm]
            assert text.strip() and ref.strip()
            text_hashes.update((sha(text.strip()),sha(ref.strip())))
            user = f"GOLD:\n{ref}\n\nMODEL:\n{text}\n"
            prompt = tok.apply_chat_template([dict(role="system",content=rubric()),dict(role="user",content=user)],
                                          tokenize=False, add_generation_prompt=True,enable_thinking=False)
            ids = tok.encode(prompt,add_special_tokens=False)
            assert len(ids)+100<=262144
            jobs.append(dict(pair=pair["pair"],arm=arm,prompt_sha=sha(prompt),text_sha=sha(text),ids=ids))
    assert len(jobs)==48
    random.Random(42).shuffle(jobs)
    # Check direct full message matches only. The archive is not a provenance guarantee.
    matches = set()
    count=0
    for row in lines(Path("data/Omni-Edu/train.jsonl")):
        count+=1
        for m in row.get("messages",[]):
            if isinstance(m["content"],str):
                h = sha(m["content"].strip())
                if h in text_hashes:
                    matches.add(h)
    save(SUM/"lt_judge_design.json",dict(judge=J,rubric_sha=sha(rubric()),train_rows=count,
        exact_message_matches=len(matches),input_texts=len(text_hashes),temperature=0,seed=42,
        max_input=max(len(j["ids"]) for j in jobs),columns=DIM,model_config_sha=sha((Path("models")/J/"config.json").read_text())))
    save(OUT/"lt_judge_prompts.json",jobs)
    print("judge preflight",len(jobs),count,len(matches))
    assert not matches


def grammar():
    def lit(s):
        return json.dumps(s)
    parts = [lit('{"memory": [')]
    for i in range(3):
        parts += [lit((', ' if i else '')+'{"id": "Q'+str(i+1)+'", "answer": '),'value',lit('}')]
    tails = []
    for label, strategy in MAP.items():
        tails.append(" ".join([lit('], "diagnosis": "'+label+'", "reason": '),'value',
                    lit(', "strategy": "'+strategy+'", "content": '),'value',lit('}')]))
    # JSON strings allow LaTeX via escaped backslashes. No extra keys, reasoning channel or control bytes.
    return 'root ::= '+" ".join(parts)+' ('+" | ".join(tails)+')\n'+r'''value ::= "\"" [^"\\\x00-\x20] ([^"\\\x00-\x1f] | "\\" ["\\/bfnrt])* "\""
'''


def compile_grammar(tok):
    import xgrammar as xgr
    info=xgr.TokenizerInfo.from_huggingface(tok,vocab_size=152064)
    compiler=xgr.GrammarCompiler(info,max_threads=1)
    return compiler.compile_grammar(grammar())


class Constrain:
    """Consume actual sampled IDs only. Bound a runaway string at its next legal quote."""
    def __init__(self, tok, compiled, n):
        import xgrammar as xgr
        self.matchers=[xgr.GrammarMatcher(compiled,override_stop_tokens=[tok.eos_token_id]) for _ in range(n)]
        self.mask=xgr.allocate_token_bitmask(n,152064)
        self.first=True
        self.q,=tok.encode('"',add_special_tokens=False)
        self.span=[0]*n
        self.forced=[0]*n

    def __call__(self,input_ids,scores):
        import torch
        if not self.first:
            for m,k in zip(self.matchers,input_ids[:,-1].tolist()):
                if not m.is_terminated():
                    assert m.accept_token(k)
        self.first=False
        for i,m in enumerate(self.matchers):
            if m.is_terminated():
                continue
            m.fill_next_token_bitmask(self.mask,i)
            def allows(k):
                return int(self.mask[i,k//32]) & (1 << (k%32))
            if allows(self.q) and allows(32):
                self.span[i]+=1
                if self.span[i]>=360:
                    self.mask[i].zero_()
                    self.mask[i,self.q//32]=1 << (self.q%32)
                    self.forced[i]+=1
            elif not allows(32) and not allows(self.q):
                # A partial UTF-8 token or an escape need not allow a closing quote.
                if not any(allows(k) for k in (28,58,60,90,92,11,1)):
                    continue
                self.span[i]=0
        mask=self.mask.to(scores.device)
        bits=torch.arange(32,device=scores.device,dtype=torch.int32)
        allowed=((mask.unsqueeze(-1)>>bits)&1).reshape(scores.shape)
        return scores.masked_fill_(allowed==0,float("-inf"))


def validate(raw):
    def unique(pairs):
        assert len(pairs)==len(dict(pairs))
        return dict(pairs)
    d=json.loads(raw,object_pairs_hook=unique)
    assert list(d)==["memory","diagnosis","reason","strategy","content"]
    assert isinstance(d["memory"],list) and len(d["memory"])==3
    for i,m in enumerate(d["memory"]):
        assert list(m)==["id","answer"] and m["id"]=="Q"+str(i+1) and isinstance(m["answer"],str) and m["answer"].strip()
    assert MAP[d["diagnosis"]]==d["strategy"]
    assert all(isinstance(d[k],str) and d[k].strip() for k in ("reason","content"))
    assert not re.search(r"<(?:/?think>|\|im_(?:start|end)\|>)",raw)
    return True


def judge_wire(tok):
    def ids(s):
        return tok.encode(s,add_special_tokens=False)
    wire=[]
    digits=[ids(str(i))[0] for i in range(1,6)]
    assert all(len(ids(str(i)))==1 for i in range(1,6))
    for i,k in enumerate(DIM+("overall_score",)):
        wire.extend([[j] for j in ids(('{' if i==0 else ', ')+'"'+k+'": ')])
        wire.append(digits)
    wire.extend([[j] for j in ids("}")])
    sample=tok.decode([slot[0] for slot in wire])
    assert json.loads(sample)==dict.fromkeys(DIM+("overall_score",),1)
    return wire


class Ratings:
    def __init__(self,wire,prompt_len):
        self.wire=wire
        self.offset=prompt_len

    def __call__(self,input_ids,scores):
        choices=self.wire[input_ids.shape[1]-self.offset]
        logits=scores[:,choices]
        scores.fill_(float("-inf"))
        scores[:,choices]=logits
        return scores


def test():
    import torch
    tok=tokenizer(Q)
    c=compile_grammar(tok)
    for diagnosis,strategy in MAP.items():
        raw=json.dumps(dict(memory=[dict(id="Q"+str(i),answer="一个例子 "+r"\frac{x}{2}") for i in range(1,4)],
                            diagnosis=diagnosis,reason='测试 "ok"',strategy=strategy,content="请分步思考。"),ensure_ascii=False)
        assert validate(raw)
        check=Constrain(tok,c,1)
        seq=torch.tensor([[0]])
        for v in tok.encode(raw,add_special_tokens=False)+[tok.eos_token_id]:
            y=check(seq,torch.zeros(1,152064))
            assert y[0,v]==0
            seq=torch.cat([seq,torch.tensor([[v]])],dim=1)
    print("grammar CPU token-mask test passed",sha(grammar()))


def run(judge=False):
    import torch
    start=time.perf_counter()
    torch.manual_seed(42)
    name=J if judge else Q
    tok=tokenizer(name)
    if judge:
        from transformers import Qwen3_5ForConditionalGeneration as Model
        kwargs=dict(dtype=torch.bfloat16)
        wire=judge_wire(tok)
        jobs=read(OUT/"lt_judge_prompts.json")
        tag="lt_judge"
    else:
        from transformers import AutoModelForCausalLM as Model
        kwargs=dict(torch_dtype=torch.bfloat16,attn_implementation="sdpa")
        compiled=compile_grammar(tok)
        jobs=read(OUT/"lt_prompts.json")
        tag="lt_json"
    model=Model.from_pretrained(Path("models")/name,local_files_only=True,**kwargs).eval().to("cuda")
    model.generation_config.temperature=None
    model.generation_config.top_p=None
    model.generation_config.top_k=None
    model.generation_config.do_sample=False
    torch.cuda.synchronize()
    load=time.perf_counter()-start
    print("Loaded",name,round(load,3),flush=True)
    records=[]
    timings=[]
    def batch(rows):
        x=tok.pad([{"input_ids":r["ids"]} for r in rows],padding=True,pad_to_multiple_of=16,return_tensors="pt").to("cuda")
        width=x.input_ids.shape[1]
        assert x.attention_mask.sum(1).tolist()==[len(r["ids"]) for r in rows]
        assert width+(len(wire) if judge else CAP)<=(262144 if judge else 32768)
        proc=Ratings(wire,width) if judge else Constrain(tok,compiled,len(rows))
        with torch.inference_mode():
            ys=model.generate(**x,logits_processor=[proc],do_sample=False,use_cache=True,
                       pad_token_id=tok.pad_token_id,eos_token_id=tok.eos_token_id,
                       max_new_tokens=len(wire) if judge else CAP)[:,width:].tolist()
        results=[]
        for i,(row,ids) in enumerate(zip(rows,ys)):
            while ids and ids[-1]==tok.pad_token_id:
                ids.pop()
            raw=tok.decode(ids,skip_special_tokens=True)
            rec={k:v for k,v in row.items() if k!="ids"}
            rec.update(input_tokens=len(row["ids"]),output_tokens=len(ids),output_sha=sha(raw))
            if judge:
                d=json.loads(raw)
                assert list(d)==list(DIM)+["overall_score"] and all(type(v)==int and 1<=v<=5 for v in d.values())
                rec.update(d,mean=mean(d[k] for k in DIM))
            else:
                rec.update(valid=False,forced_ends=proc.forced[i],invalid_escape=False,ended=ids[-1:]==[tok.eos_token_id])
                try:
                    rec["valid"]=validate(raw)
                except (ValueError,KeyError,TypeError,AssertionError) as ex:
                    rec.update(error=type(ex).__name__,invalid_escape="Invalid \\escape" in str(ex))
            results.append((rec,raw))
        return results
    def measure(rows):
        t=time.perf_counter()
        try:
            vals=batch(rows)
        except torch.cuda.OutOfMemoryError:
            if len(rows)==1:
                raise
            vals=None
        if vals is None:
            import gc
            gc.collect()
            torch.cuda.empty_cache()
            timings.append(dict(seconds=time.perf_counter()-t,n=len(rows),oom=True,window=rows[0].get("window")))
            print("split oversized batch",len(rows),flush=True)
            mid=len(rows)//2
            measure(rows[:mid])
            measure(rows[mid:])
            return
        for rec,raw in vals:
            records.append(rec)
            with (OUT/(tag+"_raw.jsonl")).open("a") as f:
                print(json.dumps(dict(meta=rec,text=raw),ensure_ascii=False),file=f)
        torch.cuda.synchronize()
        timings.append(dict(seconds=time.perf_counter()-t,n=len(rows),window=rows[0].get("window"),
                            peak_allocated=torch.cuda.max_memory_allocated(),generated=sum(rec["output_tokens"] for rec,_ in vals)))
        print("LT",tag,len(records),timings[-1],flush=True)
    for n in ([None] if judge else [100,199]):
        group=[r for r in jobs if r.get("window")==n]
        if not judge:
            group.sort(key=lambda r:len(r["ids"]))
        size=16 if judge else (8 if n==100 else 4)
        for i in range(0,len(group),size):
            measure(group[i:i+size])
    stats=dict(model=name,load_s=load,total_s=time.perf_counter()-start,batches=timings,records=records)
    if judge:
        pair={i:{r["arm"]:r["mean"] for r in records if r["pair"]==i} for i in range(1,25)}
        stats.update(distribution={k:dict(Counter(r[k] for r in records)) for k in DIM+("mean",)},
                     arm_means={arm:{k:mean(r[k] for r in records if r["arm"]==arm) for k in DIM+("mean",)}
                                for arm in ("A","B")},
                     direction=dict(Counter("A" if d["A"]>d["B"] else "B" if d["B"]>d["A"] else "tie"
                                            for d in pair.values())))
    else:
        stats.update(grammar_sha=sha(grammar()),valid={n:sum(r["valid"] for r in records if r["window"]==n) for n in [100,199]},
                     invalid_escape=sum(r["invalid_escape"] for r in records),forced_ends=sum(r["forced_ends"] for r in records))
    save(SUM/(tag+".json"),stats)
    assert len(records)==(48 if judge else 64)


if __name__=="__main__":
    {"test":test,"prep":prepare,"prep_judge":prepare_judge,"json":run,"judge":lambda:run(True),
     "test_judge":lambda:print(len(judge_wire(tokenizer(J))))}[sys.argv[1]]()

