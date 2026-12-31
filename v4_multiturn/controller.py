"""Frozen V4.2 inference. No training, data access or model calls.

JSON contract (also exercised in tests): feature_spec is an ordered list of
FEATURES, standardization contains mean and scale vectors in that order.
risk_head contains weights, intercept and tau. advantage_head contains weights.
Vectors can also be name-to-number objects. Turn is one-based, state and
Pass-2 flags are 0/1, and no/unknown/yes map to 0/0.5/1 respectively.
Interactions use raw inputs before standardization. The risk head can omit trailing residuals. is_r_choice must
never affect risk, since R depends on the resulting set. A common pairwise
Ridge intercept cancels in every comparison and is not needed.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from . import prompts
from .analyzer import ACTIONS, DELTA_FLAGS, FIT_FLAGS
from .storage import digest, parse_object

PRIORITY = ("D1", "D2", "D3", "Native", "HOLD")
STATE_INPUTS = ("valid_progress", "self_correction", "persistent_error",
                "independent_next_step", "uncertain")
ACTION_INPUTS = ("HOLD", "D1", "D2", "D3", "Native")
SURFACE_INPUTS = ("is_safe_hold_template", "log_char_len", "is_qwen_tutor")
METADATA = (("turn",) + STATE_INPUTS + DELTA_FLAGS
            + tuple("is_" + action for action in ACTION_INPUTS) + SURFACE_INPUTS)
INTERACTIONS = (("targets_blocker", "persistent_error"),
                ("open_productive_step", "independent_next_step"))
BASE = METADATA + FIT_FLAGS + tuple("*".join(pair) for pair in INTERACTIONS)
FEATURES = BASE + ("is_b5_choice", "is_r_choice")
FROZEN = ("R", "A1", "A")


def _number(x) -> float:
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError("Expected finite controller parameter")
    return float(x)


def _vector(x, names: tuple) -> tuple:
    if isinstance(x, dict) and set(x) == set(names):
        x = [x[k] for k in names]
    if not isinstance(x, list) or len(x) != len(names):
        raise ValueError("Controller vector disagrees with feature_spec")
    return tuple(map(_number, x))


@dataclass(frozen=True)
class Controller:
    names: tuple
    mean: tuple
    scale: tuple
    risk_weights: tuple
    intercept: float
    tau: float
    advantage_weights: tuple
    fingerprint: str

    @classmethod
    def load(cls, path: Path) -> Controller:
        obj = parse_object(Path(path).read_text(encoding="utf8"))
        try:
            names = tuple(obj["feature_spec"])
            stats, risk, advantage = (obj[k] for k in
                                      ("standardization", "risk_head", "advantage_head"))
            if (type(obj["feature_spec"]) is not list
                    or set(obj) != {"feature_spec", "standardization", "risk_head", "advantage_head"}
                    or set(stats) != {"mean", "scale"} or set(advantage) != {"weights"}
                    or set(risk) != {"weights", "intercept", "tau"}
                    or len(names) != len(FEATURES) or set(names) != set(FEATURES)):
                raise ValueError("Invalid frozen feature or head spec")
            mean, scale = (_vector(stats[k], names) for k in ("mean", "scale"))
            tau = _number(risk["tau"])
            if min(scale) <= 0 or not 0 <= tau <= 1:
                raise ValueError("Invalid controller scale or tau")
            weights = risk["weights"]
            size = len(weights)
            if size < len(BASE) or not set(BASE) <= set(names[:size]):
                raise ValueError("Incomplete risk head")
            weights = _vector(weights, names[:size]) + (0.,) * (len(names)-size)
            if weights[names.index("is_r_choice")] != 0:
                raise ValueError("Circular risk dependency on is_r_choice")
            return cls(names, mean, scale, weights, _number(risk["intercept"]), tau,
                       _vector(advantage["weights"], names), digest(obj))
        except (KeyError, TypeError, OverflowError) as exc:
            raise ValueError("Malformed controller artifact") from exc

    def _score(self, features: dict, weights: tuple) -> float:
        return math.fsum(w * ((features[k] - m) / s)
                         for k, m, s, w in zip(self.names, self.mean, self.scale, weights) if w)

    def select(self, policy: str, turn: int, state: dict, deltas: dict, fit: dict,
               eligible: set, b5: str, *, texts: dict[str, str], tutor_model: str) -> tuple[str, dict]:
        if policy not in FROZEN or not eligible <= set(ACTIONS):
            raise ValueError("Invalid frozen decision")
        features, risks = {}, {}
        for a in PRIORITY:
            if a not in eligible:
                continue
            row = dict(turn=turn, is_b5_choice=int(a == b5), is_r_choice=0)
            row.update({k: int(state[k]) for k in STATE_INPUTS})
            row.update({k: int(deltas[a][k]) for k in DELTA_FLAGS})
            text = texts[a]
            row.update({"is_" + action: float(a == action) for action in ACTION_INPUTS})
            row.update(is_safe_hold_template=float(text.strip() == prompts.SAFE_HOLD),
                       log_char_len=math.log1p(len(text)),
                       is_qwen_tutor=float("qwen" in tutor_model.lower()))
            # Missing or ungrounded observations have the frozen neutral value.
            row.update({k: {"no": 0., "unknown": .5, "yes": 1.}[fit[a][k]] for k in FIT_FLAGS})
            for left, right in INTERACTIONS:
                row[left+"*"+right] = row[left] * row[right]
            features[a] = row
            z = self.intercept + self._score(row, self.risk_weights)
            e = math.exp(-abs(z))
            risks[a] = 1 / (1 + e) if z >= 0 else e / (1 + e)

        safe = [a for a in risks if risks[a] <= self.tau]
        # SAFE means the constant, never an above-threshold drafted HOLD.
        r = b5 if b5 in safe else safe[0] if safe else "SAFE"
        advantages = {}
        for a in safe:
            features[a]["is_r_choice"] = int(a == r)
            advantages[a] = self._score(features[a], self.advantage_weights)
        best = max(safe, key=lambda a: (advantages[a], a == r), default="SAFE")
        use_a = policy == "A" or (policy == "A1" and turn == 1)
        return (best if use_a else r), dict(
            mode="A" if use_a else "R", tau=self.tau, risks=risks, C_tau=safe,
            b5_choice=b5, r_choice=r, a_choice=best, advantages=advantages,
            features=features, fingerprint=self.fingerprint)
