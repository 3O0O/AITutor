"""Bounded edits over exact cache slices with independently replayable receipts.

The approved script, evidence ledger and formal verifier output are trusted inputs
to verification. SHA-256 commitments permit replay and detect substitutions.
They do not authenticate an issuer. All public intervals are half-open; claim
links index the rendered candidate, protected intervals index the original cache.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Mapping

from .evidence_ledger import ClaimLink, EvidenceLedger
from .whole_text_auditor import audit_whole_text


class EditOperation(str, Enum):
    KEEP = "KEEP"
    REPLACE_UNIT = "REPLACE_UNIT"
    FUSE_BRIDGE = "FUSE_BRIDGE"
    DELETE_REDUNDANT = "DELETE_REDUNDANT"


@dataclass(frozen=True)
class DiscourseUnit:
    index: int
    role: str
    text: str
    char_start: int
    char_end: int
    byte_start: int
    byte_end: int


@dataclass(frozen=True)
class SemanticEditScript:
    operation: EditOperation
    cached_b_sha256: str
    authorized_unit_indices: tuple[int, ...] = ()
    protected_spans: tuple[tuple[int, int], ...] = ()
    replacement_text: str = ""
    claim_to_evidence_links: tuple[ClaimLink, ...] = ()

    strategy_transfer_sha256: str | None = None

    def __post_init__(self):
        object.__setattr__(self, "operation", EditOperation(self.operation))
        for field in ("authorized_unit_indices", "protected_spans", "claim_to_evidence_links"):
            if not isinstance(getattr(self, field), (tuple, list)):
                raise ValueError(f"{field} needs an array")
        object.__setattr__(self, "authorized_unit_indices", tuple(self.authorized_unit_indices))
        object.__setattr__(self, "protected_spans", tuple(tuple(p) for p in self.protected_spans))
        links = tuple(ClaimLink(**item) if isinstance(item, Mapping) else item
                      for item in self.claim_to_evidence_links)
        if any(not isinstance(item, ClaimLink) for item in links):
            raise ValueError("invalid claim link")
        object.__setattr__(self, "claim_to_evidence_links", links)

    def to_dict(self) -> dict:
        """Canonical JSON-compatible script (arrays and enum values)."""
        data = asdict(self)
        if self.strategy_transfer_sha256 is None:
            del data["strategy_transfer_sha256"]
        return json.loads(_json(data))


@dataclass(frozen=True)
class WholeTextEditReceipt:
    cached_b_sha256: str
    candidate_sha256: str
    script_sha256: str
    ledger_sha256: str
    whole_text_audit: dict
    work_left_verdict: dict
    receipt_sha256: str

    def to_dict(self) -> dict:
        return json.loads(_json(asdict(self)))


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _commit(value):
    return _sha(_json(value))


_ACTION = re.compile(r"[?？]|你(?:能|可以)|请(?:问|写|找|说|试)|"
                     r"^(?:try|find|write|which|how|can you|what)\b", re.I)
_METHOD = re.compile(r"先|分别|再|设|计算|列出|分成|方程|如果|假设|尝试|"
                     r"\b(?:first|let|assume|factor|list|subtract|add|model|divide|use)\b", re.I)


def _classify(unit):
    if _ACTION.search(unit.strip()):
        return "action_prompt"
    if _METHOD.search(unit):
        return "method_cue"
    return "orientation"


_BOUNDARY = re.compile(r"(?:[。！？!?；;]+[”’」』）)]*|\.(?=\s|$)|\r\n|[\n\r])\s*")


def segment_baseline(cached_b: str) -> tuple[DiscourseUnit, ...]:
    """Partition the original bytes without stripping or normalizing separators.

    A sentence, semicolon-delimited instruction, or line is a unit. Commas and
    decimal points keep their local mathematical context. Inter-unit whitespace
    belongs to the preceding unit. Char offsets count Unicode code points.
    """
    boundaries = [match.end() for match in _BOUNDARY.finditer(cached_b)]
    if cached_b and (not boundaries or boundaries[-1] != len(cached_b)):
        boundaries.append(len(cached_b))
    units = []
    start = byte_start = 0
    for end in boundaries:
        unit = cached_b[start:end]
        byte_end = byte_start + len(unit.encode("utf-8"))
        units.append(DiscourseUnit(len(units), _classify(unit), unit, start, end, byte_start, byte_end))
        start, byte_start = end, byte_end
    return tuple(units)


def _surface(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text).casefold())


def recognized_operations(text: str) -> frozenset[str]:
    """Closed strategy vocabulary for the redundancy screen. No QID feature."""
    normalized = _surface(text)
    operations = set()
    partition = re.search(r"三元组|三个数|[三3](?:个)?正整数|[三3]份|分拆|拆分|分割|triples?|partition", normalized)
    listing = re.search(r"列|枚举|罗列|逐一|listing|list|enumerat", normalized)
    ordering = re.search(r"非增|不增|从大到小|由大到小|降序|non[-‐‑]?increasing|descending", normalized)
    if partition and listing and ordering:
        operations.add("enumerate_nonincreasing_partitions")
    if re.search(r"公(?:共)?因[数子式]|共同因[数子式]|提取.*?因[数式]|commonfactor|factori[sz]e", normalized):
        operations.add("common_factor")
    if re.search(r"假(?:设|如|定).*?(?:全|都)|先(?:把|当).*?(?:全|都)|assumeall|supposeall", normalized):
        operations.add("assume_one_type")
    if re.search(r"相对速度|速度差|速差|relativespeed|differenceinspeed", normalized):
        operations.add("relative_speed")
    if re.search(r"容斥|重复(?:计算|计数)|数了两[遍次]|减去(?:重复|交集)|inclusion.exclusion", normalized):
        operations.add("inclusion_exclusion")
    if re.search(r"方程|联立|equation|消元|代入法|未知数|(?:分别)?(?:设为|记[作为]|设)[a-z](?:和|、|表示|为)|解出[a-z]的值", normalized):
        operations.add("equation_system")
    if re.search(r"(?:分别|逐[个项一]|先算).{0,16}(?:乘积|积相加|[0-9]×[0-9])|"
                 r"先.{0,8}(?:算|计算).{0,18}乘积|(?:compute|calculate)(?:each|both)products?", normalized):
        operations.add("termwise_evaluation")
    return frozenset(operations)


# These are incompatible *routes in a single hint*. Algebraic notation alone
# is compatible with either route and is not an indicator of a competing plan.
_STRATEGIES = {"assume_one_type": "assume_one_type", "factor": "common_factor",
               "linear_solve": "equation_system", "inclusion_exclusion": "inclusion_exclusion"}
_ALTERNATIVES = {"assume_one_type": {"equation_system"}, "equation_system": {"assume_one_type"},
                 "common_factor": {"termwise_evaluation"}}
_STRATEGY_ACTION = re.compile(r"(?:算|方程|等式|未知数|代入|消元|乘积|因[数式]|相加|"
                              r"列[式表]|换成|比较|求出|画图|分组|设为|解出|这一(?:式|步)|"
                              r"\b(?:equation|calculate|substitut\w*|factor|multiply|solve)\b)", re.I)


def incompatible_strategy(text, operation):
    return bool(_ALTERNATIVES.get(_STRATEGIES.get(operation), set()) & recognized_operations(text))


_OVERLAP_CORRECTION = re.compile(r"(?:减去|扣除|扣去|减掉).{0,18}(?:重复|重叠|交集|同时|共同|全[都对]|两[组者项题]都)")
_UNION_RESULT = re.compile(r"(?:这样|如此|由此|从而|便可|就[可能]|即可|可[以得]).{0,12}"
                           r"(?:并集|至少.{0,7}(?:一|1)|不重复.{0,4}(?:人数|数量))")


def alternative_strategy_units(units, operation):
    """Select strategy-bearing cache units only when a competing method is evidenced."""
    if operation == "inclusion_exclusion":
        # A replacement which leaves the overlap open invalidates an ensuing
        # claim that the union is available for the next calculation.
        indices = set()
        for initial, result in zip(units, units[1:]):
            if _OVERLAP_CORRECTION.search(initial.text) and _UNION_RESULT.search(result.text):
                indices.update((initial.index, result.index))
        return tuple(sorted(indices))
    if operation not in _STRATEGIES or not any(incompatible_strategy(u.text, operation) for u in units):
        return ()
    return tuple(u.index for u in units if recognized_operations(u.text) or _STRATEGY_ACTION.search(u.text))


def unit_edit_context(units, indices):
    """Collapse the addressed strategy at its first unit, retaining other bytes in order."""
    first = indices[0]
    return ("".join(u.text for u in units[:first]),
            "".join(u.text for u in units[first+1:] if u.index not in indices))


_CLAUSE_BREAK = re.compile(
    r"[。！？!?，,；;\n]+|\.(?=\s|$)|然后|下一步|接下来|(?:然后)?再(?=算|求|判断|列)|"
    r"并(?:且)?(?=判断|比较|检验|解释|选择|求|算|找|写|改写|检查)|\band then\b|\bthen\b", re.I)
_OLD_FRAME = re.compile(r"旧题|那道题|之前做对|上次|\[[^\]]+\]|earlier (?:problem|question)|previous (?:problem|question)", re.I)
_PIVOT = re.compile(r"回到(?:本题|这道题|今天)|(?:现在|今天|本题)|\bnow\b", re.I)
_POLARITY = re.compile(r"不要|不应|别再|无法|不能|无需|不再|改为|换成|如果|若|"
                       r"\b(?:not|never|unless|instead|without|if)\b", re.I)
_DECISION = re.compile(r"判断|找|选|考虑|想|比较|列|算|数出|设|写|试|取|把|看|用|求|乘|加|减|除|改写|"
                       r"如何|怎样|多少|什么|哪|检查|[?？]|"
                       r"\b(?:try|use|find|choose|which|how|what|list|compare|decide|consider|"
                       r"calculate|compute|write|factor|solve|let|assume|count|multiply|add|subtract|divide|check)\b", re.I)


def _action_keys(clause):
    """Require the action on the operand; a shared topic alone is insufficient."""
    c = _surface(clause)
    keys = set()
    if "enumerate_nonincreasing_partitions" in recognized_operations(clause):
        keys.add("list:canonical_partitions")
    speed = r"(?:两人(?:的)?)?(?:相对速度|速度差|速差)"
    if re.search(r"(?:先|能否|你能)?(?:计算|求出|求|算出|算)(?:一下)?" + speed, c) or re.search(
            r"(?:find|compute|calculate)(?:their|the)?(?:relativespeed|speeddifference)", c):
        keys.add("compute:relative_speed")
    if re.search(r"(?:表达|表示|写出)" + speed + r"|" + speed + r"(?:该)?(?:如何|怎样)表示", c):
        keys.add("express:relative_speed")
    factor = r"(?:两项(?:的)?)?(?:共同|公共|公)因[数式子]"
    if re.search(r"(?:找出|找|求出|求|确定|寻找)" + factor, c) or re.search(
            r"(?:find|identify|choose)(?:a|the)?commonfactor", c):
        keys.add("identify:common_factor")
    if re.search(r"(?:提取|提|提出|抽取)" + factor, c) or re.search(r"factorout(?:a|the)?commonfactor", c):
        keys.add("extract:common_factor")
    match = re.search(r"(?:假设|假定|假如).{0,12}(?:全是|都是|全为|均为)([^。？?，,]{1,16})$", c)
    if match:
        keys.add(f"assume_all:{match[1]}")
    return keys


def _current_clauses(text):
    for piece in _CLAUSE_BREAK.split(text):
        piece = piece.strip()
        if not piece:
            continue
        pivot = _PIVOT.search(piece)
        if _OLD_FRAME.search(piece):
            if not pivot:
                continue
            piece = piece[pivot.end():].strip()
        if piece:
            yield piece


def detect_baseline_redundancy(cached_b: str, bridge_text: str) -> bool:
    """Compare current instructions, ignoring historical and orienting wrappers.

    Exact repeated instructions and supported action/goal equivalences count.
    An added action, numerical condition or change of polarity preserves novelty.
    """
    original = list(_current_clauses(cached_b))
    proposed = list(_current_clauses(bridge_text))
    old_phrases = {_surface(p) for p in original}
    old_actions = set().union(*(_action_keys(p) for p in original))
    old_numbers = set(re.findall(r"\d+(?:\.\d+)?", cached_b))
    matched_action = False
    for clause in proposed:
        literal = _surface(clause) in old_phrases
        keys = _action_keys(clause)
        if literal:
            matched_action |= bool(keys or _DECISION.search(clause))
            continue
        if (_POLARITY.search(clause) or set(re.findall(r"\d+(?:\.\d+)?", clause)) - old_numbers):
            return False
        if keys and keys <= old_actions:
            matched_action = True
            continue
        # Permit short orienting wrappers ("回到这道题", "对蛋糕") between
        # instructions; a new assertion or unrecognized action has no duplicate proof.
        if (re.fullmatch(r"(?:回到|看)?(?:这道题|本题|今天)|对(?:于)?[\u4e00-\u9fff]{1,4}|now|here", clause, re.I)
                and not keys):
            continue
        return False
    return matched_action


@dataclass(frozen=True)
class _Render:
    text: str
    changed_start: int
    changed_end: int
    seams: tuple[int, ...]


def _shared_edges(old, new):
    limit = min(len(old), len(new))
    prefix = 0
    while prefix < limit and old[prefix] == new[prefix]:
        prefix += 1
    suffix = 0
    while suffix < limit - prefix and old[-suffix - 1] == new[-suffix - 1]:
        suffix += 1
    return prefix, suffix


def _protect(script, cached_b, change_start, change_end):
    spans = list(script.protected_spans)
    # Explicit answer placeholders in the cache remain protected even if an
    # author omits them from the script.
    spans.extend(m.span() for m in re.finditer(r"_{2,}|[（(][ \t　]*[)）]|□+", cached_b))
    for start, end in spans:
        if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(cached_b)):
            raise ValueError("invalid protected cache interval")
        if start < change_end and change_start < end:
            raise ValueError("protected interval intersects changed cache bytes")


def _render(cached_b, script, work):
    if _sha(cached_b) != script.cached_b_sha256 or not isinstance(script.replacement_text, str):
        raise ValueError("invalid script source or replacement")
    units = segment_baseline(cached_b)
    op = script.operation
    if op == EditOperation.KEEP:
        if script.authorized_unit_indices or script.replacement_text or script.claim_to_evidence_links:
            raise ValueError("KEEP contains an edit")
        _protect(script, cached_b, 0, 0)
        return _Render(cached_b, 0, 0, ())
    if script.strategy_transfer_sha256 is not None:
        indices = script.authorized_unit_indices
        digest = script.strategy_transfer_sha256
        if (op != EditOperation.REPLACE_UNIT or not isinstance(digest, str)
                or not re.fullmatch(r"[0-9a-f]{64}", digest) or work.get("strategy_transfer_sha256") != digest
                or not indices or any(type(i) is not int for i in indices)
                or indices != alternative_strategy_units(units, work.get("operation_id"))):
            raise ValueError("invalid verified strategy replacement scope")
        new = script.replacement_text
        if not new.strip() or detect_baseline_redundancy(cached_b, new):
            raise ValueError("missing or redundant alternative strategy")
        before, after = unit_edit_context(units, indices)
        head = len(before)
        seams = {head, head + len(new)}
        cursor = head + len(new)
        for u in units[indices[0]:]:
            if u.index in indices:
                _protect(script, cached_b, u.char_start, u.char_end)
                seams.add(cursor)
            else:
                cursor += len(u.text)
        return _Render(before + new + after, head, head + len(new), tuple(sorted(seams)))
    if len(script.authorized_unit_indices) != 1:
        raise ValueError("a bounded edit addresses exactly one unit")
    index, = script.authorized_unit_indices
    if type(index) is not int or not 0 <= index < len(units):
        raise ValueError("invalid authorized unit")
    unit = units[index]
    old, new = unit.text, script.replacement_text
    if op == EditOperation.DELETE_REDUNDANT:
        if new or not any(u.index != index and u.text.strip() == old.strip() for u in units):
            raise ValueError("deletion requires an independently retained duplicate")
    elif not new.strip() or new == old:
        raise ValueError("empty or identical replacement")
    prefix, suffix = _shared_edges(old, new)
    if op == EditOperation.FUSE_BRIDGE:
        # For a fusion preserve one whole original unit at a known offset.
        if new[:len(old)] == old:
            prefix, suffix = len(old), 0
        elif new[-len(old):] == old:
            prefix, suffix = 0, len(old)
        else:
            raise ValueError("fusion must retain the addressed unit verbatim")
    left = unit.char_start + prefix
    old_right = unit.char_end - suffix
    new_right = unit.char_start + len(new) - suffix
    _protect(script, cached_b, left, old_right)
    candidate = cached_b[:unit.char_start] + new + cached_b[unit.char_end:]
    if not candidate.strip():
        raise ValueError("empty candidate")
    bridge = new[prefix:len(new) - suffix] if op == EditOperation.FUSE_BRIDGE else new
    if op != EditOperation.DELETE_REDUNDANT and detect_baseline_redundancy(cached_b, bridge):
        raise ValueError("bridge repeats baseline strategy")
    seams = {unit.char_start, unit.char_start + len(new)}
    if op == EditOperation.FUSE_BRIDGE:
        seams.update((left, new_right))
    if op == EditOperation.REPLACE_UNIT:
        # Authorize propositions, not just inserted characters. Removing a
        # subject or negation may change an otherwise verbatim suffix.
        left, new_right = unit.char_start, unit.char_start + len(new)
    return _Render(candidate, left, new_right, tuple(sorted(seams)))


_ANAPHOR = re.compile(r"^(?:(?:现在|再|然后|接着|先|把|用)\s*)*(?:它|那(?:个|些|两)|这(?:个数|些数)|其(?:中|余)|"
                      r"(?:now\s+|then\s+|use\s+|divide\s+)*(?:it|them|those|that number)\b)", re.I)
_ANCHOR = re.compile(r"旧题|那道题|上次|原题|previous (?:problem|question)|old (?:problem|question)|\[\d+\]", re.I)
_TARGET = re.compile(r"本题|这道题|今天|当前|现在这|current (?:problem|question)|today", re.I)


def _coherent_seams(render):
    for pos in render.seams:
        if pos == 0 or pos == len(render.text):
            continue
        left, right = render.text[:pos], render.text[pos:]
        if left[-1].isalnum() and right[0].isalnum():
            return False
        clauses = re.split(r"[。？！.!?；;\n]+", left.rstrip(" \r\n。？！.!?；;"))
        last = clauses[-1]
        if _ANAPHOR.match(right.lstrip()) and _ANCHOR.search(last) and not _TARGET.search(last):
            return False
    return True


def _work_left_pass(work, cached_hash, candidate_hash):
    if not isinstance(work, dict) or work.get("status") != "PASS":
        return False
    if work.get("candidate_sha256") != candidate_hash or work.get("cached_b_sha256") != cached_hash:
        return False
    if any(work.get(k) is not False for k in
           ("answer_disclosed", "terminal_expression_supplied", "protected_blank_filled")):
        return False
    operation = work.get("operation_id")
    decisions = work.get("remaining_decisions")
    total = work.get("total_decisions")
    return (isinstance(operation, str) and bool(operation.strip()) and isinstance(decisions, list)
            and type(total) is int and 0 < len(decisions) <= total
            and all(isinstance(d, str) and d.strip() for d in decisions)
            and len(set(decisions)) == len(decisions))


def _links_cover_change(render, audit, links):
    if len(set(links)) != len(links):
        return False
    # A wide historical source pointer cannot also claim the target instruction
    # (or vice versa), even when another pointer correctly licenses that instruction.
    for link in links:
        for claim in audit["claims"]:
            if max(link.claim_start, claim["start"]) < min(link.claim_end, claim["end"]):
                if not (link.claim_start <= claim["start"] and claim["end"] <= link.claim_end
                        and link.evidence_id == claim["evidence_id"]):
                    return False
    lo, hi = render.changed_start, render.changed_end
    covered = bytearray(hi - lo)
    for claim in audit["claims"]:
        start, end = claim["start"], claim["end"]
        if start >= hi or end <= lo:
            continue
        if not (claim.get("linked") is True and claim.get("supported") is True and
                any(link.claim_start <= start and end <= link.claim_end and
                    link.evidence_id == claim["evidence_id"] for link in links)):
            return False
        a, b = max(lo, start) - lo, min(hi, end) - lo
        covered[a:b] = bytes([1]) * (b - a)
    # Reject unaudited inserted words, equations or digits even when a proposed
    # link extends across them. Punctuation and layout can be separators.
    for i, char in enumerate(render.text[lo:hi]):
        if not covered[i] and not (char.isspace() or unicodedata.category(char).startswith("P")):
            return False
    return True


def _evaluate(cached_b, script, ledger, work_left_dict):
    if not isinstance(ledger, EvidenceLedger) or (ledger.cached_b and ledger.cached_b != cached_b):
        raise ValueError("evidence scoped to a different cache")
    if isinstance(script, Mapping):
        script = SemanticEditScript(**script)
    if not isinstance(script, SemanticEditScript):
        raise ValueError("invalid edit script")
    # Store the very same verdict we validate, even if the adapter reuses
    # its mutable work-left dictionary for another episode.
    work_left_dict = json.loads(_json(work_left_dict))
    render = _render(cached_b, script, work_left_dict)
    candidate_hash = _sha(render.text)
    if not _work_left_pass(work_left_dict, script.cached_b_sha256, candidate_hash):
        raise ValueError("missing or failed candidate-bound work-left verdict")
    if not _coherent_seams(render):
        raise ValueError("incoherent edit seam")
    audit = audit_whole_text(render.text, ledger, claim_links=script.claim_to_evidence_links)
    if (audit["passed"] is not True or audit["candidate_sha256"] != candidate_hash or
            audit["findings"] or not _links_cover_change(render, audit, script.claim_to_evidence_links)):
        raise ValueError("whole-text provenance or link coverage failed")
    if script.operation != EditOperation.KEEP and not any(
        c["evidence_class"] == "CURRENT_SUGGESTION" and _DECISION.search(c["text"])
        for c in audit["claims"]
    ):
        raise ValueError("edit removed the current learner action")
    if (script.operation != EditOperation.KEEP
            and alternative_strategy_units(segment_baseline(cached_b), work_left_dict["operation_id"])):
        current = "。".join(c["text"] for c in audit["claims"] if c["evidence_class"] == "CURRENT_SUGGESTION")
        if incompatible_strategy(current, work_left_dict["operation_id"]):
            raise ValueError("incompatible strategies in current instructions")
        if script.strategy_transfer_sha256 is not None and _STRATEGIES[work_left_dict["operation_id"]] not in recognized_operations(current):
            raise ValueError("replacement does not express the verified alternative strategy")
    payload = dict(cached_b_sha256=script.cached_b_sha256, candidate_sha256=candidate_hash,
                   script_sha256=_commit(script.to_dict()), ledger_sha256=_commit(asdict(ledger)),
                   whole_text_audit=audit, work_left_verdict=work_left_dict)
    return render.text, WholeTextEditReceipt(**payload, receipt_sha256=_commit(payload))


_INVALID_INPUT = (ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, OverflowError)


def apply_semantic_edit(cached_b: str, script: SemanticEditScript | Mapping,
                        ledger: EvidenceLedger, work_left_dict: dict) -> tuple[str, WholeTextEditReceipt | None]:
    """Render, audit and attest once. An invalid proposal returns (cached_b, None)."""
    try:
        return _evaluate(cached_b, script, ledger, work_left_dict)
    except _INVALID_INPUT:
        return cached_b, None


def verify_edit_receipt(cached_b: str, candidate: str, script: SemanticEditScript | Mapping,
                        ledger: EvidenceLedger, work_left_dict: dict,
                        receipt: WholeTextEditReceipt | Mapping) -> bool:
    """Replay from trusted inputs and compare all bytes, evidence and verdicts."""
    try:
        if isinstance(receipt, Mapping):
            receipt = WholeTextEditReceipt(**receipt)
        if not isinstance(receipt, WholeTextEditReceipt) or _sha(candidate) != receipt.candidate_sha256:
            return False
        expected_text, expected_receipt = _evaluate(cached_b, script, ledger, work_left_dict)
        return candidate == expected_text and _json(receipt.to_dict()) == _json(expected_receipt.to_dict())
    except _INVALID_INPUT:
        return False


def segment_draft(text: str) -> tuple[DiscourseUnit, ...]:
    """Opt-in long policy. Protect quotations, decimal points and common list markers."""
    from .whole_text_auditor import _quote_spans
    quotes, balanced = _quote_spans(text)
    if not balanced:
        raise ValueError("unbalanced quotes in draft")
    masked = list(text)
    for start, end in quotes:
        # Ignore internal boundaries, retaining a closing sentence delimiter.
        masked[start:end] = "x" * (end - start)
        if end-start > 2 and text[end-2] in "?!。！？." and (end == len(text) or text[end].isspace()):
            masked[end-1] = text[end-2]
    masked = "".join(masked)
    masked = re.sub(r"(?im)(?:\b(?:mr|mrs|ms|dr|prof|e\.g|i\.e)|^\s*\d+)\.(?=\s+\S)",
                    lambda m: m[0][:-1] + "x", masked)
    units = []
    pos = 0
    for span in segment_baseline(masked):
        raw = text[span.char_start:span.char_end]
        end = pos + len(raw.encode())
        units.append(DiscourseUnit(span.index, _classify(raw), raw, span.char_start, span.char_end, pos, end))
        pos = end
    return tuple(units)


def _unit_parts(text):
    start = len(text) - len(text.lstrip())
    end = len(text.rstrip())
    if start >= end:
        raise ValueError("cannot edit a whitespace separator")
    return text[:start], text[start:end], text[end:]


def render_local_patches(ledger, cached_b_sha256, patches, *, defect_indices):
    """Atomic policy only. Return exact candidate and independently mapped intervals."""
    from .evidence_ledger import DiscoursePatch
    from .whole_text_auditor import audit_local_dependencies
    base = ledger.cached_b
    if _sha(base) != cached_b_sha256 or not 1 <= len(patches) <= 2:
        raise ValueError("wrong source or local edit budget exceeded")
    units = segment_draft(base)
    by_index = {}
    for item in patches:
        patch = DiscoursePatch(**item) if isinstance(item, Mapping) else item
        if not isinstance(patch, DiscoursePatch):
            raise ValueError("invalid patch")
        index = int(patch.unit_id[1:]) - 1
        if (index >= len(units) or index in by_index or patch.old_sha256 != _sha(units[index].text)
                or len(segment_draft(patch.replacement_text)) != 1):
            raise ValueError("unknown, duplicate or stale discourse unit")
        by_index[index] = patch
    data = base.encode()
    for index, patch in sorted(by_index.items(), reverse=True):
        u = units[index]
        head, old, tail = _unit_parts(u.text)
        if old == patch.replacement_text or detect_baseline_redundancy(base, patch.replacement_text):
            raise ValueError("identical or redundant patch")
        _protect(SemanticEditScript("KEEP", cached_b_sha256), base,
                 u.char_start + len(head), u.char_end - len(tail))
        data = data[:u.byte_start] + (head + patch.replacement_text + tail).encode() + data[u.byte_end:]
    candidate = data.decode()
    final = segment_draft(candidate)
    neighborhood = audit_local_dependencies(units, final, defect_indices, by_index)
    links, changes = [], []
    for before, after in zip(units, final, strict=True):
        patch = by_index.get(before.index)
        if patch is None:
            if before.text.encode() != after.text.encode():
                raise ValueError("unauthorized change to frozen unit")
            continue
        head, _, tail = _unit_parts(before.text)
        if (head + patch.replacement_text + tail).encode() != after.text.encode():
            raise ValueError("intervening whitespace changed")
        lo = after.char_start + len(head)
        hi = lo + len(patch.replacement_text)
        links.extend(patch.resolve_links(ledger, lo))
        changes.append(_Render(candidate, lo, hi, (lo, hi)))
    return candidate, tuple(links), tuple(changes), neighborhood


def evaluate_local_patches(ledger, cached_b_sha256, patches, work_left_dict, *,
                           defect_indices, work_context=None):
    """Validate a joint edit. Sequential short-draft receipts cannot use this protocol."""
    text, links, changes, neighborhood = render_local_patches(
        ledger, cached_b_sha256, patches, defect_indices=defect_indices)
    if not _work_left_pass(work_left_dict, cached_b_sha256, _sha(text)):
        raise ValueError("failed local work verdict")
    audit = audit_whole_text(text, ledger, claim_links=links, work_context=work_context, local_span_policy=True)
    if not audit["passed"] or any(not _coherent_seams(r) or not _links_cover_change(r, audit, links)
                                  for r in changes):
        raise ValueError("local provenance or link coverage failed")
    if not any(c["linked"] and c["evidence_class"] == "CURRENT_SUGGESTION" and _DECISION.search(c["text"])
               for c in audit["claims"]):
        raise ValueError("missing current action in local repair")
    payload = dict(cached_b_sha256=cached_b_sha256, candidate_sha256=_sha(text),
                   script_sha256=_commit([asdict(p) if not isinstance(p, Mapping) else p for p in patches]),
                   ledger_sha256=_commit(asdict(ledger)), whole_text_audit=audit,
                   work_left_verdict=work_left_dict, neighborhood=neighborhood)
    return text, json.loads(_json(dict(payload, receipt_sha256=_commit(payload))))
