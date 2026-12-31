# Adversarial Audit Notes: Why Regex Blacklists Fail and Why Protocol Decoupling Is Required

During pre-probe hardening of `v2.2` (`1cf9d90`), we ran an independent zero-context adversarial review against a candidate prose-relaxation patch for `math_verifier.py` and verified all counterexamples programmatically.

## Key Soundness Lessons

1. **Open-ended blacklists inevitably leak P0 soundness bypasses**:
   - Splitting arbitrary commas after `=` silently drops trailing contradictions/modifiers (`"3 + 5 = 8, which equals 7"`, `"3 + 5 = 8, per hour, and 2 + 2 = 4"`, `"3 + 5 = 8, and I got 9."`).
   - Open-ended RHS closing tails hide unit contradictions (`"3 feet + 5 feet = 8 in inches"`), hyphenated rates (`"3 + 5 = 8 per-hour"`), plural scales (`"3 + 5 = 8 millions"`), and rate adverbs (`"3 + 5 = 8 hourly"`).
   - Broadening `_PURPOSE` via open noun phrases (`to get the <NP>`) breaks fail-closed tutor canary 8 (`"Compute 3 + 5 + 2 to get the requested quantity."` in `test_preflight_catches_semantic_misses_even_if_local_checks_fail_closed`).
   - Broadening `_STEP_REPORT` or `_VERBAL_OPERATION` lookahead introduces disclosure regressions (`"That gives 42 in total for this person."`, `"Multiply 20 by 5 miles/hour."`, `"**multiply 20 by 5**"`).
   - Broadening `_DISCOURSE_COUNT` with `from one [a-z]+` mutates `"from one hundred and fifty"` into `"fifty"`.

2. **Strictly zero-bypass whitelists preserve `100%` soundness (`0/125` verify bypasses, `0/11` disclosure regressions, `0/18` submission bypasses, `431 passed, 1 skipped`) — yet cannot bridge `Llama-3.1-8B-Instruct` single-field prose**:
   - Even after hardening all whitelists and fixing `_completed_work` (`* 1` & exact chained 2-step) and exact-value-gated unit exceptions (`1 cup = 8 oz`, `42 pizzas * 0.5kg = 21kg`, `1kg / 0.5kg = 2 pizzas`), Wave 1 `parse_rate` on the `90` live `v2.2` `Llama-3.1-8B-Instruct` responses moved only from **`6/90 (6.67%)`** to **`12/90 (13.33%)`**.
   - Conversely, forcing multiline standalone equations inside single-field JSON broke `Llama-3.1-8B-Instruct`'s JSON serialization (`json_parse_ok` `89/90 -> 60/90`).

## Takeaway

`v2.2`'s closed-grammar soundness discipline in `math_verifier.py` is the right verification philosophy. The clean fix is **not** weakening `math_verifier.py` with open prose blacklists, but resolving the interface mismatch upstream:
- Fix `qualify_stress()` (`action_tag="ATTEMPT"` + diagnostic logging),
- Either separate Student arithmetic into a structured `equations` JSON field or test a stronger instruction-following Student model (`Qwen3.5-4B` / `gemma-4-E4B-it`), and
- Deterministically derive unique verbatim `quote` spans for `verifier/evidence` instead of relying on `ATTEMPT_1` LLM offset re-counting (`1/8 = 12.5%` live success).
