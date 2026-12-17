"""Source-only occurrence obligations. Never infer a solution from a story template."""
import ast
import re

from .open_python_wire import CONSTANTS
from .slot_schema import FidelityError


def final_question(stem):
    pieces = re.split(r'(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\bMrs)\.(?=\s)|[!?。！？]\s*', stem.strip())
    question = next((s.strip() for s in reversed(pieces) if s.strip()), "")
    # An initial conditional is evidence, not the query operator.
    return re.split(r'[,，]\s*(?=how |what |which |who |求|问)', question, flags=re.I)[-1]


def unsupported_reason(stem):
    """Veto obligations outside a rational, exact, single-answer projection."""
    text = " ".join(stem.casefold().split())
    query = final_question(stem).casefold()
    if re.search(r"\b(?:remainder|modulo)\b", query) or (
            re.search(r"\bleft over\b", query) and
            re.search(r"\b(?:equal(?:ly)?|evenly|same amount|same number)\b", text)):
        return "Euclidean remainder outside rational fragment"
    if re.search(r"\b(?:probability|chance|odds)\b", query):
        return "unsupported probability measure"
    if (re.search(r"\b(?:originally|initially|start with|at first)\b", query)
            and re.search(r"(?<!exactly )\benough\b", text)):
        return "sufficiency does not determine an equality"
    if (re.search(r"\b(?:monthly|per month|each month)\b", query)
            and re.search(r"\b(?:weekly|per week|a week|each week)\b", text)
            and not re.search(r"\bweeks? (?:in|per|each|a) (?:a |the )?month\b", text)):
        return "no fixed conversion in calendar schedule"
    # A capacity divided by a per-item consumption is an upper bound, not a
    # rational count. An explicit maximum or indivisible fit requires rounding.
    if re.search(r"\b(?:how many|maximum|minimum)\b", query) and (
            re.search(r"\b(?:whole|at most|at least|maximum|minimum)\b", query)
            or (re.search(r"\bcan\b", query) and re.search(r"\b(?:only|limit(?:ed)?|at most)\b", text)
                and re.search(r"\bper\b", text))):
        return "whole-count optimization outside rational fragment"
    return ""


def resolve(stem, ledger):
    """Record lexical evidence only, before seeing either program.

    The generic branch provides coordinates, kinds and bounds, never a target
    polynomial. A source expression is reserved for explicit numeric arithmetic.
    """
    if not ledger or unsupported_reason(stem):
        return {}
    required = [m.id for m in ledger if m.classification in {"operand", "conversion", "definition"}]
    source = dict(kind="lexical", required=required, constants=list(CONSTANTS),
                  fixed=[m.id for m in ledger if m.classification == "definition"],
                  inputs={m.id: [m.unit, m.classification] for m in ledger})
    query = final_question(stem)
    source["balance"] = bool(re.search(r"\b(?:remain(?:s|ing|ed)?|left|leftover)\b",query,re.I))
    if len(ledger) == 2 and all(m.unit == "year" for m in ledger) and re.search(
            r"\byears?\b.*\b(?:between|from)\b", query, re.I):
        source.update(expression=ledger[1].id+"-"+ledger[0].id)
    elif len(ledger) == 2 and re.fullmatch(r"\s*(?:what is )?\d+ (?:-|−|minus) \d+\s*\?", stem, re.I):
        source.update(expression=ledger[0].id+"-"+ledger[1].id)
    # Conditional proportions of a counted population require whole subsets.
    if re.search(r"\bhow many\b",query,re.I) and re.search(
            r"\bof (?:these|those|them)\b",stem,re.I):
        source["subsets"] = [m.id for m in ledger if m.kind in ("percentage","fraction")
                             and re.match(r"\s*of\b",stem[m.span[1]:],re.I)]
    return source


def literal_binder(source, ledger):
    """Never reconstruct a missing occurrence from the variable name or value."""
    def check(lhs, rhs):
        proofs = []
        for node in ast.walk(rhs):
            if isinstance(node, ast.Constant):
                if type(node.value) is not int or node.value not in CONSTANTS:
                    raise FidelityError("unsupported_constraint", "unlicensed structural constant")
                proofs.append(dict(lhs=lhs, raw=ast.unparse(node), structural=True))
        return rhs, proofs
    return check
