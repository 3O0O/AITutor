"""VCEG v3 executable verification and private handoff receipts."""
from .dual_align_v3 import BaselineAudit, DualAlignment, audit_baseline_math, verify_dual_formalization_v3
from .ir import (ConstraintNode, DomainInvariant, ExecutableProblemGraph, ObjectiveSpec, RequestedSlot,
                 SolutionGraph, SolutionStep, SymbolSpec, active_invariants, canonical_hash, canonical_unit)
from .normalized_v2_adapter import verify_normalized_v2
from .sandbox_solver import SolverResult, check_sat, expression_equivalent, solve_graph
from .transfer_verify_v3 import (TRANSFER_CERTIFICATE_SCHEMA, FactorWitness, PartitionAdaptation,
                                 TransferCertificate, TransferProposal, verify_transfer_v3)
from .work_left_guard import (WORK_LEFT_RECEIPT_SCHEMA, WorkLeftReceipt, check_work_left,
                              coverage_obligations, public_closure, require_open_decision)

__all__ = [
    "BaselineAudit", "ConstraintNode", "DomainInvariant", "DualAlignment", "ExecutableProblemGraph",
    "FactorWitness", "ObjectiveSpec", "PartitionAdaptation", "RequestedSlot", "SolutionGraph",
    "SolutionStep", "SolverResult", "SymbolSpec", "TRANSFER_CERTIFICATE_SCHEMA", "TransferCertificate",
    "TransferProposal", "WORK_LEFT_RECEIPT_SCHEMA", "WorkLeftReceipt", "active_invariants",
    "audit_baseline_math", "canonical_hash", "canonical_unit", "check_sat", "check_work_left",
    "coverage_obligations", "public_closure", "require_open_decision",
    "expression_equivalent", "solve_graph", "verify_dual_formalization_v3", "verify_normalized_v2",
    "verify_transfer_v3",
]
