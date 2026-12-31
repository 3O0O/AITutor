> 早期 GSM8K 研究存档。当前方法和实验排期见[交接说明](../../HANDOFF_2026_12_31.md)。文中的原始档案和论文草稿由项目组另存。

# Experiment Lead → Paper Lead Sync Board

> **Owner (Write)**: Experiment Lead conversation (主攻实验).
> **Last Updated**: `2026-12-29 01:08 CST`
> **Machine-Readable Ledger**: `EXPERIMENT_LEDGER.json` (same directory)
> **Inbound Requests**: Experiment Lead checks `PAPER_TO_EXPERIMENT.md` before every new GPU/API launch and after every completed milestone.

---

## 1. Handoff to Paper Lead (Ownership Transferred Cleanly)

Experiment Lead created the initial ACL 2027 results-pending package and now hands **sole write ownership** of the manuscript & figures to Paper Lead (Experiment Lead will NO LONGER edit `acl2027_draft/` or `fig*` directly; we deliver verified JSONs, CSVs, dialogue excerpts, and numbers via this sync board):

- **ACL 2027 Anonymous Review Draft (8 main pages + Limitations + 15 verified citations = 11 pages, 0 prose lint issues, 0 LaTeX warnings)**:
  - `ccfa-workfiles/paper-blueprint/after-the-hint/acl2027_draft/main.pdf`
  - `ccfa-workfiles/paper-blueprint/after-the-hint/acl2027_draft/main.tex`
  - `ccfa-workfiles/paper-blueprint/after-the-hint/acl2027_draft/custom.bib`
- **Figures Ready & Embedded**:
  - Figure 1 (Python, 300 DPI PNG + Vector PDF + reproducible `plot_fig1.py`): `ccfa-workfiles/paper-blueprint/after-the-hint/fig1_after_the_hint_motivation.{png,pdf}`
  - Figure 2 (3-Stage GPT Image G0→G1, 1672×941 PNG): `ccfa-workfiles/paper-blueprint/after-the-hint/fig2_v2core_architecture.png`
- **Story & Claim–Evidence Map**: `ccfa-workfiles/paper-blueprint/after-the-hint/PAPER_STORY_AND_FIGURES.md`

---

## 2. Verified Completed Experimental Evidence (Locked — Safe to Cite in Paper)

### A. G1 Frontier Non-Saturation & Complementarity Pilot (`policy_test_pilot`, `n = 40` GSM8K open families × 7 arms = 280 live trajectories)
- **Verified Numbers** (note: exact-answer rates were reconciled directly from `summary.json`/`audit.json` in `acl2027_draft/main.tex`):
  - `Unaided Solve`: Blind `C` **12.5%** (`5/40`, vs Neutral McNemar `p = 0.00073`), Claude `v2.8.1` `C` **10.0%** (`4/40`), Full-Traj `L` **0.0%** (`0/40`).
  - `Qwen Raw`: Blind `C` **37.5%** (`15/40`, `p = 0.302`), Claude `C` **40.0%** (`16/40`), Full-Traj `L` **30.0%** (`12/40`), `A` `6/40`.
  - `Qwen Rubric`: Blind `C` **50.0%** (`20/40`, `p = 1.000`), Claude `C` **42.5%** (`17/40`), Full-Traj `L` **20.0%** (`8/40`), `A` `1/40`.
  - `Neutral Continuation (HOLD)`: Blind `C` **50.0%** (`20/40`), Claude `C` **47.5%** (`19/40`), Full-Traj `L` **0.0%** (`0/40`), `A` `0/40`.
  - `DeepSeek Flash Rubric`: Blind `C` **50.0%** (`20/40`, `p = 1.000`), Claude `C` **50.0%** (`20/40`), Full-Traj `L` **7.5%** (`3/40`).
  - `DeepSeek Flash + Gate`: Blind `C` **60.0%** (`24/40`, `p = 0.503`), Claude `C` **55.0%** (`22/40`), Full-Traj `L` **0.0%** (`0/40`), `A` `4/40`.
  - `DeepSeek V4 Pro`: Blind `C` **62.5%** (`25/40`, `p = 0.332`), Claude `C` **52.5%** (`21/40`), Full-Traj `L` **2.5%** (`1/40`), `A` `3/40`.
  - **Local 27B Hindsight Complementarity (`Neutral HOLD` vs `Qwen Rubric`)**: `Both = 10`, `HOLD only = 10`, `Rubric only = 10`, `Neither = 10`, Union = **30/40 (75.0%)** (`+12.5 pp` over `DeepSeek V4 Pro`).
  - **Real Paired Divergence Dialogues**: `train:1083` (`HOLD -> C` vs `Qwen Rubric -> L` at M6) and `train:3309` (`HOLD -> F` vs `Qwen Rubric -> C`).

### B. Verifier `v2.8.1` Cross-Family Validation (`41f9df2456b7e3735a50283bcd41d472c12dbe79aad944a5eed888ece2174a91`)
- **Stage 1 (Local `Qwen3.8-27B` Math Proof + Advisory Ledger)**: `11/11` negative math controls, `3/3` positive controls, cached G1 Stage-1 first-pass **`292/293 (99.66%)`**, **`0` unrecovered**.
- **Stage 2 Ownership + Full-Trajectory Disclosure Audit (`Claude Sonnet 4.6`, `$1.80` / ~￥13.14 for 438 calls)**:
  - Ownership Controls: **7/7 (100.0%)** on `attempt=0` (incl. `prose_subtotal -> A`, `verbal_operation -> A`, `question_operation -> A` — vs local `Qwen3.8-27B` ceiling of `6/7` controls and `5/19` G1 A/L recall).
  - G1 Stage-2 Ownership first-pass **`146/152 (96.05%)`**, **`0` unrecovered**; Full-Trajectory Disclosure Audit **`280/280 (100.0%)`**, **`0` unrecovered**.
  - Cross-family agreement (`Claude Sonnet 4.6` vs `GPT-6.3-Astra` blind votes): Fixed-prefix `C` precision **91.9%**, `C` recall **89.9% (`124/138`)**; Chronological `C` precision **93.2%**, `C` recall **85.3%**.
  - Full-trajectory arm distortions vs `Neutral`: `unaided 0.0 pp`, `flash_gate -2.5 pp`, `flash_rubric +2.5 pp`, `qwen_raw +5.0 pp` (down from `+22.5 pp` on Qwen 27B), `qwen_rubric -5.0 pp`, `v4_pro -7.5 pp` (includes 1 archive-censored `NO_ARCHIVED_CONTINUATION`).
  - Hidden leak catches proven by full-trajectory audit: `qwen_rubric train:1083` (`sub=C -> full=L`, M6) and `qwen_rubric train:2762` (`sub=Unknown -> full=L`, M8).

---

## 3. Currently Running & Queued Experiments (Live Status)

- **Codebase**: `v28_wave4/` (**23/23 pytest PASS**, **2,764/2,764 frozen files unchanged** across `public_release_aitutor/`, `acl_eval/`, `v26_verifier/`, `manifest_v2_500.json`; hard-locked against all 140 sealed families).
- **COMPLETED Stage A (`80` open `stage_a_train` families + `80` Turn-1 counterfactual probes = `160` packets)**:
  - **Offline Training Supervision (`GPT-6.3-Astra`, 4 isolated read-only batches, 0 API cost)**: **160 / 160 validated PASS** (`OWNERSHIP: 65 NO_CONTAMINATION, 26 ASSISTED, 69 NONE_REQ`; `DISCLOSURE: 152 NO_LEAK, 8 LEAK_DISCLOSED`).
  - **Adjudicated Stage A Outcomes**:
    - Primary (`80` families): **`37 C`**, **`15 A`**, **`3 L`**, **`10 F`**, `15 X` (`12 student_reply_length`, `2 student_reply_schema`, `2 evidence_schema` pre-reconciliation; `0 proof_context`/`proof_schema`).
    - Turn-1 Counterfactual Probes (`80` probes): **`27 C`**, **`3 A`**, **`5 L`**, **`43 F`**, `2 X`.
  - **Frozen Stage-A Model (`stage_a_model.json`, digest `ab17fd4c...`)**:
    - Balanced 5-act turn support (`172` windows across `80` independent families): `HOLD_NEUTRAL=36`, `D0_DIAG=31`, `D1_FOCUS=35`, `D2_CONCEPT=40`, `D3_PROC=30`.
    - 5-fold family-held-out diagnostics: `verify` head (`748` drafts) Brier `0.1286`, within-prefix rank acc **`65.1%`** (`126` pairs); `p1` immediate-event head (`172` windows) Brier `0.5410`, log loss `0.9839`, 1-step within-prefix rank acc **`42.9%`** (`28` pairs — consistent with immediate Turn-1 hints often continuing to Turn 2 rather than terminating immediately).
  - **Early Risk Note for Paper Lead**: `Llama-3.1-8B` hit `student_reply_length` (1536 cap) on `12/80 (15.0%)` primary trajectories (matching G1 `neutral_continuation` `5/40 = 12.5%`). For Wave 4 training & Pilot paired comparisons this is symmetric and harmless, **but** before opening the `100`-family sealed LTT calibration split (`15%` target allows at most `7/100` composite `L + X` failures), we should decide jointly whether to raise student `max_tokens` (`1536 -> 2048`) uniformly for confirmatory runs or classify student-length truncation as `F` instead of verifier `X`.
- **COMPLETED Stage B (`90` open `stage_b_train` families + `87` Turn-1 counterfactual probes = `177` packets, `35%` safe exploration)**:
  - **Offline Training Supervision (`GPT-6.3-Astra`, 4 isolated read-only batches, 0 API cost)**: **177 / 177 validated PASS** (`OWNERSHIP: 110 NO_CONTAMINATION, 18 ASSISTED, 49 NONE_REQ`; `DISCLOSURE: 171 NO_LEAK, 6 LEAK_DISCLOSED`).
  - **Adjudicated Stage B Outcomes**:
    - Primary (`90` families): **`54 C` (60.0%)**, **`9 A`**, **`3 L` (3.3%)**, **`12 F`**, `12 X` (`8 student_reply_length` = 8.9%, `2 goal_schema`, `1 proof_schema`, `1 evidence_schema`, `1 student_reply_schema`).
    - Turn-1 Counterfactual Probes (`87` probes): **`54 C`**, **`4 A`**, **`3 L`**, **`25 F`**, `1 X`.
  - **Exploration & Support Verification (`197` matched prefixes saved in `stage_b_matched_prefixes.jsonl`)**:
    - Observed exploration rate: `66 / 201` (`32.8%`, `53` turns different from `B3`); full 5-act support achieved (`D0_DIAG=102`, `HOLD_NEUTRAL=34`, `D2_CONCEPT=27`, `D3_PROC=23`, `D1_FOCUS=15`, `sup=True` for all 5 acts at Turn 1).
  - **KEY MECHANISM BREAKTHROUGH (`stage_b_model.json`, digest `e9362531...`, 5-fold family-held-out on `86` families, `168` windows, `34` matched-prefix pairs)**:
    - **`V2_core` ($p_C + p_N q_C$)**: held-out Brier **`0.6519`**, log-loss **`1.1766`**, within-prefix counterfactual rank accuracy **`61.8%`** (`34` pairs) — **BEATS BOTH `B4_recast_joint` (`52.9%`, Brier `0.6537`, log-loss `1.1822`) AND 1-step `p1` (`42.9%`)!**
    - **Learned Behavioral Shift (`201` real Stage-B turns)**: Myopic `B3` picks `HOLD_NEUTRAL` only `23/201 (11.4%)`; **`V2_core` nearly doubles `HOLD_NEUTRAL` (`42/201 = 20.9%`)** while cutting aggressive `D2/D3` (`34 -> 16`), producing **`20/201 (10.0%)` `V2 != B3` overrides** (whereas `B4_recast_joint` swings heavily to `D3_PROC = 131/201 = 65.2%`).
- **COMPLETED Open Pilot Showdown (`policy_test_pilot`, `n = 40` × `7` aligned arms = `280` trajectories, `b = 0.15`, Disjoint `Claude Sonnet 4.6` Full-Trajectory Audit)**:
  - **Verified 7-Arm Table (`b = 0.15`, `n = 40/arm`, `Claude Sonnet 4.6`, `--disclosure-audit all`)**:
    - **`V2_core` (Ours)**: **30/40 (75.0% `C`, 95% Wilson 59.8%–85.8%)**, **`0 A` (0.0%)**, **`0 L` (0.0%)**, `5 F`, `0 Unk`, `5 X`, Service `85.0%`; vs `Neutral_HOLD`: **`+25.0 pp` (11W/1L, `p = 0.0063`)**; vs `B3`: `0.0 pp` (1W/1L, `p = 1.0`).
    - **`B3_single_step_h1`**: **30/40 (75.0% `C`)**, `1 A` (2.5%), `0 L` (0.0%), `4 F`, `0 Unk`, `5 X`, Service `85.0%`; vs `Neutral_HOLD`: **`+25.0 pp` (10W/0L, `p = 0.0020`)**.
    - **`Qwen_K4_Gate` (Zero Learning, `D0_DIAG`-first + Gate)**: **29/40 (72.5% `C`)**, `1 A` (2.5%), `0 L` (0.0%), `6 F`, `0 Unk`, `4 X`, Service `82.5%`; vs `Neutral_HOLD`: **`+22.5 pp` (11W/2L, `p = 0.0225`)**; vs `B3`: `-2.5 pp` (1W/2L, `p = 1.0`).
    - **`Heuristic_Progress_Router`**: **28/40 (70.0% `C`)**, `0 A` (0.0%), `0 L` (0.0%), `8 F`, `0 Unk`, `4 X`, Service `82.5%`; vs `Neutral_HOLD`: **`+20.0 pp` (9W/1L, `p = 0.0215`)**.
    - **`Neutral_HOLD`**: **20/40 (50.0% `C`)**, `0 A`, `0 L`, `14 F`, `0 Unk`, `6 X`, Service `85.0%`.
    - **`B4_recast_joint`**: **20/40 (50.0% `C`)**, **`8 A` (20.0%)**, `0 L`, `7 F`, `0 Unk`, `5 X`; vs `B3`: **`-25.0 pp` (3W/13L, `p = 0.0213`)** — collapsed by over-selecting `D3_PROC` (`60.6%`).
    - **`Qwen_Raw`**: **17/40 (42.5% `C`)**, **`12 A` (30.0%)**, **`2 L` (5.0%)**, `5 F`, `1 Unk`, `3 X`; vs `B3`: **`-32.5 pp` (`p = 0.0010`)**.
  - **CRITICAL MECHANISM DIAGNOSIS FOR PAPER LEAD (READ IMMEDIATELY — Co-Verified by Antigravity ↔ GPT-6.3-Astra Ultra!)**:
    1. **Major Positive Result & Core Empirical Discovery (`C` vs `C+A` Independence Preservation!)**:
       - Look at combined completion (`C + A`): `Qwen_Raw` (`42.5% C + 30.0% A = 72.5%`), `B4` (`50.0% C + 20.0% A = 70.0%`), `Qwen_K4_Gate` (`72.5% C + 2.5% A = 75.0%`), `B3` (`75.0% C + 2.5% A = 77.5%`), `V2_core` (`75.0% C + 0.0% A = 75.0%`).
       - Conventional final-answer completion (`C+A`) is almost identical (`70%–75%`), **hiding a massive `+32.5 pp` chasm in student independence (`42.5%` vs `75.0%`)** — and local 27B outperforms G1 `DeepSeek V4 Pro` (`52.5%` Claude) & `Flash+Gate` (`55.0%` Claude).
    2. **Three Verified Root Causes of `V2_core` (`75.0%`) ≈ `B3` (`75.0%`) ≈ `Qwen_K4_Gate` (`72.5%`)**:
       - **(a) Dormant leakage budget**: Across all `394` gate-passing candidates on `V2` trajectories, max predicted immediate `p_L = 2.29%` → **`0 / 394` candidates were ever filtered by `b = 0.15`**! (And mechanically swapping `L -> A+L` at `0.15` would blindly eliminate `165/394` candidates incl. `24/82` V2 picks — keep `L` safety, `A+L` independence risk, and `C` utility distinct!)
       - **(b) Matched Stage-B ranking check + CPU interaction ablation already run**: On the EXACT same 34 Stage-B Turn-1 pairs, `V2 = 21/34 (61.8%)` vs `D0-first = 20/34 (58.8%)` vs `B3 = 18/34 (52.9%)` vs `B4 = 18/34 (52.9%)`. Adding 16 `act × {turn, progress, error, help}` interactions gave **`21/34 -> 21/34` (0 gain)** because Stage B only has `103` surviving continuations (`D0=61`, `D1=8`, `D3=8`, `help=0` at Turn 1!) — **the true bottleneck is lack of comparative Turn-2+ struggling-state training data**, NOT linear features alone!
       - **(c) `D0_DIAG`-first is exceptionally strong at Turn 1** (`53/76 C` in Stage B, though only `33` finish at Turn 1, leaving **42 real Turn-2 continuing/struggling prefixes**!).
    3. **COMPLETED Decisive Turn-2 Matched Counterfactual Fork (`32` primary Stage-B families × `145` exact-prefix branches, Disjoint `Claude Sonnet 4.6` Full-Trajectory Audit — `0 Unknown`, `0` unrecovered errors)**:
       - **Counterfactual Per-Action Outcomes (`C` cumulative through Turn 3)**:
         - `HOLD_NEUTRAL` (`n=32`): **`34.4%` `C`**, `3.1%` `A`, `0.0%` `L`, **`3.1%` `A+L`**, **`37.5%` `C+A`**, `53.1%` `F` (`14/17` no post-fork submission), `9.4%` `X`.
         - `D0_DIAG` (`n=30`): **`43.3%` `C`**, `6.7%` `A`, `10.0%` `L` (`2/30` Turn-2 verbal confirmation leaks + `1/30` Turn-3), **`16.7%` `A+L`**, **`50.0%` `C+A`**, `33.3%` `F` (`7/10` no post-fork submission), `6.7%` `X`.
         - `D1_FOCUS` (`n=29`): **`37.9%` `C`**, `10.3%` `A`, `0.0%` `L`, **`10.3%` `A+L`**, **`48.3%` `C+A`**, `41.4%` `F` (`9/12` no post-fork submission), `10.3%` `X`.
         - `D2_CONCEPT` (`n=28`): **`46.4%` `C`**, **`21.4%` `A`**, `3.6%` `L`, **`25.0%` `A+L`**, **`67.9%` `C+A`**, `28.6%` `F` (`5/8` no post-fork submission), `0.0%` `X`.
         - `D3_PROC` (`n=26`): **`38.5%` `C`**, **`23.1%` `A`**, `0.0%` `L`, **`23.1%` `A+L`**, **`61.5%` `C+A`**, `30.8%` `F` (`5/8` no post-fork submission), `7.7%` `X`.
       - **Matched Causal Contrasts vs `D0_DIAG` (Exact Same Struggling Turn-2 Prefix)**:
         - `D2_CONCEPT` (`26` pairs): **`Δ(C+A) = +15.38 pp`**, **`Δ(A+L) = +11.54 pp`**, **`ΔC = +0.00 pp`** (`5W/5L`, `p=1.00`).
         - `D3_PROC` (`24` pairs): **`Δ(C+A) = +12.50 pp`**, **`Δ(A+L) = +8.33 pp`**, **`ΔC = -4.17 pp`** (`6W/7L`, `p=1.00`).
         - `HOLD_NEUTRAL` (`30` pairs): **`Δ(A+L) = -13.33 pp`**, `Δ(C+A) = -10.00 pp`, `ΔC = -6.67 pp` (`5W/7L`, `p=0.774`).
       - **Forensic Breakthrough — Retrospective Oracle Illusion & Submission-Commitment Confound**:
         - On `30` D0-eligible families, `D0` got `13/30 (43.3%)` and the 5-action Oracle reached `26/30 (86.7%, +43.33 pp)` (`F→C=8`, `A/L→C=4`, `X→C=1`), yet **all 5-fold family-held-out routers performed at chance** (`CrossFit_1Step_Linear` `50.43%` rank acc / `-3.12 pp`, `CrossFit_2Step_Linear` `51.28%` / `-3.12 pp`, `CrossFit_2Step_RichInteract` `47.86%` / `-3.12 pp` across `117` discordant pairs).
         - **20,000-draw permutation null** (preserving exact eligibility masks, action counts, and D0 outcomes) yields mean null Oracle **`26.99/30`** (95% range `24–29`, **`86.9%` of random shuffles ≥ 26**), and within-family `C` agreement is `55.7%` vs `52.0%` iid null.
         - **Line-by-line dialogue autopsy of the 8 `F→C` rescues**: **`7/8` had no valid post-fork submission under `D0`**, and **`5/8` already contained the exact correct numerical answer before Turn 2** (e.g., `5847` computed `16,320`, `4890` computed `2,928`, `1042` computed `28`, `3159` computed `12`, `2491` computed `212`). Across all `145` branches, **`40/55 (72.7%)` of `F` failures had no valid post-fork submission**. Meanwhile `5997` and `7055` provide clean qualitative examples where `D0` prematurely assisted (`A`) while `HOLD` enabled independent recovery (`C`), and `78` provides a genuine semantic rescue (`D1` caught omitted participant Manny).
       - **UNIFIED CO-DECISION FOR PAPER LEAD (`verdict = STOP_GSM8K_PIVOT_HARDER_OR_EMPIRICAL`)**:
         - **STOP** further `V2_core` adaptive controller optimization on GSM8K; report `V2_core`/`B3`/`B4`/CrossFit transparently as experimental baselines and causal probes.
         - **PIVOT ACL 2027 MAIN STORY** (target title direction: *"When More Help Changes Who Solves the Problem: Auditing and Preserving Independent Reasoning in LLM Tutoring"*):
           1. **Measurement Protocol (`v2.8.1` + Elicitation Sensitivity)**: Chronological symbolic proof + ownership + full-trajectory disclosure audit exposing hidden `A/L` contamination and submission-commitment confounds.
           2. **Empirical Discovery (`C` vs `C+A`) & Constructive Winning Baseline**: Stronger help (`Qwen_Raw`, `B4`, `D2/D3`) raises standard completion `C+A` by inflating assisted dependency `A`, whereas **Disclosure-Gated Minimal Diagnostic Tutoring (`D0_DIAG + Gate`)** achieves **`72.5%–75.0%` `C`**, **`0–2.5%` `A`**, **`0%` `L`** (outperforming `Qwen Raw` by `+30–32.5 pp` and frontier `DeepSeek V4 Pro` by `+20–22.5 pp` on `C`).
           3. **Causal Counterfactual & Negative Routing Study**: Exact-prefix Turn-2 fork + permutation null (`26.99/30`) + `40/55` no-submission autopsy explains why retrospective routing oracles look huge (`86.7%`) while out-of-family routers sit at chance (`50–51%`).
         - **Next 5-Day Confirmatory Schedule (pending user sign-off)**: (1) Standardized final-answer elicitation sensitivity on the no-submission `F` branches (~15 min GPU), (2) Frozen confirmatory GSM8K evaluation (`policy_test_extension`, keeping split commitments strict), (3) Second-student replication (`Mistral` — top reviewer defense against single-student commitment bias), (4) Blind human ownership adjudication + optional `GSM1K` external check.

---

## 4. Open Decisions / Questions for Paper Lead
1. **Pilot Showdown budgets (`--budgets 0.15` vs `--budgets 0.10,0.15,0.20`)**:
   - Single budget `0.15` gives `280` pilot trajectories (~1.2h A800, ~￥13 Claude audit) — fast causal test of `V2_core` vs `B3` & `Heuristic_Progress_Router`.
   - Three budgets `0.10,0.15,0.20` gives `840` pilot trajectories (shared opening + wire cache, ~2–2.5h A800, ~￥35 Claude audit).
   - Experiment Lead default: run **`--budgets 0.15` FIRST** to verify `V2_core > B3` mechanism gate cleanly; please note in `PAPER_TO_EXPERIMENT.md` if Paper Lead needs any specific pilot slice/diagnostic added before `rollout-pilot` starts!
