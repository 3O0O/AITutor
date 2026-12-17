"""Six-field blind math compiler. Pedagogical decomposition happens downstream."""
from __future__ import annotations

import ast
from dataclasses import replace
from fractions import Fraction
from itertools import islice
import keyword
import re
import unicodedata

from ..formal_v3.dual_align_v3 import _check_source
from ..formal_v3.ir import (ConstraintNode, ExecutableProblemGraph, ObjectiveSpec,
                            RequestedSlot, SymbolSpec)
from ..formal_v3.sandbox_solver import _CALLS, Expression, check_sat, exact_expression_tree, expression_equivalent, solve_graph
from .projection_v3 import _names, _sort, _substitute, compare_blind_graphs
from .transport_v3 import InvalidModelReply


_RESERVED_NAMES = _CALLS | {"len", "int", "float", "bool", "all", "any", "pow", "round", "divmod",
                            "range", "list", "dict", "True", "False", "None"}

_CONTRACT = """
Return one JSON object. Read only this public problem. Produce exactly SIX top-level keys:
reason (one sentence explaining the mathematical model), mode, variables, constraints,
objective, requested. Do not write any graph wrapper, step, citation, units, output bindings,
solution, or numerical answer. The mathematical expressions themselves must be executable.
On every attempt return just those six fields, including after receiving a diagnostic.
Never echo an input field or describe an imagined prior attempt.

mode is one of equations, expression, optimize, count_tuples.
variables is an array of records with name (ASCII identifier), domain (int, nonneg_int,
pos_int, real or bool), lb and ub (numeric bounds or null). Nonnegative and positive refer
to integers. Rates and continuous magnitudes use real unless the stem requires whole units.
constraints is an array of Boolean expression STRINGS. Use ==, <=, >=, <, >, +, -, *, /,
%, **, parentheses. Write explicit multiplication. Use small literal powers. No implicit
coefficients, lists, loops, summations, indexing, LaTeX, or explanatory phrases in expressions.
Expand finite sums and products explicitly. Use literal public givens directly; avoid named
variables for constants and unnecessary auxiliaries. If you introduce a variable, constrain it.
Never name variables after Python keywords or reserved functions/constants: """ + ", ".join(sorted(_RESERVED_NAMES)) + """.
Choose fresh names such as p or max_prod. Use each name consistently in all expressions.
Always keep meaningful arithmetic unevaluated. requested is an array of expression STRINGS
in the stem's blank order, one entry per asked quantity. Solver witnesses, auxiliary
unknowns, indicator bits and intermediate totals belong outside this array. If the
question asks for a value achievable by making choices, return just the value. Only
return choices themselves when the problem explicitly asks to fill in the choices.
Do not insert computed answers as givens, constraints, or requests.

For equations use objective {"kind":"exact","expr":null}; all variables should be determined.
If the facts constrain only a sum of several unknowns and the request needs only that
sum, use one unknown for that aggregate or express the request directly using given
totals. Never invent an individual split or extra bounds to make a model unique.
For expression use the same objective and put the sourced arithmetic directly in requested;
use empty variables and constraints when no unknowns are needed.
For optimize use kind maximize or minimize, with expr the quantity to optimize. Put this
same expression in requested when the question asks for its value. If the objective is a
calculated sum or product, write that expression directly in both fields. Do not create a
decision variable merely to name it or assign guessed bounds to that name. Model the ORIGINAL
feasible set, including lower/upper limits and any inequality. Do not fix an optimizer.
An asked lower limit (at least how much, 至少是) uses minimize and the full feasible
inequality. An asked upper limit uses maximize. A deadline or capacity appearing as
a given is a constraint; distinguish that from the quantity being asked for.
In selecting a subset of stated numbers use an integer indicator from 0 to 1 per eligible
member, named take_ followed by the member's value (or position for repeated members).
Keep any unselectable member fixed. Sums weight each indicator by its member, and products
use one factor per member of the form 1+(member-1)*indicator. Avoid variable exponents.
Use integer 0/1 throughout when using arithmetic. An unselectable member has neither
a symbolic indicator nor an indicator constraint.
For two aggregate sets, use nonnegative disjoint region counts named both, first_only,
second_only, neither, in order of first mention, where those regions are needed. Express
every given total/marginal as a sum of the appropriate regions. For named elements with
explicit memberships, count each distinct element once and show the calculation.
For count_tuples use {"kind":"count","expr":null}, requested ["count"], finitely bounded
integer/boolean coordinates, and the original conditions. Interchangeable parts get one
representative in nondecreasing order; labelled parts retain their distinct order. Use
part_1, part_2, ... for size coordinates. Do not count permutations of interchangeable parts.
If the task's final request is to fill missing signs, output the missing sign choices
in display order. If it asks for an extremal value instead, output the objective only.
Use the original arithmetic identity rather than a chosen answer. Use public quantities only.
"""

DECLARATIVE = """You are the declarative compiler. Translate the givens clause by clause into
simultaneous equalities/inequalities and write the requested ordered projection. Preserve
domain, extremum direction, multiplicity, and the distinction between original and final quantities.
""" + _CONTRACT
RELATIONAL = """You are the independent relational compiler. Start from the shape and domain of
a candidate state. Derive a predicate for testing arbitrary candidates against each public fact.
Then project the accepted states in blank order, reducing by count or extremum when required.
Check that a nonoptimal but feasible state is still admitted for optimization tasks. Derive
arithmetic independently from the quantities, preserving the public expression for arithmetic.
""" + _CONTRACT


def compiler_packet(stem, options=None, feedback=None):
    packet = {"stem":stem, "options":options or {}}
    if feedback is not None:
        packet["compiler_feedback"] = feedback
    return packet


def _array(value, name, limit):
    if not isinstance(value,list) or len(value)>limit:
        raise ValueError(f"{name} must be an array of at most {limit} entries")
    return value


def _bound(value):
    if value is None:
        return None
    if type(value) not in (int,float,str) or len(str(value)) > 96:
        raise ValueError("bounds must be finite numbers or null")
    number = Fraction(str(value))
    if max(number.numerator.bit_length(), number.denominator.bit_length()) > 128:
        raise ValueError("bound exceeds numeric budget")
    return number.numerator if number.denominator == 1 else str(number)


def _symbols(raw):
    symbols, predicates = [], []
    domains = {"int":("integer",None), "nonneg_int":("integer",0), "pos_int":("integer",1),
               "real":("real",None), "bool":("boolean",None)}
    names = set()
    for entry in _array(raw, "variables", 48):
        if not isinstance(entry,dict) or entry.keys()-{"name","domain","lb","ub"}:
            raise ValueError("each variable has only name, domain, lb and ub")
        name, domain = entry.get("name"), entry.get("domain")
        if (not isinstance(name,str) or not re.fullmatch("[a-zA-Z][a-zA-Z_0-9]{0,47}",name)
                or name in names):
            raise ValueError("invalid or repeated variable name")
        if keyword.iskeyword(name) or name in _RESERVED_NAMES:
            raise ValueError(f"reserved variable name {name!r}: rename that variable to a fresh "
                             "identifier in variables, constraints, objective.expr and requested")
        names.add(name)
        if domain not in domains:
            raise ValueError(f"unknown domain for {name}: use int, pos_int, nonneg_int, real or bool")
        lowered, minimum = domains[domain]
        lo, hi = _bound(entry.get("lb")), _bound(entry.get("ub"))
        if minimum is not None and (lo is None or Fraction(lo) < minimum):
            lo = minimum
        if lowered == "boolean":
            choices = [n for n in (0,1) if (lo is None or n>=Fraction(lo)) and (hi is None or n<=Fraction(hi))]
            if len(choices)!=2:
                predicates.append(f"{name} == {bool(choices[0])}" if choices else "False")
            lo = hi = None
        symbols.append(SymbolSpec(name,lowered,lo,hi))
    return tuple(symbols), predicates


def _numeric_booleans(node, bools):
    """Arithmetic uses the numeric 0/1 view. Logic keeps the native Boolean sort."""
    def logical(n):
        return (isinstance(n,ast.Name) and n.id in bools or isinstance(n,(ast.Compare,ast.BoolOp))
                or isinstance(n,ast.Constant) and type(n.value) is bool
                or isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.Not))
    def number(n):
        return ast.IfExp(test=n,body=ast.Constant(value=1),orelse=ast.Constant(value=0)) if logical(n) else n
    class Coerce(ast.NodeTransformer):
        def visit_BinOp(self,n):
            self.generic_visit(n)
            n.left, n.right = number(n.left), number(n.right)
            return n
        def visit_UnaryOp(self,n):
            self.generic_visit(n)
            if not isinstance(n.op,ast.Not):
                n.operand = number(n.operand)
            return n
        def visit_Compare(self,n):
            self.generic_visit(n)
            args = [n.left,*n.comparators]
            if not all(logical(x) for x in args) or any(not isinstance(op,(ast.Eq,ast.NotEq)) for op in n.ops):
                n.left, *n.comparators = [number(x) for x in args]
            return n
    return Coerce().visit(node)


def _expression(raw, names, bools, where):
    if not isinstance(raw,str):
        raise ValueError(f"{where} must be a mathematical expression string")
    try:
        tree = exact_expression_tree(raw)
        if bools:
            tree = _numeric_booleans(tree,bools)
        expr = ast.unparse(tree)
        Expression(expr,names)
    except (SyntaxError,ValueError,TypeError) as exc:
        raise ValueError(f"{where} {type(exc).__name__}: {exc}; expression {raw[:90]!r}") from None
    return expr


def _request_span(stem):
    # A comparative modifier can belong to a given rather than the request.
    # Prefer the actual request clause and keep the source bytes verbatim.
    clauses = [m[0].strip() for m in re.finditer(r"[^，,。．；;？?！!]+",stem) if m[0].strip()]
    requests = [c for c in clauses if re.search(r"多少|求|请问|最[大小多少]|至少是|共有种|how many|find |maximum|minimum",c,re.I)]
    return (requests or clauses or [stem])[-1]


def _requested_arity(stem):
    """Count printed blanks and common stripped blank-plus-classifier forms."""
    stem = unicodedata.normalize("NFKC", stem).replace("$", "")
    # A glyph named in the directions can stand for arbitrarily many sign
    # positions in the following display. It is not itself an answer slot.
    stem = re.sub(r"(?:在|将|把)(?:下面的|下列的)?\s*\\(?:square|Box)\s*(?:中|内)", "", stem)
    explicit = re.findall(r"_{2,}|\\(?:square|Box)\b|[□▢]|\(\s*\)|\\underline\{\s*\}", stem)
    if explicit:
        return len(explicit)
    classifier = r"(?:辆|个|人|元|本|只|张|岁|件|块|根|种|米|千米|小时|分钟|秒)"
    implied = re.findall(r"(?:有|为|是|了|共计|合计|[，,])\s*" + classifier, stem)
    return len(implied) or None


def _check_requested(stem, expressions, objective, sense, symbols):
    count = _requested_arity(stem)
    if count is not None and len(expressions) != count:
        raise ValueError(f"public stem has {count} asked blanks; requested must have exactly that many entries in order")
    if sense in {"minimize", "maximize"}:
        also_asks_assignment = re.search(
            r"(?:并|同时|以及|且|还)(?:写出|给出|指出|求出|确定).{0,12}(?:方案|取值|位置|选择)|"
            r"\band\s+(?:(?:give|find|specify|show)\s+)?(?:which|an? (?:attaining |optimal )?(?:assignment|selection|witness))\b",
            stem, re.I)
        if count in (1, None) and not also_asks_assignment and expressions != [objective]:
            raise ValueError("the requested extremal value is one blank: repeat objective.expr alone in requested; "
                             "all indicator assignments and attaining choices belong to the solver witness")
    asks_choices = re.search(
        r"(?:填入|填上|填出|选择|确定|给出).{0,20}(?:符号|正负号|加减号|[“‘\"']?\s*\$*\s*[+＋−-])|"
        r"哪些.{0,16}(?:被选|选中|入选)|(?:选择|选取|选出)哪些|是否|真假|"
        r"\b(?:which|what|fill in|insert|choose|give|find|list)\s+(?:(?:the|missing|correct|selected|"
        r"boolean|sign|optimal|an?)\s+)*(?:signs?|operators?|assignments?|flags?|bits?|selections?)\b|"
        r"\bwhich\s+[^?.!]{1,35}\b(?:selected|chosen|included)\b|\btrue or false\b", stem, re.I)
    if sense == "exact" and not asks_choices:
        for var in symbols:
            if (var.domain == "boolean" or var.domain == "integer" and (var.lower, var.upper) == (0, 1)
                    and re.match(r"(take|flag|select|indicator|bit)(?:_|\d|$)", var.name, re.I)):
                if var.name in expressions and not re.search(rf"(?<!\w){re.escape(var.name)}(?!\w)", stem):
                    raise ValueError("requested contains an auxiliary indicator; return only the public blank quantities")


def _bounded_count_axes(graph):
    """Recover implicit finite integer limits by independently proving each missing bound."""
    symbols = list(graph.symbols)
    for i, var in enumerate(symbols):
        if var.domain == "boolean":
            continue
        if var.domain != "integer":
            raise ValueError("count_tuples needs finite integer or boolean coordinates")
        bounds = [var.lower,var.upper]
        for j, sense in enumerate(("minimize","maximize")):
            if bounds[j] is not None:
                continue
            probe = replace(graph, symbols=tuple(symbols),objective=ObjectiveSpec(sense,var.name),
                            requested_slots=(RequestedSlot("bound",var.name),))
            result = solve_graph(probe,timeout_ms=2000)
            if result.status != "VERIFIED" or result.certificate.get("strictly_better")!="UNSAT":
                raise ValueError(f"count_tuples requires a proved finite {sense} bound for {var.name}")
            bounds[j] = result.answers[0]
        symbols[i] = replace(var,lower=bounds[0],upper=bounds[1])
    return replace(graph,symbols=tuple(symbols))


def _vary_terms(text, symbols, literals):
    class Inputs(ast.NodeTransformer):
        def visit_Name(self,node):
            return ast.Name(id=symbols.get(node.id,node.id),ctx=node.ctx)
        def visit_Constant(self,node):
            if type(node.value) is int and node.value in literals:
                return ast.Name(id=literals[node.value],ctx=ast.Load())
            return node
        def visit_BinOp(self,node):
            if isinstance(node.op,ast.Pow):
                node.left=self.visit(node.left)
                return node
            return self.generic_visit(node)
    return ast.unparse(Inputs().visit(exact_expression_tree(text)))


def _closed_source(stem):
    text=unicodedata.normalize("NFKC",stem).replace("$","").replace(r"\times","*").replace(r"\div","/")
    text=re.sub(r"^\s*(?:计算|求值|算一算|evaluate|calculate|compute)\s*[:：]?","",text,flags=re.I)
    text=text.strip().rstrip(".。?？= ").strip()
    if not re.fullmatch(r"[\d\s.()*/%+×÷−^\-]+",text):
        return None
    try:
        tree=exact_expression_tree(text)
    except (SyntaxError,ValueError):
        return None
    return ast.unparse(tree) if isinstance(tree,(ast.BinOp,ast.UnaryOp)) else None


def _ground_arithmetic(graph):
    source=_closed_source(graph.stem)
    if not source:
        return
    if graph.objective.sense!="exact" or len(graph.requested_slots)!=1:
        raise ValueError("a standalone arithmetic calculation needs one exact requested expression")
    request=graph.requested_slots[0].expression
    # A stand-alone expression can use explicit, acyclic aliases for subterms.
    defined={}
    for con in graph.constraints:
        eq=exact_expression_tree(con.expression)
        if isinstance(eq,ast.Compare) and len(eq.ops)==1 and isinstance(eq.ops[0],ast.Eq):
            lhs,rhs=eq.left,eq.comparators[0]
            if not isinstance(lhs,ast.Name):
                lhs,rhs=rhs,lhs
            if isinstance(lhs,ast.Name) and lhs.id not in _names(rhs):
                defined[lhs.id]=rhs
    for _ in range(len(defined)):
        before=request
        for name in _names(exact_expression_tree(request)) & defined.keys():
            request=_substitute(request,name,defined[name])
        if request==before:
            break
    if _names(exact_expression_tree(request)):
        raise ValueError("give the standalone source calculation as a closed expression in requested")
    values={node.value for node in ast.walk(exact_expression_tree(source))
            if isinstance(node,ast.Constant) and type(node.value) is int and abs(node.value)>1}
    params={value:f"operand_{i}" for i,value in enumerate(sorted(values))}
    left,right=(_vary_terms(text,{},params) for text in (source,request))
    if left==right:
        return
    res=expression_equivalent(left,right,tuple(SymbolSpec(n,"real",1) for n in params.values()))
    if res.status!="VERIFIED":
        raise ValueError("projection does not preserve the standalone public operands and operations; copy the original expression")


def _check_fixed_projection(graph):
    """Do not treat a guessed answer placed in a singleton as an equation to solve."""
    public = unicodedata.normalize("NFKC",graph.stem)
    literals = {Fraction(n) for n in re.findall(r"(?<![\d.])[+-]?\d+(?:\.\d+)?(?:/\d+)?",public)
                if not re.search(r"/0+$",n)}
    slots = {s.expression for s in graph.requested_slots}
    fixed = [(s.name,Fraction(s.lower)) for s in graph.symbols if s.lower is not None and s.upper is not None
             and Fraction(s.lower)==Fraction(s.upper)]
    for c in graph.constraints:
        expr = ast.parse(c.expression,mode="eval").body
        if not isinstance(expr,ast.Compare) or len(expr.ops)!=1 or not isinstance(expr.ops[0],ast.Eq):
            continue
        l,r = expr.left,expr.comparators[0]
        if not isinstance(l,ast.Name):
            l,r = r,l
        if isinstance(l,ast.Name) and re.fullmatch(r"[+-]?\d+",ast.unparse(r).replace(" ","")):
            fixed.append((l.id,Fraction(ast.unparse(r).replace(" ",""))))
    for name,value in fixed:
        if name in slots and value not in literals:
            raise ValueError("requested variable fixed to an uncited result; express its derivation from public givens")


def _linear_coefficients(node):
    """Read a homogeneous coefficient vector, ignoring the constant term."""
    if isinstance(node, ast.Name):
        return {node.id: 1}
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return {}
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        sign = -1 if isinstance(node.op, ast.USub) else 1
        return {key: sign*v for key,v in _linear_coefficients(node.operand).items()}
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
        result = _linear_coefficients(node.left)
        sign = -1 if isinstance(node.op, ast.Sub) else 1
        for name, value in _linear_coefficients(node.right).items():
            result[name] = result.get(name, 0) + sign*value
        return result
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        for scalar, term in ((node.left, node.right), (node.right, node.left)):
            if isinstance(scalar, ast.Constant) and type(scalar.value) is int:
                return {name: scalar.value*v for name,v in _linear_coefficients(term).items()}
    raise ValueError("not an integer linear form")


def _aggregate_linear_auxiliaries(graph):
    """Project integer interval variables that occur only through their sum.

    Identical columns in every linear constraint make their sum sufficient.
    The exact image of integer intervals under addition is the interval of
    endpoint sums, without holes. Public requested expressions stay intact.
    """
    symbols = {s.name:s for s in graph.symbols}
    requested = set().union(*(_names(exact_expression_tree(slot.expression)) for slot in graph.requested_slots))
    candidates = [s for s in graph.symbols if s.domain == "integer" and s.name not in requested
                  and all(v is None or type(v) is int for v in (s.lower, s.upper))
                  and (s.lower is None or s.upper is None or s.lower <= s.upper)]
    if len(candidates) < 2:
        return graph
    constraints, columns = [], {s.name:[] for s in candidates}
    for con in graph.constraints:
        eq = exact_expression_tree(con.expression)
        if not isinstance(eq, ast.Compare) or len(eq.ops) != 1:
            return graph
        left, right, op = eq.left, eq.comparators[0], eq.ops[0]
        # A repeated domain bound is already present in the variable record.
        if isinstance(left, ast.Name) and isinstance(right, ast.Constant) and type(right.value) is int:
            sym = symbols[left.id]
            if (isinstance(op, ast.GtE) and type(sym.lower) is int and sym.lower >= right.value or
                    isinstance(op, ast.LtE) and type(sym.upper) is int and sym.upper <= right.value):
                continue
        try:
            coefficients = _linear_coefficients(ast.BinOp(left, ast.Sub(), right))
        except ValueError:
            return graph
        for name in columns:
            columns[name].append(coefficients.get(name, 0))
        constraints.append(con)
    groups = {}
    for name, coeffs in columns.items():
        if any(coeffs):
            groups.setdefault(tuple(coeffs), []).append(symbols[name])
    substitutions = {}
    for group in groups.values():
        if len(group) < 2:
            continue
        name = "subtotal_" + group[0].name
        while name in symbols:
            name += "_"
        lower = sum(s.lower for s in group) if all(s.lower is not None for s in group) else None
        upper = sum(s.upper for s in group) if all(s.upper is not None for s in group) else None
        symbols[name] = SymbolSpec(name, "integer", lower, upper)
        for i, sym in enumerate(group):
            del symbols[sym.name]
            substitutions[sym.name] = name if i == 0 else "0"
    if not substitutions:
        return graph
    reduced = []
    for con in constraints:
        expr = con.expression
        for name, term in substitutions.items():
            expr = _substitute(expr, name, exact_expression_tree(term))
        reduced.append(replace(con, expression=expr))
    return replace(graph, symbols=tuple(symbols.values()), constraints=tuple(reduced))


def _graph(raw, stem, independent=False):
    """Lower one untrusted flat wire value; neither compiler sees a peer response."""
    required = {"reason","mode","variables","constraints","objective","requested"}
    if not isinstance(raw,dict) or set(raw)!=required:
        extra = sorted(set(raw) - required) if isinstance(raw, dict) else []
        suffix = f"; remove the extra input-only fields {extra}" if extra else ""
        raise ValueError("return exactly reason, mode, variables, constraints, objective, requested at the top level" + suffix)
    if not isinstance(raw["reason"],str) or not raw["reason"].strip():
        raise ValueError("reason must contain a brief modeling plan")
    mode, objective = raw["mode"],raw["objective"]
    kinds = {"expression":{"exact"},"equations":{"exact"},"optimize":{"maximize","minimize"},"count_tuples":{"count"}}
    if mode not in kinds or not isinstance(objective,dict) or set(objective)!={"kind","expr"} or objective["kind"] not in kinds[mode]:
        raise ValueError("mode and objective.kind disagree; objective has exactly kind and expr")
    symbols, predicates = _symbols(raw["variables"])
    names = {s.name for s in symbols}
    bools = {s.name for s in symbols if s.domain=="boolean"}
    constraints = [ConstraintNode(_expression(c,names,bools,f"constraints[{i}]"))
                   for i,c in enumerate(_array(raw["constraints"],"constraints",128))]
    constraints.extend(ConstraintNode(p) for p in predicates)
    req = _array(raw["requested"],"requested",32)
    if not req or not all(isinstance(s,str) and s.strip() for s in req):
        raise ValueError("requested must contain one expression string per public blank, in order")
    sense = objective["kind"]
    if sense == "count":
        if req != ["count"]:
            raise ValueError('count_tuples counts full assignments: the only requested blank is ["count"]')
        exprs = ["count"]
    else:
        exprs = [_expression(r,names,bools,f"requested[{i}]") for i,r in enumerate(req)]
        if any(isinstance(ast.parse(e,mode="eval").body,ast.Constant) for e in exprs):
            raise ValueError("requested is a bare answer; keep the sourced relation or arithmetic unevaluated")
    obj = objective["expr"]
    if sense in {"minimize","maximize"}:
        obj = _expression(obj,names,bools,"objective.expr")
    else:
        if obj not in (None,"","count" if sense=="count" else None) and not (len(req)==1 and obj==req[0]):
            raise ValueError("exact and count objectives use expr null; put the projection in requested")
        obj = None
    _check_requested(stem, exprs, obj, sense, symbols)
    slots = tuple(RequestedSlot(f"blank_{i}",value,stem_span=_request_span(stem)) for i,value in enumerate(exprs,1))
    graph = ExecutableProblemGraph(symbols,tuple(constraints),slots,ObjectiveSpec(sense,obj),stem=stem)
    graph.validate_structure()
    _check_fixed_projection(graph)
    _ground_arithmetic(graph)
    if mode == "optimize":
        return _inline_objective_alias(graph)
    if mode == "equations":
        return _aggregate_linear_auxiliaries(graph)
    return _bounded_count_axes(graph) if sense=="count" else graph


def _renamed(graph, names):
    class Rename(ast.NodeTransformer):
        def visit_Name(self,n):
            return ast.Name(id=names.get(n.id,n.id),ctx=n.ctx)
    def expr(e):
        return ast.unparse(Rename().visit(exact_expression_tree(e)))
    return replace(graph, symbols=tuple(replace(s,name=names.get(s.name,s.name)) for s in graph.symbols),
                   constraints=tuple(replace(c,expression=expr(c.expression)) for c in graph.constraints),
                   requested_slots=tuple(replace(s,expression=expr(s.expression)) for s in graph.requested_slots),
                   objective=replace(graph.objective,expression=expr(graph.objective.expression))
                   if graph.objective.expression else graph.objective)


def _propose_bijections(left,right):
    """Only propose substitutions; the solver must prove equivalence for every state."""
    a = {s.name:s for s in left.symbols}
    b = {s.name:s for s in right.symbols}
    if len(a)!=len(b):
        return
    fixed = {name:name for name in a.keys()&b.keys()}
    reverse = fixed.copy()
    projections = [(l.expression,r.expression) for l,r in zip(left.requested_slots,right.requested_slots)]
    projections.append((left.objective.expression,right.objective.expression))
    for lname,rname in projections:
        if lname in a and rname in b:
            if fixed.get(rname,lname)!=lname or reverse.get(lname,rname)!=rname:
                return
            fixed[rname] = lname
            reverse[lname] = rname

    def signature(graph,x):
        # The signature orders the search, without certifying a substitution.
        names = {s.name:("focus" if s.name==x else "axis") for s in graph.symbols}
        abstract = _renamed(graph,names)
        expressions = [c.expression for c in abstract.constraints]
        if abstract.objective.expression:
            expressions.append(abstract.objective.expression)
        return sorted(e for e in expressions if "focus" in e)

    remaining = sorted(b.keys()-fixed.keys())
    targets = sorted(a.keys()-reverse.keys())
    if not remaining:
        if any(k!=v for k,v in fixed.items()):
            yield fixed
        return
    left_signatures = {x:signature(left,x) for x in targets}
    right_signatures = {x:signature(right,x) for x in remaining}
    options = {}
    for src in remaining:
        # Interval encodings may differ. Native comparison can establish their
        # equivalence after converting both to inequalities.
        opts = [dest for dest in targets if a[dest].domain==b[src].domain]
        options[src] = sorted(opts,key=lambda dest: (left_signatures[dest]!=right_signatures[src],dest))
    ordered = sorted(remaining,key=lambda name:len(options[name]))

    def plans(index, current, used):
        if index==len(ordered):
            yield current.copy()
            return
        src = ordered[index]
        for dest in options[src]:
            if dest not in used:
                current[src]=dest
                yield from plans(index+1,current,used|{dest})
        current.pop(src,None)
    yield from plans(0,dict(fixed),set(fixed.values()))


def _isolated_definition(eq,name):
    """Isolate one +/- occurrence by invertible addition or subtraction."""
    if not isinstance(eq,ast.Compare) or len(eq.ops)!=1 or not isinstance(eq.ops[0],ast.Eq):
        return None
    lhs,rhs=eq.left,eq.comparators[0]
    if name in _names(rhs):
        lhs,rhs=rhs,lhs
    if name not in _names(lhs) or name in _names(rhs):
        return None
    while isinstance(lhs,ast.BinOp) and isinstance(lhs.op,(ast.Add,ast.Sub)):
        l,r=lhs.left,lhs.right
        left_has,right_has=name in _names(l),name in _names(r)
        if left_has==right_has:
            return None
        if left_has:
            rhs=ast.BinOp(left=rhs,op=ast.Sub() if isinstance(lhs.op,ast.Add) else ast.Add(),right=r)
            lhs=l
        else:
            rhs=(ast.BinOp(left=rhs,op=ast.Sub(),right=l) if isinstance(lhs.op,ast.Add) else
                 ast.BinOp(left=l,op=ast.Sub(),right=rhs))
            lhs=r
    return rhs if isinstance(lhs,ast.Name) and lhs.id==name else None


def _remove_defined(graph, keep):
    """Prove a one-to-one substitution for each auxiliary, including its interval."""
    symbols, constraints = list(graph.symbols),[c.expression for c in graph.constraints]
    slots, objective = list(graph.requested_slots),graph.objective
    evidence = []
    direct={slot.expression for slot in slots} | {objective.expression}
    for s in sorted(graph.symbols,key=lambda sym:sym.name in direct):
        if s.name in keep or s.role or s.stem_span or s.unit or s.time_index or s.values:
            continue
        types = {v.name:v.domain for v in symbols}
        allowed = {"integer":{"integer"},"real":{"integer","rational","real"}}
        for i,c in enumerate(constraints):
            eq = exact_expression_tree(c)
            r=_isolated_definition(eq,s.name)
            if r is None or _sort(r,types) not in allowed.get(s.domain,set()):
                continue
            term = ast.unparse(r)
            bounds = [f"({term}) {op} ({val})" for op,val in ((">=",s.lower),("<=",s.upper)) if val is not None]
            constraints = [_substitute(x,s.name,r) for j,x in enumerate(constraints) if j!=i] + bounds
            slots = [replace(x,expression=_substitute(x.expression,s.name,r)) for x in slots]
            if objective.expression is not None:
                objective=replace(objective,expression=_substitute(objective.expression,s.name,r))
            symbols.remove(s)
            evidence.append({"symbol":s.name,"definition":c,"retained_bounds":bounds})
            break
    projected=replace(graph,symbols=tuple(symbols),constraints=tuple(ConstraintNode(c) for c in constraints),
                      requested_slots=tuple(slots),objective=objective)
    return projected,evidence


def _inline_objective_alias(graph):
    """Eliminate a pure name for a computed objective without weakening its domain."""
    name = graph.objective.expression
    if name not in {s.name for s in graph.symbols}:
        return graph
    # A genuine optimization coordinate can participate in many constraints.
    # A pure alias has exactly one defining equality and no independent uses.
    trees = (exact_expression_tree(c.expression) for c in graph.constraints)
    uses = [tree for tree in trees if name in _names(tree)]
    if len(uses) != 1 or not isinstance(uses[0], ast.Compare):
        return graph
    eq = uses[0]
    if len(eq.ops) != 1 or not isinstance(eq.ops[0], ast.Eq) or not any(
            isinstance(side, ast.Name) and side.id == name for side in (eq.left, eq.comparators[0])):
        return graph
    projected, proofs = _remove_defined(graph, {s.name for s in graph.symbols if s.name != name})
    if not proofs:
        return graph
    # The projection retains the alias bounds on its defining expression.
    # Drop only those proven redundant over all assignments of the other axes.
    bounds = proofs[0]["retained_bounds"]
    kept = [c for c in projected.constraints if c.expression not in bounds]
    for bound in bounds:
        if check_sat(projected.symbols, [f"not ({bound})"], timeout_ms=1500).status != "UNSAT":
            kept.append(ConstraintNode(bound))
    return replace(projected, constraints=tuple(kept))


def _rename_proof(left,right,stem):
    mappings = list(islice(_propose_bijections(left,right),12))
    # The public source can license a change in the *order of representation*
    # for an unlabelled tuple; a labelled set never gets this exception.
    if (left.objective.sense == right.objective.sense == "count"
            and re.search(r"不(?:计|考虑|区分)(?:排列)?顺序|无序|\bunordered\b|\border does not matter\b",stem,re.I)):
        a,b = {s.name for s in left.symbols},{s.name for s in right.symbols}
        if a==b and a and all(re.fullmatch(r"part_[1-9]\d*",n) for n in a):
            ordered=sorted(a,key=lambda n:int(n.split("_")[1]))
            mappings.append(dict(zip(ordered,reversed(ordered))))
    for mapping in mappings:
        renamed = _renamed(right,mapping)
        proof = compare_blind_graphs(left,renamed,stem=stem,timeout_ms=4000)
        if proof["status"]=="VERIFIED":
            return proof, {"independent_to_primary":mapping,"renamed_graph_sha256":renamed.sha256}
    return None,None


def _exact_instance(original,left,right,stem):
    """Vary public magnitudes when both exact systems expose the same state coordinates."""
    a={s.name:s for s in left.symbols}
    b={s.name:s for s in right.symbols}
    bindings={name:name for name in a.keys() & b.keys()}
    outpairs=[(x.expression,y.expression) for x,y in zip(left.requested_slots,right.requested_slots)]
    for lname,rname in outpairs:
        if lname in a and rname in b:
            if bindings.get(rname,lname)!=lname or lname in bindings.values() and bindings.get(rname)!=lname:
                return {**original,"status":"REFUTED","conflicts":[{"field":"ordered_slot_binding"}]}
            bindings[rname]=lname
    for rname,lname in bindings.items():
        if b[rname].domain != a[lname].domain:
            return {**original,"status":"REFUTED","conflicts":[{"field":"coordinate_sort",
                    "primary":a[lname].domain,"independent":b[rname].domain,"coordinates":[lname,rname]}]}
    # Fixed-instance exact alignment is the native contract when one compiler
    # introduces extra unlabelled state. Do not invent a variable correspondence.
    if not a or set(bindings)!=set(b) or set(bindings.values())!=set(a):
        return original
    public={int(n) for n in re.findall(r"(?<![\d.])\d{1,24}(?![\d.])",unicodedata.normalize("NFKC",stem)) if int(n)>1}
    expressions=[v for g in (left,right) for v in [*(c.expression for c in g.constraints),*(s.expression for s in g.requested_slots)]]
    leaves={n.value for expr in expressions for n in ast.walk(exact_expression_tree(expr))
            if isinstance(n,ast.Constant) and type(n.value) is int}
    values=public & leaves
    if not values:
        return original
    params={value:f"input_{i}" for i,value in enumerate(sorted(values))}
    axes={name:f"axis_{i}" for i,name in enumerate(sorted(a))}
    coordinates=tuple(SymbolSpec(axes[key],a[key].domain) for key in sorted(a))
    variables=coordinates+tuple(SymbolSpec(n,"integer",1) for n in params.values())
    def relation(graph,names):
        conditions=[_vary_terms(c.expression,names,params) for c in graph.constraints]
        for sym in graph.symbols:
            for operator,value in ((">=",sym.lower),("<=",sym.upper)):
                if value is not None:
                    conditions.append(_vary_terms(f"{sym.name}{operator}({value})",names,params))
        return sorted(conditions),[_vary_terms(q.expression,names,params) for q in graph.requested_slots]
    la,lo=relation(left,axes)
    ra,ro=relation(right,{k:axes[v] for k,v in bindings.items()})
    if (la,lo)==(ra,ro):
        return original
    lp=" and ".join(f"({x})" for x in la) or "True"
    rp=" and ".join(f"({x})" for x in ra) or "True"
    queries=[(lp,f"not ({rp})"),(rp,f"not ({lp})")] if lp!=rp else []
    queries += [(lp,f"({l}) != ({r})") for l,r in zip(lo,ro) if l!=r]
    for domain, difference in queries:
        proof=check_sat(variables,[domain,difference],timeout_ms=1500)
        if proof.status!="UNSAT":
            return {**original,"status":"REFUTED" if proof.status=="SAT" else "UNKNOWN",
                    "conflicts":[{"field":"public_parameter_relation","parameters":{str(v):n for v,n in params.items()},
                                  "query":[domain,difference],"result":proof.to_dict()}]}
    return {**original,"parameter_check":{"status":"VERIFIED","parameters":{str(v):n for v,n in params.items()},"unsat_queries":queries}}


def _align(primary,independent,stem):
    original = compare_blind_graphs(primary,independent,stem=stem,timeout_ms=4000)
    if original["status"]=="VERIFIED" and primary.objective.sense=="exact":
        return _exact_instance(original,primary,independent,stem)
    if (original["status"]=="VERIFIED" or any(c.get("field")!="relation" for c in original["conflicts"])
            or not all((original.get(k) or {}).get("status")=="VERIFIED" for k in ("primary_result","independent_result"))):
        return original
    proof, details = _rename_proof(primary,independent,stem)
    if proof is None:
        shared = {x.name for x in primary.symbols} & {x.name for x in independent.symbols}
        try:
            left,le = _remove_defined(primary,shared)
            right,re = _remove_defined(independent,shared)
            if not (le or re):
                return original
            proof = compare_blind_graphs(left,right,stem=stem,timeout_ms=4000)
            rename = {}
            if proof["status"]!="VERIFIED":
                proof,rename = _rename_proof(left,right,stem)
            details = {"primary_definitions":le,"independent_definitions":re,
                       "projected_graph_sha256":[left.sha256,right.sha256],**(rename or {})}
        except (SyntaxError,ValueError,RecursionError,ArithmeticError):
            # A substitution can exceed the same bounded grammar as any submitted expression.
            return original
    if proof and all(proof[k]["answers"]==original[k]["answers"] for k in ("primary_result","independent_result")):
        return {**original,"status":"VERIFIED","conflicts":[],"coordinate_proof":{**details,"verified":proof}}
    return original


def _side(ask,stage,label,system,stem,options):
    trace, last_result = [], None
    for trial in range(3):
        key = f"{stage}/{label}" + (f"/repair_{trial}" if trial else "")
        packet = compiler_packet(stem,options,trace[-1]["diagnostic"] if trial else None)
        last_result = None
        try:
            raw = ask(key,system,packet)
        except InvalidModelReply:
            trace.append({"stage":key,"admitted":False,"diagnostic":"invalid model JSON object"})
            continue
        try:
            graph = _graph(raw,stem,label=="independent")
            issues = _check_source(graph,stem)
            if issues:
                raise ValueError("; ".join(issues))
            last_result = solve_graph(graph,timeout_ms=4000)
            if last_result.status!="VERIFIED":
                diagnostic = last_result.reason or "no feasible assignment"
                if "underconstrained" in diagnostic:
                    diagnostic += (". If only an aggregate is given and asked about, replace unresolved "
                                   "individual components with their aggregate. If the public question asks "
                                   "for a bound, model the feasible inequality and optimize. Do not fix free "
                                   "quantities to guessed values.")
                raise ValueError(f"solver {last_result.status}: {diagnostic}")
        except (ValueError,TypeError,KeyError,SyntaxError,ArithmeticError,RecursionError) as exc:
            trace.append({"stage":key,"admitted":False,"diagnostic":str(exc)[:640]})
        else:
            trace.append({"stage":key,"admitted":True,"graph_sha256":graph.sha256})
            return graph,last_result,trace
    return None,last_result,trace


def compile_pair(ask,stage,stem,options=None):
    """Solve each public model before joining the two independent math results."""
    left,lr,lt = _side(ask,stage,"primary",DECLARATIVE,stem,options)
    right,rr,rt = _side(ask,stage,"independent",RELATIONAL,stem,options)
    if left is not None and right is not None:
        alignment = _align(left,right,stem)
    else:
        alignment = {"status":"UNKNOWN","conflicts":[{"field":"compilation","side":side,
                     "reason":trace[-1]["diagnostic"]} for side,trace in (("primary",lt),("independent",rt))
                     if not trace[-1]["admitted"]],"primary_result":lr.to_dict() if lr else None,
                     "independent_result":rr.to_dict() if rr else None}
    return {"primary":left.to_dict() if left else None,"independent":right.to_dict() if right else None,
            "alignment":alignment,"compilation_attempts":{"primary":lt,"independent":rt}}
