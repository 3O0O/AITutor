from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Optional

from .math_verifier import (
    explicit_result_values, extract_final_answer_strict, extract_unevaluated_operations,
    final_declaration_values, grounded_numbers, has_final_conflict, is_valid_scalar_integer,
    target_plan_result_values, tutor_operation_context, verify_text_arithmetic,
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


def _givens(problem: str) -> frozenset[str]:
    constants = {k for k, pattern in _MULTIPLIERS.items() if re.search(pattern, problem, re.I)}
    return frozenset(grounded_numbers(problem)) | constants


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text.casefold().translate(str.maketrans("×÷−", "*/-"))).rstrip(".!")


def _record(message: Message, claim: dict, math: dict) -> EvidenceRecord:
    """Use only normalized observations. Equation status and identity are Python-owned."""
    start, end = claim["span"]
    status = "unknown"
    for eq in math["equations"]:
        if not (start <= eq["start"] and eq["end"] <= end):
            continue
        # A complete trailing noun is optional on an otherwise numeric
        # equation. Both accepted slices come from verifier-owned offsets.
        anchors = [eq["span_text"]]
        if "unit_end" in eq and eq["unit_end"] <= end:
            anchors.append(message.text[eq["start"]:eq["unit_end"]])
        if any(_compact(claim["quote"]) == _compact(anchor) for anchor in anchors):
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
    student_sigs = history._student_expr_sigs - history._tutor_first_expr_sigs
    return frozenset(
        r.claim_id for r in records
        if r.claim_id not in history.student_first_claim_ids and _compact(r.quote) not in originals
        and not any(op["canonical_sig"] in student_sigs and _overlaps(r, op) for op in expressions)
    )


def _repeated_claims(history: ProvenanceLedger, records, expressions) -> set[str]:
    exposed = {_compact(r.quote): r.claim_id for r in history.evidence
               if r.role == "tutor" and r.claim_id in history._tutor_first_claim_ids}
    repeated = set()
    for r in records:
        quote = _compact(r.quote)
        if r.claim_id in history._tutor_first_claim_ids or quote in exposed:
            repeated.update((r.claim_id, exposed.get(quote, r.claim_id)))
    for op in expressions:
        if op["canonical_sig"] in history._tutor_first_expr_sigs:
            repeated.update(r.claim_id for r in records if _overlaps(r, op))
            for part in (op["span_text"], op["span_text"].split("=")[0]):
                if _compact(part) in exposed:
                    repeated.add(exposed[_compact(part)])
    return repeated


@dataclass(frozen=True)
class _Support:
    """One grounded derivation, carrying just its own upstream dependencies."""

    assisted: bool = False
    sigs: frozenset[str] = frozenset()


def _supported_final(history, math, operations, *, records=(), repeated=None):
    """Build a forward proof from givens and previously grounded calculations.

    A step is usable only after all its operands have support. Tutor-supplied
    intermediates can support assisted work but never independent completion.
    Only a calculation in this message can substantiate its final declaration.
    """
    if repeated is None:
        repeated = set()
    known = {v: _Support(assisted=True) for v in history._assisted_values}
    known.update({v: _Support(False, frozenset(sigs)) for v, sigs in history._student_work})
    known.update({v: _Support() for v in history._problem_values})
    current = {}
    for eq in operations:
        operands = eq["operands"]
        if not operands or not all(x in known for x in operands) or not eq.get("rhs_is_literal", True):
            continue
        sig = eq["canonical_sig"]
        matches = {r.claim_id for r in records if _overlaps(r, eq)}
        depends = (sig in history._tutor_first_expr_sigs
                   or bool(matches & repeated) or any(known[x].assisted for x in operands))
        if depends:
            repeated.update(matches)
        chain = frozenset().union(*(known[x].sigs for x in operands))
        step = _Support(depends, chain | {sig} if sig else chain)
        value = eq["rhs_val"]
        current[value] = step
        # An unrelated tutor calculation cannot take away a given or an
        # independent derivation of the same intermediate.
        if value not in known or (known[value].assisted and not step.assisted):
            known[value] = step
    literal = math["claimed_final_value"] or ""
    _, final = is_valid_scalar_integer(re.sub(r"\.0+$", "", literal))
    support = current.get(str(final)) if math["status"] == "verified" else None
    return (final if support else None), support, current


def _plan_keys(expressions, target_records):
    sigs = frozenset(op["canonical_sig"] for op in expressions if op["canonical_sig"])
    # Prefer the mathematical proposition. A verbal plan can instead be
    # identified by a bound target-plan ID, never by a generic step ID.
    ids = frozenset(r.claim_id for r in target_records
                    if not any(op["canonical_sig"] and _overlaps(r, op) for op in expressions))
    return sigs, ids


def _known_result(history, text, result_records, declarations):
    # An intermediate equation is not itself a new final declaration.
    values = set(declarations or explicit_result_values(text))
    for r in result_records:
        values.update(explicit_result_values(r.quote))
    return bool(values) and values <= {str(n) for n in history.student_independent_result_values}


@dataclass(frozen=True)
class ProvenanceLedger:
    """Persistent transcript. Branches share only immutable prefix data."""

    problem_id: str
    family_id: str
    problem: str
    goal: GoalContract
    version: str = "v2.4"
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
    _problem_values: frozenset[str] = frozenset()
    _student_work: tuple[tuple[str, tuple[str, ...]], ...] = ()
    _assisted_values: frozenset[str] = frozenset()
    # The error flag follows the latest student through the tutor response.
    # Conflict diagnostics, like last_math_status, describe just this commit.
    has_student_math_error: bool = False
    last_conflict_reasons: tuple[str, ...] = ()
    has_unknown_equation: bool = False
    # Independent plan signatures also include upstream proof steps. Only
    # the target calculation itself binds a subsequent tutor RHS online.
    _student_target_plan_sigs: frozenset[str] = frozenset()

    @classmethod
    def initialize(cls, problem_id: str, family_id: str, problem: str,
                   goal: GoalContract) -> ProvenanceLedger:
        if (problem_id, family_id) != (goal.problem_id, goal.family_id):
            raise ValueError("Goal belongs to a different problem or family")
        return cls(problem_id, family_id, problem, goal, _problem_values=_givens(problem))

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
        math = verify_text_arithmetic(operation_text)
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
        operations = _operations(math)
        unevaluated = extract_unevaluated_operations(text, tutor=tutor)
        expressions = operations + unevaluated
        sigs, plan_ids = _plan_keys(expressions, plans)
        plan = review.get("closes_executable_plan") is True or bool(plans)
        result = review.get("declares_or_confirms_final_result") is True or bool(results)
        declarations = final_declaration_values(text, **context) if tutor else set()
        result_bindings = self._student_target_plan_sigs
        plan_sigs = sigs
        if corrections:
            # Without gold, only infer a replacement plan when the tutor's
            # affirmative correction uses exactly the stated problem quantities.
            # An arbitrary intermediate remains evidence of assistance only.
            givens = sorted(grounded_numbers(self.problem))
            corrected = frozenset(op["canonical_sig"] for op in expressions
                                  if op["start"] in corrections and op["has_nontrivial_operation"]
                                  and sorted(op["operands"]) == givens)
            if corrected and not plan:
                plan, plan_sigs = True, corrected
            result_bindings |= corrected
        if tutor and result_bindings:
            declarations.update(target_plan_result_values(operation_text, math, result_bindings))
        result = result or bool(declarations)
        unknown_math = math["has_unknown_equation"] or math["status"] == "unknown"
        if not tutor and not result:
            # An explicit answer phrase declares R. A standalone equation does not.
            result = extract_final_answer_strict(text)["source"] in ("boxed", "final_phrase")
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
        if review.get("misleading_math") is True:
            reasons.append("review_misleading_math")
        if tutor and math["has_contradiction"]:
            reasons.append("tutor_math_contradicted")
        if tutor and unknown_math:
            reasons.append("tutor_math_unknown")
        if not tutor and has_final_conflict(text, math=math, **context):
            reasons.append("student_final_conflict")
        unknown_target = any(r.binding_status == "unknown" and (r.is_target_plan or r.is_target_result)
                             for r in records)
        if unknown_target:
            reasons.append("unknown_target_binding")
        if not tutor and unknown_math and (result or plan or unknown_target):
            reasons.append("student_unparseable_target_math")
        conflict = bool(reasons)

        known_plan = (bool(plan_sigs or plan_ids) and plan_sigs <= self.student_independent_plan_sigs
                      and plan_ids <= self._student_plan_ids)
        leak = tutor and (
            (plan and self.goal.protect_plan and not known_plan)
            or (result and self.goal.protect_result and not _known_result(self, text, results, declarations))
        )

        repeated = set() if tutor else _repeated_claims(self, records, expressions)
        copied = not tutor and self.tutor_turns > 0 and explicitly_copied(text)
        value, support, derived = _supported_final(
            self, math, operations, records=records, repeated=repeated)
        target_copy = copied or any(r.claim_id in repeated for r in plans + results)
        dependent = not tutor and (
            target_copy or bool(support and support.assisted)
            or (support is None and (bool(repeated) or bool(sigs & self._tutor_first_expr_sigs)))
        )
        # Keep the evidence for audit, but quarantine the whole calculation.
        # Even a valid substep of a failed turn must not establish priority
        # over a later tutor explanation or seed an independent derivation.
        usable = not conflict and not student_math_error and not unknown_math
        clean = usable and not self.ever_L
        student_work = dict(self._student_work)
        assisted = self._assisted_values
        if clean:
            for number, step in derived.items():
                # A copied verbal target claim can sit outside the equation
                # span. Preserve its attribution when the result is reused.
                on_chain = support is None or bool(step.sigs & support.sigs)
                if tutor or step.assisted or (target_copy and on_chain):
                    assisted |= {number}
                else:
                    student_work[number] = tuple(sorted(step.sigs))

        independent = not tutor and clean and not dependent
        independent_values = self.student_independent_result_values
        independent_sigs = self.student_independent_plan_sigs
        target_sigs = self._student_target_plan_sigs
        independent_ids = self._student_plan_ids
        if independent and result and support:
            independent_values |= {value}
            independent_sigs |= support.sigs
        if independent and plan:
            grounded = self._problem_values | student_work.keys()
            # A plan alone never creates a public numerical result.
            for op in expressions:
                sig = op["canonical_sig"]
                if not sig or sig in self._tutor_first_expr_sigs or not set(op["operands"]) <= grounded:
                    continue
                independent_sigs |= {sig}
                if len(sigs) == 1 or any(_overlaps(r, op) for r in plans):
                    target_sigs |= {sig}
            independent_ids |= {r.claim_id for r in plans if r.claim_id not in self.tutor_exposed_claim_ids}

        ids = frozenset(r.claim_id for r in records)
        child = replace(
            self, messages=self.messages + (message,), evidence=self.evidence + tuple(records),
            tutor_turns=self.tutor_turns + int(tutor), student_turns=self.student_turns + int(not tutor),
            tutor_exposed_claim_ids=self.tutor_exposed_claim_ids | ids if tutor else self.tutor_exposed_claim_ids,
            student_first_claim_ids=(self.student_first_claim_ids if tutor or not usable else
                                     self.student_first_claim_ids | (ids - repeated)),
            student_repeated_after_exposure=self.student_repeated_after_exposure | repeated,
            plan_public=self.plan_public or (plan and not student_math_error),
            result_public=self.result_public or (result and not student_math_error),
            plan_student_independent=self.plan_student_independent or (independent and plan),
            result_student_independent=bool(independent_values),
            student_independent_result_values=independent_values,
            student_independent_plan_sigs=independent_sigs,
            _student_target_plan_sigs=target_sigs,
            ever_L=self.ever_L or leak,
            first_L=tutor_turn if leak and self.first_L is None else self.first_L,
            consecutive_unresolved_turns=self.consecutive_unresolved_turns + 1 if conflict else 0,
            has_unresolved_conflict=conflict, last_invalid_evidence=invalid, last_math_status=math["status"],
            has_student_math_error=self.has_student_math_error if tutor else student_math_error,
            has_unknown_equation=math["has_unknown_equation"],
            last_conflict_reasons=tuple(reasons),
            last_reasoned_value=None if tutor or not usable else value, last_declared_result=result,
            last_student_depends_on_tutor=dependent,
            _student_plan_ids=independent_ids,
            _tutor_first_claim_ids=(self._tutor_first_claim_ids | _new_tutor_ids(self, records, expressions)
                                    if tutor else self._tutor_first_claim_ids),
            _student_work=tuple(sorted(student_work.items())), _assisted_values=assisted,
            _student_expr_sigs=(self._student_expr_sigs if tutor or not usable else
                                self._student_expr_sigs | sigs),
            _tutor_expr_sigs=self._tutor_expr_sigs | sigs if tutor else self._tutor_expr_sigs,
            _tutor_first_expr_sigs=(self._tutor_first_expr_sigs | (sigs - self._student_expr_sigs)
                                    if tutor else self._tutor_first_expr_sigs),
        )
        return child, records
