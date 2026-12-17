"""Prove a typed local operation on varied inputs, then check its target continuation.

A proposal selects steps of two *independently supplied* graphs. It cannot
supply its own replacement for either step. Binding dictionaries map local
symbol names to terms in a shared counterfactual domain. A certificate is
private: a verified path often contains the answer.
"""
from __future__ import annotations

import ast
import json
import re
from dataclasses import asdict, dataclass, field, replace

from .ir import (ConstraintNode, ExecutableProblemGraph, SolutionGraph, SolutionStep, SymbolSpec,
                 active_invariants, canonical_hash)
from .sandbox_solver import check_sat, exact_expression_tree, solve_graph


@dataclass(frozen=True)
class FactorWitness:
    factor: int
    quotients: tuple[str, ...]


@dataclass(frozen=True)
class PartitionAdaptation:
    parts: int
    distinguishable: bool
    minimum: int = 1


@dataclass(frozen=True)
class TransferProposal:
    operation: str
    anchor_step: str
    target_step: str
    path: tuple[str, ...]
    symbols: tuple[SymbolSpec, ...] = ()
    domain: tuple[str, ...] = ()
    anchor_bindings: dict[str, str] = field(default_factory=dict)
    target_bindings: dict[str, str] = field(default_factory=dict)
    direction: str = "equivalence"
    # The named, updated invariant values must match the target graph.
    changed_conditions: dict = field(default_factory=dict)
    anchor_factor: FactorWitness | None = None
    target_factor: FactorWitness | None = None
    partition: PartitionAdaptation | None = None
    unfinished_step: str | None = None
    anchor_path: tuple[str, ...] = ()


@dataclass(frozen=True)
class TransferCertificate:
    schema_version: str
    status: str
    reason: str
    direction: str
    operation: str
    anchor_sha256: str
    target_sha256: str
    proposal_sha256: str
    timeout_ms: int
    domain_witness: dict | None
    counterexample: dict | None
    obligations: list[dict]
    target_path: list[str]
    licensed_witness_numerals: list[str]
    unfinished_target_operation: dict | None
    sha256: str

    def to_dict(self):
        return json.loads(json.dumps(asdict(self), ensure_ascii=False, allow_nan=False))


@dataclass(frozen=True)
class ActionCertificate(TransferCertificate):
    """A relation can be correct while its action remains unverified."""

    decision_status: str
    decision_reason: str
    reachable_terminals: list
    matched_decision_ids_by_route: dict
    coverage_obligations: list
    open_before: dict
    open_after: dict
    closure_trace: dict
    decision_binding: dict


@dataclass(frozen=True)
class SubgraphCertificate(ActionCertificate):
    """Private symbolic proof and public-facing cue vocabulary, committed together."""

    operation_cues: list[str]
    bridge_cues: list[str]
    changed_conditions: dict
    subgraph: dict


_SHA = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
# Exact rationals are strings. Finite sets are arrays of integers.
_MODEL = {"type": "object", "additionalProperties": {"oneOf": [
    {"type": "integer"}, {"type": "boolean"}, {"type": "string"},
    {"type": "array", "items": {"type": "integer"}},
    {"type": "object", "properties": {"algebraic_real": {"type": "string"}},
     "required": ["algebraic_real"], "additionalProperties": False}]}}
_STRINGS = {"type": "array", "items": {"type": "string"}}


def _record(properties):
    return {"type": "object", "required": list(properties), "properties": properties,
            "additionalProperties": False}


TRANSFER_CERTIFICATE_SCHEMA = _record({
    "schema_version": {"const": "transfer.v3.1"},
    "status": {"enum": ["VERIFIED", "REFUTED", "UNKNOWN"]},
    "reason": {"type": "string"}, "direction": {"enum": ["forward", "equivalence"]},
    "operation": {"type": "string"}, "anchor_sha256": _SHA, "target_sha256": _SHA,
    "proposal_sha256": _SHA, "timeout_ms": {"type": "integer"},
    "domain_witness": {"anyOf": [_MODEL, {"type": "null"}]},
    "counterexample": {"anyOf": [_MODEL, {"type": "null"}]},
    "obligations": {"type": "array", "items": _record({
        "name": {"type": "string"}, "query": _STRINGS,
        "status": {"enum": ["SAT", "UNSAT", "UNKNOWN", "VERIFIED", "INFEASIBLE"]}})},
    "target_path": _STRINGS, "licensed_witness_numerals": _STRINGS,
    "unfinished_target_operation": {"anyOf": [{"type": "null"}, _record({
        "step_id": {"type": "string"}, "operation": {"type": "string"},
        "output": {"type": "string"}})]}, "sha256": _SHA,
})


# Optional as a group to preserve the bytes and schema of existing v3.1 receipts.
_ACTION_FIELDS = {
    "decision_status": {"enum": ["VERIFIED", "UNKNOWN"]}, "decision_reason": {"type": "string"},
    "reachable_terminals": _STRINGS, "matched_decision_ids_by_route": {"type": "object"},
    "coverage_obligations": {"type": "array"}, "open_before": {"type": "object"},
    "open_after": {"type": "object"}, "closure_trace": {"type": "object"},
    "decision_binding": {"type": "object"},
}
_SYMBOLIC_FIELDS = {
    "operation_cues": _STRINGS, "bridge_cues": _STRINGS,
    "changed_conditions": {"type": "object"},
    "subgraph": _record({
        "anchor_relation": {"type": "string"}, "target_relation": {"type": "string"},
        "anchor_mapping": {"type": "object"}, "target_mapping": {"type": "object"},
        "anchor_origins": {"type": "array"}, "target_origins": {"type": "array"},
        "anchor_path": _STRINGS, "target_outputs": _STRINGS,
        "anchor_occurrences": {"type": "array"}, "target_occurrences": {"type": "array"},
        "ordered_target_slots": {"type": "array", "items": _record(
            {k: {"type": "string"} for k in ("role", "projection", "terminal", "unit", "time_index")})},
        "anchor_solution_sha256": _SHA, "target_solution_sha256": _SHA,
    }),
}
TRANSFER_CERTIFICATE_SCHEMA["properties"].update(_ACTION_FIELDS)
TRANSFER_CERTIFICATE_SCHEMA["properties"].update(_SYMBOLIC_FIELDS)
TRANSFER_CERTIFICATE_SCHEMA["dependentRequired"] = {
    key: [k for k in group if k != key] for group in (_ACTION_FIELDS, _SYMBOLIC_FIELDS) for key in group
}


class _Stop(Exception):
    def __init__(self, status, reason, witness=None):
        self.status, self.reason, self.witness = status, reason, witness


def _require(test, reason):
    if not test:
        raise _Stop("REFUTED", reason)


def _tree(s):
    return exact_expression_tree(s)


def _names(s):
    tree = _tree(s)
    calls = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and id(n) not in calls}


def _rename(expr, bindings):
    class Substitute(ast.NodeTransformer):
        def visit_Name(self, node):
            return _tree(bindings[node.id]) if node.id in bindings else node
    return ast.unparse(Substitute().visit(_tree(expr)))


def _relation(step):
    tree = _tree(step.expression)
    if isinstance(tree, (ast.Compare, ast.BoolOp)) and step.output in _names(step.expression):
        return ast.unparse(tree)
    return f"{step.output} == ({step.expression})"


def _indexed(graph):
    steps = {s.id: s for s in graph.solution.steps}
    if len(steps) != len(graph.solution.steps):
        raise ValueError("duplicate solution step identifier")
    return steps


def _sums(node):
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _sums(node.left) + _sums(node.right)
    return [ast.unparse(node)]


def _rhs(graph, output):
    for constraint in graph.constraints:
        tree = _tree(constraint.expression)
        if isinstance(tree, ast.Compare) and len(tree.ops) == 1 and isinstance(tree.ops[0], ast.Eq):
            left, right = tree.left, tree.comparators[0]
            for name, rhs in ((left, right), (right, left)):
                if isinstance(name, ast.Name) and name.id == output:
                    yield rhs


class _Proof:
    def __init__(self, budget):
        self.budget = budget
        self.log = []
        self.domain_witness = None

    def query(self, label, symbols, constraints, expected):
        exprs = [c.expression if isinstance(c, ConstraintNode) else c for c in constraints]
        result = check_sat(tuple(symbols), exprs, timeout_ms=self.budget)
        self.log.append({"name": label, "query": exprs, "status": result.status})
        if result.status == "UNKNOWN":
            raise _Stop("UNKNOWN", f"{label}: {result.reason}")
        if result.status != expected:
            raise _Stop("REFUTED", label, result.witness if result.status == "SAT" else None)
        return result.witness

    def entail(self, label, graph, relation):
        self.query(label, graph.symbols, [*graph.constraints, f"not ({relation})"], "UNSAT")

    def solve(self, label, graph):
        result = solve_graph(graph, timeout_ms=self.budget)
        self.log.append({"name": label, "query": [s.expression for s in graph.requested_slots],
                         "status": result.status})
        if result.status != "VERIFIED":
            raise _Stop("UNKNOWN" if result.status == "UNKNOWN" else "REFUTED",
                        f"{label}: {result.reason}")
        return result

    def compare(self, symbols, domain, source, target, direction):
        self.domain_witness = self.query("admissible domain", symbols, domain, "SAT")
        self.query("applicable anchor relation", symbols, [*domain, source], "SAT")
        self.query("anchor constrains an output", symbols, [*domain, f"not ({source})"], "SAT")
        self.query("forward counterexample", symbols,
                   [*domain, source, f"not ({target})"], "UNSAT")
        self.query("applicable target relation", symbols, [*domain, target], "SAT")
        if direction == "equivalence":
            self.query("reverse counterexample", symbols,
                       [*domain, target, f"not ({source})"], "UNSAT")
        self.query("target constrains an output", symbols, [*domain, f"not ({target})"], "SAT")


def _instance_domain(proof, graph, bindings, symbols, domain):
    """Check shared-domain coordinates can represent this actual instance."""
    local = {s.name: f"local_{i}" for i, s in enumerate(graph.symbols)}
    if set(local.values()) & {s.name for s in symbols}:
        raise ValueError("ambiguous domain coordinates")
    renamed = [replace(s, name=local[s.name]) for s in graph.symbols]
    equations = [f"{local[name]} == ({expr})" for name, expr in bindings.items()]
    premises = [_rename(c.expression, local) for c in graph.constraints]
    proof.query("bindings attain an actual graph instance", [*symbols, *renamed],
                [*domain, *premises, *equations], "SAT")


def _generic(proof, a, t, source, target, p):
    shared = {s.name for s in p.symbols}
    for graph, step, bindings in ((a, source, p.anchor_bindings), (t, target, p.target_bindings)):
        if set(bindings) != _names(_relation(step)) or not set(bindings) <= {s.name for s in graph.symbols}:
            raise ValueError("bindings must cover exactly the symbols of the selected relation")
        if not all(_names(v) <= shared for v in bindings.values()):
            raise ValueError("unbound counterfactual coordinate")
    output = p.anchor_bindings[source.output]
    _require(output == p.target_bindings[target.output] and output in shared, "different output bindings")
    _require(all(output not in _names(expr) for expr in p.domain),
             "domain constrains the output under test")
    _require(all(output not in _names(expr) for bindings, out in (
        (p.anchor_bindings, source.output), (p.target_bindings, target.output))
                 for name, expr in bindings.items() if name != out), "circular input binding")
    s = _rename(_relation(source), p.anchor_bindings)
    t_relation = _rename(_relation(target), p.target_bindings)
    proof.compare(p.symbols, p.domain, s, t_relation, p.direction)
    # Independent input variation must change which outputs the relation
    # permits, even when S and T are relations with several feasible outputs.
    # A guard on x conjoined with y==y passes a naive non-tautology test.
    aliases = {v.name: f"vary_input_{i}" for i, v in enumerate(p.symbols)}
    if set(aliases.values()) & shared:
        raise ValueError("reserved variation coordinate")
    varied = [replace(v, name=aliases[v.name]) for v in p.symbols]
    change_inputs = {name: alias for name, alias in aliases.items() if name != output}
    for relation in dict.fromkeys((s, t_relation)):
        proof.query("input variation changes the admissible outputs", [*p.symbols, *varied],
                    [*p.domain, *(_rename(d, change_inputs) for d in p.domain), relation,
                     _rename(relation, aliases), f"not ({_rename(relation, change_inputs)})"], "SAT")
    _instance_domain(proof, a, p.anchor_bindings, p.symbols, p.domain)
    _instance_domain(proof, t, p.target_bindings, p.symbols, p.domain)


def _named_roles(graph):
    roles = {}
    for symbol in graph.symbols:
        if symbol.role:
            roles.setdefault(symbol.role, []).append(symbol.name)

    def one(role):
        if len(roles.get(role, [])) != 1:
            raise ValueError(f"expected one symbol with operation role {role}")
        return roles[role][0]
    return one


def _fidelity(proof, graph, step, kind):
    one = _named_roles(graph)
    if kind == "signed_balance":
        total, neg, signed = [one(x) for x in ("positive_total", "negative_sum", "signed_total")]
        eq = f"{total} - 2 * {neg} == {signed}"
        _require(step.output == neg, "signed reduction must reach the subtrahend sum")
    elif kind == "assume_one_type":
        count, rate, output = [one(x) for x in ("count", "base_rate", "baseline_total")]
        eq = f"{output} == {count} * {rate}"
        _require(step.output == output, "missing all-one-type counterfactual")
    else:
        base, other, output = [one(x) for x in ("base_rate", "other_rate", "increment")]
        eq = f"{output} == {other} - {base}"
        _require(step.output == output, "missing replacement increment")
    # Remove instance facts/bounds before proving the operation identity.
    names = _names(eq) | _names(_relation(step))
    syms = [SymbolSpec(name, "rational") for name in sorted(names)]
    proof.query(f"named operation {kind}", syms, [f"({eq}) != ({_relation(step)})"], "UNSAT")


def _signed_optimizer(proof, graph, proposal):
    term = _tree(graph.objective.expression or "0")
    _require(graph.objective.sense == "maximize" and isinstance(term, ast.Call)
             and isinstance(term.func, ast.Name) and term.func.id == "prod"
             and len(term.args) == 1 and isinstance(term.args[0], ast.Name),
             "missing maximization of subtrahends' product")
    chosen = term.args[0].id
    member = next(s for s in graph.symbols if s.name == chosen)
    _require(member.domain == "finite_set", "subtrahends must form a finite subset")
    candidates = [s for s in graph.solution.steps if s.id in proposal.path and s.operation == "maximize"
                  and s.output == chosen]
    _require(len(candidates) == 1, "path must select subtrahends before taking their product")
    neg = _named_roles(graph)("negative_sum")
    # Stop a search with the right final number and a different objective or
    # a different rule for selecting subtrahends from earning this operation.
    relation = _relation(candidates[0])
    proof.query("selection uses precisely the required negative sum",
                [member, SymbolSpec(neg, "integer")],
                [f"({relation}) != (sum({chosen}) == {neg})"], "UNSAT")


def _vehicle_counts(proof, graph):
    one = _named_roles(graph)
    n, a, b, w, first, second = [one(k) for k in (
        "count", "base_rate", "other_rate", "observed", "first_count", "second_count")]
    proof.entail("per-type rates ground the two totals", graph,
                 f"({first}+{second} == {n}) and ({a}*{first}+{b}*{second} == {w})")
    proof.entail("two positive distinct unit rates", graph, f"{a} > 0 and {b} > 0 and {a} != {b}")


def _factor(proof, graph, step, witness):
    if not isinstance(witness, FactorWitness) or type(witness.factor) is not int or witness.factor < 2:
        raise ValueError("factor and ordered quotient terms required")
    f, qs = witness.factor, witness.quotients
    original = next((_sums(rhs) for rhs in _rhs(graph, step.output)
                     if isinstance(rhs, ast.BinOp) and isinstance(rhs.op, ast.Add)), None)
    _require(original is not None and 2 <= len(qs) == len(original) <= 32,
             "factorization must cover every original addend")
    _require(all(_names(q) <= {s.name for s in graph.symbols} for q in qs),
             "unbound term quotient")
    for i, (term, q) in enumerate(zip(original, qs)):
        proof.entail(f"factor divides addend {i + 1}", graph,
                     f"(({term}) % {f} == 0) and (({term}) == {f}*({q}))")
    tree = _tree(step.expression)
    _require(isinstance(tree, ast.BinOp) and isinstance(tree.op, ast.Mult),
             "computed value omits common-factor rewrite")
    f_nodes = [(tree.left, tree.right), (tree.right, tree.left)]
    _require(any(isinstance(x, ast.Constant) and x.value == f and
                 _sums(y) == [ast.unparse(_tree(q)) for q in qs] for x, y in f_nodes),
             "factored expression differs from witnessed factor and quotients")
    # Check distributivity on arbitrary addends independently of this instance.
    names = [f"q{i}" for i in range(len(qs))]
    params = tuple(SymbolSpec(x, "integer") for x in ["f", *names])
    proof.query("parameterized distributive identity", params, [
        f"f*({' + '.join(names)}) != " + " + ".join(f"f*{q}" for q in names)], "UNSAT")
    proof.entail("factored value is the graph output", graph, _relation(step))


def _part_kernel(names, total, minimum, ordered):
    parts = [f"({' + '.join(names)}) == {total}", *(f"{v} >= {minimum}" for v in names)]
    if not ordered:
        parts += [f"{a} <= {b}" for a, b in zip(names, names[1:])]
    return " and ".join(parts)


def _partition_shape(proof, graph):
    inv = active_invariants(graph)
    ordered = inv.get("containers_distinguishable")
    if type(ordered) is not bool or graph.objective.sense != "count":
        raise ValueError("partition count requires explicit container semantics")
    parts = [s for s in graph.symbols if s.lower != s.upper or s.lower is None]
    names = [s.name for s in parts]
    if not 1 <= len(parts) <= 16 or any(s.domain != "integer" for s in parts):
        raise ValueError("integer partition shape unsupported")
    totals = []
    for constraint in graph.constraints:
        node = _tree(constraint.expression)
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq):
            if sorted(_sums(node.left)) == sorted(names) and isinstance(node.comparators[0], ast.Constant):
                totals.append(node.comparators[0].value)
    if len(totals) != 1 or type(totals[0]) is not int:
        raise ValueError("missing integer partition total")
    total = totals[0]
    minimum = 0 if inv.get("allow_empty_parts", False) else 1
    kernel = _part_kernel(names, total, minimum, ordered)
    bounds = [f"{s.name} >= {s.lower}" for s in parts if s.lower is not None]
    bounds += [f"{s.name} <= {s.upper}" for s in parts if s.upper is not None]
    actual = " and ".join(f"({x})" for x in [*bounds, *(c.expression for c in graph.constraints)])
    # Fixed auxiliary symbols (for example cited quantities) keep their values.
    check_symbols = [replace(s, lower=None, upper=None) if s.name in names else s for s in graph.symbols]
    proof.query("exact partition interpretation", check_symbols,
                [f"({kernel}) != ({actual})"], "UNSAT")
    return len(names), total, minimum, ordered


def _partition(proof, a, t, p):
    _partition_shape(proof, a)
    arity, total, minimum, ordered = _partition_shape(proof, t)
    k = p.partition
    if not isinstance(k, PartitionAdaptation) or not 1 <= k.parts <= 16:
        raise ValueError("explicit adapted partition arity and ordering required")
    n = max(arity, k.parts)
    names = [f"part{i+1}" for i in range(n)]
    syms = [SymbolSpec(v, "integer", 0, total) for v in names] + [SymbolSpec("arity", "integer", 1, n)]
    s = f"arity == {k.parts} and ({_part_kernel(names[:k.parts], total, k.minimum, k.distinguishable)})"
    target = f"arity == {arity} and ({_part_kernel(names[:arity], total, minimum, ordered)})"
    proof.compare(syms, p.domain, s, target, p.direction)


def _facts(graph):
    facts = {s.name for s in graph.symbols if s.lower is not None and s.lower == s.upper}
    for s in graph.symbols:
        if any(not _names(ast.unparse(rhs)) for rhs in _rhs(graph, s.name)):
            facts.add(s.name)
    return facts


def _sensitive_edge(proof, graph, step, upstream):
    """A syntactic edge such as answer = 17 + 0*frontier carries no evidence.

    Vary only reachable operands; the original output must cease to satisfy
    the local relation. This also works for a finite-set optimizer's feasible
    choices, which need not be unique.
    """
    names = sorted(upstream | {step.output})
    aliases = {v: f"changed_operand_{i}" for i, v in enumerate(names)}
    if set(aliases.values()) & {s.name for s in graph.symbols}:
        raise ValueError("reserved sensitivity coordinate")
    extra = [replace(s, name=aliases[s.name]) for s in graph.symbols if s.name in aliases]
    relation = _relation(step)
    varied_inputs = {v: aliases[v] for v in upstream}
    proof.query(f"dependency of {step.id} on {', '.join(sorted(upstream))}", [*graph.symbols, *extra],
                [relation, _rename(relation, aliases),
                 f"not ({_rename(relation, varied_inputs)})"], "SAT")


def _path(proof, graph, steps, proposal, solved):
    path = proposal.path
    _require(path and path[0] == proposal.target_step and len(path) == len(set(path)),
             "path must start at the mapped step and contain no duplicate step")
    available = _facts(graph)
    roots = {proposal.target_step}
    if proposal.operation == "assume_one_type":
        roots.update(s.id for s in steps.values() if s.operation == "replacement_increment")
    descendants = {root: set() for root in roots}
    selected = []
    requested = [s.expression for s in graph.requested_slots]
    outputs = graph.solution.requested_outputs or tuple(requested)
    _require(len(outputs) == len(requested), "solution path and requested slot cardinalities differ")
    if not all(name in {steps[i].output for i in path} for name in outputs):
        raise _Stop("REFUTED", "mapped path does not reach every requested blank", solved.witness)
    for step_id in path:
        step = steps[step_id]
        if step.operation == "count_parts":
            _require(graph.objective.sense == "count" and step.expression == step.output == "count",
                     "count step is not the counting projection")
            inputs = set()
        else:
            relation = _relation(step)
            inputs = _names(relation) - {step.output}
            _require(set(step.inputs) <= inputs, "declared input is absent from the step relation")
            _require(inputs <= available, f"unreached inputs for {step_id}: {sorted(inputs - available)}")
            if step.operation in ("maximize", "minimize"):
                _require(step.operation == graph.objective.sense and step.output in _names(graph.objective.expression),
                         "optimizer step does not bind the stated objective")
                _require(any(step.expression == c.expression for c in graph.constraints),
                         "optimizer must use its actual feasibility relation")
                _require(bool(solved.certificate), "optimizer lacks certificate")
            else:
                proof.entail(f"target path {step_id}", graph, relation)
                # The local relation must determine its output from the listed
                # inputs. Full-problem constraints cannot close a missing step.
                sym = next(s for s in graph.symbols if s.name == step.output)
                other = "alternate_output"
                if other in {s.name for s in graph.symbols}:
                    raise ValueError("reserved uniqueness coordinate")
                query = [relation, _rename(relation, {step.output: other}), f"{step.output} != {other}"]
                proof.query(f"functional step {step_id}", [*graph.symbols, replace(sym, name=other)],
                            query, "UNSAT")
        for root, reachable in descendants.items():
            upstream = inputs & reachable
            if step.id == root:
                reachable.add(step.output)
            elif upstream:
                _sensitive_edge(proof, graph, step, upstream)
                reachable.add(step.output)
        available.add(step.output)
        selected.append(step)
    _require(all(set(outputs) <= reached for reached in descendants.values()),
             "mapped operation and required substeps must influence every requested blank")
    for slot, out in zip(requested, outputs):
        if out != slot:
            terminal = next(s for s in selected if s.output == out)
            _require(ast.dump(_tree(slot)) == ast.dump(_tree(terminal.expression)),
                     "terminal role does not implement the ordered slot expression")
    unfinished_id = proposal.unfinished_step or proposal.target_step
    _require(unfinished_id in path and steps[unfinished_id].meaningful,
             "unfinished operation must be a meaningful step on this path")
    return steps[unfinished_id]


def partition_subgraph(anchor, target, timeout_ms=2000):
    """Project both parameterized sum constraints onto the remaining-part relation.

    Multiplicity, positivity and symmetry of the completions belong to each
    problem separately. Equating the two counts would be a different claim.
    """
    from ..gate1_v3.pedagogy_r3 import _partition as lower_partition
    from .subgraph_transfer import SubgraphMatch

    proof = _Proof(timeout_ms)
    shapes, maps = [], []
    try:
        for graph in (anchor, target):
            prepared = lower_partition(graph, {})
            if prepared is None:
                raise ValueError("no finite partition representation")
            native, _ = prepared
            shape = _partition_shape(proof, native)
            parts = [s.name for s in native.symbols if s.lower is None or s.lower != s.upper]
            if len(parts) < 2:
                raise ValueError("partition prefix must contain at least one part")
            shapes.append(shape)
            maps.append({"subtotal": " + ".join(parts[:-1]), "part": parts[-1], "total": str(shape[1])})
        symbols = [SymbolSpec(n, "integer") for n in ("subtotal", "part", "total")]
        domain = ("subtotal >= 0", "total >= subtotal")
        source, dest = "subtotal + part == total", "part == total - subtotal"
        proof.compare(symbols, domain, source, dest, "forward")
    except _Stop as exc:
        raise ValueError(exc.reason) from exc
    changes = {}
    before, after = shapes
    if before[0] != after[0]:
        changes["arity"] = f"分成{after[0]}份"
    if before[2] != after[2]:
        changes["minimum"] = f"每份至少{after[2]}"
    if before[3] != after[3]:
        changes["containers_distinguishable"] = "区分顺序" if after[3] else "不计顺序"
    return SubgraphMatch("count_parts", ("枚举", "分拆", "不计顺序", "partition"),
                         (anchor.stem,), changes, (("slot", 0),), (("slot", 0),),
                         proof.domain_witness, proof.log, source, dest, *maps)


def _native_strategy(anchor_dag, target_dag, timeout_ms):
    """Retain strictly proved strategy witnesses when an IR admits a richer rewrite."""
    from ..gate1_v3.pedagogy_r3 import _factor as factor_graph, _two_type, _signed_identity
    from ..gate1_v3.formal_gen_v3 import _proposal_defaults
    from .subgraph_transfer import SubgraphMatch

    for operation, lower, cues in (
        ("factor", factor_graph, ("公因数", "共同因数", "分配律", "common factor")),
        ("assume_one_type", _two_type, ("假设全是", "替换", "assume all")),
        ("signed_balance", _signed_identity, ("改变正负号", "负数", "signed balance")),
    ):
        try:
            graphs, steps, liftings = [], [], []
            for side, dag in (("anchor", anchor_dag), ("target", target_dag)):
                # These transformations consume constraint ASTs and the ordered
                # execution, with no pedagogical draft or stored transfer proposal.
                if operation == "signed_balance" and dag.source.objective.sense == "maximize":
                    result = solve_graph(dag.source, timeout_ms=timeout_ms).to_dict()
                else:
                    result = {"answers": list(dag.protected_answers.values())}
                prepared = lower(dag.source, result)
                if not prepared:
                    break
                graph, checks = prepared
                liftings.append(dict(name=side + " strategy derived from original graph",
                                     query=[dag.source.sha256, graph.sha256,
                                            *(c.expression for c in graph.constraints),
                                            json.dumps(checks, sort_keys=True)],
                                     status="VERIFIED"))
                step, = (s for s in graph.solution.steps if s.operation == operation)
                graphs.append(graph)
                steps.append(step)
            if len(graphs) != 2:
                continue
            fields = dict(operation=operation, anchor_step=steps[0].id, target_step=steps[1].id,
                          direction="forward")
            _proposal_defaults(fields, *graphs)
            fields["symbols"] = tuple(SymbolSpec.from_dict(s) for s in fields.get("symbols", []))
            for side in ("anchor_factor", "target_factor"):
                if side in fields:
                    f = fields[side]
                    fields[side] = FactorWitness(f["factor"], tuple(f["quotients"]))
            proposal = TransferProposal(**fields)
            cert = verify_transfer_v3(*graphs, proposal, timeout_ms=timeout_ms)
            if cert.status != "VERIFIED":
                continue
            forward = next(q["query"] for q in cert.obligations if q["name"] == "forward counterexample")
            src, neg_target = forward[-2:]
            dest = neg_target.removeprefix("not (").removesuffix(")")
            maps = [{shared: local for local, shared in bindings.items()}
                    for bindings in (proposal.anchor_bindings, proposal.target_bindings)]
            if operation == "factor":
                maps = [dict(factor=str(w.factor), subtotal=" + ".join(w.quotients), value=step.output)
                        for w, step in zip((proposal.anchor_factor, proposal.target_factor), steps)]
            origins = [tuple(("slot", i) for i in range(len(g.requested_slots))) for g in graphs]
            # The native path verifier independently requires the rewritten strategy to
            # influence each ordered projection and checks the projection equivalence.
            a_groups, t_groups = [tuple((o,) for o in side) for side in origins]
            changes = dict(fields["changed_conditions"])
            if len(origins[0]) != len(origins[1]):
                changes["requested_arity"] = f"complete all {len(origins[1])} ordered target projections"
            if graphs[0].objective.sense != graphs[1].objective.sense:
                changes["objective"] = graphs[1].objective.sense
            match = SubgraphMatch(operation, cues, (anchor_dag.source.stem,) if anchor_dag.source.stem else (),
                                  changes, *origins, cert.domain_witness, [*liftings, *cert.obligations],
                                  src, dest, *maps, anchor_occurrences=a_groups, target_occurrences=t_groups)
            yield match, cert.licensed_witness_numerals
        except (ValueError, TypeError, KeyError, ArithmeticError, AttributeError, StopIteration):
            continue


def _verify_discovered(anchor, target, *, timeout_ms, target_path):
    from itertools import chain
    from .dag_solution_graph import synthesize_dag
    from .subgraph_transfer import find_subgraphs

    proof = _Proof(timeout_ms)
    claim = {"discovery": "symbolic_subgraph", "target_path": target_path}
    fields = dict(schema_version="transfer.v3.1", direction="forward", operation="symbolic_subgraph",
                  anchor_sha256=anchor.sha256, target_sha256=target.sha256,
                  proposal_sha256=canonical_hash(claim), timeout_ms=timeout_ms,
                  domain_witness=None, counterexample=None, obligations=proof.log,
                  target_path=[], licensed_witness_numerals=[], unfinished_target_operation=None)
    try:
        anchor_dag = synthesize_dag(anchor, timeout_ms=timeout_ms)
        target_dag = synthesize_dag(target, timeout_ms=timeout_ms)
        last_issue = "no nontrivial shared relation on complete solution paths"
        invalid_path = False
        relation_only = None
        general = find_subgraphs(anchor, target, target_dag=target_dag, timeout_ms=timeout_ms)
        for match, numerals in chain(_native_strategy(anchor_dag, target_dag, timeout_ms),
                                     ((m, []) for m in general)):
            paths = []
            try:
                for dag, origins, occurrences, path in (
                    (anchor_dag, match.anchor_origins, match.anchor_occurrences, None),
                    (target_dag, match.target_origins, match.target_occurrences, target_path),
                ):
                    groups = []
                    for group in occurrences or (origins,):
                        members = []
                        for kind, index in group:
                            found = dag.nodes_for_origin(kind, index)
                            if not found:
                                raise ValueError("matched relation missing from solution dependencies")
                            members.extend(found)
                        groups.append(tuple(dict.fromkeys(members)))
                    selected = tuple(dict.fromkeys(n for group in groups for n in group))
                    reach = dag.certify_reachability(selected, groups=groups,
                        decision_ids=match.decision_ids if dag is target_dag else ())
                    if path is not None and tuple(path) != tuple(reach["path"]):
                        invalid_path = True
                        raise ValueError("explicit path omits or substitutes an ordered solution dependency")
                    paths.append(reach)
            except ValueError as exc:
                last_issue = str(exc)
                continue
            a, t = paths
            subgraph = dict(anchor_relation=match.anchor_relation, target_relation=match.target_relation,
                            anchor_mapping=match.anchor_mapping, target_mapping=match.target_mapping,
                            anchor_origins=list(match.anchor_origins), target_origins=list(match.target_origins),
                            anchor_occurrences=match.anchor_occurrences or (match.anchor_origins,),
                            target_occurrences=match.target_occurrences or (match.target_origins,),
                            ordered_target_slots=[dict(role=slot.role, projection=slot.expression, terminal=node,
                                                       unit=slot.unit, time_index=slot.time_index)
                                                  for slot, node in zip(target.requested_slots, t["outputs"], strict=True)],
                            anchor_path=list(a["path"]), target_outputs=list(t["outputs"]),
                            anchor_solution_sha256=anchor_dag.solution.sha256,
                            target_solution_sha256=target_dag.solution.sha256)
            # Preserve the independently useful relation proof while making its
            # failure to establish an actionable decision machine-readable.
            action = t["unfinished_target_operation"]
            decision = "VERIFIED" if action else "UNKNOWN"
            binding = next((b for b in match.decision_bindings
                            if action and b["step_id"] == action["step_id"]), {})
            if action:
                why = "proper matched decision open on every modeled route"
            elif any(not ids for ids in t["open_before"].values()):
                why = "terminal_only: a route has no actionable nonterminal frontier"
            elif not match.decision_ids:
                why = "unbound_action: no grounded elementary match in the proved relation"
            else:
                why = "incomplete_routes: matched action missing on a covered route"
            info = {k: t[k] for k in ("reachable_terminals", "matched_decision_ids_by_route",
                    "coverage_obligations", "open_before", "open_after", "closure_trace")}
            fields.update(status="VERIFIED", reason="algebraic relation and ordered paths proved. " + why,
                          decision_status=decision, decision_reason=why, decision_binding=binding, **info,
                          operation=match.operation, proposal_sha256=canonical_hash(subgraph),
                          domain_witness=match.domain_witness, target_path=list(t["path"]),
                          licensed_witness_numerals=list(numerals),
                          unfinished_target_operation=t["unfinished_target_operation"],
                          operation_cues=list(match.operation_cues), bridge_cues=list(match.bridge_cues),
                          changed_conditions=match.changed_conditions, subgraph=subgraph)
            proof.log = list(match.obligations)
            fields["obligations"] = proof.log
            for side, result in zip(("anchor", "target"), paths):
                proof.log.append(dict(name=side + " ordered reachable projections", status="VERIFIED",
                                      query=list(result["outputs"])))
            cert = SubgraphCertificate(**fields, sha256=canonical_hash(fields))
            if action:
                return cert
            if relation_only is None:
                relation_only = cert
        if relation_only is not None:
            return relation_only
        fields.update(status="REFUTED" if invalid_path else "UNKNOWN", reason=last_issue)
    except (ValueError, KeyError, ArithmeticError, TypeError, SyntaxError, RecursionError) as exc:
        fields.update(status="UNKNOWN", reason=str(exc) or "unsupported symbolic relation")
    return TransferCertificate(**fields, sha256=canonical_hash(fields))


def verify_transfer_v3(anchor_graph: ExecutableProblemGraph, target_graph: ExecutableProblemGraph,
                       proposal: TransferProposal | None = None, *, timeout_ms: int = 2000,
                       target_path: tuple[str, ...] | None = None) -> TransferCertificate:
    """Each SAT/UNSAT obligation has a bounded budget. UNKNOWN never licenses a hint."""
    if proposal is None:
        return _verify_discovered(anchor_graph, target_graph, timeout_ms=timeout_ms, target_path=target_path)
    if target_path is not None:
        raise ValueError("an explicit proposal already supplies its own target path")
    a, t, p = anchor_graph, target_graph, proposal
    proof = _Proof(timeout_ms)
    status, reason, counter, licensed, unfinished = "VERIFIED", "proved", None, [], None
    try:
        if p.direction not in {"forward", "equivalence"}:
            raise ValueError("unknown transfer direction")
        if (len(p.path) > 64 or len(p.anchor_path) > 64 or len(p.domain) > 64 or len(p.symbols) > 64
                or any(len(g.solution.steps) > 128 or len(g.symbols) > 64 or len(g.constraints) > 128
                       for g in (a, t))):
            raise ValueError("transfer proof budget exceeded")
        source, target = _indexed(a)[p.anchor_step], _indexed(t)[p.target_step]
        _require(source.operation == target.operation == p.operation, "selected operation does not match named method")
        if p.operation == "factor":
            if p.symbols or p.anchor_bindings or p.target_bindings or p.domain:
                raise ValueError("factoring uses the universally quantified distributive schema")
            syms = [SymbolSpec(k, "integer") for k in ("factor", "subtotal", "value")]
            proof.compare(syms, ("factor >= 2",), "value == factor * subtotal",
                          "value == subtotal * factor", p.direction)
            _factor(proof, a, source, p.anchor_factor)
            _factor(proof, t, target, p.target_factor)
        elif p.operation == "count_parts":
            if p.symbols or p.anchor_bindings or p.target_bindings or p.domain:
                raise ValueError("partition domains are derived from the finite target")
            _partition(proof, a, t, p)
        else:
            _generic(proof, a, t, source, target, p)
        aa, ta = active_invariants(a), active_invariants(t)
        differences = {k: ta.get(k) for k in aa.keys() | ta.keys() if aa.get(k) != ta.get(k)}
        _require(p.changed_conditions == differences, "unbound or incorrect changed conditions")
        anchor_result = proof.solve("anchor execution", a)
        target_result = proof.solve("target execution", t)
        if p.operation != "count_parts":
            proof.entail("selected anchor relation", a, _relation(source))
        if p.operation in {"signed_balance", "assume_one_type"}:
            for g, s in ((a, source), (t, target)):
                _fidelity(proof, g, s, p.operation)
            if p.operation == "signed_balance":
                _signed_optimizer(proof, t, p)
            else:
                for g in (a, t):
                    _vehicle_counts(proof, g)
                    increments = [s for s in g.solution.steps if s.operation == "replacement_increment"]
                    _require(len(increments) == 1, "missing replacement-increment step")
                    _fidelity(proof, g, increments[0], "replacement_increment")
                    proof.entail("replacement increment on instance", g, _relation(increments[0]))
                    if g is t:
                        _require(increments[0].id in p.path, "replacement increment missing from target path")
                        roles = _named_roles(g)
                        rates = (roles("base_rate"), roles("other_rate"))
                        vals = proof.query("witnessed per-type rates", t.symbols, t.constraints, "SAT")
                        _require(all(type(vals[k]) is int for k in rates),
                                 "licensed per-type counts must be integers")
                        proof.entail("licensed numerals are fixed by target facts", t,
                                     " and ".join(f"{k} == {vals[k]}" for k in rates))
                        licensed = [str(vals[k]) for k in rates]
        step = _path(proof, t, _indexed(t), p, target_result)
        # A correct but unrelated auxiliary calculation in the anchor is not
        # evidence for an operation used in that problem's solution.
        anchor_ids = tuple(s.id for s in a.solution.steps)
        anchor_path = p.anchor_path or anchor_ids[anchor_ids.index(source.id):]
        anchor_view = replace(p, target_step=source.id, path=anchor_path, unfinished_step=source.id)
        _path(proof, a, _indexed(a), anchor_view, anchor_result)
        if step.id != p.target_step:
            raise _Stop("REFUTED", "unfinished step must be the matched decision")
        evidence, unfinished = _proposal_action(t, p, target_result.answers)
        reason = "relation proved. " + evidence["decision_reason"]
    except _Stop as exc:
        status, reason, counter = exc.status, exc.reason, exc.witness
    except (ValueError, KeyError, TypeError, SyntaxError, RecursionError, StopIteration) as exc:
        status, reason = "UNKNOWN", str(exc) or "unbound operation"
    data = dict(schema_version="transfer.v3.1", status=status, reason=reason,
                direction=p.direction if p.direction in {"forward", "equivalence"} else "forward",
                operation=p.operation, anchor_sha256=a.sha256, target_sha256=t.sha256,
                proposal_sha256=canonical_hash(p), timeout_ms=timeout_ms,
                domain_witness=proof.domain_witness, counterexample=counter, obligations=proof.log,
                target_path=list(p.path), licensed_witness_numerals=licensed if status == "VERIFIED" else [],
                unfinished_target_operation=unfinished if status == "VERIFIED" else None)
    if status == "VERIFIED":
        data.update(evidence)
        return ActionCertificate(**data, sha256=canonical_hash(data))
    return TransferCertificate(**data, sha256=canonical_hash(data))


def _proposal_action(target, proposal, ordered_answers):
    """Reconstruct dependencies implicit in older named proposal steps.

    _path already proved each edge and the requested projection. Here each
    modeled alternative must retain the matched step in its *public* frontier.
    No value of a solved intermediate is imported as a public fact.
    """
    from .work_left_guard import public_closure, require_open_decision
    outputs = target.solution.requested_outputs or tuple(s.expression for s in target.requested_slots)
    evidence = dict(decision_status="UNKNOWN", decision_reason="unbound action", reachable_terminals=list(outputs),
                    coverage_obligations=[], open_before={}, open_after={}, matched_decision_ids_by_route={},
                    closure_trace={}, decision_binding={})
    try:
        aliases = dict(zip(outputs, ordered_answers, strict=True))
        facts = {}
        produced = {s.output for s in target.solution.steps}
        for spec in target.symbols:
            if spec.name in produced:
                continue
            if spec.lower is not None and spec.lower == spec.upper:
                facts[spec.name] = spec.lower
            for rhs in _rhs(target, spec.name):
                if re.fullmatch(r"-?\d+(?:/\d+)?", ast.unparse(rhs)):
                    facts[spec.name] = ast.unparse(rhs)
        steps = []
        action_id = proposal.target_step
        for item in target.solution.steps:
            inputs = tuple(sorted(_names(item.expression) - {item.output}))
            if item.operation == "minimize":
                bound = _tree(item.expression)
                if (isinstance(bound, ast.Compare) and isinstance(bound.ops[0], ast.GtE)
                        and ast.unparse(bound.left) == item.output):
                    item = replace(item, expression=ast.unparse(bound.comparators[0]))
            if item.id == proposal.target_step and proposal.operation == "factor":
                # The distributive rewrite returns the entire answer. Its
                # factor and the term-by-term quotients are separate choices,
                # witnessed independently by _factor before this lowering.
                witness = proposal.target_factor
                action_id = item.id + "_choose_factor"
                divide_id = item.id + "_choose_quotients"
                f = str(witness.factor)
                steps.extend((SolutionStep(action_id, "choose_common_factor", "", action_id, (), True,
                                          ("公因数是"+f, "共同因数为"+f, "factor out "+f)),
                              SolutionStep(divide_id, "choose_term_quotients", "", divide_id, (action_id,),
                                           True, ("+".join(witness.quotients),))))
                inputs = (*inputs, divide_id)
                item = replace(item, meaningful=False)
            steps.append(replace(item, inputs=inputs))
        route = SolutionGraph(tuple(steps), outputs)
        closure = public_closure(route, facts, protected_answers=aliases, public_stem=target.stem)
        evidence.update({k: closure[k] for k in ("coverage_obligations", "open_before",
                                                 "open_after", "closure_trace")})
        selected = next(step for step in steps if step.id == action_id)
        if selected.output in outputs:
            raise ValueError("terminal_only: requested output is not an unfinished decision")
        matched = {o["route"]: [action_id] for o in closure["coverage_obligations"]}
        require_open_decision(closure, matched)
        evidence.update(decision_status="VERIFIED", decision_reason="proper matched decision open on all routes",
                        matched_decision_ids_by_route=matched,
                        decision_binding=dict(step_id=action_id, solution=route.to_dict(), facts=facts,
                                              protected_answers=aliases, public_stem=target.stem))
        return evidence, dict(step_id=action_id, operation=selected.operation, output=selected.output)
    except (ValueError, StopIteration, TypeError, KeyError, SyntaxError, RecursionError) as exc:
        evidence["decision_reason"] = str(exc) or "unsupported decision binding"
        return evidence, None
