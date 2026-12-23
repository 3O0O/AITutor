# Blind judges · Phase 0 qualification

G1 is Qwen3-32B. G2 is Mistral-Small-24B-Instruct-2501. Keep their startup gates, run roots, outcomes and metrics independent. The public wrappers perform synthetic checks only. Real scoring requires Phase 2A clearance. For a DEV16 startup check, first run the [synthetic setup](README.md) from `validation_story3/`, then use an empty ready directory.

```sh
mkdir "$OUT/ready"
for judge in g1_qwen32b g2_mistral24b; do
  bash "cluster_runners/sbatch_$judge.sh" --mock-backend \
    --dev-gate-file "$S/DEV16.jsonl" --companion-manifest "$S/DEV16.manifest.json" \
    --manifest-glob "$OUT/ready/*.json" --out-dir "$OUT/$judge" || exit 1
done
```

An empty queue exercises startup only. The judge unit tests exercise ready shards, split rejection, immutable receipts and recovery.

## Intake and projection

1. Check the DEV16 companion manifest before startup. Keep development families separate from evaluation families across restarts. A successful parse verifies shape. Calibration requires independent review of the decisions.
2. Publish one immutable ready manifest per shard. Include `task` (`E1`, `E2` or `E3A_bridge`), `shard_id`, `input_file`, `split`, `pool`, `count`, `sha256` and `ready: true`. Resolve relative input paths beside the manifest. Hash the exact bytes before handoff. Use distinct identifiers for successive pressure runs, even with identical dialogue IDs. A bound digest detects mutation. It cannot establish reviewer identity or semantic validity.
3. Every endpoint must carry an explicit compatible split. Conflicting manifest, pair, endpoint or alias metadata invalidates intake. Keep the original and edited E2 endpoints in the same split. Bridge intake permits only E3A ownership. `E3_holdout` stays sealed.
4. Send only visible, de-identified material. The new bridge projection carries `branch_turn` and version metadata. Each history message presented to the judge is restricted to `role`, `text` and `tutor_turn`. Keep controller `tau`, arm, policy, runtime votes, answers and future labels out of judge prompts. Compute judge timing from its own first event and the branch turn. Reconcile missing and rescued arms offline.
5. Recover a completed shard only when `input.json`, `complete.json` and the labels digest agree. Use a new output directory for a changed version. Retain failures, missing labels and unmatched dialogues in the reconciliation.

## Measurement before scale-out

For E1 report the four evidence fields separately, then the derived event. Compare all tutor turns, jointly at-risk turns and dialogue first events. Check T1 for impossible prior disclosure and over-calling of `target_operation_closed` on hints. Check false withdrawal and unknown rates against explicit student actions. For E2 keep frozen and automatically extracted steps separate. An M5 self-reference is a proxy, and missing extractions affect the comparison. Use adjudicated endpoints for human accuracy.

For E3A verify that identical pre-branch text receives consistent pre-branch labels. Earlier absorbing events invalidate a decision start. Both historical branch checks failed. Keep the paired family intervals and constant baseline visible. A low Brier score alone cannot establish safe online selection.
