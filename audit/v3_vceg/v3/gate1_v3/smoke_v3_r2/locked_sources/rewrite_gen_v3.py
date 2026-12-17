"""Bound one edited unit, replay every verifier, and preserve immutable fallbacks."""
from __future__ import annotations

import ast
from math import ceil, floor
import unicodedata
import re

from ..epistemic_v3 import (ClaimLink, EvidenceLedger, SemanticEditScript, apply_semantic_edit,
                            audit_whole_text, segment_baseline, verify_edit_receipt)
from ..formal_v3 import audit_baseline_math, check_work_left
from ..formal_v3.ir import ExecutableProblemGraph, RequestedSlot, SolutionGraph
from ..formal_v3.sandbox_solver import solve_graph
from ..formal_v3.work_left_replay import _public_bindings, _stem_graph
from .bridge import baseline_defects, project_work, text_sha256

EDIT = """
你是一位给小学生改提示语的数学老师。只改一个编号单元，其余句子将逐字保留。
先默读保留的上下句，想清学生还要做什么，再写一句紧扣题意的引导。用短句、常用词和
题中的称呼；避免复述题干、重复相邻句、照抄材料或说“参考原文”“证据为”“下一步的真实动作”。
让孩子自己作一个实质的数学决定。不要填空、给出答案、给出只差计算的最终算式，也不要
把全部方程写出来。学生看到的文字不要解释编辑过程。只返回一个完整的 JSON 对象。
unit 是被编辑单元的整数编号。operation 选 REPLACE_UNIT 或 FUSE_BRIDGE。
REPLACE_UNIT 的 question 是本题上的一句自然问句，用具体的对象说清要想什么。
FUSE_BRIDGE 只用于把简短前例接在已有的本题问句之前；保留问句的原字节，省略 question。
如提示无法安全改写，返回带有 abstain 原因的对象。
"""

MODES = {
    'no_history': """只看本题和原提示。只用 REPLACE_UNIT，返回 unit、operation 和
question 三个字段。不谈旧题、其他学生或假想例子。""",
    'historical': """材料中有若干经核对的旧题片段。返回 unit、operation、evidence_index
以及替换所需的 question。evidence_index 是 evidence_menu 的整数编号。系统会原样插入选中的
来源句，不要在 question 中复述它。选择能说明已核对的数学操作的片段。在本题中提出一个
具体问题，让学生用到这个关系；若条件有变化，点明变化后要想什么。""",
    'analogy': """设计一个陌生的小情境帮助理解本题中要做的数学操作。返回 unit、
operation、setup、equation，以及替换所需的 question。setup 是简短的中文例子，直接写情境及
算式求的是什么；不用“比如”，不要提本题、历史或学生。equation 是与示例数量一一对应的
封闭等式，等号两边都要正确，至少一边有运算。自然使用数学符号＋、−、×、÷均可。系统会把
示例和等式排在问句之前。问句使用本题中的具体对象，不把示例中的新数量带入本题。
请按 character_budget 控制例子和问题的总长度。不要用与当前操作无关的算术凑例子。""",
}


def work_context(baseline, target_pair):
    """Collect the independent pedagogical paths available from public math alone."""
    contexts = []
    for key in ('initial_primary','spec_independent'):
        spec = baseline[key]['spec'] if key == 'initial_primary' else baseline[key]
        graph, answers = _stem_graph(spec)
        if graph.steps and graph.requested_outputs:
            graph, facts = _public_bindings(graph, spec)
            contexts.append({'solution_graph':graph.to_dict(),'public_facts':facts,
                             'protected_answers':answers,'coverage_complete':True,
                             'source':'frozen_pedagogical_' + key})
            break
    if target_pair['alignment']['status'] == 'VERIFIED':
        for side in ('primary', 'independent'):
            graph = ExecutableProblemGraph.from_dict(target_pair[side])
            result = target_pair['alignment'][side + '_result']
            if len(result['answers']) != len(graph.solution.requested_outputs):
                continue
            facts = {s.name:s.lower for s in graph.symbols if s.lower is not None and s.lower == s.upper}
            for c in graph.constraints:
                match = re.fullmatch(r'\s*([A-Za-z_]\w*)\s*==\s*([+-]?\d+(?:/\d+)?)\s*', c.expression)
                if match:
                    facts[match[1]] = match[2]
            answers = dict(zip(graph.solution.requested_outputs,result['answers']))
            contexts.append({'solution_graph':graph.solution.to_dict(),'public_facts':facts,
                             'protected_answers':answers,'coverage_complete':True,
                             'source':'live_' + side})
    if not contexts:
        contexts.append({'solution_graph':SolutionGraph().to_dict(),'public_facts':{},
                         'protected_answers':{},'coverage_complete':False,'source':'no_grounded_path'})
    return {**contexts[0],'additional_paths':contexts[1:]}


def _selected_work(hint, context):
    checked = []
    for c in (context, *context.get('additional_paths', [])):
        args = {'solution_graph':SolutionGraph.from_dict(c['solution_graph']),
                'public_facts':c['public_facts'], 'protected_answers':c['protected_answers'],
                'coverage_complete':c['coverage_complete']}
        receipt = check_work_left(args['solution_graph'], args['public_facts'], (), hint,
                                  protected_answers=args['protected_answers'],
                                  coverage_complete=args['coverage_complete'])
        checked.append((receipt, args, c['source']))
    severity = {'LITERAL_ANSWER_LEAK':0,'TERMINAL_SETUP_DISCLOSURE':1,'UNKNOWN':2,
                'MEANINGFUL_WORK_PRESERVED':3}
    return min(checked, key=lambda x:(severity[x[0].status], x[0].remaining_decisions or 0))


def check_candidate_work(hint, work_context):
    return _selected_work(hint, work_context)[0]


def release_record(hint, decision, reason, ledger, context):
    work, _, source = _selected_work(hint, context)
    return {'hint':hint,'hint_sha256':text_sha256(hint),'decision':decision,'reason':reason,
            'work_left':work.to_dict(),'work_context_source':source,
            'whole_text_audit':audit_whole_text(hint, ledger),
            'math_audit':audit_baseline_math(hint).to_dict()}


_BOILERPLATE = re.compile(r"参考原文|参照原文|参照原题|证据(?:是|为)|真实动作|原文引用|引用原文|"
                          r"作为.{0,4}证据|\[qid\]|\.\.\.|[{}]|\$\$")
_PUNCT = "，,。．.；;！!？?：: "
_BOUNDARIES = re.compile(r"[。．！？；，,;!?\n]+")
_HISTORICAL = re.compile(r"旧题|以前|你曾|你上次|你之前|你在.{0,6}写过")
_DIGITS = re.compile(r"\d+(?:\.\d+)?")
_EQUAL_NORM = str.maketrans({"×":"*", "·":"*", "÷":"/", "−":"-", "－":"-"})
_MATH_TERMS = re.compile(r"[\u3400-\u9fff]{2,}|[a-zA-Z]{2,}|\d+")


def public_anchor_facts(stem):
    """Typographically readable copies of complete clauses from the public source."""
    literals = []
    for part in _BOUNDARIES.split(stem):
        raw = part.strip(_PUNCT)
        if not raw or re.search(r"那么|多少|求出|几[个种人]|[？?□_]|[（(]\s*[)）]|\\square", raw):
            continue
        if "$$$$" in raw or not any(c.isdigit() for c in raw):
            continue
        clean = raw.replace("$$","").replace(r"\times","×").replace(r"\div","÷").strip()
        clean = re.sub(r"(?<=\d)\s+(?=[+×÷−=])|(?<=[+×÷−=])\s+(?=\d)", "", clean)
        if clean.startswith(("计算：","计算:")):
            clean = clean[3:].strip().removesuffix("=").strip()
            if clean:
                clean = "要算的是" + clean
        if 2 <= len(clean) <= 52 and not re.search(r"[\\{}$]", clean):
            literals.append(clean)
    return tuple(dict.fromkeys(literals))


def _history_menu(ledger):
    if ledger.observed_work:
        span = next(s for s in ledger.licenses if s.evidence_id == "observed")
        pieces = [span.verbatim_text.strip(), *_BOUNDARIES.split(span.verbatim_text)]
        return [("observed", f"你上次写道：“{frag}”。") for frag in dict.fromkeys(
            p.strip(_PUNCT) for p in pieces) if len(frag) >= 2]
    return [(s.evidence_id, "那道题中" + s.verbatim_text.strip(_PUNCT) + "。")
            for s in ledger.licenses if s.evidence_id.startswith("fact:")]


def _numbers(text):
    return set(_DIGITS.findall(unicodedata.normalize("NFKC",text)))


def _term_overlap(text, source):
    def terms(s):
        return {term for token in _MATH_TERMS.findall(s) for term in
                ([token.lower()] if token.isascii() else [token[i:i+2] for i in range(len(token)-1)])}
    return bool(terms(text) & terms(source))


def _example_proof(setup, equation, context):
    if not isinstance(setup,str) or not isinstance(equation,str) or not 1 <= len(setup) <= 88:
        raise ValueError("setup 须写清一个简短的新情境，equation 单独给出等式")
    if (not re.search(r"[\u3400-\u9fff]",setup) or re.search(r"本题|今天|这道题|你|我们|"
            r"答案|原题|上次|旧题|[？?=＝\[\]]", setup) or _BOILERPLATE.search(setup)):
        raise ValueError("示例另起一个情境，不提学生或本题，不在 setup 内再写等式")
    expr = unicodedata.normalize("NFKC",equation).translate(_EQUAL_NORM).replace(" ","")
    if len(expr)>96 or expr.count("=") != 1 or not re.fullmatch(r"[0-9()+*/.=-]+",expr) or "**" in expr:
        raise ValueError("equation 须给出有界、两边都能计算的数值等式")
    a,b = expr.split("=")
    nodes = [ast.parse(x.strip(),mode="eval") for x in (a,b)]
    ops = {type(node.op) for tree in nodes for node in ast.walk(tree) if isinstance(node,ast.BinOp)}
    if not ops or a == b or not ops <= {ast.Add,ast.Sub,ast.Mult,ast.Div}:
        raise ValueError("示例需要展示一次有意义的运算")
    if not _numbers(setup) or not _numbers(setup) <= _numbers(expr):
        raise ValueError("示例叙述中的数要与算式中的量逐一对应")
    result = solve_graph(ExecutableProblemGraph(requested_slots=(RequestedSlot('lhs',a),RequestedSlot('rhs',b))))
    if result.status != "VERIFIED" or result.answers[0] != result.answers[1]:
        raise ValueError("示例等式左右不相等或不能证明")
    target_ops = set()
    for step in context['solution_graph']['steps']:
        for symbol, kind in (("+",ast.Add),("-",ast.Sub),("*",ast.Mult),("/",ast.Div)):
            if symbol in step.get('expression',''):
                target_ops.add(kind)
    if target_ops and target_ops.isdisjoint(ops):
        raise ValueError("例子的运算与本题可核实的运算没有对应关系")
    display = expr.translate(str.maketrans({"*":"×","/":"÷","-":"−"}))
    phrase = setup.strip().strip(_PUNCT)
    if not phrase.startswith(("比如","例如","假如","假设","若")):
        phrase = "比如" + phrase
    sentence = phrase + "，" + display + "。"
    return sentence, dict(equation=expr, solver=result.to_dict(), example_text=sentence)


def _seam_guard(candidate, changed, before, after):
    if _BOILERPLATE.search(changed):
        raise ValueError("删去编辑套话、引用提示和标记，直接跟学生说话")
    def clauses(s):
        return [re.sub(r"\s+", "", unicodedata.normalize("NFKC",x)).strip(_PUNCT)
                for x in _BOUNDARIES.split(s) if len(x.strip(_PUNCT)) >= 4]
    inserted = clauses(changed)
    if len(inserted) != len(set(inserted)) or set(inserted) & set(clauses(before) + clauses(after)):
        raise ValueError("改写重复了相邻保留句或同一句中的小句，请只保留一个引导")
    if re.search(r"[？?]\s*[？?]", candidate):
        raise ValueError("问句衔接有重复标点")


def _evaluate_draft(proposed, *, mode, base_ledger, units, menu, context, operation, match_length):
    b = base_ledger.cached_b
    index = proposed.get("unit")
    if type(index) is not int or not 0 <= index < len(units):
        raise ValueError("unit 须为现有单元的整数编号")
    unit = units[index]
    op = proposed.get("operation")
    if op not in ("REPLACE_UNIT","FUSE_BRIDGE"):
        raise ValueError("operation 只能选 REPLACE_UNIT 或 FUSE_BRIDGE")
    fuse = op == "FUSE_BRIDGE"
    if fuse and (mode == "no_history" or unit.role != "action_prompt" or proposed.get("question")):
        raise ValueError("只在原单元已有本题问句时选择 FUSE_BRIDGE，且不要再给 question")
    question = unit.text if fuse else proposed.get("question")
    if not isinstance(question,str) or not question.strip() or len(question.strip()) > 100:
        raise ValueError("question 须为简短的中文问句")
    if not fuse:
        question = question.strip()
        if _BOILERPLATE.search(question):
            raise ValueError("删去编辑套话，直接提出本题的问题")
        if not question.endswith(("？","?")) or _HISTORICAL.search(question):
            raise ValueError("question 只写一道本题上的具体问句，用问号结束")
    if mode == "analogy" and (not _term_overlap(question,base_ledger.target_stem + b)
                              or re.search(r"上例|示例中|例子里|那个结果|刚才算出的",question)):
        raise ValueError("问句须用本题中的对象或数量明确指回当前目标")
    pieces = []
    toy = None
    ledger = base_ledger
    if mode == "historical":
        n = proposed.get("evidence_index")
        if type(n) is not int or not 0 <= n < len(menu):
            raise ValueError("evidence_index 必须是所给整数编号之一")
        pieces.append(menu[n])
    elif mode == "analogy":
        sentence,toy = _example_proof(proposed.get("setup"),proposed.get("equation"),context)
        pieces.append(("target",sentence))
        # Give the complete text only the checked equality's witness numerals.
        # Independently check the entire non-example text with its original ledger.
        state = base_ledger.to_dict()
        state["licensed_witness_numerals"] = sorted(set(state["licensed_witness_numerals"]) | _numbers(toy["equation"]))
        ledger = EvidenceLedger.from_dict(state)
        scope = b[:unit.char_start]+question+b[unit.char_end:]
        scoped = audit_whole_text(scope, base_ledger)
        if not scoped["passed"]:
            raise ValueError("真实目标题不能借用示例中的数量或对象：" + ",".join(scoped["reason_codes"]))
        toy["target_only_audit"] = scoped
    pieces.append(("target",question))
    new_unit = "".join(t for _,t in pieces)
    if len(new_unit)>max(120,len(unit.text)*2):
        raise ValueError("一个单元的改写过长，请缩短")
    if toy:
        lo,hi = ceil(0.5*match_length),floor(1.5*match_length)
        if not lo <= len(new_unit) <= hi:
            raise ValueError(f"示例和目标问句共 {len(new_unit)} 个字符，应在 {lo} 到 {hi} 个字符内")
        toy.update(budget=match_length,characters=len(new_unit))
    candidate = b[:unit.char_start]+new_unit+b[unit.char_end:]
    if candidate == b:
        raise ValueError("替换内容与原单元相同")
    extra = new_unit[:-len(question)] if fuse else new_unit
    _seam_guard(candidate,extra,b[:unit.char_start],b[unit.char_start if fuse else unit.char_end:])
    links, cursor = [], unit.char_start
    for i,(source,text) in enumerate(pieces):
        if not (fuse and i == len(pieces)-1):
            links.append(ClaimLink(cursor,cursor+len(text),source))
        cursor += len(text)
    script = SemanticEditScript(op,text_sha256(b),(index,),replacement_text=new_unit,claim_to_evidence_links=tuple(links))
    work, args, selected = _selected_work(candidate,context)
    if work.blocked:
        raise ValueError(f"{work.status}：请把最终设置换为一个让学生选择关系或操作的问题")
    checked = project_work(work,cached_b=b,candidate=candidate,operation_id=operation,**args)
    math = audit_baseline_math(candidate)
    if math.status in ("ERROR","UNKNOWN"):
        raise ValueError("提示中含错误或无法验算的算术陈述")
    audit = audit_whole_text(candidate,ledger,claim_links=links)
    if not audit['passed']:
        bad = "；".join(f"{f['code']}「{f['text']}」" for f in audit['findings'][:3])
        raise ValueError("整段提示未通过来源或目标核查：" + bad)
    text,receipt = apply_semantic_edit(b,script,ledger,checked)
    if receipt is None or text != candidate or not verify_edit_receipt(b,candidate,script,ledger,checked,receipt):
        raise ValueError("单元边界、出处或重复动作检查失败；结合保留句改提另一条具体问题")
    return {'hint':text,'hint_sha256':text_sha256(text),'decision':'edit','reason':'verified bounded edit',
            'work_left':work.to_dict(),'work_context_source':selected,'projected_work':checked,
            'whole_text_audit':audit,'math_audit':math.to_dict(),'script':script.to_dict(),
            'ledger':ledger.to_dict(),'edit_receipt':receipt.to_dict(),'example_proof':toy}


def write_candidate(ask, stage, mode, ledger, context, *, operation, pedagogical=None, match_length=None):
    units = segment_baseline(ledger.cached_b)
    menu = _history_menu(ledger) if mode == "historical" else ()
    payload = {'current_target':ledger.target_stem,
               'units':[{'index':u.index,'role':u.role,'verbatim':u.text} for u in units],
               'cache_claims_to_correct':list(baseline_defects(ledger.cached_b))}
    fallback = release_record(ledger.cached_b,'abstain','edit rejected',ledger,context)
    if mode == 'historical':
        if not menu:
            fallback['reason'] = 'no source-bound historical statement can be rendered'
            return fallback
        payload.update(verified_operation=operation, checked_instruction=pedagogical or {},
                       evidence_menu=[{'index':n,'sentence':text} for n,(_,text) in enumerate(menu)])
    if mode == 'analogy':
        payload['character_budget'] = {'aim':match_length,'min':ceil(0.5*match_length),'max':floor(1.5*match_length)}
        payload["instructional_operations"] = list(dict.fromkeys(
            s["operation"] for s in context["solution_graph"]["steps"]
            if re.fullmatch(r"[a-z][a-z_]{0,47}",s["operation"])))
    attempts = []
    for attempt in range(3):
        kind = 'draft' if not attempt else f'repair_{attempt}'
        raw = ask(stage if not attempt else f'{stage}/{kind}',EDIT + MODES[mode],payload)
        if "abstain" in raw:
            fallback.update(reason=str(raw['abstain'])[:300],attempts=attempts)
            return fallback
        try:
            release = _evaluate_draft(raw,mode=mode,base_ledger=ledger,units=units,menu=menu,context=context,
                                      operation=operation,match_length=match_length)
            return dict(release,attempts=attempts+[{'kind':kind,'accepted':True}])
        except (ValueError,KeyError,TypeError,SyntaxError,AttributeError,IndexError) as exc:
            reason = str(exc)[:300]
            length = len(raw['question']) if isinstance(raw.get('question'),str) else None
            if mode == 'historical' and type(raw.get('evidence_index')) is int and 0<=raw['evidence_index']<len(menu) and length:
                length += len(menu[raw['evidence_index']][1])
            attempts.append({'kind':kind,'accepted':False,'reason':reason,'replacement_length':length})
            payload = {**payload,'previous_draft':raw,'verifier_feedback':reason}
    fallback.update(attempts=attempts,reason=attempts[-1]['reason'])
    return fallback
