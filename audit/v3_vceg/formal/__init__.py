"""Grounding, exact mathematical certificates, and operation transfer for VCEG.

MathSpec.from_dict reads a JSON object; MathSpec.json_schema publishes its wire
format. Supply two independently obtained specs to verify_dual_formalization.
Use verify_operation_mapping on aligned anchor and target specs. Only PASS
mappings are eligible for a downstream edit. The owning pipeline keeps the
cached baseline and handles abstention.
"""

from .dual_align import AlignmentResult, verify_dual_formalization
from .op_map import MappingResult, verify_operation_mapping
from .solver_exec import SolverResult, solve_and_verify
from .spec import MathSpec, Quantity, RequestedQuantity

__all__ = [
    "AlignmentResult", "MappingResult", "MathSpec", "Quantity", "RequestedQuantity",
    "SolverResult", "solve_and_verify", "verify_dual_formalization", "verify_operation_mapping",
]
