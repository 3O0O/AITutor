# First post-approval baseline

The proposed first row uses 60 frozen XES3G5M expert sequences for all three tasks, with DeepSeek-V3.2 as tutor and Gemini-3-Flash-Preview as judge. Table 2 names DeepSeek-V3.2, Appendix H names Gemini-3-Flash for teaching, and the release defaults to its preview judge for all semantic comparisons. The paper leaves the Task 1 judge model unspecified. The dev row measures release behavior using the frozen sample. [Published row](https://aclanthology.org/2026.acl-long.1371.pdf#page=6) · [OpenRouter tutor ID](https://openrouter.ai/deepseek/deepseek-v3.2) · [OpenRouter judge ID](https://openrouter.ai/google/gemini-3-flash-preview)

## Offline verification

Run from `<REPO_ROOT>`. The preflight verifies the upstream commit and scripts, joins, three frozen file checksums, gold inputs and all 60 official tutor prompt hashes. The test suite blocks network access and uses temporary run directories under `/private/tmp` for simulated provider responses, staged resume, metrics, dossier extraction and failure checks.

```sh
audit/longtutor/.venv/bin/python -B audit/longtutor/scripts/run_baseline.py
audit/longtutor/.venv/bin/python -B audit/longtutor/scripts/test_offline_runner.py
```

## ChatAnywhere

The following execution commands make live requests. Supply `OPENAI_API_KEY` through the environment or the workspace `.local-config`. The shell takes precedence. `OPENAI_BASE_URL` defaults to `https://provider.invalid/v1`. Each invocation requires explicit approval of both models.

Run the first frozen item as a smoke check.

```sh
audit/longtutor/.venv/bin/python -B audit/longtutor/scripts/run_baseline.py \
  --provider chatanywhere --execute --limit 1 \
  --approve-tutor deepseek-v3.2 --approve-judge gemini-3-flash-preview
```

Extend the same run to the full 60 items. For a fresh full run in an unused directory, omit `--resume`. Use `--run-dir PATH` on both commands to override the default directory.

```sh
audit/longtutor/.venv/bin/python -B audit/longtutor/scripts/run_baseline.py \
  --provider chatanywhere --execute --limit 60 --resume \
  --approve-tutor deepseek-v3.2 --approve-judge gemini-3-flash-preview
```

Build the Markdown and JSON dossier offline. The extractor can also examine graded items from a partial run.

```sh
audit/longtutor/.venv/bin/python -B audit/longtutor/scripts/build_error_dossier.py \
  --run-dir audit/longtutor/runs/dev60-deepseek-v3.2__judge-gemini-3-flash-preview
```

## OpenRouter

Use the provider-qualified model IDs and supply `OPENROUTER_API_KEY`. To enforce an approved USD ceiling, set `APPROVED_BUDGET_USD` to that amount and supply a dedicated key with a positive, non-resetting cap within the approval, including BYOK charges. Passing `--budget-usd` checks OpenRouter's read-only key metadata before inference. [OpenRouter spending limits](https://openrouter.ai/docs/api/reference/limits)

```sh
audit/longtutor/.venv/bin/python -B audit/longtutor/scripts/run_baseline.py \
  --provider openrouter --execute --limit 60 \
  --approve-tutor deepseek/deepseek-v3.2 \
  --approve-judge google/gemini-3-flash-preview \
  --budget-usd "${APPROVED_BUDGET_USD:?set the approved USD ceiling}"
```

## Evaluation protocol

| Setting | Behavior |
|---|---|
| Prompt | Official `_build_prompts` with long history, omitted statistical and teaching modules, and `PYTHONHASHSEED=42` to freeze strategy order. |
| Transport | One active request, temperature 0.0, JSON object response format and `max_tokens` of 3,000 for the tutor and 2,500 for the judge. OpenRouter disables router fallbacks and context transforms. |
| Call limits | `--max-tutor-calls` defaults to the item limit and `--max-judge-calls` to five times that limit per invocation. Every HTTP attempt counts, including retries. `--retries` defaults to two extra attempts on HTTP 429, 5xx, timeouts or connection errors, subject to these caps. |
| Token limit | `--max-total-tokens` defaults to 2,500,000 across stages. The runner stops sending requests when reported usage reaches the cap. A reply can take usage above the cap and leave the item partial. Raising the cap on resume lets the runner reuse the logged valid reply. A successful HTTP response needs a token total or both component counts for metering. |
| Grading | Official prediction alignment, per-item grading and summary aggregation. A malformed tutor or judge reply, non-stop finish reason or persistent transport error halts the run. Results include the released ROUGE-L implementation, the judge's overall score and the paper's mean of four teaching dimensions. |
| Resume | The runner checks the protocol and prediction/grade join, skips completed keys and reuses validated responses that were logged for an interrupted item. `PARTIAL` marks work in progress. `summary.json` and `COMPLETE` describe the requested prefix, including a one-item smoke run. Increasing the limit reopens that run. |
| Provenance | The run directory holds the frozen input hashes, request prompt hashes, requested and returned model IDs, response IDs, metered usage, raw completions, predictions and grades. The summary includes image-marker strata, diagnosis confusion counts and role-level token usage. |

The Table 2 reference is **68.9 evidence accuracy, 24.7 diagnosis macro-F1, and 3.8 teaching average**. Any experiment on this dev sample, with the released grader and the selected provider, needs its own results row. Provider identity, model snapshot, scorer differences and the paper's original evaluated IDs limit exact comparability. [Table 2](https://aclanthology.org/2026.acl-long.1371.pdf#page=6) · [Scoring audit](grader.md) · [Runner](scripts/run_baseline.py)
