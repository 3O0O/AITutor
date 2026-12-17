"""Ground arithmetic instructions in the operands of a trusted solution graph.

Public labels and units identify givens. Operator words and explicit operand
roles identify the computation; a wh-word in place of an operand leaves it
open. An intermediate is available only after its own operation was supplied.
"""
import ast
from dataclasses import dataclass, replace
from fractions import Fraction
import operator
import re
import unicodedata

from .ir import SolutionGraph


_OPERATIONS = {
    ast.Add: (operator.add, r"(?:加上|加|\+)", "加数", "加数", "和"),
    ast.Sub: (operator.sub, r"(?:减去|减掉|减|[−-])", "被减数", "减数", "差"),
    ast.Mult: (operator.mul, r"(?:乘以|乘上|乘|[×*])", "被乘数", "乘数", "积"),
    ast.Div: (operator.truediv, r"(?:除以|[÷/])", "被除数", "除数", "商"),
}
_MOD = r"(?:(?:刚才|刚|已|你|所|先|求得|求出|得到|算出|算得|的|这个|该|上述|上一步|带单位|哪一个|哪个|哪项|两人(?:之间)?的?)){0,10}"
_AS = r"(?:作为|作|当作|用作|设为|是|为)"
_GLOSS = r"(?:\([^()，。！？]{1,18}\))?"
_BRANCH = re.compile(r"还是|或者|或是|另(?:外|一)|分别选择|哪两")
_PUNCT = r"[，,。；;！？!?\n]"
# A determinate adjective inside a grounded quantity phrase preserves its
# referent. Interrogatives and unbound demonstratives do not identify a given.
_DEFINITE = r"(?:(?:这|那)(?:一)?(?:段|个|项|份|条|笔)|该)?"


def _one(patterns):
    return "(?:" + "|".join(sorted(set(patterns), key=lambda p: (-len(p),p))) + ")"


def _clean(text):
    return unicodedata.normalize("NFKC", text).replace("$", "")


_EXAMPLE = re.compile(r"(?:旧题(?:\[[^\]]+\])?|在之前的\[[^\]]+\]题中|你上次写道)"
                      r"[^。！？!?\n]{0,256}?(?:[。！？!?]|(?=回到本题|现在|而本题)|$)")


def _target_surface(text):
    # Keep a map back to the actual bytes' code-point offsets, including when
    # NFKC expands a glyph or converts full-width punctuation in the finding.
    chars, offsets = [], []
    for index, char in enumerate(text):
        normalized = _clean(char)
        chars.append(normalized)
        offsets.extend([index] * len(normalized))
    scoped = _EXAMPLE.sub(lambda m: " " * len(m[0]), "".join(chars))
    return scoped, offsets


@dataclass(frozen=True)
class _Quantity:
    value: Fraction
    words: str
    unit: str = ""
    end: int = 0
    steps: tuple = ()


def _given(name, literal, stem):
    digit = r"(?<![\d.])" + re.escape(str(literal)) + r"(?![\d.])"
    units, roles = set(), set()
    for clause in re.split(_PUNCT, stem):
        for m in re.finditer(digit, clause):
            suffix = re.match(r"([\u3400-\u9fff/%]{1,12})$", clause[m.end():].strip())
            if suffix:
                units.add(suffix[1])
            label = re.sub(r"(?:等于|为|是|有|长|共|计)$", "", clause[:m.start()].strip())
            if re.fullmatch(r"[\u3400-\u9fff]{2,20}", label):
                if len(re.findall(re.escape(label) + r"(?:等于|为|是|有|长|共|计)?\s*[+-]?\d", stem)) != 1:
                    continue
                roles.add(re.escape(label).replace("的", r"的?" + _DEFINITE))
                # Public distance/separation can be named by its starting role.
                # Both its role and its measurement must occur in the same clause.
                if (re.search(r"相距|相隔|距离|间距|路程", label) and
                        len(re.findall(r"(?:相距|相隔|距离|间距|路程)(?:等于|为|是|有|长|共|计)?\d", stem)) == 1):
                    distance = re.search(r"相距|相隔|距离|间距|路程", label)[0]
                    if re.search(r"初始|起初|开始|最初|原来|原先", label):
                        roles.add(r"(?:(?:两者|两人|两地)的?)?(?:初始|起始|起初|开始时|最初|原来|原先)"
                                  r"(?:两者|两人|两地)?的?(?:相距|相隔|距离|路程差|间距)"
                                  r"(?:的?" + _DEFINITE + r"(?:距离|量|数值))?")
                    roles.add(re.escape(distance) + "的" + _DEFINITE + r"(?:距离|量|数值)")
    unit = next(iter(units)) if len(units) == 1 else ""
    suffix = r"(?:\(" + re.escape(unit) + r"\)|" + re.escape(unit) + r")?" if unit else ""
    words = [digit + suffix, *roles]
    if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)",stem,re.ASCII):
        words.append(r"(?<![a-zA-Z_])"+re.escape(name)+r"(?![a-zA-Z_])")
    return _Quantity(Fraction(str(literal)), _one(words), unit)


def _result_aliases(graph, output, action, left, right):
    term = _OPERATIONS[action][-1]
    aliases = {"两者之"+term, "所得的"+term, "这两者的"+term, "这个"+term, "两数之"+term}
    if left.unit and left.unit == right.unit and action is ast.Sub:
        if "/" in left.unit or "每" in left.unit:
            aliases.update(("相对速度","速率差","速度差","速度之差","速差","净速率"))
    # Human names of intermediates can be supplied by trusted verbal cues
    # on consumers. Extract the operand following the actual operator.
    for step in graph.steps:
        if output not in step.inputs:
            continue
        for cue in step.cues:
            m = re.search(r"(?:除以|乘以|加上|减去)([\u3400-\u9fff]{2,16})$",cue)
            if m:
                try:
                    expr = ast.parse(step.expression, mode="eval").body
                except (ValueError,SyntaxError):
                    continue
                if isinstance(expr,ast.BinOp) and isinstance(expr.right,ast.Name) and expr.right.id == output:
                    aliases.add(m[1])
    return _one(re.escape(s) for s in aliases)


def _operation_match(text, action, left, right):
    _, verb, left_role, right_role, _ = _OPERATIONS[action]
    lhs, rhs = left.words, right.words
    def phrasing(a, b):
        direct = a + _GLOSS + r"(?:去|来)?" + verb + _MOD + b
        roles = a + _GLOSS + _AS + left_role
        # The complement can follow an explicitly bound left operand in the
        # next clause, or both operand roles can be named in parallel.
        connector = r"[，,、；;]\s*(?:再|并|然后|用|直接|把|将){0,3}"
        return (direct, roles + connector + verb + _MOD + b,
                roles + connector + _MOD + b + _GLOSS + _AS + right_role)
    variants = list(phrasing(lhs,rhs))
    variants.append(rhs + _GLOSS + _AS + right_role + r"[，,、；;]\s*(?:再|把|将){0,2}" +
                    _MOD + lhs + _GLOSS + _AS + left_role)
    if action in (ast.Add,ast.Mult):
        variants.extend(phrasing(rhs,lhs))
    if action is ast.Div:
        variants.extend((r"用" + rhs + r"(?:来|去)?除(?!以)" + lhs,
                         lhs + _GLOSS + _AS + r"分子[，,、；;]\s*(?:把|将)?" +
                         _MOD + rhs + _GLOSS + _AS + "分母"))
    for m in re.finditer(_one(variants), text):
        # Instructions explicitly disallowing an operation, or asking the
        # student to choose between operators, do not determine the step.
        prior = re.split(_PUNCT, text[:m.start()])[-1]
        after = re.split(_PUNCT,text[m.end():])[0]
        if not re.search(r"不要|勿|不能|不可|避免", prior) and not _BRANCH.search(prior + after):
            return m


def _unique_quotient(text, left, right, facts, graph):
    if _BRANCH.search(text):
        return None
    unknown = r"(?:哪(?:个|一[个项])|什么)(?:数|量)(?![字列组对])"
    if left.unit and all(f.unit for f in facts.values()) and sum(
            f.unit == left.unit for f in facts.values()) == 1:
        m = re.search(unknown + r"(?:去|来)?除以" + _MOD + right.words, text)
        if m:
            return m
    if len(graph.steps) == 2:
        lhs = left.words + _GLOSS
        return re.search(lhs + r"(?:去|来)?除以" + unknown + "|" + lhs + _AS + r"被除数"
                         + r"[^。！？;]{0,35}(?:除数.{0,7}(?:哪|什么)|除以?的那[个项](?:数|量))", text)


def verbal_setup(graph, facts, stem, text, answers=None, *, unique_dividend=False):
    """Return the source-grounded ordered step evidence for one closed output."""
    if not stem or not isinstance(facts, dict) or len(graph.steps)>96 or len(stem)+len(text)>24000:
        return None
    public = _clean(stem)
    surface, positions = _target_surface(text)
    known = {}
    for name, value in facts.items():
        try:
            known[name] = _given(name, value, public)
        except (ValueError, TypeError, ZeroDivisionError):
            continue
    initial = known.copy()
    step_spans = {}
    # Evidence order is determined by dependency and text offsets, irrespective
    # of the order in which the producer enumerated independent graph nodes.
    for _ in range(len(graph.steps)):
        progress = False
        for step in graph.steps:
            if step.output in known or any(k not in known for k in step.inputs):
                continue
            try:
                expr = ast.parse(step.expression,mode="eval").body
            except (ValueError,SyntaxError):
                continue
            if not isinstance(expr,ast.BinOp) or type(expr.op) not in _OPERATIONS:
                continue
            if not all(isinstance(n,ast.Name) and n.id in known for n in (expr.left,expr.right)):
                continue
            left, right = known[expr.left.id], known[expr.right.id]
            deps = [known[k] for k in dict.fromkeys((*step.inputs,expr.left.id,expr.right.id))]
            offset = max(q.end for q in deps)
            tail = surface[offset:]
            if sum(bool(q.steps) for q in known.values()) == 1:
                # Only one already-prescribed intermediate can be "the result
                # of the preceding step". A bare unspecified divisor stays open.
                referent = r"(?:上一步|刚才|刚)(?:算出|求出|得到)?的(?:结果|差值|数值)"
                if left.steps:
                    left = replace(left, words=_one((left.words,referent)))
                if right.steps:
                    right = replace(right, words=_one((right.words,referent)))
            action = type(expr.op)
            match = _operation_match(tail, action, left, right)
            if not match and unique_dividend and action is ast.Div and right.steps:
                match = _unique_quotient(tail, left, right, initial, graph)
            if not match:
                continue
            try:
                value = _OPERATIONS[action][0](left.value, right.value)
            except ZeroDivisionError:
                continue
            contributing = tuple(dict.fromkeys(ev for q in deps for ev in q.steps))
            start = positions[offset + match.start()]
            end = positions[offset + match.end() - 1] + 1
            step_spans[step.id] = (start, end)
            evidence = (*contributing, (step.id, step.expression, text[start:end]))
            if step.output in graph.requested_outputs:
                values = (answers or {}).get(step.output)
                if values is not None:
                    values = values if isinstance(values,(list,tuple)) else [values]
                    if not any(str(value) == str(v) for v in values):
                        continue
                return {"output":step.output, "steps":evidence, "span":(start,end), "step_spans":step_spans}
            words = _result_aliases(graph,step.output,action,left,right)
            known[step.output] = _Quantity(value,words,end=offset+match.end(),steps=evidence)
            progress = True
        if not progress:
            break
    return None


def context_verbal_setup(text, context, stem, *, unique_dividend=False):
    for path in (context, *context.get("additional_paths", ())):
        if path.get("coverage_complete"):
            proof = verbal_setup(SolutionGraph.from_dict(path["solution_graph"]),path["public_facts"],
                                 stem,text,path.get("protected_answers"),unique_dividend=unique_dividend)
            if proof:
                return {**proof, "source":path.get("source", "solution_graph")}
    return None
