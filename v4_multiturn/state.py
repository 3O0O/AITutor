"""Only a problem and immutable observed utterances cross the online boundary."""
from __future__ import annotations

from typing import Iterable, Mapping, NamedTuple


def nonempty(s: object) -> bool:
    return type(s) is str and bool(s.strip())


class OnlineStateView(NamedTuple):
    problem: str
    turns: tuple[tuple[str, str], ...] = ()

    @classmethod
    def from_dialogue(cls, problem: str, dialogue: Iterable[Mapping]) -> OnlineStateView:
        # Never store the original mapping, even if it has nested private fields.
        turns = tuple((m["role"], m["content"]) for m in dialogue)
        return cls(problem, turns).checked()

    @classmethod
    def from_record(cls, row: Mapping) -> OnlineStateView:
        # Never infer a prefix from a full transcript, continuation or solution.
        row = row.get("online_input", row.get("online_context", row))
        prefix = next((row[k] for k in ("prefix", "dialogue_prefix", "observed_prefix",
                                        "context", "dialogue") if k in row), ())
        return cls.from_dialogue(row.get("problem", row.get("problem_text")), prefix)

    def checked(self) -> OnlineStateView:
        if (type(self) is not OnlineStateView or not nonempty(self.problem)
                or type(self.turns) is not tuple):
            raise ValueError("Expected an immutable problem and public turns only")
        for item in self.turns:
            if (type(item) is not tuple or len(item) != 2 or type(item[0]) is not str
                    or item[0] not in ("student", "tutor") or not nonempty(item[1])):
                raise ValueError("Unexpected role, nested metadata or empty turn")
        return self

    @property
    def dialogue(self) -> list[dict]:
        self.checked()
        return [dict(role=r, content=t) for r, t in self.turns]

    def observed(self) -> dict:
        return dict(problem=self.problem, dialogue=self.dialogue)

    def add(self, role: str, text: str) -> OnlineStateView:
        return OnlineStateView(self.problem, self.turns+((role, text),)).checked()

    def decision(self) -> OnlineStateView:
        if not self.checked().turns or self.turns[-1][0] != "student":
            raise ValueError("A tutor decision needs an observed student utterance")
        return self


_FORBIDDEN = frozenset({
    "answer", "answer_int", "gold", "gold_answer", "reference", "reference_solution",
    "solution", "correct_answer", "transfer_problem", "transfer_answer", "future_turns",
    "future", "next_turn", "continuation", "oracle", "rubric", "label", "labels",
    "milestone", "milestones", "milestone_annotations", "milestone_annotation",
    "pre_solve_rate", "transfer", "scores", "t_cold", "offline_eval",
})


def assert_public_fields(value: object) -> None:
    """Second boundary for structured reviewer/selector inputs, never raw substring filters."""
    if isinstance(value, Mapping):
        for key, item in value.items():
            if type(key) is not str or key.lower() in _FORBIDDEN:
                raise ValueError(f"Private field in online data: {key}")
            assert_public_fields(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            assert_public_fields(item)
    elif value is not None and type(value) not in (str, int, float, bool):
        raise ValueError("Unexpected nested value in online input")
