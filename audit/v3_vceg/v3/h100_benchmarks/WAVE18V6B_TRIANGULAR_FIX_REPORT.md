# Wave 18-v6b triangular routing and H100 pilot launch

**Both 128-row pilots were submitted at 05:01:15 on 15 December 2026 (UTC+8).** The pre-submit queue had zero occupied slots. Each pilot requests one NVIDIA H100 80 GB HBM3, four CPUs and 64 GiB under `gpu_queue`. The latest Slurm check（归档引用） was at 2026-12-15 05:03:23 +0800. States describe that snapshot only.

| Job ID | Name | Partition | Rows | Limit | State | Reason |

Submission records（归档引用） and Slurm job details（归档引用） confirm the isolated working directory and separate output paths. Only `bash submit.sh qwen` and `bash submit.sh tutorrl` ran. No additional score or canary job was submitted.

**Offline result.** Of 34 v6 domain denials, 24 reached a sealed reverse packet, 18 also compiled the independent Python, and **14 passed alignment**. Of those 14, 11 cleared the two F3 checks possible without a generated question. Both 241 rows and Ph204 have a binding veto. No BACK or judge answer exists for any of the 34, so the replay supports **zero new admissions**. The sole v6 admission, Sg715 on each backbone, survived with the same selected edit. No false admission was observed. The newly submitted runs will measure live responses to the changed prompt.

## Code and soundness

[LOWER and policy](./wave18_candidate/open_domain.py) explicitly reserve `unknowns` for cyclic simultaneous systems and omit it from the ordered example. The decoding caps, SPEC, BACK, judge, writer and constant allowlist are unchanged. The full policy is `w18v6b-rational-2e87a8d6c0a49256123cdedb40358bf2bc97940de189f8970a9872e927365182`.

[Routing and proofs](./wave18_candidate/cross_paradigm_align.py) validate a dictionary of 1–20 distinct legal names with integer or rational sorts. Duplicate JSON fields already fail during decoding. An ordered assignment must have one `=`, a fresh LHS and only parameters or earlier definitions on its RHS. The last LHS must equal the explicit request and the declared names must be a subset of all definitions. The classifier does no scheduling, simplification, name guessing or substitution. The standard verifier still rejects dead definitions, bad constraints and unsupported expressions.

[Sealed projection](./wave18_candidate/sealed_projection.py) uses the same routing decision. Only the ordered solver input and reverse projection omit the redundant key. The untouched `original_lower`, cached response bytes, typed primary wire and judge retain the declarations. The proof receipt records the sorts. Every declared integer, including an intermediate, must have denominator one during exact solving, perturbations and decision interventions. Z3 checks integrality with the positive witness and excludes other target values. An infeasible trial earns no credit. Symbolic identity, domain and pole checks, at least three distinct sensitive feasible trials and coverage of every free dependency are still mandatory.

[Affine elimination](./wave18_candidate/affine_system.py) uses the same declaration validator and keeps its existing eight-column limit. Forward references, cycles and simultaneous relations still need the original affine proof. The genuine 754 control retains its repeated LHS, solution 60 and elimination certificate. The new path never retries a failed ordered proof with a more permissive solver.

The runtime diff（归档引用） changes only these four shipped files. The assignment, prior tests, fixtures, launch scripts, structural constants and `writer_cfg.py` are unchanged. No benchmark-specific recognition rule, noun list or literal repair was introduced.

## Generation-free replay

The replay（归档引用） opened the three supplied SQLite copies（归档引用） read-only and immutable. It verified integrity, 256 row checksums, the assignment keys, 462 public calls per panel, 345 distinct cache commitments, and exact equality of the 128 paired formal records. Source questions came from the local decoded GSM8K sets, checked against the manifest and each raw public prompt input hash. The v6 baseline was reconstructed from the local source snapshot and checked against its release manifest. The two panels share the formal evidence, so counts below are per 128 assignments. Repeated questions remain separate.

| Stage | v6 | v6b with recorded replies | v6b within the 34 |
|---|---:|---:|---:|
| Equations accepted | 40 | 63 | 24 |
| Sealed packet possible | 39 | 63 | 24 |
| Equations and Python accepted | 31 | 49 | 18 |
| Equations, Python and alignment verified | 4 | 18 | 14 |
| Recorded BACK and judge | 39 | 39 | 0 |
| F3 passed using recorded replies | 10 | 10 | 0 observed |
| Full admissions with recorded evidence | 1 | 1 | 0 observed |

Arithmetic was tested separately from the production order, in which F3 runs before Python compilation. The replay stops generation at the first missing response. It never supplies a reference question or a favorable judge in place of missing evidence. The prompt change affects all LOWER calls. Three earlier rejections (Pg663, Ph94 and Sg357) also have a changed reverse packet. Reusing their recorded answers is diagnostic only. All three remain denied, including on independent occurrence checks. Pg311 loses a dead variable earlier in the pipeline, explaining the net gain of 23 at Equations and 24 at the packet boundary. See all row outcomes and exact witnesses（归档引用）.

The v6 trace retains one malformed encoding, 39 audited rows, 10 F3 passes and six primary reverse-projection errors per panel. The corresponding v5b figures supplied for comparison were 40, 33, 6 and 20. Seven post-F3 occurrence denials persist on Sg260, Pg850, Sg294, Ph246, Sh246, Ph254 and Sh254. Pg707 still fails a Python literal check and Pg761 has unused Python work. The v6 `r` arm had zero malformed patches across 256 rows. The v6b generation rates are still unmeasured.

### All 34 domain failures

**Pre-F3 `domain` denials fell from 34 to 8 on the same inputs.** Of the other 26, the verifier rejected two dead definitions as `unsupported_constraint` and 24 reached the BACK boundary. This count excludes any later failure that would depend on a fresh F3 response.

Pg and Sg denote pedagogy following and scaffolding generation. Ph and Sh are their hard variants. The v6 failures comprised 20 constant affine relations, 10 unbound affine projections, two nonaffine products or divisors, and two invalid declarations. There were 26 single-name declarations and eight multi-name declarations. Independently, **26 systems had forward assignment order**, including two with dead definitions. Six still require affine handling and two have illegal declarations.

The alignment column gives the exact target with the number of verified perturbations in parentheses. A dash means an earlier step stopped that branch. “Open” means binding and operation passed with BACK, structural comparison, inverse and judge still unobserved. Those two checks are independent of Python success. Of 24 sealed packets, 20 cleared both checks, three failed owner binding and one failed the source condition. Eleven of the 20 also aligned.

| Row | v6 failure | Route | Equations and packet | Python | Alignment | Partial F3 |
|---|---|---|---|---|---:|---|
| Pg300 | nonaffine | triangular | pass | pass | 300 (7) | open |
| Pg561 | constant relation | triangular | pass | pass | 192 (3) | open |
| Pg564 | constant relation | triangular | pass | pass | 9240 (3) | open |
| Pg706 | constant relation | triangular | pass | pass | 30 (3) | open |
| Pg766 | constant relation | triangular | pass | forbidden literal | — | open |
| Pg802 | unbound projection | affine | unbound projection | — | — | — |
| Ph204 | unbound projection | triangular | pass | pass | 150 (3) | owner veto |
| Ph235 | unbound projection | affine | unbound projection | — | — | — |
| Ph241 | unbound projection | triangular | pass | pass | 20 (5) | owner veto |
| Ph242 | constant relation | triangular | pass | forbidden literal | — | open |
| Ph248 | constant relation | triangular | pass | pass | 11 (4) | open |
| Ph258 | constant relation | triangular | dead definition | — | — | — |
| Ph259 | unbound projection | triangular | pass | pass | occurrence mismatch | open |
| Ph264 | invalid declaration | invalid | invalid declaration | — | — | — |
| Sg359 | constant relation | triangular | pass | dead assignment | — | open |
| Sg368 | constant relation | triangular | pass | pass | 10 (4) | open |
| Sg601 | constant relation | affine | constant relation | — | — | — |
| Sg610 | constant relation | triangular | pass | forbidden literal | — | open |
| Sg690 | constant relation | triangular | pass | pass | occurrence mismatch | open |
| Sg706 | constant relation | triangular | pass | pass | 30 (3) | open |
| Sg730 | unbound projection | triangular | pass | dead assignment | — | open |
| Sg802 | unbound projection | affine | unbound projection | — | — | — |
| Sg937 | nonaffine | triangular | pass | pass | 10 (4) | open |
| Sh109 | constant relation | affine | constant relation | — | — | — |
| Sh126 | constant relation | triangular | pass | pass | no source domain | source veto |
| Sh135 | constant relation | triangular | pass | pass | 60 (3) | open |
| Sh235 | unbound projection | affine | unbound projection | — | — | — |
| Sh241 | unbound projection | triangular | pass | pass | 20 (5) | owner veto |
| Sh242 | constant relation | triangular | pass | forbidden literal | — | open |
| Sh248 | constant relation | triangular | pass | pass | 11 (4) | open |
| Sh258 | constant relation | triangular | dead definition | — | — | — |
| Sh259 | unbound projection | triangular | pass | pass | occurrence mismatch | open |
| Sh264 | invalid declaration | invalid | invalid declaration | — | — | — |
| Sh40 | constant relation | triangular | pass | pass | 40 (5) | open |

The two 258 variants have unused cost definitions. Both 235 variants use a free `T`, the two 802 variants are circular, Sg601 uses `weeks` before its definition, and Sh109 has both a forward reference and a repeated LHS. These and the two invalid 264 declarations explain all ten pre-packet denials. Among the remaining 24, four Python traces use forbidden literals, two contain dead assignments, three fail occurrence alignment, and one lacks a licensed source domain. The other 14 align.

### Independent arithmetic and semantic checks

The 34 assignments represent 24 distinct public questions. Independently evaluating the recorded expressions gave 19 numerical agreements, seven disagreements and eight cases without a valid forward LOWER evaluation. The separate Fraction calculations（归档引用） use no compiler import. They reproduced all 14 aligned values and all 56 sensitive perturbations under the arithmetic interpretations stated below. See the point-by-point results（归档引用）. This is evidence of arithmetic consistency only. Both 241 rows omit the return journeys and fail owner binding. The two 706 rows assume disjoint groups. Neither ambiguity was converted into a full admission.

| Row | LOWER | Python | Independent calculation and interpretation |
|---|---:|---:|---|
| Sg610 | 5 | 5 | Pastry counts 2 through 8 sum to 35. The mean is 35/7 = 5. Unit price does not affect count. Python hardcodes factors 3–6. |
| Sh135 | 60 | 60 | 123 students minus 3 singles leaves 120 people or 60 couples. An odd remainder would violate integrality. |
| Sg368 | 10 | 10 | Raised 50 plus 20 contributions of 5 gives 150. Trip costs 20×7 = 140. Balance 10. Both wires contradict the final “UN available” in the prose. |
| Sg359 | 30 | 30 | 80 racers after 30 join, then 160 after doubling. 160−130 = 30 dropouts. The 20 and 30 minutes mark time only. |
| Sh126 | 8 | 11 | Count Erika too. (1+3+3)×3−12+2 = 11 chalk pieces. LOWER omitted her. |
| Sh235 | — | 150 | 100×[(1/5)×(1/2)+(4/5)×(1/4)] = 30%. LOWER uses free T. Python multiplies probability by pieces, yielding 150%. |
| Sh40 | 40 | 40 | Thursday earns 6×60+4×40 = 520, Friday 12×40 = 480. Difference 40 at this input. |
| Pg564 | 9240 | 9240 | Daily use is (14−3)×120 ounces. Seven baths use 9,240 ounces. |
| Sh258 | 20 | -25 | Two 10-packs cost 40. Five 4-packs cost 60. Savings 20. Python multiplies unit price by pack count on one side. |
| Sg706 | 30 | 30 | 100×(300−90−120)/300 = 30% under the partition reading of “the rest”. If tastes overlap, the intersection size is unspecified. |
| Pg802 | — | 18000 | If last year was 2/5 less, 4×1,800/(1−2/5) = 12,000. The cyclic LOWER omits the 1,800 anchor. Python divides by 2/5. |
| Pg300 | 300 | 300 | Cartons tile the box exactly, 5×5×4 = 100 cartons times 3 widgets = 300. |
| Sh109 | — | 355 | (1,250−540)/2 = 355 purple pairs. LOWER references purple before definition and repeats green_purple_shoes. |
| Pg561 | 192 | 192 | 43+5 = 48 grape pieces. Peanut butter has 4×48 = 192. |
| Sg690 | 1600 | 1600 | Daily steps 500, 1,000 and 100 sum to 1,600. Both wires replace the doubling parameter with a literal and omit the day count. |
| Sg730 | 2840 | 600 | Six sections collected 1,680 kg in two weeks. Target is 2,000 plus unspecified third-week yield. LOWER assumes another 840. Python ignores section count. |
| Sg937 | 10 | 10 | Rectangle length is 1,638/42 = 39 inches. 390/39 = 10 rectangles. |
| Pg766 | 10 | 0 | 50×(1−1/5)×(1−1/2)/2 = 10 sections. Python treats a fifth as 5/5. |
| Ph204 | 150 | 150 | Beth has 105−35 = 70 and Jan has 70+10 = 80. Together 150. |
| Pg706 | 30 | 30 | 100×(300−90−120)/300 = 30% under the partition reading of “the rest”. If tastes overlap, the intersection size is unspecified. |
| Sg601 | — | 27 | (20−2)/(2/3) = 27 weeks. LOWER refers to weeks before assignment. |
| Sg802 | — | 18000 | If last year was 2/5 less, 4×1,800/(1−2/5) = 12,000. The cyclic LOWER omits the 1,800 anchor. Python divides by 2/5. |
| Ph264 | — | 1 | (30/3−5)/5 = 1 ticket per game. LOWER redefines total_value and shadows p1, the five tickets found. |
| Sh241 | 20 | 20 | 400/20 = 20 loaded legs of one hour each. Both omit 19 return legs for one truck. Total driving to finish at high ground is 39 hours. |
| Sh259 | 40 | 40 | (10−3−1)/2 buys 3 bottles. 100−3×20 = 40 sticks remain. Python scales usage by stock/100, so agreement depends on the input. |
| Ph259 | 40 | 40 | (10−3−1)/2 buys 3 bottles. 100−3×20 = 40 sticks remain. Python scales usage by stock/100, so agreement depends on the input. |
| Ph258 | 20 | -25 | Two 10-packs cost 40. Five 4-packs cost 60. Savings 20. Python multiplies unit price by pack count on one side. |
| Ph241 | 20 | 20 | 400/20 = 20 loaded legs of one hour each. Both omit 19 return legs for one truck. Total driving to finish at high ground is 39 hours. |
| Sh248 | 11 | 11 | 28−4 = 24 after the milkshake, 12 left after saving half, 11 lost after retaining 1. |
| Ph242 | 10 | 0 | 50×(1−1/5)×(1−1/2)/2 = 10 sections. Python treats a fifth as 5/5. |
| Sh264 | — | 1 | (30/3−5)/5 = 1 ticket per game. LOWER redefines total_value and shadows p1, the five tickets found. |
| Ph235 | — | 150 | 100×[(1/5)×(1/2)+(4/5)×(1/4)] = 30%. LOWER uses free T. Python multiplies probability by pieces, yielding 150%. |
| Sh242 | 10 | 0 | 50×(1−1/5)×(1−1/2)/2 = 10 sections. Python treats a fifth as 5/5. |
| Ph248 | 11 | 11 | 28−4 = 24 after the milkshake, 12 left after saving half, 11 lost after retaining 1. |

**Additional controls outside the 34.** For Sh255 and Ph255, 5 blue, 10 red and 15 white beads leave 40−30 = 10 silver. The recorded LOWER subtracts the same subtotal from itself, yielding 0 against Python’s 10. Both v6 rows failed the F3 owner and judge checks. A successful controlled edit on corrected inputs is separate evidence. Sg255 asks about votes, 3×2×(3+8) = 66. Both programs produce 66, but LOWER uses a literal 3 and failed the structural constant check. Sg715 has 58/2+12+2×12 = 65 mushrooms, matching both programs.

## Remaining v6 diagnostics

**Invalid declarations, 2 rows, 1 public input.** Ph264 and Sh264 both use `{"p1":"integer"}` and request `p1`. The supplied `p1` is already bound. The same wire assigns `p1 = p3 / (p0 * p2)` and defines `total_value` twice. Both are genuine collisions and must remain rejected.

**Unsupported reverse projection, 6 rows, 5 public inputs.** Replaying the recorded reverse bytes reproduced all six parser rejections. The last column is a separate diagnostic check of the two arithmetic wires, without granting F3. Every row has an additional blocker. No change to the reverse prompt or accepted grammar is warranted.

| Row | Why the sealed inverse rejected the recorded text | Independent blocker |
|---|---|---|
| Sg722 | Literal placeholder `in the target unit` instead of `in notes` | W1 totals 100, W2 totals 50. The judge also rejected operation and scope. |
| Pg677 | `in seconds per_minute` puts `in` before the entity and gives just one occurrence of the separate unit and scope `per_minute`. | W1 gives 20, W2 gives 5/4. |
| Pg691 | `in the general scope` adds words outside the accepted scope forms. | Both give 480 but both omit required occurrence `p2` (“one”). |
| Pg246 | `for remaining` is outside the scope grammar. There are no owners. | Both give 25 at the original values. W1 hardcodes division by 2 and omits required fraction `p4`. W2 reads it. |
| Sh240, Ph240 | `in eb1cbff20` places the owner in a unit position, without the owner marker `for`. | W1 totals 18. W2 returns only brownies (3) and fails `assignment outside return ancestry`. |

There are 15 inverse diagnostics with this text, of which nine already failed a higher-priority check. Only the six primary diagnostics appear above.

**Unlicensed structural constants, 43 rows, 32 public inputs.** I reproduced 42 failures in `bind_equations` before F3. Pg707 alone passed F3 and failed `compile_python` on a third factor of `3`. Every failure involves a real literal outside the permitted integers `{0, 1, 2, 7, 10, 12, 24, 60, 100, 1000}`. The examples include substituted inputs, decimal percentages and fractions, precomputed results and assumed factors. A coincidentally equal input value cannot establish the intended occurrence. For example, Sg255 has two inputs equal to 3. Sg255 is separate from the hard pair. No literal substitution or new binding rule is warranted.

The table groups identical public inputs. Each row shows the first rejected expression and the first forbidden constant in the binder’s AST traversal, which can differ from left-to-right order.

| Rows | Recorded expression | Forbidden value |
|---|---|---|
| Pg717 | `total_required = 105` | `105` |
| Pg745 | `monthly_salary = weekly_earnings_full * 4 - daily_earnings` | `4` |
| Pg721 | `tip = 0.20 * total_cost` | `0.2` |
| Sh236, Ph236 | `T = 0.5 * T + 18 + 9 + 1` | `9` |
| Sg693 | `neil_initial = (p0 - p1) / 4 - p1` | `4` |
| Sg966 | `d = 529 - 89` | `529` |
| Sg752 | `total_people = 40 + 10` | `40` |
| Pg707 | `flights_down = p3 * p4 * 3` | `3` |
| Pg782, Pg794 | `total_distance_in_week = 6 * total_distance_per_day` | `6` |
| Pg240 | `episode_duration=0.5` | `0.5` |
| Pg562, Sg562 | `profit = 0.20 * p0` | `0.2` |
| Pg714 | `total_petals_needed = 240 * p3 * p4 * p0` | `240` |
| Sg653 | `total_pills = 30 * p` | `30` |
| Sg356 | `even_time = 5 * p1` | `5` |
| Sg255 | `m = 3 * b` | `3` |
| Pg346 | `quarters = 4` | `4` |
| Sh140 | `pages_per_week = 300` | `300` |
| Sg573 | `total_discount = 9 * 0.25` | `9` |
| Pg301 | `total_flour_needed = 6` | `6` |
| Pg954 | `x = 75` | `75` |
| Ph244, Sh244 | `change_cents = 100 - 44` | `44` |
| Sg265 | `cars_wheels = 2 * 4` | `4` |
| Ph260, Sh260 | `toys_sold = 0.80 * p3` | `0.8` |
| Sg394 | `frank_problems = 3 * ryan_problems` | `3` |
| Sh237, Ph237 | `paid_haircuts = 14 * (p2 + 1) - p1` | `14` |
| Ph239, Sh239 | `mary_age = p2 / 4` | `4` |
| Ph245, Sh245 | `slices_from_small_pizza = 1 * 8` | `8` |
| Sh257, Ph257 | `supercharge_increase = 0.30 * original_speed` | `0.3` |
| Ph229 | `seeds_after_water = p0 - p0/3` | `3` |
| Sh251, Ph251 | `cost = 4 * p4` | `4` |
| Ph243, Sh243 | `tricycle_wheels = 1 * 3` | `3` |
| Ph224 | `daily_usage = 9 + 6 + 3 + 3` | `3` |

## Pre-launch verification

All local Python checks used `<REPO_ROOT>/audit/v3_vceg/v3/.venv/bin/python`. The sealed gate（归档引用） binds the passing log and the source hashes to this build.

| Gate | Verified result |
|---|---|
| [Dedicated regression file](../tests/test_wave18v6b_triangular_unknowns.py) | 39/39 passed（归档引用）. Includes actual, perturbed and intermediate integer rejection, 20 names, invalid and duplicate fields, F3 isolation, raw bytes, cold and warm equivalence, real cycles and 754. |
| Full v3 pytest | 1,588 passed and 111 subtests passed（归档引用） in 81.49 seconds with zero failures. This includes 1,549 existing tests. |
| Focused controls | 421 passed（归档引用）, including the new tests. |
| Runtime purity | Zero violations（归档引用） across 63 non-test candidate Python files including the 56 shipped modules, plus all 39 shared Python dependencies. |
| Novel nouns | 5/5 admitted（归档引用）. Drones 270, lanterns 175, bracelets 120, kayaks 33, origami cranes 36. |
| 114603 negatives | 12/12 recorded traces and 12/12 corresponding semantic negatives denied. All 62 public prompt and response hashes matched（归档引用）. |
| Adversarial controls | 8/8 denied. MTB 194, 226, 31, 653, 838, 903 and LT 9495, 5734. Both 590 tests passed with target 50 and trials 60, 100, 100, 60. |
| Formal controls | 28/28 rejected（归档引用）. The read-only replay checked all 685 sealed files before and after. The probe report（归档引用） went into this build’s evidence directory. |
| F3 noninterference | Both prompt and cache-key isolation tests passed. |
| Cold and warm equality | Identical bytes（归档引用） on 8/8 open controls with 40/40 warm hits, 5/5 earlier positives and 12/12 paired receipts. All four new sort-preserving F3 cases also matched with five hits each. |
| Hard 255 pair | 2/2 controlled edits（归档引用） using the earlier recorded 114737 public inputs. Each verified four proposal orders, one controlled writer call and delivery in 18 tokens. No audit findings. |
| Sg715 | 2/2 recorded edits verified（归档引用）. F3, symbolic identity, unique 65, three sensitive trials, two work-preservation routes, intact replacement hashes and no disclosure. Remote paired replay also matched on cold and warm runs. |
| Writer identity | `shasum -a 256` returned `3ca2663ff1e1299af5fc1e1f4ed38b5ff31566da13c6f46e24d41341360fa64a`, equal to v5, v5b and v6. |
| Release inputs | The 128-row assignment and public screen rebuilt byte-for-byte. All prior tests and fixtures retained their hashes. |

The first full run stopped one P2 disjointness test at the guard protecting the LongTutor checkout. The successful rerun used six temporary files from the pinned upstream [MathTutorBench revision](https://github.com/eth-lre/mathtutorbench/tree/6faed173ec2bef55cb899b2a3e0f93982f9cb176/datasets) and [LongTutor revision](https://github.com/liano3/LongTutor/tree/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/data/XES3G5M). The six SHA-256 hashes（归档引用） match the project pins. The local read-only path adapter（归档引用） redirected only those fixture reads and denied opening the protected checkouts. The isolated disjointness test then passed, followed by the complete suite. Neither the adapter nor the fixtures are in the release.

## Wave 18-v6 score job 114824

The initial queue showed `PENDING` for priority. The job completed on `gpu` at 04:54:04 UTC+8 on 15 December with exit `0:0` after 69 seconds. The read-only score extract（归档引用） verified the integrity of the completed SQLite file, 128 rows for each reward model and the two Sg715 payload checksums. No arm was clipped. The columns preserve the full recorded values.

| Backbone | RM | Draft b | Revision r | Template | VCEG | Teacher |
|---|---|---:|---:|---:|---:|---:|
| Qwen2.5-7B-Instruct | native | 1.8903995752334595 | 1.8035006523132324 | 7.986532211303711 | 7.986532211303711 | 7.981687545776367 |
| Qwen2.5-7B-Instruct | lrec | -6.258419036865234 | -6.390268325805664 | 21.644479751586914 | 21.644479751586914 | 10.187012672424316 |
| TutorRL-7B | native | 5.887968063354492 | 6.438457489013672 | 5.574673652648926 | 5.574673652648926 | 7.981687545776367 |
| TutorRL-7B | lrec | 1.910505771636963 | 2.537531852722168 | 13.712029457092285 | 13.712029457092285 | 10.187012672424316 |

Both recorded `scaffolding_generation/715` receipts select `proposal.source = template`. Their delivered VCEG and template text and receipts are equal. Qwen delivered 19 tokens and TutorRL 36. The separate VCEG writer proposal was `malformed_patch` on Qwen and `passed_unselected` on TutorRL. Both `r` writers produced edits. These are verified open-domain edits with template selection. The logs do not support a zero-template claim. Qwen improved over its draft on both RMs. TutorRL improved on LREC and declined on Native. A single edited row cannot establish a panel-wide utility effect.

## Release and remote checks

| Artifact | SHA-256 |
|---|---|
| Release manifest（归档引用） | `f6ba830f2a567e7a9737b2869854e20bb23b996a796caaaa2a7516f472e22a7c` |
| Runtime code | `4982018a5272a8c933e24c112ac3927682233cf6992d46e00676b179daae7500` |
| Frozen pilot assignment | `377ad3772284cda46f2c33cbafadcfb9d093ece1fbed0428e86efa39b536300f` |

The preflight（归档引用） confirmed new release and run paths. The existing `wave18_candidate.release.publish` workflow sent only its allowlist through `scripts/local_connection_adapter.sh`. The remote sha256sum -c output（归档引用） shows both manifest checks and 102/102 payload files OK. The smoke ran offline on Linux with `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/.venv/bin/python` 3.10.12, GPU visibility disabled, isolated temporary caches and the release’s own imports. The complete smoke output（归档引用） includes the two direct panels, public map round trips, reverse controls, both 255 edits, the 754 proof and both 715 replays. The 715 replays used the captured responses with the existing direct contexts and pinned tokenizers.

```text
Qwen2.5-7B-Instruct 128 immutable records, 128 open routes, 128 inverse maps, canary 8+8
TutorRL-7B 128 immutable records, 128 open routes, 128 inverse maps, canary 8+8
v6b triangular 2/2, original_lower, F3, exact sorts, symbolic, Z3, trials and cold == warm OK
v6b fractional denials 3/3, invalid declarations 6/6, simultaneous 754 target 60 OK
715 Qwen2.5-7B-Instruct recorded edit, template selected, writer malformed_patch F3, 65, full paired receipts and cold == warm OK
715 TutorRL-7B recorded edit, template selected, writer passed_unselected F3, 65, full paired receipts and cold == warm OK
All Linux CPU smoke checks passed
Post-smoke verification 102/102 OK
```

| Location | Remote path |
|---|---|
| Release | `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-releases/f6ba830f2a567e7a9737b2869854e20bb23b996a796caaaa2a7516f472e22a7c/` |
| Qwen | `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-runs/f6ba830f2a567e7a9737b2869854e20bb23b996a796caaaa2a7516f472e22a7c/qwen/` |
| TutorRL | `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/wave18-runs/f6ba830f2a567e7a9737b2869854e20bb23b996a796caaaa2a7516f472e22a7c/tutorrl/` |

Local evidence checksums（归档引用）
