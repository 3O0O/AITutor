"""Check explicit numeric comparisons using exact rational arithmetic.

A false link in a comparison chain suffices to falsify the chain. Only closed
numeric expressions can supply evidence. Geometry labels, variables, questions
and conditional premises are outside this grammar. A PASS covers the checked
claims; when there is no checked claim the result is UNKNOWN.
"""

from __future__ import annotations

import ast
import operator
import re
import unicodedata
from fractions import Fraction


_TRANSLATE = str.maketrans({"−": "-", "×": "*", "·": "*", "÷": "/", "⁄": "/",
                            "≤": "<=", "≥": ">=", "≠": "!="})
_WORD_OPERATORS = {
    "大于或等于": ">=", "小于或等于": "<=", "大于等于": ">=", "小于等于": "<=",
    "不等于": "!=", "大于": ">", "小于": "<", "等于": "=",
    "加上": "+", "减去": "-", "乘以": "*", "除以": "/", "加": "+", "减": "-",
}
_WORD_PATTERN = re.compile("|".join(_WORD_OPERATORS))
_ENGLISH = {
    "greater than or equal to": ">=", "less than or equal to": "<=", "not equal to": "!=",
    "greater than": ">", "less than": "<", "equal to": "=", "equals": "=",
    "divided by": "/", "multiplied by": "*", "times": "*", "plus": "+", "minus": "-",
}
_ENGLISH_PATTERN = re.compile(
    r"(?<=[0-9)%°])\s+(?:is\s+)?(" + "|".join(_ENGLISH) + r")\s+(?=[(0-9.+-])", re.I,
)
_TEX = {r"\times": "*", r"\cdot": "*", r"\div": "/", r"\leq": "<=",
        r"\geq": ">=", r"\ne": "!=", r"\(": " ", r"\)": " "}
_TEX_PATTERN = re.compile(r"\\(?:times|cdot|div|leq|geq|ne)(?![a-zA-Z])|\\[()]")
# NFKC maps superscripts to ordinary digits. Mark unsupported powers before
# normalizing so that, for example, 3² never enters the grammar as 32.
_SUPERSCRIPT = re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻₀-₉]")
_VULGAR = re.compile(r"[¼½¾⅐-⅞]")
_NUMBER = r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_NUM_TOKEN = re.compile(_NUMBER)
_MATH_RUN = re.compile(rf"(?:{_NUMBER}|[ \t()+*/%°<>=!-])+")
_EXPR_TOKEN = re.compile(rf"\s+|{_NUMBER}|[()+*/%°-]")
_COMPARE = re.compile(r"(<=|>=|!=|=|<|>)")
_RELATIONS = {"=": operator.eq, "!=": operator.ne, "<": operator.lt,
              "<=": operator.le, ">": operator.gt, ">=": operator.ge}
_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub,
           ast.Mult: operator.mul, ast.Div: operator.truediv}
_MAX_EXPR = 768
_MAX_TOKENS = 160
_MAX_BITS = 4096


def _normalize(text: str) -> str:
    text = _SUPERSCRIPT.sub("^", text)
    # Preserve token boundaries for standalone vulgar fractions. Juxtaposed
    # mixed numbers then stay unsupported instead of acquiring a new value.
    text = _VULGAR.sub(lambda m: "(" + unicodedata.normalize("NFKC", m[0]) + ")", text)
    text = unicodedata.normalize("NFKC", text).translate(_TRANSLATE)
    text = _TEX_PATTERN.sub(lambda m: _TEX[m[0]], text)
    text = re.sub(r"(?<=[0-9)])\s*度", "°", text)
    text = _ENGLISH_PATTERN.sub(lambda m: _ENGLISH[m[1].lower()], text)
    return _WORD_PATTERN.sub(lambda m: _WORD_OPERATORS[m[0]], text)


def _literal(token: str) -> Fraction:
    if len(token) > 128:
        raise ValueError("numeric literal too long")
    exponent = re.search(r"[eE]([+-]?[0-9]+)$", token)
    if exponent and abs(int(exponent[1])) > 256:
        raise ValueError("exponent out of bounds")
    return Fraction(token)


def _evaluate(expression: str) -> Fraction:
    """Build a restricted AST with an exact Fraction for each lexical numeral."""
    if len(expression) > _MAX_EXPR:
        raise ValueError("expression too long")
    parts: list[str] = []
    values: dict[str, Fraction] = {"hundred": Fraction(100)}
    open_groups: list[int] = []
    atom_start = None
    position = 0
    for match in _EXPR_TOKEN.finditer(expression):
        if match.start() != position:
            raise ValueError("unsupported expression")
        position = match.end()
        token = match[0]
        if token.isspace():
            continue
        if len(parts) >= _MAX_TOKENS:
            raise ValueError("too many tokens")
        if _NUM_TOKEN.fullmatch(token):
            atom_start = len(parts)
            key = f"n{len(values)}"
            values[key] = _literal(token)
            parts.append(key)
        elif token == "(":
            open_groups.append(len(parts))
            parts.append(token)
            atom_start = None
        elif token == ")":
            if not open_groups:
                raise ValueError("unmatched parenthesis")
            atom_start = open_groups.pop()
            parts.append(token)
        elif token in ("%", "°"):
            if atom_start is None:
                raise ValueError("missing operand")
            if token == "%":
                # A postfix percent binds to its own operand: 1 / 50% is 2.
                parts.insert(atom_start, "(")
                parts.extend(("/", "hundred", ")"))
        else:
            parts.append(token)
            atom_start = None
    if position != len(expression) or open_groups or not parts:
        raise ValueError("incomplete or unsupported expression")
    try:
        root = ast.parse(" ".join(parts), mode="eval")
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("invalid expression") from exc

    def calculate(node: ast.expr) -> Fraction:
        if isinstance(node, ast.Name) and node.id in values:
            return values[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            arg = calculate(node.operand)
            return -arg if isinstance(node.op, ast.USub) else arg
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            left, right = calculate(node.left), calculate(node.right)
            if isinstance(node.op, ast.Div) and not right:
                raise ValueError("division by zero")
            result = _BINARY[type(node.op)](left, right)
            if max(result.numerator.bit_length(), result.denominator.bit_length()) > _MAX_BITS:
                raise ValueError("result out of bounds")
            return result
        raise ValueError("unsupported operation")

    return calculate(root.body)


def evaluate_numeric(expression: str) -> Fraction:
    """Evaluate a closed numeric expression, raising ValueError outside the grammar."""
    if len(expression) > _MAX_EXPR:
        raise ValueError("expression too long")
    return _evaluate(_normalize(expression))


def _unwrap(claim: str) -> str:
    # Prose frequently places an explanatory clause in parentheses, as in
    # （因为7+3>10）. Keep parentheses that actually group a numeric operand.
    depth = claim.count("(") - claim.count(")")
    while depth < 0 and claim.endswith(")"):
        claim = claim[:-1].rstrip()
        depth += 1
    while depth > 0 and claim.startswith("("):
        claim = claim[1:].lstrip()
        depth -= 1
    while claim.startswith("(") and claim.endswith(")"):
        nesting = 0
        for index, char in enumerate(claim):
            nesting += (char == "(") - (char == ")")
            if nesting == 0:
                break
        if index != len(claim) - 1:
            break
        claim = claim[1:-1].strip()
    return claim


_BOUNDARY = re.compile(r"[。!?;,\n]|\.(?!\d)")
_HYPOTHESIS = re.compile(
    r"\b(?:if|suppose|assuming|whether|is it true|is it correct|check whether|"
    r"verify whether|is it possible|could it be|not true|false that|incorrect that)\b"
    r"|如果|假如|假设|要是|若|是否|是不是|对不对|并非|并不是|错误[的地]?(?:说|写|认为)?"
    r"|(?<!不)不满足", re.I,
)
_UNSUPPORTED_EDGE = re.compile(r"[a-zA-Z_\[\]{}^\\√∛π∠∡△□Σ∑≈≡∞|:]")
_LEFT_FUNCTION = re.compile(
    r"(?:\b(?:sqrt|log|sin|cos|tan|abs|exp|mod|times|plus|minus|divided by|multiplied by)"
    r"|平方根|根号|角)\s*$", re.I,
)
_SIGNED_INTRO = re.compile(r"(?:\b(?:so|hence|thus|that|is|have|get)|所以|可得|得到|因为|即)\s*$", re.I)
_NON_ASSERTIVE = re.compile(
    r"\b(?:either|or|you (?:wrote|claimed)|check (?:if|whether)|verify (?:if|whether))\b"
    r"|或者|错写(?:成|为)|你写(?:的|成)|能不能让", re.I,
)


def _is_asserted(text: str, start: int, end: int) -> bool:
    before, after = text[max(start - 384, 0):start], text[end:end + 384]
    # A run cut out of a formula with identifiers, powers, placeholders,
    # thousands separators or unsupported operators must not become a claim.
    if before and _UNSUPPORTED_EDGE.fullmatch(before[-1]) and before[-1] != ":":
        return False
    if after and _UNSUPPORTED_EDGE.fullmatch(after[0]):
        return False
    if re.search(r"[\^√∛∠∡△□Σ∑≈≡|\\]\s*$", before):
        return False
    if re.match(r"\s*[\^√∛∠∡△□Σ∑≈≡π|\\]", after):
        return False
    if re.match(r"\s*(?:[a-zA-Z]+|[\u3400-\u9fff]{1,12})\s*[-+*/^<>=]", after):
        return False
    if re.search(r"\d\s*:\s*$", before) or re.match(r"\s*:\s*\d", after):
        return False
    if (re.search(r"\d,$", before) and re.match(r"\d{3}\b", text[start:])) or re.match(r",\d{3}\b", after):
        return False
    if re.match(r"\s*(?:\.{2,}|…+|余(?:数)?\s*\d|(?:remainder|r\.)\s*\d)", after, re.I):
        return False
    if re.match(r"\s+[a-zA-Z](?:\s*[-+*/<>=]|\b(?![a-zA-Z]))", after):
        return False
    if text[start] in "+-" and re.search(r"[\w□π√\]]\s*$", before) and not _SIGNED_INTRO.search(before):
        return False
    if _LEFT_FUNCTION.search(before):
        return False
    clause_before = _BOUNDARY.split(before[-320:])[-1]
    # Negation and hypotheticals describe possibilities without asserting them.
    if _HYPOTHESIS.search(clause_before):
        return False
    if re.search(r"(?:^\s*(?:is|does|would|can)\s*$|验证(?:一下)?[: ]*$)", clause_before, re.I):
        return False
    clause_after = _BOUNDARY.split(after[:320], maxsplit=1)[0]
    if _NON_ASSERTIVE.search(clause_before) or re.match(r"\s*(?:or\b|或(?:者)?)", clause_after, re.I):
        return False
    terminator = after[len(clause_after):len(clause_after) + 1]
    if terminator == "?" or re.search(r"是(?:错|假)|不(?:成立|正确)|\bis (?:false|incorrect)\b",
                                       clause_after, re.I):
        return False
    if re.match(r"\s*,\s*(?:right|correct|对吗|对不对)\s*\?", after, re.I):
        return False
    return True


def verify(text: str) -> dict:
    """Return checked comparison links and counterexamples with exact values."""
    normalized = _normalize(text)
    witnesses = []
    failed = False
    for match in _MATH_RUN.finditer(normalized):
        raw = match[0]
        if not _COMPARE.search(raw):
            continue
        claim = _unwrap(raw.strip())
        # Offsets exclude whitespace but retain punctuation wrappers.
        start = match.start() + len(raw) - len(raw.lstrip())
        end = match.end() - (len(raw) - len(raw.rstrip()))
        # An assignment like S=1+2+3=6 contains a closed comparison after
        # the variable. Verify that complete link without assigning S a value.
        leading_relation = _COMPARE.match(claim)
        if leading_relation and _COMPARE.search(claim, leading_relation.end()):
            rhs = claim[leading_relation.end():].lstrip()
            start += raw.strip().find(claim) + len(claim) - len(rhs)
            claim = rhs
        if not _is_asserted(normalized, start, end):
            continue
        parts = _COMPARE.split(claim)
        if len(parts) < 3 or len(parts) > 129:
            continue
        try:
            values = [_evaluate(part) for part in parts[::2]]
        except ValueError:
            continue
        for index, relation in enumerate(parts[1::2]):
            lhs, rhs = values[index:index + 2]
            truth = _RELATIONS[relation](lhs, rhs)
            witnesses.append({
                "claim": claim, "lhs": str(lhs), "operator": relation, "rhs": str(rhs),
                "true": truth,
                "detail": f"LHS={lhs}, RHS={rhs}, {lhs} {relation} {rhs} is {str(truth).upper()}",
            })
            failed |= not truth
    status = "FAIL" if failed else ("PASS" if witnesses else "UNKNOWN")
    return {"status": status, "witnesses": witnesses,
            "fail_reasons": ["false_numeric_comparison"] if failed else []}
