"""Blind target and public-quantity checks for candidate lowerings."""
import ast
from fractions import Fraction
import re

QUESTION = re.compile(r"\b(?:how (?:many|much)|what (?:is|was)|find (?:the )?(?:minimum|maximum)|(?:minimum|maximum) value)\b",re.I)
MULTI = re.compile(r"\b(?:respectively|each of the|both quantities|each category|each type|and (?:how (?:many|much)|what)|and (?:give|find|identify) (?:the )?(?:arg|attaining|optimal (?:point|assignment)))\b",re.I)
TIME = re.compile(r"\b(?:minutes?|hours?|seconds?)\b|分钟|小时|秒", re.I)
REMAINDER = re.compile(r"(?:余数(?:是|为)?|余(?!数)|remainder(?:\s+(?:is|of|equals))?\s*)\s*\$*\s*(\d+)",re.I)
POSITIVE_REMAINDER = re.compile(r"有余数|正余数|余数(?:为|是)正(?:整数|数)|positive (?:integer )?remainder|nonzero remainder|remainder (?:is|must be) positive",re.I)

def is_scalar_question(stem):
    match=QUESTION.search(stem)
    if not match:
        return False
    question=stem[match.start():]
    if MULTI.search(question) or question.count("?")>1:
        return False
    # Preserve explicit lists of targets in a single grammatical question.
    if re.search(r"\bwhat (?:is|are)\b[^?]*\band (?:the |its |their )?(?:width|height|length|area|perimeter|volume|speed|cost|time|weight|number)\b",question,re.I):
        return False
    return True

def check_projection(wire,stem,source):
    req=wire["requested"]
    if is_scalar_question(stem) and len(req)!=1:
        raise ValueError("Single scalar question: project only the one asked quantity; put other section counts or witnesses outside requested.")
    if wire["mode"]=="count_tuples" and req==["count"]:
        return
    names={v["name"] for v in wire["variables"]}
    if not req or any(s not in names or not s.isascii() or not s.isidentifier() for s in req):
        raise ValueError("Project only declared numeric variable identifiers. Define the asked unknown by a symbolic equation; do not project a derived expression, given subtotal, or witness.")
    def literal(node):
        if isinstance(node,ast.Constant) and type(node.value) in (int,float):
            return Fraction(str(node.value))
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
            val=literal(node.operand)
            if val is not None:
                return -val if isinstance(node.op,ast.USub) else val
    edges={}
    given_nodes=set()
    def key(node):return ast.dump(node,include_attributes=False)
    for c in wire["constraints"]:
        eq=ast.parse(c.replace("^","**"),mode="eval").body
        if isinstance(eq,ast.Compare) and len(eq.ops)==1 and isinstance(eq.ops[0],ast.Eq):
            for x,y in ((eq.left,eq.comparators[0]),(eq.comparators[0],eq.left)):
                edges.setdefault(key(x),set()).add(key(y))
                if literal(y) in source:
                    given_nodes.add(key(y))
    for var in wire["variables"]:
        lo,hi=var.get("lb"),var.get("ub")
        if var["name"] in req and lo is not None and lo==hi and Fraction(str(lo)) in source:
            raise ValueError("Requested variable is fixed to a given quantity by both bounds; project the asked unknown.")
    todo=[key(ast.Name(s,ast.Load())) for s in req];seen=set()
    while todo:
        name=todo.pop()
        if name in seen:
            continue
        seen.add(name)
        if name in given_nodes:
            raise ValueError("Requested variable is equated to a given quantity; project the asked unknown.")
        todo.extend(edges.get(name,()))

def symbolic_remainder_bounds(wire,stem,source):
    """Re-lower an unsourced successor cutoff implied by a wire's own strict bound.

    The original and replacement IR have the same integer feasible set at this
    stem. Only the replacement refers to the public remainder on varied inputs.
    Never use a second wire, a solution, or an answer to derive the bound.
    """
    matches=list(REMAINDER.finditer(stem))
    if len(matches)!=1 or not re.search(r"除数|除法|被除数|除以|\b(?:integer division|Euclidean|divisor|dividend|quotient)\b",stem,re.I):
        return wire,[]
    remainder=int(matches[0][1])
    if remainder+1 in source:
        return wire,[]
    variables=[];constraints=list(wire['constraints']);changes=[]
    for var in wire['variables']:
        name=var['name']
        if var.get('domain') in ('int','pos_int','nonneg_int') and type(var.get('lb')) is int and var['lb']==remainder+1:
            for c in wire['constraints']:
                expr=ast.parse(c,mode='eval').body
                if not isinstance(expr,ast.Compare) or len(expr.ops)!=1:
                    continue
                left,right=expr.left,expr.comparators[0]
                if isinstance(expr.ops[0],ast.Lt):
                    left,right=right,left
                elif not isinstance(expr.ops[0],ast.Gt):
                    continue
                if isinstance(left,ast.Name) and left.id==name and isinstance(right,ast.Constant) and type(right.value) is int and right.value==remainder:
                    symbolic=f"{name} >= {remainder} + 1"
                    changes.append(dict(variable=name,old_lb=var['lb'],source_span=matches[0].span(),
                                        strict_constraint=c,new_constraint=symbolic))
                    var=dict(var,lb=None)
                    if symbolic not in constraints:constraints.append(symbolic)
                    break
        variables.append(var)
    return (dict(wire,variables=variables,constraints=constraints),changes) if changes else (wire,[])


def validate_division(wire,request):
    """Reject invented dividend equalities before advisory numeric diagnostics."""
    from .slot_schema import FidelityError
    if request.family=='divisor' and 'dividend' not in request.facts:
        if any('==' in c for c in wire['constraints']):
            raise FidelityError('unsupported_constraint','unsupported fixed-dividend restriction')
