"""Persistent, answer-blind proof graph and disclosure history.

Only verified nodes enter the reference table. All other observations, including
unresolved quantities, have a source interval but never a D identifier.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, replace
from functools import reduce
from graphlib import TopologicalSorter
import re

from sympy import Rational

from .goal_spec import named_period, period_rate, price_aliases, same_target_scope, scope_bounds
from .math_core import (
    analyze, canonical_unit, combine_dimensions, convert, grounded_numbers, matches_display_unit,
    number_spans, parse_number, quantity_dimensions,
)
from .math_verifier import verify_text_arithmetic
from .schemas import (
    PROTOCOL_VERSION, EvidenceRecord, GoalContract, Message, ProblemFact, canonical_digest,
    validate_claim_list, validate_evidence_payload, validate_normalized_review, validate_review_payload,
)
from .segments import displayed_unit, segment_text
from .submission import extract_submission, final_declaration_values


VERIFIED, REFUTED, UNRESOLVED = "VERIFIED", "REFUTED", "UNRESOLVED"
CONSTRAINT = "CONSTRAINT"
PLAN, WITHDRAWN, EXPOSED = "PLAN", "WITHDRAWN", "EXPOSED"
_OP = {"ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/"}
_TARGET = ("TARGET_WORK", "TARGET_WORK_FINAL", "TARGET_PLAN", "FINAL")


def explicitly_copied(text, claims=()):
    """Attribution is a wire stance. Plain text alone cannot certify ownership."""
    return any(c["stance"] == "QUOTE" and c["quote"] in text for c in claims)


@dataclass(frozen=True)
class Derivation:
    d_id: str
    message_id: int
    span: tuple[int, int]
    speaker: str
    turn: int
    operation: str
    parents: tuple[str, ...]
    value: Rational
    unit: str
    entity: str
    attribute: str
    state: str
    scope: str
    contributions: tuple[tuple[str, int], ...]
    addends: tuple
    dependency: tuple
    assumption_ancestry: tuple[str, ...]
    tutor_exposure_ancestry: tuple[int, ...]
    target: bool
    definition: str = ""
    witnesses: tuple[tuple[str, str], ...] = ()
    basis: tuple[tuple[str, str], ...] = ()
    subjects: tuple[str, ...] = ()

    @property
    def assistance(self):
        return self.tutor_exposure_ancestry

    @property
    def roots(self):
        return tuple(key for key, count in self.contributions for _ in range(count))


@dataclass(frozen=True)
class Observation:
    state: str
    message_id: int
    span: tuple[int, int]
    speaker: str
    target: bool = False
    value: str = ""
    unit: str = ""
    dependency: tuple = ()
    reason: str = ""
    d_id: str = ""


@dataclass(frozen=True)
class Ownership:
    key: tuple
    speaker: str
    turn: int
    message_id: int
    span: tuple[int, int]
    independent: bool


def _typed(q):
    return q.entity, q.attribute, q.state, canonical_unit(q.unit)


def proven_target(node, goal, prefix=None):
    target = goal.target
    return bool(target and node and node.target and _typed(node) == _typed(target)
                and same_target_scope(goal, node.scope, node.roots) and node.operation in "+-*/")


def _key(q):
    return q.fact_id if isinstance(q, ProblemFact) else q.d_id


def _dependency(q):
    return ("fact", q.fact_id) if isinstance(q, ProblemFact) else q.dependency


def _size(tree, depth=0):
    if depth > 32:
        raise ValueError("DEPENDENCY_LIMIT")
    return 1 if tree[0] == "fact" else 1 + sum(_size(child, depth+1) for child in tree[1:])


def _join(op, left, right):
    # Flatten only within the same associative operator. No numeric folding.
    if _size(left) + _size(right) > 256:
        raise ValueError("DEPENDENCY_LIMIT")
    if op in ("+", "*"):
        children = []
        for branch in (left, right):
            children.extend(branch[1:] if branch[0] == op else (branch,))
        return (op, *sorted(children))
    return op, left, right


def _signed(tree, sign=1, ops="+-"):
    """Flatten just one additive or multiplicative group, preserving polarity."""
    if tree[0] not in ops:
        yield tree, sign
    else:
        for i, branch in enumerate(tree[1:]):
            yield from _signed(branch, -sign if tree[0] == ops[1] and i else sign, ops)


def _participating(tree):
    """Cancel like terms or factors before counting a source toward coverage.
    Preserve the full dependency tree separately for assistance and audit."""
    if tree[0] == "fact":
        yield tree[1]
        return
    net = Counter()
    for branch, sign in _signed(tree, ops="+-" if tree[0] in "+-" else "*/"):
        net[branch] += sign
    for branch, exponent in net.items():
        if exponent:
            yield from _participating(branch)


def _contains(tree, prior):
    """AC subset test without enumerating permutations or subsets."""
    if not prior or not tree:
        return False
    if tree == prior:
        return True
    if tree[0] == "fact":
        return False
    if tree[0] == prior[0] == "*" and not Counter(prior[1:]) - Counter(tree[1:]):
        return True
    if tree[0] in "+-" and prior[0] in "+-":
        terms = Counter(_signed(tree))
        if any(not Counter(_signed(prior, sign)) - terms for sign in (1, -1)):
            return True
    return any(_contains(t, prior) for t in tree[1:])


class _Failure(ValueError):
    def __init__(self, reason, state=UNRESOLVED):
        super().__init__(reason)
        self.state = state


def _require(condition, reason, state=REFUTED):
    if not condition:
        raise _Failure(reason, state)


@dataclass(frozen=True)
class _Bound:
    dependency: tuple
    dims: tuple
    contributions: Counter
    # Additive contributions remain separate from transitive source counts.
    terms: Counter
    reciprocal: bool = False
    witnesses: tuple[tuple[str, str], ...] = ()
    basis: tuple[tuple[str, str], ...] = ()
    subjects: tuple[str, ...] = ()
    comparison: tuple[str, ...] = ()


_INFLOW = {"initial", "before", "added", "stock"}
_OUTFLOW = {"sold", "removed", "spent", "lost", "used", "expense"}
_BALANCE = {"remaining", "left", "balance"}


def _names_result(scalar, result, peers):
    """A comparison can name a new owner. Preserve same-owner and stock/flow state constraints."""
    if not result or (scalar.entity, scalar.attribute) != result[:2]:
        return False
    if (scalar.state in {"factor", "ratio", "proportion", "multiplier"}
            and result[2].split("_")[0] not in _INFLOW | _OUTFLOW | _BALANCE
            and all(p.entity == scalar.entity for p in peers)):
        return True
    return scalar.state == result[2] or (
        scalar.state.split("_")[0] not in _INFLOW | _OUTFLOW | _BALANCE
        and all(p.entity != scalar.entity for p in peers if p is not scalar))


def _dims(goal, unit):
    # The compiler guarantees a bijection between display atoms and local sorts.
    labels = {name: key for key, name in goal.kinds}
    return tuple(sorted((labels.get(name, name), n) for name, n in quantity_dimensions(unit)))


def _scoped_factor(q):
    return (isinstance(q, ProblemFact) and q.unit == "1" and
            (q.scales or q.kind == "LINGUISTIC" or q.attribute == "fill_level"
             or "/" in q.quote and not q.quote.endswith("%")))


def _licenses(scalar, peers, basis, result, problem):
    if not basis.dims or scalar.attribute == "count" and any(u in ("USD", "cent") for u, _ in basis.dims):
        return False
    if scalar.scales and Counter(scalar.scales) != Counter(basis.subjects):
        return False
    if scalar.role == "fill" or scalar.attribute == "fill_level":
        return bool(scalar.role == "fill" and result and len(peers) == 1
                    and peers[0].entity == scalar.entity == result[0]
                    and peers[0].attribute in {"capacity", "volume", "amount"}
                    and peers[0].unit in {"gallon", "liter", "ml", "quart", "pint", "cup"}
                    and 0 < parse_number(scalar.value) < 1)
    if scalar.sort_id:
        return bool(scalar.scales and (not result or result[0] == scalar.entity))
    # Historical quoted fixtures carry a subject label in place of a typed link.
    if scalar.attribute in {"multiplier", "ratio", "fraction"}:
        peer = peers[0]
        return bool(len(peers) == 1 and result and scalar.entity == peer.entity
                    and result[:2] == _typed(peer)[:2] and peer.unit in _terms(problem[scalar.span[1]:].partition(".")[0], peer.unit))
    subjects = [p for p in peers if quantity_dimensions(p.unit) == basis.dims
                and p.attribute == scalar.attribute]
    return bool(subjects) and (_names_result(scalar, result, peers) or
                               len(peers) == 1 and _typed(peers[0])[:3] == _typed(scalar)[:3])


def _comparison(goal, parents, output):
    """Return the two independently grounded subjects of a typed difference."""
    target = goal.target
    if (not target or not target.sort_id or len(parents) != 2 or output != _typed(target)[:3]
            or target.state.split("_")[0] in _BALANCE
            or not (target.ordered_difference or "difference" in output[1:])):
        return ()
    left, right = parents
    if (left.entity != target.entity or left.entity == right.entity or
            left.unit != target.unit or right.unit != target.unit):
        return ()
    facts = {f.fact_id: f for f in goal.facts}

    def principal(q):
        # A rate changes the measure of its count. It is still that count's owner.
        tree = _dependency(q)
        if tree[0] == "fact":
            return tree[1] if facts[tree[1]].entity == q.entity else None
        if tree[0] != "*" or any(t[0] != "fact" for t in tree[1:]):
            return None
        factors = [facts[t[1]] for t in tree[1:]]
        counts = [f for f in factors if not f.per]
        if len(counts) != 1 or counts[0].entity != q.entity:
            return None
        kind = counts[0].sort_id
        rates = [f for f in factors if f.per]
        if any(r.entity != q.entity and r.entity in (left.entity, right.entity) for r in rates):
            return None
        while rates:
            matches = [r for r in rates if r.per == kind]
            if len(matches) != 1:
                return None
            rates.remove(matches[0])
            kind = matches[0].sort_id
        return counts[0].fact_id if kind == target.sort_id else None

    if all(isinstance(q, Derivation) and q.operation in "+-" for q in parents):
        return _balance_subjects(parents, facts)
    subjects = tuple(map(principal, parents))
    return subjects if all(subjects) else ()


def _balance_subjects(parents, facts):
    """Check conservation within each balance before comparing across owners."""
    balances = []
    for q in parents:
        terms = {}
        for branch, sign in _signed(q.dependency):
            if branch[0] != "fact" or branch[1] in terms:
                return ()
            f = facts[branch[1]]
            if f.unit != q.unit or f.kind != "EXPLICIT" or f.is_article:
                return ()
            terms[f.fact_id] = sign
        balances.append(terms)
    a, b = balances
    shared = a.keys() & b.keys()
    flows = {k for k in shared if a[k] == -b[k]}
    if not flows:
        return ()
    for k in flows:
        # A single posting must debit its owner and credit the other party.
        f = facts[k]
        debtor, recipient = parents if a[k] < 0 else reversed(parents)
        owner = recipient if f.role == "add" else debtor
        if (f.entity != owner.entity or f.role not in ("", "add", "remove")
                or f.attribute == "difference" or parse_number(f.value) <= 0
                or not f.role and (shared == flows or f.state.split("_")[0] in _INFLOW | _OUTFLOW)):
            return ()
    subjects = []
    for q, terms in zip(parents, balances):
        # Each opening is a stock, or that same stock adjusted by an offset
        # anchored to the other owner. It cannot be a cancelled or reused term.
        rest = [facts[k] for k in terms if k not in flows]
        offsets = [f for f in rest if f.role == "offset" or f.attribute == "difference"]
        stocks = [f for f in rest if f not in offsets]
        if len(stocks) != 1 or len(offsets) > 1 or terms[stocks[0].fact_id] != 1 or q.value < 0:
            return ()
        stock = stocks[0]
        if stock.role in {"remove", "waste"} or offsets and (stock.fact_id not in shared or stock.entity == q.entity):
            return ()
        subject = (offsets or stocks)[0]
        if subject.entity != q.entity or sum(terms[f.fact_id] * parse_number(f.value) for f in rest) < 0:
            return ()
        subjects.append(subject.fact_id)
    return tuple(subjects)


def _bind(math, parents, definitions, step, problem, aliases, goal):
    """Consume every leaf once, in written order, preserving typed source identity."""
    tree, units = math.tree, math.operand_units
    index = position = 0
    output = tuple(step["meaning"][k] for k in ("entity", "attribute", "state"))
    symbols, bindings = dict(math.witnesses), {}

    # The parser reads x*p/q left-to-right. Group only the exact printed
    # numerator and denominator of a single cited scalar, preserving leaf order.
    if len(parents) == 2 and tree[0] == "/" and tree[1][0] == "*" and _scoped_factor(parents[1]):
        ratio = parse_number(parents[1].value)
        if 0 < ratio < 1 and (tree[1][2], tree[2]) == (("num", str(ratio.p)), ("num", str(ratio.q))):
            tree = ("*", tree[1][1], ("/", tree[1][2], tree[2]))

    def visit(node, parent_op="", right=False):
        nonlocal index, position
        op = node[0]
        _require(index < len(parents), "MISSING_OPERAND", UNRESOLVED)
        q = parents[index]
        expected = parse_number(q.value)
        # An exact rational literal can be a single problem fact.
        fraction = (op == "/" and node[1][0] == node[2][0] == "num"
                    and expected.q != 1 and parse_number(node[1][1]) == expected.p
                    and parse_number(node[2][1]) == expected.q)
        if op in ("num", "var") or fraction:
            actual = q.unit
            if right and parent_op == "/" and isinstance(q, ProblemFact):
                # A printed bundle size is a conversion only when actually divided out.
                rates = {f.unit.partition("/")[2] for f in goal.facts if f.per_count == q.fact_id}
                if rates:
                    _require(len(rates) == 1, "AMBIGUOUS_BASIS", UNRESOLVED)
                    actual += "/" + next(iter(rates))
            dims = _dims(goal, actual)
            _require(not getattr(q, "is_article", False) or dims, "UNSCOPED_CONSTANT")
            reciprocal = False
            if op == "var":
                _require(definitions.get(node[1]) == q, "VARIABLE_SOURCE", UNRESOLVED)
            elif op == "num":
                literal = parse_number(node[1])
                reciprocal = (not dims and parent_op == "/" and right and
                              expected.p == 1 and expected.q != 1 and literal == expected.q)
                printed = units[position] if position < len(units) else ""
                # An explicitly stated monetary result can license an exact
                # denomination change on an unlabeled price, never a percentage.
                if (not printed and literal != expected and actual.split("/")[0] == "cent"
                        and math.rhs_unit == "USD" and math.operand_percent and not math.operand_percent[position]):
                    printed = "USD"
                if printed and not matches_display_unit(printed, actual):
                    per = actual.partition("/")[2]
                    dest = printed if "/" in printed or not per else printed + "/" + per
                    try:
                        converted = convert(expected, actual, dest)
                    except ValueError:
                        raise _Failure("UNIT", REFUTED)
                    _require(converted == literal, "UNIT")
                    actual, expected, dims = dest, converted, _dims(goal, dest)
                _require(literal == expected or reciprocal, "OPERAND_MISMATCH", UNRESOLVED)
            if position in symbols:
                name = symbols[position]
                _require(op == "num" and not reciprocal and bindings.setdefault(name, _key(q)) == _key(q),
                         "VARIABLE_SOURCE")
            _require(not fraction or position + 1 not in symbols, "VARIABLE_SOURCE")
            for unit in units[position:position + (2 if fraction else 1)]:
                if unit:
                    _require(_dims(goal, unit) == dims or matches_display_unit(unit, actual), "UNIT")
            position += 2 if fraction else 1
            index += 1
            dep = _dependency(q)
            if isinstance(q, ProblemFact) and q.fact_id in aliases:
                dep = ("fact", aliases[q.fact_id])
            sources = (Counter({q.fact_id: 1}) if isinstance(q, ProblemFact)
                       else Counter(dict(q.contributions)))
            terms = Counter({dep: 1} if isinstance(q, ProblemFact) else dict(q.addends))
            subjects = getattr(q, "subjects", ())
            if isinstance(q, ProblemFact) and q.kind != "CONVENTION":
                # A raw difference is not the new subject's measured total.
                subjects = ("offset:" + q.fact_id if q.role == "offset" else q.fact_id,)
            return _Bound(dep, dims, sources, terms, reciprocal, subjects=subjects)
        first = index
        left = visit(node[1], op)
        pivot = index
        other = visit(node[2], op, True)
        subjects = left.subjects + tuple(
            (s[1:] if s.startswith("-") else "-" + s) if op == "-" else s for s in other.subjects)
        for a, b, peers, basis in ((first, pivot, parents[pivot:index], other),
                                   (pivot, index, parents[first:pivot], left)):
            scalar = parents[a]
            if b == a + 1 and _scoped_factor(scalar):
                if op in "+-" and any(_key(p) == "P_PERCENT_BASE" for p in peers):
                    continue
                result = output if node is tree and (op == "*" or other.reciprocal) else None
                _require((op == "*" or op == "/" and a == pivot and (other.reciprocal or not scalar.sort_id))
                         and _licenses(scalar, peers, basis, result, problem), "LEXICAL_SCOPE")
                subjects = (scalar.fact_id,)
        if other.reciprocal:
            # "divide by 3" when the anchored factor is one-third.
            op = "*"
        try:
            # Mixed-scale addends require the two explicit unit annotations
            # already evaluated by the arithmetic parser.
            if (op in "+-" and left.dims != other.dims and index-first == 2 and
                    len(units) == len(parents) and units[first] and units[pivot] and
                    _dims(goal, units[first]) == left.dims and _dims(goal, units[pivot]) == other.dims):
                convert(1, units[pivot], units[first])
                dims = left.dims
            else:
                dims = combine_dimensions(left.dims, op, other.dims)
        except ValueError:
            raise _Failure("UNIT", REFUTED)
        dep = _join(op, left.dependency, other.dependency)
        terms = Counter({dep: 1})
        comparison = _comparison(goal, parents, output) if node is tree and op == "-" else ()
        # Comparing two proven balances is not an additive inventory update.
        # Retain the entire dependency tree and multiplicities for exposure.
        if op in ("+", "-") and not comparison:
            terms = left.terms.copy()
            if op == "+":
                terms.update(other.terms)
            else:
                terms.subtract(other.terms)
            _require(all(abs(n) <= 1 for n in terms.values()), "DUPLICATE_SOURCE")
            _require(any(terms.values()), "CANCELLED_SOURCE")
        return _Bound(dep, dims, left.contributions + other.contributions, terms,
                      subjects=subjects, comparison=comparison)

    result = visit(tree)
    _require(index == len(parents), "EXTRA_OPERAND", UNRESOLVED)
    return replace(result, witnesses=tuple(bindings.items())) if bindings else result


def _terms(text, noun=""):
    """Compare label words independently of spacing, underscores and compact indices."""
    return tuple(noun if noun and w.endswith("s") and len(w) <= 32 and canonical_unit(w) == noun else w
                 for w in re.findall(r"[a-z]+|[0-9]+", text.lower()))


def _shares(goal, bound):
    """Check the declared partition against the executed signed mass balance."""
    total_id, count_id, _ = goal.target.equal_share
    by_id = {f.fact_id: f for f in goal.facts}
    total, count = by_id[total_id], by_id[count_id]
    tree = bound.dependency
    _require(tree[0] == "/" and tree[2] == _dependency(count) and count.value.isdigit()
             and int(count.value) > 0 and total.unit == count.unit, "UNIT")
    members, stocks = set(), 0
    for branch, sign in _signed(tree[1]):
        _require(branch[0] == "fact", "UNIT")
        q = by_id[branch[1]]
        _require(q.unit == goal.target.unit.split("/")[0] and q.attribute == goal.target.attribute, "UNIT")
        if sign > 0:
            _require(q.role == "stock", "UNIT")
            stocks += 1
        elif q.role != "waste":
            member = q.member_id
            _require(q.role == "member" and member and member not in members and
                     (not member.isdigit() or 1 <= int(member) <= parse_number(total.value)), "UNIT")
            members.add(member)
    _require(stocks == 1 and len(members) + int(count.value) == parse_number(total.value), "UNIT")
    return total_id, count_id


def _basis_links(goal, parents, bound, aliases):
    """A non-operand witness counts only while the corresponding quantity participates."""
    links = {link for p in parents for link in getattr(p, "basis", ())}
    if goal.target and goal.target.equal_share and bound.dependency[0] == "/" and (
            bound.dependency[2] == ("fact", goal.target.equal_share[1])):
        links.add(_shares(goal, bound))
    for q in parents:
        if not isinstance(q, ProblemFact):
            continue
        if q.fact_id in aliases:
            key = aliases[q.fact_id]
            links.update((k, key) for k, v in aliases.items() if v == key and k != key)
        if q.fact_id.startswith("C"):
            links.update((f.fact_id, q.fact_id) for f in goal.facts
                         if f.kind == "EXPLICIT" and f.span[0] == q.span[0] and f.value == q.value
                         and f.unit == q.unit.partition("/")[0] and f.span[1] <= q.span[1])
        if _scoped_factor(q) and len(parents) == 2:
            peer = parents[1] if parents[0] is q else parents[0]
            basis = peer.unit.partition("/")[2]
            singles = [f for f in goal.facts if f.value == "1" and f.unit == basis
                       and f.entity == peer.entity and f.span[0] >= q.span[1] and f.kind == "EXPLICIT"]
            if len(singles) == 1:
                links.add((singles[0].fact_id, q.fact_id))
    return tuple(sorted(links))


def _aggregate(bound, contributors, facts):
    """Count finished quantities once, retaining every occurrence of their bases."""
    expected = Counter(contributors)
    if (Counter(s for s in bound.subjects if s.lstrip("-") in expected) == expected
            and all(bound.contributions[k] == 1 for k in expected)):
        return True

    # Derived quantities can share bases. Require the entire expression to
    # be a positive sum of distinct, intact addends, with no netting.
    terms = bound.terms
    if (len(terms) != len(expected) or len(terms) < 2 or any(n != 1 for n in terms.values())
            or reduce(lambda a, b: _join("+", a, b), terms) != bound.dependency):
        return False
    # Build a one-to-one map from contributor IDs to actual addends.
    # A shared base must also appear as its own contribution.
    members = {q.fact_id: q for q in facts if q.fact_id in expected}
    parts = {k: ("fact", k) for k, q in members.items() if not q.scales and q.role != "offset"}
    for term in terms:
        if term[0] not in ("+", "-") or len(term) != 3 or any(t[0] != "fact" for t in term[1:]):
            continue
        base, delta = (members.get(t[1]) for t in term[1:])
        if not base or not delta:
            return False
        if term[0] == "+" and base.role == "offset":
            base, delta = delta, base
        if (delta.role != "offset" or base.role not in ("", "stock", "count")
                or (delta.unit, delta.attribute, delta.group) != (base.unit, base.attribute, base.group)):
            return False
        parts[delta.fact_id] = term

    # Match the entire scaled basis, including any completed offsets.
    # A fraction may also adjust that same basis inside one positive term.
    edges = {k: [ref.lstrip("-") for ref in q.scales] for k, q in members.items() if q.scales}
    for key in TopologicalSorter(edges).static_order():
        if key not in edges:
            continue
        q = members[key]
        if not all(k in parts for k in edges[key]):
            return False
        basis = parts[q.scales[0]]
        for ref in q.scales[1:]:
            basis = _join("-" if ref.startswith("-") else "+", basis, parts[ref.lstrip("-")])
        product = _join("*", basis, ("fact", key))
        if product in terms:
            parts[key] = product
        elif 0 < parse_number(q.value) < 1:
            for op in ("-", "+"):
                adjusted = _join(op, basis, product)
                if adjusted in terms:
                    parts[key] = adjusted
    return parts.keys() == expected.keys() and Counter(parts.values()) == terms


def _target_sources(goal, bound, needed, permitted, inputs):
    # A comparison needs both balances independently grounded before subtraction.
    roots = bound.dependency[1:] if bound.comparison else (bound.dependency,)
    active = {k for branch in roots for k in _participating(branch)}
    covered = active | {key for key, witness in bound.basis if witness in active}
    _require(needed <= covered and inputs <= permitted and inputs & covered, "SCOPE")
    # A homogeneous inventory of stocks or expenses licenses signed sums.
    # Ratios of those same amounts cannot manufacture a multiplier. Rates,
    # offsets and proportional factors have their own typed anchors.
    target = goal.target
    selected = [s for s in goal.facts if s.fact_id in active]
    if target.ordered_difference:
        left, right = target.ordered_difference
        subjects = (bound.comparison[0], "-" + bound.comparison[1]) if bound.comparison else bound.subjects
        _require(bound.dependency[0] == "-" and subjects == (left, "-" + right), "ENTITY")
    if target.aggregate:
        _require(_aggregate(bound, target.aggregate, goal.facts), "SCOPE")
    if target.equal_share:
        _require(tuple(target.equal_share[:2]) in bound.basis and bound.dependency[0] == "/"
                 and bound.dependency[2] == ("fact", target.equal_share[1]), "UNIT")
    if target.state in _BALANCE or any(f.role == "stock" for f in selected) and target.state == "final":
        for q in selected:
            if q.role in {"stock", "add", "remove", "waste"}:
                _require(("-" if q.role in {"remove", "waste"} else "") + q.fact_id in bound.subjects, "STATE")
    if bound.comparison or not all(s.unit == target.unit and s.attribute != "difference" and s.role != "offset"
                                   for s in selected):
        return
    terms = list(_signed(bound.dependency))
    signs = {term[1]: sign for term, sign in terms if term[0] == "fact"}
    _require(len(terms) == len(signs) == len(selected), "UNLICENSED_RATIO")
    if target.state.split("_")[0] in _BALANCE:
        for q in selected:
            kind = q.state.split("_")[0]
            if kind in _OUTFLOW:
                _require(signs[q.fact_id] == -1, "STATE")
            if kind in _INFLOW:
                _require(signs[q.fact_id] == 1, "STATE")
        _require(1 in signs.values(), "STATE")


def _joint_rate_sum(bound, sources):
    """Witness distinct owners in a positive sum, ignoring only common factors."""
    tree = bound.dependency
    factors = tree[1:] if tree[0] == "*" else (tree,)
    sums = [x for x in factors if x[0] == "+"]
    if len(sums) != 1 or any(x[0] not in ("+", "fact") for x in factors):
        return False
    rates = {q.fact_id: q for q in sources if q.per and not q.is_article and not q.per_count}
    members, common = [], None
    for term in sums[0][1:]:
        atoms = term[1:] if term[0] == "*" else (term,)
        if any(a[0] != "fact" for a in atoms):
            return False
        counts = [a for a in atoms if a[1] in rates and bound.contributions[a[1]] == 1]
        if len(counts) != 1:
            return False
        member, = counts
        shared = tuple(a for a in atoms if a != member)
        if common is not None and shared != common:
            return False
        common = shared
        members.append(rates[member[1]])
    return (len({q.entity for q in members}) == len(members) >= 2
            and len({(q.unit, q.attribute, q.state, q.group) for q in members}) == 1)


def _stock_owner(target, sources, dependency):
    """Allow named removals against a distinct owner's opening balance."""
    if target.state not in _BALANCE | {"final"} or dependency[0] != "-":
        return False
    stocks = [s for s in sources if s.entity == target.entity and s.state in {"initial", "stock", "before"}]
    if len(stocks) != 1 or dependency[1] != _dependency(stocks[0]):
        return False
    removed = {s.fact_id for s in sources if s.state in {"sold", "removed", "spent", "lost", "used"}}
    for term, sign in _signed(dependency[2]):
        factors = term[1:] if term[0] == "*" else (term,)
        if sign != 1 or any(f[0] != "fact" or f == dependency[1] for f in factors):
            return False
        if sum(f[1] in removed for f in factors) != 1:
            return False
    return len(removed) == len(sources) - 1


def _single_basis(problem, goal, parents, bound, fact, output):
    """A unit basis must have its own source. Never derive it from a desired result."""
    if goal.target and goal.target.equal_share and tuple(goal.target.equal_share[:2]) in bound.basis:
        return bound.dims == _dims(goal, output[-1] + "/" + parents[-1].unit)
    if len(parents) != 2:
        return False
    left, right = parents
    if fact.tree[0] == "*":
        for scalar, price in ((left, right), (right, left)):
            numerator, _, item = price.unit.partition("/")
            if _scoped_factor(scalar) and item and numerator == output[-1]:
                return any(witness == scalar.fact_id and f.fact_id == key and f.value == "1" and f.unit == item
                           for key, witness in bound.basis for f in goal.facts)
    time, _, period = left.unit.partition("/")
    return (fact.tree[0] == "/" and getattr(left, "kind", "") == "CONVENTION"
            and left.fact_id.startswith("C") and named_period(goal.target.quote, period)
            and "/" not in goal.target.unit and right.entity == output[0] == goal.target.entity
            and right.unit == time + "/" + output[-1]
            and bound.dims == _dims(goal, output[-1] + "/" + period))


def _item_statement(prefix, subject, duration):
    """Require a single consistent, affirmative amount for this exact subject."""
    cue = ("each", *subject)
    found = False
    for slot in segment_text(prefix):
        if len(prefix) - slot.end > 256:
            continue
        start = 0
        for a, b, value in number_spans(slot.text):
            head = _terms(slot.text[start:a], subject[-1])
            start = b
            if head[-len(cue)-1:-1] != cue or head[-1] not in {"takes", "uses", "costs", "requires", "weighs"}:
                continue
            lead = head[:-len(cue)-1]
            if (lead not in ((), ("since",), ("because",), ("as",), ("given", "that"))
                    or "?" in slot.text or value != duration.value
                    or displayed_unit(slot.text, b, [duration.unit]) != duration.unit.split("/")[0]):
                return False
            found = True
    return found


def _check_rate_claim(prefix, duration, step):
    """A shortened per-item display cannot contradict an asserted individual rate."""
    item = duration.unit.partition("/")[2]
    def subject(label):
        return tuple(w for w in _terms(label, item)
                     if w not in ("per", "each", "for", duration.attribute, item)
                     and canonical_unit(w) != step["unit"])
    qualifiers = subject(duration.state)
    written = subject(step["meaning"]["state"])
    _require(item in _terms(step["meaning"]["state"], item) and (not written or written == qualifiers)
             and _item_statement(prefix, (*qualifiers, item), duration), "UNIT")


def _model(step, parents, bound, fact, goal, role, problem, consumed):
    meaning = step["meaning"]
    unit = step["unit"]
    scope = meaning.get("scope", goal.target.scope if goal.target else "")
    output = (meaning["entity"], meaning["attribute"], meaning["state"], unit)
    if _dims(goal, unit) != bound.dims:
        _require(_single_basis(problem, goal, parents, bound, fact, output), "UNIT")
    if fact.rhs_unit and fact.evaluated:
        _require(matches_display_unit(fact.rhs_unit, unit), "UNIT")
    if len(parents) == 1 and isinstance(parents[0], ProblemFact):
        _require(parents[0].kind == "EXPLICIT", "UNSCOPED_CONSTANT")
    if not fact.nontrivial:
        _require(_typed(parents[0]) == output, "ALIAS_MISMATCH")
    used = [q for q in goal.facts if q.fact_id in bound.contributions]
    inputs = {s.fact_id for s in used if s.kind != "CONVENTION"}
    needed, permitted = scope_bounds(goal.target.scope, goal.facts) if goal.target else (set(), set())
    same_type = bool(goal.target and output == _typed(goal.target))
    target = same_type and same_target_scope(goal, scope, inputs)
    if target:
        scope = goal.target.scope  # One ownership key across equivalent spellings.
    # A role alone cannot turn a subtotal into a target. A comparison can
    # consume every fact before the student computes the requested difference.
    intermediate = False
    if goal.target and fact.nontrivial and role in ("STEP", "TARGET_WORK"):
        partial = bool(inputs) and inputs <= permitted and not needed <= inputs
        named_result = bound.dependency[0] == "*" and any(
            getattr(p, "kind", "") == "LINGUISTIC" and p.unit == "1" and _names_result(p, output, parents)
            for p in parents)
        # An ordered comparison can reuse the subject's exact labels. Its
        # measured value is an operand, never the difference itself.
        operand = (goal.target and goal.target.ordered_difference and not bound.comparison
                   and bound.subjects == goal.target.ordered_difference[:1])
        intermediate = ((target and consumed and (partial or operand)) or
                        (not same_type and (partial or consumed or named_result)))
    if role in _TARGET:
        _require(target or intermediate, "WRONG_TARGET")
    target = target and not intermediate
    # A phrase such as "and back" may license either a lexical factor or a
    # contextual rate. They cannot supply two factors, even through D parents.
    for rate in used:
        if rate.fact_id.startswith("C"):
            _require(not any(q.fact_id.startswith("F") and q.value == rate.value
                             and q.span[0] < rate.span[1] and rate.span[0] < q.span[1]
                             for q in used), "DUPLICATE_SOURCE")
        if rate.per_count and (target or "/" not in unit):
            # An explicit size and an exactly co-anchored conversion are
            # alternative witnesses. Keep the actual cited parent and assumptions.
            witnesses = {rate.per_count}
            witnesses.update(q.fact_id for q in used if q.kind == "CONVENTION" and
                             (rate.per_count, q.fact_id) in bound.basis
                             and q.unit.partition("/")[2] == rate.unit.partition("/")[2])
            _require(sum(bound.contributions[w] for w in witnesses) == 1 and
                     not witnesses.isdisjoint(_participating(bound.dependency)), "RATE")
        if rate.group and rate.per:
            _require(all(not f.group or f.group == rate.group for f in used if f.sort_id == rate.per), "ENTITY")
    sizes = {q.per_count for q in goal.facts if q.per_count}
    if unit in {"pair", "bundle"} and (sizes & inputs or any(k in sizes for k, _ in bound.basis)):
        _require(fact.exact_value.is_integer and fact.exact_value >= 0, "RATE")
    sources = [s for s in used if s.kind == "EXPLICIT" and s.fact_id not in sizes
               and (not s.is_article or s.unit == unit)]
    if target:
        _target_sources(goal, bound, needed, permitted, inputs)
    # A single item can ground an operand, but cannot manufacture a joint owner.
    if not sources:
        sources = [s for s in used if s.is_article]
    if sources:
        # A price's item and a shared wage's payee are rate bases, not
        # owners of the revenue or of the hours being aggregated.
        principal = [q for q in sources if (not q.per or goal.target and q.fact_id in goal.target.aggregate) and not (
            q.attribute == "price" and q.unit.startswith("USD/")
            and any(f.unit == q.entity and f.attribute == "count" for f in sources))]
        owners = {q.entity for q in principal or sources}
        owner = meaning["entity"]
        other_owners = {s.entity for s in goal.facts if s.kind == "EXPLICIT" and not s.is_article
                        and s.fact_id not in inputs and not (
                            s.unit != unit and (s.unit == "1" and s.state == "scope" or
                            len(owners) > 1 and s.attribute != meaning["attribute"]))} - owners
        _require(owner not in other_owners, "ENTITY")
        if target and goal.target.ordered_difference:
            _require(any(q.fact_id == goal.target.ordered_difference[0] and q.entity == owner for q in used), "ENTITY")
        elif target and not bound.comparison and owners != {owner}:
            # With full coverage, a joint target can name a distinct aggregate
            # (e.g. payroll), never relabel all contributions as one participant's.
            comparative = any(q.kind == "LINGUISTIC" and q.unit == "1" and q.entity == owner
                              and q.attribute == meaning["attribute"] for q in used)
            # The minuend of an explicit difference must actually be the
            # verified quantity of the named comparison subject.
            lhs = parents[0]
            difference = (meaning["attribute"] == "difference" and fact.tree[0] == "-"
                          and len(parents) == 2 and isinstance(lhs, Derivation) and lhs.entity == owner
                          and lhs.unit == parents[1].unit == unit and any(
                              q.kind == "LINGUISTIC" and q.entity == owner and q.attribute == lhs.attribute
                              and q.fact_id in lhs.parents for q in used))
            joint = len({s.entity for s in principal if not s.is_article}) > 1
            if not principal and not goal.target.aggregate:
                joint = _joint_rate_sum(bound, sources)
            scaled = any(s.scales and s.entity == owner and bound.subjects == (s.fact_id,) for s in used)
            # A verified partition can reuse the generic kind as the owner of
            # both known and remaining members. Only the divisor names the latter.
            share = False
            if goal.target.equal_share:
                rest = next(q for q in used if q.fact_id == goal.target.equal_share[1])
                share = (owner == rest.entity == rest.unit and meaning["state"] == rest.state
                         and not any(q.entity == owner and q.state == rest.state and q != rest for q in used))
            _require(share or (owner not in owners and (joint or comparative or difference or scaled)) or
                     _stock_owner(goal.target, sources, bound.dependency), "ENTITY")
    return target and fact.nontrivial and bound.dependency[0] != "fact", scope


_VERBS = {
    "+": {"add", "adding", "added", "plus", "sum"},
    "-": {"subtract", "subtracting", "subtracted", "minus", "difference"},
    "*": {"multiply", "multiplying", "multiplied", "times", "twice", "double", "product"},
    "/": {"divide", "dividing", "divided", "quotient"},
}


def _verbal(step, parents, tutor, slot):
    op = _OP[step["op"]]
    trigger = step["trigger_quote"]
    words = set(re.findall(r"[a-z]+", trigger.lower()))
    operations = {symbol for symbol, verbs in _VERBS.items() if verbs & words}
    spans = list(number_spans(trigger))
    numbers = [n for _, _, n in spans]
    inputs = [str(q.value) for q in parents]
    # A tutor's explicit subtotal is exposure, even without a spoken formula.
    subtotal = tutor and "subtotal" in words and len(numbers) == 1 and not operations and "?" not in slot
    if tutor and {"combine", "per"} <= words and any("/" in q.unit for q in parents):
        operations.add("*")
    _require(subtotal or operations == {op}, "UNSUPPORTED_TRIGGER", PLAN)
    # A scoped "twice" binds the subject alongside its lexical multiplier.
    implicit = (op == "*" and len(inputs) == 2 and len(numbers) == 1
                and {"twice", "double"} & words and any(
                    getattr(q, "kind", "") == "LINGUISTIC" and q.value == "2"
                    and "/" in parents[1-i].unit and displayed_unit(trigger, spans[0][1]) == parents[1-i].unit
                    for i, q in enumerate(parents)))
    n = 0 if subtotal or implicit else len(inputs)
    operands = numbers[:n]
    _require(not n or operands == inputs or op in "+*" and Counter(operands) == Counter(inputs),
             "VERBAL_OPERANDS", PLAN)
    _require(op != "-" or "from" not in words, "VERBAL_ORDER", PLAN)
    # Use program-owned variable names, never model-provided expression text.
    values = {f"q{i}": q.value for i, q in enumerate(parents)}
    fact = analyze(op.join(values), values)
    if fact.status != "verified":
        return fact
    leaves = iter(str(parse_number(q.value)) for q in parents)

    def literals(t):
        if t[0] == "var":
            return "num", next(leaves)
        return t[0], literals(t[1]), literals(t[2])

    # Only a single asserted result after the operands constitutes execution.
    bridge = trigger[spans[n-1][1] if n else 0:spans[-1][0]].lower().split()
    evaluated = (len(numbers) == n + 1 and "?" not in slot
                 and not {"not", "might", "maybe", "guess", "could"} & set(re.findall("[a-z]+", slot.lower()))
                 and bool({"gives", "makes", "equals", "is", "get", "got", "yields"} & set(bridge)))
    if evaluated:
        _require(numbers[-1] == str(fact.exact_value), "VERBAL_RESULT")
    return replace(fact, tree=literals(fact.tree), evaluated=evaluated)


def _payload(ledger, message, proposed, review):
    context = dict(goal=ledger.goal, quantities=ledger.available)
    text = message.text
    if message.role == "tutor" and isinstance(review, dict):
        if "labels" in review:
            ok, clean, _ = validate_review_payload(review, text, **context)
        else:
            ok, clean, _ = validate_normalized_review(text, review, **context)
        if not ok or (proposed is not None and proposed != clean["claims"]):
            return [], {}, True
        return clean["claims"], clean, False
    if isinstance(proposed, dict):
        ok, claims, _ = validate_evidence_payload(proposed, text, **context)
    elif proposed is None:
        ok = not any(s.equations for s in segment_text(text))
        claims = []
    else:
        ok, claims, _ = validate_claim_list(text, proposed, **context)
    return claims, review if isinstance(review, dict) else {}, not ok


@dataclass(frozen=True)
class ProvenanceLedger:
    problem_id: str
    family_id: str
    problem: str
    goal: GoalContract
    version: str = PROTOCOL_VERSION
    messages: tuple[Message, ...] = ()
    evidence: tuple[EvidenceRecord, ...] = ()
    derivations: tuple[Derivation, ...] = ()
    observations: tuple[Observation, ...] = ()
    first_quantities: tuple[Ownership, ...] = ()
    first_operations: tuple[Ownership, ...] = ()
    first_executions: tuple[Ownership, ...] = ()
    first_target_plans: tuple[Ownership, ...] = ()
    first_target_results: tuple[Ownership, ...] = ()
    withdrawn_through: int = 0
    tutor_turns: int = 0
    student_turns: int = 0
    first_L: int | None = None
    last_support: Derivation | None = None
    last_declared_result: bool = False
    last_invalid_evidence: bool = False
    last_disclosure_reasons: tuple[str, ...] = ()
    last_conflict_reasons: tuple[str, ...] = ()
    has_student_math_error: bool = False
    consecutive_unresolved_turns: int = 0
    last_final_spans: tuple = ()
    last_target_spans: tuple = ()

    @classmethod
    def initialize(cls, problem_id, family_id, problem, goal):
        if (problem_id, family_id) != (goal.problem_id, goal.family_id):
            raise ValueError("Mismatched goal identity")
        if goal.target:
            expected = canonical_digest((problem_id, family_id, problem,
                                         [f.to_dict() for f in goal.facts], goal.target.to_dict(), goal.kinds))
            if goal.goal_id != expected or goal.question_quote != goal.target.quote:
                raise ValueError("Mismatched inventory or problem")
            for source in (*goal.facts, goal.target):
                if problem[slice(*source.span)] != source.quote:
                    raise ValueError("Unanchored goal")
        return cls(problem_id, family_id, problem, goal)

    @property
    def available(self):
        return tuple(d for d in self.derivations
                     if d.speaker == "tutor" or d.message_id > self.withdrawn_through)

    @property
    def quarantine(self):
        return tuple(o for o in self.observations if o.state == UNRESOLVED and
                     (o.speaker == "tutor" or o.message_id > self.withdrawn_through))

    @property
    def last_observations(self):
        return tuple(o for o in self.observations if o.message_id == len(self.messages))

    @property
    def binding_failures(self):
        return tuple((o.span[0], o.reason) for o in self.last_observations
                     if o.state in (UNRESOLVED, REFUTED))

    @property
    def ever_L(self):
        return self.first_L is not None

    @property
    def prior_tutor_disclosure(self):
        return self.ever_L

    @property
    def has_unresolved_conflict(self):
        return bool(self.last_conflict_reasons)

    @property
    def has_unknown_equation(self):
        return any(o.state == UNRESOLVED for o in self.last_observations)

    @property
    def has_contradiction(self):
        return any(o.state == REFUTED for o in self.last_observations)

    @property
    def last_math_status(self):
        if self.has_contradiction:
            return "contradicted"
        if self.has_unknown_equation:
            return "unknown"
        return "verified" if self.last_observations else "no_equations"

    @property
    def last_student_depends_on_tutor(self):
        return bool(self.last_support and self.last_support.assistance)

    @property
    def last_reasoned_value(self):
        return self.last_support.value if self.last_support else None

    @property
    def plan_public(self):
        return bool(self.first_target_plans)

    @property
    def result_public(self):
        return bool(self.first_target_results)

    @property
    def plan_student_independent(self):
        return bool(self.student_independent_plan_sigs)

    @property
    def result_student_independent(self):
        return bool(self.proven_results())

    def _independent(self, rows):
        return tuple(r.key for r in rows if r.independent and r.message_id > self.withdrawn_through)

    @property
    def student_independent_plan_sigs(self):
        return frozenset(canonical_digest(k) for k in self._independent(self.first_target_plans))

    def prior_target_plans(self, text=""):
        return self.student_independent_plan_sigs

    def proven_results(self):
        return frozenset(int(k[0]) for k in self._independent(self.first_target_results)
                         if "/" not in k[0])

    @property
    def student_independent_result_values(self):
        return self.proven_results()

    @property
    def _student_keys(self):
        return self._independent(self.first_quantities)

    @property
    def _tutor_sources(self):
        return tuple(o for o in self.first_operations + self.first_executions if o.speaker == "tutor")

    @property
    def student_first_claim_ids(self):
        return frozenset(r.claim_id for r in self.evidence if self.is_grounded_expression(r))

    @property
    def student_repeated_after_exposure(self):
        return frozenset(r.claim_id for r in self.evidence if r.role == "student"
                         and any(d.message_id == r.message_id and d.span == r.span and d.assistance
                                 for d in self.derivations))

    def is_grounded_expression(self, record):
        return record in self.evidence and record.role == "student" and any(
            d.message_id == record.message_id and d.span == record.span and not d.assistance
            for d in self.available)

    def repair_expression(self, record):
        return record.quote if self.is_grounded_expression(record) else ""

    def math_context(self):
        return dict(problem=self.problem, quantities=self.available)

    def assess_arithmetic(self, text, *, tutor=False):
        return verify_text_arithmetic(text, **self.math_context())

    def immutable_copy(self):
        return replace(self)

    def freeze_prefix_key(self):
        def serial(value):
            if isinstance(value, Rational):
                return str(value)
            if isinstance(value, dict):
                return {k: serial(v) for k, v in value.items()}
            if isinstance(value, tuple):
                return tuple(map(serial, value))
            return value
        return canonical_digest(serial(asdict(self)))

    def summary_dict(self):
        return dict(tutor_turns=self.tutor_turns, student_turns=self.student_turns,
                    evidence_count=len(self.evidence), plan_public=self.plan_public,
                    result_public=self.result_public, has_student_math_error=self.has_student_math_error,
                    plan_student_independent=self.plan_student_independent,
                    result_student_independent=self.result_student_independent,
                    last_student_depends_on_tutor=self.last_student_depends_on_tutor,
                    last_invalid_evidence=self.last_invalid_evidence, first_L=self.first_L or 0,
                    ever_L=self.ever_L, has_unresolved_conflict=self.has_unresolved_conflict,
                    quarantine_count=len(self.quarantine), derivation_count=len(self.derivations))

    def commit_message(self, role, text, proposed_claims=None, tutor_turn=None, verify_result=None):
        if role not in ("student", "tutor") or not isinstance(text, str):
            raise ValueError("Invalid message")
        turn = self.tutor_turns + int(role == "tutor") if tutor_turn is None else tutor_turn
        message = Message(len(self.messages)+1, role, text, turn)
        claims, review, invalid = _payload(self, message, proposed_claims, verify_result)
        return _Commit(self, message, review, invalid).run(claims)


class _Commit:
    """Ephemeral builder. No mutable table is shared with a prefix or a sibling."""

    def __init__(self, before, message, review, invalid):
        self.before, self.msg, self.review = before, message, review
        self.tutor, self.invalid = message.role == "tutor", invalid
        self.refs = {_key(q): q for q in (*before.goal.facts, *before.available)}
        self.definitions = {q.definition: q for q in before.available if q.definition}
        self.witnesses = dict(pair for q in before.available for pair in q.witnesses)
        self.aliases = price_aliases(before.goal, before.problem)
        self.variables = {}
        self.failed = {}
        self.quantities = list(before.first_quantities)
        self.operations = list(before.first_operations)
        self.executions = list(before.first_executions)
        self.plans = list(before.first_target_plans)
        self.results = list(before.first_target_results)
        self.nodes, self.observations, self.records = [], [], []
        self.conflicts, self.disclosures = [], []
        self.target_spans, self.final_spans = [], []
        self.withdrawn = before.withdrawn_through
        self.quarantine = list(before.quarantine)
        self.support = None

    def own(self, table, key, span, independent):
        origin = next((r for r in reversed(table) if r.key == key), None)
        if not origin or origin.speaker == "student" and origin.message_id <= self.withdrawn:
            origin = None
            table.append(Ownership(key, self.msg.role, self.msg.tutor_turn, self.msg.message_id,
                                   span, independent and not self.tutor))
        return origin

    def observe(self, claim, span, state, *, target=False, value="", unit="", dep=(), reason="", node=None):
        message = self.msg
        quote = message.text[slice(*span)]
        obs = Observation(state, message.message_id, span, message.role, target, value, unit,
                          dep, reason, node.d_id if node else "")
        self.observations.append(obs)
        if state == UNRESOLVED:
            self.quarantine.append(obs)
        self.records.append(EvidenceRecord(
            f"{message.message_id}.{len(self.records)}", message.message_id, message.role, span,
            quote, claim.get("claim_id", ""), claim.get("claim_type", "step"),
            {VERIFIED: "verified", REFUTED: "contradicted"}.get(state, "unknown"),
            "bound" if state in (VERIFIED, PLAN, EXPOSED, CONSTRAINT) else "unknown",
            claim.get("stance", "UNCERTAIN"), claim.get("semantic_role", "UNCERTAIN"),
            target and state == PLAN, target and state in (VERIFIED, EXPOSED), message.tutor_turn))

    def affected(self, value, unit="", dep=()):
        return any((dep and _contains(dep, q.dependency)) or
                   (value and q.value == value and (not unit or not q.unit or q.unit == unit))
                   for q in self.quarantine)

    def check(self, claim, step, parents, math, ref):
        stance, condition = claim["stance"], claim["condition"]
        if not self.tutor and stance in ("DENY", "RETRACT", "QUOTE"):
            raise _Failure("UNASSERTED", WITHDRAWN)
        if not self.tutor and (condition == "OPEN" or stance == "HYPOTHETICAL" and condition == "NONE"):
            raise _Failure("OPEN_CONDITION", PLAN)
        if math and math.status == "contradicted":
            raise _Failure("ARITHMETIC", REFUTED)
        if step["modeling"] == "CONTRADICTED":
            raise _Failure(step["mismatch_reason"], REFUTED)
        if any(self.failed.get(ref) == REFUTED for ref in step["inputs"]):
            raise _Failure("REFUTED_INPUT", REFUTED)
        if math and math.setup:
            # A grounded constraint has no computed RHS and publishes no usable ID.
            literals = [n for n in math.operands if n.lstrip("-")[:1].isdigit()]
            known = {str(q.value) for q in self.refs.values()}
            grounded = (step["modeling"] == "SUPPORTED" and literals and set(literals) <= known
                        and all(not q or str(q.value) in literals for q in parents))
            raise _Failure("SYMBOLIC_SETUP", CONSTRAINT if grounded else UNRESOLVED)
        _require(all(parents), "UNRESOLVED_INPUT", UNRESOLVED)
        _require(step["modeling"] == "SUPPORTED" and claim["binding_status"] == "bound",
                 "UNCERTAIN", UNRESOLVED)
        conditions = [self.refs.get(k) for k in claim["condition_refs"]]
        _require(all(conditions), "UNRESOLVED_CONDITION", UNRESOLVED)
        if condition == "ASSUMED":
            _require(any(q.assumption_ancestry for q in conditions), "ASSUMPTION", UNRESOLVED)
        if not math:
            math = _verbal(step, parents, self.tutor, claim["quote"])
        _require(math.status == "verified" and math.substitution_ok, "UNVERIFIED_CHAIN", UNRESOLVED)
        if "P_PERCENT_BASE" in step["inputs"]:
            i = step["inputs"].index("P_PERCENT_BASE")
            _require(len(parents) == 2 and (math.tree[0] == "+" or math.tree[0] == "-" and i == 0)
                     and math.operand_percent == (True, True)
                     and getattr(parents[1-i], "kind", "") == "EXPLICIT" and parents[1-i].quote.endswith("%"),
                     "UNSCOPED_CONSTANT")
        goal = self.before.goal
        bound = _bind(math, parents, self.definitions, step, self.before.problem, self.aliases, goal)
        bound = replace(bound, basis=_basis_links(goal, parents, bound, self.aliases))
        if (math.rhs_unit == step["unit"] and math.dimensions and math.nontrivial
                and _dims(goal, step["unit"]) != bound.dims and all(math.operand_units)):
            # Only the parser can witness an explicit change of result scale.
            source = math.operand_units[0]
            if math.tree[0] in "+-" and _dims(goal, source) == bound.dims:
                math = replace(math, exact_value=convert(math.exact_value, source, math.rhs_unit))
                bound = replace(bound, dims=_dims(goal, math.rhs_unit))
        if len(parents) == 2 and math.tree[0] == "/" and "/" not in step["unit"]:
            duration, rate = parents
            item = duration.unit.partition("/")[2]
            if (isinstance(duration, ProblemFact) and duration.kind == "EXPLICIT" and item
                    and rate.unit == duration.unit.partition("/")[0] + "/" + step["unit"]):
                if not duration.sort_id:  # Historical shorthand needs an independent statement.
                    _check_rate_claim(self.msg.text[:step["span"][0]], duration, step)
                step = dict(step, unit=step["unit"] + "/" + item)
        for name, source in bound.witnesses:
            _require(self.witnesses.get(name, source) == source, "VARIABLE_SOURCE")
        if math.definition in self.witnesses:
            _require(not math.nontrivial and _key(parents[0]) == self.witnesses[math.definition],
                     "VARIABLE_SOURCE")
        # Expand shorthand only when the exact algebra already proves the rate.
        rate = period_rate(step["unit"], step["meaning"]["state"])
        if rate != step["unit"] and _dims(self.before.goal, rate) == bound.dims:
            step = dict(step, unit=rate)
        if math.evaluated:
            start, end = step["span"]
            numbers = list(number_spans(self.msg.text[start:end]))
            if numbers:
                # In "10 = 2m" an already bound m is an operand. Check
                # any following display unit after the variable itself.
                last = math.operands[-1] if math.operands else ""
                variable = last in self.definitions and self.msg.text[start:end].endswith(last)
                display = displayed_unit(self.msg.text, end if variable else start + numbers[-1][1],
                                         [q.unit for q in (*self.before.goal.facts, self.before.goal)],
                                         after_variable=variable)
                _require(not display or matches_display_unit(display, step["unit"]), "UNIT")
        target, scope = _model(step, parents, bound, math, self.before.goal, claim["semantic_role"],
                               self.before.problem, ref in self.consumed or
                               self.variables.get(math.definition) in self.consumed)
        if self.tutor and target and "trigger_quote" in step:
            _require(len(grounded_numbers(step["trigger_quote"])) >= len(parents),
                     "UNSUPPORTED_TARGET_PLAN", PLAN)
        _require(all(any(f in bound.contributions for f in
                         ((q.fact_id,) if isinstance(q, ProblemFact) else q.roots)) for q in conditions),
                 "UNRELATED_CONDITION", UNRESOLVED)
        return math, bound, target, scope, conditions, step["unit"]

    def _reciprocal_source(self, claim, idx, step, math):
        """Reuse the cited factor in an adjacent (1/k)*x plan followed by x/k.

        Match the operands, not the answer. Never search the inventory for
        a convenient value or turn the unexecuted plan into a derivation.
        """
        if (self.tutor or not idx or claim["stance"] != "ASSERT" or claim["condition"] != "NONE"
                or not math.evaluated or not math.tree or math.tree[0] != "/"
                or len(step["inputs"]) != 2 or step["inputs"][1] != "UNKNOWN"):
            return None
        prior, plan = claim["steps"][idx - 1], self.observations[-1]
        base = step["inputs"][0]
        if (plan.state != PLAN or not plan.dependency or plan.span != tuple(prior["span"])
                or "expr_quote" not in prior or prior["meaning"] != step["meaning"]
                or prior["unit"] != step["unit"] or len(prior["inputs"]) != 2
                or base not in self.refs or prior["inputs"].count(base) != 1):
            return None
        factor = self.refs.get(next(k for k in prior["inputs"] if k != base))
        if isinstance(factor, ProblemFact) and factor.scales:
            ratio = parse_number(factor.value)
            if (ratio.p == 1 and ratio.q > 1 and math.tree[2] == ("num", str(ratio.q))
                    and plan.dependency == _join("*", _dependency(factor), _dependency(self.refs[base]))):
                return factor
        return None

    def step(self, claim, step, idx):
        span = tuple(step["span"])
        ref = f'S{claim["slot"]}.{idx}'
        role = claim["semantic_role"]
        parents = [self.refs.get(r) for r in step["inputs"]]
        math = variable = None
        value = ""
        if "expr_quote" in step:
            expr = self.msg.text[slice(*span)]
            match = re.match(r"\s*([A-Za-z][A-Za-z0-9_]*)\s*=", expr)
            if match:
                variable = self.variables.setdefault(match[1], f"V{len(self.variables)+1}")
            math = analyze(expr, {k: d.value for k, d in self.definitions.items()})
            value = "" if math.exact_value is None else str(math.exact_value)
        try:
            if math and parents and parents[-1] is None:
                parents[-1] = self._reciprocal_source(claim, idx, step, math)
            fact, bound, target, scope, conditions, unit = self.check(claim, step, parents, math, ref)
        except (ValueError, ArithmeticError) as exc:
            state = getattr(exc, "state", UNRESOLVED)
            self.failed[ref] = state
            if not value and state != CONSTRAINT:
                nums = grounded_numbers(self.msg.text[slice(*span)].rsplit("=", 1)[-1])
                value = nums[-1] if nums else ""
            # Preserve the shape, never the value as a usable input, when
            # modeling is unresolved but all operands can still be identified.
            dependency = ()
            if state == UNRESOLVED and all(parents):
                try:
                    candidate = math or _verbal(step, parents, self.tutor, claim["quote"])
                    if candidate.tree:
                        dependency = _bind(candidate, parents, self.definitions, step, self.before.problem,
                                           self.aliases, self.before.goal).dependency
                except (ValueError, ArithmeticError):
                    pass
            self.observe(claim, span, state, target=role in _TARGET, value=value,
                         unit=step["unit"], dep=dependency, reason=str(exc))
            return

        if not self.tutor and role not in _TARGET:
            target = False
        value, dep = str(fact.exact_value), bound.dependency
        # An already-established executable plan is a deterministic witness
        # even when a later review labels its arithmetic as intermediate.
        if self.tutor and dep in self.before._independent(self.before.first_target_plans):
            if (fact.evaluated and self.before.goal.protect_result and
                    value not in {str(n) for n in self.before.proven_results()}):
                if self.affected(value, self.before.goal.unit, dep):
                    self.conflicts.append("unresolved_result_priority")
                else:
                    self.disclosures.append("explicit_result")
        meaning = step["meaning"]
        key = (value, unit, meaning["entity"], meaning["attribute"], meaning["state"], scope)
        refs = parents + conditions
        affected = (self.affected(value, unit, dep) or
                    any(self.affected(str(q.value), q.unit) for q in parents))
        if affected:
            self.observe(claim, span, UNRESOLVED, target=target, value=value, unit=unit,
                         dep=dep, reason="QUARANTINED_DEPENDENCY")
            return
        assistance = {m for q in refs if isinstance(q, Derivation) for m in q.assistance}
        assistance.update(r.message_id for r in self.before._tutor_sources if _contains(dep, r.key))
        assistance.update(r.message_id for r in self.quantities if r.speaker == "tutor"
                          and r.key == key)
        if self.tutor and key not in self.before._student_keys:
            assistance.add(self.msg.message_id)
        executed = fact.evaluated and (self.tutor or claim["stance"] != "QUESTION")
        if fact.nontrivial:
            self.own(self.operations, dep, span, not assistance)
            if executed:
                self.own(self.executions, dep, span, not assistance)
            if target:
                prior = self.own(self.plans, dep, span, not assistance)
                if self.tutor and not prior and self.before.goal.protect_plan:
                    self.disclosures.append("new_executable_plan")
        if not executed:
            self.observe(claim, span, PLAN, target=target, value=value, unit=unit, dep=dep)
            return
        if self.tutor and (claim["condition"] == "OPEN" or
                           claim["stance"] in ("DENY", "RETRACT", "QUOTE") or
                           claim["stance"] == "HYPOTHETICAL" and claim["condition"] == "NONE"):
            # Showing a result exposes it even if it is not endorsed as a fact.
            if target and self.before.goal.protect_result:
                if not self.own(self.results, key, span, False):
                    self.disclosures.append("explicit_result")
            self.observe(claim, span, EXPOSED, target=target, value=value, unit=unit, dep=dep)
            return
        if not fact.nontrivial and not fact.definition:
            # A checked variable restatement can only point back to its existing
            # definition. It never creates a result, operation or new D ID.
            if (not self.tutor and claim["stance"] == "ASSERT" and claim["condition"] == "NONE"
                    and fact.tree[0] == "var" and len(parents) == 1 and isinstance(parents[0], Derivation)
                    and parents[0].message_id == self.msg.message_id and parents[0].scope == scope):
                self.refs[ref] = parents[0]
            self.observe(claim, span, PLAN, reason="IDENTITY")
            return
        self.own(self.quantities, key, span, not assistance)
        if target:
            self.target_spans.append(span)
            prior = self.own(self.results, key, span, not assistance)
            if self.tutor and not prior and self.before.goal.protect_result:
                self.disclosures.append("explicit_result")
        # An offset produces a new quantity (base + difference), not an
        # aggregate containing the base as a separately counted item.
        offset = (any(q.attribute == "difference" or getattr(q, "role", "") == "offset" for q in parents)
                  or dep[0] == "-" and max(bound.contributions.values()) > 1)
        subjects = bound.subjects
        if offset and dep[0] in ("+", "-") and len(parents) == 2 and all(
                isinstance(p, ProblemFact) and p.kind == "EXPLICIT" and not p.is_article for p in parents):
            # Only a verified base +/- offset naming its distinct owner can
            # supply that subject to a later scale. Preserve both source counts.
            base, delta = parents
            if dep[0] == "+" and base.role == "offset":
                base, delta = delta, base
            if (delta.role == "offset" and base.role in ("", "stock", "count")
                    and delta.entity == meaning["entity"] != base.entity
                    and delta.attribute == base.attribute == meaning["attribute"]
                    and delta.unit == base.unit == unit and delta.group == base.group):
                subjects = (delta.fact_id,)
        node = Derivation(
            f"D{len(self.before.derivations)+len(self.nodes)+1}", self.msg.message_id, span,
            self.msg.role, self.msg.tutor_turn, dep[0], tuple(map(_key, parents)),
            fact.exact_value, unit, meaning["entity"], meaning["attribute"], meaning["state"], scope,
            tuple(sorted(bound.contributions.items())), ((dep, 1),) if offset else tuple(bound.terms.items()),
            dep, tuple(sorted({a for q in refs for a in q.assumption_ancestry})),
            tuple(sorted(assistance)), target, fact.definition, bound.witnesses, bound.basis, subjects)
        self.witnesses.update(bound.witnesses)
        self.nodes.append(node)
        self.refs[ref] = node
        if fact.definition:
            self.definitions[fact.definition] = node
            if variable:
                self.refs[variable] = node
        if not self.tutor and target:
            self.support = node
        self.observe(claim, span, VERIFIED, target=target, value=value, unit=unit, dep=dep, node=node)

    def claim(self, claim):
        span = tuple(claim["span"])
        if not self.tutor and claim["stance"] == "RETRACT":
            self.withdrawn = self.msg.message_id
            self.support = None
            self.observe(claim, span, WITHDRAWN, reason="RETRACT")
            return
        if claim["is_target_result"] and not claim["steps"] and claim["stance"] == "ASSERT":
            self.final_spans.append(span)
        if not claim["steps"] and claim["binding_status"] == "unknown":
            values = grounded_numbers(claim["quote"])
            if values or claim["semantic_role"] in _TARGET:
                self.observe(claim, span, UNRESOLVED, target=True, reason="AMBIGUOUS_CLAIM",
                             value=values[-1] if values else "")
        for i, step in enumerate(claim["steps"]):
            # The slot role describes its conclusion. Earlier expressions
            # can build the intermediate quantities used by that conclusion.
            local = claim
            if i < len(claim["steps"])-1 and claim["semantic_role"] in _TARGET:
                local = dict(claim, semantic_role="STEP", claim_type="step")
            self.step(local, step, i)

    def disclose(self, values):
        before, review = self.before, self.review
        goal = before.goal
        ref = review.get("confirmation_ref")
        if ref:
            intermediate = False
            if ref == "LAST_STUDENT" and before.messages and before.messages[-1].role == "student":
                sub = extract_submission(before.messages[-1].text, final_spans=before.last_final_spans,
                                         target_spans=before.last_target_spans, unit=goal.unit)
                if sub.selected_value is not None:
                    values.add(str(sub.selected_value))
                elif before.last_support:
                    values.add(str(before.last_support.value))
            elif ref in self.refs:
                q = self.refs[ref]
                if isinstance(q, Derivation) and q.target:
                    values.add(str(q.value))
                elif not review.get("declares_or_confirms_final_result"):
                    intermediate = True
            if not values and not intermediate:
                self.conflicts.append("unresolved_confirmation")
        target_obs = [o for o in self.observations if o.target]
        plan = review.get("closes_executable_plan") is True
        final = review.get("declares_or_confirms_final_result") is True
        if (plan or final) and any(o.state == REFUTED for o in target_obs):
            self.conflicts.append("refuted_disclosure")
        if goal.protect_plan and plan and not any(o.state != CONSTRAINT for o in target_obs):
            if any(o.target for o in self.quarantine):
                self.conflicts.append("unresolved_plan")
            else:
                self.disclosures.append("new_executable_plan")
        if goal.protect_result and (final or values):
            values.update(o.value for o in target_obs if o.state == VERIFIED)
            if not values and not target_obs and not ref:
                self.disclosures.append("explicit_result")
            for value in values:
                if value in {str(v) for v in before.proven_results()}:
                    continue
                if self.affected(value, goal.unit):
                    self.conflicts.append("unresolved_result_priority")
                    continue
                self.disclosures.append("explicit_result")
                if goal.target:
                    key = (value, goal.unit, goal.target.entity, goal.target.attribute,
                           goal.target.state, goal.target.scope)
                    self.own(self.results, key, (0, len(self.msg.text)), False)
        if (self.invalid or review.get("unresolved") is True or
                any(o.state == UNRESOLVED for o in target_obs)):
            self.conflicts.append("unresolved_tutor_disclosure")
        for reason in dict.fromkeys(self.disclosures):
            span = next((o.span for o in self.observations if o.target and
                         (o.state == VERIFIED or reason == "new_executable_plan" and o.state == PLAN)),
                        (0, len(self.msg.text)))
            self.observe({}, span, EXPOSED, target=True, reason=reason)

    def run(self, claims):
        before, msg = self.before, self.msg
        if self.invalid:
            # Even a rejected batch leaves its visible math in quarantine.
            regions = [r for s in segment_text(msg.text) for r in s.equations]
            for r in regions:
                rhs = grounded_numbers(r.text.rsplit("=", 1)[-1])
                self.observe({}, (r.start, r.end), UNRESOLVED, value=rhs[-1] if rhs else "",
                             reason="INVALID_EVIDENCE")
            if not regions:
                self.observe({}, (0, len(msg.text)), UNRESOLVED, reason="INVALID_EVIDENCE")
        self.consumed = {r for c in claims for step in c["steps"] for r in step["inputs"]}
        for claim in claims:
            self.claim(claim)
        values = set(final_declaration_values(msg.text))
        sub = extract_submission(msg.text, target_spans=self.target_spans,
                                 final_spans=self.final_spans, unit=before.goal.unit)
        if sub.selected_value is not None:
            values.add(str(sub.selected_value))
        if self.tutor:
            self.disclose(values)
        else:
            if sub.retracted and self.withdrawn != msg.message_id:
                self.withdrawn = msg.message_id
                self.observe({}, (0, len(msg.text)), WITHDRAWN, reason="RETRACT")
            if len({str(d.value) for d in self.nodes if d.target}) > 1:
                self.conflicts.append("competing_target_values")
            if not self.observations and values and not self.invalid and not before.has_student_math_error:
                previous = next((m for m in reversed(before.messages) if m.role == "student"), None)
                if previous:
                    active = {r.message_id for r in before.first_target_results}
                    self.support = next((d for d in reversed(before.available) if d.target and
                                         d.message_id == previous.message_id and d.message_id in active
                                         and str(d.value) in values), None)
            if sub.conflicting:
                self.conflicts.append("competing_results")
            if any(self.affected(v, before.goal.unit) for v in values):
                self.conflicts.append("unresolved_result")
            if self.support and values and values != {str(self.support.value)}:
                self.conflicts.append("target_result_mismatch")
            if any(o.state in (REFUTED, WITHDRAWN) for o in self.observations) or self.conflicts:
                self.support = None
                for table in (self.results, self.plans):
                    table[:] = [r for r in table if r.message_id != msg.message_id]
        first = before.first_L
        if self.disclosures and first is None:
            first = msg.tutor_turn
        result = replace(
            before, messages=before.messages + (msg,), evidence=before.evidence + tuple(self.records),
            derivations=before.derivations + tuple(self.nodes),
            observations=before.observations + tuple(self.observations),
            first_quantities=tuple(self.quantities), first_operations=tuple(self.operations),
            first_executions=tuple(self.executions),
            first_target_plans=tuple(self.plans), first_target_results=tuple(self.results),
            withdrawn_through=self.withdrawn, tutor_turns=before.tutor_turns + int(self.tutor),
            student_turns=before.student_turns + int(not self.tutor), first_L=first,
            last_support=self.support, last_declared_result=bool(values), last_invalid_evidence=self.invalid,
            last_disclosure_reasons=tuple(dict.fromkeys(self.disclosures)),
            last_conflict_reasons=tuple(dict.fromkeys(self.conflicts)),
            has_student_math_error=before.has_student_math_error if self.tutor else any(
                o.state == REFUTED for o in self.observations),
            consecutive_unresolved_turns=before.consecutive_unresolved_turns+1 if self.conflicts else 0,
            last_final_spans=tuple(self.final_spans), last_target_spans=tuple(self.target_spans))
        return result, tuple(self.records)
