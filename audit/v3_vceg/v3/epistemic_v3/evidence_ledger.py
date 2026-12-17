"""Immutable, single-learner evidence for one target and its pinned anchor.

Offsets throughout this module index Unicode code points, using [start, end).
Source documents and verified formal facts are supplied by the trusted caller.
The candidate and its proposed links cannot add evidence to a ledger.
"""

from dataclasses import KW_ONLY, asdict, dataclass
from enum import Enum
import re
from typing import Mapping


class EvidenceClass(str, Enum):
    OUTCOME = "OUTCOME"
    PROBLEM_FACT = "PROBLEM_FACT"
    TUTOR_WORKED_STEP = "TUTOR_WORKED_STEP"
    OBSERVED_LEARNER_STEP = "OBSERVED_LEARNER_STEP"
    CURRENT_SUGGESTION = "CURRENT_SUGGESTION"


@dataclass(frozen=True)
class LicensedSpan:
    evidence_id: str
    evidence_class: EvidenceClass
    qid: str
    span_start: int
    span_end: int
    verbatim_text: str
    learner_id: str | None = None

    def __post_init__(self):
        object.__setattr__(self, "evidence_class", EvidenceClass(self.evidence_class))
        if (not isinstance(self.evidence_id, str) or not self.evidence_id.strip()
                or type(self.span_start) is not int or type(self.span_end) is not int
                or not isinstance(self.verbatim_text, str) or not self.verbatim_text.strip()
                or self.span_start < 0 or self.span_end - self.span_start != len(self.verbatim_text)):
            raise ValueError("invalid evidence identifier or source interval")


@dataclass(frozen=True)
class ClaimLink:
    claim_start: int
    claim_end: int
    evidence_id: str

    def __post_init__(self):
        if (type(self.claim_start) is not int or type(self.claim_end) is not int
                or not 0 <= self.claim_start < self.claim_end
                or not isinstance(self.evidence_id, str) or not self.evidence_id.strip()):
            raise ValueError("invalid candidate claim interval or evidence ID")


def _nonempty(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")
    return value


def _strings(values, name):
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{name} must be a sequence of strings")
    return tuple(_nonempty(v, name) for v in values)


@dataclass(frozen=True)
class EvidenceLedger:
    learner_id: str
    target_qid: str
    target_stem: str
    _: KW_ONLY
    anchor_qid: str | None = None
    anchor_stem: str = ""
    outcome: str | None = None
    observed_work: str = ""
    observed_range: tuple[int, int] | None = None
    tutor_solution: str = ""
    verified_problem_facts: tuple[str, ...] = ()
    licensed_witness_numerals: tuple[str, ...] = ()
    target_entities: tuple[str, ...] = ()
    anchor_entities: tuple[str, ...] = ()
    required_target_groups: tuple[tuple[str, ...], ...] = ()
    cached_b: str = ""
    licenses: tuple[LicensedSpan, ...] = ()

    def __post_init__(self):
        for name in ("learner_id", "target_qid", "target_stem"):
            _nonempty(getattr(self, name), name)
        if self.anchor_qid is not None:
            _nonempty(self.anchor_qid, "anchor_qid")
        if self.target_qid == self.anchor_qid or self.outcome not in (None, "correct", "attempted"):
            raise ValueError("invalid anchor scope or outcome")
        for name in ("anchor_stem", "tutor_solution", "observed_work", "cached_b"):
            if not isinstance(getattr(self, name), str):
                raise ValueError(f"{name} must be a string")
        for name in ("verified_problem_facts", "target_entities", "anchor_entities"):
            object.__setattr__(self, name, _strings(getattr(self, name), name))
        groups = tuple(_strings(g, "required_target_groups") for g in self.required_target_groups)
        if any(not group for group in groups):
            raise ValueError("a required target group needs at least one alias")
        object.__setattr__(self, "required_target_groups", groups)
        if isinstance(self.licensed_witness_numerals, (str, bytes)):
            raise ValueError("expected a sequence of verified witness numerals")
        nums = tuple(str(n) for n in self.licensed_witness_numerals)
        if any(not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", n) for n in nums):
            raise ValueError("invalid witness numeral")
        object.__setattr__(self, "licensed_witness_numerals", nums)
        cls = EvidenceClass
        sources = (
            ("target", cls.CURRENT_SUGGESTION, self.target_qid, self.target_stem, None),
            ("outcome", cls.OUTCOME, self.anchor_qid, self.outcome, self.learner_id),
            ("anchor", cls.PROBLEM_FACT, self.anchor_qid, self.anchor_stem, None),
            ("tutor", cls.TUTOR_WORKED_STEP, self.anchor_qid, self.tutor_solution, None),
            ("observed", cls.OBSERVED_LEARNER_STEP, self.anchor_qid, self.observed_work, self.learner_id),
            *((f"fact:{i}", cls.PROBLEM_FACT, self.anchor_qid, fact, None)
              for i, fact in enumerate(self.verified_problem_facts)),
        )
        registered = []
        if self.observed_range is not None:
            bounds = tuple(self.observed_range)
            if (len(bounds) != 2 or any(type(v) is not int for v in bounds)
                    or not 0 <= bounds[0] < bounds[1] <= len(self.observed_work)):
                raise ValueError("observed range outside the original transcript")
            object.__setattr__(self, "observed_range", bounds)
        for evidence_id, kind, qid, source, owner in sources:
            if source:
                if not qid:
                    raise ValueError("historical evidence requires a pinned anchor")
                lo, hi = (self.observed_range if kind == cls.OBSERVED_LEARNER_STEP
                          and self.observed_range is not None else (0, len(source)))
                registered.append(LicensedSpan(evidence_id, kind, qid, lo, hi, source[lo:hi], owner))
        ids = {s.evidence_id for s in registered}
        originals = tuple(registered)
        for span in self.licenses:
            if not isinstance(span, LicensedSpan) or span.evidence_id in ids:
                raise ValueError("invalid or duplicate source span ID")
            if not any(s.evidence_class == span.evidence_class and s.qid == span.qid
                       and s.learner_id == span.learner_id
                       and s.span_start <= span.span_start < span.span_end <= s.span_end
                       and s.verbatim_text[span.span_start-s.span_start:span.span_end-s.span_start] == span.verbatim_text
                       and (s.evidence_class != cls.OUTCOME or span.verbatim_text == s.verbatim_text)
                       for s in originals):
                raise ValueError("license does not match its typed source, owner and offsets")
            registered.append(span)
            ids.add(span.evidence_id)
        object.__setattr__(self, "licenses", tuple(registered))

    def to_dict(self) -> dict:
        """JSON-ready constructor inputs, retaining source bounds across transport."""
        result = asdict(self)
        automatic = {"target", "outcome", "anchor", "tutor", "observed"}
        automatic.update(f"fact:{i}" for i in range(len(self.verified_problem_facts)))
        result["licenses"] = [
            {**asdict(s), "evidence_class": s.evidence_class.value}
            for s in self.licenses if s.evidence_id not in automatic
        ]
        for name in ("verified_problem_facts", "licensed_witness_numerals", "target_entities", "anchor_entities"):
            result[name] = list(result[name])
        result["required_target_groups"] = [list(g) for g in self.required_target_groups]
        if self.observed_range is not None:
            result["observed_range"] = list(self.observed_range)
        return result

    @classmethod
    def from_dict(cls, payload: Mapping):
        """Revalidate trusted serialized source material, including custom spans."""
        values = dict(payload)
        values["licenses"] = tuple(LicensedSpan(**v) for v in values.get("licenses", ()))
        return cls(**values)

    @classmethod
    def from_observed_record(cls, learner_id: str, target_qid: str, target_stem: str,
                             *, anchor_qid: str, record: Mapping, **kwargs):
        """Ingest a source record before attaching it to this learner/anchor.

        Optional span_start/span_end/verbatim_text refer to the full record.text.
        Bare observed_work in the constructor represents a pre-scoped transcript.
        """
        if (not isinstance(record, Mapping) or record.get("role") not in ("student", "learner")
                or record.get("learner_id") != learner_id or record.get("qid") != anchor_qid):
            raise ValueError("historical transcript role, learner or qid mismatch")
        source = _nonempty(record.get("text"), "record.text")
        fields = ("span_start", "span_end", "verbatim_text")
        if any(key in record for key in fields):
            if not all(key in record for key in fields):
                raise ValueError("partial source interval")
            span = LicensedSpan("observed:span", EvidenceClass.OBSERVED_LEARNER_STEP, anchor_qid,
                                *(record[key] for key in fields), learner_id)
            kwargs["observed_range"] = (span.span_start, span.span_end)
            kwargs["licenses"] = (*kwargs.get("licenses", ()), span)
        return cls(learner_id, target_qid, target_stem, anchor_qid=anchor_qid,
                   observed_work=source, **kwargs)


@dataclass(frozen=True)
class DiscoursePatch:
    """One replacement in an immutable cache. Links are relative to replacement_text.

    Unit IDs are one-based (U1, U2, ...). The unit digest covers the original
    separators as well as content. It never refers to a preceding proposal.
    """
    unit_id: str
    old_sha256: str
    replacement_text: str
    links: tuple[ClaimLink, ...]

    def __post_init__(self):
        if (not isinstance(self.unit_id, str) or not re.fullmatch(r"U[1-9]\d*", self.unit_id)
                or not isinstance(self.old_sha256, str)
                or not re.fullmatch("[0-9a-f]{64}", self.old_sha256)):
            raise ValueError("invalid discourse unit identity")
        if (not isinstance(self.replacement_text, str) or not self.replacement_text
                or self.replacement_text != self.replacement_text.strip()):
            raise ValueError("the host owns intervening whitespace")
        links = tuple(ClaimLink(**v) if isinstance(v, Mapping) else v for v in self.links)
        if not links or any(not isinstance(v, ClaimLink) or v.claim_end > len(self.replacement_text)
                            for v in links) or len(set(links)) != len(links):
            raise ValueError("invalid local claim links")
        object.__setattr__(self, "links", links)

    def resolve_links(self, ledger: EvidenceLedger, offset: int):
        issued = {v.evidence_id for v in ledger.licenses}
        if any(v.evidence_id not in issued for v in self.links):
            raise ValueError("unlicensed local claim")
        return tuple(ClaimLink(offset + v.claim_start, offset + v.claim_end, v.evidence_id)
                     for v in self.links)
