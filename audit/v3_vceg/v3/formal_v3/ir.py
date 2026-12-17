"""Wire types for mathematical relations, requested quantities and learner decisions.

Expressions are strings in the bounded mathematical grammar in sandbox_solver.
Slot order is significant. A step defines an output symbol from its input symbols.
Domain invariants describe the interpretation of a relation, never executable code.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import asdict, dataclass, fields, is_dataclass
from typing import ClassVar


def canonical_hash(value) -> str:
    if is_dataclass(value):
        value = asdict(value)
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


class Wire:
    _children: ClassVar[dict] = {}
    _sequence: ClassVar[tuple] = ()

    def to_dict(self) -> dict:
        return json.loads(json.dumps(asdict(self), ensure_ascii=False, allow_nan=False))

    @classmethod
    def from_dict(cls, raw):
        if not isinstance(raw, dict):
            raise ValueError(f"{cls.__name__} expects a JSON object")
        data = raw.copy()
        if set(data) - {f.name for f in fields(cls)}:
            raise ValueError(f"unexpected fields in {cls.__name__}")
        for key in cls._sequence:
            if key in data:
                if not isinstance(data[key], (list, tuple)):
                    raise ValueError(f"{key} must be an array")
                if len(data[key]) > 256:
                    raise ValueError(f"{key} exceeds the array budget")
                child = cls._children.get(key)
                data[key] = tuple(child.from_dict(x) if child else x for x in data[key])
        for key, child in cls._children.items():
            if key in data and key not in cls._sequence:
                data[key] = child.from_dict(data[key])
        return cls(**data)

    @property
    def sha256(self):
        return canonical_hash(self)


@dataclass(frozen=True)
class SymbolSpec(Wire):
    """A scalar, a member of a finite integer domain, or a subset of that domain.

    A public numeric parameter uses role="given", a source span and equal
    lower/upper bounds. Refer to its name in executable relations to enable
    counterfactual comparison beyond that one observation. Other nonempty
    roles name semantic coordinates across independent graphs.
    """
    name: str
    domain: str = "rational"
    lower: int | str | None = None
    upper: int | str | None = None
    values: tuple[int, ...] = ()
    unit: str = ""
    role: str = ""
    time_index: str = ""
    stem_span: str = ""
    _sequence = ("values",)


@dataclass(frozen=True)
class ConstraintNode(Wire):
    expression: str


@dataclass(frozen=True)
class ObjectiveSpec(Wire):
    sense: str = "exact"
    expression: str | None = None


@dataclass(frozen=True)
class RequestedSlot(Wire):
    role: str
    expression: str
    unit: str = ""
    time_index: str = ""
    stem_span: str = ""


@dataclass(frozen=True)
class SolutionStep(Wire):
    """Produce output by the expression, or by an equation that mentions output.

    Inputs name prerequisites. Several producers may lead to the same output.
    A meaningful step costs one student decision until its relation is public.
    Cues are authored surface aliases for the step.
    """
    id: str
    operation: str
    expression: str
    output: str
    inputs: tuple[str, ...] = ()
    meaningful: bool = True
    cues: tuple[str, ...] = ()
    _sequence = ("inputs", "cues")


@dataclass(frozen=True)
class SolutionGraph(Wire):
    steps: tuple[SolutionStep, ...] = ()
    requested_outputs: tuple[str, ...] = ()
    _children = {"steps": SolutionStep}
    _sequence = ("steps", "requested_outputs")


@dataclass(frozen=True)
class DomainInvariant(Wire):
    name: str
    value: str | bool | int | None
    scope: str = ""


@dataclass(frozen=True)
class ExecutableProblemGraph(Wire):
    symbols: tuple[SymbolSpec, ...] = ()
    constraints: tuple[ConstraintNode, ...] = ()
    requested_slots: tuple[RequestedSlot, ...] = ()
    objective: ObjectiveSpec = ObjectiveSpec()
    invariants: tuple[DomainInvariant, ...] = ()
    domain: str = "algebra"
    solution: SolutionGraph = SolutionGraph()
    stem: str = ""
    _children = {"symbols": SymbolSpec, "constraints": ConstraintNode,
                 "requested_slots": RequestedSlot, "objective": ObjectiveSpec,
                 "invariants": DomainInvariant, "solution": SolutionGraph}
    _sequence = ("symbols", "constraints", "requested_slots", "invariants")

    def validate_structure(self):
        """Validate identity and bounded wire structure before executing any obligation."""
        def text(value, limit, *, required=False):
            if type(value) is not str or len(value) > limit or (required and not value.strip()):
                raise ValueError("invalid graph text or identifier")

        def sequence(value, element, limit):
            if not isinstance(value, (tuple, list)) or len(value) > limit:
                raise ValueError("invalid graph sequence or budget exceeded")
            if not all(isinstance(v, element) for v in value):
                raise ValueError("invalid graph element")

        text(self.domain, 128, required=True)
        text(self.stem, 32768)
        sequence(self.symbols, SymbolSpec, 48)
        sequence(self.constraints, ConstraintNode, 128)
        sequence(self.requested_slots, RequestedSlot, 32)
        sequence(self.invariants, DomainInvariant, 64)
        if not isinstance(self.objective, ObjectiveSpec) or not isinstance(self.solution, SolutionGraph):
            raise ValueError("invalid objective or solution graph")
        for symbol in self.symbols:
            text(symbol.role, 256)
            text(symbol.time_index, 128)
            text(symbol.unit, 128)
            text(symbol.stem_span, 8192)
        roles = set()
        for slot in self.requested_slots:
            text(slot.role, 256, required=True)
            text(slot.time_index, 128)
            text(slot.unit, 128)
            text(slot.stem_span, 8192)
            key = slot.role, slot.time_index
            if key in roles:
                raise ValueError("duplicate requested role and time index")
            roles.add(key)
        for item in self.invariants:
            text(item.name, 128, required=True)
            text(item.scope, 128)
            if item.value is not None and type(item.value) not in (int, str, bool):
                raise ValueError("invalid domain invariant value")
            if type(item.value) is str:
                text(item.value, 1024)
            if type(item.value) is int and item.value.bit_length() > 256:
                raise ValueError("domain invariant exceeds numeric budget")
        active_invariants(self)
        sequence(self.solution.steps, SolutionStep, 128)
        sequence(self.solution.requested_outputs, str, 32)
        for output in self.solution.requested_outputs:
            text(output, 128, required=True)
        step_ids = set()
        for step in self.solution.steps:
            text(step.id, 128, required=True)
            text(step.operation, 128, required=True)
            text(step.output, 128, required=True)
            text(step.expression, 2048, required=True)
            sequence(step.inputs, str, 64)
            sequence(step.cues, str, 64)
            for inp in step.inputs:
                text(inp, 128, required=True)
            for cue in step.cues:
                text(cue, 1024, required=True)
            if type(step.meaningful) is not bool or step.id in step_ids:
                raise ValueError("invalid or duplicate solution step")
            step_ids.add(step.id)



def active_invariants(graph: ExecutableProblemGraph) -> dict:
    active = {}
    for item in graph.invariants:
        if item.scope and item.scope != graph.domain:
            continue
        if item.name == "containers_distinguishable" and graph.domain not in {
                "partition", "partitions", "partition_counting", "combinatorics"}:
            continue
        if item.name in active and active[item.name] != item.value:
            raise ValueError(f"contradictory invariant {item.name}")
        active[item.name] = item.value
    return active


_ALIASES = {"1": "", "无": "", "数": "", "个座位": "个", "名": "人", "分钟": "分",
            "小时": "时", "米": "m", "千米": "km", "公斤": "kg", "千克": "kg",
            "克": "g", "块钱": "元"}
_COUNT = r"张|个|道|颗|粒|本|辆|盆|人|件|枚|种|台|页|座|块|封|把"


def canonical_unit(unit: str, *, role: str = "", span: str = "") -> str:
    """Use a cited quantity to recover an omitted count classifier or denominator.

    Blank units outside a measured citation stay dimensionless. Unit scale is
    preserved. A per-person denominator is inferred only for a per-person role.
    """
    unit = unicodedata.normalize("NFKC", unit).replace(" ", "").strip()
    citation = unicodedata.normalize("NFKC", span).replace("$", "").replace(" ", "")
    unit = "/".join(_ALIASES.get(x, x) for x in unit.split("/"))
    if not unit:
        m = re.search(r"(?:\d|多少)(" + _COUNT + r")", citation)
        if m:
            unit = m[1]
    if unit and "/" not in unit and (re.search(r"每(?:个)?人", citation)
                                      or "per_person" in role.casefold()):
        if re.fullmatch(_COUNT, unit) and unit != "人":
            return unit + "/人"
    return unit
