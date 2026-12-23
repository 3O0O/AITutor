# Story 3 runners · Phase 0

Use the [Day 0 guide](../README_COLLABORATOR_910B.md) for device, tokenizer and endpoint diagnostics. This distribution qualifies the **synthetic** control path. Real D1, D2, D3, prelocation and judge workloads are gated pending Phase 2A NPU adaptation, isolation and independent measurement calibration. The historical implementation targets CUDA. A successful synthetic run provides no hardware or scientific receipt.

## Reproducible offline smoke checks

Run from `validation_story3/` with the analysis dependencies installed. These commands use an empty temporary output root. The generator produces only synthetic development bundles and a tagged student fixture.

```sh
set -eu
umask 077
export PYTHON="$(command -v python3)" PYTHONDONTWRITEBYTECODE=1
OUT=$(mktemp -d)
S="$OUT/synthetic"
"$PYTHON" scripts/generate_synthetic_companion.py --out-dir "$S"
bash cluster_runners/sbatch_d1_stage1.sh --mock-backend \
  --input-file "$S/DEV16.jsonl" --companion-manifest "$S/DEV16.manifest.json" --out-dir "$OUT/mini"
bash cluster_runners/sbatch_d2_probe_and_shard.sh --mock-backend \
  --input-file "$S/DEV6.jsonl" --companion-manifest "$S/DEV6.manifest.json" \
  --student-manifest "$S/synthetic_student.json" --out-dir "$OUT/probe"
bash cluster_runners/sbatch_d3_cost_parity.sh --mock-backend \
  --split development_e3b_6 --input-file "$S/DEV6.jsonl" \
  --companion-manifest "$S/DEV6.manifest.json" --out-dir "$OUT/parity"
"$PYTHON" -m unittest discover -s cluster_runners -p 'test_*.py' -v
```

The public wrappers have no production defaults. They require `--mock-backend` first and an explicit companion manifest. Isolated unit fixtures can exercise the Python mock entry points directly. Keep all generated data outside the checkout. See [judge intake](JUDGES.md) for the other two wrappers.

## What is checked

* **Input integrity.** The [manifest](../schemas/companion_manifest.schema.json) binds protocol 1.2, purpose, split, exact file bytes, record and family counts, and a digest of the sorted unique family IDs. The checker rejects unauthorized fields and conflicting aliases. A recomputed digest alone does not authenticate a delivery. A custodian must independently authorize its origin and check the visible text for hidden targets or outcomes.
* **D1.** The mini gate uses 16 distinct development dialogues with chronological histories, a visible problem and goal, and at least one actual tutor utterance. Ten have source `L_long` and six `P_pressure`. A problem list alone fails this contract. Faithfulness scoring counts all assigned items. The thresholds are in `simulator_faithfulness_gate.json`. Historical results do not authorize a student for this release.
* **D2.** The DEV6 probe exercises the interface. Model-backed mock students require a synthetic fixture with both `mock_backend` and `synthetic_fixture` set to true. The degraded rule student is a separate development control. Real students require authenticated, version-bound Phase 2A receipts. E1P and E3A require their own split and pool. A bridge row carries the branch turn and projection version. Controller timing stays in the private terminal ledger.
* **D3.** Only `development_e3b_6` is eligible. `E3_holdout` is rejected before opening inputs, including prompt inspection and resume. The design uses six candidates, a shortlist of three and two paired samples. Shared calls are charged to each arm. Compare measured input, output, total tokens and elapsed time separately against ±5%. Also check matched batches, missing calls, unsupported quotes and semantic truncation at 180 characters. A syntactically valid decision can omit necessary reasoning. These decisions do not measure continuation outcomes.
* **Readers and labels.** Separate trainer, runtime and final-judge evidence. Keep cold solves, administrative censoring, unknown evidence, rule withdrawals, engineering failures, rescue actions and missing branches in the denominator audit. Recheck mathematical completion and the first disclosure against independent annotations.

## Worker and recovery boundaries

Set `WEIGHTS` to a dedicated absolute model root and `export STORY3_WEIGHTS_DIR="$WEIGHTS"` for device work. A lone `WEIGHTS` is accepted by the worker. Mismatched roots, unresolved placeholders and relative paths fail. The parent passes the resolved root through a restricted environment to each child. Do not place input bundles, user directories or other checkpoints inside a model directory.

The real worker requires verified Linux x86-64 Landlock read isolation. Unsupported platforms fail closed. A mock-only interpreter guard used on unsupported hosts cannot qualify kernel isolation. Keep visible inputs separate from mappings and offline scoring data. The Day 0 script tests its own device path. Phase 2A must independently demonstrate NPU worker confinement and agreement on template, tokenization, stops and decoding.

Use a fresh output directory per identity. Resume only with unchanged inputs, model, code, projection, template, seed and decoding settings. Verify completed receipts and ledger digests before aggregation. Keep failed attempts and incomplete arms visible. Never reuse a historical output directory for current tests.
