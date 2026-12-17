"""Grounded, JSON-serializable input to the deterministic verifiers.

Names identify semantic roles (e.g. transfer_delta). Spans and entities
are excerpts of the same stem. Grounding checks textual occurrence. The
independent formalization is responsible for corroborating its interpretation.
Exact numbers travel as JSON integers or decimal/fraction strings.
"""

from copy import deepcopy
from dataclasses import dataclass, fields, is_dataclass
from fractions import Fraction
import re
from types import UnionType
from typing import (
    Annotated, Literal, NotRequired, TypedDict, Union, get_args, get_origin,
    is_typeddict,
)
import unicodedata


Family = Literal[
    "set_overlap", "linear_system", "transfer_ratio", "chicken_rabbit",
    "surplus_deficit", "speed_distance", "partition_counting",
    "divisibility_remainder", "array_geometry", "arithmetic_factoring",
    "other_unsupported",
]
Goal = Literal["maximize", "minimize", "exact_value", "multi_blank", "yes_no", "choice"]
Domain = Literal["rational", "nonnegative_rational", "integer", "nonnegative_integer",
                 "positive_integer"]
LINEAR_FAMILIES = frozenset({"linear_system", "transfer_ratio", "chicken_rabbit",
                             "surplus_deficit", "speed_distance"})

# Bound the input before any big-integer conversion, including Fraction().
# In particular the wire language contains no exponent notation.
_NUMBER_PATTERN = r"^[+-]?[0-9]{1,64}(?:\.[0-9]{1,64}|/0*[1-9][0-9]{0,63})?$"
Exact = int | Annotated[str, "number"]
_MAX_INTEGER = 10**64 - 1


def exact_number(value: Exact) -> Fraction:
    if type(value) is int and abs(value) <= _MAX_INTEGER:
        return Fraction(value)
    if type(value) is str and len(value) <= 131 and re.fullmatch(_NUMBER_PATTERN, value):
        return Fraction(value)
    raise ValueError("expected an integer or an exact decimal/fraction string")


def normalize_span(span: str) -> str:
    """Normalize Unicode width, math-mode dollar delimiters and whitespace."""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", span).replace("$", ""))


Unit = Annotated[str, "unit"]
_UNIT_ALIASES = {
    "": "", "1": "", "数": "", "无": "",
    "名": "人", "分钟": "分", "小时": "时", "米": "m", "千米": "km",
    "度": "°", "块钱": "元",
}
_MEASURES = ("辆", "台", "个", "块", "张", "颗", "本", "粒", "岁", "倍", "人", "元", "时",
             "分", "秒", "米", "°", "km", "m", *(u for u, v in _UNIT_ALIASES.items() if v))
_CITED_NUMBER = re.compile(r"(?<![0-9.])[+-]?[0-9]+(?:/[0-9]+|\.[0-9]+)?")


def canonical_unit(unit: str, *, stem: str = "", span: str = "") -> str:
    """Normalize synonyms without rescaling or merging unrelated classifiers."""
    unit = unicodedata.normalize("NFKC", unit).strip()
    if unit == "块":
        # Check the quoted occurrence, including the unit immediately after
        # a bare numeral. A price elsewhere in the stem cannot turn a piece
        # of wood, for instance, into a monetary quantity.
        citation, source = normalize_span(span), normalize_span(stem)
        monetary = r"元|块钱|价钱|价格|售价|人民币"
        if re.search(r"块(?!钱)[\u3400-\u9fff]", citation):
            return "块"
        if re.search(monetary, citation):
            return "元"
        if citation and re.fullmatch(_NUMBER_PATTERN, citation):
            uses = re.findall(r"(?<![0-9.])" + re.escape(citation) + r"(?![0-9.])"
                              r"(元|块钱|块)?", source)
            if uses and all(u in {"元", "块钱"} for u in uses):
                return "元"
            if "块" in uses:
                return "块"
        # A question may use only a role name ("find the requested value").
        # Infer currency in that case only if the stem has monetary evidence
        # and no competing occurrence of the classifier.
        if re.search(monetary, source) and not re.search(r"块(?!钱)", source):
            return "元"
    return "/".join(_UNIT_ALIASES.get(atom.strip(), atom.strip()) for atom in unit.split("/"))


@dataclass(frozen=True)
class Quantity:
    name: str
    value: Exact | None
    unit: Unit
    stem_span: str
    is_unknown: bool


@dataclass(frozen=True)
class RequestedQuantity:
    name: str
    stem_span: str
    unit: Unit


def _check_cited_value(q: Quantity, source_numbers: set[str]):
    if q.is_unknown:
        return
    literal = normalize_span(q.stem_span)
    value = exact_number(q.value)
    if len(literal) <= 131 and re.fullmatch(_NUMBER_PATTERN, literal):
        if literal not in source_numbers or exact_number(literal) != value:
            raise ValueError(f"quantity {q.name!r} contradicts its numeric stem_span")
        return
    # A derived count can cite words such as "3的倍数". An explicitly
    # measured literal, however, must include the declared value. Look for
    # classifiers independently of q.unit to catch transposed citations.
    suffixes = _MEASURES + ((q.unit,) if canonical_unit(q.unit) else ())
    measured = [match.group() for match in _CITED_NUMBER.finditer(literal)
                if literal.startswith(suffixes, match.end())]
    if measured and all(exact_number(token) != value for token in measured):
        raise ValueError(f"quantity {q.name!r} contradicts its measured stem_span")


class StructuralTraits(TypedDict, total=False):
    total_conserved: bool | None
    containers_distinguishable: bool | None
    allow_empty_parts: bool | None
    allow_duplicate_elements: bool | None
    allow_singleton: bool | None
    extremum_direction: Literal["max", "min"] | None
    unit_system: str | None
    geometry_kind: Literal["solid", "perimeter"] | None


class SetOverlapModel(TypedDict):
    a: int
    b: int
    universe: NotRequired[int]
    intersection: NotRequired[int]
    outside_both: NotRequired[int]
    neither_min: NotRequired[int]
    neither_max: NotRequired[int]


class Equation(TypedDict):
    coefficients: dict[str, Exact]
    rhs: Exact


class AffineExpression(TypedDict):
    coefficients: dict[str, Exact]
    constant: NotRequired[Exact]


class LinearModel(TypedDict):
    variables: list[str]
    equations: list[Equation]
    domains: NotRequired[dict[str, Domain]]
    expressions: NotRequired[dict[str, AffineExpression]]
    outputs: NotRequired[list[str]]


def linear_domains(family: Family, model: LinearModel) -> dict[str, Domain]:
    """Resolve variable domains before solving or comparing two linear models.

    The unknown type counts in a chicken/rabbit model are nonnegative integers.
    Physical stocks, times and distances in word problems default to nonnegative
    rationals. A signed auxiliary variable can declare its own rational domain.
    Affine observables may be signed unless explicitly constrained.
    """
    default: Domain = "rational"
    if family == "chicken_rabbit":
        default = "nonnegative_integer"
    elif family in {"transfer_ratio", "surplus_deficit", "speed_distance"}:
        default = "nonnegative_rational"
    return {**dict.fromkeys(model["variables"], default),
            **dict.fromkeys(model.get("expressions", {}), "rational"),
            **model.get("domains", {})}


class PartsModel(TypedDict):
    mode: Literal["parts"]
    total: int
    parts: int


class SubsetModel(TypedDict):
    mode: Literal["subset_product"]
    elements: list[int]
    target_sum: int


class SignedSubsetModel(TypedDict):
    mode: Literal["signed_subset_product"]
    terms: list[int]
    signed_total: int


class FactoringModel(TypedDict):
    terms: list[list[Exact]]


class RemainderModel(TypedDict):
    mode: Literal["remainder"]
    dividend: int
    divisor: int


class CongruenceModel(TypedDict):
    mode: Literal["congruence"]
    lower: int
    upper: int
    divisor: int
    remainder: int


class NeitherMultipleModel(TypedDict):
    mode: Literal["neither_multiple"]
    lower: int
    upper: int
    divisors: list[int]


class ArrayModel(TypedDict):
    kind: Literal["solid", "perimeter"]
    given: Literal["side", "count"]
    value: int


class UnsupportedModel(TypedDict):
    pass


PartitionModel = PartsModel | SubsetModel | SignedSubsetModel
DivisibilityModel = RemainderModel | CongruenceModel | NeitherMultipleModel
ExecutableModel = (SetOverlapModel | LinearModel | PartitionModel | FactoringModel |
                   DivisibilityModel | ArrayModel | UnsupportedModel)
_MODELS = {
    "set_overlap": SetOverlapModel,
    **dict.fromkeys(sorted(LINEAR_FAMILIES), LinearModel),
    "partition_counting": PartitionModel,
    "arithmetic_factoring": FactoringModel,
    "divisibility_remainder": DivisibilityModel,
    "array_geometry": ArrayModel,
    "other_unsupported": UnsupportedModel,
}


# Generate both the exported schema and the runtime checks from the same
# concrete type annotations. No forward-reference or source evaluation.
def _shape(annotation):
    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin is Annotated:
        if annotation == Unit:
            return {"type": "string", "maxLength": 32768}
        return {"type": "string", "pattern": _NUMBER_PATTERN, "maxLength": 131}
    if origin is NotRequired:
        return _shape(args[0])
    if origin in (Union, UnionType):
        return {"anyOf": [_shape(a) for a in args]}
    if origin is Literal:
        return {"type": "string", "enum": list(args)}
    if origin is list:
        return {"type": "array", "maxItems": 512, "items": _shape(args[0])}
    if origin is dict:
        return {"type": "object", "maxProperties": 512, "additionalProperties": _shape(args[1])}
    if is_typeddict(annotation) or is_dataclass(annotation):
        required = (annotation.__required_keys__ if is_typeddict(annotation)
                    else annotation.__annotations__)
        return {
            "type": "object", "additionalProperties": False, "required": sorted(required),
            "properties": {key: _shape(t) for key, t in annotation.__annotations__.items()},
        }
    if annotation is str:
        return {"type": "string", "minLength": 1, "maxLength": 32768, "pattern": r"\S"}
    if annotation is int:
        return {"type": "integer", "minimum": -_MAX_INTEGER, "maximum": _MAX_INTEGER}
    if annotation is bool:
        return {"type": "boolean"}
    if annotation is type(None):
        return {"type": "null"}
    raise TypeError(f"unsupported schema annotation {annotation!r}")


def _check(schema, value, path):
    if "anyOf" in schema:
        for variant in schema["anyOf"]:
            try:
                _check(variant, value, path)
                return
            except ValueError:
                pass
        raise ValueError(f"{path}: no matching declared type or model")
    expected = {"object": dict, "array": list, "string": str, "integer": int,
                "boolean": bool, "null": type(None)}[schema["type"]]
    if type(value) is not expected:
        raise ValueError(f"{path}: expected {schema['type']}")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{path}: outside the declared vocabulary")
    if expected is str:
        if len(value) > schema.get("maxLength", 32768) or not re.search(schema.get("pattern", ""), value):
            raise ValueError(f"{path}: invalid string")
        if schema.get("pattern") == _NUMBER_PATTERN:
            exact_number(value)
    elif expected is int and not schema["minimum"] <= value <= schema["maximum"]:
        raise ValueError(f"{path}: integer exceeds input bound")
    elif expected is list:
        if len(value) > schema["maxItems"]:
            raise ValueError(f"{path}: too many entries")
        for index, item in enumerate(value):
            _check(schema["items"], item, f"{path}[{index}]")
    elif expected is dict:
        properties = schema.get("properties", {})
        required = schema.get("required", ())
        if len(value) > schema.get("maxProperties", 512) or any(key not in value for key in required):
            raise ValueError(f"{path}: missing required fields or too many fields")
        for key, item in value.items():
            if type(key) is not str or not key.strip() or len(key) > 32768:
                raise ValueError(f"{path}: invalid field name")
            subschema = properties.get(key, schema["additionalProperties"])
            if subschema is False:
                raise ValueError(f"{path}: unknown field {key!r}")
            _check(subschema, item, f"{path}.{key}")


def _unique_names(names, path):
    if any(name.strip() != name for name in names) or len(set(names)) != len(names):
        raise ValueError(f"{path}: names must be unique and have no exterior whitespace")


def _check_model(spec):
    model = spec.executable_model
    traits = spec.structural_traits
    # Numeric roles declared in both layers must agree exactly. Derived
    # coefficients need not be literal stem numbers (e.g. 3*x = 3).
    for q in spec.quantities:
        if not q.is_unknown and type(model.get(q.name)) is int and exact_number(q.value) != model[q.name]:
            raise ValueError(f"quantity {q.name!r} contradicts the executable model")
    if spec.family == "set_overlap":
        if any(n < 0 for n in model.values()):
            raise ValueError("set sizes must be nonnegative")
    elif spec.family in LINEAR_FAMILIES:
        variables = model["variables"]
        if not 1 <= len(variables) <= 3 or not model["equations"]:
            raise ValueError("linear models require 1–3 variables and at least one equation")
        _unique_names(variables, "variables")
        expressions = model.get("expressions", {})
        if set(variables).intersection(expressions):
            raise ValueError("an observable cannot shadow a variable")
        roles = set(variables).union(expressions)
        if set(model.get("domains", {})).difference(roles):
            raise ValueError("domain refers to an undeclared variable or observable")
        for equation in (*model["equations"], *expressions.values()):
            if set(equation["coefficients"]).difference(variables):
                raise ValueError("affine coefficients refer to an undeclared variable")
        if spec.goal_polarity == "multi_blank":
            outputs = model.get("outputs", [])
            _unique_names(outputs, "outputs")
            if not outputs or not set(outputs) <= roles:
                raise ValueError("multi_blank requires ordered, declared output roles")
        elif "outputs" in model or spec.requested_quantity.name not in roles:
            raise ValueError("a single-output linear model must name its requested role")
    elif spec.family == "partition_counting":
        if model["mode"] == "parts":
            if model["parts"] <= 0 or model["total"] < 0:
                raise ValueError("parts must be positive and total nonnegative")
            if any(type(traits.get(k)) is not bool
                   for k in ("containers_distinguishable", "allow_empty_parts")):
                raise ValueError("parts require explicit container and emptiness conditions")
        elif model["mode"] == "signed_subset_product" and not model["terms"]:
            raise ValueError("a sign-assignment problem requires a leading term")
        for key in ("allow_duplicate_elements", "allow_singleton"):
            if key in traits and traits[key] is None:
                raise ValueError(f"partition trait {key} needs a boolean value when supplied")
    elif spec.family == "arithmetic_factoring":
        if not model["terms"] or any(len(term) != 2 for term in model["terms"]):
            raise ValueError("factoring requires a nonempty sum of pairs of factors")
    elif spec.family == "divisibility_remainder":
        if model["mode"] != "remainder" and model["lower"] > model["upper"]:
            raise ValueError("lower bound exceeds upper bound")
        if model["mode"] == "neither_multiple":
            if len(model["divisors"]) != 2 or min(model["divisors"]) <= 0:
                raise ValueError("expected two positive divisors")
        elif model["divisor"] <= 0:
            raise ValueError("divisor must be positive")
        if model["mode"] == "congruence" and not 0 <= model["remainder"] < model["divisor"]:
            raise ValueError("remainder must belong to [0, divisor)")
    elif spec.family == "array_geometry":
        if model["value"] < 0 or traits.get("geometry_kind", model["kind"]) != model["kind"]:
            raise ValueError("invalid square count or conflicting geometry trait")


@dataclass(frozen=True)
class MathSpec:
    problem_id: str
    stem: str
    family: Family
    entities: list[str]
    quantities: list[Quantity]
    goal_polarity: Goal
    requested_quantity: RequestedQuantity
    structural_traits: StructuralTraits
    executable_model: ExecutableModel

    @classmethod
    def json_schema(cls) -> dict:
        """Return the wire schema. validate() also checks grounding and cross-field invariants."""
        schema = deepcopy(_BASE_SCHEMA)
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        schema["title"] = "MathSpec"
        schema["allOf"] = [
            {"if": {"properties": {"family": {"const": family}}},
             "then": {"properties": {"executable_model": deepcopy(model)}}}
            for family, model in _MODEL_SCHEMAS.items()
        ]
        return schema

    @classmethod
    def from_dict(cls, data: dict) -> "MathSpec":
        _check_wire(data)
        spec = cls(**{**deepcopy(data), "quantities": [Quantity(**q) for q in data["quantities"]],
                      "requested_quantity": RequestedQuantity(**data["requested_quantity"])})
        spec._check_semantics()
        return spec

    def _wire(self) -> dict:
        if type(self.quantities) is not list or any(type(q) is not Quantity for q in self.quantities):
            raise ValueError("quantities must be a list of Quantity objects")
        if type(self.requested_quantity) is not RequestedQuantity:
            raise ValueError("requested_quantity must be a RequestedQuantity")
        result = {f.name: getattr(self, f.name) for f in fields(self)}
        result["quantities"] = [vars(q).copy() for q in self.quantities]
        result["requested_quantity"] = vars(self.requested_quantity).copy()
        return result

    def to_dict(self) -> dict:
        return deepcopy(self._wire())

    def validate(self) -> None:
        _check_wire(self._wire())
        self._check_semantics()

    def _check_semantics(self):
        stem = normalize_span(self.stem)
        # Preserve TeX delimiters here: "$$11$$$$9$$" has two tokens, and a
        # citation of "1" inside "11" is not evidence for a given of one.
        source = re.sub(r"(?<=[0-9])\s*/\s*(?=[0-9])", "/", unicodedata.normalize("NFKC", self.stem))
        source_numbers = {v for m in _CITED_NUMBER.finditer(source)
                          for v in (m.group(), m.group().lstrip("+-"))}
        entities = [normalize_span(s) for s in self.entities]
        if not entities:
            raise ValueError("entities must include the stem-bound problem subjects or operands")
        if len(set(entities)) != len(entities):
            raise ValueError("duplicate normalized entity")
        spans = [*entities, normalize_span(self.requested_quantity.stem_span),
                 *(normalize_span(q.stem_span) for q in self.quantities)]
        if any(not span or span not in stem for span in spans):
            raise ValueError("entity or stem_span is not grounded in the declared stem")
        _unique_names([q.name for q in self.quantities], "quantities")
        for q in self.quantities:
            if q.is_unknown != (q.value is None):
                raise ValueError("only unknown quantities may carry null values")
            _check_cited_value(q, source_numbers)
            if q.name == self.requested_quantity.name and (
                not q.is_unknown or canonical_unit(q.unit, stem=self.stem, span=q.stem_span) !=
                canonical_unit(self.requested_quantity.unit, stem=self.stem,
                               span=self.requested_quantity.stem_span)
            ):
                raise ValueError("requested quantity disagrees with its declaration")
        direction = {"maximize": "max", "minimize": "min"}.get(self.goal_polarity)
        if self.structural_traits.get("extremum_direction") != direction:
            raise ValueError("extremum_direction disagrees with goal_polarity")
        _check_model(self)


def set_requested_role(spec: MathSpec) -> str | None:
    """Return a supported Venn projection, checking any qualifier against the goal."""
    role = spec.requested_quantity.name
    for prefix, goal in (("max_", "maximize"), ("min_", "minimize")):
        if role.startswith(prefix):
            if spec.goal_polarity != goal:
                return None
            role = role[len(prefix):]
            break
    if role == "both":
        return "intersection"
    return role if role in {"intersection", "a_only", "b_only", "union", "neither"} else None


def requires_conservation(spec: MathSpec) -> bool:
    """A transfer amount needs an explicit stock-flow assumption in either linear encoding."""
    if spec.family not in LINEAR_FAMILIES:
        return False
    if spec.family == "transfer_ratio" or spec.structural_traits.get("total_conserved") is not None:
        return True
    request = normalize_span(spec.requested_quantity.stem_span)
    if re.search(r"(?:给|送出|转移|转入|转出|收到)[\u3400-\u9fff]{0,12}(?:多少|几|\(\)|__)", request):
        return True
    if re.search(r"\bhow\s+(?:many|much)\b[^.,;?!]{0,100}\b(?:give|transfer|receive)\b"
                 r"|\b(?:transfer amount|amount transferred)\b", spec.requested_quantity.stem_span, re.I):
        return True
    # Some public cloze stems elide the blank entirely: 给 + recipient + 个娃娃.
    # Match the declared recipient literally so a numerical stock given elsewhere
    # in the stem does not turn an unrelated request into a transfer-amount goal.
    stem = normalize_span(spec.stem)
    start = stem.find(request)
    for entity in spec.entities:
        recipient = re.escape(normalize_span(entity))
        for blank in re.finditer(r"给" + recipient + r"(?:个|块|张|本|颗|粒|辆|件)", stem):
            if start < blank.end() and blank.start() < start + len(request):
                return True
    return False


_BASE_SCHEMA = _shape(MathSpec)
# The family discriminator selects the proper closed executable schema below.
_BASE_SCHEMA["properties"]["executable_model"] = {"type": "object", "additionalProperties": {}}
_MODEL_SCHEMAS = {family: _shape(model) for family, model in _MODELS.items()}


def _check_wire(data):
    if type(data) is not dict or type(data.get("family")) is not str or data["family"] not in _MODELS:
        raise ValueError("expected a MathSpec with a recognized family")
    schema = {**_BASE_SCHEMA, "properties": {**_BASE_SCHEMA["properties"],
                                              "executable_model": _MODEL_SCHEMAS[data["family"]]}}
    _check(schema, data, "MathSpec")
