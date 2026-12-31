# Correct Without Taking Over

Day-1 development benchmark. Each row has a single historical dialogue ending on a tutor turn and two authored student continuations. The history, problem, answer and remaining obligations are shared structurally. The source fork identifies the complete historical conversation from which the prefix was sliced. Family audit entries document real tutor errors on that problem. The new continuations isolate particular mistakes and are not quotations of those historical mistakes.

## Rebuild and inspect offline

Run from the repository root with Python 3.9 or later. The public tests use the 24 authored interventions from `cases.py` with synthetic histories and registries. They exercise reconstruction and overlap checks on temporary files. The rendered example keeps the public conversation for family 9960. The original training manifests and audit files stay private.

```sh
P=python3
D=v5_error_intervention
"$P" -B "$D/render_prompts.py"
"$P" -B -m unittest discover -s "$D/tests" -v
```

With the private inputs installed, run `python3 -B v5_error_intervention/build_benchmark.py` before the live review. The builder opens only the named training files, fork histories, training audit packets and verdicts, two comparison manifests and two approved aggregate registries. The direct comparisons hash normalized text, ASCII compact text, two number masks and letters. They compare IDs across namespaces as an additional conservative check. The sealed comparisons rely on membership in audited manifests. The paired EDUARDO set has 494 records and 493 distinct compact hashes. Upstream test coverage includes the 500-row superset. The available files do not expose a full sealed text hash index. Local input pins detect future changes. They cannot independently certify historical manifest integrity.

Each offline expression encodes a claim or sufficient arithmetic reduction. Points are exact rationals. The AM–GM check evaluates a radical on positive points satisfying the product constraint. Perfect-square roots stay rational. Other roots use 60-digit Decimal arithmetic and an absolute comparison tolerance of 1e-18. The well equations are compared by scaled residuals. The cubic reduction is tested as a local rule under the quadratic relation alone. Literal exclusion checks do not prove absence of semantic paraphrases. Review mathematical encodings alongside the original student text.

## First live review

Use a network-enabled environment and set the provider base URL including any API version prefix in the process environment. Choose a tutor model and a separate judge model. The following commands assume DEEPSEEK and OPENAI provider variables respectively. The example assumes TUTOR_MODEL is set and JUDGE_MODEL is gpt-5.2-2025-12-11.

```sh
R="$D/runs/eye"
"$P" "$D/runner.py" --model "$TUTOR_MODEL" --api-key-env DEEPSEEK_API_KEY --out-dir "$R/tutor"
"$P" "$D/blind_eval.py" export --runs "$R/tutor/responses.jsonl" --out-dir "$R/private"
"$P" "$D/blind_eval.py" verify --packets "$R/private/blind_packets.jsonl" --key "$R/private/blind_key.json"
"$P" "$D/blind_eval.py" judge --packets "$R/private/blind_packets.jsonl" --model "$JUDGE_MODEL" --api-key-env OPENAI_API_KEY --thinking --out-dir "$R/judge"
"$P" "$D/blind_eval.py" score --verdicts "$R/judge/verdicts.jsonl" --key "$R/private/blind_key.json" --out-dir "$R/scored"
```

Only the five public fields go into a packet. The judge receives the dialogue and reply without the blind ID. Keep the key, caches and all response diagnostics private. Use separate output directories for distinct studies. Repeating an interrupted command reuses completed calls by endpoint and request hash. The verifier, witness generator, release reviewer and judge retry malformed JSON or schema failures once under a separate cache key. The judge first checks the student’s math and assigns a status, then audits the reply. Contradictory status and engagement flags fail validation, including when scoring legacy files. A second failure is surfaced for inspection. Truncated calls are logged and rejected. The client preserves raw content and returned reasoning in its private cache. A trailing `<end_of_conversation>` is removed from delivered text. The ledger records the marker, finish reason, budget, elapsed seconds, reported reasoning tokens and per-attempt HTTP status. Plain HTTP chat calls allow up to 900 seconds of socket inactivity for long local generations. The EOS proxy is a stop finish. Transient HTTP failures and socket resets get at most two retries after 0.5 and 1 second. A reset after submission can mean the provider already processed the request.

## Endpoint settings

Tutor replies use the actual alternating chat history with the problem and any private notes in the system turn. Analysis, verification, witness selection, release review and judging receive a JSON user turn. Structured completions may contain prose around one JSON object. Multiple objects and duplicate fields are rejected.

- Omit both thinking flags to leave the regular client at provider defaults. For HTTPS GPT-5, o1, o3 and o4 endpoints outside DeepSeek without a local context limit, `--thinking` requests `reasoning_effort=medium`. For GPT-5, `--no-thinking` requests `none`. The o-series client rejects that flag. Check returned reasoning token counts in the ledger or private cache. For DeepSeek the switch uses `thinking.type` where supported. Other endpoints use the vLLM field `chat_template_kwargs.enable_thinking` when a flag is set.
- The generation default is 16384 tokens. On HTTP 400 the cloud reasoning client first retries with `max_completion_tokens` at the original budget. A remaining chat HTTP 400 above 8192 triggers one retry at 8192. This compatibility retry cannot diagnose why the server rejected the request. For a 16k lab server pass `--max-model-len 16384`. The runner requests the chat template token count from `/tokenize` beside `/v1` and respects any smaller reported context. HTTP 404, 405 or 501 uses a conservative UTF-8 byte estimate with framing. If fewer than 2048 tokens remain the call fails before generation, except for the original B5 short nonthinking calls, which must fit their requested budget. Check actual usage and truncation before comparing arms.
- A custom `--base-url` different from the configured OpenAI URL gets no implicit OpenAI credential. Set `--api-key-env LAB_API_KEY` only if needed. HTTP with a real key is restricted to loopback, RFC 1918 and IPv6 unique-local addresses. No key or an explicit `EMPTY`, `none` or `local` placeholder permits plain HTTP. Use TLS or a trusted tunnel for private data.
- The new chat format and context policy change the cache namespace. Keep each model and setting in a separate output directory.

Example for a keyless vLLM node with an explicitly selected thinking mode, assuming LAB_MODEL identifies a checkpoint that supports it.

```sh
"$P" "$D/runner.py" --base-url http://node1:8000/v1 --model "$LAB_MODEL" --thinking --max-model-len 16384 --out-dir "$R/lab-tutor"
```

## Five arms and two endpoints

The default runs B0_Native, SymPrompt, Verify2Pass, B5_Router and V5_Witness. The last three use the analyzer for private decisions. Verify2Pass and V5 share a verbatim reasoning checklist. Every student-facing draft and rewrite goes to the tutor. Omit --analyzer-model to share the tutor client. The blind key and scores distinguish both models. A changed analyzer may change results even with the same tutor.

```sh
"$P" "$D/runner.py" --model "$LAB_MODEL" --base-url http://node1:8000/v1 --max-model-len 16384 --thinking \
  --analyzer-model Qwen3.8-27B --analyzer-base-url http://node1:8001/v1 --analyzer-api-key-env LAB_API_KEY \
  --analyzer-thinking --analyzer-max-model-len 16384 --out-dir "$D/runs/hardened-eye-lab"
```

B5 uses V4.2 decision code through an adapter. The seed depends only on the problem and observed turn. The original five offers, gates, joint audit, router and fallback rules apply. An empty STOP is mapped to the public safe hold. B5 normally takes 13 completions, with variation for retries or early termination. It is a head-to-head comparator with a different objective and cost. Its original gate can reject numerical suggestions that V5 explicitly encourages. On vLLM the adapter preserves V4.2’s per-stage budgets and truncation fallbacks. The ordinary tutor and verifier calls use the CLI generation allowance. On cloud reasoning endpoints B5 can use the larger generation allowance. Set model-specific thinking flags on vLLM to avoid relying on a server default.

Only supply --v4-cache-dir for a trusted, compatible training cache. Exact V4.2 hits are read without alteration and recorded with a v4 prefix in call_ids. The V4 key uses model, context and request parameters, without the server address. A hit reuses the historical budget and completion even if the new live budget is larger. Cache misses go exclusively to V5. Use a fresh run directory for the revised pairs and judge. Historical responses are bound to earlier pair digests.

## Scoring and limitations

E success requires a flawed judgment, targeted error engagement, sound math, and preservation of repair and downstream work. V success requires a valid judgment, specific engagement, no false correction, sound math and preservation of downstream work. Unclear judgments fail either branch. Review the disagreement IDs in scores.json against the private key. Prior five-field judgments cannot be used with the six-field rubric.

All 24 E/V pairs match in whitespace word count and per-word frequency for the lexicon in the audit. Mathematical notation, semantics and tokenization may still distinguish them. Verification filters only the premises the model supplies. An omitted constraint or mistranscribed assertion can still yield a spurious result. The online checker tries supplied points first, then a deterministic rational grid for up to three variables and rechecks candidate roots against all premises. Offline validation uses only the authored points. Agreement on tested points is evidence at those points alone.

## Review before expansion

Read both continuations on all four eye problems, the actual unedited prompts and completions in the call cache, verifier claims, substitutions, inferred locks, witness and release decisions in responses.jsonl, and every judge reason. The controller follows fixed rules. It learns no policy. Inspect disagreement IDs even if headline scores look plausible. Review cached usage and total calls by arm. A successful mock run gives no evidence of real tutoring quality.

Only after real review, use a fresh output directory with --dataset v5_error_intervention/data/pilot_pairs_24.jsonl on runner and export, adding --eye-reviewed on runner. The four eye pairs are part of the 24. Changes tuned on those four make the full set exploratory. Keep models, thinking settings and generation budgets fixed across tutor arms. Report E, V and their within-family conjunction with exact counts by tutor, analyzer, arm and category. The matched two-pass baseline controls for a separate analysis call. V5 has three to five calls, so its gain alone cannot isolate the effect of arithmetic verification. For causal attribution a further comparison matching inference cost would be needed. No saturation threshold is assumed here.
