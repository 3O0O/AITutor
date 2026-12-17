"""Ask for the repeated class without supplying the union or completing the target."""
from __future__ import annotations

import ast
import re


OVERLAP = re.compile(r"重复|重叠|交集|容斥|(?:数|算|计)(?:了|过)?(?:两|二|2)[遍次]|共同部分")
_CLOSED_UNION = re.compile(r"(?:这样|如此|由此|从而|就|便|已|即|可).{0,10}"
                           r"(?:得到|算出|求出|得出|算得|是|为).{0,12}(?:并集|至少.{0,6}[一1])")
_CORRECTION = re.compile(r"减去|扣除|扣去|减掉")


def overlap_questions(context, stem):
    """Use only the two positively signed marginal counts, when publicly stated."""
    public = stem.replace("$", "").replace(" ", "")
    for path in (context, *context.get("additional_paths", ())):
        facts = path["public_facts"]
        for step in path["solution_graph"]["steps"]:
            if step["operation"] != "inclusion_exclusion":
                continue
            expr = ast.parse(step["expression"], mode="eval").body
            if not (isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Sub)
                    and isinstance(expr.left, ast.BinOp) and isinstance(expr.left.op, ast.Add)):
                continue
            operands = (expr.left.left, expr.left.right)
            if not all(isinstance(arg, ast.Name) and arg.id in facts for arg in operands):
                continue
            a, b = (str(facts[arg.id]) for arg in operands)
            if not all(x.isdecimal() and re.search(rf"(?<![\d.]){x}(?:人|名|位)", public) for x in (a, b)):
                continue
            if a != b:
                return (f"本题把{a}人和{b}人相加时，哪些人可能被重复计算？",
                        f"把{a}人和{b}人加在一起，有没有人被数了两次？")
    return ("本题把两组的数量相加时，哪些对象可能被重复计算？",)


def check_overlap_instruction(question, retained, context, stem):
    if question not in overlap_questions(context, stem):
        raise ValueError("容斥追问要让学生辨认本题相加时重复计算的对象，不能只问是否相加；请选 overlap_questions")
    if _CLOSED_UNION.search(retained) or _CORRECTION.search(retained):
        raise ValueError("追问留下了重复对象待辨认，不能保留已求出并集或直接给出扣除步骤的句子；请替换依赖该步骤的单元")
