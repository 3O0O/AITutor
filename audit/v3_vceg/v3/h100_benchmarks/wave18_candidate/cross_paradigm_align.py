"""Exact arithmetic, independent projection proofs and occurrence interventions."""
from dataclasses import asdict
import ast
from fractions import Fraction
import keyword
import operator
import re

import sympy as sp
import z3

from .open_domain_screen import parameter_domain, stem_numbers_with_spans
from .open_python_wire import CONSTANTS
from .slot_schema import FidelityError

FIELDS = {"target_entity","target_unit","target_role","equations","constraints","requested"}
OPS = {ast.Add:operator.add, ast.Sub:operator.sub, ast.Mult:operator.mul, ast.Div:operator.truediv}
REL = {ast.Gt:operator.gt, ast.GtE:operator.ge, ast.Lt:operator.lt, ast.LtE:operator.le, ast.NotEq:operator.ne}
IDENT = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}")


def need(ok, reason, cause="domain"):
    if not ok:
        raise FidelityError(cause, reason)


def _expr(node, env, literal):
    """Interpret nodes over SymPy, Z3 or the bounded polynomial ring. Never parse with eval."""
    if isinstance(node,ast.Name) and node.id in env:
        return env[node.id]
    if isinstance(node,ast.Constant) and type(node.value) is int and node.value in CONSTANTS:
        return literal(node.value)
    if isinstance(node,ast.UnaryOp) and type(node.op) in (ast.UAdd,ast.USub):
        x = _expr(node.operand,env,literal)
        return x if isinstance(node.op,ast.UAdd) else -x
    if isinstance(node,ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_expr(node.left,env,literal),_expr(node.right,env,literal))
    raise FidelityError("unsupported_constraint","unbound input, literal or operation")


def inputs(node):
    return tuple(dict.fromkeys(n.id for n in ast.walk(node) if isinstance(n,ast.Name)))


def tree(text):
    need(type(text) is str and 0<len(text)<=220 and text.isascii() and text.isprintable() and "#" not in text,"invalid expression","malformed_encoding")
    node = ast.parse(text.strip(),mode="eval").body
    need(sum(1 for _ in ast.walk(node))<=48,"expression budget")
    return node


def _rational(x):
    if not x.is_Rational or max(int(x.p).bit_length(),int(x.q).bit_length())>256:
        raise ArithmeticError("undefined or oversized rational")
    return Fraction(int(x.p),int(x.q))


def validate_unknowns(sorts, names):
    need(type(sorts) is dict and 1 <= len(sorts) <= 20
         and all(type(k) is str and IDENT.fullmatch(k) and "__" not in k
                 and not keyword.iskeyword(k) and not re.fullmatch("p[0-9]+", k)
                 and k not in names and type(v) is str and v in ("integer", "rational")
                 for k, v in sorts.items()), "invalid unknown declarations")


def triangular_wire(wire, names):
    """Remove redundant declarations only from ordered assignments, never reorder or solve."""
    if "unknowns" not in wire:
        return wire
    bound = set(names)
    sorts = wire["unknowns"]
    validate_unknowns(sorts, bound)
    equations = wire.get("equations")
    if type(equations) is not list or not 1 <= len(equations) <= 20:
        return wire
    defined = set()
    for eq in equations:
        if type(eq) is not str or len(eq) > 256 or eq.count("=") != 1:
            return wire
        lhs, rhs = map(str.strip, eq.split("="))
        if (not IDENT.fullmatch(lhs) or "__" in lhs or keyword.iskeyword(lhs)
                or re.fullmatch("p[0-9]+", lhs) or lhs in bound or lhs in defined
                or not set(inputs(tree(rhs))) <= bound | defined):
            return wire
        defined.add(lhs)
    if lhs != wire.get("requested"):
        return wire
    need(sorts.keys() <= defined, "undeclared triangular unknown")
    return {k: v for k, v in wire.items() if k != "unknowns"}


class V3Equations:
    """Acyclic definitions uniquely determine each witness, subject to checked side conditions."""
    _typed_leaves = False

    def __init__(self, wire, names, *, sorts=None):
        self.sorts = dict(sorts or {})
        need(type(wire) is dict and set(wire)==FIELDS,"expected structured slots","malformed_encoding")
        need(all(type(wire[k]) is str and 1<=len(wire[k].strip())<=96 and wire[k].isprintable()
                 for k in ("target_entity","target_role","target_unit","requested")),"invalid target metadata")
        eqs, clauses = wire["equations"],wire["constraints"]
        need(type(eqs) is list and 1<=len(eqs)<=20 and type(clauses) is list and len(clauses)<=16,
             "equation budget","malformed_encoding")
        self.defs, self.constraints, self.output = {},[],wire["requested"]
        bound = set(names)
        for eq in eqs:
            need(type(eq) is str and len(eq)<=256,"equation encoding")
            pair = re.split(r"(?<![<>=!])==?(?!=)",eq)
            need(len(pair)==2,"expected one definition","malformed_encoding")
            name, rhs = map(str.strip,pair)
            need(IDENT.fullmatch(name) and "__" not in name and name not in bound
                 and not re.fullmatch("p[0-9]+",name),"invalid or redefined variable","unbound_symbol")
            node = tree(rhs)
            literal_leaf = self._typed_leaves and isinstance(node, ast.Constant)
            need((inputs(node) or literal_leaf) and set(inputs(node))<=bound,
                 "missing or precomputed input","unbound_symbol")
            _expr(node,{n:sp.Integer(1) for n in bound},sp.Integer)
            self.defs[name]=node
            bound.add(name)
        need(name==self.output,"requested variable must be final","wrong_projection")
        ancestors={self.output}
        for var,node in reversed(self.defs.items()):
            need(var in ancestors,"unrelated equation","unsupported_constraint")
            ancestors.update(inputs(node))
        self.dependencies=set(names)&ancestors
        for clause in clauses:
            test = tree(clause)
            need(isinstance(test,ast.Compare) and len(test.ops)==1 and type(test.ops[0]) in REL
                 and inputs(test) and set(inputs(test))<=bound,"unjustified constraint","unsupported_constraint")
            self.constraints.append((REL[type(test.ops[0])],test.left,test.comparators[0]))

    def solve(self, values, intervention=None):
        env = {k:sp.Rational(v.numerator,v.denominator) for k,v in values.items()}
        solved={}
        for name,node in self.defs.items():
            x = _expr(node,env,sp.Integer)
            if intervention and name==intervention[0]:
                x=sp.Rational(intervention[1])
            solved[name]=_rational(x)
            if self.sorts.get(name) == "integer" and solved[name].denominator != 1:
                raise ArithmeticError("nonintegral triangular witness")
            env[name]=x
        for relation,a,b in self.constraints:
            lhs,rhs=(_rational(_expr(t,env,sp.Integer)) for t in (a,b))
            if not relation(lhs,rhs):
                raise ArithmeticError("infeasible side condition")
        return solved

    def prove_unique(self, values, target):
        """Use actual equations, positive SAT witness and exclusion of every other answer."""
        solver=z3.Solver()
        solver.set(timeout=500)
        env={k:z3.Real(k) for k in values}
        for k,v in values.items():
            solver.add(env[k]==z3.RealVal(str(v)))
        for name,node in self.defs.items():
            rhs=_expr(node,env,z3.RealVal)
            env[name]=z3.Real(name)
            solver.add(env[name]==rhs)
            if self.sorts.get(name) == "integer":
                solver.add(z3.IsInt(env[name]))
            for term in ast.walk(node):
                if isinstance(term,ast.BinOp) and isinstance(term.op,ast.Div):
                    solver.add(_expr(term.right,env,z3.RealVal)!=0)
        for relation,a,b in self.constraints:
            solver.add(relation(_expr(a,env,z3.RealVal),_expr(b,env,z3.RealVal)))
        need(solver.check()==z3.sat,"missing solver witness")
        solver.add(env[self.output]!=z3.RealVal(str(target)))
        need(solver.check()==z3.unsat,"nonunique or unknown target","wrong_projection")


class Equations(V3Equations):
    """Dispatch on dependencies. Preserve declared sorts for every numeric proof."""
    def __new__(cls, wire, names):
        names = tuple(names)
        projection = triangular_wire(wire, names) if type(wire) is dict else wire
        if type(projection) is dict and "unknowns" in projection:
            from .affine_system import AffineSystem
            return AffineSystem(wire, names)
        instance = super().__new__(cls)
        instance._names = names
        instance.projection_wire = projection
        return instance

    def __init__(self, wire, names):
        sorts = wire.get("unknowns") if type(wire) is dict else None
        wire = self.projection_wire
        if type(wire) is dict and "slots" in wire:
            self._typed_leaves = True
            wire = {k: v for k, v in wire.items() if k != "slots"}
        super().__init__(wire, self._names, sorts=sorts)


class _Function:
    """A rational function as two small SymPy polynomials, without pole cancellation."""
    def __init__(self,a,b):
        for p in (a,b):
            need(len(p)<=64 and all(sum(m)<=20 for m in p) and
                 all(int(c).bit_length()<=256 for c in p.coeffs()),"symbolic budget")
        need(not b.is_zero,"identically zero denominator")
        self.a,self.b=a,b

    def __add__(self,x):
        return _Function(self.a*x.b+x.a*self.b,self.b*x.b)

    def __neg__(self):
        return _Function(-self.a,self.b)

    def __sub__(self,x):
        return self+(-x)

    def __mul__(self,x):
        return _Function(self.a*x.a,self.b*x.b)

    def __truediv__(self,x):
        return _Function(self.a*x.b,self.b*x.a)

    def same(self,x):
        return self.a*x.b==x.a*self.b

    def constant(self):
        return self.a.is_zero or self.a * self.b.LC == self.b * self.a.LC


class _FractionCalls(ast.NodeTransformer):
    """Desugar exact Fraction(x,y) for the symbolic cross-check, after sandbox validation."""
    def visit_Call(self,node):
        if not isinstance(node.func,ast.Name) or node.func.id!="Fraction":
            raise FidelityError("unsupported_constraint","Python operation lacks a symbolic lift")
        args=[self.visit(a) for a in node.args]
        return args[0] if len(args)==1 else ast.BinOp(args[0],ast.Div(),args[1])


def symbolic_pair(left,right,names):
    # The original, unsimplified expressions are still evaluated at every point.
    # Bound variables and use a sparse polynomial representation.
    from sympy.polys.rings import ring
    need(1<=len(names)<=32,"empty or oversized parameter domain")
    R,*symbols=ring(",".join(names),sp.ZZ)
    def literal(n):
        return _Function(R(n),R.one)
    def lift(defs):
        env={k:_Function(v,R.one) for k,v in zip(names,symbols)}
        for key,node in defs.items():
            env[key]=_expr(node,env,literal)
        return env
    a,b=lift(left),lift(right)
    need(a[next(reversed(left))].same(b[next(reversed(right))]),
         "different symbolic target functions","wrong_projection")
    return a,b


def _check_poles(domain,values,left,right):
    """Look for an extra undefined input, including poles hidden by cancellation."""
    env={k:z3.Real(k) for k in values}
    solver=z3.Solver()
    solver.set(timeout=500)
    for rule in domain:
        key=rule["id"]
        x=env[key]
        if rule["fixed"]:
            solver.add(x==z3.RealVal(str(values[key])))
        else:
            solver.add(x>0)
        if rule["upper"] is not None:
            solver.add(x<rule["upper"] if rule["upper_strict"] else x<=rule["upper"])
        if rule["sort"]=="integer":
            solver.add(z3.IsInt(x))
    def defined(defs):
        state=env.copy()
        guards=[]
        for key,node in defs.items():
            for expr in ast.walk(node):
                if isinstance(expr,ast.BinOp) and isinstance(expr.op,ast.Div):
                    guards.append(_expr(expr.right,state,z3.RealVal)!=0)
            state[key]=_expr(node,state,z3.RealVal)
        return z3.And(*guards) if guards else z3.BoolVal(True)
    solver.add(z3.Xor(defined(left),defined(right)))
    need(solver.check()==z3.unsat,"unknown or asymmetric pole in parameter domain")


def _alternatives(p,rule):
    x=Fraction(p["value"])
    if rule["fixed"]:
        return
    varied = (x+1,x-1,x*2,x/2,x*3,x*4,x+5,x+10,x+30,x+60,x/3,x/4,x+100,
              x+Fraction(1,10),x+Fraction(1,100),x*5,x*6,x*7,x*10)
    for value in dict.fromkeys(varied):
        cap=rule["upper"]
        if (value<=0 or x==value or (rule["sort"]=="integer" and value.denominator!=1)
                or (cap and (value>cap or (rule["upper_strict"] and value==cap)))
                or (rule["kind"]=="currency" and (value*100).denominator!=1)):
            continue
        yield value


def _strings(data):
    return {k:str(v) for k,v in data.items()}


def _feasible(actual,trial):
    # Retain observed whole nonnegative counts on the verification slice.
    return all(not (x>=0 and trial[k]<0 or x.denominator==1 and trial[k].denominator!=1)
               for k,x in actual.items())


def _align_v3(stem,wire,program):
    params=stem_numbers_with_spans(stem)
    domain=parameter_domain(params)
    values={p["id"]:Fraction(p["value"]) for p in params}
    need(domain and tuple(values)==program.names,"empty or mismatched parameter domain")
    system=V3Equations(wire,values)
    right={k:_FractionCalls().visit(tree(expr)) for k,expr in program.expressions.items()}
    actual=system.solve(values)
    output=actual[system.output]
    execution=program.run(values)
    need(output==execution["target"],"actual targets disagree","wrong_projection")
    system.prove_unique(values,output)
    observed={s["id"]:s["value"] for s in execution["steps"]}
    attempts=[]
    by_id={p["id"]:list(_alternatives(p,r)) for p,r in zip(params,domain,strict=True)}
    successful=set()
    for j in range(max(map(len,by_id.values()),default=0)):
        for k,options in by_id.items():
            if j>=len(options) or k in successful and len(attempts)>=3:
                continue
            different=dict(values,**{k:options[j]})
            try:
                state=system.solve(different)
            except ArithmeticError:
                continue
            if not _feasible(actual,state):
                continue
            other=program.run(different)
            y=state[system.output]
            need(y==other["target"],"perturbed targets disagree at "+k,"wrong_projection")
            if y==output:
                continue
            system.prove_unique(different,y)
            successful.add(k)
            attempts.append(dict(occurrence=k, inputs=_strings(different), target=str(y),
                                 python_target=str(other["target"]), sensitivity=True,
                                 witness=_strings(state), unique=True))
        if len(attempts)>=3 and successful>=system.dependencies:
            break
    need(len(attempts)>=3, "fewer than three distinct sensitive feasible perturbations")
    a,b=symbolic_pair(system.defs,right,tuple(values))
    _check_poles(domain,values,system.defs,right)
    need(not (system.dependencies-successful), "unvaried or insensitive dependency")
    # Intervene at each cut in addition to showing matching arithmetic. A
    # syntactic dependency (e.g. d-d) alone cannot authorize a pedagogical step.
    matches=[]
    for i,x in list(actual.items())[:-1]:
        if x==output or x in values.values() or isinstance(system.defs[i],ast.Name):
            continue
        for k,y in list(observed.items())[:-1]:
            if x!=y or not a[i].same(b[k]):
                continue
            try:
                changed=system.solve(values,(i,x+1))[system.output]
                peer=program.probe(values,k,x+1)
            except (ValueError,ArithmeticError):
                continue
            if changed==peer and changed!=output:
                matches.append(dict(primary=i,independent=k,kind="MEANINGFUL_DECISION",
                                    value=str(x), intervention=str(x+1), changed_target=str(changed)))
    from .open_decision import paths_for
    paths=paths_for(stem,values,system.defs,right,actual,observed,matches)
    return dict(status="VERIFIED", parameter_domain=domain, perturbations=attempts,
                constraints=wire["constraints"], witness=_strings(actual),
                actual_inputs=_strings(values), target=str(output), python_target=str(execution["target"]),
                symbolic_identity=True, symmetric_poles=True, actual_unique=True, shared_decisions=matches,
                unvaried=sorted(set(values)-successful),
                trace=[dict(s,value=str(s["value"])) for s in execution["steps"]]),paths


def _guards(node, env):
    return [_expr(e.right, env, z3.RealVal) != 0 for e in ast.walk(node)
            if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Div)]


def _source_checks(source, names):
    need(type(source) is dict and source.get("expression") and source.get("required"),
         "missing independent source proof", "uncertain_source")
    expr = tree(source["expression"])
    required = set(source["required"])
    need(set(inputs(expr)) == required and required <= set(names),
         "incomplete independent source coordinates", "uncertain_source")
    clauses = []
    for clause in source.get("constraints", ()):
        t = tree(clause)
        relations = {**REL, ast.Eq: operator.eq}
        need(isinstance(t, ast.Compare) and len(t.ops) == 1 and type(t.ops[0]) in relations
             and set(inputs(t)) <= set(names), "invalid source bound")
        clauses.append((relations[type(t.ops[0])], t.left, t.comparators[0]))
    integral = tuple(tree(e) for e in source.get("integers", ()))
    need(all(set(inputs(e)) <= set(names) for e in integral), "invalid source sort")
    return expr, clauses, integral


def _source_value(checked, values):
    expr, clauses, integral = checked

    def value(node):
        x = _expr(node, values, Fraction)
        if max(x.numerator.bit_length(), x.denominator.bit_length()) > 256:
            raise ArithmeticError("oversized source rational")
        return x

    if any(not op(value(a), value(b)) for op, a, b in clauses):
        raise ArithmeticError("outside source bounds")
    if any(value(e).denominator != 1 for e in integral):
        raise ArithmeticError("outside source integer domain")
    return value(expr)


def _integral_polynomial(node, variables):
    if isinstance(node, ast.Name):
        return node.id in variables
    if isinstance(node, ast.Constant):
        return type(node.value) is int
    if isinstance(node, ast.UnaryOp):
        return _integral_polynomial(node.operand, variables)
    return (isinstance(node, ast.BinOp) and type(node.op) in (ast.Add, ast.Sub, ast.Mult)
            and all(_integral_polynomial(child, variables) for child in (node.left, node.right)))


def _universal_domain(domain, values, checked, system, right, *, balance=False):
    """Exclude shared and asymmetric holes before adding any candidate constraints.

    For a separate formal source, prove its domain is preserved. With lexical
    evidence only, certify the wire identity on an explicit feasible domain.
    """
    expr, clauses, integral = checked
    env = {k: z3.Real(k) for k in values}
    solver = z3.Solver()
    solver.set(timeout=500)
    for rule in domain:
        key = rule["id"]
        x = env[key]
        if rule["fixed"]:
            solver.add(x == z3.RealVal(str(values[key])))
        if rule["lower"] is not None:
            solver.add(x > rule["lower"] if rule["strict"] else x >= rule["lower"])
        if rule["upper"] is not None:
            solver.add(x < rule["upper"] if rule["upper_strict"] else x <= rule["upper"])
        if rule["sort"] == "integer":
            solver.add(z3.IsInt(x))
    for relation, a, b in clauses:
        solver.add(*_guards(a, env), *_guards(b, env))
        solver.add(relation(_expr(a, env, z3.RealVal), _expr(b, env, z3.RealVal)))
    # Establish the base obligations before any integrality restriction on
    # derived expressions. Integer-valued witnesses cannot hide a shared pole.
    guards = _guards(expr, env) if expr is not None else []
    for node in integral:
        guards.extend(_guards(node, env))

    def defined(defs):
        state = env.copy()
        for key, node in defs.items():
            guards.extend(_guards(node, state))
            state[key] = _expr(node, state, z3.RealVal)
        return state

    left = defined(system.defs)
    defined(right)
    for d in getattr(system, "guards", ()):
        guards.extend(_guards(d, env))
        guards.append(_expr(d, env, z3.RealVal) != 0)
    for _, a, b in system.constraints:
        guards.extend(_guards(a, left))
        guards.extend(_guards(b, left))
    if guards:
        need(solver.check(z3.Not(z3.And(*guards))) == z3.unsat,
             "shared, asymmetric or unresolved pole or elimination pivot")
    for node in integral:
        solver.add(z3.IsInt(_expr(node, env, z3.RealVal)))
    actual = [env[k] == z3.RealVal(str(v)) for k, v in values.items()]
    need(solver.check(*actual) == z3.sat, "no positive source-domain witness")
    conditions = [op(_expr(a, left, z3.RealVal), _expr(b, left, z3.RealVal))
                  for op, a, b in system.constraints]
    if expr is None:
        # No third polynomial is available for unrestricted natural language.
        # Pole checks above do not assume candidate constraints or integrality.
        # Below, verify the actual point. The two programs agree on their
        # common feasible domain, including all independently checked trials.
        for condition in conditions:
            if solver.check(z3.Not(condition)) == z3.unsat:
                continue
            # A stated remaining amount can carry a positive/nonnegative
            # balance guard. Prove equivalence to that sign on the whole box.
            target = left[system.output]
            need(balance and any(solver.check(z3.Xor(condition, sign)) == z3.unsat
                                 for sign in (target >= 0, target > 0)),
                 "unjustified restriction on occurrence domain", "unsupported_constraint")
        solver.add(*conditions)
        for key, sort in getattr(system, "sorts", {}).items():
            if sort == "integer":
                solver.add(z3.IsInt(left[key]))
        need(solver.check(*actual) == z3.sat, "infeasible projection domain")
        return
    # A matching rational identity is a complete proof of the sort when the
    # source integer expression has a different denominator factorization.
    variables = {r["id"] for r in domain if r["sort"] == "integer"}
    for k, sort in getattr(system, "sorts", {}).items():
        if sort == "integer" and not _integral_polynomial(system.defs[k], variables):
            witnesses = [*integral, *(ast.Name(id=r["id"], ctx=ast.Load())
                                      for r in domain if r["sort"] == "integer")]
            if not any(_same_expr(system.defs[k], node, values) for node in witnesses):
                conditions.append(z3.IsInt(left[k]))
    if conditions:
        need(solver.check(z3.Not(z3.And(*conditions))) == z3.unsat,
             "side condition or sort shrinks source domain", "unsupported_constraint")


def _same_expr(a, b, values):
    try:
        symbolic_pair({"a": a}, {"b": b}, tuple(values))
    except FidelityError as exc:
        if exc.cause != "wrong_projection":
            raise
        return False
    return True


def _decision_cuts(system, program, values, actual, observed, a, b, right):
    """Witness a uniquely paired live operation, including its ordered operands."""
    from collections import Counter
    if hasattr(system, "relations"):
        return []  # elimination order is a certificate, never a learner choice
    matches = []
    output = actual[system.output]
    for i, x in list(actual.items())[:-1]:
        u = system.defs[i]
        if (x == output or x in values.values() or not isinstance(u, ast.BinOp)
                or a[i].same(a[system.output])):
            continue
        for k, y in list(observed.items())[:-1]:
            v = right[k]
            if (x != y or not a[i].same(b[k]) or not isinstance(v, ast.BinOp)
                    or type(u.op) is not type(v.op)):
                continue

            def operands(node, symbols):
                def literal(n):
                    ring = symbols[next(iter(values))].a.ring
                    return _Function(ring(n), ring.one)
                return [_expr(t, symbols, literal) for t in (node.left, node.right)]

            p, q = operands(u, a), operands(v, b)
            if any(a[i].same(term) for term in p) or a[i].constant():
                continue
            if not (all(x1.same(x2) for x1, x2 in zip(p, q)) or
                    isinstance(u.op, (ast.Mult, ast.Add)) and
                    all(x1.same(x2) for x1, x2 in zip(p, reversed(q)))):
                continue
            for cut in (x+1, x-1, x*2, x/2):
                try:
                    state = system.solve(values, (i, cut))
                    peer = program.probe(values, k, cut)
                except (ValueError, ArithmeticError):
                    continue
                if state[system.output] == peer and peer != output and _feasible(actual, state):
                    matches.append(dict(primary=i, independent=k, kind="MEANINGFUL_DECISION",
                                        value=str(x), intervention=str(cut), changed_target=str(peer)))
                    break
    counts = {key: Counter(m[key] for m in matches) for key in ("primary", "independent")}
    return [m for m in matches if all(c[m[key]] == 1 for key, c in counts.items())]


def _trials(p, rule):
    """Include adjacent fractions, even increments and monetary variations."""
    x = Fraction(p["value"])
    if rule["fixed"]:
        return []
    nearby = {"percentage": [x-5, x+5], "currency": [x+10, x/2],
              "fraction": [x-Fraction(1, 6), x/2]}.get(rule["kind"], [])
    for value in dict.fromkeys([*nearby, x+1, x-1, x+2, x-2, Fraction(1), *_alternatives(p, rule)]):
        cap = rule["upper"]
        if (value <= 0 or value == x or (rule["sort"] == "integer" and value.denominator != 1)
                or (cap and (value > cap or rule["upper_strict"] and value == cap))
                or (rule["kind"] == "currency" and (value*100).denominator != 1)):
            continue
        yield value


def checked_domain(params, source):
    """Attach source-side endpoints independently of the lowerer's assumptions."""
    rules = parameter_domain(params)
    for rule in rules:
        if rule["kind"] in ("fraction", "percentage"):
            rule["upper_strict"] = False
        if rule["id"] in source.get("nonnegative", ()):
            rule.update(lower=0, strict=False, fixed=False)
        if rule["id"] in source.get("fixed", ()):
            rule["fixed"] = True
    return rules


def align(stem, wire, program, *, source=None):
    """Reconcile independently with the source and with each other, without retries."""
    if not program.origins:
        need(source is None, "legacy Python trace forbidden in scalar policy")
        return _align_v3(stem, wire, program)
    params = stem_numbers_with_spans(stem)
    domain = checked_domain(params, source or {})
    values = {p["id"]: Fraction(p["value"]) for p in params}
    need(domain and tuple(values) == program.names, "empty or mismatched parameter domain")
    lexical = isinstance(source,dict) and source.get("kind") == "lexical"
    if lexical:
        from .open_domain_screen import obligations
        need(source == obligations(stem,params), "stale occurrence domain", "uncertain_source")
    independent = not lexical or "expression" in source
    checked = _source_checks(source, values) if independent else (None, (), ())
    required = set(source["required"])
    free = required - set(source.get("fixed", ()))
    system = Equations(wire, values)
    if lexical:
        from .roundtrip_audit import operation_audit
        operation_audit(stem, wire, system=system)
    right = {k: tree(expr) for k, expr in program.expressions.items()}
    need(len(right) <= 20, "common graph budget")
    original = ([side for pair in system.relations for side in pair] if hasattr(system, "relations")
                else list(system.defs.values()))
    licensed = set(source.get("constants", ()))
    for expr in (*original, *right.values()):
        need(all(n.value in licensed for n in ast.walk(expr) if isinstance(n, ast.Constant)),
             "unlicensed constant in projection", "unsupported_constraint")
    for _, lhs, rhs in system.constraints:
        for expr in (lhs, rhs):
            need(set(inputs(expr)) <= (required | set(system.defs)) and
                 all(n.value in licensed | {0, 1} for n in ast.walk(expr) if isinstance(n, ast.Constant)),
                 "unjustified constraint coordinate or literal", "unsupported_constraint")
    right_ids = set().union(*(set(inputs(node)) for node in right.values())) & set(values)
    need(system.dependencies == required == right_ids,
         "missing, inactive or spurious occurrence dependency", "wrong_projection")

    def check_subsets(point, target):
        if source.get("balance") and target < 0:
            raise ArithmeticError("negative remaining amount")
        for pid in source.get("subsets", ()):
            target *= point[pid] / (100 if params[int(pid[1:])]["kind"] == "percentage" else 1)
            if target.denominator != 1:
                raise ArithmeticError("outside source integer domain")

    actual = system.solve(values)
    output = actual[system.output]
    execution = program.run(values)
    need(output == execution["target"] and (not independent or output == _source_value(checked, values)),
         "actual targets disagree with source or peer", "wrong_projection")
    check_subsets(values, output)
    system.prove_unique(values, output)
    a, b = symbolic_pair(system.defs, right, tuple(values))
    if independent:
        symbolic_pair(system.defs, {"#source": checked[0]}, tuple(values))
    _universal_domain(domain, values, checked, system, right, balance=source.get("balance", False))
    if hasattr(system, "relations"):
        system.prove_elimination(tuple(values))
    observed = {s["id"]: s["value"] for s in execution["steps"]}
    attempts = []
    by_id = {p["id"]: list(_trials(p, r))
             for p, r in zip(params, domain, strict=True) if p["id"] in free}
    successful = set()
    for j in range(max(map(len, by_id.values()), default=0)):
        for k, options in by_id.items():
            if j >= len(options) or k in successful and len(attempts) >= 3:
                continue
            different = dict(values, **{k: options[j]})
            try:
                state = system.solve(different)
                if independent:
                    expected = _source_value(checked, different)
                check_subsets(different, state[system.output])
            except ArithmeticError:
                continue
            other = program.run(different)
            y = state[system.output]
            need(y == other["target"] and (not independent or y == expected),
                 "perturbed targets disagree at " + k, "wrong_projection")
            if y == output:
                continue
            system.prove_unique(different, y)
            successful.add(k)
            attempts.append(dict(occurrence=k, inputs=_strings(different), target=str(y),
                                 python_target=str(other["target"]), sensitivity=True,
                                 witness=_strings(state), unique=True))
        if len(attempts) >= 3 and successful == free:
            break
    need(len(attempts) >= 3, "fewer than three distinct sensitive feasible perturbations")
    need(successful == free, "unvaried or insensitive dependency")
    unchanged = []
    for key in sorted(set(values) - required):
        changed = dict(values, **{key: values[key]+1})
        need(output == system.solve(changed)[system.output] == program.run(changed)["target"],
             "nonoperand influences live computation")
        unchanged.append(key)
    matches = _decision_cuts(system, program, values, actual, observed, a, b, right)
    from .open_decision import paths_for
    projection = {system.output: system.defs[system.output]} if hasattr(system, "relations") else system.defs
    paths = paths_for(stem, values, projection, right, actual, observed, matches)
    receipt = dict(status="VERIFIED", parameter_domain=domain, perturbations=attempts,
                   constraints=wire["constraints"], witness=_strings(actual),
                   actual_inputs=_strings(values), target=str(output), python_target=str(execution["target"]),
                   symbolic_identity=True, symmetric_poles=True, actual_unique=True,
                   source_totality=independent, bidirectional_projection=True,
                   proof_scope="source_expression" if independent else "wire_identity_on_feasible_domain",
                   shared_decisions=matches,
                   unvaried=sorted(set(values)-successful), invariant_nonoperands=unchanged,
                   dependencies=sorted(required), free_dependencies=sorted(free),
                   origins=[asdict(o) for o in program.origins], returned=program.returned,
                   python_bindings=list(program.bindings),
                   trace=[dict(s, value=str(s["value"])) for s in execution["steps"]])
    if hasattr(system, "certificate"):
        receipt["elimination"] = dict(system.certificate, bidirectional=True)
    elif system.sorts:
        receipt["sorts"] = system.sorts.copy()
    return receipt, paths
