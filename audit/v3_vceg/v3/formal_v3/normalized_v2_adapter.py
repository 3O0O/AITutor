"""String-only counterfactual ablation. All validation and solving are frozen v2."""
from __future__ import annotations

from copy import deepcopy
import re
from typing import TYPE_CHECKING
import unicodedata

from .ir import canonical_unit

if TYPE_CHECKING:
    from audit.v3_vceg.formal import MathSpec

def _math_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    return re.sub(r"[\s$]", "", value.replace(r"\times", "*").replace("×", "*")).strip("=")


def normalized_spec(raw: dict | MathSpec) -> dict:
    from audit.v3_vceg.formal import MathSpec
    from audit.v3_vceg.formal.spec import canonical_unit as v2_unit
    spec = raw.to_dict() if isinstance(raw, MathSpec) else deepcopy(raw)
    request = spec["requested_quantity"]
    old = request["name"]
    if spec["family"] == "arithmetic_factoring":
        # A role spelling is an alias only if it spells this model's exact sum of products.
        literal = "+".join(f"{a}*{b}" for a, b in spec["executable_model"]["terms"])
        if _math_text(old) == literal and literal == _math_text(request["stem_span"]):
            request["name"] = "value"
    for q in [*spec["quantities"], request]:
        if q.get("is_unknown") and q["name"] == old:
            q["name"] = request["name"]
        span = q["stem_span"]
        unit = v2_unit(q["unit"], stem=spec["stem"], span=span)
        q["unit"] = canonical_unit(unit, role=q["name"], span=span)
    return spec


def verify_normalized_v2(primary, independent, *, stem=None):
    from audit.v3_vceg.formal import verify_dual_formalization
    return verify_dual_formalization(normalized_spec(primary), normalized_spec(independent), stem=stem)
