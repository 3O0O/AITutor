# Option 1 · Fastest credible test

**[未运行] Start with EduardoRL. Let later unaided transfer decide whether to continue.** Drop separate synthetic, extraction and interface screens. Retain the failed runs in the record. Stop after one queue entry if the live test misses.

## The bet

[实测统计] [TutorRL-7B](OPTION1_UNIFIED_CONSENSUS_BLUEPRINT.md) missed 2,997 transfer draws. Of those, 2,332 came from 167 problems that failed both cold and tutored majority tests. Only 57/167 had a learner turn after tutor move three. [Stage 0](OPTION1_STAGE0_PARITY_REPORT.md) verified that the post-test hides teacher messages but retains student messages. Correct transfer draws rose by 340 versus Cold while malformed draws fell by 451. Valid wrong answers **increased by 111**. These aggregates cannot identify which answers changed.

[假设/待验证] Get **one consequential inference into the learner’s own reasoning early**, then withdraw help on that step. Merely preventing false praise leaves stalled learners without a next step. Shorter answers can improve completion without improving reasoning.

## One decision per turn

[未运行] Keep the RL tutor frozen. At each turn generate native reply **A** and alternative **B** separately from the same public prefix with native limits and stops. Give B one extra instruction.

> Keep the part the learner justified. Ask them to check the first consequential assumption they still rely on. If stuck, show one analogous substep and leave the original step to them. If already justified, advance.

[未运行] Give Qwen2.5-7B-Instruct the full history alongside the task and verbatim learner turns with tutor turns hidden. Which reply is sound and best prepares the learner to justify the next step unaided? Check who introduced the step against the full transcript. An echo proves little. Compare two single-token choice logits in both presentation orders. Replace A only on agreement. Send the selected text unchanged and reassess next turn. No state parser, training, speculative rollout or reward-model optimization.

[假设/待验证] In [Eduardo 207](OPTION1_WAVE1_V2_POSTMORTEM.md), preserve the learner’s multiplication and ask whether swapping the two volunteers creates a new allocation. Withholding tutor text alone cannot detect double counting. Distinguish two bad candidates from a bad selection.

## One spending decision

[未运行] On the frozen **96 distinct Eduardo sources**, run three fresh paired policies with TutorRL-7B. **N** uses A. **G** uses the same A/B generator and two-order selector, full history and a length-matched recent-history view, asking for the best correct pedagogical reply. **F** uses the withdrawal view and criterion above. G can use all earlier evidence and choose either answer. Reuse identical proposals on identical prefixes. After divergence each arm continues its own dialogue. Match caps, draw seeds and layout. F−G tests the withdrawal view and criterion together.

[未运行] Complete **288 live dialogues and 4,608 masked transfer draws**. Let H be total hits per arm under native grading, retaining capped and malformed attempts.

[未运行] **Continue only if H(F) − max{H(N), H(G)} ≥ 31** (at least +2 pp over both means, 1,536 draws each). Below that, release the GPU. Compare arm totals without per-problem hindsight. If G beats N and F ties G, keep G and drop the withdrawal claim.

[未运行] This spending gate cannot establish significance. Bootstrap paired sources, recomputing the stronger rival. Report valid errors, malformed answers, cap hits and turns. If valid errors fail to fall, investigate completion effects. After release, blind-review 32 natural prefixes with earlier relevant work, sampling changed and preserved replies where available. Rerank the same candidates hiding older work in both views. If removing that history costs no decision quality, withhold the long-horizon claim. Check later independent attempts separately.

## Two queue entries at most · 0 CA

[未运行] **Before queueing**, freeze source and family manifests, policy text, masks, grade replay, counters, RNG streams and a resume point per completed source. Reuse the existing runners. No answer keys, variants, future turns, reward scores or evaluation labels enter teaching. Require grounded decisions on ≥80% of examples per panel and ≥80% of eligible turns in credited dialogues. Verify on blinded samples. Report deliberate preservation, intervention and fallback separately. Defaults receive no credit.

1. [未运行] **Live, one H100, ≤12 h including the gate.** Repeat the 38 greedy controls. Add sampling, teacher-mask, variant-isolation and order-swap checks. Abort on parity failure. Pin the Qwen student to Transformers 4.51.3 throughout, isolated from selector context and RNG. After a pass, finish same-task draws, fresh Cold and Eduardo-4b native versus F on those sources in place. Isolate Eduardo under 5.20.2. Total 480 dialogues and 18,432 draws including Cold. Report mean hits over 16, normalized gain, ≥9/16 transitions and regressions. Require positive transfer and normalized lift on both tutors, same-task loss ≤1 pp and ≤1 extra majority regression each.
2. [未运行] **Offline, one H100, ≤4 h.** Release on the frozen live gate if preauthorized, parallel to live completion. Run MathTutorBench before the long-window work. Use 64 regular + 32 hard families × both instructions, TutorRL N/G/F and matched rewrite. Lock batch shape. Require ≥3 pp equal-cell mean gain over the strongest rival on unclamped BF16 native wins, neither hard cell down and no mean LREC reversal. Blind-check false approvals. These scores measure reply quality.

[未运行] **Finish offline with LongTutor.** Use 96 reserved learners. Run all tasks at the paper’s 100-event window first and repeat the cheap T2 comparison at 199. Index visible records for T1 lookup and counts. For T2 compare the frozen threshold rule with one independent four-way Qwen choice. Show the latest related success, earlier comparable work and counterexamples. Ask whether the diagnosis survives discounting a success under different conditions. Override only on grounded two-order agreement. For T3 teach the relevant contrast without inventing learner methods or missing images. Keep the validated output wrapper only for delivery.

[实测统计] The [rule and type-switch alternative](OPTION1_STAGE0_PARITY_REPORT.md) scored 716/.5393 vs 688/.5990 (correct of 1,000 / macro-F1) at 100 and 740/.5704 vs 713/.6333 at 199. [Type switches](OPTION1_CONSENSUS_DEBATE_R1.md) recovered 31 transfer cases but lost 58 correct procedural calls at 199. [未运行] Compare against both and JSON-fixed strong on identical rows. Target higher accuracy and macro-F1 than the best per metric, no T1 exact-match loss and positive blind T3 balance on 24 pairs without new severe errors. Treat this as the hardest target. Confirm later at 100 and 199 separately against faithful RegulaTutor with official T1 semantic and authorized pre-submission T3 scoring. Keep the API reserve untouched.

[假设/待验证] **Timing.** Duplicating the controlled TutorRL arm in the [100% retry projection](../../option1/summary/projection.json), charging half its two-test cost for transfer and deferring Cold, gives ~2.78 h to the first decision and ~7.72 h live total. New selector speed and rollout lengths are unmeasured. Caps leave 4.74 of 20.74 H100-h uncommitted.

[未运行] Monitor each GPU at 1 Hz. Before minute 45 forecast every remaining transition and tail. After minute 60 require continuous >50% rolling 30-minute core and ≥24,576 MiB. Check VRAM between batches. Load the incoming tutor while the outgoing one still has scored work, after verifying peak headroom. Start LT at ≤4 sequences for 100 and ≤2 for 199 with ≥4 GiB measured headroom. If margins are unproved, checkpoint and release by minute 55 or before a later unsafe transition. No idle padding or automatic resubmission. Report incomplete panels as incomplete.

**[未运行] Scale only after replication, a demonstrated contribution from earlier evidence and gains on each benchmark’s own metrics.** Limit claims to the evaluated simulator and tasks.
