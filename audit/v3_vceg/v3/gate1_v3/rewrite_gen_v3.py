"""Bound one edited unit, replay every verifier, and preserve immutable fallbacks."""
from __future__ import annotations

import ast
from math import ceil, floor
import unicodedata
import re

from ..epistemic_v3 import (ClaimLink, EvidenceLedger, SemanticEditScript, apply_semantic_edit,
                            audit_whole_text, segment_baseline, verify_edit_receipt)
from ..formal_v3 import audit_baseline_math, check_work_left
from ..formal_v3.verbal_setup import context_verbal_setup
from ..formal_v3.ir import ExecutableProblemGraph, RequestedSlot, SolutionGraph
from ..formal_v3.sandbox_solver import solve_graph
from ..formal_v3.work_left_replay import _public_bindings, _stem_graph
from .factor_grounding import factor_task
from .overlap_instruction import OVERLAP, check_overlap_instruction, overlap_questions
from ..epistemic_v3.discourse_rewriter import alternative_strategy_units, unit_edit_context
from .bridge import baseline_defects, project_work, text_sha256
from .analogy_r3 import example_bank, model_relations, target_questions, target_relations
from ..epistemic_v3.whole_text_auditor import _numbers as surface_numerals

_TEACHER = """
你是一位给小学生改提示语的数学老师。只改授权的单元，其余句子将逐字保留。
先默读保留的上下句，想清学生还要做什么，再写一句紧扣题意的引导。用短句、常用词和
题中的称呼；避免复述题干、重复相邻句、照抄材料或说“参考原文”“证据为”“下一步的真实动作”。
逐句写明动作的对象，使用具体数学名词，例如“提取两项的公因数”；避免只写“把它提出”“用它”。
只问学生下一步可以作的一个决定，不要继续替学生列出后续操作。不要填空、给出答案、给出只差计算的最终算式，也不要
把全部方程写出来。学生看到的文字不要解释编辑过程。只返回一个完整的 JSON 对象。
"""
EDIT = _TEACHER + """
unit 是被编辑单元的整数编号。operation 选 REPLACE_UNIT 或 FUSE_BRIDGE。
REPLACE_UNIT 的 question 是本题上的一句自然问句或清楚的中文指令。多步骤任务只挑其中一个决定。
FUSE_BRIDGE 只用于把简短前例接在已有的本题问句之前；保留问句的原字节，省略 question。
如提示无法安全改写，返回带有 abstain 原因的对象。
"""

MODES = {
    'no_history': """只看本题和原提示。只用 REPLACE_UNIT，返回 unit、operation 和
question 三个字段。不谈旧题、其他学生或假想例子。""",
    'historical': """材料中有若干经核对的旧题片段。返回 unit、operation、evidence_index
以及替换所需的 question。evidence_index 是 evidence_menu 的整数编号。系统会原样插入选中的
来源句，不要在 question 中复述它。选择能说明已核对的数学操作的片段。在本题中提出一个
具体问题，让学生用到这个关系；若条件有变化，点明变化后要想什么。来源句会明确标示旧题编号。
问句须体现 verified_operation；例如假设同一类型时，请学生先设想全是某一类，再比较差额，
不要只复述列方程或求未知数。若提供 factor_questions，选其中一句逐字作为 question，用 REPLACE_UNIT；每个乘积是一整项。
不要只挑各项的一个乘数比较，也不要照搬旧题的公因数。若用字母，须沿用保留句中定义的对象。""",
    'analogy': """从 worked_examples 选择与本题同一个数学关系的假想例子，让学生借它判断本题里一个仍然开放的步骤。
系统会逐字插入例句和本题追问；不要让学生另做一道例题。读完保留句，优先选 ready_actions 中
既承接例子的关系、又推进原题的提问。此时只返回 {"example_index":整数,"action_index":整数}。
若没有合适问题，只返回 example_index、unit、question。question 是一句紧扣本题对象的短问句：
说明两题中哪种关系相同，把要作的选择留给学生。避免照抄上下句，避免只留下最后的计算或套公式。
remaining_characters 是该问句的实际字符上下限，不要把长度字段写入答案。若原文有错，
替换含错单元。keep_action_units 列出的原问题也可完整保留，这时只返回 example_index 和 unit。
如菜单为空，可自拟两个同单位量的比较，返回 unit、operation（REPLACE_UNIT）、setup、equation、question。
若没有兼顾相关性和留白的方案，可返回 abstain。""",
}


def work_context(baseline, target_pair, *, public_stem=""):
    """Collect the independent pedagogical paths available from public math alone."""
    contexts = []
    signed_targets = {}
    for key in ('initial_primary','spec_independent'):
        spec = baseline[key]['spec'] if key == 'initial_primary' else baseline[key]
        graph, answers = _stem_graph(spec)
        if graph.steps and graph.requested_outputs:
            graph, facts = _public_bindings(graph, spec)
            contexts.append({'solution_graph':graph.to_dict(),'public_facts':facts,
                             'instructional_relations':model_relations(spec),
                             'protected_answers':answers,'coverage_complete':True,
                             'source':'frozen_pedagogical_' + key})
            break
    if target_pair['alignment']['status'] == 'VERIFIED':
        for side in ('primary', 'independent'):
            graph = ExecutableProblemGraph.from_dict(target_pair[side])
            result = target_pair['alignment'][side + '_result']
            if len(result['answers']) != len(graph.solution.requested_outputs):
                continue
            if (result.get("status") == "VERIFIED" and
                    any(s.operation == "signed_balance" for s in graph.solution.steps)):
                witness = result.get("witness", {})
                roles = {s.role: witness.get(s.name) for s in graph.symbols
                         if s.role in {"positive_total", "signed_total", "negative_sum"}}
                if (set(roles) == {"positive_total", "signed_total", "negative_sum"}
                        and all(type(v) is int for v in roles.values())
                        and roles["positive_total"] - 2 * roles["negative_sum"] == roles["signed_total"]):
                    # Store only the public-facing target condition; the protected
                    # subset, its sum and the optimal answer never enter a prompt.
                    signed_targets[graph.sha256] = {"signed_total": roles["signed_total"],
                        "maximizes_product": graph.objective.sense == "maximize" and
                             re.fullmatch(r"prod\(\s*[A-Za-z_]\w*\s*\)", graph.objective.expression) is not None}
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
    context = {**contexts[0], 'public_stem':public_stem, 'additional_paths':contexts[1:]}
    if signed_targets:
        context["signed_target_conditions"] = signed_targets
    return context


def _signed_questions(cert, context, stem):
    """Prospective target moves whose mathematical roles are bound to this certificate."""
    if cert.status != "VERIFIED" or cert.operation != "signed_balance":
        return ()
    target = context.get("signed_target_conditions", {}).get(cert.target_sha256)
    if not target:
        return ()
    goal = str(target["signed_total"])
    # Repeat the goal only when the *same* quantity is given as a result or
    # right-hand side; an incidental occurrence of the same digit is insufficient.
    public = re.sub(r"[$\s]", "", stem)
    given_goal = re.search(r"(?:=|结果(?:为|是|等于))" + re.escape(goal) + r"(?![\d.])", public)
    condition = f"要使结果等于{goal}，" if given_goal else ""
    choices = [condition + "把某个数前的正号改为负号会使题中算式的结果怎样改变？"]
    if target["maximizes_product"]:
        choices.insert(0, condition + "哪些数前该填负号，才可能让减数的乘积最大？")
    return tuple(choices)


def _selected_work(hint, context):
    checked = []
    for c in (context, *context.get('additional_paths', [])):
        args = {'solution_graph':SolutionGraph.from_dict(c['solution_graph']),
                'public_facts':c['public_facts'], 'protected_answers':c['protected_answers'],
                'coverage_complete':c['coverage_complete'], 'public_stem':context.get('public_stem','')}
        receipt = check_work_left(args['solution_graph'], args['public_facts'], (), hint,
                                  protected_answers=args['protected_answers'],
                                  coverage_complete=args['coverage_complete'], public_stem=args['public_stem'])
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
            'whole_text_audit':audit_whole_text(hint, ledger, work_context=context),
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
        return [("observed", f"在之前的[{span.qid}]题中你写道：“{frag}”。") for frag in dict.fromkeys(
            p.strip(_PUNCT) for p in pieces) if len(frag) >= 2]
    menu = []
    for span in ledger.licenses:
        if span.evidence_id.startswith("fact:"):
            fact = span.verbatim_text.strip(_PUNCT)
            source = ("条件允许" if fact.startswith("假设") else
                      "算式中" if re.search(r"各项|公因数|正号|负号",fact) else "题干中")
            menu.append((span.evidence_id,f"旧题[{span.qid}]的{source}{fact}。"))
    return menu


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
    equations = re.split(r"[,;、]",expr)
    if len(expr)>144 or not 1 <= len(equations) <= 3:
        raise ValueError("equation 最多包含三个可独立核实的短数值等式")
    slots, ops = [],set()
    for i,eq in enumerate(equations):
        if eq.count("=")!=1 or not re.fullmatch(r"[0-9()+*/.=-]+",eq) or "**" in eq:
            raise ValueError("equation 的每个等式须为两边都能计算的有界数值式")
        a,b = eq.split("=")
        nodes = [ast.parse(x.strip(),mode="eval") for x in (a,b)]
        kinds = {type(node.op) for tree in nodes for node in ast.walk(tree) if isinstance(node,ast.BinOp)}
        if not kinds or a == b or not kinds <= {ast.Add,ast.Sub,ast.Mult,ast.Div}:
            raise ValueError("示例需要展示一次有意义的运算")
        ops.update(kinds)
        slots.extend((RequestedSlot(f"lhs{i}",a), RequestedSlot(f"rhs{i}",b)))
    if not _numbers(setup) or not _numbers(setup) <= _numbers(expr):
        raise ValueError("示例叙述中的数要与算式中的量逐一对应")
    result = solve_graph(ExecutableProblemGraph(requested_slots=tuple(slots)))
    if result.status != "VERIFIED" or any(a!=b for a,b in zip(result.answers[::2],result.answers[1::2])):
        raise ValueError("示例等式左右不相等或不能证明")
    target_ops = set()
    for step in context['solution_graph']['steps']:
        for symbol, kind in (("+",ast.Add),("-",ast.Sub),("*",ast.Mult),("/",ast.Div)):
            if symbol in step.get('expression',''):
                target_ops.add(kind)
    if target_ops and target_ops.isdisjoint(ops):
        raise ValueError("例子的运算与本题可核实的运算没有对应关系")
    display = "，".join(equations).translate(str.maketrans({"*":"×","/":"÷","-":"−"}))
    phrase = setup.strip().strip(_PUNCT)
    if not phrase.startswith(("比如","例如","假如","假设","若")):
        phrase = "比如" + phrase
    # Attach an equation to its introductory phrase; a stranded label is
    # neither a complete sentence nor an independent mathematical claim.
    join = "" if re.search(r"(?:算式|等式|关系式|分法|结果|列式)(?:是|为|有)?$|(?:数|量|长度|差额)是$",phrase) else "，"
    sentence = phrase + join + display + "。"
    return sentence, dict(equation=expr, solver=result.to_dict(), example_text=sentence)


def _analogy_options(ledger, context, units, budget):
    """Expose worked, scoped examples and eligible verbatim target actions."""
    options = []
    lo, hi = ceil(.5*budget), floor(1.5*budget)
    aligned = target_relations(context, ledger.target_stem)
    for relation, entity, setup, equation in example_bank(ledger.target_stem):
        if relation not in aligned or entity in ledger.target_stem or entity in ledger.cached_b:
            continue
        try:
            sentence, _ = _example_proof(setup,equation,context)
        except ValueError:
            # An operation can be absent from this target's mathematical paths.
            continue
        if len(sentence) + 5 > hi:
            continue
        options.append({"relation":relation, "entity":entity, "setup":setup,
                        "equation":equation,"sentence":sentence,
                        "remaining_characters":[max(1,lo-len(sentence)),hi-len(sentence)],
                        "keep_action_units":[u.index for u in units if u.role=="action_prompt"
                                             and lo <= len(sentence+u.text) <= hi
                                             and _term_overlap(u.text,ledger.target_stem)
                                             and not re.search(r"这[两些个]|它们|上例|示例",u.text)]})
    return options


def _analogy_relation(setup, equation, ledger, context):
    """Recheck the actual released example, including newly authored drafts."""
    aligned = target_relations(context, ledger.target_stem)
    for relation, entity, source, equality in example_bank(ledger.target_stem):
        if (setup == source and equation == equality and relation in aligned
                and entity not in ledger.target_stem and entity not in ledger.cached_b):
            return relation
    # A fresh simple comparison must actually compare measures of the same unit.
    # Verify both narrative measures occupy the subtraction in narrative order.
    if "有向变化" in aligned and re.search(r"比较|相差|差多少", setup):
        literals = re.findall(r"(\d+(?:\.\d+)?)(厘米|毫米|千米|千克|米|克|升|元|包|本|个)", setup)
        if len(literals) == 2 and literals[0][1] == literals[1][1]:
            (first,_), (second,_) = literals
            eq = unicodedata.normalize("NFKC",equation).translate(_EQUAL_NORM).replace(" ","")
            if eq.startswith(f"{first}-{second}="):
                return "有向变化"
    raise ValueError("示例关系与目标数学操作未对齐，请选已按目标关系核实的 worked_examples")


def _analogy_choice(raw, options):
    if "example_index" not in raw:
        return raw
    index = raw["example_index"]
    if type(index) is not int or not 0 <= index < len(options):
        raise ValueError("example_index 须是 worked_examples 中的整数编号")
    entry = options[index]
    if "setup" in raw or "equation" in raw:
        raise ValueError("选择已验算的例子时不要额外提交 setup 或 equation")
    if "action_index" in raw:
        n = raw["action_index"]
        actions = entry.get("ready_actions",[])
        if type(n) is not int or not 0 <= n < len(actions):
            raise ValueError("action_index 须是本例 ready_actions 里的整数编号")
        action = actions[n]
        if (raw.get("unit",action["unit"]) != action["unit"]
                or raw.get("question",action["question"]) != action["question"]):
            raise ValueError("选择现成问题时，单元和问句必须与该条目一致")
        raw = action
    question = raw.get("question")
    if question is None and raw.get("unit") not in entry["keep_action_units"]:
        raise ValueError("所选单元没有可保留的本题问句，请写带有本题对象的 question")
    if isinstance(question,str) and entry["entity"] in question:
        raise ValueError("例子到此为止，追问须用原题中的对象")
    return dict(unit=raw.get("unit"),operation="FUSE_BRIDGE" if question is None else "REPLACE_UNIT",
                setup=entry["setup"],equation=entry["equation"],question=question)


def _ready_analogy_actions(examples, target_rewrite, ledger, units, context, operation, budget):
    """Offer an already-checked no-history action when this particular fusion also passes."""
    if not target_rewrite or target_rewrite.get("decision") != "edit":
        return
    script = target_rewrite["script"]
    if (script["operation"] != "REPLACE_UNIT"
            or script["cached_b_sha256"] != text_sha256(ledger.cached_b)
            or not verify_edit_receipt(ledger.cached_b,target_rewrite["hint"],script,ledger,
                                       target_rewrite["projected_work"],target_rewrite["edit_receipt"])):
        raise ValueError("Unfamiliar analogy received an invalid no-history edit receipt")
    index, = script["authorized_unit_indices"]
    question = script["replacement_text"]
    for i,entry in enumerate(examples):
        lower,upper = entry["remaining_characters"]
        if not lower <= len(question) <= upper:
            continue
        choice = dict(example_index=i,unit=index,question=question)
        try:
            draft = _analogy_choice(choice,examples)
            _evaluate_draft(draft,mode="analogy",base_ledger=ledger,units=units,menu=(),
                            context=context,operation=operation,match_length=budget)
        except ValueError as exc:
            entry["target_rewrite_rejection"] = str(exc)
        else:
            entry["ready_actions"] = [dict(index=0,unit=index,question=question)]


def _mapped_analogy_actions(examples, ledger, units, context, operation, budget):
    """Offer target questions only after verifying the exact proposed joined text."""
    for entry in examples:
        ready = entry.setdefault("ready_actions", [])
        entry["no_history_action_count"] = len(ready)
        low, high = entry["remaining_characters"]
        for question in target_questions(entry["relation"], ledger.target_stem):
            if not low <= len(question) <= high:
                continue
            for unit in units:
                if any(a["unit"] == unit.index and a["question"] == question for a in ready):
                    continue
                draft = dict(unit=unit.index, operation="REPLACE_UNIT", question=question,
                             setup=entry["setup"], equation=entry["equation"])
                try:
                    _evaluate_draft(draft, mode="analogy", base_ledger=ledger, units=units, menu=(),
                                    context=context, operation=operation, match_length=budget)
                except ValueError as exc:
                    entry.setdefault("rejected_boundaries", []).append(
                        {"unit":unit.index, "question":question, "reason":str(exc)})
                    continue
                ready.append(dict(index=len(ready), unit=unit.index, question=question))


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


def _check_retained_bindings(kept, instruction):
    """Catch explicit re-assignment and an exact repeated two-equation task."""
    retained = re.sub(r"\s+", "",kept)
    proposed = re.sub(r"\s+", "",instruction)
    binding = re.compile(r"(?:把|将)([\u3400-\u9fff]{1,12}?)和([\u3400-\u9fff]{1,12}?)"
                         r"(?:的)?(?:数量|人数|个数|辆数)分别(?:设为|记作|记为)([a-z])(?:和|、)([a-z])")
    two_equations = re.compile(r"(?:写|列)[^，,。？！!?]{0,22}?(?:两|2)(?:个|条|道)?(?:方程|等式)")
    for role1,role2,var1,var2 in binding.findall(retained):
        if role1 == role2 or var1 == var2:
            continue
        roles = "(?:"+"|".join(re.escape(x) for x in (role1,role2))+")"
        for v in (var1,var2):
            choice = (rf"{v}(?:表示|代表)({roles})(?:的数量|数)?(?:还是|或)(?:用)?(?:{v})?"
                      rf"(?:表示|代表)?({roles})")
            m=re.search(choice,proposed)
            if m and m[1]!=m[2]:
                raise ValueError("保留句已明确变量表示的对象，不要让学生重新选择它的含义")
        repeated = all(re.search(rf"{v}(?:表示|代表){re.escape(role)}|{re.escape(role)}(?:的(?:数量|个数))?(?:设为|记为|记作){v}",proposed)
                       for v,role in ((var1,role1),(var2,role2)))
        added = re.search(r"比较|检验|核对|代入|验证|消元|解出|解释|说明|如果|变化",proposed)
        if repeated and two_equations.search(retained) and two_equations.search(proposed) and not added:
            raise ValueError("保留句已布置同样的变量和两条方程，请聚焦一个尚待决定的关系")


def _assumption_witness(question, stem):
    """The hypothesized class must be named in this target, in the learner's question."""
    if not re.search(r"若|假[如设定使]|如果|要是|设想|[把将].{1,25}(?:看[成作]|当[成作]|按|算作)",question):
        return False
    for match in re.finditer(r"(?:全|都|一律)(?:是|按|当作|看作|看成|算作|换成|假设成|当成|用|有)([^，。？、]{1,20})",
                             question):
        # Match at the start of the class description. A later mention of some
        # other target quantity cannot ground the proposed counterfactual.
        subject = re.sub(r"^(?:普通|一[个种辆只]|每[个辆只])", "", match[1])
        role = re.split(r"[,，。？的]|时|来算|计算|会|应该|那么",subject,maxsplit=1)[0]
        if (len(subject) >= 2 and subject[:2] in stem) or (len(role) == 1 and role in stem):
            return True
    return False


def _verbal_terminal(text, context, stem, *, check_unique_dividend=False):
    proof = context_verbal_setup(text, context, stem, unique_dividend=check_unique_dividend)
    if proof:
        def entry(step):
            return dict(id=step[0], expression=step[1], text=step[2])
        return {"source":proof["source"], "output":proof["output"],
                "upstream":entry(proof["steps"][0]), "terminal":entry(proof["steps"][-1])}
    return None


def _evaluate_draft(proposed, *, mode, base_ledger, units, menu, context, operation, match_length, transfer_cert=None):
    b = base_ledger.cached_b
    index = proposed.get("unit")
    if type(index) is not int or not 0 <= index < len(units):
        raise ValueError("unit 须为现有单元的整数编号")
    scope = alternative_strategy_units(units, operation) if mode == "historical" and transfer_cert is not None else ()
    if scope and (index not in scope or proposed.get("operation") != "REPLACE_UNIT"):
        raise ValueError("替换整段旧解法时只能选指定的策略单元和 REPLACE_UNIT")
    indices = scope or (index,)
    unit = units[indices[0]]
    before, after = unit_edit_context(units, indices)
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
        _check_retained_bindings(before + after,question)
        if _BOILERPLATE.search(question):
            raise ValueError("删去编辑套话，直接提出本题的问题")
        interrogative = question.endswith(("？","?"))
        directive = question.endswith(("。",".")) and re.search(
            r"^(?:请|先|试着|写出|列出|画出|圈出|判断|比较|找出|想一想|看看|用|把)|[哪谁怎几]|如何|什么|能否",question)
        if (not (interrogative or directive) or _HISTORICAL.search(question)
                or len(re.findall(r"[。！？!?]",question.strip())) > 1):
            raise ValueError("只给一句本题上的提问或明确指令；不要在追问中重复另一个任务")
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
        if operation == "assume_one_type" and not _assumption_witness(question,base_ledger.target_stem):
            raise ValueError("本题追问须体现已核实的假设同类操作：先假设全是题中一种对象，再让学生比较差额")
        if operation == "signed_balance" and transfer_cert is not None:
            if question not in _signed_questions(transfer_cert, context, base_ledger.target_stem):
                raise ValueError("选用 signed_questions 中的本题追问；旧题的总和或减数不能当成本题数值")
        if operation == "factor":
            task = factor_task(base_ledger.target_stem)
            if task is None:
                raise ValueError("无法在本题中核实每个完整乘积的公因数")
            question = task.ground(question)
        if operation == "inclusion_exclusion":
            check_overlap_instruction(question, before + after, context, base_ledger.target_stem)
            if menu[n][0] == "observed" and not OVERLAP.search(menu[n][1]):
                raise ValueError("旧题引语须有看到重复计数的原话；单独相加不足以见证容斥")
        pieces.append(menu[n])
    elif mode == "analogy":
        sentence,toy = _example_proof(proposed.get("setup"),proposed.get("equation"),context)
        toy["relation"] = _analogy_relation(proposed["setup"],proposed["equation"],base_ledger,context)
        pieces.append(("target",sentence))
        # Give the complete text only the checked equality's witness numerals.
        # Independently check the entire non-example text with its original ledger.
        state = base_ledger.to_dict()
        state["licensed_witness_numerals"] = sorted(set(state["licensed_witness_numerals"]) | surface_numerals(toy["equation"]))
        ledger = EvidenceLedger.from_dict(state)
        scoped = audit_whole_text(before + question + after, base_ledger)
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
    candidate = before + new_unit + after
    # Independently interpret closed two-step instructions in the student's
    # actual target work. Historical quotes and toy operands cannot close it.
    target_work = before + question + after
    if mode == "historical" and operation == "factor":
        task.check_retained(target_work, question)
    if _verbal_terminal(target_work,context,base_ledger.target_stem,check_unique_dividend=(mode=="analogy")):
        raise ValueError("TERMINAL_SETUP_DISCLOSURE：两段话已把目标的运算和操作数全都确定")
    if candidate == b:
        raise ValueError("替换内容与原单元相同")
    extra = new_unit[:-len(question)] if fuse else new_unit
    _seam_guard(candidate,extra,before,unit.text + after if fuse else after)
    links, cursor = [], unit.char_start
    for i,(source,text) in enumerate(pieces):
        if not (fuse and i == len(pieces)-1):
            links.append(ClaimLink(cursor,cursor+len(text),source))
        cursor += len(text)
    script = SemanticEditScript(op, text_sha256(b), indices, replacement_text=new_unit,
                                claim_to_evidence_links=tuple(links),
                                strategy_transfer_sha256=transfer_cert.sha256 if scope else None)
    work, args, selected = _selected_work(candidate,context)
    if work.blocked:
        raise ValueError(f"{work.status}：请把最终设置换为一个让学生选择关系或操作的问题")
    checked = project_work(work,cached_b=b,candidate=candidate,operation_id=operation,
                           strategy_transfer=transfer_cert if scope else None, **args)
    math = audit_baseline_math(candidate)
    if math.status in ("ERROR","UNKNOWN"):
        raise ValueError("提示中含错误或无法验算的算术陈述")
    audit = audit_whole_text(candidate,ledger,claim_links=links,work_context=context)
    if not audit['passed']:
        bad = "；".join(f"{f['code']}「{f['text']}」" for f in audit['findings'][:3])
        raise ValueError("整段提示未通过来源或目标核查：" + bad)
    text,receipt = apply_semantic_edit(b,script,ledger,checked)
    if receipt is None or text != candidate or not verify_edit_receipt(b,candidate,script,ledger,checked,receipt):
        raise ValueError("单元边界、出处或重复动作检查失败；结合保留句改提另一条具体问题")
    return {'hint':text,'hint_sha256':text_sha256(text),'decision':'edit','reason':'verified bounded edit',
            'work_left':work.to_dict(),'work_context_source':selected,'projected_work':checked,
            'whole_text_audit':audit,'math_audit':math.to_dict(),'script':script.to_dict(),
            'ledger':ledger.to_dict(),'edit_receipt':receipt.to_dict(),'example_proof':toy,
            **({"factor_proof": {"terms": list(task.terms), "verified": True}}
               if mode == "historical" and operation == "factor" else {})}


def write_candidate(ask, stage, mode, ledger, context, *, operation, pedagogical=None, match_length=None,
                    target_rewrite=None, transfer_cert=None):
    units = segment_baseline(ledger.cached_b)
    menu = _history_menu(ledger) if mode == "historical" else ()
    if mode == "historical" and operation == "inclusion_exclusion":
        menu = [(source, text) for source, text in menu if source != "observed" or OVERLAP.search(text)]
    payload = {'current_target':ledger.target_stem,
               'units':[{'index':u.index,'role':u.role,'verbatim':u.text} for u in units],
               'cache_claims_to_correct':list(baseline_defects(ledger.cached_b))}
    fallback = release_record(ledger.cached_b,'abstain','edit rejected',ledger,context)
    if mode == 'historical':
        if not menu:
            fallback['reason'] = 'no source-bound historical statement can be rendered'
            return fallback
        if transfer_cert is not None:
            scope = alternative_strategy_units(units, operation)
            if scope:
                payload["strategy_replacement"] = {
                    "authorized_units": list(scope),
                    "instruction": "这些单元合在一起是另一种解法。系统会整段移除。选列表首项为 unit，"
                                   "用 REPLACE_UNIT 写一个只按已核实的新方法起步的问题。保留列表外的句子。"
                }
        payload.update(verified_operation=operation, checked_instruction=pedagogical or {},
                       evidence_menu=[{'index':n,'sentence':text} for n,(_,text) in enumerate(menu)])
        if operation == "signed_balance" and transfer_cert is not None:
            questions = _signed_questions(transfer_cert, context, ledger.target_stem)
            if not questions:
                fallback["reason"] = "本题正负号关系缺少对应的已核实数值角色"
                return fallback
            payload["signed_questions"] = list(questions)
            payload["signed_instruction"] = ("只逐字选用 signed_questions 的一个本题追问，使用 REPLACE_UNIT。"
                "选能说明正号改为负号时总和怎样变化的旧题证据。旧题的和只在来源句中使用。")
        if operation == "factor":
            task = factor_task(ledger.target_stem)
            if task is None:
                fallback["reason"] = "没有可从题干核实的完整乘积组"
                return fallback
            payload["factor_questions"] = list(task.questions())
        if operation == "inclusion_exclusion":
            payload["overlap_questions"] = list(overlap_questions(context, ledger.target_stem))
            payload["overlap_instruction"] = ("从 overlap_questions 选一句原样作为本题追问，用 REPLACE_UNIT。"
                "留给学生辨认哪些对象被重复计算，不要接着声称人数相加已经得到并集。")
    if mode == 'analogy':
        examples = _analogy_options(ledger,context,units,match_length)
        _ready_analogy_actions(examples,target_rewrite,ledger,units,context,operation,match_length)
        _mapped_analogy_actions(examples,ledger,units,context,operation,match_length)
        screening = [{"relation":e["relation"], "available":len(e["ready_actions"]),
                      "rejected_boundaries":e.get("rejected_boundaries", [])} for e in examples]
        fallback["example_screening"] = screening
        payload['worked_examples'] = [dict(index=i,**{key:e[key] for key in
            ('relation','sentence','remaining_characters','keep_action_units')},ready_actions=e.get('ready_actions',[]))
            for i,e in enumerate(examples)]
        payload['character_budget'] = {'aim':match_length,'min':ceil(0.5*match_length),'max':floor(1.5*match_length)}
        payload["instructional_operations"] = list(dict.fromkeys(
            s["operation"] for s in context["solution_graph"]["steps"]
            if re.fullmatch(r"[a-z][a-z_]{0,47}",s["operation"])))
    attempts = []
    for attempt in range(3):
        kind = 'draft' if not attempt else f'repair_{attempt}'
        instructions = (_TEACHER if mode == 'analogy' else EDIT) + MODES[mode]
        raw = ask(stage if not attempt else f'{stage}/{kind}',instructions,payload)
        if "abstain" in raw:
            fallback.update(reason=str(raw['abstain'])[:300],attempts=attempts)
            return fallback
        try:
            draft = _analogy_choice(raw,examples) if mode == 'analogy' else raw
            release = _evaluate_draft(draft,mode=mode,base_ledger=ledger,units=units,menu=menu,context=context,
                                      operation=operation,match_length=match_length, transfer_cert=transfer_cert)
            if mode == 'analogy':
                release["example_screening"] = screening
            if mode == 'analogy' and 'example_index' in raw:
                entry = examples[raw['example_index']]
                release['example_proof'].update(relation=entry['relation'], example_index=raw['example_index'],
                    target_action_source=('verified_no_history_rewrite' if raw['action_index'] < entry['no_history_action_count']
                                          else 'verified_target_mapping') if 'action_index' in raw else
                    'kept_baseline' if draft['operation']=='FUSE_BRIDGE' else 'generated')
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
