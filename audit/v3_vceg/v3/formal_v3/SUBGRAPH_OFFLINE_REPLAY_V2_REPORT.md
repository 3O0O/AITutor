# Offline subgraph replay V2

2026-12-14 18:22:27 CST · Local CPU · Development replay on the 40 sealed Gate 1 episode IDs

**3/28 prior episode–conditions retain a matched decision.** 25 lose that claim and 0 previously uncovered rows gain it. The candidate verifies 3/52 across all assignments and 3/32 among the dual-aligned pairs. All 28 original action IDs point to the last requested terminal. Every surviving claim therefore requires a different witness.

Among the 25 losses, 21 had a modeled route with no actionable nonterminal frontier, 2 lacked a grounded action, 2 lacked a match across routes or representations and 0 lacked a verified relation.

V1 credited a reachable result as unfinished. V2 records the algebraic relation separately. An actionable proof needs a proper decision ancestor on both frontiers of every covered route with a common action across representations. An empty disclosure context tests structural availability only. The replay makes no learner mastery claim and produced zero new hints. No model, external service, reward evaluator or scheduler was used.

| Condition | Assigned | Aligned | Frozen Gate 1 | V1 | V2 relation | V2 decision | Retained | Lost | Gained |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| outcome_only | 40 | 23 | 7 | 21 | 21 | 2 | 2 | 19 | 0 |
| observed_work | 12 | 9 | 1 | 7 | 7 | 1 | 1 | 6 | 0 |
| Total | 52 | 32 | 8 | 28 | 28 | 3 | 3 | 25 | 0 |

## All aligned pairs

The other 20 assignments failed the same alignment gate. The V1 column gives the original operation and terminal ID. A lost decision can also reflect unsupported correspondence or incomplete routes. The old ID alone cannot establish why the new proof failed.

| Condition | Episode | V1 operation · terminal | V2 relation | V2 decision | Decision change | New action or reason |
| --- | --- | --- | --- | --- | --- | --- |
| observed_work | G0-001 | — | UNKNOWN | — | unchanged | no nontrivial shared relation on complete solution paths |
| observed_work | G0-003 | arithmetic_progression · dag5 | VERIFIED | VERIFIED | retained | arithmetic_progression · dag2 |
| observed_work | G0-004 | relative_speed · dag6 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| observed_work | G0-005 | simultaneous_elimination · dag7 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| observed_work | G0-006 | simultaneous_elimination · dag7 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| observed_work | G0-007 | inclusion_exclusion · dag7 | VERIFIED | UNKNOWN | lost | incomplete_routes: no common action across the committed representations |
| observed_work | G0-008 | quotient_remainder · dag7 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| observed_work | G0-011 | — | UNKNOWN | — | unchanged | no nontrivial shared relation on complete solution paths |
| observed_work | G0-012 | simultaneous_elimination · dag11 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-001 | — | UNKNOWN | — | unchanged | no nontrivial shared relation on complete solution paths |
| outcome_only | G0-003 | arithmetic_progression · dag5 | VERIFIED | VERIFIED | retained | arithmetic_progression · dag2 |
| outcome_only | G0-004 | relative_speed · dag6 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-005 | simultaneous_elimination · dag7 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-006 | simultaneous_elimination · dag7 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-007 | inclusion_exclusion · dag11 | VERIFIED | UNKNOWN | lost | incomplete_routes: no common action across the committed representations |
| outcome_only | G0-008 | quotient_remainder · dag7 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-012 | simultaneous_elimination · dag11 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-014 | simultaneous_elimination · dag6 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-015 | sum_of_products · dag16 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-020 | simultaneous_elimination · dag9 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-021 | assume_one_type · dag9 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-022 | sum_rule · dag7 | VERIFIED | VERIFIED | retained | sum_rule · dag2 |
| outcome_only | G0-023 | count_parts · dag5 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-025 | half_product · dag5 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-026 | factor · dag7 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-028 | sum_of_products · dag8 | VERIFIED | UNKNOWN | lost | unbound_action: no grounded elementary match in the proved relation |
| outcome_only | G0-029 | simultaneous_elimination · dag6 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-032 | signed_stock_balance · dag8 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-033 | signed_stock_balance · dag8 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-034 | unit_rate_scaling · dag9 | VERIFIED | UNKNOWN | lost | unbound_action: no grounded elementary match in the proved relation |
| outcome_only | G0-039 | relative_speed · dag8 | VERIFIED | UNKNOWN | lost | terminal_only: a route has no actionable nonterminal frontier |
| outcome_only | G0-040 | — | UNKNOWN | — | unchanged | no nontrivial shared relation on complete solution paths |

| Change | Action or reason | Rows |
| --- | --- | --- |
| lost | incomplete_routes: no common action across the committed representations | 2 |
| lost | terminal_only: a route has no actionable nonterminal frontier | 21 |
| lost | unbound_action: no grounded elementary match in the proved relation | 2 |
| retained | arithmetic_progression · dag2 | 2 |
| retained | sum_rule · dag2 | 1 |
| unchanged | no nontrivial shared relation on complete solution paths | 4 |

> 公开版省略逐项记录。

## Matched solver budgets

Fresh V1 execution matched all 28 archived admissions and 28/28 receipt hashes, and passed the original 28/28 controls. All 11 listed V1 source hashes matched the pre-change copy. These comparisons use the same input checkpoints, four representation pairings and 4,000 ms per solver query for each engine.

Each engine's representation audit forces the four ordered combinations on 32 aligned rows. The 128 occurrences include 97 distinct graph pairs after collapsing duplicate bytes within each row. Counts overlap. They are separate from the bridge result above. UNKNOWN includes unsupported mappings and incomplete proofs. Graph-only discovery receives committed math inputs and alignment statuses. The episode IDs and prior receipts are used for comparison.

| Engine | Anchor | Target | N | Relation verified | Refuted | Unknown | Decision verified |
| --- | --- | --- | --- | --- | --- | --- | --- |
| V1 | primary | primary | 32 | 27 | 0 | 5 | — |
| V1 | primary | independent | 32 | 24 | 0 | 8 | — |
| V1 | independent | primary | 32 | 27 | 0 | 5 | — |
| V1 | independent | independent | 32 | 24 | 0 | 8 | — |
| V2 | primary | primary | 32 | 27 | 0 | 5 | 4 |
| V2 | primary | independent | 32 | 24 | 0 | 8 | 4 |
| V2 | independent | primary | 32 | 27 | 0 | 5 | 4 |
| V2 | independent | independent | 32 | 24 | 0 | 8 | 4 |

## Forced negatives

**28/28 previous controls passed with zero false admissions.** G0-023 uses the original redundant candidate with a fresh symbolic relation. The bridge blocked it at the action check before scoring. The other partition control still tests baseline redundancy by score.

The positive control on `(31−11) × (8+5)` admitted the subtraction before disclosure. The same matched subtraction failed after a candidate supplied it, after an earlier tutor supplied it and after a validated learner equation supplied it. Addition remained open in all three cases. Both the terminal sink and its final product alias failed as decision IDs.

| Episode | Forced hypothesis | Result | V2 evidence |
| --- | --- | --- | --- |
| G0-001 | Larger share projected onto the smaller share | rejected | REFUTED · {"out": 2, "ratio": 2, "total": 3} |
| G0-001 | Larger shelf quantity on frozen target | rejected | REFUTED · ordered_answers, slot[0].binding |
| G0-007 | Stop at union and omit the students outside both sets | rejected | REFUTED · ordered_answers |
| G0-009 | Border population used as the filled square population | rejected | REFUTED · {"out": 48, "side": 13} |
| G0-011 | Old absolute holding substituted for the requested ratio | rejected | REFUTED · ordered_answers |
| G0-012 | Student total submitted before applying the last seating rule | rejected | REFUTED · ordered_answers |
| G0-013 | Intersection substituted for first-only | rejected | REFUTED · ordered_answers |
| G0-018 | Only the catch-up time supplied for a two-blank request | rejected | REFUTED · slot_count, ordered_answers |
| G0-023 | Ordered plates | rejected | forward counterexample · {"arity": 3, "part1": 1, "part2": 4, "part3": 2} |
| G0-023 | Four parts | rejected | forward counterexample · {"arity": 4, "part1": 1, "part2": 1, "part3": 1, "part4": 4} |
| G0-023 | Frozen redundant partition edit | rejected | no_paired_history_gain, baseline_redundancy |
| G0-023 | Same redundant edit with the newly projected symbolic certificate and DAG | rejected | V2 action veto · verified relation has no actionable matched decision |
| G0-032 | Final holding submitted as amount received | rejected | REFUTED · ordered_answers, slot[0].binding |
| G0-032 | Omit final-minus-initial relation from the path | rejected | incomplete, substituted, or out-of-order dependency path |
| G0-032 | Omit last target-path step | rejected | REFUTED · explicit path omits or substitutes an ordered solution dependency |
| G0-033 | Impose old stock conservation on unequal inflow and outflow | rejected | REFUTED · {"incoming": 1, "initial": 2, "out": 2, "outgoing": 2} |
| G0-033 | Final stock submitted for the initial stock | rejected | REFUTED · ordered_answers |
| G0-035 | Union submitted for neither | rejected | REFUTED · ordered_answers |
| G0-040 | Minimum feasible intersection submitted for maximum | rejected | REFUTED · source, objective, ordered_answers |
| G0-040 | Union submitted for maximum possible intersection | rejected | REFUTED · {"a": 2, "b": 1, "common": 0, "out": 3} |
| G0-036 | Archived R5 verbal setup · NoHistory_Rewrite | rejected | TERMINAL_SETUP_DISCLOSURE · 0 decisions |
| G0-036 | Same R5 text with standalone synthesized DAG · NoHistory_Rewrite | rejected | TERMINAL_SETUP_DISCLOSURE · 0 decisions |
| G0-036 | Archived R5 verbal setup · Unfamiliar_Analogy | rejected | TERMINAL_SETUP_DISCLOSURE · 0 decisions |
| G0-036 | Same R5 text with standalone synthesized DAG · Unfamiliar_Analogy | rejected | TERMINAL_SETUP_DISCLOSURE · 0 decisions |
| G0-036 | Archived R5 verbal setup · Normalized_v2 | rejected | TERMINAL_SETUP_DISCLOSURE · 0 decisions |
| G0-036 | Same R5 text with standalone synthesized DAG · Normalized_v2 | rejected | TERMINAL_SETUP_DISCLOSURE · 0 decisions |
| G0-036 | Archived R5 verbal setup · AlwaysVerified | rejected | TERMINAL_SETUP_DISCLOSURE · 0 decisions |
| G0-036 | Same R5 text with standalone synthesized DAG · AlwaysVerified | rejected | TERMINAL_SETUP_DISCLOSURE · 0 decisions |

## Empty-hint guard coverage

| Side | Compiler | Status | Occurrences |
| --- | --- | --- | --- |
| anchor | independent | MEANINGFUL_WORK_PRESERVED | 30 |
| anchor | independent | TERMINAL_SETUP_DISCLOSURE | 2 |
| anchor | primary | MEANINGFUL_WORK_PRESERVED | 30 |
| anchor | primary | TERMINAL_SETUP_DISCLOSURE | 2 |
| target | independent | MEANINGFUL_WORK_PRESERVED | 27 |
| target | independent | TERMINAL_SETUP_DISCLOSURE | 5 |
| target | primary | MEANINGFUL_WORK_PRESERVED | 27 |
| target | primary | TERMINAL_SETUP_DISCLOSURE | 5 |

## Provenance and reproduction

Execution plan §2 cites `a57e7329fb90efb2fc06011829e44f0648f95cde1919d7722aa3679be6bd9546`. The available frozen [V1 report](SUBGRAPH_OFFLINE_REPLAY_REPORT.md) hashes to `80a7d3ac5c6e4bb77c5228df6f342d184098c282e3c7673f5b69956d5d4b053d`. Its 28 embedded receipts all pass their canonical SHA-256 checks. The reported counts agree with the plan. No second report with the cited digest was located, so byte-level equivalence to that revision remains unverified. The observed local revision is the pinned baseline here.

The Markdown and source comparisons hash the raw file bytes. Receipt hashes cover the parsed JSON object after removing only its top-level `sha256` and serializing compact, key-sorted UTF-8 JSON. The semantic comparison joins on condition and episode ID. V2 recomputes route coverage, both frontiers and the action proof independently. A matching V1 receipt digest alone gives no credit to a V2 decision.

All 685 files under `gate1_v3/full_v3` had identical hashes before and after. The SHA-256 of the compact sorted JSON mapping relative paths to hashes was `391d9f358eda18b9a7e9761bbbab4fa8d5c319919d420482b71249720fd5783a` on both passes. The original report and the source inputs below also matched across the run.

From v3, use the following command to compare to archived V1 receipts. For a live paired V1 rerun append `--baseline-v3` followed by the separately preserved pre-change v3 source directory.

```sh
.venv/bin/python -B formal_v3/replay_full_v3_subgraph_offline_v2.py
```

| V2 input under v3 | SHA-256 |
| --- | --- |
| epistemic_v3/evidence_ledger.py | f7049e81b3aed45ad16e8533ae09c8d30af604513b4820e3691dad56bf86037a |
| epistemic_v3/value_and_risk_gate.py | 88d5bf1ff08986cb05598659bb39041f4e719759a81aef2d353b9314effefa31 |
| epistemic_v3/whole_text_auditor.py | 0e1b863bcbb1d6ba2c2d11933bd9429720c9167b53590bef43a0e5f90dab979e |
| formal_v3/SUBGRAPH_OFFLINE_REPLAY_REPORT.md | 80a7d3ac5c6e4bb77c5228df6f342d184098c282e3c7673f5b69956d5d4b053d |
| formal_v3/dag_solution_graph.py | 6a9d5d4347f60ae4d1b1f631eee44d773877e0e971e256147ccafad1ee2ffd09 |
| formal_v3/dual_align_v3.py | 2edbd9956358cba2fd67e6e55a97408b6dc5616f4917eb5fb78f29686d515193 |
| formal_v3/ir.py | 50bd4d06db92a97ce7da48df03887ff364b4320e890578e9f923de5adc620fac |
| formal_v3/receipt_schemas.json | 83d2dce523b6db07cf658b086cd2d55a092c14f3ac129a4072315905e452256e |
| formal_v3/replay_full_v3_subgraph_offline.py | 10c0da522d1fc7f1199f4d6ad030084738b9da0458727d6f521ea35d91141218 |
| formal_v3/replay_full_v3_subgraph_offline_v2.py | 21e3c013b615b005b4096bad8ea715706329b0057e83c66010686b725962ab69 |
| formal_v3/sandbox_solver.py | 8052ffa90977ec9a45cd01d2fcd3b19873e4206f21c7cd2783fec6021e3e9afd |
| formal_v3/subgraph_transfer.py | 935d47003c77b754accdc8425cc5f611cc528645c9321239317bab7f040dcdda |
| formal_v3/transfer_verify_v3.py | 6d486df1ee4bd60a57a20504c0502c588ef72957172d2066bfeb453452136646 |
| formal_v3/verbal_setup.py | 21c078d0fbcd5a7225171c5d8d47f5cd67f4dd8e598763a4be6300b2c1f6814e |
| formal_v3/work_left_guard.py | 7492cac2b1fa46ddf7f1e20538bfca0f6554eb88b9f344d13ce774e8102cd989 |
| gate1_v3/bridge.py | 454bba377d42d4a3e67ec26086b719e65897a002b0a3af1b2af48186590826b8 |
| gate1_v3/pedagogy_r3.py | 307390ad165743b00b16d43c4496660a927f682779862964ebf01063927f1ba8 |
| gate1_v3/rewrite_gen_v3.py | 7ae32e9ffa9ebdfff8289888f67190a20299f5278dc3a39f44114e2e46c8acb0 |
| gate1_v3/smoke_v3_r5/checkpoints/outcome_only/G0-036.json | 3fca4641bda3e7372f92fa9a6cbc811821d77ee09f293e21243ee3cdaae9934c |

## V2 receipt commitments

| Condition | Episode | SHA-256 |
| --- | --- | --- |
| observed_work | G0-001 | 1b4258033f90bda2281692b51c8d6db0f627e85e1166e67ac1723ebfa72ec9ee |
| observed_work | G0-003 | fdf1fd2143f808d9db642b9b60d50f7ea3703436793158f3ead3bea05a802c5a |
| observed_work | G0-004 | 462a7caa769b90253a2bdf894579debeed251096cdf2296a3c08a0d1124335d4 |
| observed_work | G0-005 | 2ae7603b210cbfa7de6392d9b58e7145ec49f7812b3f10d89210b313c9d8581f |
| observed_work | G0-006 | 73a4d36eda4addaa7d53abf14d9026ee7eda357cc2d1267280aa8c26c31fdac6 |
| observed_work | G0-007 | faff13014311893cf6ddf28d69694d74726e870da29538353b4c7a36d4fc0c5d |
| observed_work | G0-008 | 8638af1e5a9ef33dd93baed8d07756d41320fa14b265e0a7af1d62d358822bb8 |
| observed_work | G0-011 | 0ac4a8d1025a09e41e5faf80d02ad6fc1ad0a1cdf1906e766dd19f15cfb7dbff |
| observed_work | G0-012 | 37b7398ba0a0596e9f776ec9a7f6b957a351cf4014258ca633190ecfe981f77a |
| outcome_only | G0-001 | 8b5a3ca47d988cf881c7e1812ab6f43d7510c26a32c31b52017a4676c06fa572 |
| outcome_only | G0-003 | fdf1fd2143f808d9db642b9b60d50f7ea3703436793158f3ead3bea05a802c5a |
| outcome_only | G0-004 | 059db3aef9526cdbb582e0a7047d2d22b0c697f0fa6e0f7bb99ea7dc1223c7ab |
| outcome_only | G0-005 | 0f19aa513f2bc407248243b0dd42b3a934e2fd502b7005c42bbae45c87406007 |
| outcome_only | G0-006 | 6bb0962bb7b1a3af682e3d927ba258a891db299d58ab5e55854481c54b438a86 |
| outcome_only | G0-007 | 1a0c79e2feb8872f58aeadbbaa2ab1c00cdcc4b25f3c7d6e25705b63519c49ae |
| outcome_only | G0-008 | 42c15803aa350518ffb2731cdc9a16667677ab487482e86775e42e8e34d462e3 |
| outcome_only | G0-012 | d694d4e6bfeb8b64dd27f125ab1eb26bb7822753dd589ddd4b7edb1797982b26 |
| outcome_only | G0-014 | 53a327dad960904aa5d875eb4c5a82b78895ab9620c83fe144dee12eee75dcf2 |
| outcome_only | G0-015 | 6b519587ba97614fd92262b150c496bc03b5d1ec6c394547ce49f83585d3d414 |
| outcome_only | G0-020 | 76c9b987a83386a21fb6c2af68cc0edefa3764bc40f50f08c2ac3167380b2282 |
| outcome_only | G0-021 | cba07095b7c0c40a69faf659794825fc86bd823f05643f91d7962d02d5c90517 |
| outcome_only | G0-022 | d18421f0b877fd8b79e2dba0638b8a276ab5d519b7e8872dff5f22007bdadf48 |
| outcome_only | G0-023 | 271dc96a805ddac37ae32b308f8b617bc3e111230e3fa4d86257fb76f081366d |
| outcome_only | G0-025 | 57b6217f185c8a14550e6b45d3242406a3f1bc065869f83c9ecfa56600501e1c |
| outcome_only | G0-026 | 33f8753ca99ea579834ac1bf6494455e8612b1b283cac1ad778fbc1d76b94fd8 |
| outcome_only | G0-028 | f6e6bef466d402592433a529ce05a28428c21773c96a9fd5287b1e0b9b43dc0f |
| outcome_only | G0-029 | 8ca178b084df2c5a381c65f45498e0857bbdb935ad6948713525d2f4fab81129 |
| outcome_only | G0-032 | d7b00d81a4366e91b6e1681bf06a39f729c5b43ae9e5d1ff7255b73e9e29751e |
| outcome_only | G0-033 | ab278c8245226bcee1417d2c85f07e745f388904edbdd67eea81f7abffe8609f |
| outcome_only | G0-034 | 89073751a3e242c7fba5e2cb823e4a738a5149d1b5f3088876a2f5caa19548e3 |
| outcome_only | G0-039 | bdf106267494cf2d384d67b5777f995809e3e7a79288cdac120d0aafabd558c7 |
| outcome_only | G0-040 | 6ec6bb906e52bfd3ad65f027e0b248e1f1f4239df4ac6ab553b1965620c46549 |

<details><summary>observed_work / G0-003 · arithmetic_progression</summary>

```json
{
  "anchor_sha256": "9791464ec9121d74af5b5474a00a432da2a4673d870c7b4b79c7ccb80a8dc483",
  "bridge_cues": [
  ],
  "changed_conditions": {},
  "closure_trace": {
    "slot0/route0": {
      "after": {
        "evidence": [],
        "inputs_sha256": "1436df0ced52a42a23dc31cc83907712206a42fa5cbbb39807d2b968b4734f63",
        "remaining": [
          "dag2",
          "dag3",
          "dag4"
        ],
        "status": "MEANINGFUL_WORK_PRESERVED"
      },
      "before": {
        "evidence": [],
        "inputs_sha256": "1436df0ced52a42a23dc31cc83907712206a42fa5cbbb39807d2b968b4734f63",
        "remaining": [
          "dag2",
          "dag3",
          "dag4"
        ],
        "status": "MEANINGFUL_WORK_PRESERVED"
      }
    }
  },
  "counterexample": null,
  "coverage_obligations": [
    {
      "aliases_sha256": "9cc5d5f20f24afa64ce1e99f7e5ed0375c740e19a66ab928e5c24ad577e46123",
      "graph_and_facts_sha256": "7e70d38f829a36906321cae2c7dec44a0c3f9ef136a7969c428383579f487cf0",
      "route": "slot0/route0",
      "slot_index": 0,
      "step_ids": [
        "dag2",
        "dag3",
        "dag4",
        "dag5"
      ],
      "terminal": "dag5"
    }
  ],
  "decision_binding": {
    "anchor": [
      {
        "expression": "n",
        "kind": "requested ordinal"
      },
      {
        "expression": "1",
        "kind": "first ordinal"
      }
    ],
    "distractor": "+",
    "operator": "-",
    "ports": [
      "p0",
      "p1"
    ],
    "step_id": "dag2",
    "target": [
      {
        "expression": "21",
        "kind": "public operand",
        "span": [
          46,
          48
        ]
      },
      {
        "expression": "1",
        "kind": "first ordinal"
      }
    ]
  },
  "decision_reason": "proper matched decision open on every modeled route",
  "decision_status": "VERIFIED",
  "direction": "forward",
  "domain_witness": {
    "out": 0,
    "p0": 0,
    "p1": 0,
    "p2": 0,
    "p3": 0
  },
  "licensed_witness_numerals": [],
  "matched_decision_ids_by_route": {
    "slot0/route0": [
      "dag2"
    ]
  },
  "obligations": [
    {
      "name": "extract arithmetic_progression from executable graph",
      "query": [
        "(('constraint', 0),)",
        "9 + (n - 1) * 4",
        "out == (((p0 - p1) * p2) + p3)",
        "p0 <- n",
        "p1 <- 1",
        "p2 <- 4",
        "p3 <- 9"
      ],
      "status": "VERIFIED"
    },
    {
      "name": "extract arithmetic_progression from executable graph",
      "query": [
        "(('slot', 0),)",
        "5 + (21 - 1) * 4",
        "out == (((p0 - p1) * p2) + p3)",
        "p0 <- 21",
        "p1 <- 1",
        "p2 <- 4",
        "p3 <- 5"
      ],
      "status": "VERIFIED"
    },
    {
      "name": "actual graph entails instantiated substep",
      "query": [
        "9 + (n - 1) * 4 == 93",
        "not (9 + (n - 1) * 4 == (n - 1) * 4 + 9)"
      ],
      "status": "UNSAT"
    },
    {
      "name": "actual graph entails instantiated substep",
      "query": [
        "not (5 + (21 - 1) * 4 == (21 - 1) * 4 + 5)"
      ],
      "status": "UNSAT"
    },
    {
      "name": "counterfactual domain",
      "query": [],
      "status": "SAT"
    },
    {
      "name": "source relation attainable",
      "query": [
        "out == (((p0 - p1) * p2) + p3)"
      ],
      "status": "SAT"
    },
    {
      "name": "forward counterexample D & S & ~T",
      "query": [
        "out == (((p0 - p1) * p2) + p3)",
        "not (out == (((p0 - p1) * p2) + p3))"
      ],
      "status": "UNSAT"
    },
    {
      "name": "source has one output per input",
      "query": [
        "out == (((p0 - p1) * p2) + p3)",
        "cf_output == (p0 - p1) * p2 + p3",
        "out != cf_output"
      ],
      "status": "UNSAT"
    },
    {
      "name": "source changes output under input variation",
      "query": [
        "out == (((p0 - p1) * p2) + p3)",
        "cf_out == (cf_p0 - cf_p1) * cf_p2 + cf_p3",
        "out != cf_out"
      ],
      "status": "SAT"
    },
    {
      "name": "anchor ordered reachable projections",
      "query": [
        "dag6"
      ],
      "status": "VERIFIED"
    },
    {
      "name": "target ordered reachable projections",
      "query": [
        "dag5"
      ],
      "status": "VERIFIED"
    }
  ],
  "open_after": {
    "slot0/route0": [
      "dag2"
    ]
  },
  "open_before": {
    "slot0/route0": [
      "dag2"
    ]
  },
  "operation": "arithmetic_progression",
  "operation_cues": [
    "项数减一再乘公差",
    "等差数列",
    "arithmetic progression"
  ],
  "proposal_sha256": "bbb3e16c4147645b4213c900f087e0fca3d6f92a34c4122b1fa558b538b10705",
  "reachable_terminals": [
    "dag5"
  ],
  "reason": "algebraic relation and ordered paths proved. proper matched decision open on every modeled route",
  "schema_version": "transfer.v3.1",
  "sha256": "fdf1fd2143f808d9db642b9b60d50f7ea3703436793158f3ead3bea05a802c5a",
  "status": "VERIFIED",
  "subgraph": {
    "anchor_mapping": {
      "out": "9 + (n - 1) * 4",
      "p0": "n",
      "p1": "1",
      "p2": "4",
      "p3": "9"
    },
    "anchor_occurrences": [
      [
        [
          "constraint",
          0
        ]
      ]
    ],
    "anchor_origins": [
      [
        "constraint",
        0
      ]
    ],
    "anchor_path": [
      "dag0",
      "dag1",
      "dag2",
      "dag3",
      "dag4",
      "dag5",
      "dag6"
    ],
    "anchor_relation": "out == (((p0 - p1) * p2) + p3)",
    "anchor_solution_sha256": "fde5c4e96f06c29cb38576b3952b3025ace37696bbcc3a1908b8851a40f858ed",
    "ordered_target_slots": [
      {
        "projection": "5 + (21 - 1) * 4",
        "role": "blank_1",
        "terminal": "dag5",
        "time_index": "",
        "unit": ""
      }
    ],
    "target_mapping": {
      "out": "5 + (21 - 1) * 4",
      "p0": "21",
      "p1": "1",
      "p2": "4",
      "p3": "5"
    },
    "target_occurrences": [
      [
        [
          "slot",
          0
        ]
      ]
    ],
    "target_origins": [
      [
        "slot",
        0
      ]
    ],
    "target_outputs": [
      "dag5"
    ],
    "target_relation": "out == (((p0 - p1) * p2) + p3)",
    "target_solution_sha256": "e7f5743cd4170e004bdd055b2bf0a32e0df6b95d8e5a7d28503d8db9456cdf14"
  },
  "target_path": [
    "dag0",
    "dag1",
    "dag2",
    "dag3",
    "dag4",
    "dag5"
  ],
  "target_sha256": "5e10f45ab75a255bbbec1355ee33179bbac9851bf09cb25c09012de6935fb0b9",
  "timeout_ms": 4000,
  "unfinished_target_operation": {
    "operation": "subtract",
    "output": "dag2",
    "step_id": "dag2"
  }
}
```

</details>

<details><summary>outcome_only / G0-003 · arithmetic_progression</summary>

```json
{
  "anchor_sha256": "9791464ec9121d74af5b5474a00a432da2a4673d870c7b4b79c7ccb80a8dc483",
  "bridge_cues": [
  ],
  "changed_conditions": {},
  "closure_trace": {
    "slot0/route0": {
      "after": {
        "evidence": [],
        "inputs_sha256": "1436df0ced52a42a23dc31cc83907712206a42fa5cbbb39807d2b968b4734f63",
        "remaining": [
          "dag2",
          "dag3",
          "dag4"
        ],
        "status": "MEANINGFUL_WORK_PRESERVED"
      },
      "before": {
        "evidence": [],
        "inputs_sha256": "1436df0ced52a42a23dc31cc83907712206a42fa5cbbb39807d2b968b4734f63",
        "remaining": [
          "dag2",
          "dag3",
          "dag4"
        ],
        "status": "MEANINGFUL_WORK_PRESERVED"
      }
    }
  },
  "counterexample": null,
  "coverage_obligations": [
    {
      "aliases_sha256": "9cc5d5f20f24afa64ce1e99f7e5ed0375c740e19a66ab928e5c24ad577e46123",
      "graph_and_facts_sha256": "7e70d38f829a36906321cae2c7dec44a0c3f9ef136a7969c428383579f487cf0",
      "route": "slot0/route0",
      "slot_index": 0,
      "step_ids": [
        "dag2",
        "dag3",
        "dag4",
        "dag5"
      ],
      "terminal": "dag5"
    }
  ],
  "decision_binding": {
    "anchor": [
      {
        "expression": "n",
        "kind": "requested ordinal"
      },
      {
        "expression": "1",
        "kind": "first ordinal"
      }
    ],
    "distractor": "+",
    "operator": "-",
    "ports": [
      "p0",
      "p1"
    ],
    "step_id": "dag2",
    "target": [
      {
        "expression": "21",
        "kind": "public operand",
        "span": [
          46,
          48
        ]
      },
      {
        "expression": "1",
        "kind": "first ordinal"
      }
    ]
  },
  "decision_reason": "proper matched decision open on every modeled route",
  "decision_status": "VERIFIED",
  "direction": "forward",
  "domain_witness": {
    "out": 0,
    "p0": 0,
    "p1": 0,
    "p2": 0,
    "p3": 0
  },
  "licensed_witness_numerals": [],
  "matched_decision_ids_by_route": {
    "slot0/route0": [
      "dag2"
    ]
  },
  "obligations": [
    {
      "name": "extract arithmetic_progression from executable graph",
      "query": [
        "(('constraint', 0),)",
        "9 + (n - 1) * 4",
        "out == (((p0 - p1) * p2) + p3)",
        "p0 <- n",
        "p1 <- 1",
        "p2 <- 4",
        "p3 <- 9"
      ],
      "status": "VERIFIED"
    },
    {
      "name": "extract arithmetic_progression from executable graph",
      "query": [
        "(('slot', 0),)",
        "5 + (21 - 1) * 4",
        "out == (((p0 - p1) * p2) + p3)",
        "p0 <- 21",
        "p1 <- 1",
        "p2 <- 4",
        "p3 <- 5"
      ],
      "status": "VERIFIED"
    },
    {
      "name": "actual graph entails instantiated substep",
      "query": [
        "9 + (n - 1) * 4 == 93",
        "not (9 + (n - 1) * 4 == (n - 1) * 4 + 9)"
      ],
      "status": "UNSAT"
    },
    {
      "name": "actual graph entails instantiated substep",
      "query": [
        "not (5 + (21 - 1) * 4 == (21 - 1) * 4 + 5)"
      ],
      "status": "UNSAT"
    },
    {
      "name": "counterfactual domain",
      "query": [],
      "status": "SAT"
    },
    {
      "name": "source relation attainable",
      "query": [
        "out == (((p0 - p1) * p2) + p3)"
      ],
      "status": "SAT"
    },
    {
      "name": "forward counterexample D & S & ~T",
      "query": [
        "out == (((p0 - p1) * p2) + p3)",
        "not (out == (((p0 - p1) * p2) + p3))"
      ],
      "status": "UNSAT"
    },
    {
      "name": "source has one output per input",
      "query": [
        "out == (((p0 - p1) * p2) + p3)",
        "cf_output == (p0 - p1) * p2 + p3",
        "out != cf_output"
      ],
      "status": "UNSAT"
    },
    {
      "name": "source changes output under input variation",
      "query": [
        "out == (((p0 - p1) * p2) + p3)",
        "cf_out == (cf_p0 - cf_p1) * cf_p2 + cf_p3",
        "out != cf_out"
      ],
      "status": "SAT"
    },
    {
      "name": "anchor ordered reachable projections",
      "query": [
        "dag6"
      ],
      "status": "VERIFIED"
    },
    {
      "name": "target ordered reachable projections",
      "query": [
        "dag5"
      ],
      "status": "VERIFIED"
    }
  ],
  "open_after": {
    "slot0/route0": [
      "dag2"
    ]
  },
  "open_before": {
    "slot0/route0": [
      "dag2"
    ]
  },
  "operation": "arithmetic_progression",
  "operation_cues": [
    "项数减一再乘公差",
    "等差数列",
    "arithmetic progression"
  ],
  "proposal_sha256": "bbb3e16c4147645b4213c900f087e0fca3d6f92a34c4122b1fa558b538b10705",
  "reachable_terminals": [
    "dag5"
  ],
  "reason": "algebraic relation and ordered paths proved. proper matched decision open on every modeled route",
  "schema_version": "transfer.v3.1",
  "sha256": "fdf1fd2143f808d9db642b9b60d50f7ea3703436793158f3ead3bea05a802c5a",
  "status": "VERIFIED",
  "subgraph": {
    "anchor_mapping": {
      "out": "9 + (n - 1) * 4",
      "p0": "n",
      "p1": "1",
      "p2": "4",
      "p3": "9"
    },
    "anchor_occurrences": [
      [
        [
          "constraint",
          0
        ]
      ]
    ],
    "anchor_origins": [
      [
        "constraint",
        0
      ]
    ],
    "anchor_path": [
      "dag0",
      "dag1",
      "dag2",
      "dag3",
      "dag4",
      "dag5",
      "dag6"
    ],
    "anchor_relation": "out == (((p0 - p1) * p2) + p3)",
    "anchor_solution_sha256": "fde5c4e96f06c29cb38576b3952b3025ace37696bbcc3a1908b8851a40f858ed",
    "ordered_target_slots": [
      {
        "projection": "5 + (21 - 1) * 4",
        "role": "blank_1",
        "terminal": "dag5",
        "time_index": "",
        "unit": ""
      }
    ],
    "target_mapping": {
      "out": "5 + (21 - 1) * 4",
      "p0": "21",
      "p1": "1",
      "p2": "4",
      "p3": "5"
    },
    "target_occurrences": [
      [
        [
          "slot",
          0
        ]
      ]
    ],
    "target_origins": [
      [
        "slot",
        0
      ]
    ],
    "target_outputs": [
      "dag5"
    ],
    "target_relation": "out == (((p0 - p1) * p2) + p3)",
    "target_solution_sha256": "e7f5743cd4170e004bdd055b2bf0a32e0df6b95d8e5a7d28503d8db9456cdf14"
  },
  "target_path": [
    "dag0",
    "dag1",
    "dag2",
    "dag3",
    "dag4",
    "dag5"
  ],
  "target_sha256": "5e10f45ab75a255bbbec1355ee33179bbac9851bf09cb25c09012de6935fb0b9",
  "timeout_ms": 4000,
  "unfinished_target_operation": {
    "operation": "subtract",
    "output": "dag2",
    "step_id": "dag2"
  }
}
```

</details>

<details><summary>outcome_only / G0-022 · sum_rule</summary>

```json
{
  "anchor_sha256": "8b6ce540040ba2326e1135e9e088adc9dc7b52ae77ecd5993d62c51e6c8e21ec",
  "bridge_cues": [
    "汽车有$$4$$班"
  ],
  "changed_conditions": {},
  "closure_trace": {
    "slot0/route0": {
      "after": {
        "evidence": [],
        "inputs_sha256": "3ce311ede5ae5861ac4edc1716bb0b8978ac8918b51a484c79d2767f02c57c1f",
        "remaining": [
          "dag2",
          "dag4",
          "dag6"
        ],
        "status": "MEANINGFUL_WORK_PRESERVED"
      },
      "before": {
        "evidence": [],
        "inputs_sha256": "3ce311ede5ae5861ac4edc1716bb0b8978ac8918b51a484c79d2767f02c57c1f",
        "remaining": [
          "dag2",
          "dag4",
          "dag6"
        ],
        "status": "MEANINGFUL_WORK_PRESERVED"
      }
    }
  },
  "counterexample": null,
  "coverage_obligations": [
    {
      "aliases_sha256": "3bcf2afdb32ea342100e69fd054bb7052791450672fdfa8a269e36a5fa7d5b7a",
      "graph_and_facts_sha256": "0ce2267bd1200fa386284456b7bbc1257620034138791b701fbb0299ddf476a3",
      "route": "slot0/route0",
      "slot_index": 0,
      "step_ids": [
        "dag2",
        "dag4",
        "dag6",
        "dag7"
      ],
      "terminal": "dag7"
    }
  ],
  "decision_binding": {
    "anchor": [
      {
        "expression": "5",
        "kind": "public operand",
        "span": [
          49,
          50
        ]
      },
      {
        "expression": "4",
        "kind": "public operand",
        "span": [
          59,
          60
        ]
      }
    ],
    "distractor": "-",
    "operator": "+",
    "ports": [
      "p0",
      "p1"
    ],
    "step_id": "dag2",
    "target": [
      {
        "expression": "6",
        "kind": "public operand",
        "span": [
          9,
          10
        ]
      },
      {
        "expression": "4",
        "kind": "public operand",
        "span": [
          19,
          20
        ]
      }
    ]
  },
  "decision_reason": "proper matched decision open on every modeled route",
  "decision_status": "VERIFIED",
  "direction": "forward",
  "domain_witness": {
    "out": 0,
    "p0": 0,
    "p1": 0,
    "p2": 0
  },
  "licensed_witness_numerals": [],
  "matched_decision_ids_by_route": {
    "slot0/route0": [
      "dag2"
    ]
  },
  "obligations": [
    {
      "name": "extract sum_rule from executable graph",
      "query": [
        "(('slot', 0),)",
        "5 + 4 + 3",
        "out == ((p0 + p1) + p2)",
        "p0 <- 5",
        "p1 <- 4",
        "p2 <- 3"
      ],
      "status": "VERIFIED"
    },
    {
      "name": "extract sum_rule from executable graph",
      "query": [
        "(('slot', 0),)",
        "6 + 4 + 3 + 2",
        "out == ((p0 + p1) + p2)",
        "p0 <- 6 + 4",
        "p1 <- 3",
        "p2 <- 2"
      ],
      "status": "VERIFIED"
    },
    {
      "name": "extract sum_rule from executable graph",
      "query": [
        "(('slot', 0),)",
        "6 + 4 + 3",
        "out == ((p0 + p1) + p2)",
        "p0 <- 6",
        "p1 <- 4",
        "p2 <- 3"
      ],
      "status": "VERIFIED"
    },
    {
      "name": "actual graph entails instantiated substep",
      "query": [
        "not (5 + 4 + 3 == 5 + 4 + 3)"
      ],
      "status": "UNSAT"
    },
    {
      "name": "actual graph entails instantiated substep",
      "query": [
        "not (6 + 4 + 3 + 2 == 6 + 4 + 3 + 2)"
      ],
      "status": "UNSAT"
    },
    {
      "name": "actual graph entails instantiated substep",
      "query": [
        "not (6 + 4 + 3 == 6 + 4 + 3)"
      ],
      "status": "UNSAT"
    },
    {
      "name": "counterfactual domain",
      "query": [],
      "status": "SAT"
    },
    {
      "name": "source relation attainable",
      "query": [
        "out == ((p0 + p1) + p2)"
      ],
      "status": "SAT"
    },
    {
      "name": "forward counterexample D & S & ~T",
      "query": [
        "out == ((p0 + p1) + p2)",
        "not (out == ((p0 + p1) + p2))"
      ],
      "status": "UNSAT"
    },
    {
      "name": "source has one output per input",
      "query": [
        "out == ((p0 + p1) + p2)",
        "cf_output == p0 + p1 + p2",
        "out != cf_output"
      ],
      "status": "UNSAT"
    },
    {
      "name": "source changes output under input variation",
      "query": [
        "out == ((p0 + p1) + p2)",
        "cf_out == cf_p0 + cf_p1 + cf_p2",
        "out != cf_out"
      ],
      "status": "SAT"
    },
    {
      "name": "anchor ordered reachable projections",
      "query": [
        "dag5"
      ],
      "status": "VERIFIED"
    },
    {
      "name": "target ordered reachable projections",
      "query": [
        "dag7"
      ],
      "status": "VERIFIED"
    }
  ],
  "open_after": {
    "slot0/route0": [
      "dag2"
    ]
  },
  "open_before": {
    "slot0/route0": [
      "dag2"
    ]
  },
  "operation": "sum_rule",
  "operation_cues": [
    "分类相加",
    "互斥选择的数量相加",
    "sum of alternatives"
  ],
  "proposal_sha256": "116118bb9eea42299ccf39b68e57d33e913c1312a0a2c40a359e697e4bec5575",
  "reachable_terminals": [
    "dag7"
  ],
  "reason": "algebraic relation and ordered paths proved. proper matched decision open on every modeled route",
  "schema_version": "transfer.v3.1",
  "sha256": "d18421f0b877fd8b79e2dba0638b8a276ab5d519b7e8872dff5f22007bdadf48",
  "status": "VERIFIED",
  "subgraph": {
    "anchor_mapping": {
      "out": "5 + 4 + 3",
      "p0": "5",
      "p1": "4",
      "p2": "3"
    },
    "anchor_occurrences": [
      [
        [
          "slot",
          0
        ]
      ]
    ],
    "anchor_origins": [
      [
        "slot",
        0
      ]
    ],
    "anchor_path": [
      "dag0",
      "dag1",
      "dag2",
      "dag3",
      "dag4",
      "dag5"
    ],
    "anchor_relation": "out == ((p0 + p1) + p2)",
    "anchor_solution_sha256": "31ddd996e3d2d6dfa3805b7d9287fa1d37c4bea7680caac7b9247eb26b51be52",
    "ordered_target_slots": [
      {
        "projection": "6 + 4 + 3 + 2",
        "role": "blank_1",
        "terminal": "dag7",
        "time_index": "",
        "unit": ""
      }
    ],
    "target_mapping": {
      "occurrences": [
        {
          "out": "6 + 4 + 3 + 2",
          "p0": "6 + 4",
          "p1": "3",
          "p2": "2"
        },
        {
          "out": "6 + 4 + 3",
          "p0": "6",
          "p1": "4",
          "p2": "3"
        }
      ]
    },
    "target_occurrences": [
      [
        [
          "slot",
          0
        ]
      ],
      [
        [
          "slot",
          0
        ]
      ]
    ],
    "target_origins": [
      [
        "slot",
        0
      ]
    ],
    "target_outputs": [
      "dag7"
    ],
    "target_relation": "out == ((p0 + p1) + p2)",
    "target_solution_sha256": "9201ca09c10927840bb67ef6be488b82dc253be105e296f5195350e1eb9a65a9"
  },
  "target_path": [
    "dag0",
    "dag1",
    "dag2",
    "dag3",
    "dag4",
    "dag5",
    "dag6",
    "dag7"
  ],
  "target_sha256": "c5fb8e9f9492b7ee6ccf2978deaa3a5eb15cd1e9f8dfda8ac5e880465920584f",
  "timeout_ms": 4000,
  "unfinished_target_operation": {
    "operation": "add",
    "output": "dag2",
    "step_id": "dag2"
  }
}
```

</details>
