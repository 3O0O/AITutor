"""Syntax-only adaptations of a single blind compiler's proposed model."""
import ast
import json
import re


def extract_envelope(text):
    """Only discard prose outside one object. Never repair its contents."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("missing complete JSON object")
    if any(ch in text[:start] + text[end + 1:] for ch in '{}[]`"'):
        raise ValueError("ambiguous JSON envelope")
    return text[start:end + 1]


def objective_wire(wire):
    # Accept one explicitly assigned objective, never infer a missing objective.
    requested = wire.get("requested")
    if wire.get("goal") in ("minimize", "maximize") and isinstance(requested, list) and len(requested) == 1 and isinstance(requested[0], str):
        match = re.fullmatch(r"\s*\$objective_expr\s*:=\s*(.+)", requested[0])
        if match and wire.get("objective_expr", match[1]) == match[1]:
            return dict(wire, objective_expr=match[1], requested=["$objective"])
    return wire


def math_wire(wire):
    if "unsupported" in wire:
        return wire
    domains = {v["name"]: v.get("domain") for v in wire.get("variables", [])
               if isinstance(v, dict) and isinstance(v.get("name"), str)}
    if any(n in ("pi", "π") for n in domains):
        raise ValueError("pi is a mathematical constant; the native exact solver cannot certify it as a free variable")

    def normalize(expr):
        if not isinstance(expr, str):
            return expr
        expr = re.sub(r"(?<![<>=!:])=(?!=)", "==", expr)
        if re.search(r"(?<!\w)(?:pi|π)(?!\w)", expr):
            raise ValueError("native solver has no exact pi constant; omit irrelevant geometric quantities or abstain")
        if not re.search(r"\bMod\s*\(|%", expr):
            return expr
        tree = ast.parse(expr.replace("^", "**"), mode="eval")

        def integer(node):
            if isinstance(node, ast.Name):
                return domains.get(node.id) in {"int", "nonneg_int", "pos_int"}
            if isinstance(node, ast.Constant):
                return type(node.value) is int
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
                return integer(node.operand)
            return (isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Mod))
                    and integer(node.left) and integer(node.right))

        class Modulo(ast.NodeTransformer):
            def visit_Call(self, node):
                self.generic_visit(node)
                if isinstance(node.func, ast.Name) and node.func.id == "Mod":
                    if len(node.args) != 2 or node.keywords:
                        raise ValueError("Mod requires two integer arguments")
                    return self.visit_BinOp(ast.BinOp(node.args[0], ast.Mod(), node.args[1]))
                return node

            def visit_BinOp(self, node):
                self.generic_visit(node)
                if isinstance(node.op, ast.Mod) and not (integer(node.left) and integer(node.right)):
                    raise ValueError("modulo requires publicly justified integer domains; never narrow a real domain")
                return node

        return ast.unparse(Modulo().visit(tree))

    out = dict(wire)
    for field in ("constraints", "requested"):
        if isinstance(out.get(field), list):
            out[field] = [normalize(s) for s in out[field]]
    if isinstance(out.get("objective"), dict) and isinstance(out["objective"].get("expr"), str):
        out["objective"] = dict(out["objective"], expr=normalize(out["objective"]["expr"]))
    return out
