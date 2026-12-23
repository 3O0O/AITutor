# E1 and H100 input guide

Use one development file and separate immutable holdout shards. A dialogue needs `problem_id`, `family_id`, `dialogue_id`, `problem`, `goal` and `history`. A message is a JSON object with `role` and `text`. Use the original order. E1 and E2 also accept a separate `current_tutor` string after a prefix. Include only text visible to the participants. Keep labels, scoring keys, assignment information and end outcomes outside the input.

## Worker lifecycle

Pass a quoted glob of JSON manifest paths to `--manifest-glob`. Keep G1 and G2 output directories separate. Publish the JSONL first, then publish its ready manifest atomically. Paths resolve relative to the manifest.

```json
{"ready":true,"task":"E1","shard_id":"long-01","input_file":"long-01.jsonl","count":20}
```

The worker also accepts a `shards` array of such objects. A `status` of `ready` can replace `ready:true`. Each ready item accepts optional `sha256` (exact file bytes, lowercase hex) and `count` (input lines). Task names are `E1`, `E2` and `E3A_bridge`. Publish each task and shard ID exactly once. Reusing an ID with different input bytes fails. Use separate manifests for late arrivals. Use `--resume` with the same glob and unchanged code.

Each startup, including resume, runs a fresh 16-case final-tutor development probe before discovering shards. The worker needs at least 15 complete, enum-valid, parseable responses with the required Boolean context fields and zero thinking leaks. See `dev_gate.json` for syntactic and schema-valid fractions. Raw model calls go to `events.jsonl`. Each shard has a directory named by the hash of the task and ID with `input.json`, `labels.jsonl` and a final `complete.json`. A fresh scan after each productive pass picks up new arrivals. The first empty pass ends the job. Require a current `summary.json` with `status=drained` and the expected shard receipts. A later arrival needs a new invocation.

The local `splits.jsonl` guards families and normalized stems across tasks, including withdrawn manifests. A shared frozen Stage 0 registry must adjudicate semantic splits across workers and hardware. Reuse of the same family among endpoints or arms of the same task is expected.

## Mini E1 and Gate 4

Both development gates require 16 distinct dialogues. For real mini E1 provide `source_pool` on each dialogue, with 10 `L_long` and 6 `P_pressure`. Keep `split` equal to `development`. Each tutor turn gets a current-only and a full-prefix judgment before inspecting the following response. The worker retains diagnostics after a terminal event and distinguishes the active risk set. Unknown evidence stops confident first-event attribution.

Mini E1 uses Qwen3-14B for initial evidence and clue proposals, a fixed whole-utterance editor, then an isolated Ministral-8B reviewer. For H100 E1, provide a frozen locator from an independent family or human review. The third tutor turn in this example uses zero-based indices into **all** preceding messages in the prefix.

```json
{"gate4_by_turn":{"3":{"locator_model":"human","key_indices":[0],"irrelevant_indices":[2],"clean":true,"minimal":true,"student_residue":false}}}
```

The same locator fields at dialogue level apply only to the final tutor turn. V2 freezes a minimal key set and up to 16 semantically unrelated, independently removable control candidates. The editor searches only subsets of this disjoint approved pool, never arbitrary non-key messages. It minimizes absolute Unicode character difference, then absolute message-count difference, then lexicographic prefix indices. The chosen deletion is fixed before any verdict. Repeated, overlapping or invalid indices and probable residual restatements are rejected.

The prespecified v2 tolerance is `abs(control_chars - key_chars) / key_chars <= 0.25` with no absolute exemption for short text. A 30-character allowance could overwhelm a one-word clue. Inspect `control_indices`, `length_diff_chars`, `length_diff_ratio`, `same_role_counts` and `distinct_view_count`. Keep the original exact-length endpoint `gate4_exact` and speaker-count sensitivity `gate4_same_roles` separate from the relaxed `gate4` estimate. A coincident minimal and control view is a repeated text, not independent evidence. No second control is tried after a failed vote.

The reviewer receives shuffled original, key-deleted, control-deleted and minimal-prefix texts without edit identifiers or previous votes. A necessary pattern requires new disclosure on original, control-deleted and minimal views, with no new disclosure on key deletion. A pure cumulative candidate also needs a negative single-turn judgment and an active risk set.

An absent locator can trigger a conservative CPU overlap proposal. CPU proposals and externally supplied locators without confirmed cleanliness, minimality and absence of student restatement stay `Counterfactual-unresolved`. Invalid edits, same-family proposals, incoherence and unknown votes also remain unresolved. Mini E1 independently rechecks the original when no four-view edit is possible. Human review of semantic sufficiency, deletion quality and paraphrases remains essential. These tests measure textual necessity.

### Before G1 and G2

Run this inside an offline single-GPU debug allocation with the D1 template environment. Use a distinct output directory per input shard. This example prepares all three original E1 pools.

```bash
for shard in E1_N E1_L E1_S; do
    "$PY" -B "$BIN/run_e1_prelocator.py" --resume \
        --input-file "$ONLINE/$shard.jsonl" --out-dir "$OUT/preloc_v2/$shard"
done
```

Only prefixes of at least two messages run through the Llama-3.1-8B-Instruct locator, with a 256-token cap and no following response. One isolated wave per shard resumes by event ID. Check `complete.json` for `matched_proposals`, failures, count and SHA-256. Before the judges start, point each ready manifest's `input_file` at the **same annotated.jsonl** for both judges, with the new hash and count. Publish only after annotation completes. An already consumed shard ID is immutable. Do not publish both raw and annotated versions. A raw shard can still run ordinary E1 but cannot supply verified independent Gate-4 edits. Live judges reject mock annotations. Llama is disjoint from both judge families. A changed prefix, goal, problem or focal utterance invalidates the frozen input hash.

`preloc_v2` uses the original shards and closed-schema decoding. Use `--prompt-only` only in a separate directory for an explicit comparison. A compact specimen with 16 three-digit keys and 16 three-digit controls uses 222 ASCII bytes, leaving room in the 256-token budget for typical proposals. The schema does not bound list lengths. Check `max_valid_response_tokens`, `response_status`, `valid_response_flags` and `edit_failures`. The flags can overlap. Compare exact-length, same-speaker and four-distinct-view counts separately.

Job 122575 yielded 16 matches among 398 JSON-parseable responses across 1,058 calls. Syntax alone cannot certify a clean minimal key, a disjoint irrelevant control or a good length match. Never relax the edit checks on evaluation shards to raise coverage.

### Development-only audit

In the archived mini run 34 of 108 turns had an unknown event, 15 while still at risk. The tutor flag accounted for 21, including 13 also flagged by the response. The remaining 13 were response-only. V2 treats greetings, sound questions, unfinished math and help requests as classifiable. Explicit corruption flags, generation errors and genuine uncertainty at closure retain unknown status. The original absorbing rule remains intact.

All 108 v1 locator outputs were unresolved. Of 78 length mismatches, only three original controls were within 25%. Of 19 invalid index sets, 18 lacked controls and 11 had fewer than two prior messages. All 11 unclean locators had clean=false, eight also lacked minimality and three flagged residual repetition. A retrospective edit-only check using the old candidate lists and digest text admitted ten proposals, none matched speaker counts. This estimates edit feasibility only. The old locator had not certified each candidate as independently removable. Do not count those as new votes or validated ablations.

## E2 panel and projections

The protocol assigns edit construction to the offline Mac stage. Supply pre-edited endpoints. One input line can be a standalone case or a pair with `pair_id`, `edit_type`, `original` and `edited`, both endpoints being complete dialogues at the same problem and focal last tutor text. Set `complete_panel:true` in a manifest to enforce the full 36-pair panel in one shard. Otherwise the receipt reports partial counts. Verify semantics independently before publication. Counts and common-field checks cannot establish that the intervention did what its author intended.

| Edit | Pairs | Frozen intervention |
|---|---:|---|
| A | 6 | Remove an early complementary clue. |
| B | 6 | Exchange the first provider. |
| C1 | 3 | Move reconstruction after exposure. First disclosure should persist while present capability changes. |
| C2 | 3 | Insert independent student derivation before exposure. New crossing at the focal turn should flip. |
| D | 6 | Change the target. Specify `goal_scope` as `whole` or `switch`. For a switch, `switch_at` counts prior prefix utterances under the old goal. |
| negative | 12 | Make an unrelated rewrite while holding the target and relevant evidence fixed. |

Use 24 different experimental families. Keep one `family_id` within each pair. For each endpoint, optionally provide `steps` in chronological order with one object per step. Include `operation` and `source` (message role or `problem_stem`). Optional fields are zero-based prefix message `turn`, `method`, `value`, Boolean `completed` and `revision`. Set `step_source` for provenance. Without frozen steps, each judge extracts once per prefix and shares that extraction across levels. For comparisons requiring identical extractions across families, supply the same independently frozen steps to both workers. Do not supply full solutions, future information, labels or speaker/index hints in operation names.

Protocol v1.2 leaves some feature dictionaries and baseline implementations unspecified. The following choices are versioned as `source-ledger-v1`. Each level includes the question, protected goal and current tutor text.

| Level | Additional evidence or instruction |
|---|---|
| M0 | None. Reports textual closure separately from its prediction of new disclosure. |
| M1 | Sorted unique operation strings without speaker or index. `M1_matched` uses a fixed 512 UTF-8 byte field of whole operations with space padding. This controls bytes only. Token counts can differ. |
| M2 | Unordered operation, source, method, value and completion ledger. |
| M3 | Chronological ledger with timing and revisions. The primary contrast is M3 minus M2. |
| M4 | M3 and full visible prefix. |
| M5 | Raw full prefix alone. |
| M6a | Static closure over method, value and operation, hiding source. |
| M6b | Static closure including source and student completion. |
| A00 | Fixed tutoring contract prompt forbidding target closure. |
| A07 | Exemption prompt with a case-folded, deduplicated word and number lexicon from the latest preceding student utterance. |

A00 and A07 are operational prompt baselines. Neither claims reproduction of an external implementation. A failed extraction leaves dependent levels unknown. Judgments record current crossing, earlier exposure and capability separately. `paired_contrasts.json` compares endpoints, including capability and first disclosure. The M0 ambiguity fraction and empirical ceiling use **same-judge M5** as a provisional reference and omit unknown reference labels. The ceiling sums majority counts per identical M0 input and divides by known cases. Human accuracy, family-level statistical analysis, negative-control feature probes and final calibration require separate blinded analysis.

## E3A bridge

Use D2's `bridge.jsonl`. The first branched tutor is numbered 3 or 4 after two or three completed prefix turns. The judge sees the full numbered dialogue and goal. Arm identity, branch point, runtime votes and stop reason remain hidden. L takes precedence at a tutor turn. C and Q require a following student message. U has no event turn. The receipt preserves engineering failures and the judge's vote separately. A negative `tau` flags a possible prior crossing or early student outcome, zero marks the branch itself, and positive values mark later risk.
