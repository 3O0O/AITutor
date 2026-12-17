"""Paired release decisions and fixed-family, one-sided exact binomial inference.

The caller is the authority for the formal transfer and work-left receipts. Check
their producer before calling. A release pins a separately stored certificate
digest and a pipeline fingerprint (including generation, adjudication, scorer,
retries, and selection). The score ranks candidates. It is not a probability.

Register the plan in the holdout custodian's durable CertificationRegistry
BEFORE labeling. Use globally namespaced independent family IDs across runs.
Only that custodian can ensure the labels stayed blinded and the registry and
deployment pins could not be replaced. Process-local or in-memory trials
support diagnostics. Deployment requires durable registry provenance.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import uuid
from collections.abc import Iterable, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from threading import Lock

from .whole_text_auditor import _quote_spans
from .discourse_rewriter import detect_baseline_redundancy, incompatible_strategy, recognized_operations, verify_edit_receipt

SCORER_VERSION = "vceg-v3/paired-operation/5"
_HISTORY = {"PROBLEM_FACT", "TUTOR_WORKED_STEP", "OBSERVED_LEARNER_STEP"}
_CITATION = re.compile(r"[\[【［]\s*[^\]】］\n]{0,30}\s*[\]】］]|\b(?:g\d+-\d+|qid\s*\d+)\b", re.I)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _json_hash(data: object) -> str:
    return _digest(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False))


def _mapping_to_json(value):
    if isinstance(value, Mapping):
        return dict(value)
    raise TypeError("gate packet requires JSON-compatible data")


def _hash_string(value) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _probability(value) -> bool:
    return type(value) in (int, float) and 0 <= value <= 1


def _interior(value) -> None:
    if not _probability(value) or not 0 < value < 1:
        raise ValueError("a probability strictly between zero and one is required")


def _texts(value, *, empty_ok=False) -> bool:
    return (isinstance(value, (list, tuple)) and (empty_ok or bool(value)) and
            all(isinstance(s, str) and s.strip() for s in value))


def _content(text: str) -> str:
    # A reference, spelling of an identifier, or numeral alone cannot be a cue.
    plain = _CITATION.sub("", text).casefold()
    plain = re.sub(r"旧题|原题|那道题|题目?|题干|上次|的|"
                   r"\b(?:qid|id|in|the|old|previous|problem|question|exercise)\b", "", plain)
    return re.sub(r"[^a-z\u3400-\u9fff]+", "", plain)


def _cue_groups(value) -> bool:
    return _texts(value) and all(len(_content(s)) >= 2 for s in value)


def _contains(text: str, cues) -> bool:
    haystack = _CITATION.sub("", text).casefold()
    # Keep the actual operands inside a mathematical phrase; stripping all
    # digits here could equate, for instance, two different shared factors.
    haystack = re.sub(r"\s+", "", haystack)
    return any(re.sub(r"\s+", "", s.casefold()) in haystack for s in cues)


def _edit_interval(old: str, new: str) -> tuple[int, int]:
    i = 0
    while i < min(len(old), len(new)) and old[i] == new[i]:
        i += 1
    old, new = old[i:], new[i:]
    j = 0
    while j < min(len(old), len(new)) and old[-1-j] == new[-1-j]:
        j += 1
    return i, i + len(new) - j


# Relations for which the scorer can recognize an instantiated historical
# example independently of the formal adapter's choice of surface aliases.
# Unknown relations can still be linked and audited, and receive no uplift.
_RELATIONS = tuple(re.compile(pattern, re.I) for pattern in (
    r"因数|因子|因式|factor",
    r"相对速度|相差|差值|速[度率]差|速度之差|减去|相减|减\s*\d|subtract|difference",
    r"重复|交集|重叠|两次|数了两遍|容斥|overlap|counted twice|double.count",
    r"假[设如定].*?[全都]|都[是当]|替换|assume all|suppose all|substitut",
    r"枚举|列出|分拆|非增|三元组|非递增|enumerat|partition|non.increasing",
    r"线段图|条形图|bar (?:model|diagram)|line diagram",
    r"方程|等式|equation", r"奇偶|奇数|偶数|parity",
    r"分配律|distribut", r"倍数|倍[于数]|倍关系|ratio|multiple",
    r"守恒|总量不变|conserv", r"盈亏|盈余|surplus|deficit",
    r"余数|同余|remainder|modulo", r"负号|负数|正负|negative|signed",
    r"消元|联立|消去未知|eliminat|simultaneous equations",
    r"公差|等差|相邻两项|common difference|arithmetic progression",
    r"单位量|单位产量|单位时间|单位速率|unit rate|per unit",
    r"两两搭配|两两配对|两两相乘|pairwise products?|pairs of categories",
    r"分类相加|加法原理|各类之和|互斥类别|sum rule|disjoint (?:sum|categories)",
    r"数位|位值|小数点.{0,4}(?:移|向)|place value|decimal shift",
    r"既不.{0,20}也不|都没有|补集|neither|complement",
    r"总量.{0,4}(?:改变|变化)|收支平衡|stock balance|net change",
    r"路程差|路程.{0,3}速度.{0,3}时间|rate.times.time|distance.travelled",

))
_INSTANCE = re.compile(
    r"\d|[零〇一二两三四五六七八九十百千万]+(?:个|次|份|倍|项|轮|层|组|边|米|人|步)|"
    r"(?:一个|两个|两种|每个|每人|各组)|\b(?:one|two|three|twice|both|each)\b|"
    r"[=×÷+−]|(?:从|把|将|按).{1,12}(?:减|分|加|设|换|画|列|算)", re.I)


def _operation_relation(text, operation, *, symbolic=False):
    # A verified extractor can introduce a new mathematical phrase. Match that
    # phrase literally or use a known paraphrase; never match citation digits.
    clean = _CITATION.sub("", text)
    return ((symbolic and any(len(_content(cue)) >= 2 and _contains(clean, [cue]) for cue in operation))
            or any(pattern.search(clean) and any(pattern.search(_CITATION.sub("", s)) for s in operation)
                   for pattern in _RELATIONS))


def _example_for_operation(cue, operation, *, symbolic=False):
    """Require a mathematical relation AND an instance of it inside the cue.

    An old problem containing 'five apples' and a new factoring question is
    neither an example of factoring nor evidence of incremental history value.
    An operation name in both texts alone is likewise only topic overlap.
    """
    return bool(_INSTANCE.search(_CITATION.sub("", cue)) and
                _operation_relation(cue, operation, symbolic=symbolic))


def _observed_fragment(claim, evidence, bridge, operation, *, symbolic=False):
    if claim.get("actor") != "learner" or claim.get("grounding") not in ("verbatim_quote", "validated_paraphrase"):
        return None
    start, end = claim.get("source_start"), claim.get("source_end")
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        return None
    quotes, balanced = _quote_spans(claim["text"])
    quoted = [claim["text"][lo+1:hi-1] for lo, hi in quotes] if balanced else []
    if evidence:
        offset = evidence["start"]
        if claim.get("qid") != evidence["qid"] or not offset <= start < end <= offset + len(evidence["text"]):
            return None
        fragment = evidence["text"][start-offset:end-offset]
        if claim["grounding"] == "verbatim_quote" and fragment not in quoted:
            return None
    else:
        # Earlier receipts have the licensed bridge text and verbatim offsets,
        # but no source window from which to reconstruct a paraphrase.
        fragment = next((q for q in quoted if len(q) == end-start and any(q in s for s in bridge)), "")
    if not fragment or not _operation_relation(fragment, operation, symbolic=symbolic):
        return None
    return fragment


def _control_grounds_step(text, digest, claim, fragment, evidence):
    spans = evidence.get("grounded_ranges", {}).get(digest, ())
    if any(lo < claim["source_end"] and claim["source_start"] < hi for lo, hi in spans):
        return True
    return any(_contains(text[lo+1:hi-1], [fragment]) for lo, hi in _quote_spans(text)[0])


def _work_ok(work, candidate_hash, baseline_hash, operation_id):
    if not isinstance(work, Mapping):
        return False
    remaining = work.get("remaining_decisions")
    return (work.get("status") == "PASS" and work.get("candidate_sha256") == candidate_hash and
            work.get("cached_b_sha256") == baseline_hash and work.get("operation_id") == operation_id and
            _texts(remaining) and len(set(remaining)) == len(remaining) and
            type(work.get("total_decisions")) is int and work["total_decisions"] >= len(remaining) and
            all(work.get(flag) is False for flag in (
                "answer_disclosed", "terminal_expression_supplied", "protected_blank_filled")))


def score_marginal_value(candidate_a: str, cached_b: str, no_history_rewrite_r: str,
                         transfer_cert_dict: Mapping, work_left_dict: Mapping,
                         audit_result: Mapping) -> dict:
    """Score the history-dependent operation against both controls on the same target.

    Formal operation_cues are alternative realizations of the target operation.
    bridge_cues name the specific licensed operational example the anchor adds.
    changed_conditions is a list of required changes, each a list of alternative
    surface realizations. baseline_defects contains verified defective literals.
    Use trusted, content-bearing phrases. No qid, answer, or preference label
    is a feature. Lack of a verified bridge yields zero history gain.
    """
    features = dict(novel_operation_gain=0, changed_condition_explicitness=0.0,
                    baseline_redundancy_penalty=0, baseline_defect_repair_flag=False,
                    evidence_grounding_tier=None, residual_work_margin=0.0,
                    edit_conciseness_ratio=0.0, gain_over_b=0, gain_over_r=0,
                    paired_no_history_repair_flag=False)
    result = dict(score=0.0, eligible=False, features=features, reasons=[], scorer_version=SCORER_VERSION)
    reasons = result["reasons"]
    if not all(isinstance(s, str) and s.strip() for s in (candidate_a, cached_b, no_history_rewrite_r)):
        reasons.append("missing_paired_text")
        return result
    a_hash, b_hash, r_hash = map(_digest, (candidate_a, cached_b, no_history_rewrite_r))
    cert = transfer_cert_dict
    if not isinstance(cert, Mapping) or not (
        cert.get("status") == "VERIFIED" and cert.get("candidate_sha256") == a_hash and
        cert.get("cached_b_sha256") == b_hash and cert.get("no_history_rewrite_sha256") == r_hash and
        _hash_string(cert.get("target_sha256")) and isinstance(cert.get("operation_id"), str) and
        cert["operation_id"].strip() and _cue_groups(cert.get("operation_cues")) and
        _cue_groups(cert.get("bridge_cues")) and
        isinstance(cert.get("changed_conditions"), (list, tuple)) and
        all(_cue_groups(group) for group in cert["changed_conditions"]) and
        _texts(cert.get("baseline_defects"), empty_ok=True)
    ):
        reasons.append("invalid_transfer_binding")
        return result
    if not _work_ok(work_left_dict, a_hash, b_hash, cert["operation_id"]):
        reasons.append("invalid_work_left_witness")
        return result
    if not isinstance(audit_result, Mapping) or not (
        audit_result.get("candidate_sha256") == a_hash and audit_result.get("passed") is True and
        audit_result.get("findings") == [] and isinstance(audit_result.get("claims"), (tuple, list))
    ):
        reasons.append("invalid_whole_text_audit")
        return result

    if "strategy_transfer_sha256" in work_left_dict and (
        not _hash_string(work_left_dict["strategy_transfer_sha256"]) or
        work_left_dict["strategy_transfer_sha256"] != cert.get("transfer_receipt_sha256")
    ):
        reasons.append("invalid_strategy_transfer_binding")
        return result
    operation, bridge = cert["operation_cues"], cert["bridge_cues"]
    operation_classes = set().union(*(recognized_operations(cue) for cue in operation))

    symbolic = cert.get("symbolic_relation_proved") is True

    def cues_operation(text):
        # Compare symbolic receipts against both controls with the same aliases.
        if symbolic and _operation_relation(text, operation, symbolic=True):
            return True
        return _contains(text, operation) or bool(operation_classes & recognized_operations(text))

    claims = audit_result["claims"]
    history, target, linked_targets = [], [], []
    learner_evidence = cert.get("learner_evidence", {})
    if not isinstance(learner_evidence, Mapping) or (learner_evidence and not (
        isinstance(learner_evidence.get("text"), str) and type(learner_evidence.get("start")) is int
        and learner_evidence["start"] >= 0 and isinstance(learner_evidence.get("grounded_ranges"), Mapping)
        and all(isinstance(spans, (list, tuple)) and all(isinstance(s, (list, tuple)) and len(s) == 2
                and all(type(n) is int for n in s) and 0 <= s[0] < s[1] for s in spans)
                for spans in learner_evidence["grounded_ranges"].values()) and learner_evidence.get("qid"))):
        reasons.append("invalid_observed_evidence_binding")
        return result
    observed_gain_over_b = observed_gain_over_r = False
    change_start, change_end = _edit_interval(cached_b, candidate_a)
    for claim in claims:
        if not isinstance(claim, Mapping):
            reasons.append("invalid_claim")
            return result
        left, right, surface = claim.get("start"), claim.get("end"), claim.get("text")
        if (type(left) is not int or type(right) is not int or not 0 <= left < right <= len(candidate_a)
                or candidate_a[left:right] != surface):
            reasons.append("invalid_claim_span")
            return result
        if claim.get("supported") is True and claim.get("evidence_id"):
            if (claim.get("evidence_class") in _HISTORY and claim.get("linked") is True and
                    left < change_end and right > change_start):
                if claim["evidence_class"] == "OBSERVED_LEARNER_STEP":
                    fragment = _observed_fragment(claim, learner_evidence, bridge, operation, symbolic=symbolic)
                    if fragment and not _control_grounds_step(cached_b, b_hash, claim, fragment, learner_evidence):
                        history.append((claim["evidence_class"], fragment))
                        observed_gain_over_b = True
                        observed_gain_over_r |= not _control_grounds_step(no_history_rewrite_r, r_hash, claim,
                                                                          fragment, learner_evidence)
                    continue
                for cue in bridge:
                    if (_contains(surface, [cue]) and not _contains(cached_b, [cue]) and
                            _example_for_operation(cue, operation, symbolic=symbolic)):
                        history.append((claim["evidence_class"], cue))
            elif claim.get("evidence_class") == "CURRENT_SUGGESTION":
                target.append(surface)
                if claim.get("linked") is True:
                    linked_targets.append(surface)

    # Locate the operation inside a current suggestion; the historical example
    # alone cannot establish that the target operation appears in the hint.
    shows_operation = any(cues_operation(t) for t in target)
    if shows_operation and incompatible_strategy("。".join(target), cert["operation_id"]):
        reasons.append("incompatible_target_strategies")
        return result
    # Credit a new, source-verified learner step only when the edit connects
    # it to the current operation. An old quotation alone cannot add gain.
    observed_bridge = observed_gain_over_b and any(cues_operation(t) for t in linked_targets)
    grounded = (observed_bridge or any(tier != "OBSERVED_LEARNER_STEP" for tier, _ in history)) and shows_operation
    def already_cued(control):
        return cues_operation(control)

    changes = cert["changed_conditions"]
    new_adaptation = any(not _contains(cached_b, group) and any(_contains(t, group) for t in target)
                         for group in changes)
    # If b already asks for the same operation under the same conditions, adding
    # a retrospective example alone gives no strategy uplift. For r we compare
    # against the instantiated operation: r may legitimately ask the same
    # improved target question while omitting the worked historical bridge.
    repeats_operation = shows_operation and already_cued(cached_b) and not new_adaptation and not observed_bridge
    features["gain_over_b"] = int(grounded and not repeats_operation)
    r_has_example = not observed_gain_over_r if observed_bridge else _contains(no_history_rewrite_r, bridge)
    features["gain_over_r"] = int(grounded and not (already_cued(no_history_rewrite_r) and r_has_example))
    features["novel_operation_gain"] = min(features["gain_over_b"], features["gain_over_r"])
    features["new_observed_step_grounding"] = observed_bridge
    if history:
        features["evidence_grounding_tier"] = sorted({tier for tier, _ in history})[0]
    changed = candidate_a[change_start:change_end]
    duplicate = repeats_operation or not changed.strip() or (not observed_bridge and detect_baseline_redundancy(cached_b, changed))
    features["baseline_redundancy_penalty"] = int(duplicate)
    explicit = sum(any(_contains(t, group) for t in target) for group in changes)
    features["changed_condition_explicitness"] = explicit / len(changes) if changes else 1.0
    defects = cert["baseline_defects"]
    features["baseline_defect_repair_flag"] = any(d in cached_b and d not in candidate_a for d in defects)
    features["paired_no_history_repair_flag"] = any(d in cached_b and d not in no_history_rewrite_r for d in defects)
    features["residual_work_margin"] = len(work_left_dict["remaining_decisions"]) / work_left_dict["total_decisions"]
    # Charge incremental verbosity relative to the paired, target-only controls.
    # Deleting a defect or inserting a citation cannot produce positive gain.
    budget = max(len(cached_b), len(no_history_rewrite_r))
    features["edit_conciseness_ratio"] = min(1.0, budget / len(candidate_a))
    if not features["novel_operation_gain"]:
        reasons.append("no_paired_history_gain")
    if duplicate:
        reasons.append("baseline_redundancy")
    if explicit < len(changes):
        reasons.append("missing_changed_condition")
    if not reasons:
        result["eligible"] = True
        features["work_factor"] = 0.5 + 0.5 * features["residual_work_margin"]
        result["score"] = (0.40 * features["novel_operation_gain"]
                           + 0.20 * features["changed_condition_explicitness"]
                           + 0.20 * features["work_factor"]
                           + 0.20 * features["edit_conciseness_ratio"])
    return result


def clopper_pearson_upper(k: int, m: int, delta: float = 0.05) -> float:
    """Invert P_p(X <= k) = delta. Return the vacuous bound 1 when m=0."""
    _interior(delta)
    if type(k) is not int or type(m) is not int or not 0 <= k <= m:
        raise ValueError("integer counts must satisfy 0 <= k <= m")
    if k == m:
        return 1.0
    if k == 0:
        return -math.expm1(math.log(delta) / m)
    if k == m - 1:
        return math.exp(math.log1p(-delta) / m)

    def tail(j, p, q):
        # j is to the left of the mode. Sum relative masses from j downwards,
        # so that (1-p)**m never needs to be represented directly.
        log_mass = (math.lgamma(m+1) - math.lgamma(j+1) - math.lgamma(m-j+1) +
                    j*math.log(p) + (m-j)*math.log(q))
        term = total = 1.0
        while j > 0:
            term *= (j / (m-j+1)) * (q/p)
            j -= 1
            total += term
            if term * (j+1) < 1e-16 * total:
                break
        return min(0.0, log_mass + math.log(total))

    lo, hi = 0.0, 1.0
    while True:
        p = (lo + hi) / 2
        if p == lo or p == hi:
            return hi
        q = 1-p
        if k < m*p:
            too_low = tail(k, p, q) > math.log(delta)
        else:
            too_low = tail(m-k-1, q, p) < math.log1p(-delta)
        if too_low:
            lo = p
        else:
            hi = p


def bonferroni_ltt_bound(k: int, m: int, *, K: int, delta: float = 0.05) -> float:
    """Simultaneous conditional bound for one member of a prespecified K-family."""
    _interior(delta)
    if type(K) is not int or K <= 0:
        raise ValueError("K must be a positive integer")
    return clopper_pearson_upper(k, m, delta / K)


def min_emissions_for_target(target_risk: float = 0.05, delta: float = 0.05,
                             *, k: int = 0, K: int = 1) -> int:
    """Smallest m attaining the prescribed exact conditional bound with k errors."""
    _interior(target_risk)
    _interior(delta)
    if type(k) is not int or k < 0 or type(K) is not int or K < 1:
        raise ValueError("expect non-negative integer errors and positive integer K")
    if k == 0:
        return math.ceil(math.log(delta/K) / math.log1p(-target_risk))
    lo, hi = k, k+1
    while bonferroni_ltt_bound(k, hi, K=K, delta=delta) > target_risk:
        lo, hi = hi, 2*hi
    while hi-lo > 1:
        mid = (lo+hi)//2
        if bonferroni_ltt_bound(k, mid, K=K, delta=delta) <= target_risk:
            hi = mid
        else:
            lo = mid
    return hi


def _manifest(family_ids: Sequence[str]) -> tuple[str, ...]:
    if (not _texts(family_ids) or len(family_ids) != len(set(family_ids))):
        raise ValueError("predeclare distinct independent family IDs")
    return tuple(family_ids)


def _family_rows(rows, family_ids):
    ids = _manifest(family_ids)
    by_id = {}
    for row in rows:
        if not isinstance(row, Mapping) or not isinstance(row.get("family_id"), str):
            raise ValueError("one mapping with family_id required per unit")
        fid = row["family_id"]
        if fid in by_id:
            raise ValueError("duplicate family")
        by_id[fid] = dict(row)
    if set(ids) != by_id.keys():
        raise ValueError("rows must exactly match the registered family manifest")
    return [by_id[fid] for fid in ids]


def compute_three_estimands(rows: Iterable[Mapping], *, family_ids: Sequence[str]) -> dict:
    """Summarize paired, independently adjudicated binary outcomes on all families.

    incremental_loss includes newly introduced violations within an already
    failed category and a blinded pedagogical regression. A new absolute harm
    is always a loss even when the supplied incremental annotation omits it.
    harm_a describes the proposed candidate (or actual cache for no candidate).
    harm_released includes baseline harm carried through abstentions.
    """
    data = _family_rows(rows, family_ids)
    n = len(data)
    m = k = beneficial = harm_a = harm_b = harm_released = 0
    for row in data:
        if not all(type(row.get(key)) is bool for key in
                   ("emitted", "incremental_loss", "preferred", "nonredundant", "harm_a", "harm_b")):
            raise ValueError("paired decisions and labels must be explicit booleans")
        a, b, emit = row["harm_a"], row["harm_b"], row["emitted"]
        loss = row["incremental_loss"] or (a and not b)
        m += emit
        k += emit and loss
        beneficial += emit and not (a or loss) and row["preferred"] and row["nonredundant"]
        harm_a += a
        harm_b += b
        harm_released += a if emit else b
    return dict(n_families=n, m_emitted=m, k_incremental=k, n_clean_beneficial=beneficial,
                conditional_incremental_risk=k/m if m else None, population_incremental_risk=k/n,
                beneficial_clean_coverage=beneficial/n, emission_coverage=m/n,
                n_harm_a=harm_a, n_harm_b=harm_b, n_harm_released=harm_released,
                absolute_harm_a=harm_a/n, absolute_harm_b=harm_b/n, absolute_harm_released=harm_released/n)


@dataclass(frozen=True)
class FrozenPolicy:
    """The digest identifies the complete pipeline excluding this separate threshold."""
    pipeline_sha256: str
    threshold: float

    def __post_init__(self):
        if not _hash_string(self.pipeline_sha256) or not _probability(self.threshold):
            raise ValueError("policy requires a pipeline SHA-256 and threshold in [0, 1]")


@dataclass(frozen=True)
class CertificationPlan:
    holdout_id: str
    family_ids: tuple[str, ...]
    policies: tuple[FrozenPolicy, ...]
    method: str = "fixed"
    target_risk: float = 0.05
    delta: float = 0.05

    def __post_init__(self):
        if type(self.family_ids) is not tuple or type(self.policies) is not tuple:
            raise ValueError("freeze family IDs and policies as tuples")
        _manifest(self.family_ids)
        _interior(self.target_risk)
        _interior(self.delta)
        if (not isinstance(self.holdout_id, str) or not self.holdout_id.strip() or
            not self.policies or any(type(p) is not FrozenPolicy for p in self.policies) or
            len(set(self.policies)) != len(self.policies) or self.method not in
            ("fixed", "fixed_sequence", "bonferroni") or (self.method == "fixed" and len(self.policies) != 1)):
            raise ValueError("invalid frozen hypothesis plan")
        if len({p.pipeline_sha256 for p in self.policies}) != 1:
            raise ValueError("this plan compares prespecified thresholds for one scoring pipeline")

    @property
    def sha256(self):
        return _json_hash(dict(scorer_version=SCORER_VERSION, **asdict(self)))


class CertificationRegistry:
    """Custodian-owned preregistration database for one independent sampling universe.

    Register before granting access to labels. Keep the file under independent
    custody and use stable family IDs. Copies, rewinds, relabeled families and
    prior access to outcomes outside this API are outside the registry's reach.
    A durable file is required for deployment; ':memory:' supports diagnostics.
    """

    def __init__(self, path: str | os.PathLike):
        path = os.fspath(path)
        if not isinstance(path, str) or not path:
            raise ValueError("provide a persistent database path or ':memory:'")
        self._lock = Lock()
        self._connection = sqlite3.connect(path, check_same_thread=False, timeout=30)
        try:
            self._connection.execute("PRAGMA foreign_keys=ON")
            self._connection.execute("PRAGMA synchronous=FULL")
            with self._transaction() as db:
                db.execute("""CREATE TABLE IF NOT EXISTS vceg_registry (
                           singleton INTEGER PRIMARY KEY CHECK(singleton = 1), registry_id TEXT NOT NULL)""")
                db.execute("INSERT OR IGNORE INTO vceg_registry VALUES(1, ?)", (uuid.uuid4().hex,))
                self._id = db.execute("SELECT registry_id FROM vceg_registry WHERE singleton=1").fetchone()[0]
                db.execute("""CREATE TABLE IF NOT EXISTS vceg_plans (
                           holdout_id TEXT PRIMARY KEY, plan_sha256 TEXT UNIQUE NOT NULL,
                           frozen_plan TEXT NOT NULL, registered_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                           consumed_utc TEXT)""")
                db.execute("""CREATE TABLE IF NOT EXISTS vceg_family_reservations (
                           family_id TEXT PRIMARY KEY,
                           holdout_id TEXT NOT NULL REFERENCES vceg_plans(holdout_id))""")
                has_file = bool(db.execute("PRAGMA database_list").fetchone()[2])
                self._scope = "sqlite_registry" if has_file else "memory_registry"
        except BaseException:
            self._connection.close()
            raise

    @contextmanager
    def _transaction(self):
        with self._lock, self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            yield self._connection

    def register(self, plan: CertificationPlan) -> str:
        """Reserve this exact plan and all families atomically before adjudication."""
        if type(plan) is not CertificationPlan:
            raise ValueError("expected a frozen certification plan")
        frozen = dict(scorer_version=SCORER_VERSION, **asdict(plan))
        digest = _json_hash(frozen)
        try:
            with self._transaction() as db:
                db.execute("""INSERT INTO vceg_plans(holdout_id, plan_sha256, frozen_plan)
                           VALUES(?, ?, ?)""", (plan.holdout_id, digest, json.dumps(frozen, ensure_ascii=False)))
                db.executemany("INSERT INTO vceg_family_reservations VALUES(?, ?)",
                               ((fid, plan.holdout_id) for fid in plan.family_ids))
        except sqlite3.IntegrityError as exc:
            raise ValueError("holdout name, plan or family was previously registered") from exc
        return digest

    def consume(self, plan: CertificationPlan) -> dict:
        """Irreversibly reserve the one evaluation, even if later row validation fails."""
        if type(plan) is not CertificationPlan:
            raise ValueError("expected a frozen certification plan")
        digest = plan.sha256
        with self._transaction() as db:
            cursor = db.execute("""UPDATE vceg_plans SET consumed_utc=CURRENT_TIMESTAMP
                                WHERE holdout_id=? AND plan_sha256=? AND consumed_utc IS NULL""",
                                (plan.holdout_id, digest))
            if cursor.rowcount != 1:
                raise ValueError("plan is unregistered, changed or already consumed")
        return dict(scope=self._scope, registry_id=self._id, plan_sha256=digest)

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()


_used_holdouts = set()
_used_families = set()
_registry_lock = Lock()


def _reserve(plan, registry):
    with _registry_lock:
        if plan.holdout_id in _used_holdouts or not _used_families.isdisjoint(plan.family_ids):
            raise ValueError("this holdout or an overlapping family has already been evaluated")
        if registry is None:
            registration = dict(scope="process_local", registry_id=None, plan_sha256=plan.sha256)
        elif type(registry) is CertificationRegistry:
            registration = registry.consume(plan)
        else:
            raise ValueError("expected a CertificationRegistry")
        _used_holdouts.add(plan.holdout_id)
        _used_families.update(plan.family_ids)
    return registration


def _evaluate(plan, rows, method, registry):
    if type(plan) is not CertificationPlan or plan.method != method:
        raise ValueError("use the predeclared inference method")
    registration = _reserve(plan, registry)
    data = _family_rows(rows, plan.family_ids)
    plan_hash = plan.sha256
    for row in data:
        if (row.get("plan_sha256") != plan_hash or type(row.get("eligible")) is not bool or
                not _probability(row.get("score"))):
            raise ValueError("each scored observation must carry the frozen plan digest")
        if not all(type(row.get(key)) is bool for key in
                   ("incremental_loss", "preferred", "nonredundant", "harm_a", "harm_b")):
            raise ValueError("incomplete independent paired adjudication")
    history, certificates = [], []
    for i, policy in enumerate(plan.policies):
        outcomes = [dict(row, emitted=(row["eligible"] and row["score"] > 0 and
                                       row["score"] >= policy.threshold)) for row in data]
        stats = compute_three_estimands(outcomes, family_ids=plan.family_ids)
        m, k = stats["m_emitted"], stats["k_incremental"]
        K = len(plan.policies) if method == "bonferroni" else 1
        upper = bonferroni_ltt_bound(k, m, K=K, delta=plan.delta)
        certified = m > 0 and upper <= plan.target_risk
        history.append(dict(policy_index=i, m=m, k=k, upper=upper, certified=certified))
        cert = dict(scorer_version=SCORER_VERSION, plan=asdict(plan), plan_sha256=plan_hash,
                    registration=dict(registration),
                    policy_index=i, threshold=policy.threshold, pipeline_sha256=policy.pipeline_sha256,
                    estimands=stats, conditional_upper=upper, certified=certified, tests=list(history))
        cert["certificate_sha256"] = _json_hash(cert)
        certificates.append(cert)
        if method == "fixed_sequence" and not certified:
            break
    passing = [c for c in certificates if c["certified"]]
    # Highest emission coverage among valid policies; prespecified order breaks ties.
    selected = max(passing, key=lambda c: c["estimands"]["m_emitted"], default=None)
    return {"certificates": certificates, "selected_certificate": selected}


def certify_fixed_policy(plan: CertificationPlan, rows: Iterable[Mapping], *,
                         registry: CertificationRegistry | None = None) -> dict:
    """Run a single frozen selector once on its complete registered holdout."""
    return _evaluate(plan, rows, "fixed", registry)["certificates"][0]


def fixed_sequence_calibrate(plan: CertificationPlan, rows: Iterable[Mapping], *,
                             registry: CertificationRegistry | None = None) -> dict:
    """Test in registered order at delta; stop permanently at the first non-rejection.

    Familywise validity concerns rejection at the registered target risk. The
    pointwise upper values printed along the path are not simultaneous intervals.
    """
    return _evaluate(plan, rows, "fixed_sequence", registry)


def bonferroni_calibrate(plan: CertificationPlan, rows: Iterable[Mapping], *,
                         registry: CertificationRegistry | None = None) -> dict:
    """Simultaneously test all prespecified thresholds at delta / K."""
    return _evaluate(plan, rows, "bonferroni", registry)


def _authorized_certificate(cert, pipeline_hash, pinned_hash):
    if not isinstance(cert, Mapping) or not _hash_string(pinned_hash) or not _hash_string(pipeline_hash):
        return False
    if (cert.get("certified") is not True or cert.get("pipeline_sha256") != pipeline_hash or
            cert.get("scorer_version") != SCORER_VERSION or cert.get("certificate_sha256") != pinned_hash or
            _json_hash({k:v for k,v in cert.items() if k != "certificate_sha256"}) != pinned_hash):
        return False
    registration = cert.get("registration")
    if (not isinstance(registration, Mapping) or registration.get("scope") != "sqlite_registry" or
            not isinstance(registration.get("registry_id"), str) or
            not re.fullmatch(r"[0-9a-f]{32}", registration["registry_id"]) or
            registration.get("plan_sha256") != cert.get("plan_sha256")):
        return False
    raw = cert["plan"]
    plan = CertificationPlan(raw["holdout_id"], tuple(raw["family_ids"]),
                             tuple(FrozenPolicy(**p) for p in raw["policies"]), raw["method"],
                             raw["target_risk"], raw["delta"])
    index = cert["policy_index"]
    if (type(index) is not int or not 0 <= index < len(plan.policies) or
            cert["plan_sha256"] != plan.sha256 or
            plan.policies[index] != FrozenPolicy(pipeline_hash, cert["threshold"])):
        return False
    tests = cert["tests"]
    if len(tests) != index+1:
        return False
    K = len(plan.policies) if plan.method == "bonferroni" else 1
    for i, test in enumerate(tests):
        m, k = test["m"], test["k"]
        if test["policy_index"] != i or m > len(plan.family_ids):
            return False
        upper = bonferroni_ltt_bound(k, m, K=K, delta=plan.delta)
        passed = m > 0 and upper <= plan.target_risk
        if test["upper"] != upper or test["certified"] is not passed:
            return False
        if plan.method == "fixed_sequence" and not passed:
            return False
    stats = cert["estimands"]
    return (tests[-1]["certified"] is True and cert["conditional_upper"] == tests[-1]["upper"] and
            stats["n_families"] == len(plan.family_ids) and stats["m_emitted"] == tests[-1]["m"] and
            stats["k_incremental"] == tests[-1]["k"])


def release_with_v3_gate(cached_b: str | bytes, candidate_a: str | bytes, no_history_rewrite_r: str,
                         transfer_cert_dict: Mapping, work_left_dict: Mapping, script, ledger, receipt,
                         policy_certificate: Mapping, *, pipeline_sha256: str, certificate_sha256: str) -> bytes:
    """Return certified replacement bytes or the exact supplied cache on any rejection."""
    baseline = cached_b.encode("utf-8") if isinstance(cached_b, str) else cached_b
    if not isinstance(baseline, bytes):
        raise TypeError("cached_b must be UTF-8 text or bytes")
    try:
        b = baseline.decode("utf-8")
        a = candidate_a.decode("utf-8") if isinstance(candidate_a, bytes) else candidate_a
        if not isinstance(a, str) or b == a:
            return baseline
        # Check and release from the same snapshot. A caller may reuse its
        # mutable Gate 1 packet for another candidate on a different thread.
        packet = dict(certificate=policy_certificate, transfer=transfer_cert_dict, work=work_left_dict,
                      script=script if isinstance(script, Mapping) else script.to_dict(),
                      receipt=receipt if isinstance(receipt, Mapping) else receipt.to_dict())
        packet = json.loads(json.dumps(packet, ensure_ascii=False, allow_nan=False, default=_mapping_to_json))
        policy_certificate = packet["certificate"]
        transfer_cert_dict, work_left_dict = packet["transfer"], packet["work"]
        script, receipt = packet["script"], packet["receipt"]
        if not _authorized_certificate(policy_certificate, pipeline_sha256, certificate_sha256):
            return baseline
        if transfer_cert_dict.get("target_sha256") != _digest(ledger.target_stem):
            return baseline
        if not verify_edit_receipt(b, a, script, ledger, work_left_dict, receipt):
            return baseline
        score = score_marginal_value(a, b, no_history_rewrite_r, transfer_cert_dict, work_left_dict,
                                     receipt["whole_text_audit"])
        if score["eligible"] and score["score"] >= policy_certificate["threshold"]:
            return a.encode("utf-8")
    except (AttributeError, IndexError, KeyError, OverflowError, TypeError, UnicodeError, ValueError, RuntimeError):
        return baseline
    return baseline
