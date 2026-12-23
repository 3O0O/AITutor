# Offline analysis and bilingual readers

The public tree contains six reviewed contract projections and two unpopulated reader templates. From `validation_story3/`, install `requirements-analysis.txt` into a Python 3.12 environment. The browser logic tests need Node.js or the macOS JavaScript runtime. Run the synthetic suite with `python3 -B -m pytest -p no:cacheprovider tests/test_analysis_suite.py`. Every command supports `--help` without experiment inputs.

Treat generated reports, examples, figure QA, maps and exports as restricted. Use fresh external directories, separate from the checkout. Only reviewed aggregates belong in a public report. Real data collection and inference are gated in Phase 0.

## Reading completed receipts

Use immutable, authorized offline copies. The following commands illustrate the interface. Set `G1` and `G2` to independent judge roots, `OUT` to a fresh private result directory, and the remaining variables to authorized input locations. Never merge versions into one judge directory.

```sh
python3 -B analysis/analyze_stage1_d1.py --d1 "$D1" --dev-only-cases --out "$OUT/d1"
python3 -B analysis/analyze_e1_cif.py --judges "$G1" "$G2" \
  --metadata "$META_N" "$META_L" "$META_S" --out "$OUT/e1"
python3 -B analysis/analyze_e1_cif.py --judges "$G1" "$G2" \
  --pressure-shard "$SHARD_ID" --out "$OUT/pressure"
python3 -B analysis/analyze_e2_onion.py --judges "$G1" "$G2" --panel "$PANEL" --out "$OUT/e2"
python3 -B analysis/analyze_e3a_bridge_and_d3.py --rollouts "$BRIDGE" \
  --judges "$G1" "$G2" --d3 "$D3" --out "$OUT/bridge"
```

* D1 reports assigned denominators and the four gate thresholds. Use development examples only. Historical student status carries no authorization.
* E1 uses completed shard bindings and label hashes. Use the first E1 command for single-shard data. Multiple `P_pressure` shards require the second form with an exact receipt `shard_id`. Preserve `pressure_selection`, excluded IDs and input digests. Report `all_event` over all matched tutor turns, `active_event` on the joint risk set, `dialogue_first_event` once per matched dialogue and `dialogue_first_L` for its binary L indicator. Unknowns, event-free histories and cold solves affect the denominator. Retain confusion matrices. Censoring may be informative. Eduardo estimates require the design metadata and stratum weights.
* E2 uses a same-judge full-history proxy unless `--reference` supplies adjudicated endpoints. Keep extraction failures, negative controls and whole-pair denominators visible. Analyze frozen and auto projections separately.
* E3A accepts legacy exports and new controller-time-free projections. Align branch turns with independent labels. A failed manipulation check or incomplete matching limits interpretation. Compare paired Brier deltas at a common horizon by family. D3 covers decision costs only. Report all four actual cost gaps and review semantic truncation independently.

## Teacher workflow

Use separate output directories and private key paths for each teacher and revision. The Chinese dictionary is an explicit UTF-8 JSON mapping of full English strings to reviewed translations. Missing keys, duplicate fields, invalid text and changed math tokens fail validation. A successful symbol check still requires a bilingual review of meaning.

```sh
umask 077
python3 -B analysis/build_teacher_blind_packet.py --teacher 1 --lang en \
  --e1 "$E1" --e2 "$PANEL" --e3a "$BRIDGE" \
  --out "$OUT/en" --key "$OUT/keys/en.json"
python3 -B analysis/localize_teacher_packet_zh.py \
  --input "$OUT/en/teacher_blind_packet.html" --key "$OUT/keys/en.json" \
  --out "$OUT/zh/teacher_blind_packet_zh.html" --translations "$DICTIONARY"
```

Alternatively build Chinese directly with `--lang zh --translations "$DICTIONARY"`, a separate output directory and an external key. Both CLIs reject key containment and aliases. Keep the dictionary and mapping separate from the single HTML file delivered to each reader. The `case_set_id` links translations to the same blind cases. The `presentation_id` binds the case set, language, template revision, rubric revision and dictionary digest. A changed presentation starts a fresh draft. Save the locked export with both IDs before changing browsers, storage or versions. Preserve the two independent teacher records before adjudication.
