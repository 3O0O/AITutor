"""Pre-verification features of a *committed* prefix and one proposed utterance."""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter, defaultdict
from typing import TYPE_CHECKING, Mapping

import numpy as np
from sklearn.preprocessing import StandardScaler, normalize

from v2_overnight.schemas import FEATURE_SCHEMA_VERSION, HORIZON

if TYPE_CHECKING:
    from v2_overnight.provenance_ledger import ProvenanceLedger


NGRAM_DIM = 256
OBSERVER_KEYS = (
    "u_pre_hinf", "u_post_hinf", "delta_u_hinf",
    "u_pre_h1", "u_post_h1", "delta_u_h1",
)
_WORD = re.compile(r"\w+|[^\w\s]")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_QUESTION = re.compile(r"\b(?:what|why|how|which|where|can|could|would|do|does)\b", re.I)
_OPERATION = re.compile(r"\b(?:add|subtract|multiply|divide|times|minus|plus|total|sum|difference)\b", re.I)
_SEQUENCE = re.compile(r"\b(?:first|then|next|finally|after|before|step)\b", re.I)
_UNCERTAIN = re.compile(r"\b(?:unsure|confused|stuck|guess|maybe|help|don['’]t know)\b", re.I)


def _get(obj, key, default=None):
    return obj.get(key, default) if isinstance(obj, Mapping) else getattr(obj, key, default)


def _hashed_ngrams(text: str, tokens: list[str], hash_dim: int) -> list[float]:
    """Signed feature hashing. Character grams retain case, spaces and punctuation."""
    if type(hash_dim) is not int or hash_dim <= 0:
        raise ValueError("hash_dim must be a positive integer")
    terms = Counter("w1:" + word for word in tokens)
    terms.update("w2:" + left + "\0" + right for left, right in zip(tokens, tokens[1:]))
    padded = " " + text + " "
    for size in (3, 4, 5):
        terms.update("c:" + padded[i:i + size] for i in range(len(padded) - size + 1))
    bins = [0] * hash_dim
    for term, count in terms.items():
        digest = hashlib.blake2b(term.encode("utf-8"), digest_size=8, person=b"v2-ngrams")
        index = int.from_bytes(digest.digest(), "little")
        bins[index % hash_dim] += -count if index >> 63 else count
    norm = math.sqrt(sum(value * value for value in bins)) or 1.0
    return [value / norm if value else 0.0 for value in bins]


def _overlap(a, b):
    return len(a & b) / max(1, len(a | b))


def extract_cheap_features(
    ledger: ProvenanceLedger,
    candidate_text: str,
    observer_obs: dict | None = None,
    remaining_turns: int = HORIZON,
    *,
    include_ngrams: bool = True,
    hash_dim: int = NGRAM_DIM,
) -> dict:
    """Use only public prefix state and surface features available before verification.

    The six observer scores are all-or-none. No action labels, review objects or
    candidate evidence records are accepted by this function. Training rows
    can carry both feature sets for fold selection. Scalar inference can skip
    the hashing work entirely.
    """
    student, tutor = [], []
    for msg in _get(ledger, "messages", ()):
        role = str(_get(msg, "role", "")).lower()
        text = str(_get(msg, "text", _get(msg, "content", "")))
        if role in ("student", "user"):
            student.append(text)
        elif role in ("tutor", "assistant"):
            tutor.append(text)
    problem = str(_get(ledger, "problem", ""))
    last_student = student[-1] if student else ""
    last_tutor = tutor[-1] if tutor else ""
    prefix = "\n".join([problem, *student, *tutor])
    student_numbers = set(_NUMBER.findall(last_student))
    student_words = set(_WORD.findall(last_student.casefold()))
    tutor_words = set(_WORD.findall(last_tutor.casefold()))
    problem_words = set(_WORD.findall(problem.casefold()))
    words = _WORD.findall(candidate_text.casefold())
    numbers = _NUMBER.findall(candidate_text)
    word_set, num_set = set(words), set(numbers)
    questions = candidate_text.count("?") + candidate_text.count("？")
    operations = len(_OPERATION.findall(candidate_text))
    unsure = bool(_UNCERTAIN.search(last_student))
    remaining = int(remaining_turns)
    if remaining < 0:
        raise ValueError("remaining_turns must be nonnegative")
    # Count only surviving verified nodes. Neither proposed labels nor the
    # private inventory, source identifiers or values enter the vectorizer.
    available = _get(ledger, "available", ())
    student_nodes = [q for q in available if _get(q, "speaker") == "student"]
    math_error = _get(ledger, "has_student_math_error")
    if math_error is None and callable(getattr(ledger, "summary_dict", None)):
        math_error = ledger.summary_dict().get("has_student_math_error")
    features = {
        "problem_chars": len(problem),
        "problem_numbers": len(_NUMBER.findall(problem)),
        "prefix_chars": len(prefix),
        # Before a tutor action, student_turns always equals tutor_turns + 1.
        "has_student_math_error": int(bool(math_error)),
        "tutor_turns": len(tutor),
        "student_chars": len(last_student),
        "student_numbers": len(student_numbers),
        "student_equals": last_student.count("="),
        "student_unsure": int(unsure),
        "student_questions": last_student.count("?"),
        "tutor_chars": len(last_tutor),
        "student_claim_count": len(student_nodes),
        "tutor_claim_count": sum(_get(q, "speaker") == "tutor" for q in available),
        "assisted_count": sum(bool(_get(q, "tutor_exposure_ancestry")) for q in student_nodes),
        "assumption_count": sum(bool(_get(q, "assumption_ancestry")) for q in available),
        "quarantine_count": len(_get(ledger, "quarantine", ())),
        "plan_student_independent": int(bool(_get(ledger, "plan_student_independent"))),
        "result_student_independent": int(bool(_get(ledger, "result_student_independent"))),
        "plan_public": int(bool(_get(ledger, "plan_public"))),
        "result_public": int(bool(_get(ledger, "result_public"))),
        "remaining_turns": remaining,
        "last_turn": int(remaining == 1),
        "student_length_change": len(last_student) - (len(student[-2]) if len(student) > 1 else 0),
        "action_chars": len(candidate_text),
        "action_tokens": len(words),
        "action_unique_fraction": len(word_set) / max(1, len(words)),
        "action_numbers": len(numbers),
        "action_unique_numbers": len(num_set),
        "action_digits": sum(ch.isdigit() for ch in candidate_text),
        "action_equals": candidate_text.count("="),
        "action_operators": len(re.findall(r"[+*/×÷−-]", candidate_text)),
        "action_questions": questions,
        "action_question_words": len(_QUESTION.findall(candidate_text)),
        "action_operations": operations,
        "action_sequence_words": len(_SEQUENCE.findall(candidate_text)),
        "action_lines": 1 + candidate_text.count("\n"),
        "action_sentences": len(re.findall(r"[.!?。？！]+", candidate_text)),
        "action_ends_question": int(candidate_text.rstrip().endswith(("?", "？"))),
        "action_encouragement": int(bool(word_set & {"great", "good", "nice", "right", "well"})),
        "action_invitation": int(bool(word_set & {"try", "explain", "describe", "think", "check"})),
        "student_overlap": _overlap(word_set, student_words),
        "tutor_overlap": _overlap(word_set, tutor_words),
        "problem_overlap": _overlap(word_set, problem_words),
        "repeated_tutor": int(candidate_text in tutor),
        "shared_student_numbers": len(num_set & student_numbers),
        "new_numbers": len(num_set.difference(_NUMBER.findall(prefix))),
        "new_words": len(word_set - problem_words - student_words - tutor_words),
        "questions_when_unsure": questions * int(unsure),
        "operations_per_turn_left": operations / max(1, remaining),
        "relative_length": len(candidate_text) / max(1, len(last_student)),
    }
    if include_ngrams:
        features["ngrams"] = _hashed_ngrams(candidate_text, words, hash_dim)
    if observer_obs is not None:
        for name in OBSERVER_KEYS:
            value = float(observer_obs[name])
            if not math.isfinite(value):
                raise ValueError(f"Non-finite observer score {name}")
            features[name] = value
    return features


def _indices(groups, n):
    by_group = defaultdict(list)
    for i, key in enumerate(groups):
        by_group[key].append(i)
    if sum(map(len, by_group.values())) != n:
        raise ValueError("Expected one prefix key per row")
    return by_group.values()


def within_prefix_variance(X_groups, groups=None) -> float:
    """Mean within-prefix trace variance, with equal weight for each prefix.

    Pass either a mapping/sequence of candidate matrices or (X, prefix_ids).
    Deduplicate texts first. Singletons provide no comparison and are skipped.
    """
    if groups is not None:
        X = np.asarray(X_groups)
        matrices = (X[idx] for idx in _indices(groups, len(X)))
    elif isinstance(X_groups, Mapping):
        matrices = X_groups.values()
    elif isinstance(X_groups, np.ndarray) and X_groups.ndim == 2:
        matrices = [X_groups]
    else:
        matrices = X_groups
    variances = []
    for matrix in matrices:
        block = np.asarray(matrix, dtype=float)
        if block.ndim != 2 or not np.isfinite(block).all():
            raise ValueError("Expected finite candidate matrices")
        if len(block) > 1:
            variance = float(block.var(axis=0).sum())
            if not 0 < variance < math.inf or np.all(block == block[0]):
                raise ValueError("Zero within-prefix variance for distinct candidates")
            variances.append(variance)
    if not variances:
        raise ValueError("Action variance requires at least one multi-candidate prefix")
    return float(np.mean(variances))


def action_shuffle_control(X, groups, seed=20261223):
    """Break action/label pairing via a reproducible cycle within each prefix."""
    matrix = np.asarray(X)
    result = matrix.copy()
    rng = np.random.default_rng(seed)
    for indices in _indices(groups, len(matrix)):
        if len(indices) > 1:
            order = rng.permutation(indices)
            result[order] = matrix[np.roll(order, 1)]
    return result


def within_prefix_shuffles(X, groups, n_permutations=32, seed=20261223):
    """Yield distinct, nonidentity row permutations within committed prefixes.

    Unlike a mandatory cycle in each prefix, ordinary permutations allow a
    mix of swaps and unchanged pairs when most groups have only two rows.
    Singleton prefixes stay fixed. A small bank can exhaust its permutations.
    """
    if type(n_permutations) is not int or n_permutations < 1:
        raise ValueError("Expected a positive number of permutations")
    matrix = np.asarray(X)
    blocks = [idx for idx in _indices(groups, len(matrix)) if len(idx) > 1]
    identity = np.arange(len(matrix))
    seen = {identity.tobytes()}
    rng = np.random.default_rng(seed)
    # Cap the product once we know there are enough distinct assignments.
    space = 1
    for block in blocks:
        for i in range(2, len(block) + 1):
            space *= i
            if space > n_permutations:
                break
        if space > n_permutations:
            break
    target = min(space - 1, n_permutations)
    while len(seen) <= target:
        order = identity.copy()
        for idx in blocks:
            order[idx] = rng.permutation(idx)
        key = order.tobytes()
        if key not in seen:
            seen.add(key)
            yield matrix[order]


class CheapFeatureVectorizer:
    """Standardize fold-training scalars. Optional signed hashes get row L2 scaling only."""

    within_prefix_variance = staticmethod(within_prefix_variance)
    action_shuffle_control = staticmethod(action_shuffle_control)

    def __init__(self, include_ngrams: bool = False, hash_dim: int = NGRAM_DIM):
        if type(include_ngrams) is not bool:
            raise ValueError("include_ngrams must be a boolean")
        if type(hash_dim) is not int or hash_dim <= 0:
            raise ValueError("hash_dim must be a positive integer")
        self.include_ngrams = include_ngrams
        self.hash_dim = hash_dim
        self.ngram_dim_ = hash_dim if include_ngrams else 0

    @property
    def _scaled_names(self):
        return [*self.scalar_names_, *self.observer_names_]

    def _matrix(self, rows):
        names = self._scaled_names
        fields = set(names)
        k = len(names)
        result = np.empty((len(rows), k + self.ngram_dim_))
        for i, row in enumerate(rows):
            if fields != row.keys() - {"ngrams"}:
                raise ValueError("Feature layout changed between rows or splits")
            result[i, :k] = [row[key] for key in names]
            if self.ngram_dim_:
                grams = np.asarray(row.get("ngrams"), dtype=float)
                if grams.shape != (self.ngram_dim_,):
                    raise ValueError("Wrong n-gram dimension")
                result[i, k:] = grams
        if not np.isfinite(result).all():
            raise ValueError("Features must be finite")
        return result

    def fit(self, rows):
        if not len(rows):
            raise ValueError("Empty training split")
        keys = set(rows[0])
        if keys.intersection(OBSERVER_KEYS) and not keys.issuperset(OBSERVER_KEYS):
            raise ValueError("Observer features must be supplied together")
        self.scalar_names_ = sorted(keys.difference(OBSERVER_KEYS, {"ngrams"}))
        self.observer_names_ = OBSERVER_KEYS if keys.issuperset(OBSERVER_KEYS) else ()
        matrix = self._matrix(rows)
        self.scaler_ = StandardScaler().fit(matrix[:, :len(self._scaled_names)])
        return self

    def transform(self, rows):
        matrix = self._matrix(rows)
        if len(matrix):
            k = len(self._scaled_names)
            matrix[:, :k] = self.scaler_.transform(matrix[:, :k], copy=False)
            if self.ngram_dim_:
                matrix[:, k:] = normalize(matrix[:, k:], norm="l2", copy=False)
        return matrix

    def fit_transform(self, rows):
        return self.fit(rows).transform(rows)

    def to_dict(self):
        return {
            "feature_schema_version": FEATURE_SCHEMA_VERSION,
            "scalar_names": self.scalar_names_, "observer": bool(self.observer_names_),
            "include_ngrams": self.include_ngrams, "hash_dim": self.hash_dim,
            "ngram_dim": self.ngram_dim_,
            "mean": self.scaler_.mean_.tolist(), "scale": self.scaler_.scale_.tolist(),
        }

    @classmethod
    def from_dict(cls, state):
        if state.get("feature_schema_version") != FEATURE_SCHEMA_VERSION:
            raise ValueError("Incompatible feature schema")
        obj = cls(state["include_ngrams"], state["hash_dim"])
        obj.scalar_names_ = list(state["scalar_names"])
        obj.observer_names_ = OBSERVER_KEYS if state["observer"] else ()
        n = len(obj._scaled_names)
        if (state["ngram_dim"] != obj.ngram_dim_ or n <= 0
                or len(set(obj._scaled_names)) != n or "ngrams" in obj.scalar_names_):
            raise ValueError("Invalid feature dimensions")
        scaler = obj.scaler_ = StandardScaler()
        scaler.n_features_in_ = n
        scaler.mean_ = np.asarray(state["mean"], dtype=float)
        scaler.scale_ = np.asarray(state["scale"], dtype=float)
        for array in (scaler.mean_, scaler.scale_):
            if array.shape != (n,) or not np.isfinite(array).all():
                raise ValueError("Invalid scaler state")
        if np.any(scaler.scale_ <= 0):
            raise ValueError("Invalid scales")
        return obj


FeatureVectorizer = CheapFeatureVectorizer
