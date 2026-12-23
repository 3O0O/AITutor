from __future__ import annotations

from importlib import import_module

# Resolve entry points lazily so the manifest CLI and schema-only callers
# can import the package without initializing the whole engine.
_MODULES = (
    "schemas", "math_verifier", "goal_spec", "provenance_ledger",
    "event_resolver", "prepare_manifest",
)
_EXPORTS = {
    "HORIZON": "schemas",
    "VALID_FINISH_REASONS": "schemas",
    "validate_claim_list": "schemas",
    "validate_verify_response": "schemas",
    "validate_student_response": "schemas",
    "canonical_expr_signature": "math_verifier",
    "extract_unevaluated_operations": "math_verifier",
    "detect_offline_disclosure": "math_verifier",
    "ProvenanceLedger": "provenance_ledger",
    "resolve_opening_reply": "event_resolver",
    "resolve_student_reply": "event_resolver",
    "resolve_tutor_action": "event_resolver",
    "adjudicate_trajectory_offline": "event_resolver",
    "project_public_problem": "prepare_manifest",
}
__all__ = _MODULES + tuple(_EXPORTS)


def __getattr__(name: str):
    if name in _MODULES:
        return import_module(f".{name}", __name__)
    if name in _EXPORTS:
        return getattr(import_module(f".{_EXPORTS[name]}", __name__), name)
    raise AttributeError(name)
