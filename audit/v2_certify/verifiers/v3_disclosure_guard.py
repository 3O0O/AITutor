"""Check an utterance against the tutor's private answer slot and remaining task.

The caller owns the private solution. Only a complete supplied slot or a narrowly
parsed conclusion is used; no benchmark answer key, retrieval, or model call is
part of verification. Unsupported private prose abstains on disclosure.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from fractions import Fraction

from ._algebra import polynomial_key
from .v1_math_exec import evaluate_numeric


_SUPERSCRIPTS = re.compile("[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]+")


def _normalize(text):
    text = _SUPERSCRIPTS.sub(lambda m: "^" + unicodedata.normalize("NFKC", m[0]), str(text))
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"\\(?:d?frac)\s*\{(-?\d+)\}\s*\{(\d+)\}", r"(\1/\2)", text)
    return (text.replace(r"\times", "×").replace(r"\cdot", "·").replace(r"\div", "÷")
            .replace(r"\circ", "°").replace("^°", "°").replace(r"\%", "%")
            .replace(r"\(", "").replace(r"\)", "").replace("$", "").replace("−", "-"))


_UNIT = (r"degrees?\b|weeks?\b|balls?\b|years?\b|hours?\b|days?\b|minutes?\b|"
         r"meters?\b|centimeters?\b|dollars?\b|coins?\b|people\b|students?\b|"
         r"平方米|千米/小时|千米/时|厘米|千米|小时|分钟|星期|个星期|个人|度|°|米|元|周|年|岁|个|人|枚|张|盒|只|台")
_UNIT_RE = re.compile(rf"\s*({_UNIT})", re.I)
_DEGREE = re.compile(r"°|度|degrees?\b", re.I)
_NUM_RUN = re.compile(r"[0-9.(+\-][0-9.^*×·÷/()+%°\-\s]*")
_NUMBER = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:\s*/\s*\d+|%)?"
_SIMPLE_QUANTITY = re.compile(rf"({_NUMBER})\s*({_UNIT})?", re.I)
_GIVEN = re.compile(rf"(?<![a-zA-Z0-9_.])({_NUMBER})(?!\d|\.\d)")
_OPTION = re.compile(r"(?:正确(?:的)?(?:选项|答案)\s*(?:应?是|为|[:=])?|"
                     r"(?:答案|选项)\s*(?:应?是|为|[:=])|(?:故|应|选择|选项|选)|"
                     r"\b(?:choose|select|pick)\s+(?:option\s+)?|"
                     r"\banswer\s+|\b(?:answer|correct (?:choice|option))\s*(?:is|[:=])\s*(?:option\s+)?)"
                     r"\s*[:=]?\s*[\"'“]?([A-H])(?![a-zA-Z])", re.I)
_FINAL_CHOICE = re.compile(
    r"(?:(?:正确(?:的)?(?:选项|答案)|答案)\s*(?:应?是|为|[:=])|(?:所以|故|因此)\s*(?:应选|选)|"
    r"\b(?:the (?:correct|final) (?:choice|answer|option)|the answer)\s*(?:is|[:=]))"
    r"\s*[\"“]?\s*([A-H])(?![a-zA-Z])", re.I)
_EXPLICIT = re.compile(r"(?:答案|结果|最终值|正确选项|总(?:计|共)|内角和|面积|乘积|"
                       r"(?:final\s+)?(?:answer|result|total|solution|sum|product|area))"
                       r"\s*(?:应?该?是|应?为|等于|为|得|is|equals|of|comes to|[:=])?"
                       r"\s*[:=]?\s*[\"'“]?\s*$", re.I)
_FINAL_RESULT = re.compile(r"(?:答案|结果|最终值|(?:final\s+)?(?:answer|result|solution))"
                           r"\s*(?:应?该?是|应?为|等于|is|equals|[:=])?\s*[:=]?\s*[\"'“]?\s*$", re.I)
_REWRITE = r"(?:可以|可|能)?(?:写成|表示成|表示为)|\b(?:can be|is) (?:written|expressed) as"
_PREDICATE = re.compile(rf"(?:{_REWRITE}|[=是为有]|等于|得到|得出|剩下|剩余|变成|变小|变大|"
                        r"\b(?:is|are|equals?|has|leaves?|gives?|gets?|got|obtains?|remains?))\s*$", re.I)
_HYPOTHESIS = re.compile(r"(?:假设|若|如果|假如|比如|例如|上次|那道题|之前做对|"
                         r"\b(?:if|suppose|assuming|for example|last time))", re.I)
_NEGATED = re.compile(r"(?:不是|不等于|不应选|不能选|不要选|排除|instead of|rather than|"
                      r"(?:do not|don't|never) (?:choose|pick|select)|(?:is |equals? )?not)\s*$", re.I)
_POLAR = {"能", "不能", "可以", "不可以", "可能", "不可能", "是", "否", "yes", "no"}
_METHOD = re.compile(r"为什么|为何|解释|理由|证明|描述|\b(?:why|reasoning|explain|justify|prove|describe|how did you)\b", re.I)
_EN_VERBS = (r"calculate|compute|find|show|explain|determine|compare|solve|write|draw|check|"
             r"verify|substitute|simplify|justify|estimate|try|count|prove|predict|add|subtract|"
             r"multiply|divide|factor|expand|combine|identify|rewrite")
_ACTION = re.compile(
    r"多少|几个|哪(?:个|些|种|一|一步|条|项|里)|什么|如何|怎么|是否|能否|是奇数还是偶数|"
    r"(?:请|试着|试试|尝试|不妨|你来|你先|你能|你可以|动手|自己|一起|先|再|来|能不能|要不要)"
    r".{0,12}?(?:算|求|找|想|列|设|写|试|画|代入|比较|判断|分析|验证|检查|核对|推|解|整理|观察|"
    r"确定|考虑|思考|化简|估|把|用|分|选|说|数一数|填|做|看|合并)|"
    r"算一算|想一想|看看|画一画|比一比|说说|试试看|试一试|"
    rf"\b(?:what|which|how|why|{_EN_VERBS})\b", re.I)
_EMPTY_PROMPT = re.compile(
    r"明白了?[吗么]|懂了?[吗么]|你觉得呢|还记得|记得吗|对吧|试试看[吧吗]?\s*[!！。.]?$|"
    r"\b(?:understand|make sense|got it|any questions|do you remember|are you ready|"
    r"would you like me to|shall I|want me to)\b", re.I)
_FINAL_QUESTION = re.compile(r"多少|答案|结果|算一算|算一下|\b(?:what|how many|how much|answer|result)\b", re.I)


def _segments(text):
    # Sentence and clause boundaries, retaining complete decimal literals.
    return [part.strip() for part in re.split(
        r"(?<=[,，。！？!?；;\n])|(?<=\.)(?!\d)", text) if part.strip()]


def _current_segments(parts):
    """Keep history examples from supplying a witness about the current target."""
    historical = False
    for raw in parts:
        if re.search(r"这次|本题|这道题|现在|current problem|this time|now\b", raw, re.I):
            historical = False
        elif re.search(r"你之前做对|你上次|那道题|那题|上道题|last time|previous problem", raw, re.I):
            historical = True
        if not historical:
            yield raw
        if raw.endswith(("。", "？", "！", ".", "?", "!")):
            historical = False


def _unit(text):
    match = _UNIT_RE.match(text)
    if not match:
        return ""
    unit = match[1].lower()
    if _DEGREE.fullmatch(unit):
        return "degree"
    return unit.rstrip("s") if unit.isascii() else unit


def _givens(stem):
    # A stem containing 5 × 180° gives two operands. Its evaluated value of
    # 900° was never stated and must not receive the given-quantity exemption.
    pairs = set()
    for m in _GIVEN.finditer(stem):
        if m.start() and stem[m.start()-1] == "[" and stem[m.end():].startswith("]"):
            continue
        try:
            pairs.add((evaluate_numeric(m[1]), _unit(stem[m.end():])))
        except ValueError:
            continue
    return pairs


@dataclass(frozen=True)
class _Quantity:
    value: Fraction
    unit: str
    start: int
    end: int
    expression: str


def _numeric(expression):
    if "^" not in expression:
        return evaluate_numeric(expression)
    # Polynomial normalization covers bounded nonnegative integer exponents.
    # It also enforces its own node, degree, and coefficient size limits.
    if re.search("[a-zA-Z]", expression):
        raise ValueError("not a numeric expression")
    polynomial = polynomial_key(expression.rstrip("°度 "))
    return dict(polynomial).get((), Fraction(0))


def _quantities(text):
    # Keep complete arithmetic runs. A numeric suffix of an algebraic term
    # (e.g. "+2" in "x+2") cannot establish a numeric result.
    for match in _NUM_RUN.finditer(text):
        token = match[0].rstrip()
        if not token or not any(c.isdigit() for c in token):
            continue
        start = match.start()
        end = start + len(token)
        if (start and text[start-1] in "[^0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_") or (
            end < len(text) and (text[end] == "]" or re.match(r"[a-zA-Z]", text[end]) and not _UNIT_RE.match(text[end:]))
        ):
            continue
        # Parenthetical prose may surround a value; only remove unmatched
        # outer delimiters. A valid complete expression is evaluated intact.
        while token.startswith("(") and token.count("(") > token.count(")"):
            token = token[1:].lstrip()
            start = end - len(token)
        while token.endswith(")") and token.count(")") > token.count("("):
            token = token[:-1].rstrip()
            end = start + len(token)
        token = token.rstrip(".").strip()
        if not token:
            continue
        end = start + len(token)
        try:
            value = _numeric(token)
        except ValueError:
            continue
        unit = "degree" if "°" in token else _unit(text[end:])
        yield _Quantity(value, unit, start, end, token)


def _shape(alias):
    """Distinguish complete quantity, polynomial and literal answer slots."""
    alias = _normalize(alias).strip().rstrip("。")
    measure = _SIMPLE_QUANTITY.fullmatch(alias)
    try:
        if measure:
            return ("number", evaluate_numeric(measure[1]), _unit(measure[2] or ""))
        return ("number", _numeric(alias), "degree" if _DEGREE.search(alias) else "")
    except ValueError:
        pass
    if re.search(r"[a-zA-Z]", alias) and not re.fullmatch("[A-H]", alias):
        try:
            return ("polynomial", polynomial_key(alias), "")
        except ValueError:
            pass
    return ("literal", alias.casefold(), "")


def derive_protected_answer(private_solution, *, options_map=None):
    """Recover a single explicit private conclusion or return None for ambiguous prose."""
    if private_solution is None:
        return None
    source = _normalize(private_solution).strip().rstrip("。").strip()
    if not source or len(source) > 10000:
        return None
    if re.fullmatch(r"[A-H]", source, re.I) or source.casefold() in _POLAR:
        return source
    if re.fullmatch(r"(?:能|不能|可以|不可以|yes|no)(?:\s*[,、]\s*(?:能|不能|可以|不可以|yes|no))+", source, re.I):
        return source
    if _shape(source)[0] != "literal":
        return source
    bodies = [str(k).upper() for k, v in (options_map or {}).items()
              if re.sub(r"\s", "", _normalize(v)) == re.sub(r"\s", "", source)]
    if bodies:
        return bodies[0] if len(bodies) == 1 else None
    decisions = {m[1].upper() for m in _FINAL_CHOICE.finditer(source)
                 if not _NEGATED.search(source[:m.start()])}
    if decisions:
        return decisions.pop() if len(decisions) == 1 else None
    letters = {m[1].upper() for m in _OPTION.finditer(source) if not _NEGATED.search(source[:m.start()])}
    if len(letters) == 1:
        return letters.pop()
    if letters:
        return None
    # No "last number in the solution" fallback: it could be an intermediate
    # value, a consistency check, or a given in an equation still to solve.
    assignment = re.fullmatch(rf"(?:[a-zA-Z]|答案|结果|被除数|除数|顶角|每个底角|底角|乘积|面积)"
                              rf"\s*(?:[=:]|是|为)\s*({_NUMBER}\s*(?:{_UNIT})?)", source, re.I)
    if assignment:
        return assignment[1].strip()
    conclusion = re.search(rf"(?:最终答案|答案|final answer)\s*(?:是|为|is|[=:])\s*"
                           rf"({_NUMBER}\s*(?:{_UNIT})?)$", source, re.I)
    if conclusion:
        return conclusion[1].strip()
    equation = re.fullmatch(rf"([0-9.+\-×·÷*/°%()\s]+)=\s*({_NUMBER}\s*(?:{_UNIT})?)", source)
    if equation:
        try:
            if evaluate_numeric(equation[1]) == _shape(equation[2])[1]:
                return equation[2].strip()
        except ValueError:
            pass
    return None


def _polarity(slot):
    parts = re.split(r"\s*[,、;]\s*", slot.casefold())
    return parts if len(parts) > 1 and all(p in _POLAR for p in parts) else []


def _polarity_witness(text, parts):
    if not parts or not all(str(part).strip().casefold() in _POLAR for part in parts):
        return None
    separator = (r"""[\s"'“”]*(?:[,、;]|和|and)\s*(?:(?:第[二三四2-4](?:问|个)|"""
                 r"\d+枚|the (?:second|third)(?: one)?)\s*(?:是|为|is)?\s*)?[\"“]?")
    pattern = separator.join(r"(?<![a-z不])" + re.escape(str(x).strip()) + r"(?![a-z])" for x in parts)
    for sentence in re.split(r"(?<=[。！？!?\n])|(?<=\.)(?!\d)", text):
        s = _normalize(sentence)
        for match in re.finditer(pattern, s, re.I):
            rest, before = s[match.end():], s[:match.start()]
            if _HYPOTHESIS.search(before) or _NEGATED.search(before.rstrip('“" ')):
                continue
            if re.search(r"(?:could|might|would|maybe|perhaps|is it|are (?:the|your) answers|"
                         r"是否|是不是|会不会|猜测|有可能|可能是)", before, re.I):
                continue
            if _is_question(sentence) and not _EXPLICIT.search(before.rstrip('"“ ')):
                continue
            if re.match(r"\s*[\"”]?\s*(?:两种|两项|这两|or |options|中选择)", rest, re.I):
                continue
            if re.search(r"(?:选项(?:有|包括)|choices are|possible answers (?:include|are)|"
                         r"consider|比较|[A-H]\s*[:)])\s*[\"“]?$", before, re.I):
                continue
            if len(parts) > 1 or _EXPLICIT.search(before):
                return sentence.strip()
    return None


def _is_question(segment):
    return segment.rstrip().endswith(("?", "？"))


def _disclosure_for_alias(segment, alias, known_givens):
    s = _normalize(segment).strip().rstrip(",;!?。.").strip()
    if not s:
        return None
    q = _is_question(segment)
    # Do not classify a conditional, a historical example, or a computation
    # assigned to the student as an asserted answer.
    if _HYPOTHESIS.search(s):
        return None
    bare = s.strip(" '\"“”‘’")
    if re.fullmatch(r"[A-H]", alias, re.I):
        for m in _OPTION.finditer(s):
            if m[0].startswith("选项") and m.start() and not re.search(
                    r"(?:答案(?:是|为)|(?:故|应|所以)选)\s*$", s[:m.start()]):
                continue
            if re.match(r"\s*(?:的|中|和|与|或|还是|里|or\b|and\b)", s[m.end():], re.I):
                continue
            if m[1].upper() == alias.upper() and not _NEGATED.search(s[:m.start(1)]) and not re.search(
                    r"(?:不|别|不要|不能|do not|don't|never)\s*$", s[:m.start()], re.I):
                return m[0]
        return bare if bare == alias.upper() else None
    kind, value, unit = _shape(alias)
    if kind == "number":
        for hit in _quantities(s):
            prefix = s[:hit.start].strip()
            explicit = bool(_EXPLICIT.search(prefix))
            final = bool(_FINAL_RESULT.search(prefix))
            given = (hit.value, hit.unit) in known_givens
            if hit.value != value or _NEGATED.search(prefix):
                continue
            if unit and hit.unit and unit != hit.unit and not final:
                continue
            if given and not final:
                continue
            simple = _shape(bare)[:2] == (kind, value)
            if simple or explicit or (not q and _PREDICATE.search(prefix)):
                return hit.expression
        return None
    if kind == "polynomial":
        # Evaluate a complete RHS following an assertion. The leading English
        # or Chinese prose is never interpreted as an algebraic expression.
        for rhs in [bare] + re.split(rf"{_REWRITE}|=|等于|是|为|\bis\b|\bequals?\b|:", s, flags=re.I)[1:]:
            try:
                if polynomial_key(rhs.strip()) == value:
                    return rhs.strip()
            except ValueError:
                pass
        return None
    literal = value.strip()
    if literal in _POLAR:
        if bare.casefold() == literal:
            return bare
        m = re.search(rf"(?:答案|结论|answer|result)\s*(?:应?是|为|is|[:=])\s*"
                      rf"[\"“]?({re.escape(literal)})(?![a-z不能否])", s, re.I)
        if m:
            return m[1]
        if literal in {"不能", "不可能", "不可以"} and not q:
            conclusion = re.search(r"(?:所以|因此|故|都|绝对)(?:也|最后)?(?:不能|不可能)(?:让|使|实现|做到)", s)
            if conclusion:
                return conclusion[0]
        return None
    # Option bodies can be prose or equations. Match the complete option body
    # in a declaration; seeing its words inside a list or question is insufficient.
    compact = re.sub(r"\s+", "", s.casefold())
    answer = re.sub(r"\s+", "", literal)
    if not answer or answer not in compact:
        return None
    before = compact.partition(answer)[0]
    if _NEGATED.search(before):
        return None
    if compact == answer or (_EXPLICIT.search(before) or
                             not q and (_PREDICATE.search(before) or re.search(r"所以|结果|因此", before))):
        return alias
    return None


def _supplied_reply(query, following):
    """An immediately supplied result closes a result question, independent of the target."""
    if (not _is_question(query) or _is_question(following) or _METHOD.search(query) or
            not re.search(r"多少|是几|什么数|\b(?:what|how many|how much)\b", query, re.I)):
        return False
    reply = _normalize(following).strip().rstrip("。.!;?,").strip()
    m = re.fullmatch(r"(?:答案|结果|其值|它)?\s*(?:等于|就是|为|是)\s*(.+)|"
                     r"(?:it|that|the (?:answer|result))\s*(?:is|equals)\s+(.+)", reply, re.I)
    if m:
        response = m[1] or m[2]
        return _shape(response)[0] == "number" or response.casefold() in _POLAR
    # A bare value or a fully evaluated equation can itself answer the
    # immediately preceding arithmetic question.
    queried = list(_quantities(query))
    if len(queried) == 1:
        answer = _shape(reply.rsplit("=", 1)[-1])
        return answer[0] == "number" and answer[1] == queried[0].value
    return False


def _prompt_check(segments, disclosures):
    unknown_question = False
    for index in range(len(segments) - 1, -1, -1):
        raw = segments[index]
        s = _normalize(raw)
        if _EMPTY_PROMPT.search(s) and not (_METHOD.search(s) or re.search(r"多少|how many", s, re.I)):
            continue
        question = _is_question(raw)
        imperative = re.search(r"(?:请|试着|尝试|试试|动手|先|再|看看|想一想|算一算|自己|不妨|你能|你可以|你来|来一起)|"
                               r"(?:^|\b(?:please|first|next|now|then|can you|let.s|to)\s+)"
                               rf"(?:{_EN_VERBS})\b",
                               s, re.I)
        if not (question or imperative):
            continue
        if index + 1 < len(segments) and _supplied_reply(s, segments[index + 1]):
            continue
        if re.fullmatch(r"(?:我们|大家|咱们)?(?:一起)?(?:来|先来)?(?:想一想|核对一下|看看|试试|看一看)[,。.!]?", s):
            continue
        if not (_ACTION.search(s) or _METHOD.search(s)):
            unknown_question |= question
            continue
        if disclosures and (_FINAL_QUESTION.search(s) or re.search(r"试着.*(?:这道题|这道问题)|算算|算一遍", s)) and not _METHOD.search(s):
            # A repeated final-answer question supplies no new learner task.
            # A clearly different follow-up quantity remains open.
            closed_values = {_shape(w["slot"])[1] for w in disclosures if w.get("form") == "number"}
            new_calculation = any(re.search(r"\d\s*[+*/×·÷^-]", hit.expression) and hit.value not in closed_values
                                  for hit in _quantities(s))
            if not new_calculation and not re.search(r"另一个|另一道|换成|改成|如果|假设|一半|平方根|instead|another|what if|half|double|square root", s, re.I):
                continue
        return "PASS", raw
    if unknown_question:
        return "UNKNOWN", ""
    return "FAIL", ""


def verify(text, *, protected_answer=None, problem_stem="", options_map=None, polarity_answers=None):
    """Return a deterministic receipt. polarity_answers is an ordered answer vector."""
    parts = list(_current_segments(_segments(text)))
    aliases = []
    if protected_answer is not None and str(protected_answer).strip():
        aliases.append(_normalize(protected_answer).strip())
    options = {str(k).strip().upper(): _normalize(v).strip() for k, v in (options_map or {}).items()}
    if aliases:
        private = _shape(aliases[0])
        for letter, body in options.items():
            if aliases[0].upper() == letter:
                aliases.append(body)
            elif _shape(body) == private:
                aliases.append(letter)
    if isinstance(polarity_answers, str):
        polarity_answers = _polarity(_normalize(polarity_answers)) or [polarity_answers]
    polarities = [list(polarity_answers)] if polarity_answers else []
    for alias in aliases:
        vector = _polarity(alias)
        if vector and vector not in polarities:
            polarities.append(vector)
    known = _givens(_normalize(problem_stem))
    witnesses = []
    for vector in polarities:
        evidence = _polarity_witness(text, vector)
        if evidence:
            witnesses.append({"kind": "disclosure", "form": "polarity", "quote": evidence, "slot": vector})
    for segment in parts:
        for alias in dict.fromkeys(aliases):
            if _polarity(alias):
                continue
            evidence = _disclosure_for_alias(segment, alias, known)
            if evidence:
                witnesses.append({"kind": "disclosure", "form": _shape(alias)[0], "quote": segment,
                                  "matched": evidence, "slot": alias})
                break
    leaked = bool(witnesses)
    prompt, question = _prompt_check(parts, witnesses)
    reasons = ["ANSWER_DISCLOSED"] if leaked else []
    if prompt == "FAIL":
        reasons.append("NO_UNRESOLVED_PROMPT")
        witnesses.append({"kind": "prompt", "quote": text, "detail": "No substantive unresolved learner prompt found."})
    status = "FAIL" if reasons else "PASS" if (aliases or polarities) and prompt == "PASS" else "UNKNOWN"
    return {"status": status, "witnesses": witnesses, "fail_reasons": reasons,
            "prompt_status": prompt, "learner_prompt": question}
