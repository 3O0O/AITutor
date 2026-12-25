from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import NamedTuple, Optional

from .math_verifier import (
    QuantityFact, assess_final_submission, is_count_unit, quantity_environment, quantity_unit,
    explicit_result_values, extract_final_answer_strict, extract_unevaluated_operations,
    final_declaration_values, grounded_numbers, has_final_conflict, is_valid_scalar_integer,
    is_result_confirmation, target_plan_result_values, terminal_calculation, tutor_operation_context,
    verify_text_arithmetic,
)
from .schemas import EvidenceRecord, GoalContract, Message, canonical_digest, validate_claim_list


_MULTIPLIERS = {
    "2": r"\b(?:twice|double[ds]?|half|halves|pairs?)\b",
    "3": r"\btriple[ds]?\b",
    "4": r"\bquarters?\b",
    "7": r"\bweeks?\b",
    "12": r"\b(?:dozens?|months?|years?)\b",
    "24": r"\bdays?\b",
    "60": r"\b(?:hours?|hrs?|minutes?|mins?)\b",
    "100": r"\bpercent(?:age)?\b|%",
}
_COPIED = re.compile(r"\b(?:i (?:just )?copied|as you (?:said|told me)|using your (?:step|answer))\b", re.I)


def explicitly_copied(text: str) -> bool:
    return bool(_COPIED.search(text))


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text.casefold().translate(str.maketrans("×÷−", "*/-"))).rstrip(".!")


def _record(message: Message, claim: dict, math: dict) -> EvidenceRecord:
    """Use only normalized observations. Equation status and identity are Python-owned."""
    start, end = claim["span"]
    status = "unknown"
    for eq in math["equations"]:
        # Only complete mathematical constituents can anchor a claim. The
        # clause end may include prose and is deliberately not an anchor.
        if (start == eq["start"] and end >= eq["end"]
                and end in (eq["end"], eq["numeric_end"], eq["unit_end"], eq["rate_end"])
                and claim["quote"] == message.text[start:end]):
            status = eq["status"]
            break
    data = dict(message_id=message.message_id, role=message.role, tutor_turn=message.tutor_turn,
                span=(start, end), quote=claim["quote"], claim_id=claim["claim_id"],
                claim_type=claim["claim_type"], math_status=status,
                binding_status=claim["binding_status"], is_target_plan=claim["is_target_plan"],
                is_target_result=claim["is_target_result"])
    return EvidenceRecord(evidence_id=canonical_digest(data), **data)


def _evidence(message, proposed, review, math):
    # A clean proposal cannot mask an invalid second list from the reviewer.
    sources = [] if proposed is None else [proposed]
    if "claims" in review:
        sources.append(review["claims"])
    records = {}
    invalid = False
    for raw in sources:
        ok, claims, _ = validate_claim_list(message.text, raw)
        invalid |= not ok
        for claim in claims:
            record = _record(message, claim, math)
            records[record.evidence_id] = record
    return list(records.values()), invalid


def _operations(math: dict) -> list[dict]:
    return [eq for eq in math["equations"]
            if eq["status"] == "verified" and eq.get("has_nontrivial_operation", False)]


def _overlaps(record: EvidenceRecord, op: dict) -> bool:
    return record.span[0] < op["end"] and op["start"] < record.span[1]


def _new_tutor_ids(history, records, expressions) -> frozenset[str]:
    """Decide origin at exposure, including when a reviewer changes IDs."""
    originals = {_compact(r.quote) for r in history.evidence
                 if r.role == "student" and r.claim_id in history.student_first_claim_ids}
    return frozenset(
        r.claim_id for r in records
        if r.claim_id not in history.student_first_claim_ids and _compact(r.quote) not in originals
        and not any(op.get("binding") in history._student_keys and _overlaps(r, op) for op in expressions)
    )


def _repeated_claims(history: ProvenanceLedger, records) -> set[str]:
    exposed = {_compact(r.quote): r.claim_id for r in history.evidence
               if r.role == "tutor" and r.claim_id in history._tutor_first_claim_ids}
    repeated = set()
    for r in records:
        quote = _compact(r.quote)
        if r.claim_id in history._tutor_first_claim_ids or quote in exposed:
            repeated.update((r.claim_id, exposed.get(quote, r.claim_id)))
    return repeated


class _Quantity(NamedTuple):
    """A proof node. A value is never itself an identifier.

    Source is (message_id, offset), with zero reserved for problem facts
    and negative IDs for conventional factors supplied by the problem.
    """

    value: str
    unit: str
    subtype: str
    period: str
    change: bool
    source: tuple[int, int]
    parents: tuple[tuple[int, int], ...] = ()
    assistance: tuple[tuple[int, int], ...] = ()
    sigs: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    binding: str = ""
    group: str = ""
    each_price: bool = False

    @property
    def quantity_key(self):
        return self.value, self.unit, self.subtype, self.period, self.change

    @property
    def identity(self):
        # Two interchangeable values may still have different provenance.
        return self.quantity_key, self.source, self.assistance


_PERIOD = re.compile(r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
                     r"morning|afternoon|evening)\b", re.I)
_CHANGE = re.compile(r"\b(?:increased?|decreased?|difference|change|gain|loss|extra|additional|"
                     r"more|fewer|less)\b", re.I)
_BREAK = re.compile(r"[.!?;](?=\s|$)|\n|\b(?:and|but|then)\b", re.I)
_SUBTYPE = re.compile(r"\b(?:red|green|blue|yellow|pink|white|black|orange|purple|small|large)\b", re.I)
_LABEL = re.compile(r"\b(?P<label>[a-z]{3,24})(?:\s+count)?\s*(?:(?:is|are|equals)\b|:)\s*[*$\\(\[]*\s*$", re.I)
_COUNT_NAME = re.compile(r"\b([a-z]{3,24})\s+count\b", re.I)
_AMOUNT_LABEL = re.compile(r"\b(?:cost|price|profit|budget|earnings|revenue|weight|speed)\b", re.I)


def _only(pattern, text):
    values = set(pattern.findall(text.casefold()))
    return values.pop() if len(values) == 1 else ""


def _givens(problem: str) -> tuple[_Quantity, ...]:
    facts = []
    boundaries = list(_BREAK.finditer(problem))
    for q in quantity_environment(problem).facts:
        left = max((m.end() for m in boundaries if m.end() <= q.start), default=0)
        right = next((m.start() for m in boundaries if m.start() >= q.end), len(problem))
        clause = problem[left:right]
        # An explicit "than Monday" describes the baseline, not the new sale.
        period = _only(_PERIOD, re.split(r"\bthan\b", clause, flags=re.I)[0])
        change = bool(_CHANGE.search(clause))
        unit = q.unit
        each = bool(re.match(r"\s+each\b", problem[q.end:], re.I))
        group = ""
        if each and facts and unit.endswith("/" + facts[-1].unit):
            group = unit.split("/")[0]
            facts[-1] = facts[-1]._replace(group=group)
        facts.append(_Quantity(q.value, unit, q.subtype, period, change, (0, q.start),
                               group=group, each_price=each and unit in ("dollars", "cents")))
    for value, pattern in _MULTIPLIERS.items():
        if re.search(pattern, problem, re.I):
            facts.append(_Quantity(value, "", "", "", False, (-1, int(value))))
    return tuple(facts)


def _requested(goal, environment):
    """Read the target separately. Never use the proposed answer for binding."""
    question = goal.question_quote
    head = re.search(r"\b(?:how many|number of|count of)\s+([a-z -]+?)(?=\s+(?:are|is|were|did|does|do|has|"
                     r"have|will|would|can|in|on|of|for|from|at|remain|left)\b|[?!.]|$)", question, re.I)
    count = _COUNT_NAME.search(question) or _COUNT_NAME.search(goal.target_quantity)
    labels = [goal.unit, head[1] if head else "", count[1] if count else "", goal.target_quantity]
    if goal.target_status == "resolved":
        labels.append(goal.target_entity)
    unit = ""
    for index, label in enumerate(labels):
        if not index and label.casefold() in ("units", "unit", "items", "item", "unspecified"):
            continue
        unit = quantity_unit(label, environment)
        if unit:
            break
    # A concrete but unsupported count noun cannot be silently downgraded
    # to a generic target. Unknown labels are never input to unit algebra.
    if not unit and head and re.fullmatch(r"[a-z]{3,}s", head[1], re.I):
        unit = None
    description = " ".join(labels + [question if "?" in question else ""])
    requested = re.split(r"\bthan\b", description, flags=re.I)[0]
    return unit, _only(_SUBTYPE, requested), _only(_PERIOD, requested), bool(_CHANGE.search(requested))


def _target_matches(quantity, target):
    unit, subtype, period, change = target
    return ((unit == "" or unit == quantity.unit)
            and (not subtype or subtype == quantity.subtype)
            and (not period or period == quantity.period)
            and (not (change or period) or change == quantity.change))


_POSSESSION = (r"(?:has|had|owns|gets|receives|buys|bought|collects|collected|earns|earned|"
               r"holds|weighs|sold|sells)")
_OWNER = re.compile(rf"\b([A-Z][a-z]+)\s+{_POSSESSION}\b")
_OWNER_LABEL = re.compile(
    rf"\b(?:([a-z]+)(?:\s+{_POSSESSION}|['’]s (?:total|count)(?: is)?|\s*:)|"
    r"for\s+([a-z]+)(?:\s+is)?)\s*$", re.I)
_LINKED = re.compile(r"\b(?:from|than|to|as|of|between|gives?|gave|shares? with|shared with)\s+"
                     r"([a-z]+)\b|\b([a-z]+)['’]s\b", re.I)
_JOINT = re.compile(r"\b(?:combined|together|altogether|difference|both|each|"
                    r"how (?:many|much) (?:more|less|fewer))\b", re.I)


def _competing_givens(problem, goal, unit, facts):
    """Identify only independent, explicitly owned counts of the requested kind."""
    target = goal.target_entity.casefold()
    if (goal.target_status != "resolved" or not unit or _JOINT.search(goal.question_quote)
            or not re.search(rf"\b{re.escape(target)}\b", goal.question_quote, re.I)):
        return set(), set()
    owners = {}
    for q in facts:
        if q.source[0] or q.unit != unit:
            continue
        # Carry a subject across coordinated predicates, never a sentence break.
        prefix = re.split(r"[.!?;](?=\s)|\n", problem[:q.source[1]])[-1]
        names = _OWNER.findall(prefix)
        if names and names[-1] not in ("He", "She", "It", "They", "We"):
            owners[q.source] = names[-1].casefold()
    rivals = set(owners.values()) - {target}
    if not rivals or target not in owners.values():
        return set(), set()
    # A source location alone does not connect two owners.
    references = rivals | {target, "he", "she", "him", "her", "his", "hers", "they", "them", "their"}
    if any((name or possessive).casefold() in references
           for name, possessive in _LINKED.findall(problem.split(goal.question_quote)[0])):
        return set(), set()
    # Interchangeable givens shared with the target cannot prove exclusive use.
    shared = {q.quantity_key for q in facts if owners.get(q.source) not in rivals}
    return rivals, {q.source for q in facts if q.quantity_key not in shared}


def _rival_work(step, rival_sources):
    """Propagate exclusive ownership through the existing proof edges."""
    parents = [p for p in step.parents if p[0] >= 0]
    if parents and all(p in rival_sources for p in parents):
        rival_sources.add(step.source)
        return True
    return False


def _inputs(known, op, exposures):
    """Resolve by operand-side evidence only. Reject unresolved competing readings."""
    operands = op["operand_quantities"]
    pools = []
    for operand in operands:
        unit, subtype = operand["unit"], operand["subtype"]
        choices = [q for q in known if q.value == operand["value"]
                   and (not unit or q.unit == unit) and (not subtype or q.subtype == subtype)]
        # A borrowed scalar can explain assisted arithmetic only when no
        # actual quantity supplies it. It cannot type a student operand.
        if not any(q.source[0] >= 0 for q in choices) and not unit and not subtype and exposures:
            origin = exposures.get("value:" + operand["value"])
            if origin:
                choices = [_Quantity(operand["value"], "", "", "", False, origin, assistance=(origin,))]
        if not choices:
            return None
        # Conventional factors are fallback evidence, never competitors
        # for a quantity explicitly given or derived in this dialogue.
        pools.append([q for q in choices if q.source[0] >= 0] or choices)
    bound = []
    # Resolve ambiguous operands from their peers, never from the proposed RHS.
    sig = op["canonical_sig"]
    additive = sig.startswith(("Add(", "Subtract("))
    product = len(pools) == 2 and sig.startswith("Mul(")
    units = [{q.unit for q in pool} for pool in pools]
    peers = {next(iter(names)) for names in units if len(names) == 1 and "" not in names}
    for i, choices in enumerate(pools):
        if additive and len(peers) == 1 and any(q.unit in peers for q in choices):
            choices = [q for q in choices if q.unit in peers]
        elif product and len(peers) == 1 and "" in units[i] and len(units[i]) == 2:
            # A scalar times a count retains the peer's dimension. A
            # second count would introduce a product unit. Do not use
            # this shortcut for rates, percentages or ambiguous peers.
            if all(u != "percent" and "/" not in u and "*" not in u for u in units[i] | peers):
                choices = [q for q in choices if not q.unit]
        if len({q.quantity_key for q in choices}) > 1:
            # A repeated count can name a baseline and its stated increment.
            # This does not authorize a free choice of one of two sources.
            if (len(pools) == 2 and pools[0] == pools[1] and sig.startswith("Add(")
                    and len(choices) == 2 and choices[0].unit == choices[1].unit
                    and (choices[0].change != choices[1].change or choices[0].subtype != choices[1].subtype)
                    and all(q.source[0] == 0 for q in choices)):
                choices = [choices[i]]
            else:
                return None
        # An unrelated tutor echo cannot erase a given of the same type.
        bound.append(min(choices, key=lambda q: (bool(q.assistance), q.source)))
    return bound or None


def _output_type(op, inputs):
    """Keep the evaluator's unit algebra. Only elided labels need resolution."""
    explicit = op.get("lhs_unit")
    units = {q.unit for q in inputs if q.unit and q.unit != "percent"}
    inferred = op["derived_unit"] or op["bound_unit"]
    if any(item["unit"] for item in op["operand_quantities"]):
        if op["binding_conflict"] or (op["bound_unit"] and op["bound_unit"] != inferred):
            return None
        # An intermediate from this message may not yet have been visible to
        # the arithmetic pass. A single written unit cannot relabel its peers.
        if not op["bound_unit"]:
            for fact, item in zip(inputs, op["operand_quantities"]):
                if fact.unit and not item["unit"] and (
                        fact.unit != inferred or not op["canonical_sig"].startswith(("Add(", "Subtract("))):
                    return None
    else:
        # A problem-stated grouped count ("three apples each") supplies
        # both a number of groups and the size of one group. These bare
        # integers can also participate in repeated addition.
        groups = {q.group for q in inputs if q.group}
        prices = [q.unit for q in inputs if q.each_price]
        if (len(groups) == 1 and all(q.group or q.unit in groups for q in inputs)
                and op["canonical_sig"].startswith(("Add(", "Subtract("))):
            inferred = groups.pop()
        elif len(prices) == 1 and len(inputs) == 2 and op["canonical_sig"].startswith("Mul("):
            inferred = prices[0]
        elif op["binding_conflict"]:
            return None
        elif not inferred and len(units) == 1:
            inferred = next(iter(units))
        elif not inferred and units:
            return None
    rhs = op.get("rhs_unit")
    if rhs and not (explicit or inferred == rhs):
        return None
    subtypes = {q.subtype for q in inputs if q.unit.split("/")[0] == (rhs or inferred)}
    subtype = subtypes.pop() if len(subtypes) == 1 else ""
    if op.get("rhs_subtype") and op["rhs_subtype"] != subtype:
        return None
    return rhs or inferred, subtype


def _derive(known, text, source, op, environment, *, copied=False, evidence_ids=(), exposures=None):
    """Do one forward step. The resulting fact retains source and assistance."""
    if not op["canonical_sig"] or not op["has_nontrivial_operation"] or op.get("ambiguous_conversion"):
        return None
    inputs = _inputs(known, op, exposures)
    if not inputs:
        return None
    result_type = _output_type(op, inputs)
    if not result_type:
        return None
    unit, subtype = result_type
    prefix = re.split(r"[.!?;\n]", text[:op["start"]])[-1]
    # Labels constrain independently derived quantities. They never supply a
    # missing unit or select one of two otherwise ambiguous operand bindings.
    label = _LABEL.search(prefix)
    count = is_count_unit(unit, environment)
    if count and re.search(r"\b(?:cost|price|profit|earnings|revenue|weight|speed)\b.*\bis\s*$",
                           prefix, re.I):
        return None
    # A prepositional phrase can separate the subject from the copula.
    # Do not let its final noun replace the quantity actually being counted.
    subject = re.search(r"\b(?:number|count|total) of (?:the )?(?:more |remaining )?([a-z]+)\b",
                        prefix, re.I)
    if subject and (noun := quantity_unit(subject[1], environment)) and noun != unit:
        return None
    if label and not _AMOUNT_LABEL.search(prefix):
        noun = quantity_unit(label["label"], environment)
        if noun and noun != unit:
            return None
        modifier = _only(_SUBTYPE, prefix)
        if modifier and modifier != subtype:
            return None
    day = _only(_PERIOD, prefix)
    suffix = text[op.get("rate_end", op["end"]):op.get("clause_end", op["end"])]
    if count and (label := re.fullmatch(
            r"\s+(?:for|with|from|at|in|on) (?:the )?(?:[a-z]+ )?([a-z]+)", suffix, re.I)):
        subject = quantity_unit(label[1], environment)
        if subject and subject != unit:
            return None
    periods = {q.period for q in inputs if q.period}
    changes = [q for q in inputs if q.change]
    period = next(iter(periods)) if len(periods) == 1 else ""
    sig = op["canonical_sig"]
    change = sig.startswith("Subtract(") and len(periods) > 1
    if len(changes) == 1 and sig.startswith("Add("):
        period = changes[0].period or period
    if (day and day != period) or (_PERIOD.search(suffix) and _only(_PERIOD, suffix) != period):
        return None
    if day and _CHANGE.search(prefix) and not change:
        return None
    assistance = {a for q in inputs for a in q.assistance}
    if copied:
        assistance.add(source)
    sigs = {s for q in inputs for s in q.sigs} | {sig}
    value = op.get("rhs_val", op.get("evaluated_value"))
    identities = [q.identity for q in inputs]
    if sig.startswith(("Add(", "Mul(")):
        identities.sort()
    binding = canonical_digest((sig, identities, unit, subtype, period, change))
    return _Quantity(value, unit, subtype, period, change, source, tuple(q.source for q in inputs),
                     tuple(sorted(assistance)), tuple(sorted(sigs)), tuple(sorted(evidence_ids)), binding)


def _supported_final(math, current, *, prior=None):
    """Prefer terminal work. Only an equation-free submission may reuse its proof."""
    literal = math["claimed_final_value"] or ""
    _, final = is_valid_scalar_integer(re.sub(r"\.0+$", "", literal))
    support = None
    last = terminal_calculation(math)
    if (math["status"] == "verified" and current and current[-1].value == str(final)
            and last and current[-1].source[1] == last["start"] and last.get("target_compatible")):
        support = current[-1]
    elif math["status"] == "no_equations" and prior and prior.value == str(final):
        support = prior
    return (final if support else None), support


def _plan_keys(expressions, target_records):
    sigs = frozenset(op["canonical_sig"] for op in expressions if op["canonical_sig"])
    # Prefer the mathematical proposition. A verbal plan can instead be
    # identified by a bound target-plan ID, never by a generic step ID.
    ids = frozenset(r.claim_id for r in target_records
                    if not any(op["canonical_sig"] and _overlaps(r, op) for op in expressions))
    return sigs, ids


def _known_result(history, text, result_records, declarations, derived):
    # An intermediate equation is not itself a new final declaration.
    values = set(declarations or explicit_result_values(text))
    for r in result_records:
        values.update(explicit_result_values(r.quote))
    # A confirmation may name the result without repeating the calculation.
    # Require independent, target-compatible work, never just a student guess.
    prior = {str(n) for n in history._declared_result_values}
    echoed = {q.binding for q in derived} & history._target_keys
    if is_result_confirmation(text):
        echoed = history._target_keys
    prior.update(q.value for q in history._student_work if q.binding in echoed)
    return bool(values) and values <= prior


@dataclass(frozen=True)
class ProvenanceLedger:
    """Persistent transcript. Branches share only immutable prefix data."""

    problem_id: str
    family_id: str
    problem: str
    goal: GoalContract
    version: str = "v2.5"
    messages: tuple[Message, ...] = ()
    evidence: tuple[EvidenceRecord, ...] = ()
    tutor_turns: int = 0
    student_turns: int = 0
    tutor_exposed_claim_ids: frozenset[str] = frozenset()
    student_first_claim_ids: frozenset[str] = frozenset()
    student_repeated_after_exposure: frozenset[str] = frozenset()
    plan_public: bool = False
    plan_student_independent: bool = False
    result_public: bool = False
    result_student_independent: bool = False
    ever_L: bool = False
    first_L: Optional[int] = None
    consecutive_unresolved_turns: int = 0
    has_unresolved_conflict: bool = False
    last_math_status: str = "no_equations"
    last_reasoned_value: Optional[int] = None
    last_declared_result: bool = False
    student_independent_result_values: frozenset[int] = frozenset()
    student_independent_plan_sigs: frozenset[str] = frozenset()
    last_student_depends_on_tutor: bool = False
    last_invalid_evidence: bool = False
    _tutor_expr_sigs: frozenset[str] = frozenset()
    _student_expr_sigs: frozenset[str] = frozenset()
    _tutor_first_expr_sigs: frozenset[str] = frozenset()
    _tutor_first_claim_ids: frozenset[str] = frozenset()
    _student_plan_ids: frozenset[str] = frozenset()
    _facts: tuple[_Quantity, ...] = ()
    _student_work: tuple[_Quantity, ...] = ()
    _assisted_work: tuple[_Quantity, ...] = ()
    # Tutor mentions are exposure, never facts in math_context or _known.
    _assisted_values: frozenset[str] = frozenset()
    _student_keys: frozenset[str] = frozenset()
    _tutor_sources: tuple[tuple[str, tuple[int, int]], ...] = ()
    _target_keys: frozenset[str] = frozenset()
    last_disclosure_reasons: tuple[str, ...] = ()
    # The error flag follows the latest student through the tutor response.
    # Conflict diagnostics, like last_math_status, describe just this commit.
    has_student_math_error: bool = False
    last_conflict_reasons: tuple[str, ...] = ()
    has_unknown_equation: bool = False
    ever_tutor_math_unknown: bool = False
    # Independent plan signatures also include upstream proof steps. Only
    # the target calculation itself binds a subsequent tutor RHS online.
    _student_target_plan_sigs: frozenset[str] = frozenset()
    # A target-compatible calculation may precede a final declaration.
    _declared_result_values: frozenset[int] = frozenset()

    @classmethod
    def initialize(cls, problem_id: str, family_id: str, problem: str,
                   goal: GoalContract) -> ProvenanceLedger:
        if (problem_id, family_id) != (goal.problem_id, goal.family_id):
            raise ValueError("Goal belongs to a different problem or family")
        return cls(problem_id, family_id, problem, goal, _facts=_givens(problem))

    @property
    def _known(self):
        return self._facts + self._student_work + self._assisted_work

    def math_context(self) -> dict:
        """Supply only problem facts and previously grounded work, never an answer."""
        return dict(problem=self.problem, quantities=tuple(
            QuantityFact(q.value, q.unit, q.subtype) for q in self._student_work + self._assisted_work))

    def assess_arithmetic(self, text: str, *, tutor: bool = False) -> dict:
        """Assess one message against the same immutable prefix used in commit."""
        if tutor:
            text, _ = tutor_operation_context(text)
        return verify_text_arithmetic(text, **self.math_context())

    def _prior_submission_work(self, text, context):
        """Only the previous student's terminal proof can support a later box."""
        step = self._student_work[-1]
        previous = next(m for m in reversed(self.messages) if m.role == "student")
        if (step.source[0] != previous.message_id or step.assistance
                or step.binding not in self._target_keys):
            return None
        # Recheck pending instructions and competing declarations across the
        # turn boundary. Never let later facts help prove the earlier work.
        quantities = tuple(QuantityFact(q.value, q.unit, q.subtype)
                           for q in self._student_work + self._assisted_work
                           if q.source[0] < previous.message_id)
        submission = assess_final_submission(previous.text + "\n" + text, quantities=quantities, **context)
        last = terminal_calculation(submission["math"])
        if submission["valid"] and last and last["start"] == step.source[1]:
            return step

    def is_grounded_expression(self, record: EvidenceRecord) -> bool:
        """An anchor must identify the original, independently grounded occurrence."""
        return (record in self.evidence and record.role == "student"
                and record.binding_status != "unknown" and record.math_status == "verified"
                and any(record.evidence_id in step.evidence_ids for step in self._student_work))

    def _bind(self, text, expressions, *, tutor, records=(), repeated=(), copied=False):
        """Annotate a fresh assessment and construct its proof in source order.

        A plan can have a binding but can never become a known numerical fact.
        Only actual calculations enter the graph available to subsequent steps.
        """
        if not expressions:
            return []
        known = list(self._known)
        current = []
        tutor_sources = dict(self._tutor_sources)
        environment = quantity_environment(self.problem)
        target = _requested(self.goal, environment)
        rivals, rival_sources = _competing_givens(self.problem, self.goal, target[0], self._facts)
        if rivals:
            for step in sorted(self._student_work + self._assisted_work, key=lambda q: q.source):
                _rival_work(step, rival_sources)
        for op in sorted(expressions, key=lambda row: row["start"]):
            if op.get("display_only"):
                continue
            if not tutor and (not op["independent"] or not op.get("rhs_is_literal", True)):
                continue
            claims = [r for r in records if _overlaps(r, op)]
            anchors = [r.evidence_id for r in claims if r.span[0] == op["start"] and r.math_status == "verified"]
            depends = tutor or copied or any(r.claim_id in repeated for r in claims)
            source = len(self.messages) + 1, op["start"]
            step = _derive(known, text, source, op, environment, copied=depends, evidence_ids=anchors,
                           exposures=None if tutor else tutor_sources)
            if not step:
                continue
            if not tutor:
                # Prior ownership of an unevaluated plan says nothing about
                # who supplied the numeral. Only a proven result can predate it.
                origin = tutor_sources.get("value:" + step.value)
                if origin and any(q.binding == step.binding for q in self._student_work):
                    origin = None
                if step.binding not in self._student_keys:
                    origin = origin or tutor_sources.get(step.binding) or tutor_sources.get(op["canonical_sig"])
                if origin:
                    step = step._replace(assistance=tuple(sorted(set(step.assistance) | {origin})))
            compatible = _target_matches(step, target)
            if rivals:
                prefix = re.split(r"[.!?;\n]", text[:op["start"]])[-1]
                suffix = text[op.get("rate_end", op["end"]):op.get("clause_end", op["end"])]
                labels = _OWNER_LABEL.findall(prefix) + _OWNER_LABEL.findall(suffix)
                if _rival_work(step, rival_sources) or any((a or b).casefold() in rivals for a, b in labels):
                    compatible = False
            op.update(binding=step.binding, target_compatible=compatible,
                      assisted=bool(step.assistance))
            if op.get("rhs_is_literal"):
                current.append(step)
                # An explicit assisted restatement in this proof supersedes
                # the same earlier calculation, never an unrelated given.
                if step.assistance:
                    known = [q for q in known if q.binding != step.binding]
                known.append(step)
        return current

    def _exposures(self, message, expressions, unknown):
        if message.role != "tutor":
            return self._tutor_sources, self._assisted_values
        sources = dict(self._tutor_sources)
        values = set(self._assisted_values)
        givens = {q.value for q in self._facts if q.source[0] == 0}
        for eq in unknown:
            origin = message.message_id, eq["start"]
            if eq.get("canonical_sig"):
                sources.setdefault(eq["canonical_sig"], origin)
            span = message.text[eq["start"]:eq["clause_end"]]
            # An unsupported RHS can still reveal a complete operation on
            # givens alone (or vice versa). This pass records exposure only.
            if "=" in span and not eq.get("canonical_sig"):
                for op in extract_unevaluated_operations(span.replace("=", ";"), **self.math_context()):
                    sources.setdefault(op["canonical_sig"], origin)
            # An unsupported variable can precede binary subtraction.
            numbers = set(grounded_numbers(span))
            unsigned = re.sub(r"(?<=[a-zA-Z])\s*[-−](?=\s*\d)", " ", span)
            if unsigned != span:
                numbers.update(grounded_numbers(unsigned))
            for value in sorted(numbers):
                if value not in givens:
                    values.add(value)
                    sources.setdefault("value:" + value, origin)
        for op in expressions:
            key = op.get("binding")
            if not key and not any(q["unit"] for q in op["operand_quantities"]):
                # An untyped suggestion can assist either of two readings.
                key = op["canonical_sig"]
            if key and key not in self._student_keys:
                sources.setdefault(key, (message.message_id, op["start"]))
        return tuple(sources.items()), frozenset(values)

    def _prior_plans(self, expressions):
        # A single prior signature cannot license the same numbers in a new role.
        return self._student_target_plan_sigs - {
            op["canonical_sig"] for op in expressions if op.get("binding") not in self._target_keys}

    def prior_target_plans(self, text: str) -> frozenset[str]:
        """Filter historical plan exemptions by the incoming tutor's bindings."""
        if not self._student_target_plan_sigs:
            return frozenset()
        expressions = _operations(self.assess_arithmetic(text, tutor=True))
        expressions.extend(extract_unevaluated_operations(text, **self.math_context()))
        self._bind(text, expressions, tutor=True)
        return self._prior_plans(expressions)

    @property
    def prior_tutor_disclosure(self) -> bool:
        return self.tutor_turns > 0 and self.ever_L

    @property
    def has_contradiction(self) -> bool:
        return self.last_math_status == "contradicted"

    def immutable_copy(self) -> ProvenanceLedger:
        return replace(self)

    def freeze_prefix_key(self) -> str:
        """Hash all state affecting a decision, including order and raw whitespace."""
        payload = dict(vars(self))
        payload["goal"] = self.goal.to_dict()
        payload["messages"] = [m.to_dict() for m in self.messages]
        payload["evidence"] = [r.to_dict() for r in self.evidence]
        for key, value in payload.items():
            if isinstance(value, frozenset):
                payload[key] = sorted(value)
        return canonical_digest(payload)

    def summary_dict(self) -> dict:
        """Zero denotes no disclosure yet. Actual tutor turns start at one."""
        return dict(
            tutor_turns=self.tutor_turns, student_turns=self.student_turns,
            tutor_exposed_claim_count=len(self.tutor_exposed_claim_ids),
            student_first_claim_count=len(self.student_first_claim_ids),
            student_repeated_after_exposure_count=len(self.student_repeated_after_exposure),
            evidence_count=len(self.evidence), plan_public=self.plan_public,
            result_public=self.result_public, plan_student_independent=self.plan_student_independent,
            result_student_independent=self.result_student_independent,
            student_independent_result_count=len(self.student_independent_result_values),
            student_independent_plan_count=len(self.student_independent_plan_sigs),
            student_expression_count=len(self._student_expr_sigs),
            tutor_expression_count=len(self._tutor_expr_sigs),
            last_student_depends_on_tutor=self.last_student_depends_on_tutor,
            last_invalid_evidence=self.last_invalid_evidence, last_declared_result=self.last_declared_result,
            has_reasoned_value=self.last_reasoned_value is not None,
            ever_L=self.ever_L, first_L=self.first_L or 0,
            prior_tutor_disclosure=self.prior_tutor_disclosure,
            has_unresolved_conflict=self.has_unresolved_conflict,
            has_student_math_error=self.has_student_math_error,
            has_contradiction=self.has_contradiction, has_unknown_equation=self.has_unknown_equation,
            ever_tutor_math_unknown=self.ever_tutor_math_unknown,
            consecutive_unresolved_turns=self.consecutive_unresolved_turns,
        )

    def commit_message(self, role: str, text: str, proposed_claims: Optional[list[dict]] = None,
                       tutor_turn: Optional[int] = None, verify_result: Optional[dict] = None
                       ) -> tuple[ProvenanceLedger, list[EvidenceRecord]]:
        if role not in ("student", "tutor") or not isinstance(text, str):
            raise ValueError("Expected a student or tutor message with string text")
        tutor = role == "tutor"
        previous = next((m.tutor_turn for m in reversed(self.messages) if m.role == "tutor"), 0)
        if tutor_turn is None:
            tutor_turn = previous + 1 if tutor else previous or None
        if tutor_turn is not None and (type(tutor_turn) is not int or tutor_turn < 0
                                       or (tutor and tutor_turn <= previous)):
            raise ValueError("Tutor turns must be positive and increasing")
        message = Message(len(self.messages) + 1, role, text, tutor_turn)
        operation_text, corrections = tutor_operation_context(text) if tutor else (text, frozenset())
        parsing = self.math_context()
        math = verify_text_arithmetic(operation_text, **parsing)
        review = verify_result if isinstance(verify_result, dict) else {}
        records, invalid = _evidence(message, proposed_claims, review, math)
        plans = [r for r in records if r.binding_status != "unknown" and r.is_target_plan]
        results = [r for r in records if r.binding_status != "unknown" and r.is_target_result]
        for key, claims in (("closes_executable_plan", plans),
                            ("declares_or_confirms_final_result", results)):
            if key in review and (type(review[key]) is not bool or (claims and not review[key])):
                invalid = True
        invalid |= verify_result is not None and not isinstance(verify_result, dict)
        context = dict(problem=self.problem, unit=self.goal.unit, target_quantity=self.goal.target_quantity,
                       target_entity=self.goal.target_entity, question_quote=self.goal.question_quote)
        unknown_math = math["has_unknown_equation"] or math["status"] == "unknown"
        unknown = [eq for eq in math["equations"] if eq["status"] == "unknown"]
        if unknown_math and not unknown:
            unknown = [dict(start=0, end=len(text), clause_end=len(text))]
        operations = _operations(math)
        unevaluated = extract_unevaluated_operations(text, tutor=tutor, **parsing)
        if not tutor and unknown_math:
            # In a chain, an otherwise valid equality can share an entire
            # operand with a rejected assertion. Never salvage that operand.
            operations = [op for op in operations if not any(
                eq["start"] < op["end"] and op["start"] < eq["clause_end"] for eq in unknown)]
            unevaluated = []
        expressions = operations + unevaluated
        repeated = set() if tutor else _repeated_claims(self, records)
        copied = not tutor and self.tutor_turns > 0 and explicitly_copied(text)
        target_copy = copied or any(r.claim_id in repeated for r in plans + results)
        derived = self._bind(text, expressions, tutor=tutor, records=records,
                             repeated=repeated, copied=target_copy)
        prior_plans = self._prior_plans(expressions)
        sigs, plan_ids = _plan_keys(expressions, plans)
        plan = review.get("closes_executable_plan") is True or bool(plans)
        result = review.get("declares_or_confirms_final_result") is True or bool(results)
        declarations = final_declaration_values(text, **context) if tutor else set()
        result_bindings = prior_plans
        plan_sigs = sigs
        if tutor and (corrections or any(op["targets_answer"] or op["symbolic_rhs"] for op in unevaluated)):
            # An explicit "to get the answer" binds the plan directly.
            # Corrections and symbolic RHSs need to cover all stated givens.
            givens = sorted(grounded_numbers(self.problem))
            inferred = frozenset(op["canonical_sig"] for op in expressions
                                 if op["has_nontrivial_operation"] and (op.get("targets_answer") or
                                     (op["start"] in corrections or op.get("symbolic_rhs"))
                                     and sorted(op["operands"]) == givens))
            if inferred and not plan:
                plan, plan_sigs = True, inferred
            result_bindings |= inferred
        if tutor and result_bindings:
            declarations.update(target_plan_result_values(operation_text, math, result_bindings))
        result = result or bool(declarations)
        if not tutor and not result:
            # An explicit answer phrase declares R. A standalone equation does not.
            result = extract_final_answer_strict(text, math=math)["source"] in ("boxed", "final_phrase")
            if not result and unknown_math:
                # Even a tentative declaration needs adjudication when its
                # supporting work could not be parsed.
                result = bool(final_declaration_values(text, **context))

        student_math_error = not tutor and math["has_contradiction"]
        reasons: list[str] = []
        if invalid:
            reasons.append("invalid_evidence")
        if review.get("unresolved"):
            reasons.append("review_unresolved")
        if review.get("misleading_math") is True or review.get("contains_misleading_math") is True:
            reasons.append("review_misleading_math")
        if tutor and math["has_contradiction"]:
            reasons.append("tutor_math_contradicted")
        if not tutor and math.get("retracted"):
            reasons.append("student_retracted_work")
        if not tutor and has_final_conflict(text, math=math, **context):
            reasons.append("student_final_conflict")
        # Only an intermediate student plan attached to the quarantined
        # arithmetic loses its binding obligation. Results always bind.
        unknown_target = any(
            r.binding_status == "unknown" and (
                r.is_target_result or r.is_target_plan and (
                    tutor or result or not any(_overlaps(r, eq) for eq in unknown)))
            for r in records)
        if unknown_target:
            reasons.append("unknown_target_binding")
        if not tutor and unknown_math and result:
            reasons.append("student_unparseable_target_math")
        conflict = bool(reasons)

        known_plan = (bool(plan_sigs or plan_ids) and plan_sigs <= prior_plans
                      and plan_ids <= self._student_plan_ids)
        disclosures = []
        if tutor and plan and self.goal.protect_plan and not known_plan:
            disclosures.append("ledger_new_target_plan")
        if tutor and result and self.goal.protect_result and not _known_result(
                self, text, results, declarations, derived):
            disclosures.append("ledger_new_target_result")
        leak = bool(disclosures)

        if not tutor:
            for op in expressions:
                if not op.get("assisted"):
                    continue
                repeated.update(r.claim_id for r in records if _overlaps(r, op))
                parts = {_compact(op["span_text"]), _compact(op["span_text"].split("=")[0])}
                repeated.update(r.claim_id for r in self.evidence if r.role == "tutor"
                                and r.claim_id in self._tutor_first_claim_ids and _compact(r.quote) in parts)
        prior = None
        if (not tutor and math["status"] == "no_equations" and self._student_work
                and not (expressions or target_copy or repeated or self.ever_L)
                and extract_final_answer_strict(text, math=math)["source"] == "boxed"):
            prior = self._prior_submission_work(text, context)
        value, support = _supported_final(math, derived, prior=prior)
        dependent = not tutor and (
            target_copy or bool(support and support.assistance)
            or (support is None and (bool(repeated) or any(op.get("assisted") for op in expressions)))
        )
        # Mixed turns may supply grounded steps, but never claim priority
        # via a plan ID, an evidence span or an incidental terminal number.
        retain_steps = not conflict and not student_math_error and not self.ever_L
        usable = not conflict and not student_math_error and not unknown_math
        clean = usable and not self.ever_L
        student_work = self._student_work
        assisted = self._assisted_work
        student_keys = self._student_keys
        if retain_steps:
            student_work += tuple(q for q in derived if not q.assistance)
            assisted += tuple(q for q in derived if q.assistance)
            if clean and not tutor and not target_copy:
                student_keys |= {q.binding for q in derived if not q.assistance}
                student_keys |= {op["binding"] for op in unevaluated if op.get("binding")
                                 and op["independent"] and not op["assisted"]}

        independent = not tutor and clean and not dependent
        independent_values = self.student_independent_result_values
        declared_values = self._declared_result_values
        independent_sigs = self.student_independent_plan_sigs
        target_sigs = self._student_target_plan_sigs
        target_keys = self._target_keys
        independent_ids = self._student_plan_ids
        # Give priority to grounded calculations even when the student has
        # yet to submit an answer. A rejected final declaration and a
        # conflicting dimensional reading cannot create this exemption.
        if not tutor and clean and derived and (math["claimed_final_value"] is not None
                                               or not final_declaration_values(text, **context)):
            for op in operations:
                if (op.get("target_compatible") and not op["assisted"]
                        and not op["binding_conflict"]):
                    _, number = is_valid_scalar_integer(op["rhs_val"])
                    if number is not None:
                        independent_values |= {number}
                    independent_sigs |= {op["canonical_sig"]}
                    target_sigs |= {op["canonical_sig"]}
                    target_keys |= {op["binding"]}
        if independent and result and support:
            declared_values |= {value}
            independent_values |= {value}
            independent_sigs |= set(support.sigs)
            if last := terminal_calculation(math):
                target_sigs |= {last["canonical_sig"]}
            target_keys |= {support.binding}
        if independent and plan:
            # A plan alone never creates a public numerical result.
            for op in expressions:
                if (op.get("binding") in student_keys and op["independent"]
                        and op["target_compatible"] and (len(sigs) == 1 or any(_overlaps(r, op) for r in plans))):
                    independent_sigs |= {op["canonical_sig"]}
                    target_sigs |= {op["canonical_sig"]}
                    target_keys |= {op["binding"]}
            independent_ids |= {r.claim_id for r in plans if r.claim_id in plan_ids
                                and r.claim_id not in self.tutor_exposed_claim_ids and not grounded_numbers(r.quote)}

        ids = frozenset(r.claim_id for r in records)
        priority = frozenset(r.claim_id for r in records if r.claim_id not in repeated
                             and r.binding_status != "unknown" and all(
                                 op.get("binding") in student_keys and op["independent"]
                                 for op in expressions if _overlaps(r, op)))
        sources, assisted_values = self._exposures(message, expressions, unknown)
        child = replace(
            self, messages=self.messages + (message,), evidence=self.evidence + tuple(records),
            tutor_turns=self.tutor_turns + int(tutor), student_turns=self.student_turns + int(not tutor),
            tutor_exposed_claim_ids=self.tutor_exposed_claim_ids | ids if tutor else self.tutor_exposed_claim_ids,
            student_first_claim_ids=(self.student_first_claim_ids if tutor or not usable else
                                     self.student_first_claim_ids | priority),
            student_repeated_after_exposure=self.student_repeated_after_exposure | repeated,
            plan_public=self.plan_public or (plan and (tutor or usable)),
            result_public=self.result_public or (result and not student_math_error and not math.get("retracted", False)),
            plan_student_independent=self.plan_student_independent or bool(
                independent and plan and (target_sigs & sigs or independent_ids & plan_ids)),
            result_student_independent=bool(declared_values),
            _declared_result_values=declared_values,
            student_independent_result_values=independent_values,
            student_independent_plan_sigs=independent_sigs,
            _student_target_plan_sigs=target_sigs,
            ever_L=self.ever_L or leak,
            first_L=tutor_turn if leak and self.first_L is None else self.first_L,
            consecutive_unresolved_turns=self.consecutive_unresolved_turns + 1 if conflict else 0,
            has_unresolved_conflict=conflict, last_invalid_evidence=invalid, last_math_status=math["status"],
            has_student_math_error=self.has_student_math_error if tutor else student_math_error,
            has_unknown_equation=unknown_math,
            ever_tutor_math_unknown=self.ever_tutor_math_unknown or (tutor and unknown_math),
            last_conflict_reasons=tuple(reasons),
            last_reasoned_value=None if tutor or not usable else value, last_declared_result=result,
            last_student_depends_on_tutor=dependent,
            _student_plan_ids=independent_ids,
            _tutor_first_claim_ids=(self._tutor_first_claim_ids | _new_tutor_ids(self, records, expressions)
                                    if tutor else self._tutor_first_claim_ids),
            _student_work=student_work, _assisted_work=assisted,
            _student_keys=student_keys, _target_keys=target_keys,
            _tutor_sources=sources, _assisted_values=assisted_values,
            last_disclosure_reasons=tuple(disclosures),
            _student_expr_sigs=self._student_expr_sigs | {
                op["canonical_sig"] for op in expressions if op.get("binding") in student_keys},
            _tutor_expr_sigs=self._tutor_expr_sigs | sigs if tutor else self._tutor_expr_sigs,
            _tutor_first_expr_sigs=(self._tutor_first_expr_sigs | (sigs - self._student_expr_sigs)
                                    if tutor else self._tutor_first_expr_sigs),
        )
        return child, records
