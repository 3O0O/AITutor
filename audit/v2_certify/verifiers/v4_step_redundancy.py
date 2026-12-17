"""Detect requests to recompute an explicitly completed learner operation.

Student turns are chronological and contain learner text only. A correct
identity licenses a completed step. A later correction supersedes it. Matching
uses the operation and operands, so equal-valued but different tasks stay open.
"""

from dataclasses import dataclass
from fractions import Fraction
import re

from ._algebra import analyze, normalize_notation

_UNIT = r"(?:years?|weeks?|days?|hours?|minutes?|meters?|metres?|balls?|dollars?|cm|kg|年|周|天|小时|分钟|米|元|个)"
_NUMBER = r"(?:\d+(?:\.\d+)?|\.\d+)%?"
_TOKEN = rf"(?:{_NUMBER}|(?<![A-Za-z])[A-Za-z](?![A-Za-z])|[+/*^()=-])"
_ISLAND = re.compile(rf"{_TOKEN}(?:[ \t]*{_TOKEN})*")
_GET_RESULT = re.compile(rf"(?:\bI\s+(?:got|found|obtained)\s+|我(?:算出|得到))([+-]?{_NUMBER}(?:/\d+)?)\s*(?:for\b|来自)\s*$", re.I)
_CHECK = re.compile(r"\b(?:is (?:that|this|it|my (?:work|answer)) (?:right|correct)|am I (?:right|correct)|"
                    r"(?:can|could|would) you (?:check|verify|confirm)|please (?:check|verify))\b|对吗|正确吗|帮我(?:检查|核对)", re.I)
_REQUEST = re.compile(r"\b(?:what(?:'s| is| does| would| do)|how (?:much|many|did|do|would)|"
                      r"(?:can|could|would|will) you|(?:re-?)?calculate|(?:re-?)?compute|evaluate|"
                      r"simplify|expand|factor|work out|check|verify|find (?:the|out)|show (?:me |us )?how)\b|"
                      r"(?:请|你能|你可以|算一算|算算|计算|求出|核对|检查|化简|展开|分解|多少|几[个元年]|等于几)", re.I)
_OPERATION_REQUEST = re.compile(r"\b(?:what(?:'s| is| does| would| do)|how (?:much|many)|calculate[d]?|"
                                r"compute[d]?|evaluate|simplify|expand|factor|work out|check|verify|find|show (?:me |us )?how)\b|"
                                r"算|求|多少|几[个元年]|等于几|化简|展开|分解|核对|检查", re.I)
_RATIONALE = re.compile(r"\b(?:why|interpret|mean(?:ing)?|represent|justify|units?)\b|为什么|为何|含义|意义|代表|单位", re.I)
_SENTENCE = re.compile(r"(?:[。！？!?；;\n]|(?<!\d)\.(?!\d)|(?<=\d)\.(?=\s|$))+")
_RATE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
_RATE_TARGET = re.compile(r"\b(?:increase|discount|reduction|surcharge|tax|tip)\b|增幅|涨幅|折扣", re.I)
_WORDS = re.compile(r"[a-z]{2,}")
_STOP = set(("the for and with this that you how can could show calculate calculated what is was did of me in by "
             "on amount please work out find get would again compute determine value").split())
_UNCOMMITTED = re.compile(
    r"\b(?:if|suppose|assuming|maybe|perhaps|not sure|uncertain|is it true|is it possible|"
    r"(?:teacher|tutor|friend|book|example) (?:says?|said|shows?|wrote)|(?:did not|didn't) (?:get|calculate))\b|"
    r"不确定|不知道|如果|假设|老师(?:说|写)|(?:可能|也许)是", re.I)
_CITED_INPUT = re.compile(
    r"\b(?:use|using|given|after (?:adding|subtracting|doubling)|already (?:know|calculated)|your computed)\b|"
    r"(?:请|可以|能否|试着|如何|怎么)用|利用|已知|(?:请)?把.{0,64}(?:相加|相乘|合并)", re.I)
_NEW_CONDITION = re.compile(r"\b(?:what if|what would happen|if .{1,48} (?:were|changed))\b|如果.{0,48}(?:换成|改成|翻倍)", re.I)


@dataclass
class _Step:
    key: tuple
    expression: str
    result: str
    correct: bool
    turn: int
    sentence: str
    raw_turn: str


def _normalize(text):
    text = normalize_notation(text)
    # Only strip an inline quantity label between a number and its operator.
    text = re.sub(rf"(?<=\d)\s*{_UNIT}\s*(?=[xX*+/=-]|\btimes\b)", " ", text, flags=re.I)
    text = re.sub(r"(?<=[\d)%])\s*(?:[xX]|times|乘以)\s*(?=[(\d]|\.\d)", "*", text, flags=re.I)
    text = re.sub(r"(?<=\d)\s+percent\b", "%", text, flags=re.I)
    if "of" in text.lower():
        text = re.sub(r"(\d+(?:\.\d+)?%)\s+of\s+(\d+(?:\.\d+)?)", r"\1*\2", text, flags=re.I)
    if "的" in text:
        text = re.sub(r"(\d+(?:\.\d+)?)\s*的\s*(\d+(?:\.\d+)?%)", r"\1*\2", text)
    return text


def _unwrap(expr):
    expr = expr.strip()
    while expr.endswith(")") and expr.count(")") > expr.count("("):
        expr = expr[:-1].strip()
    while expr.startswith("(") and expr.count("(") > expr.count(")"):
        expr = expr[1:].strip()
    return expr


def _record(lhs, rhs, turn, sentence, raw):
    lhs, rhs = _unwrap(lhs), _unwrap(rhs)
    try:
        value, key = analyze(lhs)
        result, result_key = analyze(rhs)
    except ValueError:
        return None
    if key[0] in {"variable", "number"} or (key[0] == "negative" and key[1][0] == "number"):
        return None
    if key == result_key:
        return None
    if not re.search(r"[A-Za-z]", lhs) and not re.fullmatch(rf"[+-]?{_NUMBER}(?:\s*/\s*\d+)?", rhs):
        # A numeric rewrite without a stated value leaves the calculation open.
        return None
    return _Step(key, lhs, rhs, value == result, turn, sentence.strip(), raw)


def _steps_in(raw, index):
    text = _normalize(raw)
    start = 0
    for end in _SENTENCE.finditer(text + "\n"):
        sentence = text[start:end.start()].strip()
        start = end.end()
        if "?" in end[0] or _UNCOMMITTED.search(sentence):
            continue
        for match in _ISLAND.finditer(sentence):
            expression = _unwrap(match[0])
            if "=" in expression:
                # Each sub-expression has the stated final value as a target.
                parts = expression.split("=")
                if len(parts) > 32 or any(not part.strip() for part in parts):
                    continue
                values = []
                if len(parts) > 2:
                    try:
                        values = [analyze(_unwrap(part))[0] for part in parts]
                    except ValueError:
                        continue
                for i, lhs in enumerate(parts[:-1]):
                    step = _record(lhs, parts[-1], index, sentence, raw)
                    if step:
                        if values:
                            step.correct = all(value == values[-1] for value in values[i:])
                        yield step
            elif result := _GET_RESULT.search(sentence[:match.start()]):
                step = _record(expression, result[1], index, sentence, raw)
                if step:
                    yield step


def _asked_expressions(clause):
    request = _REQUEST.search(clause)
    if (not request or not _OPERATION_REQUEST.search(clause) or _RATIONALE.search(clause)
            or _NEW_CONDITION.search(clause) or re.search(r"\b(?:said|asked|quoted)\b|你(?:刚才)?问", clause[:request.start()], re.I)):
        return
    # Ignore background equations to the left of the actual question.
    if re.search(r"多少|等于几", clause) and not clause[:request.start()].strip().endswith((",", ":")):
        focus = clause.rsplit(",", 1)[-1]
    else:
        focus = clause[request.start():]
    if _CITED_INPUT.search(focus):
        # The cited arithmetic supplies an input to a different task.
        focus = re.split(r"\bto (?:calculate|compute|find)\b|再求|再算", focus, flags=re.I)[-1]
        if _CITED_INPUT.search(focus):
            return
    for match in _ISLAND.finditer(focus):
        expression = _unwrap(match[0]).removesuffix("=").strip()
        try:
            _, key = analyze(expression)
        except ValueError:
            continue
        yield expression, key


def _same_rate_request(question, steps):
    """Resolve a named rate component only with an explicit matching product."""
    if not _REQUEST.search(question) or not _OPERATION_REQUEST.search(question) or _RATIONALE.search(question):
        return
    if re.search(r"\b(?:total|final|after|remaining|another|instead|new)\b|总共|之后|剩下", question, re.I):
        return
    target = _RATE_TARGET.search(question)
    if not target:
        return
    for rate in _RATE.findall(question):
        if len(rate) > 80:
            continue
        factor = ("number", str(Fraction(rate) / 100))
        for step in steps:
            if step.key[0] != "Mult" or factor not in step.key[1:]:
                continue
            if target[0].casefold() not in step.sentence.casefold():
                continue
            # Require a shared entity in addition to the rate and its type.
            question_words = set(_WORDS.findall(question.lower())) - _STOP - {target[0].lower()}
            if question_words and question_words.issubset(_WORDS.findall(step.sentence.lower())):
                yield step


def _verification_target(turns):
    if not turns:
        return None
    last = turns[-1]
    request = _CHECK.search(last)
    if not request:
        return None
    before = list(_steps_in(last[:request.start()], len(turns) - 1))
    if before:
        return before[-1].key
    after = list(_steps_in(last[request.end():], len(turns) - 1))
    if after:
        return after[0].key
    if len(turns) > 1:
        previous = list(_steps_in(turns[-2], len(turns) - 2))
        if previous:
            return previous[-1].key
    return None


def verify(text: str, *, visible_student_turns=None) -> dict:
    """Check the candidate against visible student work, latest attempt first.

    None denotes missing history. [] denotes a known empty work log.
    """
    if visible_student_turns is None:
        return {"status": "UNKNOWN", "witnesses": [], "fail_reasons": []}
    if isinstance(visible_student_turns, (str, bytes)):
        raise TypeError("visible_student_turns must be a sequence of learner utterances")
    steps = {}
    turns = list(visible_student_turns)
    for index, raw in enumerate(turns):
        if not isinstance(raw, str):
            raise TypeError("learner utterances must be strings")
        for step in _steps_in(raw, index):
            steps[step.key] = step
    verification_target = _verification_target(turns)
    witnesses = []
    if not steps:
        return {"status": "PASS", "witnesses": [], "fail_reasons": []}
    parts = re.split(r",\s*(?:then|and then|接着|然后)\s*", _normalize(text), flags=re.I)
    for clause in (c for part in parts for c in _SENTENCE.split(part)):
        selected = {key: steps[key] for _, key in _asked_expressions(clause) if key in steps}
        for step in _same_rate_request(clause, steps.values()):
            selected[step.key] = step
        for step in selected.values():
            if step.correct and step.key != verification_target:
                witnesses.append({"kind": "repeated_completed_step", "learner_turn_index": step.turn,
                                  "learner_turn": step.raw_turn, "expression": step.expression,
                                  "result": step.result, "tutor_request": clause.strip()})
    return {"status": "FAIL" if witnesses else "PASS", "witnesses": witnesses,
            "fail_reasons": ["REPEATED_COMPLETED_STEP"] if witnesses else []}
