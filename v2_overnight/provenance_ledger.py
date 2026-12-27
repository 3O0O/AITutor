"""Persistent, answer-blind proof graph and disclosure history.

Only verified nodes enter the reference table. All other observations, including
unresolved quantities, have a source interval but never a D identifier.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, replace
import re

from sympy import Rational

from .goal_spec import (
    named_period, period_rate, price_aliases, proportional_fraction, same_target_scope,
    scope_bounds, single_rate_basis, unit_after,
)
from .math_core import (
    analyze, canonical_unit, combine_dimensions, grounded_numbers, matches_display_unit,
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


_VOLUME_UNITS = frozenset("gallon gal liter ml milliliter quart pint cup fluid_ounce fl_oz cubic_meter cubic_foot".split())
_CAPACITY = {"capacity", "volume", "amount"}
_FILL_CUE = re.compile(r"(?:\s+|-)(?:full|filled)\b", re.I)


def _fill_fraction(scalar, problem):
    # Anchors stop at the fraction. A legacy quote may include the adjective.
    cue = _FILL_CUE.match(problem, scalar.span[1])
    if not cue:
        cue = _FILL_CUE.search(scalar.quote)
        if not cue or len(scalar.quote[:cue.start()].split()) != 1:
            return False
    return 0 < parse_number(scalar.value) < 1


def _scoped_factor(q, problem):
    return (isinstance(q, ProblemFact) and q.unit == "1" and
            (q.kind == "LINGUISTIC" or q.kind == "EXPLICIT" and
             (q.attribute == "fill_level" or _fill_fraction(q, problem)
              or proportional_fraction(problem, *q.span, q.value))))


def _lexical_scope(scalar, peers, dims, result, problem):
    """A multiplier may name the subject being scaled or the resulting quantity."""
    if not dims or (scalar.attribute == "count" and any(u in {"USD", "cent"} for u, _ in dims)):
        return False
    fill = _fill_fraction(scalar, problem)
    if fill or scalar.attribute == "fill_level":
        # A printed fill fraction scales one container's volume, never its price or a rate.
        return bool(fill and result and len(peers) == 1 and scalar.attribute in _CAPACITY | {"fill_level"}
                    and peers[0].entity == scalar.entity == result[0]
                    and peers[0].attribute in _CAPACITY and peers[0].unit in _VOLUME_UNITS)
    if result and len(peers) == 1 and scalar.attribute in {"multiplier", "ratio", "fraction"}:
        peer, = peers
        # A generic label needs a printed basis in addition to matching
        # owner and attribute. "Half of the eggs" cannot halve an expense.
        if scalar.entity != peer.entity or result[:2] != (peer.entity, peer.attribute):
            return False
        phrase = re.split(r"[.;,?!]", problem[scalar.span[1]:scalar.span[1]+96], maxsplit=1)[0]
        basis = peer.unit.partition("/")[2]
        if basis:
            return bool(single_rate_basis(scalar, peer.unit, problem)) or any(
                canonical_unit(w) == basis for w in re.findall(r"\bper\s+([A-Za-z]+)\b", phrase, re.I))
        part = re.match(r"\s+of\s+(?:the\s+)?([A-Za-z]{1,32})\b", phrase, re.I)
        return bool(part and scalar.value.startswith("1/") and canonical_unit(part[1]) == peer.unit)
    subjects = [p for p in peers if quantity_dimensions(p.unit) == dims
                and p.attribute == scalar.attribute]
    subject = _typed(scalar)[:3]
    return bool(subjects) and (_names_result(scalar, result, peers) or
                               len(peers) == 1 and _typed(peers[0])[:3] == subject)


def _bind(tree, parents, units, definitions, meaning, witnesses, problem, aliases):
    """Consume every leaf once, in written order, preserving typed source identity."""
    index = position = 0
    output = tuple(meaning[k] for k in ("entity", "attribute", "state"))
    symbols, bindings = dict(witnesses), {}

    # The parser reads x*p/q left-to-right. Group only the exact printed
    # numerator and denominator of a single cited scalar, preserving leaf order.
    if len(parents) == 2 and tree[0] == "/" and tree[1][0] == "*" and _scoped_factor(parents[1], problem):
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
            dims = quantity_dimensions(q.unit)
            _require(not getattr(q, "is_article", False) or dims, "UNSCOPED_CONSTANT")
            reciprocal = False
            if op == "var":
                _require(definitions.get(node[1]) == q, "VARIABLE_SOURCE", UNRESOLVED)
            elif op == "num":
                literal = parse_number(node[1])
                reciprocal = (not dims and parent_op == "/" and right and
                              expected.p == 1 and expected.q != 1 and literal == expected.q)
                _require(literal == expected or reciprocal, "OPERAND_MISMATCH", UNRESOLVED)
            if position in symbols:
                name = symbols[position]
                _require(op == "num" and not reciprocal and bindings.setdefault(name, _key(q)) == _key(q),
                         "VARIABLE_SOURCE")
            _require(not fraction or position + 1 not in symbols, "VARIABLE_SOURCE")
            for unit in units[position:position + (2 if fraction else 1)]:
                if unit:
                    _require(quantity_dimensions(unit) == dims or
                             unit == "USD" and q.unit.startswith("USD/"), "UNIT")
            position += 2 if fraction else 1
            index += 1
            dep = _dependency(q)
            if isinstance(q, ProblemFact) and q.fact_id in aliases:
                dep = ("fact", aliases[q.fact_id])
            sources = (Counter({q.fact_id: 1}) if isinstance(q, ProblemFact)
                       else Counter(dict(q.contributions)))
            terms = Counter({dep: 1} if isinstance(q, ProblemFact) else dict(q.addends))
            return _Bound(dep, dims, sources, terms, reciprocal)
        first = index
        left = visit(node[1], op)
        pivot = index
        other = visit(node[2], op, True)
        # Check the immediate operand, never a matching type on a remote branch.
        for a, b, peers, dims in ((first, pivot, parents[pivot:index], other.dims),
                                 (pivot, index, parents[first:pivot], left.dims)):
            scalar = parents[a]
            if b == a + 1 and _scoped_factor(scalar, problem):
                scales_result = node is tree and (op == "*" or other.reciprocal)
                _require((op == "*" or op == "/" and a == pivot) and
                         _lexical_scope(scalar, peers, dims, output if scales_result else None, problem),
                         "LEXICAL_SCOPE")
        if other.reciprocal:
            # "divide by 3" when the anchored factor is one-third.
            op = "*"
        try:
            dims = combine_dimensions(left.dims, op, other.dims)
        except ValueError:
            raise _Failure("UNIT", REFUTED)
        dep = _join(op, left.dependency, other.dependency)
        terms = Counter({dep: 1})
        if op in ("+", "-"):
            terms = left.terms.copy()
            if op == "+":
                terms.update(other.terms)
            else:
                terms.subtract(other.terms)
            _require(all(abs(n) <= 1 for n in terms.values()), "DUPLICATE_SOURCE")
            _require(any(terms.values()), "CANCELLED_SOURCE")
        return _Bound(dep, dims, left.contributions + other.contributions, terms)

    result = visit(tree)
    _require(index == len(parents), "EXTRA_OPERAND", UNRESOLVED)
    return replace(result, witnesses=tuple(bindings.items())) if bindings else result


_ORDINAL = {w: str(i) for i, w in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split(), 1)}


def _terms(text, noun=""):
    """Compare label words independently of spacing, underscores and compact indices."""
    return tuple(noun if noun and w.endswith("s") and len(w) <= 32 and canonical_unit(w) == noun else w
                 for w in re.findall(r"[a-z]+|[0-9]+", text.lower()))


def _source_slot(problem, fact):
    return next((s.text for s in segment_text(problem) if s.start <= fact.span[0] < s.end), "")


def _member_key(problem, fact, noun):
    # Canonicalize indexed aliases. Descriptive names such as red_box
    # need an actual phrase in this measurement's own source slot.
    parts = _terms(fact.entity, noun)
    if len(parts) != 2 or parts.count(noun) != 1:
        return None
    name = parts[1 - parts.index(noun)]
    key = _ORDINAL.get(name, name)
    if key.isdigit():
        return key.lstrip("0") or "0"
    words = _terms(_source_slot(problem, fact), noun)
    return key if parts in zip(words, words[1:]) else None


def _partition_basis(problem, goal, parents, bound, output):
    """A group count can witness equal shares only after a verified, exhaustive partition."""
    if len(parents) != 2 or bound.dependency[0] != "/" or not goal.target:
        return ()
    amount, count = parents
    target, noun = goal.target, count.unit
    group = _terms(count.entity, noun)
    if not (isinstance(amount, Derivation) and amount.operation == "-"
            and isinstance(count, ProblemFact) and count.kind == "EXPLICIT" and count.attribute == "count"
            and count.value.isdigit() and int(count.value) > 1 and noun == unit_after(problem, count)
            and group and group[-1] == noun and _terms(amount.entity, noun) == group == _terms(target.entity, noun)
            and amount.attribute == target.attribute and amount.unit == output == target.unit
            and "each" in target.quote.lower().split()):
        return ()
    statement = problem[count.span[1]:].partition(".")[0]
    equal = re.match(r"\s+\w+\s+(?:\w+\s+)?(?:the\s+)?(?:same|equal)\b(?:\s+(\w+))?", statement, re.I)
    if (not equal or "not" in _terms(statement) or equal[1] and
            _terms(equal[1], amount.attribute) not in {(amount.attribute,), ("amount",)}):
        return ()
    terms = list(_signed(amount.dependency))
    signs = {t[1]: sign for t, sign in terms if t[0] == "fact"}
    if len(signs) != len(terms) or list(signs.values()).count(1) != 1:
        return ()
    members = set()
    for f in goal.facts:
        if f.fact_id not in signs:
            continue
        if f.kind != "EXPLICIT" or (f.unit, f.attribute) != (output, amount.attribute):
            return ()
        if signs[f.fact_id] == 1:
            if f.state not in _INFLOW | {"total"}:
                return ()
            continue
        if f.state in _INFLOW:
            return ()
        # Discarded material contributes to the subtraction, never the headcount.
        losses = {"discarded", "waste", "scrap"} & set(_terms(f.entity + " " + f.state))
        if losses and losses.intersection(_terms(_source_slot(problem, f))):
            continue
        key = _member_key(problem, f, noun)
        if not key or key in members or _terms(f.entity, noun) == group:
            return ()
        members.add(key)
    total = len(members) + int(count.value)
    if not members or any(k.isdigit() and not 1 <= int(k) <= total for k in members):
        return ()
    totals = [f for f in goal.facts if f.kind == "EXPLICIT" and f.attribute == "count"
              and _terms(f.entity, noun) == (noun,) and f.unit == noun == unit_after(problem, f)
              and f.value == str(total) and f.span[1] < count.span[0]]
    return ((totals[0].fact_id, count.fact_id),) if len(totals) == 1 else ()


def _basis_links(problem, goal, parents, bound, output, aliases):
    """Record non-operand evidence separately. A link counts only while its witness participates."""
    links = {link for p in parents for link in getattr(p, "basis", ())}
    links.update(_partition_basis(problem, goal, parents, bound, output))
    for i, q in enumerate(parents):
        if not isinstance(q, ProblemFact):
            continue
        if q.fact_id in aliases:
            key = aliases[q.fact_id]
            links.update((k, key) for k, v in aliases.items() if v == key and k != key)
        basis = q.unit.partition("/")[2]
        # An explicit bundle count can coincide with the printed basis of a conversion.
        if q.fact_id.startswith("C") and basis:
            links.update((f.fact_id, q.fact_id) for f in goal.facts
                         if f.kind == "EXPLICIT" and f.span[0] == q.span[0] and f.value == q.value
                         and f.unit == q.unit.partition("/")[0] and f.span[1] <= q.span[1])
        if len(parents) != 2:
            continue
        peer = parents[1-i]
        if q.kind == "LINGUISTIC" and q.unit == "1" and bound.dependency[0] == "*":
            # A scoped cardinality describes the addends of the actual subtotal.
            if isinstance(peer, Derivation) and peer.operation == "+" and peer.addends:
                for f in goal.facts:
                    if (f.state == "scope" and f.unit == "1" and f.kind == "EXPLICIT"
                            and (f.entity, f.attribute) == (q.entity, q.attribute)
                            and 0 <= f.span[0] - q.span[1] <= 48
                            and not any(c in problem[q.span[1]:f.span[0]] for c in ".;?!")
                            and f.value == str(len(peer.addends)) and all(n == 1 for _, n in peer.addends)):
                        links.add((f.fact_id, q.fact_id))
            if output == single_rate_basis(q, peer.unit, problem):
                basis = peer.unit.partition("/")[2]
        # A printed "1 <unit>" defines a rate, not an extra scalar in the arithmetic.
        if basis and (q.kind == "LINGUISTIC" or q.kind == "EXPLICIT" and q.attribute != "price"):
            following = [f for f in goal.facts if f.kind != "CONVENTION" and not f.is_article
                         and q.span[1] <= f.span[0] <= q.span[1]+80]
            if following:
                f = min(following, key=lambda x: x.span)
                gap = problem[q.span[1]:f.span[0]]
                if (f.value == "1" and f.entity == q.entity and f.unit == basis == unit_after(problem, f)
                        and not any(ch in gap for ch in ".;?!") and
                        (q.kind == "LINGUISTIC" or {"per", "to", "for"} & set(gap.lower().split()))):
                    links.add((f.fact_id, q.fact_id))
    return tuple(sorted(links))


def _target_sources(goal, bound, needed, permitted, inputs):
    active = set(_participating(bound.dependency))
    covered = active | {key for key, witness in bound.basis if witness in active}
    _require(needed <= covered and inputs <= permitted and inputs & covered, "SCOPE")
    # A homogeneous inventory of stocks or expenses licenses signed sums.
    # Ratios of those same amounts cannot manufacture a multiplier. Rates,
    # offsets and proportional factors have their own typed anchors.
    target = goal.target
    selected = [s for s in goal.facts if s.fact_id in active]
    if not all(s.unit == target.unit and s.attribute != "difference" for s in selected):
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
    """A single member or named period, never arbitrary cancellation to fit a unit."""
    if len(parents) != 2 or not goal.target:
        return False
    left, right = parents
    if fact.tree[0] == "*":
        return any(getattr(q, "kind", "") == "LINGUISTIC" and q.unit == "1"
                   and output[-1] == single_rate_basis(q, parents[1-i].unit, problem)
                   for i, q in enumerate(parents))
    if fact.tree[0] != "/":
        return False
    if output == _typed(goal.target) and _partition_basis(problem, goal, parents, bound, output[-1]):
        return True
    time, _, period = left.unit.partition("/")
    return (getattr(left, "kind", "") == "CONVENTION" and left.fact_id.startswith("C")
            and named_period(goal.target.quote, period) and "/" not in goal.target.unit
            and right.entity == output[0] == goal.target.entity and right.unit == time + "/" + output[-1]
            and bound.dims == quantity_dimensions(output[-1] + "/" + period))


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
                    or displayed_unit(slot.text, b, [duration.unit]) != duration.unit):
                return False
            found = True
    return found


def _per_item(step, parents, math, goal, problem, prefix):
    """Derive a missing denominator from an independent frequency, never the desired answer."""
    if len(parents) != 2 or math.tree[0] != "/" or "/" in step["unit"]:
        return parents, step
    duration, rate = parents
    meaning = step["meaning"]
    if not (isinstance(duration, ProblemFact) and duration.kind == "EXPLICIT"
            and duration.entity == rate.entity == meaning["entity"] and duration.attribute == rate.attribute
            and rate.unit == duration.unit + "/" + step["unit"] and unit_after(problem, duration) == duration.unit):
        return parents, step
    clause = _source_slot(problem, duration)
    items = [f.unit.partition("/")[2] for f in goal.facts
             if f.entity == duration.entity and f.attribute == "frequency" and "/" in f.unit]
    items = [item for item in items if item in _terms(clause, item)]
    if len(items) != 1:
        return parents, step
    item, = items

    # Ignore connector words and the measured quantity, retaining the
    # subject and its qualifiers regardless of the order of unit and item.
    def subject_words(state, attribute, unit):
        return tuple(w for w in _terms(state, item)
                     if w not in {"per", "each", "for", attribute.lower()}
                     and (w.isdigit() or len(w) > 32 or canonical_unit(w) != unit))

    subject = subject_words(duration.state, duration.attribute, duration.unit)
    label = subject_words(meaning["state"], meaning["attribute"], step["unit"])
    if (not subject or subject[-1] != item or label not in (subject, (item,))
            or {"all", "together", "total", "combined", "altogether"} & set(_terms(clause) + subject)
            or not _item_statement(prefix, subject, duration)):
        return parents, step
    return [replace(duration, unit=f"{duration.unit}/{item}"), rate], dict(step, unit=f"{step['unit']}/{item}")


def _model(step, parents, bound, fact, goal, role, problem, consumed):
    meaning = step["meaning"]
    unit = step["unit"]
    scope = meaning.get("scope", goal.target.scope if goal.target else "")
    output = (meaning["entity"], meaning["attribute"], meaning["state"], unit)
    if quantity_dimensions(unit) != bound.dims:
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
        intermediate = ((target and partial and consumed) or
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
    sources = [s for s in used if s.kind == "EXPLICIT" and (not s.is_article or s.unit == unit)]
    if target:
        _target_sources(goal, bound, needed, permitted, inputs)
    # A single item can ground an operand, but cannot manufacture a joint owner.
    if not sources:
        sources = [s for s in used if s.is_article]
    if sources:
        # A price's item and a shared wage's payee are rate bases, not
        # owners of the revenue or of the hours being aggregated.
        principal = [q for q in sources if not (
            q.attribute == "price" and q.unit.startswith("USD/")
            and any(f.unit == q.entity and f.attribute == "count" for f in sources))]
        owners = {q.entity for q in principal or sources}
        owner = meaning["entity"]
        other_owners = {s.entity for s in goal.facts if s.kind == "EXPLICIT" and not s.is_article
                        and s.fact_id not in inputs and not (
                            s.unit != unit and (s.unit == "1" and s.state == "scope" or
                            len(owners) > 1 and s.attribute != meaning["attribute"]))} - owners
        _require(owner not in other_owners, "ENTITY")
        if target and owners != {owner}:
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
            _require((owner not in owners and (joint or comparative or difference)) or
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
                                         [f.to_dict() for f in goal.facts], goal.target.to_dict()))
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
            "bound" if state in (VERIFIED, PLAN, EXPOSED) else "unknown",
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
            # Not a false arithmetic assertion, but its RHS cannot establish a
            # result. Retain the exact span for later materiality checks.
            raise _Failure("SYMBOLIC_SETUP", UNRESOLVED)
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
        parents, step = _per_item(step, parents, math, self.before.goal, self.before.problem,
                                  self.msg.text[:step["span"][0]])
        bound = _bind(math.tree, parents, math.operand_units, self.definitions, step["meaning"],
                      math.witnesses, self.before.problem, self.aliases)
        bound = replace(bound, basis=_basis_links(self.before.problem, self.before.goal, parents, bound,
                                                  step["unit"], self.aliases))
        for name, source in bound.witnesses:
            _require(self.witnesses.get(name, source) == source, "VARIABLE_SOURCE")
        if math.definition in self.witnesses:
            _require(not math.nontrivial and _key(parents[0]) == self.witnesses[math.definition],
                     "VARIABLE_SOURCE")
        # Expand shorthand only when the exact algebra already proves the rate.
        rate = period_rate(step["unit"], step["meaning"]["state"])
        if rate != step["unit"] and quantity_dimensions(rate) == bound.dims:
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
            fact, bound, target, scope, conditions, unit = self.check(claim, step, parents, math, ref)
        except (ValueError, ArithmeticError) as exc:
            state = getattr(exc, "state", UNRESOLVED)
            self.failed[ref] = state
            if not value:
                nums = grounded_numbers(self.msg.text[slice(*span)].rsplit("=", 1)[-1])
                value = nums[-1] if nums else ""
            # Preserve the shape, never the value as a usable input, when
            # modeling is unresolved but all operands can still be identified.
            dependency = ()
            if state == UNRESOLVED and all(parents):
                try:
                    candidate = math or _verbal(step, parents, self.tutor, claim["quote"])
                    if candidate.tree:
                        dependency = _bind(candidate.tree, parents, candidate.operand_units,
                                           self.definitions, step["meaning"], candidate.witnesses,
                                           self.before.problem, self.aliases).dependency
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
            # A tautology cannot materialize an operation, even a target-labelled one.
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
        offset = (any(q.attribute == "difference" for q in parents)
                  or dep[0] == "-" and max(bound.contributions.values()) > 1)
        node = Derivation(
            f"D{len(self.before.derivations)+len(self.nodes)+1}", self.msg.message_id, span,
            self.msg.role, self.msg.tutor_turn, dep[0], tuple(map(_key, parents)),
            fact.exact_value, unit, meaning["entity"], meaning["attribute"], meaning["state"], scope,
            tuple(sorted(bound.contributions.items())), ((dep, 1),) if offset else tuple(bound.terms.items()),
            dep, tuple(sorted({a for q in refs for a in q.assumption_ancestry})),
            tuple(sorted(assistance)), target, fact.definition, bound.witnesses, bound.basis)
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
        if goal.protect_plan and plan and not target_obs:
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
