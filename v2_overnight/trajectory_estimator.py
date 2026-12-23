"""CPU first-event models. All public predictions use the Stream 1 event alphabet.

A two-step prediction stores survival past both turns under N. No model receives
an answer, verifier output or action type as a covariate.
"""
from __future__ import annotations

from collections import Counter
from math import fsum, isfinite
from warnings import catch_warnings, filterwarnings

import numpy as np
from sklearn.linear_model import LogisticRegression

from v2_overnight.schemas import ABSORBING_EVENTS, EVENTS


JOINT_SLOTS = tuple(
    f"step{step}_{j}" for step in (1, 2) for j in ABSORBING_EVENTS
) + ("survive_gt2",)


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
        return {"edges": list(self.edges), "counts": self.counts.copy(),
                "family_counts": self.family_counts.copy(),
                "min_support_families": self.min_support_families}

    @classmethod
    def from_dict(cls, state):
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
        return self

    def _logits(self, X, mask=None):
        if X.shape[1] != self.coef_.shape[1]:
            raise ValueError("Model and feature dimensions differ")
        logits = np.einsum("ij,kj->ik", X, self.coef_) + self.intercept_
        if not np.isfinite(logits).all():
            raise ValueError("Invalid logits")
        if mask is not None:
            logits[:, self.classes.index(mask)] = -np.inf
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

    def _probabilities(self, X, mask=None):
        return self._softmax(self._logits(X, mask), self.classes)

    def to_dict(self):
        return {
            "kind": type(self).__name__, "classes": list(self.classes), "C": self.C,
            "coef": self.coef_.tolist(), "intercept": self.intercept_.tolist(),
        }

    @classmethod
    def from_dict(cls, state):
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

    def fit(self, X, labels, family_ids):
        return self._fit(_matrix(X), labels, family_ids)

    def predict_proba(self, X, normal_sent=True):
        return self._probabilities(_matrix(X), "E" if normal_sent else None)


class PreGateRiskHead(ImmediateHead):
    """Binary disclosure readout in the common event-vector representation."""

    def predict_proba(self, X, normal_sent=True):
        logits = self._logits(_matrix(X))
        # The other event slots receive priors at fit time. They are not
        # possible outcomes of a disclosure-only measurement.
        scores = self._softmax(logits[:, [EVENTS.index("L"), EVENTS.index("N")]], ("L", "N"))
        return [dict(dict.fromkeys(EVENTS, 0.), **pair) for pair in scores]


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


class RecastJointHead(_Multinomial):
    """Direct 11-cell first-event distribution with the same budget covariates."""

    classes = JOINT_SLOTS

    def fit(self, X, first_labels, family_ids, b_next, next_labels):
        if len(next_labels) != len(first_labels):
            raise ValueError("Inconsistent joint event rows")
        labels = []
        for first, second in zip(first_labels, next_labels):
            if first in ABSORBING_EVENTS:
                labels.append(f"step1_{first}")
            elif first == "N" and second in ABSORBING_EVENTS:
                labels.append(f"step2_{second}")
            elif first == second == "N":
                labels.append("survive_gt2")
            else:
                raise ValueError("Missing or invalid first event")
        return self._fit(_augmented(X, b_next), labels, family_ids)

    def predict_joint(self, X, b_next, normal_sent=True):
        return self._probabilities(_augmented(X, b_next), "step1_E" if normal_sent else None)

    def predict_proba(self, X, b_next, normal_sent=True):
        logits = self._logits(_augmented(X, b_next), "step1_E" if normal_sent else None)
        joint_rows = self._softmax(logits, self.classes)
        # Conditional on reaching step two, only the last six slots remain.
        # This restricted softmax equals joint[step2_j] / p1[N], even when
        # numerical underflow would make both terms in that ratio zero.
        conditional = self._softmax(logits[:, len(ABSORBING_EVENTS):], EVENTS)
        predictions = []
        for joint, q2 in zip(joint_rows, conditional):
            first = {j: joint[f"step1_{j}"] for j in ABSORBING_EVENTS}
            cumulative = {j: first[j] + joint[f"step2_{j}"] for j in ABSORBING_EVENTS}
            first["N"] = fsum(joint[s] for s in JOINT_SLOTS if not s.startswith("step1_"))
            cumulative["N"] = joint["survive_gt2"]
            _check_pmf(first)
            _check_pmf(cumulative)
            _check_pmf(q2)
            predictions.append({"p1": first, "F": cumulative, "q2": q2})
        return predictions


class EmpiricalConstantHead:
    """Unsmoothed fold-training frequencies with the same family weights."""

    def fit(self, X, labels, family_ids=None):
        n = len(_matrix(X))
        ids = range(n) if family_ids is None else family_ids
        if not n or len(labels) != n or len(ids) != n:
            raise ValueError("Invalid constant baseline training rows")
        mass = dict.fromkeys(EVENTS, 0.0)
        for label, weight in zip(labels, family_weights(ids)):
            if label not in mass:
                raise ValueError("Unknown event")
            mass[label] += float(weight)
        total = fsum(mass.values())
        self.probs = {j: mass[j] / total for j in EVENTS}
        return self

    def predict_proba(self, X):
        return [self.probs.copy() for _ in _matrix(X)]

    def to_dict(self):
        return {"probs": self.probs.copy()}

    @classmethod
    def from_dict(cls, state):
        _check_pmf(state["probs"])
        obj = cls()
        obj.probs = dict(state["probs"])
        return obj
