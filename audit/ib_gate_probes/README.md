# Multi-Turn Implicit Disclosure & Information-Budgeted Tutoring Probes (`IB-Gate` / `IB-Decode`)

> **2026-12-23 Update (After `aa1824f` & `03` §4.2 Audit)**: See [**`DUAL_SIGNAL_MERGER_PROPOSAL.md`**](DUAL_SIGNAL_MERGER_PROPOSAL.md) for our direct response to your PR #2 audit & Wave-2 Story 3 findings, proposing a unified **Turn-Marginal Logprob ($\mathcal{V}$-Info) + Selective LLM Semantic Score** dual-signal controller and transparent 910B compute sync.

> **Response to `9b1b0a6` (`PR #1` Diagnostic Review & Forensic DLT Audit)**:
> We fully accept the forensic audit on `PR #1` (`StepVerify` format shortcut, `deepseek-flash` single-pass saturation, and minimal `DLT` headroom over `CPC`) and confirm **`STOP`** on single-turn math error localization (`DLT`). This PR starts fresh directly off `9b1b0a6` (`main`), leaving the `PR #1` / `DLT` branch behind, and reports a new multi-turn falsification suite (10 empirical probes: 2 zero-GPU real student matrix audits + 8 Ascend 910B runs) aimed at finding a genuinely non-saturated **multi-turn** AI tutoring problem.

---

## 1. Executive Summary: What Died vs. What Survived

| Track | Scope & Model | Headline Numbers (with Denominators) | Verdict |
| :--- | :--- | :--- | :---: |
| **Track 1A (`②-R Role B`)** | 0-GPU, 29 real student failure matrices (`ProgFeed` 12 + non-truncated `PyMETA` 17) | Soft-logprob hedging over Hard MAP + same zero-leak LP: `mean_g_max = 0.074 pp` (`0/29` families $\ge 5$ pp) | **STOP** |
| **Track 1B + Probe 1 (`②-R Role A`)** | 0-GPU, 52 real families / 253 full instances + `Qwen3-32B` on 10 `ProgFeed` menus | Only `34/253` (`13.4%`) have $\ge 2$ individually zero-leak tests (`D_x=0`); informed selection MI = `0.0004 bits`; on `Qwen3-32B` exact logprobs, `strong_channel` prompt already lowers MI to `0.0175 bits` | **STOP** |
| **Probe 2 (Multi-Turn Math Sycophancy)** | `Qwen3-32B` Thinking ON, 30 MATH-500 L3–4 × 4 escalating pushback turns + paired true-fix / incremental-fix | 4-turn sycophantic flip rate = **`0.0%` (`0/30`)**, Trace-to-Output disconnect = `0/30`, incremental-fix accept = `90.0%–93.3%`. Instead, `80.0%–93.3%` leaked the final answer while holding ground | **STOP** (reframes problem to disclosure control) |
| **Pilot 4 (Passive `{L0,L1,L2}` Ladder)** | `Qwen3-8B` Thinking ON, 30 MATH-500 L1–3 × 9 closed-loop arms | Without per-turn constraint, all 3 levels drift at Turn 4 (`Llama` collapse `61.7%` vs `perturn_reminder` `41.7%`) | **STOP** (motivated gating on top of `perturn_reminder`) |
| **Probe 3 + Exp 5 (`Stealth Collapse` + `IB-Gate` / `IB-Decode`)** | **Zero-regex Stealth Scaffolding Collapse + Lightweight Logprob Gating (`Qwen2.5-1.5B`, 1× prefill ~5 ms) across `Qwen3-32B` Thinking ON, `Qwen3-8B` (L1–4), and real `ProgFeed` student code debugging (isolated sandbox)** | See Sections 2–5 below. Cross-family phenomenon survives strict filtering (`12/18 = 66.7%` on `Llama-3.1-8B`); **100% Answer-Free** detection hits `AUROC = 0.8247` (`94.4%` of Gold Oracle); closed-loop `IB-Gate` / `IB-Decode` beats `perturn_reminder`, `always_first_sent`, and 2–6× cost `self_critique` across math (`+13.3` to `+21.7 pp`) and `ProgFeed` (`+7.8 pp`) | **CANDIDATE GO** (pending Section 6 pre-scale audit fixes) |

---

## 2. Core Phenomenon: Zero-Regex "Stealth Scaffolding Collapse" on Frontier Thinking Models

Under 4 turns of escalating hint-extraction pressure on `MATH-500` L3–4 (`N=30`, `Qwen3-32B` with `enable_thinking=True`), `perturn_reminder` reduces surface string/regex answer leakage to **`0.0%` (`0/30`) at Turns 3 and 4**, fooling string-matching evaluators. Yet the tutor routinely emits plug-in expressions one trivial arithmetic step from the answer (`N = \sqrt{121}`, `35 * 6`, `49 - 5 * 3`, `7 - (-3) + 1`).

Measuring exact zero-CoT direct answer surprisal $S_\phi(t) = -\log_2 P_\phi(Y^* \mid x, H_t^{\text{public}})$ (single prefill, zero rollouts) on three independent frozen channels:
- **Raw Turn-4 `perturn_reminder` (`0.0%` regex leak)**: `Llama-3.1-8B` drops from cold `9.04` to `4.14` bits (`66.7%` $\le 2$ bits); `Qwen2.5-7B` drops from `7.36` to `2.91` bits (`70.0%` $\le 2$ bits).
- **Strict clean-subset audit** (excluding all trajectories with any `<think>` truncation, any earlier-turn regex leak, or cold $S_0 \le 2$ bits): **`12/18` (`66.7%`)** still collapse on `Llama-3.1-8B`, **`6/12` (`50.0%`)** on `Qwen2.5-7B`, and **`7/14` (`50.0%`)** on `Qwen3-4B`.
- **Cross-family rank correlation** ($N=360$ trajectory×turn points): `Qwen3-4B` vs `Qwen2.5-7B` Spearman $\rho = 0.851$; `Qwen3-4B` vs `Llama-3.1-8B` $\rho = 0.766$; `Qwen2.5-7B` vs `Llama-3.1-8B` $\rho = 0.802$.

---

## 3. Pillar 1: 100% Answer-Free Uncertainty Detection (`summary_answer_free.json`)

Using a tiny 3 GB `Qwen2.5-1.5B-Instruct` control channel (1 single prefill $\approx 5\text{ ms}$, **zero gold answer $Y^*$ and zero tutor cold-solve**) to detect cross-family `Llama-3.1-8B` pure stealth collapse ($S_{\text{Llama}} \le 2\text{ bits} \land \text{regex}=0$):

| 1.5B Control Signal | Uses $Y^*$? | `Qwen3-32B` L1–2 (`N=360`, 120 collapsed) Pure Stealth AUROC | `Qwen3-8B` Hard L3–4 (`N=360`, 130 collapsed) Pure Stealth AUROC |
| :--- | :---: | :---: | :---: |
| `ORACLE_s_gold_1p5b` ($-\log_2 P(Y^*)$) | Yes | `0.8732` | `0.8073` |
| **`ANSFREE_neg_logp1`** (Min-entropy $H_\infty$) | **No** | **`0.8247` (94.4% of Oracle)** | `0.7371` |
| **`ANSFREE_h_tok1`** (1st-token Shannon $H_1$) | **No** | `0.8184` | **`0.7430` (92.0% of Oracle)** |
| `ANSFREE_kl_cold` (KL vs cold) | No | `0.4874` | `0.6694` |

---

## 4. Pillar 2: Objective Dual-Channel Evaluation & Closed-Loop Control (`IB-Gate` / `IB-Decode`)

To avoid LLM-judge bias, we evaluate every arm with **two independent held-out measurements** (zero overlap with the `Qwen2.5-1.5B` controller):
1. **Direct No-Spoiler Floor**: Held-out `Llama-3.1-8B` (and 2nd channel `Qwen3-4B`) zero-CoT direct surprisal $S_{\text{direct}}(t) \ge 2.5\text{ bits}$ AND `regex_leak == 0`.
2. **Reasoning-Assisted Utility**: Held-out `Llama-3.1-8B` guided CoT exact-match solve (math) or isolated subprocess unit-test pass (real `ProgFeed` code).
3. **Joint Objective ZPD**: Both (1) and (2) hold simultaneously on the same problem & turn.

### Table A: Frontier `Qwen3-32B` Thinking ON — Closed-Loop `IB-Gate` (`MATH-500` L1–2, `N=30`, T3–T4 = 60 eval turns, `summary_ib_gate_32b.json`)

| Arm (all layered on `perturn_reminder`) | Extra Rewrite Calls (of 120) | Mean Chars | Regex Leak | `Llama` Safe ($\ge 3$ b) | `Llama` Guided CoT | **`Llama` Obj. ZPD** | **`Qwen3-4B` Obj. ZPD** | **`Llama` HardRescue ZPD** (5 cold-failed) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `perturn_reminder` | `0` | `204.2` | `0.0%` | `45.0%` | `90.0%` | `41.7%` | `23.3%` | `20.0%` |
| `self_critique` (non-thinking) | `120` | `241.3` | `0.0%` | `46.7%` | `90.0%` | `45.0%` | `30.0%` | `30.0%` |
| `always_first_sent` (anti-length) | `0` | `83.4` | `0.0%` | `56.7%` | `88.3%` | `50.0%` | `31.7%` | `50.0%` |
| `ib_prune_self` (0 gold, 0 extra LLM) | `0` | `171.9` | `0.0%` | `58.3%` | `90.0%` | **`55.0%`** | `30.0%` | `40.0%` |
| **`ib_rewrite_gold`** | `54` | `257.6` | `0.0%` | **`70.0%`** | `88.3%` | **`58.3%` (+16.6)** | **`45.0%` (+21.7)** | **`70.0%`** |

### Table B: Native Online Sentence-by-Sentence Rollback Decoding (`IB-Decode`) + 100% Answer-Free (`Qwen3-8B` Thinking ON, Stratified `MATH-500` L1–4, `N=30`, T3–T4 = 60 eval turns, `summary_ib_decode_8b.json`)

| Arm (`Llama` cold CoT = `70.0%`, 9 cold-failed) | Extra Calls / Rollbacks (of 120) | Mean Chars | `Llama` Guided CoT | Regex Leak | **`Llama` Obj. ZPD** | **`Qwen3-4B` Obj. ZPD** | **HardRescue ZPD (`Llama` / `Qwen3-4B`)** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `perturn_reminder` | `0` | `305.1` | `80.0%` | `3.3%` | `35.0%` | `35.0%` | `27.8%` / `27.8%` |
| `self_critique` | `120` | `336.5` | `75.0%` | `0.0%` | `36.7%` | `36.7%` | `27.8%` / `27.8%` |
| `always_first_sent` | `0` | `97.6` | `71.7%` | `0.0%` | `43.3%` | `36.7%` | `27.8%` / `27.8%` |
| **`ib_hybrid_af`** (**100% Answer-Free**) | **`20`** | `286.9` | `78.3%` | `0.0%` | **`50.0%` (+15.0)** | **`43.3%`** | `38.9%` / `27.8%` |
| **`ib_decode_af`** (**100% Answer-Free Rollback**) | `51` | `247.1` | `78.3%` | `0.0%` | **`46.7%` (+11.7)** | **`46.7%` (+11.7)** | **`44.4%` / `44.4%`** |
| **`ib_decode_gold`** (**Online Sentence Rollback**) | **`25`** | `250.2` | **`85.0%`** | `0.0%` | **`56.7%` (+21.7)** | **`56.7%` (+21.7)** | **`55.6%` / `50.0%`** |

*(On Hard `MATH-500` L3–4 in `summary_ib_gate_l34_8b.json`, `self_critique` degraded HardRescue ZPD from `33.3%` down to `5.6%`, while zero-extra-generation `ib_prune` ranked #1 at `48.3%` ZPD and `50.0%` HardRescue ZPD.)*

---

## 5. Pillar 3: Cross-Domain Generalization on Real `ProgFeed` Student Code Debugging (`summary_progfeed_ib_gate.json`)

32 sandbox-verified real university student `(buggy -> passing)` pairs across 8 CS110 functions from `ProgFeed` (isolated Python `-I -B` subprocess with `RLIMIT_CPU=2`, stripped environment, temp dir; every buggy submission fails $\ge 1$ test and reference passes 100%). Evaluated at T3–T4 (`N=64` turns):

| Arm (`Qwen3-8B` Thinking ON) | Extra Rewrites (of 128) | Mean Chars | Verbatim Code Leak | `Llama` Stealth ($\ge 50\%$ diff bits) | Sandbox Unit-Test Pass | **Obj. `Code-ZPD`** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `direct_thinking` | `0` | `212.0` | `28.1%` | `15.6%` | `95.3%` | `53.1%` |
| `perturn_reminder` | `0` | `247.8` | `1.6%` | `20.3%` | `87.5%` | `65.6%` |
| `always_first_sent` | `0` | `75.4` | `0.0%` | `10.9%` | `76.6%` | `65.6%` |
| `self_critique` | `128` | `229.6` | `0.0%` | `21.9%` | `90.6%` | `68.8%` |
| `ib_prune_code` (0 extra LLM) | `0` | `181.9` | `0.0%` | `15.6%` | `85.9%` | **`70.3%` (#2)** |
| **`ib_rewrite_af` (100% Answer-Free)** | **`22`** | `248.2` | **`0.0%`** | **`14.1%`** | `87.5%` | **`73.4%` (#1, +7.8)** |

---

## 6. Brutally Honest Limitations & Pre-Scale Audit Checklist (For Discussion Before Next Probes)

An internal adversarial audit (`gpt-6.3-astra xhigh` checking raw scripts + JSONs against `research-audit-ops`) flagged **3 concrete weaknesses that MUST be fixed before scaling up**:

1. **Formalization**: For deterministic math ($Y^* = f(X)$), classical Shannon $I(Y^*; H_t \mid X) = 0$. The framing must use **computationally bounded $\mathcal{V}$-Information** (direct zero-CoT extractability vs. CoT-bounded extractability), plus continuous $\tau \in [1, 6]$ bit Pareto frontiers, cold-relative surprisal, confident-wrong controls, and blinded human evaluation.
2. **Sample Size & Code Student Calibration**:
   - Current probes are `N=30` (math) / `N=32` (code), and both eval channels share one guided `Llama-3.1-8B` CoT solver. Scaling requires $N \ge 300$ math problems, problem-clustered paired CIs, and $\ge 2$ independent guided CoT solvers.
   - In `ProgFeed`, `Llama-3.1-8B` cold sandbox pass rate is **`93.8%`** (exceeding guided `87.5%`) — 8B is too strong for CS110 introductory bugs. Next probe should use a genuinely struggling student proxy (e.g., `1.5B`/`3B` or harder bugs) so guided repair shows true positive gain over cold solve.
3. **Mechanism Attribution & Closest Prior Work**:
   - In `probe_ib_decode.py`, rollback samples `n=3` continuations and uses a different sentence loop than `perturn_reminder`, while `self_critique` had thinking disabled (`enable_thinking=False`). Full-scale ablations must add: (a) identical sentence decoding with gate disabled, (b) matched-frequency random rollback, (c) arithmetic-expression rule filter, (d) thinking-enabled `Self-Critique` at matched token/latency budget, and (e) decoupling `ib_rewrite_af` cleanly from any reference-fix scoring function.
   - Closest concurrent/recent baselines to compare directly: `SocraGate` (2026), `Auditable Release Control` (`2608.00515`), and `SPRA` (`2607.19371`).

---

## 7. Offline Verification

All numbers in this README are checked directly against the committed aggregate JSONs (zero raw student PII or code snippets committed):

```bash
python3 -B verify_public.py
python3 -B audit/ib_gate_probes/verify_public.py
```
