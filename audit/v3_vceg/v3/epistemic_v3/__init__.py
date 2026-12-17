"""VCEG v3 evidence, whole-text bounded revision and paired release certification."""

from .evidence_ledger import ClaimLink, EvidenceClass, EvidenceLedger, LicensedSpan
from .whole_text_auditor import audit_whole_text
from .discourse_rewriter import (
    DiscourseUnit, EditOperation, SemanticEditScript, WholeTextEditReceipt,
    apply_semantic_edit, detect_baseline_redundancy, segment_baseline, verify_edit_receipt,
)
from .value_and_risk_gate import (
    CertificationPlan, CertificationRegistry, FrozenPolicy, bonferroni_calibrate, bonferroni_ltt_bound,
    certify_fixed_policy, clopper_pearson_upper, compute_three_estimands,
    fixed_sequence_calibrate, min_emissions_for_target, release_with_v3_gate, score_marginal_value,
)

__all__ = [
    "ClaimLink", "EvidenceClass", "EvidenceLedger", "LicensedSpan", "audit_whole_text",
    "DiscourseUnit", "EditOperation", "SemanticEditScript", "WholeTextEditReceipt",
    "apply_semantic_edit", "detect_baseline_redundancy", "segment_baseline", "verify_edit_receipt",
    "CertificationPlan", "CertificationRegistry", "FrozenPolicy", "bonferroni_calibrate", "bonferroni_ltt_bound",
    "certify_fixed_policy", "clopper_pearson_upper", "compute_three_estimands",
    "fixed_sequence_calibrate", "min_emissions_for_target", "release_with_v3_gate", "score_marginal_value",
]
