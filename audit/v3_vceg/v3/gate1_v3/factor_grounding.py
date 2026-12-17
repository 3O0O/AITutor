"""Ground a factor-transfer instruction in complete product terms of the public sum."""
from __future__ import annotations

import ast
import math
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache


def _math(text):
    return (unicodedata.normalize("NFKC", text).replace("$", "")
            .replace(r"\times", "×").replace(r"\cdot", "×")
            .replace("*", "×").replace("·", "×").replace(" ", ""))


# Parse each entire displayed expression. A sum inside a larger product,
# denominator, or power must not silently become the target factorization.
_DISPLAY = re.compile(r"[-+×÷/^=%().0-9A-Za-z_]+")
_FACTOR = r"(?:公因[数子]|共同(?:的)?因[数子])"
_OPEN = re.compile(rf"(?:先)?(?:看|观察)(?:看)?(?:今天|原式|本题)?(?:中?的)?(?:这两项|两项|各项|这些乘积)"
                   rf"[,，](?:你)?(?:能|会|想)(?:先)?改写哪个(?:乘数|因数)[,，]?(?:让|使)(?:各项的|它们的)?"
                   rf"{_FACTOR}显出来[?？]")


@dataclass(frozen=True)
class FactorTask:
    terms: tuple[str, ...]
    values: tuple[int, ...]

    @property
    def operands(self):
        return "、".join(self.terms[:-1]) + "和" + self.terms[-1]

    def questions(self):
        return (f"观察{self.operands}，你会怎样改写其中一个乘数，让各项的公因数显出来？",
                f"{self.operands}各包含哪些因数，哪个公因数可以从每一项中提出？")

    def check_retained(self, target_text, question):
        """Every surviving instruction that makes a factor claim must ground it too."""
        for outside in target_text.split(question):
            for sentence in re.findall(r"[^。！？!?\n]+[。！？!?]?", outside):
                if re.search(r"公因[数子式]|共同(?:的)?因[数子式]|整除|的倍数", sentence):
                    if self.ground(sentence.strip()) != sentence.strip():
                        raise ValueError("保留的因数指令没有指明完整的乘积项")

    def ground(self, question):
        """Use a checked open action or a single explicitly verified divisor premise."""
        for choice in self.questions():
            if _math(choice) == _math(question):
                return choice
        if _OPEN.fullmatch(question):
            # Expand an unambiguous collective reference into the actual terms.
            return self.questions()[0]
        # Numeric assertions outside the certified target terms require their
        # own proof. An equality about individual multiplicands cannot witness
        # any assertion about the gcd of the complete addends.
        source = _math(question)
        group = re.escape(_math(self.operands))
        premise = re.fullmatch(
            rf"(?:观察|看)?{group}(?:这(?:两|几)项)?[,，]?(?:的)?"
            rf"(?:(?P<greatest>最大)?{_FACTOR}(?:是|为)(?P<factor>\d+)|"
            rf"都(?:是(?P<multiple>\d+)的倍数|能被(?P<divisor>\d+)整除))"
            rf"[,，;；](?:你会|你能|可以)?(?:怎样|如何)改写(?:其中一项|其中一个乘数|各项|这两项)[?？]", source)
        if premise:
            n = int(premise["factor"] or premise["multiple"] or premise["divisor"])
            if n < 2 or any(value % n for value in self.values):
                raise ValueError("所述因数不能整除每个完整乘积")
            if premise["greatest"] and n != math.gcd(*self.values):
                raise ValueError("所述最大公因数与完整各项的最大公因数不符")
            return question
        raise ValueError("因数追问须同时指明各个完整乘积，不可只比较其中的乘数；请选用已核对的 factor_questions")


@lru_cache(maxsize=128)
def factor_task(stem):
    """Recover complete public addends without exposing their products or final sum."""
    text = _math(re.sub(r"^\s*(?:calculate|compute|evaluate)\b\s*", "", stem, flags=re.I))
    displays = [d.rstrip(".").rstrip("=") for d in _DISPLAY.findall(text) if "×" in d]
    if len(displays) != 1 or len(displays[0]) > 512:
        return None
    try:
        expr = ast.parse(displays[0].replace("×", "*"), mode="eval").body
    except (SyntaxError, ValueError):
        return None

    def flatten(node, operator):
        if isinstance(node, ast.BinOp) and isinstance(node.op, operator):
            yield from flatten(node.left, operator)
            yield from flatten(node.right, operator)
        else:
            yield node

    addends = list(flatten(expr, ast.Add))
    if not 2 <= len(addends) <= 32:
        return None
    terms, values = [], []
    for addend in addends:
        factors = list(flatten(addend, ast.Mult))
        if len(factors) < 2 or any(not isinstance(f, ast.Constant) or type(f.value) is not int
                                   or not 0 < f.value < 10**18 for f in factors):
            return None
        terms.append("×".join(str(f.value) for f in factors))
        values.append(math.prod(f.value for f in factors))
    if math.gcd(*values) < 2:
        return None
    return FactorTask(tuple(terms), tuple(values))
