"""Compare grounded public projections of two independently supplied problems."""
from __future__ import annotations

import ast
from dataclasses import dataclass, replace
from fractions import Fraction
import hashlib
import re
import unicodedata

from .ir import (ExecutableProblemGraph, RequestedSlot, Wire, active_invariants,
                 canonical_hash, canonical_unit)
from .sandbox_solver import check_sat, exact_expression_tree, solve_graph


@dataclass(frozen=True)
class DualAlignment(Wire):
    status: str
    conflicts: tuple[dict, ...]
    primary_result: dict | None
    independent_result: dict | None

    @property
    def aligned(self):
        return self.status == "VERIFIED"


def _span(s):
    return re.sub(r"[\s$]", "", unicodedata.normalize("NFKC", s)).strip(".,。?!,，")


def _same_citation(a, b):
    left, right = _span(a), _span(b)
    return (not left and not right) or bool(left and right and (left in right or right in left))


def _unit(x, shared_span=None):
    return canonical_unit(x.unit, role=x.role, span=shared_span or x.stem_span)


def _given(x):
    return x.role == "given"


def _sort(symbol):
    return symbol.domain if symbol.domain in {"finite_set", "boolean"} else "number"


def _facts_match(a, b):
    def equal(x, y):
        if x.lower is None or y.lower is None or Fraction(x.lower) != Fraction(y.lower):
            return False
        if x.time_index != y.time_index or not _same_citation(x.stem_span, y.stem_span):
            return False
        # Both citations refer to the same source occurrence. The longer one
        # can restore a classifier omitted from a bare-numeral citation.
        span = max((x.stem_span, y.stem_span), key=lambda t: len(_span(t)))
        return _unit(x, span) == _unit(y, span)
    xs = [s for s in a.symbols if _given(s)]
    ys = [s for s in b.symbols if _given(s)]
    return (all(any(equal(x,y) for y in ys) for x in xs)
            and all(any(equal(x,y) for x in xs) for y in ys))


def _check_source(graph, stem):
    reasons = []
    if stem is not None and _span(graph.stem) != _span(stem):
        reasons.append("stem differs from the public source")
    for item in (*graph.symbols, *graph.requested_slots):
        if item.stem_span and _span(item.stem_span) not in _span(graph.stem):
            reasons.append(f"ungrounded citation: {item.stem_span}")
    for item in graph.symbols:
        if not _given(item):
            continue
        if item.lower is None or item.upper is None or Fraction(item.lower) != Fraction(item.upper):
            reasons.append("public given must have a fixed value")
            continue
        citation = unicodedata.normalize("NFKC", item.stem_span).replace("$", "").replace("−", "-")
        if graph.stem and not citation.strip():
            reasons.append("missing public quantity citation")
        # Check measured or literal facts. Citations mixing spelled-out and
        # Arabic quantities (e.g. 96 pieces in 三 layers) can refer to either.
        nums = re.findall(r"(?<![\d.])[+-]?\d+(?:\.\d+|/\d+)?", citation)
        if nums and not re.search("[一二两三四五六七八九十百千]", citation):
            if all(Fraction(num) != Fraction(item.lower) for num in nums):
                reasons.append(f"given {item.name} disagrees with its cited value")
    for slot in graph.requested_slots:
        if graph.stem and not _span(slot.stem_span):
            reasons.append("missing requested-blank citation")
        cited = unicodedata.normalize("NFKC", slot.stem_span)
        for marker, sense in ((r"最多|最大|\bmaximum\b|\bmaximize\b", "maximize"),
                              (r"最少|最小|至少是|\bminimum\b|\bminimize\b", "minimize")):
            if re.search(marker, cited, re.I) and graph.objective.sense != sense:
                reasons.append(f"requested citation requires {sense}")
    return reasons


def _coordinates(g):
    keyed = {}
    substitutions = {}
    for x in g.symbols:
        if _given(x):
            substitutions[x.name] = str(Fraction(x.lower))
            continue
        key = (x.role or x.name, x.time_index)
        if key in keyed:
            raise ValueError("ambiguous semantic coordinate")
        keyed[key] = x
    return keyed, substitutions


def _substitute(expression, substitutions):
    class Rename(ast.NodeTransformer):
        def visit_Name(self, node):
            if node.id not in substitutions:
                return node
            return ast.parse(substitutions[node.id], mode="eval").body
    return ast.unparse(Rename().visit(exact_expression_tree(expression)))


def _used_givens(graph):
    expressions = [c.expression for c in graph.constraints] + [s.expression for s in graph.requested_slots]
    if graph.objective.expression:
        expressions.append(graph.objective.expression)
    names = {n.id for expr in expressions for n in ast.walk(exact_expression_tree(expr))
             if isinstance(n, ast.Name)}
    return {s.name for s in graph.symbols if _given(s) and s.name in names}


def _unordered_parts(graph):
    """License permuting part coordinates from the public counting semantics."""
    if graph.objective.sense != "count":
        return False
    ordered = active_invariants(graph).get("containers_distinguishable")
    if type(ordered) is bool:
        return not ordered
    stem = unicodedata.normalize("NFKC", graph.stem).replace("$", "")
    if re.search(r"(?:\bordered\b|\blabel(?:l)?ed\b|有序|(?:考虑|区分)顺序)", stem, re.I) and not re.search(
            r"不(?:考虑|区分)顺序", stem):
        return False
    # Identical objects sent to labelled recipients do not make the recipients
    # exchangeable. The sameness modifier must qualify the destination.
    return bool(re.search(
        r"\bunordered (?:integer )?(?:tuples?|parts?|decompositions?|partitions?)\b|"
        r"\border does not matter\b|不(?:计|考虑|区分)(?:排列)?顺序|无序|"
        r"\b(?:into|among|between|in)\s+(?:(?:the|\d+|\w+)\s+)?(?:identical|indistinguishable)\b|"
        r"(?:放[入到在]|分[入到给成]|装[进入到在])\s*(?:[0-9零一二两三四五六七八九十百]+\s*)?"
        r"(?:个|份|组|堆|类)?\s*(?:完全)?(?:一样|相同|相同大小|不可区分)的",
        stem, re.I))


def _compare_feasible_sets(a, b, timeout_ms, vary_givens=False):
    """Compare constraints AND objective pointwise for nonsingleton feasible sets.

    Coextensive sets can have the same cardinality/optimum by accident. Unknown
    alignments of hidden coordinates must abstain from this stronger claim.
    """
    ax, amap = _coordinates(a)
    bx, bmap = _coordinates(b)
    if vary_givens:
        # Reopen numeric input bindings independently from their observed
        # values. A program returning the cached answer must fail this test.
        for graph, axes, names in ((a, ax, amap), (b, bx, bmap)):
            for s in graph.symbols:
                if _given(s):
                    key = ("given", _span(s.stem_span) or s.name, s.time_index)
                    if key in axes:
                        return {"field": "relation", "reason": "ambiguous parameter binding"}, True
                    axes[key] = replace(s, lower=None, upper=None)
                    del names[s.name]
    if ax.keys() != bx.keys():
        return {"field": "relation", "reason": "no bijection between quantified coordinates"}, True
    universe = []
    for j, key in enumerate(sorted(ax)):
        x, y = ax[key], bx[key]
        if (x.domain, x.lower, x.upper, sorted(x.values)) != (y.domain, y.lower, y.upper, sorted(y.values)):
            return {"field": "relation", "reason": f"unmatched search domains for {key}"}, True
        name = f"coordinate_{j}"
        universe.append(replace(x, name=name))
        amap[x.name] = bmap[y.name] = name
    def conjunct(g, rename):
        return " and ".join(f"({_substitute(c.expression, rename)})" for c in g.constraints) or "True"
    left, right = conjunct(a, amap), conjunct(b, bmap)
    queries = [(left, f"not ({right})"), (right, f"not ({left})")]
    if a.objective.sense != "count":
        for l, r in zip(a.requested_slots, b.requested_slots):
            queries.append((left, f"({_substitute(l.expression, amap)}) != ({_substitute(r.expression, bmap)})"))
        if a.objective.sense in {"minimize", "maximize"}:
            queries.append((left, f"({_substitute(a.objective.expression, amap)}) != "
                                  f"({_substitute(b.objective.expression, bmap)})"))
    for domain, difference in queries:
        result = check_sat(tuple(universe), [domain, difference], timeout_ms=timeout_ms)
        if result.status != "UNSAT":
            return {"field": "relation", "query": [domain, difference], "status": result.status,
                    "witness": result.witness, "reason": result.reason}, result.status == "UNKNOWN"
    return None, False


def _certified_real_optimum(graph, result):
    """Recognize a request solely for an attained continuous objective value."""
    if graph.objective.sense not in {"minimize", "maximize"} or len(graph.requested_slots) != 1:
        return False
    axes = [s.domain for s in graph.symbols if not _given(s)]
    if "real" not in axes or any(domain not in {"real", "rational"} for domain in axes):
        return False
    proof = result.certificate
    return (result.status == "VERIFIED" and bool(result.witness)
            and proof.get("strictly_better") == "UNSAT" and proof.get("objective") == graph.objective.sense
            and proof.get("graph_sha256") == graph.sha256 and "optimum" in proof
            and canonical_hash(result.answers) == canonical_hash([proof["optimum"]])
            and ast.dump(exact_expression_tree(graph.requested_slots[0].expression)) ==
                ast.dump(exact_expression_tree(graph.objective.expression)))


def verify_dual_formalization_v3(primary, independent, *, stem=None, timeout_ms=2000):
    """Certify a fixed instance's ordered projection. Solver UNKNOWN never aligns."""
    conflicts, results, graphs = [], [], []
    unresolved = False
    for side, raw in (("primary", primary), ("independent", independent)):
        try:
            g = raw if isinstance(raw, ExecutableProblemGraph) else ExecutableProblemGraph.from_dict(raw)
            g.validate_structure()
            graphs.append(g)
            for problem in _check_source(g, stem):
                conflicts.append(dict(field="source", side=side, reason=problem))
            result = solve_graph(g, timeout_ms=timeout_ms)
            results.append(result)
            if result.status != "VERIFIED":
                unresolved |= result.status == "UNKNOWN"
                conflicts.append(dict(field="solver", side=side, status=result.status, reason=result.reason))
        except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError) as exc:
            return DualAlignment("UNKNOWN", (dict(field="validation", side=side, reason=str(exc)),), None, None)

    def compare(field, x, y):
        if x != y:
            conflicts.append(dict(field=field, primary=x, independent=y))

    a, b = graphs
    try:
        compare("stem", _span(a.stem), _span(b.stem))
        compare("objective", a.objective.sense, b.objective.sense)
        compare("invariants", active_invariants(a), active_invariants(b))
        compare("slot_count", len(a.requested_slots), len(b.requested_slots))
        if not _facts_match(a, b):
            conflicts.append(dict(field="givens", reason="unmatched cited value, unit, or time index"))
        for j, (x, y) in enumerate(zip(a.requested_slots, b.requested_slots)):
            compare(f"slot[{j}].role", x.role, y.role)
            compare(f"slot[{j}].time", x.time_index, y.time_index)
            compare(f"slot[{j}].unit", _unit(x), _unit(y))
            if not _same_citation(x.stem_span, y.stem_span):
                compare(f"slot[{j}].citation", x.stem_span, y.stem_span)
        if all(r.status == "VERIFIED" for r in results):
            l, r = results
            # JSON distinguishes Boolean and numeric answers, unlike Python equality.
            if canonical_hash(l.answers) != canonical_hash(r.answers):
                conflicts.append(dict(field="ordered_answers", primary=l.answers, independent=r.answers))
            ls, _ = _coordinates(a)
            rs, _ = _coordinates(b)
            # Distinct semantic coordinates can have coincident values on
            # this input. Keep the requested variable bindings observable.
            common = ls.keys() & rs.keys()
            bindings_a = {ls[k].name: k for k in common}
            bindings_b = {rs[k].name: k for k in common}
            for j, (x, y) in enumerate(zip(a.requested_slots, b.requested_slots)):
                left_role = bindings_a.get(x.expression.strip())
                right_role = bindings_b.get(y.expression.strip())
                if left_role is not None and right_role is not None:
                    compare(f"slot[{j}].binding", left_role, right_role)
            for key in sorted(ls.keys() & rs.keys()):
                x, y = ls[key], rs[key]
                compare(f"coordinate[{key}].unit", _unit(x), _unit(y))
                compare(f"coordinate[{key}].sort", _sort(x), _sort(y))
                if not _same_citation(x.stem_span, y.stem_span):
                    compare(f"coordinate[{key}].citation", x.stem_span, y.stem_span)
                if a.objective.sense == b.objective.sense == "exact":
                    compare(f"coordinate[{key}].value", l.witness.get(x.name), r.witness.get(y.name))
            # For named semantic coordinates, neither side may silently lose a role or time index.
            compare("bound_roles", sorted(k for k in ls if ls[k].role), sorted(k for k in rs if rs[k].role))
            vary = bool(_used_givens(a) or _used_givens(b))
            bags = [res.certificate.get("unordered_tuples") for res in results]
            compare_orbits = all(bags) and all(_unordered_parts(g) for g in graphs) and not vary
            if compare_orbits:
                compare("tuple_arity", bags[0]["arity"], bags[1]["arity"])
                compare("unordered_tuple_multiset", bags[0]["multiset_sha256"], bags[1]["multiset_sha256"])
                for side, res, bag in zip(("primary", "independent"), results, bags):
                    if bag["distinct"] != res.answers[0]:
                        conflicts.append(dict(field="count_multiplicity", side=side,
                                              reason="an unordered tuple has multiple representatives"))
            # For an objective-only continuous request each graph certifies its own
            # attainable extremum. The ordered projection has already been compared.
            # Count, discrete extrema and requests for additional coordinates retain
            # the stronger pointwise feasible-set comparison.
            elif (not conflicts and (a.objective.sense != "exact" or vary)
                  and not all(_certified_real_optimum(g, res) for g, res in zip(graphs, results))):
                issue, unknown = _compare_feasible_sets(a, b, timeout_ms, vary)
                if issue:
                    conflicts.append(issue)
                    unresolved |= unknown
    except (TypeError, ValueError, KeyError, AttributeError, SyntaxError, ArithmeticError) as exc:
        unresolved = True
        conflicts.append(dict(field="relation", reason=str(exc)))
    status = "VERIFIED" if not conflicts else "UNKNOWN" if unresolved else "REFUTED"
    return DualAlignment(status, tuple(conflicts), *(r.to_dict() for r in results))


@dataclass(frozen=True)
class BaselineAudit(Wire):
    status: str
    claims: tuple[dict, ...]
    text_sha256: str
    graph_sha256: str | None


# Only complete, closed arithmetic claims have a truth value here. Open
# questions, suggestions and unbound tutor variables carry no correctness credit.
_MATH = r"[0-9().+*/% \-]"
_EQUATION = re.compile(rf"(?<![\w.])({_MATH}{{1,128}})\s*=\s*({_MATH}{{1,128}})(?![0-9a-zA-Z])", re.ASCII)
_DIGITS = re.compile(rf"({_MATH}{{1,128}})(?:得到|等于|是|结果为|的积是|gives|yields|is)\s*(?:一个|a\s+)?([一二两三四五六七八九十\d]+)[- ]*(?:位数|digits?\b)", re.I)
_CHINESE = dict(zip("一二三四五六七八九十", range(1, 11)), 两=2)


def _complete_left(text, start, expr):
    prefix = text[:start].rstrip()
    # In x+2=4 the substring 2=4 is itself matchable. Arithmetic attached
    # to an unbound quantity carries no closed-claim evidence.
    if prefix.endswith(tuple("+*/^%(-")):
        return False
    return not (re.search(r"[a-zA-Z_0-9]$", prefix) and expr.lstrip().startswith(("+", "-", "*", "/")))


def audit_baseline_math(cached_b: str, target_graph: ExecutableProblemGraph | None = None):
    """Independently check concrete arithmetic in immutable public cache bytes."""
    digest = hashlib.sha256(cached_b.encode()).hexdigest()
    graph_digest = target_graph.sha256 if target_graph else None
    if len(cached_b) > 32768 or cached_b.count("=") > 128:
        return BaselineAudit("UNKNOWN", (), digest, graph_digest)
    text = unicodedata.normalize("NFKC", cached_b).translate(str.maketrans("×÷−", "*/-"))
    text = text.replace(r"\times", "*").replace(r"\div", "/").replace("$", "")
    claims = []
    def value(expr):
        g = ExecutableProblemGraph(requested_slots=(RequestedSlot("value", expr.strip()),))
        result = solve_graph(g)
        return result.answers[0] if result.status == "VERIFIED" else None
    for m in _DIGITS.finditer(text):
        if not _complete_left(text, m.start(1), m[1]):
            continue
        expected = _CHINESE.get(m[2], None)
        if expected is None and len(m[2]) <= 3 and m[2].isascii() and m[2].isdigit():
            expected = int(m[2])
        actual_value = value(m[1])
        if type(actual_value) == int and expected is not None:
            actual = len(str(abs(actual_value)))
            claims.append(dict(kind="digit_count", text=m[0].strip(), value=actual_value,
                               claimed=expected, actual=actual, correct=expected == actual))
    for m in _EQUATION.finditer(text):
        # A comparison against a partial expression (e.g. 2 on the left of
        # 2x or 72 before Chinese units) isn't a numeric identity.
        lhs, rhs = m[1].strip(), m[2].strip().removesuffix(".")
        tail = text[m.end(2):].lstrip()
        if not _complete_left(text, m.start(1), lhs) or tail.startswith(tuple("=+-*/^%(")):
            continue
        x, y = value(lhs), value(rhs)
        if x is not None and y is not None:
            claims.append(dict(kind="arithmetic_equality", text=m[0].strip(), left=x, right=y, correct=x == y))
    status = ("ERROR" if any(not c["correct"] for c in claims) else
              "CHECKED" if claims else "NO_CHECKABLE_CLAIM")
    return BaselineAudit(status, tuple(claims), digest, graph_digest)
