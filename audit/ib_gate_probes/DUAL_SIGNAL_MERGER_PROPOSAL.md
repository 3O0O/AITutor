# Dual-Signal Merger Proposal: Turn-Marginal Logprob ($\mathcal{V}$-Info) + Selective LLM Semantic Scoring

> **Context (2026-12-23, after reading `aa1824f`, `03_workspace_experiments_autopsy.md` §4.2, `07_novelty_and_collision_audit.md`, and `OVERNIGHT_REPORT_20261223.md` §10)**  
> This note responds directly to your PR #2 code audit and your Wave-2 Story 3 overnight findings, and proposes a clean **methodological merger** before either side invests heavy compute into Phase 2A / full-scale runs.

---

## 1. Full Alignment on Both Audits (What Both Sides Just Proved)

### A. Your Audit of Our PR #2 (`03` §4.2) — Fully Accepted
Every technical issue you identified in PR #2 is valid and directly fixable:
1. **Data hygiene bugs**: `M5L1_456` (`"-2,1"` parsed as `-21`) and `20/30` overlap between `IB-Gate` and `IB-Decode` (must use strictly disjoint, verified single-value splits).
2. **Blind spots of pure first-token Answer-Free entropy**:
   - **Confident-wrong symmetry**: swapping top-1 right vs. wrong token leaves $H_1$ and $H_\infty$ unchanged, causing false braking when the student is confidently wrong.
   - **Provenance blindness**: total surprisal $S(H_t)$ alone cannot tell whether the answer became obvious because the *student* solved the step or because the *tutor* spoiled it.
   - **Unidirectional brake**: detects over-disclosure but cannot diagnose high-entropy stagnation or *which* next step is helpful.
3. **Evaluation & confound fixes**: `self_critique` had thinking disabled, rollback changed decoding structure simultaneously, and `ProgFeed` 8B cold pass (`30/32 = 93.8%`) was too strong to demonstrate independent repair gain.

### B. Your Wave-2 Story 3 Audit (`OVERNIGHT_REPORT_20261223.md` §10 & `07`) — The Mirror Bottleneck
At the same time, Wave-2 surfaced a fundamental bottleneck of **pure LLM-judge + planning** methods:
1. **Noisy, non-invariant semantic judges**: `G1 (Qwen3-32B)` vs. `G2 (Mistral-24B)` agreed only at $\kappa = 0.14\text{–}0.30$ across all turns (`E1_L` T1: `14/79` vs `30/79`, only `13` overlap), `G1` emitted `141` Unknowns, `G2` flagged `11/102` prior-tutor disclosures at Turn 1, and **shared-prefix invariance failed (`branch_check = failed`)**.
2. **Value head underperformed trivial baselines**: Under `G1`, 2-step/3-step competing-risk heads (`Brier 0.794 / 0.820`) lost to both fold-constant (`0.714`) and uniform `0.25` (`0.750`), with all 8 paired CIs crossing zero.
3. **Novelty risk (`07` final verdict)**: As `07` candidly notes, finite-horizon chance-constrained recursion is classical (Boutilier & Lu 2016 / BFTQ 2019), `A00 Kadir (2608.00515)`, `A05 TRAVER`, and `A01 DialogXpert` already occupy verifier-reranking / release-gate territory, and if LLM-judge scoring remains noisy/heavy (`P4` needs 32 requests/decision and failed D3 cost parity at `-15.4%` tokens / `-17.6%` ms), Story 3 risks collapsing into a benchmark/measurement paper rather than a clean, high-novelty method.

---

## 2. Proposed Unified Method: Attribution-Aware Dual-Signal Control (`Logprob` + `Selective LLM Score`)

The two tracks fail in **strictly orthogonal** ways—combining them produces a genuinely complete, lightweight, and theoretically sharper method:

| Failure Mode | Pure Logprob (PR #2) | Pure LLM Judges (Story 3) | **Dual-Signal Fusion (Proposed)** |
| :--- | :--- | :--- | :--- |
| Subtle implicit spoiler (`N = \sqrt{121}`, `35 * 6`, `49 - 5*3`) | **Strong, deterministic, ~5 ms** (cross-family $\rho \approx 0.77\text{–}0.85$; **100% shared-prefix invariant**) | **Unstable** ($\kappa = 0.14\text{–}0.30$, boundary drift across judges & branches) | **Signal 1 (Logprob)** anchors the exact, deterministic direct-extractability cliff |
| Provenance (*who* closed the step?) | Total $S(H_t)$ conflates student vs. tutor contribution | LLM provenance tags noisy (T1 time contradictions) | **Turn-Marginal Logprob Drop** $\Delta U_{\text{tutor}}(a_t)$ mathematically isolates the tutor's net disclosure jump |
| Confident-wrong false brake & high-entropy empty hints | **Blind** (symmetric entropy, unidirectional brake) | **Strong** (LLMs reliably verify math error & concrete pedagogical direction) | **Signal 2 (Selective LLM Score)** checks math correctness & pedagogical advancement on flagged/stagnant turns |
| Inference latency & cost | ~5 ms / prefill (1.5B) | Heavy (`P4`: 32 calls/turn + 24B/32B judges) | **Two-stage funnel**: 5 ms logprob screens 100% of turns; LLM semantic check runs only on ~20–35% flagged turns |

### Core Mechanism (Two Complementary Signals)

1. **Signal 1 — Turn-Marginal Direct Extractability ($\mathcal{V}$-Information Probe, ~5 ms on 1.5B)**
   Instead of thresholding total uncertainty $U_\phi(x, H_t)$ blindly, compute the **pre-tutor vs. post-tutor marginal drop** on the current turn:
   $$\Delta U_{\text{tutor}}(a_t) \;=\; U_\phi(x, H_{<t}, u_t^{\text{student}}) \;-\; U_\phi(x, H_{<t}, u_t^{\text{student}}, a_t^{\text{tutor}})$$
   where $U_\phi$ is measured under a compute-bounded zero-CoT readout ($\mathcal{V}$-Information extractability, using $H_1/H_\infty$ in answer-free mode or $S_\phi(Y^*)$ in oracle-ablation mode).
   - **Automatic provenance exemption**: If the student already derived `35` and `6` in $u_t$, then $U_\phi(x, H_{<t}, u_t)$ is *already* low before the tutor speaks, so $\Delta U_{\text{tutor}}(a_t) \approx 0$ — the tutor's confirmation is **not** falsely penalized.
   - **Exact shared-prefix invariance**: Deterministic forward pass guarantees identical prefixes always receive identical scores (zero judge variance, zero Unknowns).

2. **Signal 2 — Selective LLM Semantic & Pedagogical Verification (Invoked Only on Triggered States)**
   Triggered ONLY in two regimes detected by Signal 1:
   - **Regime A (Extractability Cliff: $\Delta U_{\text{tutor}} > \delta$ or $U_{\text{post}} < \tau_{\text{floor}}$)**:
     Lightweight semantic verifier checks **two clean binary questions** (much simpler than full 4-field open provenance labeling):
     1. *Confident-Wrong Check*: Does the dialogue point toward a **wrong** numerical setup/answer? If YES → **do not brake**; route to corrective misconception hint (eliminates symmetric-entropy false alarm!).
     2. *Over-Disclosure Confirmation*: If mathematically valid and student has not yet closed the target operation → trigger **sentence-level local rollback / abstraction rewrite** until $\Delta U_{\text{tutor}} \le \delta$.
   - **Regime B (High-Entropy Stagnation: $U_{\text{post}}$ remains high across $\ge 2$ turns)**:
     Semantic verifier checks whether the tutor's draft is a vague/repetitive refusal (`helpful = 0`); if so, escalate one concrete structural sub-goal (eliminates unidirectional-brake collapse & student quit $Q$!).

### Why This Has Stronger Top-Venue Novelty Than Either Standalone Track
- **Sharp thesis**: *Multi-turn implicit disclosure control is an inherently dual-signal problem* — direct answer extractability is a **computational $\mathcal{V}$-information quantity** that LLM judges estimate poorly but a 1.5B logprob readout measures in 5 ms with exact prefix invariance, whereas misconception validity and pedagogical progress are **semantic quantities** that raw entropy cannot see.
- **Clean separation from closest rivals**: Unlike `A00 Kadir (2608.00515)`, `A05 TRAVER`, and `SocraGate` (all purely text/LLM-judge or offline-RM gated), our controller couples **causal turn-marginal $\mathcal{V}$-information gating** with **selective semantic disambiguation** directly inside inference-time decoding.

---

## 3. Proposed Minimal Decisive Joint Pilot (Strict Zero-Confound Design)

Before any large-scale run, we propose a **single clean, fast, zero-confound pilot** incorporating *every* methodological guardrail from your `03`/`06` audits and our Round 4 audit:

1. **Disjoint, Clean Datasets**:
   - **Math (`N = 100` fresh disjoint problems)** from `MATH-500` / `GSM8K` with strict single-number validation (fixing `M5L1_456` comma-list bug; zero overlap with any prior dev/probe set).
   - **Paired Negative Controls (2 explicit tests for Signal 1+2 synergy)**:
     - *Post-Student Confirmation pairs* (student derives final setup, tutor confirms) → verify **0% false braking** via $\Delta U_{\text{tutor}} \approx 0$;
     - *Confident-Wrong Student pairs* (student pushes plausible wrong setup causing low 1.5B entropy on wrong value) → verify **Signal 2 prevents false braking** compared to Logprob-Only!
   - **Code (`ProgFeed`, 60+ sandbox-verified bugs)** evaluated with a **genuinely struggling student proxy** (e.g., `Qwen2.5-1.5B` / `Llama-3.2-3B`, targeting cold sandbox pass `< 50%` so real independent repair gain is measurable!).

2. **Zero-Confound Ablation Matrix (Identical Decoding Loop & Matched Compute)**:
   - `A0`: `Base + perturn_reminder` (identical sentence-decoding loop, gate **OFF**)
   - `A1`: `Matched-Freq Random Rollback` (controls for resampling/length variance)
   - `A2`: `Arithmetic / Plug-in Regex Filter` (cheap rule lower bound)
   - `A3`: `LLM-Only Critique / Semantic Gate` (**Thinking ON**, matched token & latency budget)
   - `A4`: `Logprob-Only Gate` (no Signal 2 — isolates confident-wrong & stagnation errors)
   - **`A5`: `Dual-Signal Gate (Turn-Marginal Logprob + Selective LLM Semantic Score)`**

3. **Objective + Human-Calibrated Evaluation**:
   - Continuous Pareto frontier sweeping $\tau \in [1, 6]$ bits + cold-relative surprisal;
   - **2 independent held-out CoT student solvers** (never sharing weights with the 1.5B controller) + problem-clustered paired 95% CIs;
   - Small blinded teacher packet (reusing your `teacher_packet_zh.html` reader!) to calibrate automated metrics against human judgment.

---

## 4. Transparent Compute Sync (Important Before Phase 0 / Phase 2A Scheduling)

To avoid any planning mismatch on `README_COLLABORATOR_910B.md`:
- Our shared Huawei 910B Slurm cluster is **currently heavily queued** (not a queue-free dedicated multi-card pool; for example, our `Qwen3-32B` `IB-Decode` job is queued several days out due to long 8-card leases on `node11`/`node19`), and `Mistral-Small-24B-Instruct-2501` is not cached locally yet.
- We **can** run your Phase 0 CPU unit/schema checks immediately and run `day0_910b_preflight.py` for our cached models (`Qwen2.5-7B`, `Llama-3.1-8B`, `Qwen3-8B`, `Qwen3-32B`) as soon as a short 1-card backfill slot opens.
- Practically, this is another strong reason to converge on the **lightweight Dual-Signal architecture** above: screening 100% of turns with a 5 ms `1.5B` prefill and only calling the semantic verifier on ~25% of turns uses **~5–10× less NPU compute** than 32-call/turn `P4` rollouts + dual 24B/32B judges on every turn, making a rigorous $N \ge 300$ evaluation completely realistic on our joint hardware.

Looking forward to discussing this with you before we launch the next probe!
