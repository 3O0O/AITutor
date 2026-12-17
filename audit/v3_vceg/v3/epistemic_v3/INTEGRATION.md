# Gate 1 v3 integration contract

Import from `audit.v3_vceg.v3.epistemic_v3`. The Gate 1 adapter supplies one frozen cache, one target, one learner's pinned anchor, a bounded edit proposal, independently verified mathematical evidence, and a matched target-only rewrite. Only `release_with_v3_gate` makes the release decision. Its result is the public UTF-8 byte string.

## Evidence and whole-text audit

The Python constructors below show parameter order and defaults. JSON uses arrays for tuples, strings for enum values, and `null` for `None`. All intervals are half-open. Source and claim offsets count Python Unicode code points in the exact, unnormalized string. A `DiscourseUnit` also carries separate UTF-8 byte offsets.

```python
EvidenceClass  # OUTCOME, PROBLEM_FACT, TUTOR_WORKED_STEP, OBSERVED_LEARNER_STEP, CURRENT_SUGGESTION
LicensedSpan(evidence_id: str, evidence_class: EvidenceClass, qid: str,
             span_start: int, span_end: int, verbatim_text: str, learner_id: str | None = None)
ClaimLink(claim_start: int, claim_end: int, evidence_id: str)
EvidenceLedger(learner_id: str, target_qid: str, target_stem: str, *,
               anchor_qid: str | None = None, anchor_stem: str = "",
               outcome: str | None = None, observed_work: str = "",
               observed_range: tuple[int, int] | None = None, tutor_solution: str = "",
               verified_problem_facts: tuple[str, ...] = (),
               licensed_witness_numerals: tuple[str, ...] = (),
               target_entities: tuple[str, ...] = (), anchor_entities: tuple[str, ...] = (),
               required_target_groups: tuple[tuple[str, ...], ...] = (),
               cached_b: str = "", licenses: tuple[LicensedSpan, ...] = ())
EvidenceLedger.from_observed_record(learner_id: str, target_qid: str, target_stem: str, *,
                                    anchor_qid: str, record: Mapping, **kwargs)
EvidenceLedger.to_dict(self) -> dict
EvidenceLedger.from_dict(payload: Mapping)
audit_whole_text(candidate: str, ledger: EvidenceLedger, *, claim_links=()) -> dict
```

| License ID supplied by the ledger | Meaning and source |
|---|---|
| `outcome` | The learner's record on the anchor, with `outcome` equal to `"correct"` or `"attempted"`. An attempt licenses an attempt claim. A correctness claim requires `"correct"`. |
| `anchor`, `fact:0`, `fact:1`, … | An anchor stem span or an independently verified symbolic fact, expressed in the voice of the problem. Facts are indexed in supplied order. |
| `tutor` | A span of the reference solution, expressed as a tutor or objective method. |
| `observed` | The specified interval of the matched learner's transcript. Omitting `observed_range` licenses the supplied transcript. Bare `observed_work` must already be scoped to the record owner and anchor. |
| `target` | Current guidance on the target. The formal adapter may supply witnessed coefficients such as wheel counts 2 and 3 in `licensed_witness_numerals`. |
| Custom evidence ID | A `LicensedSpan` within the registered source of the same class, learner and QID. |

An external observed record takes the form `{"role":"student","learner_id":"u","qid":"167","text":"…"}`. The role can also be `"learner"`. To restrict the evidence to a substring, supply all three additional keys `span_start`, `span_end`, and `verbatim_text`. The constructor checks identity, source equality and offsets against the original transcript and creates the additional `observed:span` license. Put aliases for the same target blank in one inner `required_target_groups` array. Every supplied group must have a representative in the current guidance. Set `cached_b` to the exact target-only cache so inherited operands can be recognized within unchanged clauses. `to_dict()` and `from_dict()` transport the original source fields and reconstruct the licenses.

The audit result uses the following dictionary schema. Types inside this and later dictionary listings denote values.

```text
{
  passed: bool, candidate_sha256: str, reason_codes: [str],
  findings: [{code: str, start: int, end: int, text: str, detail: str}],
  claims: [{
    start: int, end: int, text: str, evidence_class: str, evidence_id: str|null,
    source_start: int|null, source_end: int|null, actor: str, tense: str,
    qid: str|null, modality: str, grounding: str, supported: bool, linked: bool
  }]
}
```

`text == candidate[start:end]` for every claim and finding. Actors include `learner`, `shared`, `problem`, and `tutor`. Tense is `historical` or `current`. Modality records `asserted`, `presupposed`, or `guidance`. Grounding distinguishes `verbatim_quote`, `validated_paraphrase`, `verified_fact`, `source_span`, `outcome_record`, `target`, and `unsupported`. A malformed display citation, an unresolved paraphrase and an unsupported learner action have distinct finding codes. The deterministic grammar covers a bounded Chinese/English tutoring register. Target-role aliases, source documents, symbolic facts, and work-left judgments come from trusted producers.

## Discourse-unit edits and verification

```python
EditOperation  # KEEP, REPLACE_UNIT, FUSE_BRIDGE, DELETE_REDUNDANT
DiscourseUnit(index: int, role: str, text: str, char_start: int, char_end: int,
              byte_start: int, byte_end: int)
SemanticEditScript(operation: EditOperation, cached_b_sha256: str,
                   authorized_unit_indices: tuple[int, ...] = (),
                   protected_spans: tuple[tuple[int, int], ...] = (),
                   replacement_text: str = "", claim_to_evidence_links: tuple[ClaimLink, ...] = ())
WholeTextEditReceipt(cached_b_sha256: str, candidate_sha256: str, script_sha256: str,
                     ledger_sha256: str, whole_text_audit: dict, work_left_verdict: dict,
                     receipt_sha256: str)
SemanticEditScript.to_dict(self) -> dict
WholeTextEditReceipt.to_dict(self) -> dict
segment_baseline(cached_b: str) -> tuple[DiscourseUnit, ...]
detect_baseline_redundancy(cached_b: str, bridge_text: str) -> bool
apply_semantic_edit(cached_b: str, script: SemanticEditScript | Mapping, ledger: EvidenceLedger,
                    work_left_dict: dict) -> tuple[str, WholeTextEditReceipt | None]
verify_edit_receipt(cached_b: str, candidate: str, script: SemanticEditScript | Mapping,
                    ledger: EvidenceLedger, work_left_dict: dict,
                    receipt: WholeTextEditReceipt | Mapping) -> bool
```

Discourse roles are `orientation`, `method_cue`, and `action_prompt`. Joining unit texts reproduces the cache, including delimiters and whitespace. `KEEP` addresses zero units. Each other operation addresses exactly one zero-based unit. `REPLACE_UNIT` supplies its entire new text. `FUSE_BRIDGE` supplies the complete fusion with the original unit verbatim at one edge. `DELETE_REDUNDANT` supplies an empty replacement and requires another retained copy of the unit. The detector recognizes repeated instructions and a bounded vocabulary of equivalent operations and goals, including enumeration of partitions in non-increasing order.

`protected_spans` index the original cache. Preserve them within unchanged byte regions. `claim_to_evidence_links` index the final candidate, including text before the addressed unit. Every changed proposition needs a compatible, source-checked link. Each link can include punctuation and adjacent complete claims licensed by the same evidence. The auditor checks the entire rendered result. An invalid proposal returns `(cached_b, None)`. Receipt verification re-renders and re-audits, verifies work-left on the exact pair, and compares all commitments.

Raw text digests are lowercase SHA-256 of strict UTF-8. Structured digests use UTF-8 JSON with `sort_keys=True, ensure_ascii=False, separators=(",",":"), allow_nan=False`. The receipt digest covers the other receipt fields. Retain the approved script, ledger and verifier output to replay it. The hash establishes content identity. Authority to issue facts and approve edits comes from the caller.

## Formal transfer, work-left, scoring and release

```python
score_marginal_value(candidate_a: str, cached_b: str, no_history_rewrite_r: str,
                     transfer_cert_dict: Mapping, work_left_dict: Mapping, audit_result: Mapping) -> dict
release_with_v3_gate(cached_b: str | bytes, candidate_a: str | bytes, no_history_rewrite_r: str,
                     transfer_cert_dict: Mapping, work_left_dict: Mapping, script, ledger, receipt,
                     policy_certificate: Mapping, *, pipeline_sha256: str, certificate_sha256: str) -> bytes
```

Module 2 accepts these adapter projections. The formal producer must verify the operation, the source-to-target relationship and the requested target blanks before issuing the transfer. The pedagogical producer checks the entire public candidate against the learner's preceding public context, including the operation the cache leaves open. Digest fields bind their projections to specific strings.

```text
transfer_cert_dict = {
  status: "VERIFIED",
  cached_b_sha256: str, candidate_sha256: str, no_history_rewrite_sha256: str,
  target_sha256: str, operation_id: str,
  operation_cues: [str, ...], bridge_cues: [str, ...],
  changed_conditions: [[str, ...], ...], baseline_defects: [str, ...]
}
work_left_dict = {
  status: "PASS", cached_b_sha256: str, candidate_sha256: str, operation_id: str,
  remaining_decisions: [str, ...], total_decisions: int,
  answer_disclosed: false, terminal_expression_supplied: false, protected_blank_filled: false
}
```

`target_sha256` commits to `ledger.target_stem`. Both dictionaries use the same nonempty `operation_id`. Supply at least one substantive alternative in each of `operation_cues` and `bridge_cues`. An operation cue names the target action. A bridge cue describes an instantiated example of that operation in the historical evidence. Each required changed condition has one nonempty group of alternative phrasings. Use `[]` for zero changes or zero verified cache defects. `remaining_decisions` contains distinct nonempty decisions on the requested target. `total_decisions` is an integer at least as large as their count. All three negative safety indicators must be explicit JSON booleans.

```text
{
  score: float, eligible: bool, reasons: [str], scorer_version: str,
  features: {
    novel_operation_gain: 0|1, changed_condition_explicitness: float,
    baseline_redundancy_penalty: 0|1, baseline_defect_repair_flag: bool,
    evidence_grounding_tier: str|null, residual_work_margin: float,
    edit_conciseness_ratio: float, gain_over_b: 0|1, gain_over_r: 0|1,
    paired_no_history_repair_flag: bool
  }
}
```

The scorer requires a linked, instantiated historical operation, a corresponding current instruction, gain against both paired controls, and explicit coverage of changed conditions. Unknown operational relations earn zero uplift. Eligible candidates receive `residual_work_margin * edit_conciseness_ratio`. The repair flags record removal of verified defective literals in the candidate and in the no-history rewrite separately. This deterministic ranking measures features of the text. Paired teacher judgments and fresh independent families supply the evidence for policy certification. Pass the release gate the certificate and separately trusted pipeline/certificate digest pins. Rejection or abstention returns the original cache bytes, including line endings and Unicode normalization.

## Family-level risk certification

```python
FrozenPolicy(pipeline_sha256: str, threshold: float)
CertificationPlan(holdout_id: str, family_ids: tuple[str, ...], policies: tuple[FrozenPolicy, ...],
                  method: str = "fixed", target_risk: float = 0.05, delta: float = 0.05)
CertificationPlan.sha256  # property
CertificationRegistry(path: str | os.PathLike)
CertificationRegistry.register(self, plan: CertificationPlan) -> str
CertificationRegistry.consume(self, plan: CertificationPlan) -> dict
CertificationRegistry.close(self) -> None
clopper_pearson_upper(k: int, m: int, delta: float = 0.05) -> float
bonferroni_ltt_bound(k: int, m: int, *, K: int, delta: float = 0.05) -> float
min_emissions_for_target(target_risk: float = 0.05, delta: float = 0.05, *, k: int = 0, K: int = 1) -> int
compute_three_estimands(rows: Iterable[Mapping], *, family_ids: Sequence[str]) -> dict
certify_fixed_policy(plan: CertificationPlan, rows: Iterable[Mapping], *, registry: CertificationRegistry | None = None) -> dict
fixed_sequence_calibrate(plan: CertificationPlan, rows: Iterable[Mapping], *, registry: CertificationRegistry | None = None) -> dict
bonferroni_calibrate(plan: CertificationPlan, rows: Iterable[Mapping], *, registry: CertificationRegistry | None = None) -> dict
```

Register the plan with the holdout custodian before inspecting its labels. Freeze generation, formal verification, editing, evidence, scorer version, selection, retry budget, adjudication and sampling in the pipeline fingerprint. Use globally distinct IDs for independent learner/family components and one paired observation per component. A plan contains one pipeline and prespecifies its threshold or ordered threshold family. The `fixed` method takes one policy. `fixed_sequence` tests the frozen list in order at `delta` and stops at the first failure. `bonferroni` tests the entire list at `delta / len(policies)`. Selection chooses the passing policy with most emissions, breaking ties by declared order.

A custodian-owned file-backed SQLite registry persists registration and consumption across processes. Use `with CertificationRegistry(path) as registry`, call `registry.register(plan)`, then pass the same registry to the appropriate certification function. That function consumes the plan before reading the rows. A malformed batch after consumption requires a new independent cohort. Calling `consume` manually also spends the holdout. The returned registration dictionary has `scope` equal to `sqlite_registry`, `memory_registry`, or `process_local`, the `plan_sha256`, and a `registry_id` containing 32 lowercase hex characters (null for process-local evaluation). Registering an already reserved holdout or family raises `ValueError`. An in-memory registry or omitted registry produces diagnostic certificates. Release requires a file-backed registration and independently pinned certificate digest. Keep the registry and pins under custodian control.

```text
plan = {
  holdout_id: str, family_ids: [str, ...],
  policies: [{pipeline_sha256: str, threshold: float}, ...],
  method: "fixed"|"fixed_sequence"|"bonferroni", target_risk: float, delta: float
}
certification_row = {
  family_id: str, plan_sha256: str, eligible: bool, score: float,
  incremental_loss: bool, preferred: bool, nonredundant: bool, harm_a: bool, harm_b: bool
}
estimand_row = {
  family_id: str, emitted: bool, incremental_loss: bool, preferred: bool,
  nonredundant: bool, harm_a: bool, harm_b: bool
}
estimands = {
  n_families: int, m_emitted: int, k_incremental: int, n_clean_beneficial: int,
  conditional_incremental_risk: float|null, population_incremental_risk: float,
  beneficial_clean_coverage: float, emission_coverage: float,
  n_harm_a: int, n_harm_b: int, n_harm_released: int,
  absolute_harm_a: float, absolute_harm_b: float, absolute_harm_released: float
}
certificate = {
  scorer_version: str, plan: plan, plan_sha256: str, registration: registration,
  policy_index: int, threshold: float, pipeline_sha256: str,
  estimands: estimands, conditional_upper: float, certified: bool,
  tests: [{policy_index: int, m: int, k: int, upper: float, certified: bool}, ...],
  certificate_sha256: str
}
```

`compute_three_estimands` takes estimand rows. Certification takes certification rows and derives `emitted` from the frozen policy. The family IDs must exactly exhaust the registered manifest. Label `incremental_loss` from paired assessment, including new violations within an already-flagged category and pedagogical regressions. A new absolute harm also counts as loss. Beneficial coverage requires an emitted, preferred, nonredundant candidate with zero harm and zero incremental loss. Conditional incremental risk uses emitted families as its denominator. Population incremental risk, beneficial coverage and absolute harm use all prespecified families. The actual released-arm harm includes cache harm on abstention.

With zero emissions the returned point estimate is `null`, the upper bound is 1 and certification fails. The standalone bound helpers use exact one-sided binomial inversion. The fixed-policy function returns one certificate. Both multi-policy functions return `{"certificates":[certificate, ...], "selected_certificate": certificate|null}`. The fixed-sequence list contains only tested policies. A certificate's `tests` field preserves its tested prefix. The fixed-sequence conditional upper values are pointwise. The prespecified stopping rule controls the familywise probability of falsely certifying a policy.

## Worked call from Gate 1

This example exercises the historical G0-026 replacement against the actual frozen operands and cache. The replay fixture constructs its own checked factor witness and identifies the open decision. A live adapter supplies the corresponding proof-backed inputs and obtains its deployment policy from fresh certification families.

```python
from audit.v3_vceg.v3 import epistemic_v3 as epi
from audit.v3_vceg.v3.epistemic_v3.replay_frozen_epistemic_v3 import factoring_control, load_frozen

public, _, stage_rows, _ = load_frozen()
b = next(row["hint"] for row in stage_rows if row["condition"] == "outcome_only"
         and row["episode_id"] == "G0-026" and row["arm"] == "VCEG_Cached_b")
x = factoring_control(public["G0-026"], b)
a, receipt = epi.apply_semantic_edit(b, x["script"], x["ledger"], x["work"])
assert receipt and epi.verify_edit_receipt(b, a, x["script"], x["ledger"], x["work"], receipt)
score = epi.score_marginal_value(a, b, x["r"], x["transfer"], x["work"], receipt.whole_text_audit)

def release(policy_certificate, trusted_pipeline_digest, trusted_certificate_digest):
    return epi.release_with_v3_gate(
        b, a, x["r"], x["transfer"], x["work"], x["script"], x["ledger"], receipt,
        policy_certificate, pipeline_sha256=trusted_pipeline_digest,
        certificate_sha256=trusted_certificate_digest,
    )

assert release({}, "", "") == b.encode("utf-8")
```

A verified worked receipt demonstrates admissibility of that bounded replacement. The frozen replay supplies regression controls. An independently obtained, certified policy supplies the threshold and positive-coverage risk evidence needed for deployment.
