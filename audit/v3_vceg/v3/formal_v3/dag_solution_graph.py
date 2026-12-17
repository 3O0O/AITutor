"""Derive a solution DAG from executable mathematics and its ordered projections.

A constraint node denotes selection of a relation, not assignment of a number.
A solve node projects the feasible relation onto a scalar. Its prerequisites
are reduced by counterexample checks: an edge from an equality or inequality
is retained only if its removal admits a different projection. Counting uses
a counterexample assignment gained by omitting the predicate. For an extremum,
the comparison also excludes a strictly better attainable objective.

The work guard sees setup equations and arithmetic as alternative routes.
Private solver assignments are used to check projections and protect blanks.
They never become public operands or steps in the student's solution.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, replace
from fractions import Fraction
from functools import lru_cache
import operator
import re
import unicodedata

import sympy as sp

from .ir import ExecutableProblemGraph, SolutionGraph, SolutionStep
from .sandbox_solver import check_sat, exact_expression_tree, solve_graph


@dataclass(frozen=True)
class DAGNode:
    id: str
    kind: str
    operation: str
    expression: str
    inputs: tuple[str, ...]
    origins: tuple[tuple[str, int], ...] = ()

    @property
    def output(self):
        return self.id


@dataclass(frozen=True)
class ConstraintDAG:
    source: ExecutableProblemGraph
    nodes: tuple[DAGNode, ...]
    solution: SolutionGraph
    terminals: tuple[str, ...]
    _facts: tuple
    _answers: tuple
    proof: tuple

    @property
    def public_facts(self):
        return dict(self._facts)

    @property
    def protected_answers(self):
        return dict(zip(self.terminals, self._answers, strict=True))

    def nodes_for_origin(self, kind, index):
        """Return relation/projection roots belonging to this exact source position."""
        return tuple(n.id for n in self.nodes if (kind, index) in n.origins)

    def certify_reachability(self, selected, *, path=None, outputs=None, groups=None,
                             decision_ids=None, prior_disclosures=(), candidate_hint=(),
                             validated_learner_steps=()):
        """Require a true descendant in every slot and all conjunctive prerequisites."""
        selected = (selected,) if isinstance(selected, str) else tuple(selected)
        if not selected or not set(selected) <= {n.id for n in self.nodes if n.origins}:
            raise ValueError("missing or ungrounded selected relation")
        if outputs is not None and tuple(outputs) != self.terminals:
            raise ValueError("wrong ordered requested projection")
        ancestors = {}
        for n in self.nodes:
            ancestors[n.id] = {n.id}.union(*(ancestors[k] for k in n.inputs))
        required = set.union(*(ancestors[t] for t in self.terminals))
        if not set(selected) <= required:
            raise ValueError("selected substep is disconnected from the requested outputs")
        # A match can consume several relations *jointly*. Only a complete
        # occurrence can justify a blank. A repeated schema may have a distinct
        # occurrence for each blank, with different source constraint positions.
        groups = (selected,) if groups is None else tuple(tuple(g) for g in groups)
        if not groups or any(not g for g in groups) or set().union(*map(set, groups)) != set(selected):
            raise ValueError("incomplete or unselected relation in occurrence groups")
        terminal_supports = tuple(ancestors[t] for t in self.terminals)
        if any(not any(set(g) <= a for g in groups) for a in terminal_supports):
            raise ValueError("a complete matched substep does not reach every ordered blank")
        if any(not any(set(g) <= a for a in terminal_supports) for g in groups):
            raise ValueError("complete matched substep is disconnected")
        full = tuple(n.id for n in self.nodes if n.id in required)
        if path is not None and tuple(path) != full:
            raise ValueError("incomplete, substituted, or out-of-order dependency path")
        # Reachability alone is a relational proof. It must never manufacture
        # an unfinished step out of the final result, an upstream operand or a
        # different open operation. The matcher supplies only the corresponding
        # elementary occurrences in the proved relation, in preference order.
        from .work_left_guard import public_closure, require_open_decision
        closure = public_closure(self.solution, self.public_facts, prior_disclosures, candidate_hint,
                                 protected_answers=self.protected_answers, public_stem=self.source.stem,
                                 validated_learner_steps=validated_learner_steps)
        common = set.intersection(*terminal_supports) - set(self.terminals)
        candidates = selected if decision_ids is None else tuple(decision_ids)
        witness, matched = None, {}
        for key in candidates:
            if key not in common or not any(key in ancestors[origin] for origin in selected):
                continue
            node = next(n for n in self.nodes if n.id == key)
            if node.kind != "MEANINGFUL_DECISION":
                continue
            by_route = {item["route"]: [key] for item in closure["coverage_obligations"]}
            try:
                require_open_decision(closure, by_route)
            except ValueError:
                continue
            witness = dict(step_id=key, operation=node.operation, output=node.output)
            matched = by_route
            break
        return dict(path=full, outputs=self.terminals, selected=selected, **closure,
                    matched_decision_ids_by_route=matched, unfinished_target_operation=witness)


_BINARY = {ast.Add: ("add", operator.add), ast.Sub: ("subtract", operator.sub),
           ast.Mult: ("multiply", operator.mul), ast.Div: ("divide", operator.truediv),
           ast.Pow: ("power", operator.pow)}


def _names(tree):
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}


def _comparison(node):
    return isinstance(node, ast.Compare) and len(node.ops) == 1


def _sympy(node, env, literal):
    """Interpret the scalar subset of the validated IR without evaluating strings."""
    if isinstance(node, ast.Name):
        return env[node.id]
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return literal(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        a = _sympy(node.operand, env, literal)
        return -a if isinstance(node.op, ast.USub) else a
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        a = _sympy(node.left, env, literal)
        b = sp.Integer(node.right.value) if isinstance(node.op, ast.Pow) else _sympy(node.right, env, literal)
        return _BINARY[type(node.op)][1](a, b)
    raise ValueError("not scalar arithmetic")


def _scalar_literal(value):
    if type(value) is bool:
        return str(value)
    if isinstance(value, (list, tuple)) and all(type(v) is int for v in value):
        return "{" + ",".join(map(str, value)) + "}" if value else "set()"
    q = Fraction(str(value))
    return str(q)


class _Builder:
    def __init__(self, source, solved, timeout):
        self.g = source
        self.solved = solved
        self.timeout = timeout
        self.nodes = []
        self.steps = []
        self.facts = {}
        self.relations = {}
        self.proofs = []
        self.trees = tuple(exact_expression_tree(c.expression) for c in source.constraints)
        self.symbols = {s.name: s for s in source.symbols}
        self.used = set(self.symbols)
        self.series = 0
        stem = unicodedata.normalize("NFKC", source.stem).replace("$", "")
        stem = re.sub(r"\[\s*(?:qid\s*:?\s*)?\d+\s*\]|\bqid\s*:?\s*\d+\b", " ", stem, flags=re.I)
        self.citations = set(re.findall(r"(?<![\d.])\d+(?:\.\d+)?(?![\d.])", stem))
        self.surface = re.sub(r"\s+", "", stem.replace(r"\times", "*").replace(r"\div", "/")
                              .replace("×", "*").replace("÷", "/").replace("−", "-"))
        self.givens_by_value = {}
        self.expression_nodes = {}

    def new(self, kind, op, expr, inputs=(), origins=(), *, guard=True, name=None, guard_expr=None):
        deps = tuple(dict.fromkeys(inputs))
        if name is None:
            while (name := f"dag{self.series}") in self.used:
                self.series += 1
            self.series += 1
        self.used.add(name)
        if len(self.nodes) >= 120:
            raise ValueError("synthesized DAG exceeds bounded graph size")
        # The projection body and the wrapper that returns it both fix an
        # answer. Keep its expression in the separate whole-text disclosure
        # graph so handing out the formula is still detectable.
        classification = kind
        if any(k == "slot" for k, _ in origins):
            classification = "TERMINAL_ANSWER"
        elif kind == "MEANINGFUL_DECISION" and not guard:
            classification = "ROUTINE_EVAL"
        self.nodes.append(DAGNode(name, classification, op, expr, deps, tuple(origins)))
        if kind != "GIVEN":
            text = expr if guard_expr is None else guard_expr
            self.steps.append(SolutionStep(name, op, text, name, deps,
                                           guard and kind == "MEANINGFUL_DECISION"))
        return name

    def literal(self, value):
        s = str(value)
        if s not in self.citations:
            return s
        if s not in self.givens_by_value:
            key = self.new("GIVEN", "public_operand", s)
            self.givens_by_value[s] = key
            self.facts[key] = s
        return self.givens_by_value[s]

    def support(self, expr, answer, indices=None):
        """Find an irreducible sufficient set on the *original* typed domains."""
        active = list(range(len(self.trees)) if indices is None else indices)
        sense = self.g.objective.sense
        if sense != 'count':
            bad = f"(({expr}) != ({_scalar_literal(answer)}))"
            if sense in ('maximize', 'minimize'):
                bound = _scalar_literal(self.solved.certificate['optimum'])
                obj = self.g.objective.expression
                cmp = '>' if sense == 'maximize' else '<'
                bad = f"(({obj}) {cmp} ({bound})) or ((({obj}) == ({bound})) and {bad})"
        for i in tuple(active):
            rest = [self.g.constraints[j].expression for j in active if j != i]
            query = f"not ({self.g.constraints[i].expression})" if sense == 'count' else bad
            tested = check_sat(self.g.symbols, [*rest, query], timeout_ms=self.timeout)
            if tested.status == "UNKNOWN" and "may be undefined" in tested.reason:
                # Deletion can remove an original positivity constraint. Probe
                # on the natural domain of the retained partial operators, as
                # undefined arithmetic is not a counterexample assignment.
                parts = [exact_expression_tree(e) for e in (*rest, query)]
                guards = tuple(dict.fromkeys(f"({ast.unparse(n.right)}) != 0"
                                             for part in parts for n in ast.walk(part)
                                             if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Div, ast.Mod))))
                if guards:
                    tested = check_sat(self.g.symbols, [*guards, *rest, query], timeout_ms=self.timeout)
            if tested.status == 'UNSAT':
                active.remove(i)
            elif tested.status != 'SAT':
                raise ValueError(f"unable to certify constraint dependency: {tested.reason}")
        self.proofs.append((expr, tuple(active), "deletion counterexamples", sense))
        return tuple(active)

    def arithmetic(self, tree):
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant):
                if type(node.value) is not int:
                    return False
            elif isinstance(node, ast.Name):
                spec = self.symbols.get(node.id)
                if (spec is None or spec.domain in ("boolean", "finite_set") or
                        not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,47}", node.id)):
                    return False
            elif not isinstance(node, (ast.Load, ast.BinOp, ast.UnaryOp, ast.UAdd,
                                       ast.USub, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
                return False
        return True

    def relation(self, i):
        if i not in self.relations:
            tree = self.trees[i]
            deps = []
            for n in ast.walk(tree):
                if isinstance(n, ast.Constant) and type(n.value) is int:
                    v = self.literal(n.value)
                    if v in self.facts:
                        deps.append(v)
            raw = ast.unparse(tree)
            # An inequality/domain predicate has no supported verbal-equivalence
            # recognizer in the guard. Charge it zero decisions conservatively.
            has_equation = (_comparison(tree) and isinstance(tree.ops[0], ast.Eq) and
                            self.arithmetic(tree.left) and self.arithmetic(tree.comparators[0]))
            self.relations[i] = self.new("MEANINGFUL_DECISION", "select_constraint", raw, deps,
                                         (("constraint", i),), guard=has_equation,
                                         guard_expr=raw if has_equation else "predicate")
        return self.relations[i]

    def parameter(self, value):
        # Preserve known algebraic identities. Larger public magnitudes remain
        # symbols throughout elimination, preventing a solver answer as a step.
        name = self.literal(value)
        return sp.Symbol(name) if name in self.facts and value != 0 else sp.Integer(value)

    def closed_formula(self, tree, core):
        """Optional alternative work-left route from exact linear elimination."""
        if not core or len(core) > 9 or len(self.symbols) > 6:
            return None
        env = {}
        for name, spec in self.symbols.items():
            if spec.lower is not None and spec.lower == spec.upper:
                q = Fraction(str(spec.lower))
                env[name] = self.parameter(q.numerator) / (sp.Integer(1) if q.denominator == 1 else self.parameter(q.denominator))
            else:
                env[name] = sp.Symbol(name)
        try:
            eqs = []
            for i in core:
                row = self.trees[i]
                if not _comparison(row) or not isinstance(row.ops[0], ast.Eq):
                    return None
                eqs.append(_sympy(row.left, env, self.parameter) -
                           _sympy(row.comparators[0], env, self.parameter))
            unknown = tuple(v for k, v in env.items() if v == sp.Symbol(k))
            if not unknown:
                return None
            values = list(sp.linsolve(eqs, unknown))
            if len(values) != 1:
                return None
            v = _sympy(tree, env, self.parameter).subs(dict(zip(unknown, values[0])), simultaneous=True)
            if not v.free_symbols or not v.free_symbols <= {sp.Symbol(k) for k in self.facts}:
                return None
            if sp.count_ops(v) > 35:
                return None
            return v
        except (ValueError, TypeError, KeyError, ArithmeticError, sp.PolynomialError):
            return None

    def scalar(self, tree, sources, origin=None):
        """Lower the literal AST into topologically ordered arithmetic nodes."""
        # Canonicalize repeated additive terms before making a DAG. Reusing
        # a product such as a*b in three summands both represents its true
        # dependency and keeps the work guard's expansion bounded.
        if isinstance(tree, ast.BinOp) and isinstance(tree.op, ast.Add):
            def terms(n):
                if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
                    return terms(n.left) + terms(n.right)
                return [n]
            terms_list = terms(tree)
            if len(terms_list) >= 4 and len({ast.dump(n) for n in terms_list}) < len(terms_list):
                args = [self.scalar(n, sources) for n in terms_list]
                raw = " + ".join(args)
                public = re.sub(r"\s+", "", ast.unparse(tree)) in self.surface
                return self.new("ROUTINE_EVAL" if public else "MEANINGFUL_DECISION",
                                "add", raw, (n for n in args if n in self.used),
                                () if origin is None else (origin,))
        origins = () if origin is None else (origin,)
        key = (ast.dump(tree), tuple((name, sources[name]) for name in sorted(_names(tree)) if name in sources))
        if origin is None and key in self.expression_nodes:
            return self.expression_nodes[key]
        if isinstance(tree, ast.Name):
            return sources[tree.id]
        if isinstance(tree, ast.Constant) and type(tree.value) is int:
            return self.literal(tree.value)
        if isinstance(tree, ast.BinOp) and type(tree.op) in _BINARY:
            lhs = self.scalar(tree.left, sources)
            rhs = self.scalar(tree.right, sources)
            expr = ast.unparse(ast.BinOp(exact_expression_tree(lhs), tree.op, exact_expression_tree(rhs)))
            public = re.sub(r"\s+", "", ast.unparse(tree)) in self.surface
            result = self.new("ROUTINE_EVAL" if public else "MEANINGFUL_DECISION",
                              _BINARY[type(tree.op)][0], expr, (n for n in (lhs, rhs) if n in self.used), origins)
            self.expression_nodes[key] = result
            return result
        if isinstance(tree, ast.UnaryOp) and isinstance(tree.op, (ast.USub, ast.UAdd)):
            operand = self.scalar(tree.operand, sources)
            return self.new("ROUTINE_EVAL", "apply_sign", ast.unparse(ast.UnaryOp(tree.op, exact_expression_tree(operand))),
                            (operand,) if operand in self.used else (), origins)
        raise ValueError("non-scalar slot requires a certified relational projection")

    def alternative(self, terminal, expr, name):
        """Add a real, disclosable alternative setup for the work guard only."""
        deps = tuple(sorted(str(k) for k in expr.free_symbols))
        self.steps.append(SolutionStep(name, "evaluate_eliminated_expression", str(expr), terminal, deps, True))
        # Verbal operand bindings require a DAG of elementary binary actions.
        # Keep the single-expression route for whole-formula disclosures. On
        # small, entirely public formulas add the compositional verbal route.
        tree = exact_expression_tree(str(expr))
        ops = [n for n in ast.walk(tree) if isinstance(n, ast.BinOp)]
        if not 1 < len(ops) <= 4 or any(type(n.op) not in (ast.Add, ast.Sub, ast.Mult, ast.Div) for n in ops):
            return
        if any(not isinstance(n, (ast.BinOp, ast.Name, ast.Load, ast.Add, ast.Sub, ast.Mult, ast.Div))
               for n in ast.walk(tree)):
            return
        counter = 0
        def split(n, last=False):
            nonlocal counter
            if isinstance(n, ast.Name):
                return n.id
            left, right = split(n.left), split(n.right)
            while (step_id := f"{name}_part{counter}") in self.used:
                counter += 1
            self.used.add(step_id)
            counter += 1
            output = terminal if last else step_id
            body = ast.unparse(ast.BinOp(ast.Name(left), n.op, ast.Name(right)))
            self.steps.append(SolutionStep(step_id, _BINARY[type(n.op)][0], body, output,
                                           tuple(dict.fromkeys((left, right))), True))
            return output
        split(tree, last=True)

    def inverse(self, tree, core):
        """Isolate the requested coordinate in one *actual* equation, if possible.

        Keep the operand order when moving a subtraction or division. Prefer a
        short expression with an explicitly fixed starting quantity. Thus a
        requested change can end in final-minus-initial instead of a final stock.
        """
        if not isinstance(tree, ast.Name) or self.g.objective.sense != "exact":
            return ()
        var = tree.id
        candidates = []
        for i in core:
            row = self.trees[i]
            if not _comparison(row) or not isinstance(row.ops[0], ast.Eq):
                continue
            if sum(isinstance(n, ast.Name) and n.id == var for n in ast.walk(row)) != 1:
                continue
            a, b = row.left, row.comparators[0]
            if var in _names(b):
                a, b = b, a
            while isinstance(a, ast.BinOp) and type(a.op) in (ast.Add, ast.Sub, ast.Mult, ast.Div):
                left = var in _names(a.left)
                child, other = (a.left, a.right) if left else (a.right, a.left)
                if isinstance(a.op, ast.Add):
                    b = ast.BinOp(b, ast.Sub(), other)
                elif isinstance(a.op, ast.Mult):
                    b = ast.BinOp(b, ast.Div(), other)
                elif isinstance(a.op, ast.Sub):
                    b = ast.BinOp(b, ast.Add(), other) if left else ast.BinOp(other, ast.Sub(), b)
                else:
                    b = ast.BinOp(b, ast.Mult(), other) if left else ast.BinOp(other, ast.Div(), b)
                a = child
            if not isinstance(a, ast.Name) or a.id != var or not isinstance(b, ast.BinOp):
                continue
            names = _names(b)
            fixed = {k for k in names if k in self.symbols and self.symbols[k].lower is not None and
                     self.symbols[k].lower == self.symbols[k].upper}
            # The closure enumerates inlined operand representations. Retain
            # the relational and single closed-form routes for wider systems.
            if len(names - fixed) > 2:
                continue
            candidates.append((len(names - fixed), -len(fixed), len(list(ast.walk(b))), i, b))
        for *_, i, b in sorted(candidates, key=lambda item: item[:-1]):
            # Cancellation in an inverse can be illegal when its divisor is zero.
            query = [self.g.constraints[j].expression for j in core]
            tested = check_sat(self.g.symbols, [*query, f"{var} != ({ast.unparse(b)})"], timeout_ms=self.timeout)
            if tested.status == "UNSAT":
                return i, b
        return ()

    def formula_route(self, output, tree, core, value):
        formula = self.closed_formula(tree, core)
        if formula is not None:
            evaluated = formula.subs({sp.Symbol(k): sp.Rational(v) for k, v in self.facts.items()})
            if evaluated == sp.Rational(str(value)):
                self.alternative(output, formula, output + "_formula")

    def sources(self, tree, core, target, slot_value):
        sources = {}
        for name in sorted(_names(tree) & self.symbols.keys()):
            spec = self.symbols[name]
            if spec.lower is not None and spec.lower == spec.upper:
                lit = self.literal(spec.lower)
                if lit in self.facts:
                    sources[name] = lit
                    continue
            if name == target:
                value = slot_value
                subcore = core
            elif name in self.solved.witness and self.g.objective.sense == "exact":
                value = self.solved.witness[name]
                # A ratio may be determined although its numerator and denominator
                # can each vary freely. Never project an arbitrary model coordinate.
                query = [self.g.constraints[j].expression for j in core]
                bad = f"{name} != ({_scalar_literal(value)})"
                if check_sat(self.g.symbols, [*query, bad], timeout_ms=self.timeout).status != "UNSAT":
                    return None
                subcore = self.support(name, value, core)
            else:
                return None
            dep = tuple(self.relation(i) for i in subcore)
            sources[name] = self.new("ROUTINE_EVAL", "project_feasible_coordinate", name, dep)
            if name != target:
                self.formula_route(sources[name], exact_expression_tree(name), subcore, value)
        return sources

    def build_slot(self, idx):
        slot = self.g.requested_slots[idx]
        value = self.solved.answers[idx]
        origin = ("slot", idx)
        core = self.support(slot.expression, value)
        relations = tuple(self.relation(i) for i in core)
        sense = self.g.objective.sense
        if sense == "count":
            body = self.new("MEANINGFUL_DECISION", "count_feasible_assignments", "count",
                            relations, (origin,), guard=False)
            final_op = "count_feasible_assignments"
        else:
            original = exact_expression_tree(slot.expression)
            inverse = self.inverse(original, core)
            tree = inverse[-1] if inverse else original
            target = original.id if isinstance(original, ast.Name) else None
            simple = self.arithmetic(tree)
            sources = self.sources(tree, core, target, value) if simple else None
            if sources is not None and (_names(tree) <= sources.keys()):
                body = self.scalar(tree, sources, origin)
            else:
                # Bind the whole expression to the verified relation. The work
                # guard charges zero for operations outside its arithmetic grammar.
                body = self.new("ROUTINE_EVAL", "project_feasible_expression", slot.expression,
                                relations, (origin,), guard=False, guard_expr="projection")
            if not any(origin in n.origins for n in self.nodes):
                inputs = (*relations, body) if body in self.used else relations
                body = self.new("ROUTINE_EVAL", "project_requested_coordinate", body, inputs, (origin,))
            operator_name = next(n.operation for n in self.nodes if n.id == body)
            if sense in ("maximize", "minimize"):
                final_op = "attain_" + ("maximum" if sense == "maximize" else "minimum")
            elif operator_name.startswith("project_"):
                final_op = "solve_simultaneous_constraints" if len(core) > 1 else "evaluate_requested_projection"
            else:
                final_op = "evaluate_" + operator_name
        # Constraint inputs justify each symbolic inverse/reduction. The guard
        # also has an arithmetic route when the complete expression is displayed.
        terminal = self.new("TERMINAL_ANSWER", final_op, body, (body, *relations))
        if relations and sense == "exact":
            self.steps.append(SolutionStep(terminal + "_arithmetic", final_op, body, terminal, (body,), False))
            if isinstance(original, ast.Name) and self.arithmetic(original):
                self.steps.append(SolutionStep(terminal + "_system", "solve_requested_coordinate",
                                               original.id, terminal, relations, False))
            if self.arithmetic(original):
                self.formula_route(terminal, original, core, value)
        return terminal


@lru_cache(maxsize=96)
def _synthesize(graph, timeout_ms):
    solved = solve_graph(graph, timeout_ms=timeout_ms)
    if solved.status != "VERIFIED" or len(solved.answers) != len(graph.requested_slots):
        raise ValueError("ordered graph projections unverified: " + (solved.reason or solved.status))
    builder = _Builder(graph, solved, timeout_ms)
    terminals = tuple(builder.build_slot(i) for i in range(len(graph.requested_slots)))
    solution = SolutionGraph(tuple(builder.steps), terminals)
    replace(graph, solution=solution).validate_structure()
    if len(solution.steps) > 96:
        raise ValueError("solution exceeds the work-left guard's path budget")
    return ConstraintDAG(graph, tuple(builder.nodes), solution, terminals,
                         tuple(builder.facts.items()), tuple(solved.answers), tuple(builder.proofs))


def synthesize_dag(graph: ExecutableProblemGraph, *, timeout_ms=3500) -> ConstraintDAG:
    """Re-execute source constraints locally. Source solution drafts are never consulted."""
    if not isinstance(graph, ExecutableProblemGraph):
        raise ValueError("expected an executable problem graph")
    return _synthesize(graph, timeout_ms)
