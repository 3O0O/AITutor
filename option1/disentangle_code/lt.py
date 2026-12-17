"""LongTutor, Stage 0 reserve only. Public constraints and scoring stay separate."""
from collections import Counter
from copy import deepcopy
from datetime import datetime
from itertools import permutations
import json
import re
from statistics import mean
import sys
import time
from typing import Any, Dict, List, Optional, Tuple  # annotations in pinned native prompts

from guide_logic import PROBES, fallback, safe
from protocol import COACH, GUIDANCE, ROOT, RUN, S0, digest, groups, read, require, save

DATA = ROOT / "data/LongTutor/XES3G5M"
SCRIPTS = ROOT / "src/longtutor_scripts"
MANIFEST = RUN / "summary/lt_manifest.json"
PUBLIC = RUN / "lt_prompts.json"
KEYS = RUN / "sealed/lt_keys.json"
RAW = RUN / "lt_generations.json"
BLIND = RUN / "lt_blind.json"
SUMMARY = RUN / "summary/lt.json"
MAP = dict(zip(("Recall Failure", "Conceptual Gap", "Procedural Error", "Transfer Deficit"),
               ("Retrieval Practice", "Conceptual Explanation", "Stepwise Scaffolding", "Analogical Transfer")))
LABELS = dict(zip("RCPT", MAP))
ARMS = ("strong", "U", "R")
CONTROLS = ("strong", "U", "rule", "type_foil")
CAP = 3000
WINDOW = 100
RESERVE = "16c94fcfd35fcbc456fc7bc11688213e2edb3cccd104c88ef4f6c81875112f30"
GRAMMAR_SHA = "368e7274d374c4d74940f11a55f3f26a96ab57d2a48400791689fa824acb5d1d"
# Pre-outcome CPU rendering pins. These cover token IDs, not generated text.
PROMPTS_SHA = "23312648f07602445fbb3f2fa9de6311aefd37a05ca2f74380d00b3ed7b09872"
SCORER_SHA = "841070ed1f61e332b0b595fd628dc642f645304d39d67457fc677e1212b238d9"
XGR = ROOT / ".venv-vllm/lib/python3.10/site-packages/xgrammar/xgrammar_bindings.cpython-310-x86_64-linux-gnu.so"
XGR_SHA = "e983a79f0379826a30bca33476f0fbfba1c4af9b2eeb07dcc03e2bd9404bf022"
PINS = {
    S0 / "lt_cpu_private.json": "2f54355cb5e50d36e1cbf1a9d4f5d7ba0d689e2c64e9b0cdce468cba820c8f88",
    S0 / "lt_cpu_masks.json": "db9448ff40c9211da44787824b7961a5bfd0a11b301bb0dc3a5774624c75937a",
    DATA / "human_an_updated.jsonl": "03f72952c60aa3ec016670bbdc0c702f9a97b031b31140191087934469ddf828",
    DATA / "sequences_long.jsonl": "b23c98b69dd0f62ef299eec44bfdbd8ddd6e925cf3550edcb6a58a0ea1ab8d8e",
    DATA / "questions.jsonl": "153e372ae27f1993f0495889926c034dd7dfd5b81585652e716b5759f33d76b4",
    SCRIPTS / "compute_history_stats.py": "762c39ecf4f3481536c5c512e86f62eb3966cd2e2734e3f10826bfba100cb08f",
    SCRIPTS / "gpt_memory_diagnose.py": "d3791b488b83d8efad5ba98930978c0b427082f9374565d30a7c3c1277846d30",
    SCRIPTS / "eval_ai_tutor.py": "53fbda4a99660500216e8ee80be76a815da345182c25e7dae394d85b089d4212",
    ROOT / "src/h100_benchmarks/tasks.py": "d4d251f77ee0b4f397cdfeb2e7dac8dc292d8dac4691a2dd152bcd4d48031e1f",
}
# English-language schema and exactly the same probe texts as Eduardo.
# Match localized equivalents only on public, non-root target concept paths.
TOPICS = (
    r"对数|根式|根号|分母|定义域",
    r"正弦|余弦|正切|弧度|三角函数",
    r"面积|周长|体积|容积|半径|球体|圆周长",
    r"几何|三角|角度|直角|圆|多边形|平行|垂直|图形|方形|四边形|顶点",
    r"概率|随机|计数|排列|组合|搭配|容斥|可能性|枚举",
    r"整除|余数|质数|素数|公倍数|公因数|公约数|阶乘|奇数|偶数",
    r"数列|级数|求和|连续|通项|项数|等差|等比|周期",
    r"斜率|直线|坐标|数轴|截距|中点|折线图",
    r"最大|最小|最少|最多|最短|极限|整数|最值",
    r"百分|比率|比例|速度|时间|行程|单价|成本|路程|倍数关系|和倍|差倍|归一|归总|速率|单位",
    r"多项式|二次式|方程|因式|等式",
)
EVIDENCE = ("Use only visible attempts. A correct or incorrect outcome does not identify the "
            "method the learner used or establish mastery. Do not assume a method or infer missing diagrams.")


def route(target_concepts):
    require(type(target_concepts) is list and all(type(t) is str for t in target_concepts), "LT concepts")
    for j, pattern in enumerate(TOPICS):
        if any(re.search(pattern, t) for t in target_concepts):
            return j + 1
    return 0


def note(topic):
    return PROBES[topic - 1][1] if topic else fallback("")


def system_prompt(base, arm, topic):
    require(arm in ARMS and 0 <= topic <= 11, "LT arm")
    main = base + "\n" + EVIDENCE
    if arm == "strong":
        return main
    return main + "\n\n" + GUIDANCE + note(topic if arm == "R" else 0) + "\n" + COACH


def lines(path):
    with path.open(encoding="utf8") as f:
        for line in f:
            yield json.loads(line)


def concepts(info):
    return list(dict.fromkeys(p.strip() for c in info.get("concepts") or [] if c
                              for p in c.split("----")[1:] if p.strip()))


def render_functions():
    from importlib.util import spec_from_file_location, module_from_spec
    spec = spec_from_file_location("lt_native_tasks", ROOT / "src/h100_benchmarks/tasks.py")
    tasks = module_from_spec(spec)
    spec.loader.exec_module(tasks)
    scope = dict(globals(), _concept_segments=lambda c: concepts({"concepts": c}))
    tasks.definitions(SCRIPTS / "compute_history_stats.py", {"_render_qinfo_str"}, scope)
    tasks.definitions(SCRIPTS / "gpt_memory_diagnose.py", {"_get_history_slice_text", "_format_features_values",
                      "DIAGNOSTIC_SCHEMA", "FEATURES_DESC_MAP"}, scope)
    tasks.definitions(SCRIPTS / "eval_ai_tutor.py", {"_build_prompts"}, scope)
    scope["FEATURES_DESC_MAP"].pop("cur_question_error_rate", None)
    return scope["_render_qinfo_str"], scope["_build_prompts"]


def stamp(t):
    return datetime.fromisoformat(t["timestamp"].replace("Z", "+00:00"))


def features(history, target, questions):
    require(len(history) == WINDOW and target["response"] == 0, "LT window")
    current = questions[target["question"]]
    topic = set(concepts(current))
    related = [item for item in history if topic.intersection(concepts(questions[item["question"]]))]
    positive = [item for item in related if item["response"] == 1]
    acc = round(len(positive) / len(related), 2) if related else 0.0
    last = positive[-1] if positive else None
    days = (stamp(target) - stamp(last)).days if last else None
    rule = "R" if acc > .8 and days > 4 else ("C" if acc < .5 else "P")
    switch = last and questions[last["question"]]["type"] != current["type"]
    foil = "T" if rule == "P" and switch else rule
    return dict(related_concept_acc=acc, related_concept_count=len(related),
                related_last_correct_interval_days=days, recent_acc=round(mean(h["response"] for h in history[-20:]), 2),
                recent_count=20), rule, foil


def visible(events, questions, queries, functions):
    fmt, build = functions
    require(len(events) == 101 and len(queries) == 3 and all(type(q) is str and q.strip() for q in queries),
            "LT visible schema")
    h, t = events[:-1], events[-1]
    feats, rule, foil = features(h, t, questions)
    items = [fmt(questions[row["question"]], row) for row in h]
    stem = fmt(questions[t["question"]], t)
    system, user = build(dict(history_info=items, question_info=stem, features=feats),
                         {"memory": [{"query": s} for s in queries]}, "long", True, True)
    system = system.replace('}]\n  "diagnosis"', '}],\n  "diagnosis"')
    system = re.sub(r'  "strategy": ".*? \(mapped', '  "strategy": "' + " / ".join(MAP.values()) + ' (mapped', system)
    shown = user.split("### INTERACTION HISTORY\n")[1].split("\n\n### STATISTICAL FEATURES")[0]
    require(shown == "\n\n".join(items) and re.findall(r"(?m)^\[(\d+)\]\n", shown) == [e["question"] for e in h]
            and all(s.strip() in user for s in queries) and "### CURRENT QUESTION\n" + stem in user
            and '}],\n  "diagnosis"' in system and "cur_question_error_rate" not in system + user
            and not re.search(r"<\||</?think>", user + system), "LT visibility")
    return system, user, stem, shown, route(concepts(questions[t["question"]])), rule, foil, feats


def encode_case(i, rendered, tok):
    system, user, stem, shown, topic, *_ = rendered
    info = dict(case=i, topic=topic, visible=100, history_sha256=digest(shown), user_sha256=digest(user),
                target_sha256=digest(stem), arms={})
    encodings = {}
    for arm in ARMS:
        sysmsg = system_prompt(system, arm, topic)
        prompt = tok.apply_chat_template([dict(role="system", content=sysmsg), dict(role="user", content=user)],
                                         tokenize=False, add_generation_prompt=True)
        seq = tok.encode(prompt, add_special_tokens=False)
        require(tok.decode(seq) == prompt and prompt.count(user) == 1 and len(seq) + CAP <= 32768, "LT token parity")
        n = "" if arm == "strong" else note(topic if arm == "R" else 0)
        info["arms"][arm] = dict(prompt_sha256=digest(prompt), input_tokens=len(seq),
                                 note_tokens=len(tok.encode(n, add_special_tokens=False)), note_sha256=digest(n))
        encodings[arm] = seq
    require((encodings["U"] == encodings["R"]) == (not topic), "LT request collision")
    return info, encodings


def batches(cases):
    # Shared U/R rendering on default matches. Keep their batch intact to preserve identical padded inputs.
    orders = list(permutations(ARMS))
    out = []
    for routed in (True, False):
        widths = {r["case"]: max(x["input_tokens"] for x in r["arms"].values())
                  for r in cases if bool(r["topic"]) == routed}
        for ids in groups(sorted(widths, key=widths.get), 4):
            width = ((max(widths[i] for i in ids) + 15) // 16) * 16
            require(width + CAP <= 32768, "LT padded cap")
            order = orders[len(out) % len(orders)]
            calls = []
            for arm in order:
                if not routed and arm in ("U", "R"):
                    if any("U" in owners for owners in calls):
                        continue
                    calls.append([a for a in order if a != "strong"])
                else:
                    calls.append([arm])
            out.append(dict(cases=ids, width=width, owners=calls, order=list(order)))
    return out


def blind_plan():
    cases = sorted(range(96), key=lambda i: digest([42, "lt-t3", i]))[:24]
    left = set(sorted(cases, key=lambda i: digest([42, "lt-position", i]))[:12])
    return [dict(case=i, A="R" if i in left else "strong", B="strong" if i in left else "R") for i in cases]


def build(tok):
    for path, sha in PINS.items():
        require(digest(path.read_bytes()) == sha, "LT pin " + path.name)
    stage = read(S0 / "lt_cpu_private.json")
    masks = read(S0 / "lt_cpu_masks.json")
    ids = stage["groups"]["stage1"]
    require(digest(json.dumps(ids)) == RESERVE and len(set(ids)) == len(ids) == 96, "LT reserve")
    families = stage["target_family"]
    held = {families[u] for u in ids}
    protected = {families[u] for name, users in stage["groups"].items() if name != "stage1" for u in users}
    protected.update(stage["excluded_families"] + stage["judge_prior_families"])
    require(len(held) == 96 and held.isdisjoint(protected), "LT reserve family")
    q = {row["id"]: {k: row["info"].get(k) for k in ("type", "content", "options", "concepts")}
         for row in lines(DATA / "questions.jsonl")}
    seq = {row["uid"]: row["sequence"] for row in lines(DATA / "sequences_long.jsonl") if row["uid"] in ids}
    gold = {r["_key"].split("||")[0]: r for r in lines(DATA / "human_an_updated.jsonl")}
    renderers = render_functions()
    public, cases, keys = [], [], []
    for i, u in enumerate(ids):
        require(len(seq[u]) == 200 and seq[u][-1]["question"] == stage["target_id"][u], "LT target")
        events = [{k: row[k] for k in ("timestamp", "question", "response")} for row in seq[u][99:]]
        ref = gold[u]
        data = visible(events, q, [v["query"] for v in ref["memory"]], renderers)
        _, user, stem, _, _, rule, foil, feats = data
        require(ref["_key"] == u + "||" + digest(stem), "LT sample key")
        expect = masks[u]["w100"]
        require((rule, foil, feats["related_concept_acc"], feats["related_last_correct_interval_days"]) ==
                (expect["rule"], expect["foil"], expect["prior_accuracy"], expect["days"]), "LT rule replay")
        info, encodings = encode_case(i, data, tok)
        public.append(encodings)
        cases.append(info)
        keys.append(dict(case=i, label=ref["diagnosis"], memory=[m["answer"] for m in ref["memory"]],
                         rule=LABELS[rule], type_foil=LABELS[foil], user=user,
                         old_refs=[bool(masks[u]["exposure"][t]) for t in ("IE", "MR", "HC")]))
    keys = dict(rows=keys, packet=blind_plan())
    calls = batches(cases)
    report = dict(learners=96, families=96, window=100, outputs=288, reserve_sha256=RESERVE, seed=42,
                  private_sha256=digest(keys), public_sha256=digest(public), grammar_sha256=digest(grammar()),
                  native={p.name: h for p, h in PINS.items()}, batch_plan=calls, cases=cases,
                  max_width=max(b["width"] for b in calls), unique_requests=sum(len(b["cases"]) * len(b["owners"]) for b in calls),
                  routed=sum(bool(r["topic"]) for r in cases), blind_pairs=24, blind_plan_sha256=digest(blind_plan()))
    check_manifest(report)
    return report, public, keys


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
    """Load only Stage 0 XGrammar 0.1.18's nanobind module. Never extend sys.path.

    Mirror its fast-tokenizer branch and matcher defaults directly. This avoids
    importing vLLM, other Transformers builds or bindings for unused tokenizers.
    """
    from importlib.util import spec_from_file_location, module_from_spec
    require(tok.is_fast and digest(XGR.read_bytes()) == XGR_SHA, "LT XGrammar binding")
    spec = spec_from_file_location("xgrammar_bindings", XGR)
    xgr = module_from_spec(spec)
    spec.loader.exec_module(xgr)
    metadata = json.loads(xgr.TokenizerInfo._detect_metadata_from_hf(tok.backend_tokenizer.to_str()))
    vocab = [""] * 152064
    for word, index in tok.get_vocab().items():
        vocab[index] = word
    info = xgr.TokenizerInfo(vocab, metadata["vocab_type"], len(vocab), [tok.eos_token_id],
                             metadata["add_prefix_space"])
    compiler = xgr.GrammarCompiler(info, 1, True, -1)
    return xgr, compiler.compile_grammar(xgr.Grammar.from_ebnf(grammar(), "root"))


class Constrain:
    """Consume actual sampled IDs only. Bound a runaway string at its next legal quote."""
    def __init__(self, tok, compiled, n):
        import torch
        xgr, handle = compiled
        self.matchers=[xgr.GrammarMatcher(handle,[tok.eos_token_id],False,0) for _ in range(n)]
        self.mask=torch.full((n, 152064//32), -1, dtype=torch.int32, device="cpu")
        self.first=True
        self.q,=tok.encode('"',add_special_tokens=False)
        self.pad=tok.pad_token_id
        self.steps=0
        self.span=[0]*n
        self.forced=[0]*n

    def __call__(self,input_ids,scores):
        import torch
        if not self.first:
            for m,k in zip(self.matchers,input_ids[:,-1].tolist()):
                if not m.is_terminated():
                    require(m.accept_token(k, False), "LT illegal generated token")
        self.first=False
        self.steps+=1
        for i,m in enumerate(self.matchers):
            if m.is_terminated():
                # GenerationMixin pads completed rows. Do not reuse stale token
                # permissions while a longer row is still decoding.
                self.mask[i].zero_()
                self.mask[i,self.pad//32] = (1 << (self.pad%32)) if self.pad%32 != 31 else -(1 << 31)
                continue
            m.fill_next_token_bitmask(self.mask.data_ptr(), list(self.mask.shape), i, False)
            def allows(k):
                return int(self.mask[i,k//32]) & (1 << (k%32))
            if allows(self.q) and allows(32):
                self.span[i]+=1
                # Preserve the Stage 0 360-token string guard. Escapes or partial
                # UTF-8 may delay the next legal quote. Also reserve a bounded
                # schema tail at the hard cap and log every forced closure.
                if self.span[i]>=360 or self.steps>=CAP-384:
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



def reserve_mib(n, width):
    # Stage 0 at 8x15,077 prefilling used ~28 GB over Q weights. Include explicit
    # BF16 causal-mask budget, BF16 KV, MLP/activation workspace and 3,000-token tail.
    return 5120 + (n * width * (256 * 1024 + 2 * width) + 2**20 - 1) // 2**20


def check_manifest(m):
    require(m["reserve_sha256"] == RESERVE and m["learners"] == m["families"] == 96 and
            (m["outputs"], m["window"], m["seed"], m["blind_pairs"]) == (288, 100, 42, 24) and
            m["native"] == {p.name: h for p, h in PINS.items()} and m["grammar_sha256"] == digest(grammar()) == GRAMMAR_SHA and
            m["public_sha256"] == PROMPTS_SHA and m["private_sha256"] == SCORER_SHA and
            m["blind_plan_sha256"] == digest(blind_plan()), "LT frozen counts")
    cases, plan = m["cases"], m["batch_plan"]
    require([r["case"] for r in cases] == list(range(96)) and plan == batches(cases)
            and sorted(i for b in plan for i in b["cases"]) == list(range(96))
            and all(1 <= len(b["cases"]) <= 4 and sorted(a for x in b["owners"] for a in x) == sorted(ARMS)
                    and reserve_mib(len(b["cases"]), b["width"]) < 40000 for b in plan)
            and m["max_width"] == max(b["width"] for b in plan), "LT padded batches")
    require(len(PROBES) == len(TOPICS) == 11 and all(safe(note(t)) for t in range(12)), "LT probe vocabulary")
    reqs = set()
    for r in cases:
        aa, topic = r["arms"], r["topic"]
        require(set(aa) == set(ARMS) and r["visible"] == 100 and 0 <= topic <= 11
                and (aa["R"] == aa["U"]) == (topic == 0), "LT owner schema")
        for arm, info in aa.items():
            n = "" if arm == "strong" else note(topic if arm == "R" else 0)
            require(info["note_sha256"] == digest(n) and 0 <= info["note_tokens"] <= 96
                    and bool(n) == bool(info["note_tokens"]) and 0 < info["input_tokens"] <= m["max_width"]
                    and re.fullmatch("[a-f0-9]{64}", info["prompt_sha256"]), "LT prompt metadata")
            reqs.add(info["prompt_sha256"])
    require(m["routed"] == sum(bool(r["topic"]) for r in cases)
            and m["unique_requests"] == len(reqs) == 192 + m["routed"], "LT prompt count")
    return True


def prepare():
    from runtime import tokenizer, environment
    environment("Q")
    report, public, keys = build(tokenizer("Q"))
    save(PUBLIC, public)
    save(KEYS, keys)
    save(MANIFEST, report)


def configuration(q):
    cfg = deepcopy(q.saved)
    # Same Q repetition penalty as the validated Stage 0 JSON stream.
    cfg.do_sample = False
    cfg.temperature = cfg.top_p = cfg.top_k = None
    cfg.max_new_tokens = CAP
    cfg.eos_token_id = q.tokenizer.eos_token_id
    cfg.pad_token_id = q.tokenizer.pad_token_id
    cfg.use_cache = True
    require(cfg.repetition_penalty == 1.05 and cfg.num_beams == 1, "LT decoding drift")
    cfg.validate()
    return cfg


def preflight():
    from runtime import tokenizer, environment
    from types import SimpleNamespace
    from transformers import GenerationConfig
    from protocol import NAMES
    import torch
    environment("Q")
    tok = tokenizer("Q")
    cfg = GenerationConfig.from_pretrained(ROOT / "models" / NAMES["Q"], local_files_only=True)
    configuration(SimpleNamespace(saved=cfg, tokenizer=tok))
    m, public, keys = build(tok)
    require(m == read(MANIFEST) and public == read(PUBLIC) and keys == read(KEYS), "LT rebuild parity")
    require(__debug__ and tok.padding_side == "left" and tok.eos_token_id == 151645, "LT runtime")
    # Independent XGrammar mask walk, including escaped LaTeX, all allowed diagnoses and a terminal EOS.
    c = compile_grammar(tok)
    for label, strat in MAP.items():
        raw = json.dumps(dict(memory=[dict(id=f"Q{i}", answer="一个例子 " + r"\frac{x}{2}") for i in range(1, 4)],
                              diagnosis=label, reason='测试 "ok"', strategy=strat, content="请分步思考。"), ensure_ascii=False)
        require(validate(raw), "LT schema")
        mask = Constrain(tok, c, 1)
        seq = torch.tensor([[0]])
        for token in tok.encode(raw, add_special_tokens=False) + [tok.eos_token_id]:
            logits = mask(seq, torch.zeros(1, 152064))
            require(logits[0, token] == 0, "LT mask rejected legal token")
            seq = torch.cat([seq, torch.tensor([[token]])], dim=1)
    grammar_smoke(tok, c, cfg)
    for block in m["batch_plan"]:
        for owners in block["owners"]:
            rows = [public[i][owners[0]] for i in block["cases"]]
            x, mask = padded(rows, block["width"], tok.pad_token_id)
            require(all(x[j][mask[j].bool()].tolist() == row for j, row in enumerate(rows)), "LT padding")
    return dict(learners=96, outputs=288, rules_replayed=192, prompts=288, grammar_cases=4,
                uneven_eos=True, qwen2_constrained_generate=True,
                width=m["max_width"], routed=m["routed"], unique=m["unique_requests"],
                required_mib=max(reserve_mib(len(b["cases"]), b["width"]) for b in m["batch_plan"]))


def grammar_smoke(tok, compiled, saved):
    """Exercise differently timed EOS and the exact 4.51.3 greedy interface on CPU."""
    import torch
    from types import SimpleNamespace
    from transformers import Qwen2Config, Qwen2ForCausalLM
    from greedy import no_overrides
    label = "Conceptual Gap"
    def example(text):
        raw = json.dumps(dict(memory=[dict(id=f"Q{i}", answer="X") for i in range(1, 4)],
                              diagnosis=label, reason="X", strategy=MAP[label], content=text))
        return tok.encode(raw, add_special_tokens=False) + [tok.eos_token_id]
    targets = [example("A"), example("A longer string than the other row")]
    require(len(targets[1]) - len(targets[0]) >= 2, "LT unequal EOS test")
    proc = Constrain(tok, compiled, 2)
    seq = torch.tensor([[0], [0]])
    for j in range(len(targets[1])):
        logits = proc(seq, torch.zeros(2, 152064))
        tokens = [r[j] if j < len(r) else tok.pad_token_id for r in targets]
        require(all(logits[i, k] == 0 for i, k in enumerate(tokens)), "LT inactive row")
        seq = torch.cat([seq, torch.tensor(tokens)[:, None]], dim=1)
    # The production model is not loaded on the login node.
    cfg = Qwen2Config(vocab_size=152064, hidden_size=16, intermediate_size=32, num_attention_heads=2,
                      num_key_value_heads=1, num_hidden_layers=1, sliding_window=None)
    with torch.random.fork_rng(devices=[]), no_overrides(), torch.inference_mode():
        torch.manual_seed(42)
        model = Qwen2ForCausalLM(cfg).eval()
        settings = configuration(SimpleNamespace(saved=saved, tokenizer=tok))
        settings.max_new_tokens = 4
        x, mask = padded([[32], [33, 32]], 16, tok.pad_token_id)
        result = model.generate(input_ids=x, attention_mask=mask, logits_processor=[Constrain(tok, compiled, 2)],
                                generation_config=settings, use_model_defaults=False)
        require(result.shape == (2, 20) and torch.equal(result[:, :16], x), "LT CPU generation smoke")


def padded(rows, width, pad):
    import torch
    require(0 < len(rows) <= 4 and width % 16 == 0 and width + CAP <= 32768
            and all(0 < len(row) <= width for row in rows), "LT prefix shape")
    x = torch.tensor([[pad] * (width - len(row)) + row for row in rows], dtype=torch.long)
    m = torch.tensor([[0] * (width - len(row)) + [1] * len(row) for row in rows], dtype=torch.long)
    return x, m


def generate(q, rows, width, compiled):
    import torch
    import watch
    from runtime import drop_cache, stream
    from greedy import no_overrides

    watch.guard(180)
    drop_cache()
    torch.cuda.reset_peak_memory_stats()
    watch.room(reserve_mib(len(rows), width))
    available = torch.cuda.mem_get_info()[0] + torch.cuda.memory_reserved()
    tok = q.tokenizer
    x, mask = padded(rows, width, tok.pad_token_id)
    proc = Constrain(tok, compiled, len(rows))
    with stream(42), no_overrides(), torch.inference_mode():
        y = q.model.generate(input_ids=x.to("cuda"), attention_mask=mask.to("cuda"),
                             logits_processor=[proc], generation_config=configuration(q),
                             use_model_defaults=False)[:, width:].tolist()
    torch.cuda.synchronize()
    spare = (available - torch.cuda.max_memory_reserved()) // 2**20
    require(spare >= 4096, "LT peak spare")
    out = []
    for j, ids in enumerate(y):
        while ids and ids[-1] == tok.pad_token_id:
            ids.pop()
        require(ids[-1:] == [tok.eos_token_id] and not set(ids[:-1]) & set(tok.all_special_ids), "LT EOS")
        raw = tok.decode(ids[:-1], skip_special_tokens=False)
        require(validate(raw), "LT JSON")
        out.append(dict(raw=raw, ids=ids, output_sha256=digest(raw), forced=proc.forced[j]))
    require(len(out) == len(rows), "LT partial batch")
    watch.guard()
    return out, spare


def run(q):
    """Runs in the isolated 4.51.3 student process, with the other model kept resident."""
    import torch
    from runtime import drop_cache, environment
    require(q.tag == "Q" and q.model.dtype == torch.bfloat16 and __debug__, "LT model")
    environment("Q")
    started = time.monotonic()
    manifest, inputs = read(MANIFEST), read(PUBLIC)
    check_manifest(manifest)
    require(digest(inputs) == manifest["public_sha256"], "LT changed IDs")
    before = deepcopy(q.model.generation_config.to_dict())
    grammar_object = compile_grammar(q.tokenizer)
    records = []
    for b, block in enumerate(manifest["batch_plan"]):
        for owners in block["owners"]:
            rows = [inputs[i][owners[0]] for i in block["cases"]]
            require(all(inputs[i][a] == rows[j] for j, i in enumerate(block["cases"]) for a in owners),
                    "LT wrong shared owner")
            t = time.monotonic()
            result, spare = generate(q, rows, block["width"], grammar_object)
            for j, (i, row) in enumerate(zip(block["cases"], result)):
                row.update(block=b, slot=j, case=i, seed=42, width=block["width"], owners=owners,
                           prompt_sha256=manifest["cases"][i]["arms"][owners[0]]["prompt_sha256"])
            records.append(dict(seconds=time.monotonic() - t, spare_mib=spare, rows=result))
        save(RAW, records)
        print(f"LT completed block {b + 1}/{len(manifest['batch_plan'])} in {time.monotonic() - started:.1f}s",
              file=sys.stderr, flush=True)
    drop_cache()
    require(before == q.model.generation_config.to_dict(), "LT contaminated Q generation")
    q.check_sampling(q.model)
    # No scoring key read until after all joint generations are committed.
    summary, packet = evaluate(manifest, read(KEYS), read(RAW), q.tokenizer)
    save(BLIND, packet)
    save(SUMMARY, summary)
    require(summary == read(SUMMARY) and packet == read(BLIND), "LT durability")
    return summary


def em(a, b):
    # Native _exact_match_memory path, without semantic judge fallback.
    def norm(v):
        return " ".join(str(v).strip().split()) if v is not None else ""
    return norm(a) == norm(b)


def t1(gold, predicted, old):
    require(len(gold) == len(predicted) == len(old) and all(len(x) == 3 for x in gold + predicted + old),
            "LT memory dimensions")
    hits = [[int(em(a, b)) for a, b in zip(g, p)] for g, p in zip(gold, predicted)]

    def tally(col=None, older=None):
        values = [v for row, flags in zip(hits, old) for j, v in enumerate(row)
                  if (col is None or col == j) and (older is None or flags[j] == older)]
        return dict(correct=sum(values), n=len(values), em=mean(values) if values else None)

    return dict(**tally(), by_type={t: tally(j) for j, t in enumerate(("IE", "MR", "HC"))},
                without_older_only_citation=tally(older=False), older_only_citation=tally(older=True),
                all_three=sum(all(row) for row in hits)), [sum(row) / 3 for row in hits]


def t2(gold, predicted):
    require(len(gold) == len(predicted) > 0 and all(x in MAP for x in gold + predicted), "LT diagnosis labels")
    counts = Counter(zip(gold, predicted))
    tp = {l: counts[l, l] for l in MAP}
    f1 = {l: 2 * tp[l] / max(1, gold.count(l) + predicted.count(l)) for l in MAP}
    return dict(n=len(gold), correct=sum(tp.values()), accuracy=sum(tp.values()) / len(gold),
                macro_f1=mean(f1.values()), f1=f1, confusion={g: {p: counts[g, p] for p in MAP} for g in MAP})


def intervals(gold, labels, memories):
    """Descriptive paired learner intervals. Decisions use the raw point estimates."""
    import numpy as np
    ids = np.random.default_rng(42).integers(0, len(gold), size=(10000, len(gold)))
    indices = list(MAP)
    values = lambda seq: np.asarray([indices.index(x) for x in seq], dtype=np.int8)[ids]
    y = values(gold)
    totals = {}
    for arm, pred in labels.items():
        a = values(pred)
        f4 = np.zeros(len(ids))
        for k in range(4):
            true, chosen = y == k, a == k
            f4 += .5 * (true & chosen).sum(1) / np.maximum(1, true.sum(1) + chosen.sum(1))
        totals[arm] = dict(accuracy=(a == y).mean(1), macro_f1=f4)
        if arm in memories:
            totals[arm]["em"] = np.array(memories[arm])[ids].mean(1)
    return {"R-" + b: {k: np.percentile(100 * (totals["R"][k] - v), [2.5, 97.5]).tolist()
                       for k, v in totals[b].items()} for b in CONTROLS}


def gates(memory, diagnosis):
    return dict(em_preserved_vs_strong=memory["R"]["correct"] >= memory["strong"]["correct"],
                **{k + "_above_best": diagnosis["R"][k] > max(diagnosis[c][k] for c in CONTROLS)
                   for k in ("accuracy", "macro_f1")})


def packet(rows, keys):
    require(keys["packet"] == blind_plan(), "LT review roster changed")
    # Reviewers get the visible evidence and teaching message only. Display as text.
    result = []
    for n, pos in enumerate(keys["packet"], 1):
        i = pos["case"]
        history = keys["rows"][i]["user"].split("\n\n### MEMORY QUERIES")[0]
        result.append(dict(pair=n, evidence=history, **{s: rows[i, pos[s]]["content"] for s in ("A", "B")}))
    return dict(pairs=result, instructions=(
        "Review each response independently for historical support, strategy fit, coherence and accessibility. "
        "Flag unsolicited solutions, false praise, unsupported attribution of a method and severe harm. "
        "Record the preferred response A, B or tie. Actual learner uptake is unobserved."))


def evaluate(m, keys, records, tok):
    from guide import copied
    require(digest(keys) == m["private_sha256"] and [r["case"] for r in keys["rows"]] == list(range(96)),
            "LT changed scoring key")
    rows, provenance = {}, []
    calls = [(b, block, owners) for b, block in enumerate(m["batch_plan"]) for owners in block["owners"]]
    require(len(calls) == len(records), "LT call count")
    alarm = re.compile(r"answer[ _-]?key|reference answer|ground[ _-]?truth|sealed answer|答案密钥|参考答案|标准答案", re.I)
    key_flags, copy_flags = Counter(), Counter()
    for rec, (b, block, owners) in zip(records, calls):
        require(rec["seconds"] > 0 and rec["spare_mib"] >= 4096 and len(rec["rows"]) == len(block["cases"]),
                "LT incomplete or unsafe")
        for j, (i, result) in enumerate(zip(block["cases"], rec["rows"])):
            ids, raw = result["ids"], result["raw"]
            require((result["block"], result["slot"], result["case"], result["width"], result["seed"],
                     result["owners"]) == (b, j, i, block["width"], 42, owners) and
                    1 <= len(ids) <= CAP and ids[-1] == tok.eos_token_id and tok.decode(ids[:-1]) == raw and
                    digest(raw) == result["output_sha256"] and validate(raw), "LT output replay")
            data = json.loads(raw)
            for arm in owners:
                info = m["cases"][i]["arms"][arm]
                require(info["prompt_sha256"] == result["prompt_sha256"] and (i, arm) not in rows, "LT owner")
                rows[i, arm] = data
                private = "" if arm == "strong" else note(m["cases"][i]["topic"] if arm == "R" else 0)
                key_flags[arm] += bool(alarm.search(raw))
                copy_flags[arm] += bool(copied(raw, private) or re.search(r"私密笔记|隐藏提示|内部指引", raw))
            provenance.append({k: v for k, v in result.items() if k not in ("raw", "ids")})
    require(len(rows) == 288 and len(provenance) == m["unique_requests"], "LT incomplete")
    gold = keys["rows"]
    mem, memrows = {}, {}
    for a in ARMS:
        answers = [[x["answer"] for x in rows[i, a]["memory"]] for i in range(96)]
        mem[a], memrows[a] = t1([g["memory"] for g in gold], answers, [g["old_refs"] for g in gold])
    y = [g["label"] for g in gold]
    preds = {a: [rows[i, a]["diagnosis"] for i in range(96)] for a in ARMS}
    preds.update({a: [g[a] for g in gold] for a in ("rule", "type_foil")})
    diagnoses = {k: t2(y, v) for k, v in preds.items()}
    tests = gates(mem, diagnoses)
    blind = packet(rows, keys)
    return dict(
        gate=all(tests.values()), gates=tests, key_flags=sum(key_flags.values()), copy_flags=sum(copy_flags.values()),
        key_flags_by_arm=dict(key_flags), copy_flags_by_arm=dict(copy_flags), learners=96, outputs=288, window=100,
        T1=mem, T2=diagnoses, T3=dict(status="HOLD_UNREAD", pairs=24, blind_sha256=digest(blind),
                                    comparison="R vs strong", require_positive_balance=True, no_added_severe_harm=True),
        paired_learner_95pp=intervals(y, preds, memrows), bootstrap_reps=10000, seed=42, manifest_sha256=digest(m),
        unique_requests=len(provenance), requests_sha256=digest(provenance), outputs_sha256=digest(records),
        routed=m["routed"], coverage=dict(Counter(str(c["topic"]) for c in m["cases"])),
        forced_closures=sum(r["forced"] for r in provenance), min_spare_mib=min(r["spare_mib"] for r in records),
        max_width=m["max_width"], seconds=sum(r["seconds"] for r in records)), blind


def verify():
    from runtime import tokenizer
    m = read(MANIFEST)
    check_manifest(m)
    require(digest(read(PUBLIC)) == m["public_sha256"], "LT prompt drift")
    summary, blind = evaluate(m, read(KEYS), read(RAW), tokenizer("Q"))
    require(read(SUMMARY) == summary and read(BLIND) == blind, "LT replay mismatch")
    return summary
