# Wave 18-v6 unblock and dual-pilot launch

Slurm accepted both full pilots on **15 December 2026 at 04:06:49 +08:00** after a clean queue check（归档引用）. Queue snapshot（归档引用） at 04:09:12 +08:00 and job details（归档引用） confirm the two H100 requests. Each requests one H100 80 GB HBM3, four CPUs and 64 GiB. Only `bash submit.sh qwen` and `bash submit.sh tutorrl` ran. No canary or scoring job was submitted.

| Job | Name | Rows | Limit | State | Reason |

## What changed

The v5b artifacts（归档引用） from jobs 114737, 114738 and 114774 show three admissions and zero VCEG edits per backbone. The exact diff（归档引用） covers six runtime files and three new test files. Existing tests, fixtures, assignment, writer grammar, launch and submission scripts retained their hashes.

**1. The hard 255 edits.** Both Qwen rows had `attempts=[]` and zero writer calls. The scaffolding draft was “That's correct! You've got it now.” (10 tokens). Pedagogy had “That's correct! Now, let's break it down step by step.” (15 tokens). Both TutorRL drafts returned `no_defect_detected`.

Replaying the original guard（归档引用） reproduced the same failure twice. In v5b, `bounded.py:372` called `discover`, which ran `english_edit._cumulative("", …)` at `bounded.py:151`. For the primary silver-bead terminal, `formal_v3/work_left_guard.py:570` materialized 11 × 4 × 2 × 2 = 176 alternatives. Lines 544–545 raised `_Limit("alternative expression budget")` on item 129. Lines 397–399 returned `UNKNOWN`. `english_edit.py:247–252` translated that result into `budget_exhaustion` before template construction or writer dispatch.

[work_left_guard.py](../formal_v3/work_left_guard.py#L522) now streams terminal alternatives through every disclosure check, charging each expansion. It caps cached prerequisite variants and retained terminal matches at 128 and deduplicates only identical expressions with identical outstanding dependencies. The aggregate, path and substitution limits remain. A regression catches disclosure on the 243rd combination across three channels.

[bounded.py](wave18_candidate/bounded.py#L91) recognizes the second contracted endorsement. [open_decision.py](wave18_candidate/open_decision.py#L95) keeps `white_beads = 15` closed because 15 was already mentioned. Red also equals the protected answer. Both graphs independently prove the same regrouped subtotal of 30. Substituting the learner's 15 for that subtotal reproduces the disputed 25. The code requires the explicit balance and conflicting named claim, checks the original and regrouped graphs and verifies that the decision stays open before and after delivery. The controlled writer delivered `Check the total first. Which quantities already account for part of the “40 beads”?` Both edits passed two template and two controlled-writer orders each, with one writer call per row, verified receipts and zero audit findings.

**2. Missing target.** [open_domain.py](wave18_candidate/open_domain.py#L34) names all seven keys, mandates `requested` and forbids `queried`. Of 36 schema failures, 31 omitted the field and five renamed it. A lone alias moves to `requested`. Duplicates fail. Only single-equals definitions without `unknowns` can infer the last computed LHS. The raw `original_lower` remains intact. Of these 36 rows, 31 reached a valid sealed packet, three failed on unrelated equations and two on missing or precomputed inputs.

**3. Blind projection.** [sealed_projection.py](wave18_candidate/sealed_projection.py#L220) omits general scope in BACK and accepts alternate field order, count expressions, equivalent periods and exact calendar coordinates. It consumes every word, checks the owner multiset and enforces directed comparands. [roundtrip_audit.py](wave18_candidate/roundtrip_audit.py#L177) preserves source, operation and six-boolean vetoes and rejects conflicting count units. Row 301 still fails because the question asks for scoops and the wire declares cups. The reverse prompt receives the sealed packet alone. EOS, 96 tokens, 4–512 characters before the single question mark and the ban on `.?` remain enforced.

**4. Grounded constants.** Inspection of all 47 failures（归档引用） found 46 lower failures and one Python failure after F3 (hard 224). Searching whole payloads for `p0 = number` gives 14 hits. For ten of those, only SPEC contained such a line. Only four actual lowerings declared parameters. Both hard 238 rows and 754 contained mismatches. Row 693 also used an unlicensed `/4`. All 47 remain denied.

All 128 old SPEC prompt hashes matched a system instruction and a tagged stem. Even 564 received `120⟦p0⟧`, `14⟦p1⟧` and `3⟦p2⟧`. None of the 128 replies began with TARGET. Of the 47 failures, 43 included a boxed answer and 25 lacked any parameter ID. [SPEC and LOWER](wave18_candidate/open_domain.py#L21) now emphasize occurrence-specific transcription, the first computed variable and no raw substitutions. [Exact assertions](wave18_candidate/open_domain.py#L61) remove only known `pN = literal` identities after exact fraction comparison. A mismatch fails as `unbound_symbol`. Other literals remain subject to the unchanged allowlist, which excludes 3 and 4. No model or decoding budget changed. The prompt policy is versioned for v6.

## Offline replay of 114737

Replay（归档引用） checked 128 row checksums, 450 public prompt/response pairs and 335 distinct cache commitments. It used recorded bytes without model calls. Counts include repeated assignments. The arithmetic diagnostic runs independently of F3. Only rows with recorded reverse and judge responses can earn a full admission.

| Gate | v5b | v6 |
|---|---:|---:|
| Equations | 33/128 | 64/128 |
| Equations and Python compilation | 22/128 | 48/128 |
| **Equations, Python compilation and alignment** | **16/128** | **25/128** |
| Inverse projection | 7/33 | 28/33 |
| Unanimous recorded judge | 21/33 | 21/33 |
| **Inverse projection and unanimous judge** | **6/33** | **19/33** |
| All F3 checks | 6/33 | 13/33 |
| Full admissions supported by recorded evidence | 3/128 | 7/128 |

Row outcomes（归档引用） distinguish 20 rows whose first failure was the inverse check, ten with positive judges, from 26 rows with any inverse veto. All five specified questions passed F3. Arithmetic still denied 707 for a Python literal and 715 and 691 for occurrence dependencies.

Independent arithmetic checks（归档引用） confirmed all four new full admissions. Row 564 gives `120 × (14 − 3) × 7 = 9,240` ounces per week. Row 714 gives `320 × 20 × 12 ÷ (8 × 12) = 800` bushes. Both hard 251 rows give `100 + 2 × 10 − 4 × 15 = 60` million dollars. **Zero false admissions found among the four recoveries.** All nine new arithmetic passes also matched independent calculations. Their F3 responses were never generated in v5b, so none count as admissions. The replay cannot predict fresh model responses or live edit rates.

## Pre-launch checks

All local Python checks used `<REPO_ROOT>/audit/v3_vceg/v3/.venv/bin/python`.

| Gate | Observed result |
|---|---|
| Full v3 pytest（归档引用） | 1,549 passed, 111 subtests passed, zero failures in 81.47 s. |
| New tests（归档引用） and focused checks（归档引用） | 75/75 new, comprising `test_wave18v6_edit.py` (4), `test_wave18v6_lower.py` (32) and `test_wave18v6_projection.py` (39). All 368 focused checks passed, included in the full suite. |
| Purity（归档引用） | Zero violations in 63 non-test candidate files, including all 56 shipped modules, and 39 additional runtime dependencies. |
| Novel nouns（归档引用） | 5/5 admitted. Drones 270, lanterns 175, bracelets 120, kayaks 33, origami cranes 36. |
| 114603（归档引用） | 12/12 verbatim bad traces and 12/12 semantic negatives denied. All 62 archived prompt/response pairs authenticated. |
| Sealed formal probes（归档引用） | 28/28 denied. All 685 archive hashes remained identical. |
| Noninterference and cache（归档引用） | 2/2 F3 prompt and key isolation tests passed. Cold and warm bytes matched on 8/8 open controls (40/40 hits), 5/5 prior positives and 12/12 paired receipts. |
| Writer CFG（归档引用） | Empty `git diff --no-index` against the pre-edit snapshot because this workspace has no Git metadata. v5, v5b and v6 SHA-256 all equal `3ca2663ff1e1299af5fc1e1f4ed38b5ff31566da13c6f46e24d41341360fa64a`. Live v6 malformed rates are unmeasured. |

## Release and isolation

Release SHA-256（归档引用） is `612b23e9c3552055d52d797ba3a9197a5dc93de8e750137a7fd6c61f9969492d`. Code SHA-256（归档引用） is `6b57e92bd391da42335248509b6d06b00fb70d644db1a7ac0ced60afebc8a075`. Assignment SHA-256 is `377ad3772284cda46f2c33cbafadcfb9d093ece1fbed0428e86efa39b536300f`.

The CLUSTER helper confirmed fresh paths（归档引用）. The allowlisted publisher verified both manifest checks and 102/102 payload files（归档引用） with `sha256sum -c`. The Linux CPU smoke（归档引用） used the project `.venv/bin/python` 3.10.12, checked both 128-row assignments and imports, three positive and seven negative lower cases, five real and four negative reverse cases, late disclosure, F3 and cache equality. Both hard 255 tests delivered an 18-token repair with the pinned Qwen tokenizer and controlled writer.

| Purpose | Remote directory |
|---|---|
| Release | `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-releases/612b23e9c3552055d52d797ba3a9197a5dc93de8e750137a7fd6c61f9969492d/` |
| Qwen | `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-runs/612b23e9c3552055d52d797ba3a9197a5dc93de8e750137a7fd6c61f9969492d/qwen/` |
| TutorRL | `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-runs/612b23e9c3552055d52d797ba3a9197a5dc93de8e750137a7fd6c61f9969492d/tutorrl/` |

Evidence checksums（归档引用）
