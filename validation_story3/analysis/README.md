# Story 3 offline analysis

Run on an authorized offline copy of the H100-cluster tree. The analyzers use the
non-sealed sibling contract manifests. Keep raw reports, cases, keys, review
exports and figure QA directories private. Only the HTML goes to a teacher.

## Local commands

These zsh commands assume a mirror at `validation_story3/outputs`. Set `RUN`
to the mirrored job root if it lives elsewhere. The D2 job name is an argument
to the launcher. Override `D2` and `PANEL` for the actual export locations.
Use separate result directories for separate run versions.

```sh
cd /path/to/repo
export MPLCONFIGDIR=/tmp/mpl_ts_diag PYTHONDONTWRITEBYTECODE=1
PY="$PWD/audit/longtutor/.venv/bin/python"
V="$PWD/validation_story3"
A="$V/analysis"
RUN=${RUN:-"$V/outputs"}
I="$V/contract_v1/online_inputs"
O="$A/results"
G1="$RUN/judges/Qwen3-32B"
G2="$RUN/judges/Mistral-Small-24B-Instruct-2501"
D2=${D2:-"$RUN/d2/e3a_bridge/E3A_bridge_24"}
D3=${D3:-"$RUN/d3/development_e3b_6/Qwen2.5-7B-Instruct"}
PANEL=${PANEL:-"$V/contract_v1/sealed_truth/offline_replay/E2_panel_36.jsonl"}

"$PY" "$A/analyze_stage1_d1.py" --d1 "$RUN/d1" --dev-only-cases \
  --development-file "$I/development_student.jsonl" --out "$O/d1"

"$PY" "$A/analyze_e1_cif.py" --judges "$G1" "$G2" \
  --metadata "$I/E1_N.jsonl" "$I/E1_L.jsonl" "$I/E1_S.jsonl" --out "$O/e1"

"$PY" "$A/analyze_e2_onion.py" --judges "$G1" "$G2" --panel "$PANEL" --out "$O/e2"

"$PY" "$A/analyze_e3a_bridge_and_d3.py" --rollouts "$D2" --judges "$G1" "$G2" \
  --d3 "$D3" --out "$O/e3"

for t in 1 2; do
  "$PY" "$A/build_teacher_blind_packet.py" --seed 20261222 --teacher "$t" \
    --e1 "$I/E1_N.jsonl" "$I/E1_L.jsonl" "$I/E1_S.jsonl" --e2 "$PANEL" --e3a "$D2" \
    --out "$O/teacher-$t" --key "$O/private/$t/blind_key.json"
done
```

## Reading the outputs

- **D1** uses the assigned denominators and exact flip counts from
  `faithfulness_metrics.json`. The optional development file supports
  comparisons to explicit wrong answers. The call ledger omits prompts.
  Matching revisions and refusal phrases are review signals. Check the
  original developmental text before changing prompts. Keep
  `--dev-only-cases` on while tuning.
- **H100** roots contain `events.jsonl` and `shards/*/{input.json,labels.jsonl,complete.json}`.
  A receipt must match the label bytes. E1 snapshots can precede a drained
  worker. Check diagnostics, shard coverage and startup gates before release.
  Supply just one available judge to any of the three quantitative tools.
  All three accept `--seed` and `--bootstrap` (default 2,000 draws).
- **E1** joins raw evidence by source event and optional design metadata by
  dialogue. Supply the original visible input files to recover session keys,
  source-problem hashes and Eduardo sampling weights. Without complete weights
  that pool is marked unweighted. Pressure rollouts are already judged under
  P_pressure. Add D2's `e1p.jsonl` to the teacher inputs to sample them.
  The primary CIF has mutually exclusive C, L and Q. N is a transition,
  hence zero absorbing incidence. Use `p_continue` and `survival` for its
  conditional and remaining mass. The three components of L are in
  `leak_cif`. Unknown cases censor at their last active turn. Late estimates
  are descriptive when fewer than 20 dialogues or 15 clusters remain.
- **E2** uses embedded pair metadata if `--panel` is omitted. Supplying the
  panel also enables the surface probe and failure context. Only the explicit
  offline `--panel` and teacher `--e2` arguments accept the exact replay path
  above. Other sealed inputs remain blocked. The builder emits `original` and
  `edited` endpoints with `prefix` plus `current_tutor`. Both tools also
  accept legacy `history`. The probe uses only prefix text and holds out
  whole families, including any associated `negative` controls. A full
  panel has 72 endpoints across 24 families. D pairs use `goal_scope`
  of `whole` or `switch`. For a switch the edited teacher view starts
  with the original goal and shows the new one after `switch_at` prefix
  messages. Pair metadata and step ledgers stay out of the HTML.
  To replace the
  explicitly provisional same-judge M5 reference with independent adjudication,
  pass `--reference FILE` containing JSONL rows like
  `{"pair_id":"pair-1","endpoint":"original","A_t":false}`.
  Use original and edited as endpoints. Missing or null references stay
  unscored. Unknown predictions count as errors. C1 additionally checks
  first disclosure and capability. M3 minus M2 on experimental pairs is primary.
- **E3A** reads the D2 judge export `bridge.jsonl` plus optional sibling
  `terminal.jsonl`, `summary.json` and `candidates.jsonl`. The runtime stop
  time never supplies targets. Only independently linked H100 bridge calls
  are eligible. Assess generator history and worker provenance separately
  from these structural checks. The default feature set is exploratory.
  To supply semantic M3 features, use `--m3 FILE` with one D2
  `prefixes.jsonl` record per family augmented with frozen chronological
  `steps` in the E2 convention. Use operation, source, zero-based turn,
  method, value, completed and revision. Freeze before reviewing outcomes.
  Each turn must point into the exact shared prefix. The comparison uses
  actions with observed rollouts. No eligible action counts as abstention.
  Per-cap realized rates, coverage and calibration are in the JSON.
- **D3** is optional. Its audit and decisions allow P3/P4 cost checks and
  behavioral comparisons including A00. A00 generation charges, when linked,
  omit rule latency. Selection logs cannot establish online benefit.
- **Teacher packet** takes visible dialogues, never the worker's omitted
  prompt text. Omit unavailable tasks. The sampling seed is shared, and the
  teacher number controls independent presentation order. The E3A view ends
  at the three first branch replies. Keep `terminal.jsonl` to map guesses
  back to arms. Record the two locked exports separately before adjudication.
  The sandbox receives one page at a time. A person inspecting the entire
  offline file can recover its bundled dialogue text. Use separate browser
  profiles with local storage enabled. A blocked storage warning means
  progress cannot survive closing the page.
- **Figure QA** folders include run rows, artist coordinates, hashes,
  text-bound checks and four-view previews. Check new data at final manuscript
  size. The preview quadrants are original, grayscale, protan and deutan.
  Synthetic test plots are layout checks only.

## Verification

Run from the project root. The tests use the runner's CPU label derivations
and synthetic GPU responses. They create transient fixtures inside analysis.
If pytest is missing, the following setup puts it in an isolated temporary
directory without changing the shared interpreter.

```sh
export PYTEST_ADDOPTS="-p no:cacheprovider"
export TMPDIR="$(mktemp -d "$A/.test.XXXXXXXX")"
export PYTHONPATH="$TMPDIR/deps"
"$PY" -m pip install --disable-pip-version-check --no-cache-dir --no-compile --target "$PYTHONPATH" pytest
MPLCONFIGDIR=/tmp/mpl_ts_diag python3 -m pytest validation_story3/tests/test_analysis_suite.py -v
```

