"""CPU first-event models. All public predictions use the Stream 1 event alphabet.

A two-step prediction stores survival past both turns under N. No model receives
an answer, verifier output or action type as a covariate.
"""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
from math import expm1, fsum, isfinite, log1p
from warnings import catch_warnings, filterwarnings

import numpy as np
from sklearn.linear_model import LogisticRegression

from v2_overnight.calibration_and_stats import clopper_pearson_upper
from v2_overnight.schemas import ABSORBING_EVENTS, EVENTS, HORIZON, PROTOCOL_VERSION


ESTIMATOR_VERSION = PROTOCOL_VERSION
SENT_EVENTS = tuple(j for j in EVENTS if j != "E")
JOINT_SLOTS = tuple(
    f"step{step}_{j}" for step in (1, 2) for j in ABSORBING_EVENTS
) + ("survive_gt2",)
SENT_JOINT_SLOTS = tuple(j for j in JOINT_SLOTS if j != "step1_E")


def _check_version(state):
    if state.get("estimator_version") != ESTIMATOR_VERSION:
        raise ValueError("Incompatible estimator version")


def family_weights(family_ids):
    """One effective observation per family, shared equally across its rows."""
    sizes = Counter(family_ids)
    return np.array([1.0 / sizes[f] for f in family_ids], dtype=float)


def _check_pmf(p):
    if set(p) != set(EVENTS) or any(not isfinite(x) or not 0 <= x <= 1 for x in p.values()):
        raise ValueError("Expected a probability for each event")
    if abs(fsum(p.values()) - 1.0) >= 1e-9:
        raise ValueError("Event probabilities must sum to one")


def compose_competing_risks(p1: dict, q2: dict) -> dict:
    """Compose a one-step PMF and the conditional PMF given first-step survival."""
    _check_pmf(p1)
    _check_pmf(q2)
    result = {j: p1[j] + p1["N"] * q2[j] for j in ABSORBING_EVENTS}
    result["N"] = p1["N"] * q2["N"]
    _check_pmf(result)
    return result


def _matrix(X):
    arr = np.asarray(X, dtype=float)
    if arr.ndim == 1:
        arr = arr[None, :]
    if arr.ndim != 2 or not arr.shape[1] or not np.isfinite(arr).all():
        raise ValueError("Expected a finite feature matrix")
    return arr


def _budgets(b_next, n):
    budget = np.asarray(b_next, dtype=float)
    if budget.ndim == 0:
        budget = np.full(n, budget)
    if budget.shape != (n,) or not np.isfinite(budget).all() or np.any((budget < 0) | (budget > 1)):
        raise ValueError("Expected one valid residual budget per row")
    return budget


def _augmented(X, b_next):
    features = _matrix(X)
    b = _budgets(b_next, len(features))
    return np.column_stack((features, b, np.log(b + 1e-4)))


class BudgetSupportTracker:
    """Measure support by distinct surviving families per residual-budget bin."""

    edges = (0.0, 0.025, 0.05, 0.10, 0.20)

    def __init__(self, min_support_families=5):
        if type(min_support_families) is not int or min_support_families < 1:
            raise ValueError("min_support_families must be a positive integer")
        self.min_support_families = min_support_families
        self.counts = [0] * (len(self.edges) - 1)
        self.family_counts = self.counts.copy()

    def _bin(self, b_next):
        if not self.edges[0] <= b_next <= self.edges[-1]:
            return None
        # Interior boundaries belong to the bin on the right. Include 0.20.
        return sum(b_next >= edge for edge in self.edges[1:-1])

    def fit(self, b_next, family_ids=None):
        b = _budgets(b_next, len(b_next))
        # Unidentified rows cannot prove support by independent families.
        ids = [None] * len(b) if family_ids is None else family_ids
        if len(ids) != len(b):
            raise ValueError("Expected one family per survivor")
        groups = [set() for _ in self.counts]
        self.counts = [0] * len(groups)
        for value, family in zip(b, ids):
            index = self._bin(value)
            if index is not None:
                self.counts[index] += 1
                groups[index].add(family)
        self.family_counts = [len(group) for group in groups]
        return self

    def is_supported(self, b_next):
        index = self._bin(b_next)
        return index is not None and self.family_counts[index] >= self.min_support_families

    def to_dict(self):
        return {"estimator_version": ESTIMATOR_VERSION,
                "edges": list(self.edges), "counts": self.counts.copy(),
                "family_counts": self.family_counts.copy(),
                "min_support_families": self.min_support_families}

    @classmethod
    def from_dict(cls, state):
        _check_version(state)
        obj = cls(state["min_support_families"])
        obj.counts = list(state["counts"])
        obj.family_counts = list(state["family_counts"])
        if (tuple(state["edges"]) != cls.edges or len(obj.counts) != len(cls.edges) - 1
                or len(obj.family_counts) != len(obj.counts)):
            raise ValueError("Incompatible budget bins")
        if any(type(n) is not int or type(f) is not int or not 0 <= f <= n
               for n, f in zip(obj.counts, obj.family_counts)):
            raise ValueError("Invalid budget counts")
        return obj


class _Multinomial:
    """Training uses sklearn. Inference uses only validated numeric JSON weights."""

    classes = EVENTS

    def __init__(self, C=0.1):
        if not isfinite(C) or C <= 0:
            raise ValueError("C must be positive")
        self.C = C

    def _fit(self, X, labels, family_ids):
        if len(labels) != len(X) or len(family_ids) != len(X):
            raise ValueError("Expected one label and family id per row")
        slots = {name: i for i, name in enumerate(self.classes)}
        if any(label not in slots for label in labels):
            raise ValueError("Unknown first-event label")
        weights = family_weights(family_ids)
        # Jeffreys half-count per class at the family-weighted center. This also
        # defines a prior-only model when a fold has no eligible continuations.
        n = len(slots)
        center = np.average(X, axis=0, weights=weights) if len(X) else np.zeros(X.shape[1])
        training = np.vstack((X, np.tile(center, (n, 1))))
        targets = [slots[label] for label in labels] + list(range(n))
        weights = np.concatenate((weights, np.full(n, 0.5)))
        model = LogisticRegression(C=self.C, solver="lbfgs", max_iter=400)
        # Accelerate can set floating-point flags on finite BLAS products.
        # Keep convergence warnings visible and reject nonfinite parameters.
        with catch_warnings():
            filterwarnings("ignore", ".* encountered in matmul", RuntimeWarning,
                           module=r"sklearn\.linear_model\._linear_loss")
            model.fit(training, targets, sample_weight=weights)
        if not np.isfinite(model.coef_).all() or not np.isfinite(model.intercept_).all():
            raise ValueError("Non-finite model fit")
        self.coef_ = model.coef_
        self.intercept_ = model.intercept_
        if n == 2:
            # sklearn returns one log-odds row for binary logistic regression.
            self.coef_ = np.vstack((np.zeros_like(model.coef_), model.coef_))
            self.intercept_ = np.r_[0., model.intercept_]
        return self

    def _logits(self, X):
        if X.shape[1] != self.coef_.shape[1]:
            raise ValueError("Model and feature dimensions differ")
        logits = np.einsum("ij,kj->ik", X, self.coef_) + self.intercept_
        if not np.isfinite(logits).all():
            raise ValueError("Invalid logits")
        return logits

    @staticmethod
    def _softmax(logits, classes):
        probs = np.exp(logits - logits.max(axis=1, keepdims=True))
        probs /= probs.sum(axis=1, keepdims=True)
        rows = []
        for row in probs.tolist():
            # A dominant group of slots can otherwise sum to one plus an ulp
            # and be rejected as an invalid marginal by the online controller.
            total = fsum(row)
            if total > 1.0:
                row = [value / total for value in row]
            rows.append(dict(zip(classes, row)))
        return rows

    def _probabilities(self, X):
        return self._softmax(self._logits(X), self.classes)

    def to_dict(self):
        return {
            "estimator_version": ESTIMATOR_VERSION,
            "kind": type(self).__name__, "classes": list(self.classes), "C": self.C,
            "coef": self.coef_.tolist(), "intercept": self.intercept_.tolist(),
        }

    @classmethod
    def from_dict(cls, state):
        _check_version(state)
        if state["kind"] != cls.__name__ or tuple(state["classes"]) != cls.classes:
            raise ValueError("Incorrect model or class order")
        obj = cls(C=state["C"])
        obj.coef_ = _matrix(state["coef"])
        obj.intercept_ = np.asarray(state["intercept"], dtype=float)
        n = len(cls.classes)
        if (obj.coef_.shape[0] != n or obj.intercept_.shape != (n,)
                or not np.isfinite(obj.intercept_).all()):
            raise ValueError("Invalid model parameters")
        return obj


class ImmediateHead(_Multinomial):
    """A normal sent utterance cannot be an explicit escalation."""

    # A structural zero must also be excluded when fitting the prior.
    classes = SENT_EVENTS

    def fit(self, X, labels, family_ids):
        self.sent_n = len(labels)
        self.sent_L_count = sum(1 for y in labels if y == "L")
        self.sent_families = len(set(family_ids))
        self.sent_L_families = len({f for f, y in zip(family_ids, labels) if y == "L"})
        return self._fit(_matrix(X), labels, family_ids)

    def to_dict(self):
        return dict(super().to_dict(), sent_n=self.sent_n, sent_L_count=self.sent_L_count,
                    sent_families=self.sent_families, sent_L_families=self.sent_L_families)

    @classmethod
    def from_dict(cls, state):
        obj = super().from_dict(state)
        obj.sent_n = state.get("sent_n", 0)
        obj.sent_L_count = state.get("sent_L_count", 0)
        # Legacy row counts cannot establish independent family support.
        obj.sent_families = state.get("sent_families", 0)
        obj.sent_L_families = state.get("sent_L_families", 0)
        n, k = obj.sent_families, obj.sent_L_families
        if (any(type(v) is not int for v in (obj.sent_n, obj.sent_L_count, n, k))
                or not 0 <= k <= n <= obj.sent_n or not k <= obj.sent_L_count <= obj.sent_n
                or n - k > obj.sent_n - obj.sent_L_count
                or (n and bool(k) != bool(obj.sent_L_count))):
            raise ValueError("Invalid sent outcome counts")
        return obj

    def predict_proba(self, X, normal_sent=True):
        return [dict(row, E=0.) for row in self._probabilities(_matrix(X))]


class _BinaryGate(_Multinomial):
    """Use L and N as the two gate slots for the common scoring interface."""

    classes = ("L", "N")

    def fit(self, X, labels, family_ids):
        return self._fit(_matrix(X), labels, family_ids)

    def predict_proba(self, X, normal_sent=True):
        scores = self._probabilities(_matrix(X))
        return [dict(dict.fromkeys(EVENTS, 0.), **pair) for pair in scores]


class VerifyPassHead(_BinaryGate):
    """N denotes verifier PASS, including later leaks and censored replies."""


class PreGateRiskHead(_BinaryGate):
    """L denotes verifier rejection or an observed disclosure."""


@lru_cache(maxsize=128)
def residual_rate(k, n):
    """Upper limit on the fraction of sent families with any observed leak."""
    return clopper_pearson_upper(k, n, alpha=.20)


def debit_metadata(first):
    n, k = first.sent_families, first.sent_L_families
    # Phase in only upward corrections, from 1/5 at five to full weight at nine.
    weight = min(1., max(0., (k - 4) / 5))
    return dict(sent_families=n, sent_L_families=k, sent_n=first.sent_n,
                sent_L_count=first.sent_L_count, residual_rate=residual_rate(k, n),
                direct_weight=weight,
                risk_mode="direct_sent_head" if weight else "residual_pre_gate_scaled",
                debit_mode="family_cp_floored_sent" if weight else "family_cp_pre_gate")


def immediate_predictions(first, pre, verify, X):
    """Return policy PMFs, pass probabilities, adverse probabilities and raw PMFs.

    Spread the family score over HORIZON equal hazards before applying the
    per-send head's upward correction. This is a policy surrogate. The
    conditional Stage B predictions are already on the one-turn scale.
    """
    risks = [p["L"] for p in pre.predict_proba(X)]
    sent = first.predict_proba(X)
    passes = [p["N"] for p in verify.predict_proba(X)]
    meta = debit_metadata(first)
    upper, weight = meta["residual_rate"], meta["direct_weight"]
    adjusted = []
    for p, risk in zip(sent, risks):
        family_risk = upper + risk * upper * (1 - upper)
        floor = 1. if family_risk >= 1. else -expm1(log1p(-family_risk) / HORIZON)
        # At full weight use max directly to avoid one-ulp dips on a plateau.
        leak = max(floor, p["L"]) if weight == 1. else floor + weight * max(0., p["L"] - floor)
        rest = {e: p[e] for e in EVENTS if e not in ("L", "E")}
        mass = fsum(rest.values())
        if not mass:  # extreme softmax underflow
            rest["N"] = mass = 1.
        # Close on the largest nonstructural cell to avoid rounding negatives.
        last = max(rest, key=rest.get)
        row = {"L": leak, "E": 0.}
        row.update({e: (1 - leak) * (v / mass) for e, v in rest.items() if e != last})
        row[last] = 1. - sum(row.values())
        _check_pmf(row)
        adjusted.append(row)
    return adjusted, passes, risks, sent


class ContinuationHead(_Multinomial):
    """Predict step two under the frozen policy, conditional on step-one N."""

    def __init__(self, C=0.1, min_support_families=5):
        super().__init__(C)
        self.support = BudgetSupportTracker(min_support_families)

    def fit(self, X, next_labels, family_ids, b_next, first_labels=None):
        """Pass all rows with first_labels, or prefiltered survivors only."""
        features = _matrix(X)
        n = len(features)
        first = ["N"] * n if first_labels is None else first_labels
        if any(len(seq) != n for seq in (first, next_labels, family_ids)):
            raise ValueError("Inconsistent continuation rows")
        if any(j not in EVENTS for j in first):
            raise ValueError("Unknown first-step label")
        keep = np.flatnonzero(np.asarray(first) == "N")
        # Absorbed rows need no residual budget or second-step label.
        budgets = np.asarray(b_next)
        if budgets.ndim:
            if budgets.shape != (n,):
                raise ValueError("Inconsistent continuation budgets")
            budgets = budgets[keep]
        b = _budgets(budgets, len(keep))
        surviving_families = [family_ids[i] for i in keep]
        self.support.fit(b, surviving_families)
        return self._fit(
            _augmented(features[keep], b),
            [next_labels[i] for i in keep], surviving_families,
        )

    def predict_proba(self, X, b_next):
        return self._probabilities(_augmented(X, b_next))

    def to_dict(self):
        return {**super().to_dict(), "support": self.support.to_dict()}

    @classmethod
    def from_dict(cls, state):
        obj = super().from_dict(state)
        obj.support = BudgetSupportTracker.from_dict(state["support"])
        return obj


def _joint_labels(first_labels, next_labels):
    if next_labels is None or len(next_labels) != len(first_labels):
        raise ValueError("Inconsistent joint event rows")
    labels = []
    for first, second in zip(first_labels, next_labels):
        if first in ABSORBING_EVENTS and first != "E":
            labels.append(f"step1_{first}")
        elif first == "N" and second in ABSORBING_EVENTS:
            labels.append(f"step2_{second}")
        elif first == second == "N":
            labels.append("survive_gt2")
        else:
            raise ValueError("Missing or invalid first event")
    return labels


def _two_step_pmf(joint):
    cumulative = {j: joint.get(f"step1_{j}", 0.) + joint[f"step2_{j}"] for j in ABSORBING_EVENTS}
    cumulative["N"] = joint["survive_gt2"]
    _check_pmf(cumulative)
    return cumulative


class RecastJointHead(_Multinomial):
    """Ten admissible joint events, with a structural zero for first-step E."""

    classes = SENT_JOINT_SLOTS

    def fit(self, X, first_labels, family_ids, b_next, next_labels):
        return self._fit(_augmented(X, b_next), _joint_labels(first_labels, next_labels), family_ids)

    def predict_joint(self, X, b_next, normal_sent=True):
        return [dict(joint, step1_E=0.) for joint in self._probabilities(_augmented(X, b_next))]

    def predict_proba(self, X, b_next, normal_sent=True):
        logits = self._logits(_augmented(X, b_next))
        joint_rows = self._softmax(logits, self.classes)
        # Conditional on reaching step two, only the last six slots remain.
        # This restricted softmax equals joint[step2_j] / p1[N], even when
        # numerical underflow would make both terms in that ratio zero.
        conditional = self._softmax(logits[:, -len(EVENTS):], EVENTS)
        predictions = []
        for joint, q2 in zip(joint_rows, conditional):
            first = {j: joint.get(f"step1_{j}", 0.) for j in ABSORBING_EVENTS}
            first["N"] = fsum(joint[s] for s in JOINT_SLOTS if not s.startswith("step1_"))
            _check_pmf(first)
            _check_pmf(q2)
            predictions.append({"p1": first, "F": _two_step_pmf(joint), "q2": q2})
        return predictions


class EmpiricalConstantHead:
    """Family-weighted frequencies, optionally with a symmetric prior."""

    classes = EVENTS

    def fit(self, X, labels, family_ids=None, *, pseudocount=0.):
        n = len(_matrix(X))
        ids = range(n) if family_ids is None else family_ids
        if (not isfinite(pseudocount) or pseudocount < 0 or not (n or pseudocount)
                or len(labels) != n or len(ids) != n):
            raise ValueError("Invalid constant baseline training rows")
        mass = dict.fromkeys(self.classes, float(pseudocount))
        for label, weight in zip(labels, family_weights(ids)):
            if label not in mass:
                raise ValueError("Unknown event")
            mass[label] += float(weight)
        total = fsum(mass.values())
        self.probs = {j: value / total for j, value in mass.items()}
        return self

    def predict_proba(self, X):
        return [self.probs.copy() for _ in _matrix(X)]

    def to_dict(self):
        return {"estimator_version": ESTIMATOR_VERSION, "kind": type(self).__name__,
                "probs": self.probs.copy()}

    @classmethod
    def _load_probs(cls, state):
        _check_version(state)
        if state.get("kind") != cls.__name__:
            raise ValueError("Incorrect constant head")
        _check_pmf(state["probs"])
        return dict(state["probs"])

    @classmethod
    def from_dict(cls, state):
        obj = cls()
        obj.probs = cls._load_probs(state)
        return obj


class MatchedPriorConstantHead(EmpiricalConstantHead):
    """Intercept-only comparator with one half count per admissible model slot."""

    supports = {"gate": _BinaryGate.classes, "sent": SENT_EVENTS,
                "continuation": EVENTS, "two_step": SENT_JOINT_SLOTS}

    def __init__(self, support="sent"):
        if support not in self.supports:
            raise ValueError("Unknown constant support")
        self.support = support
        self.classes = self.supports[support]

    def fit(self, X, labels, family_ids=None, *, second_labels=None):
        if self.support == "two_step":
            labels = _joint_labels(labels, second_labels)
        elif second_labels is not None:
            raise ValueError("Only two-step constants accept second labels")
        super().fit(X, labels, family_ids, pseudocount=.5)
        # Marginalize after smoothing. E can arise only at step two, while
        # each of L, C, A and Q has two admissible first-event slots.
        self.probs = (_two_step_pmf(self.probs) if self.support == "two_step"
                      else {j: self.probs.get(j, 0.) for j in EVENTS})
        return self

    def to_dict(self):
        return dict(super().to_dict(), support=self.support)

    @classmethod
    def from_dict(cls, state):
        obj = cls(state.get("support"))
        obj.probs = cls._load_probs(state)
        support = EVENTS if obj.support == "two_step" else obj.classes
        if any((obj.probs[j] > 0) != (j in support) for j in EVENTS):
            raise ValueError("Incorrect matched-prior support")
        return obj
