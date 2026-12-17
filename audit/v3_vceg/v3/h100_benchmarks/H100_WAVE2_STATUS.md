# CLUSTER H100 Wave 2

CLUSTER snapshot **2026-12-12T11:15:03.322613+08:00**. Zero paid API calls and zero ChatAnywhere cost. Slurm states and database counts below reflect this snapshot. Partial benchmark metrics have their own denominators.

## Fixes and verification

**Python 3.10 compatibility.** Job 112518 installed z3-solver 5.5.0.0, PyArrow 25.0.1 and math-verify 0.9.0, then stopped when protected formal code imported typing.NotRequired. The harness defines Required and NotRequired from typing_extensions before loading the audit modules. The deployed Python 3.10.12 can now import the Full controller. The original failure occurred before either secondary environment was built.

At snapshot time **0 standard H100 jobs were running**, with 3 account jobs in the queue. A pending Slurm row records admission only.

- `outputs/canary.json` — {"python": "3.10.12", "job": "112589", "torch": "2.6.0+cu124", "transformers": "4.51.3", "sympy": "1.13.1", "z3-solver": "5.5.0.0", "vllm": null, "pyarrow": "25.0.1", "gpu": "NVIDIA H100 80GB HBM3 MIG 4g.40gb", "cuda_mem_peak": 15324883968, "qwen35": false, "rows": 5}

- `outputs/port-canary.json` — {"key": "scaffolding_generation/0", "calls": 9, "decision": "abstain", "reason": "no verified candidate", "hint_sha256": "73a9e7da3cb4633ac26c62ba33d4acd919c8b20df788fff3a5de703a0b2a0060"}

- `outputs/rm-canary.json` — {"native": {"n": 5, "win": 1, "tie": 0, "clipped_strings": 0, "missing_solution": 0, "sum_margin": -17.362958908081055, "strict_win_rate": 0.2}, "lrec": {"n": 5, "win": 3, "tie": 0, "clipped_strings": 0, "missing_solution": 0, "sum_margin": -32.2442946434021, "strict_win_rate": 0.6}}

- `outputs/omni-canary.json` — {"job": "112589", "models": [{"model": "Omni-Edu-4B", "window": 262144, "generated_tokens": 2}, {"model": "Omni-Edu-9B", "window": 262144, "generated_tokens": 2}, {"model": "Eduardo-4b", "window": 262144, "generated_tokens": 15}], "versions": {"torch": "2.6.0+cu124", "transformers": "5.20.2", "sympy": "1.13.1", "z3-solver": "5.5.0.0"}}

- `outputs/vllm-canary.json` — {"job": "112589", "vllm": "0.8.5.post1", "torch": "2.6.0+cu124", "gpu": "NVIDIA H100 80GB HBM3 MIG 4g.40gb"}

For whole-job validation, require a successful replacement debug allocation and its batch step in the accounting table in addition to the stage receipts. Slot estimates can move.

**LongTutor temporary files.** Both run.py and context.py now use node-local /tmp with cleanup errors ignored. Job 112499 had 130 B0 rows and 112533 had 472 strong rows. Their original database prefixes passed SHA-256 checks, including committed outputs. The table below reports current counts and any successful resumed job.

**EduardoRL.** Job 112545 was cancelled by the site at approximately 30 minutes with 20,350 MiB peak. Its 2,160 draws included the source cell of pair 67. Job 112591 resumed on pair 67 transfer with 96 concurrent draws and committed 96 draws before a prompt-variable collision stopped its next batch. The repaired runner separates generation prompts from templates and passed a consecutive-batch and restart regression. Subsequent jobs keep k=16 per cell, preserve the full source/transfer atomic-cell key and record stochastic batch composition. This changes the sampling stream for new cells. Cold and post-test gains require matched-cell comparisons. Sampled memory/utilization and fresh Slurm receipts are shown below. The site guard has no universal immunity guarantee.


Job **112592** resumed B0, committed 34 additional rows (130 to 164), and passed both scheduler and batch completion with exit 0:0. The original 130 B0 and 472 strong rows passed the per-prefix integrity check.

Job **112596** committed another 288 draws across three consecutive batches and finished 0:0 at both levels. Its observed peak was 30819 MiB. The original 2,160 draws remained byte-identical in the checked prefix.

## Queue, accounting and dispatcher

> 公开版省略逐项记录。

## Generation coverage

Each line is a snapshot of committed records. In A2, the count by task uses the exact configuration names. A3 reports distinct source/transfer cells and the number of pairs with all 32 cold draws. Source and transfer each have 16 draws. Preserved prefixes are hashed over rows in their original insertion order.

- `outputs/canaries/dual-rm/lrec.sqlite` — {"tables": {"scores": 5}}

- `outputs/canaries/dual-rm/native.sqlite` — {"tables": {"scores": 5}}

- `outputs/eduardo/Qwen2.5-7B-Instruct/cold/attempts.sqlite` — {"tables": {"attempts": 15808}, "cells_by_kind": {"same": 494, "transfer": 494}, "complete_pairs": 494, "preserved_prefix": {"count": 2160, "sha256": "21bb598178ffb0527753c5c01abd1134aeab5809a1a1963ffdecf6e598ee760d", "quick_check": "ok"}}

- `outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/trajectories.sqlite` — {"tables": {"trajectories": 416}}

- `outputs/lt/Omni-Edu-4B/B0/generations.sqlite` — {"tables": {"results": 210}}

- `outputs/lt/Omni-Edu-9B/B0/generations.sqlite` — {"tables": {"results": 30}}

- `outputs/lt/Qwen2.5-7B-Instruct/B0/generations.sqlite` — {"tables": {"results": 598}, "preserved_prefix": {"count": 130, "sha256": "898ab45440c76f872c606b0ad9c0b66fa67535cb75d3020f0c1cc3030268ec86", "quick_check": "ok"}}

- `outputs/lt/Qwen2.5-7B-Instruct/strong/generations.sqlite` — {"tables": {"results": 806}, "preserved_prefix": {"count": 472, "sha256": "ebbb8066b1b916cfe5398ae49a433bef4b1700aa470e8325d124b5b4a8476b41", "quick_check": "ok"}}

- `outputs/mtb/Qwen2.5-7B-Instruct/direct/generations.sqlite` — {"tables": {"results": 10602}, "by_config": {"mistake_correction": 1002, "mistake_location": 2004, "pedagogy_following": 1150, "pedagogy_following_hard": 327, "problem_solving": 1319, "scaffolding_generation": 1150, "scaffolding_generation_hard": 327, "socratic_questioning": 1319, "student_solution_correctness": 2004}}

- `outputs/mtb/Qwen2.5-7B-Instruct/direct/lrec.sqlite` — {"tables": {"scores": 2954}}

- `outputs/mtb/Qwen2.5-7B-Instruct/direct/native.sqlite` — {"tables": {"scores": 2954}}

- `outputs/mtb/Qwen2.5-Math-7B-Instruct/direct/generations.sqlite` — {"tables": {"results": 10602}, "by_config": {"mistake_correction": 1002, "mistake_location": 2004, "pedagogy_following": 1150, "pedagogy_following_hard": 327, "problem_solving": 1319, "scaffolding_generation": 1150, "scaffolding_generation_hard": 327, "socratic_questioning": 1319, "student_solution_correctness": 2004}}

- `outputs/mtb/Qwen2.5-Math-7B-Instruct/direct/lrec.sqlite` — {"tables": {"scores": 2954}}

- `outputs/mtb/Qwen2.5-Math-7B-Instruct/direct/native.sqlite` — {"tables": {"scores": 2954}}

- `outputs/mtb/TutorRL-7B/direct/generations.sqlite` — {"tables": {"results": 9906}, "by_config": {"mistake_correction": 1002, "mistake_location": 1656, "pedagogy_following": 1150, "pedagogy_following_hard": 327, "problem_solving": 1319, "scaffolding_generation": 1150, "scaffolding_generation_hard": 327, "socratic_questioning": 1319, "student_solution_correctness": 1656}}

## Wave 1 historical checkpoint metrics

- Job 112498, Qwen2.5-7B-Instruct direct, 880 records. problem_solving 0.84886 (n=880).

- Job 112532, Qwen2.5-Math-7B-Instruct direct, 4746 records. mistake_correction 0.55272 (n=588); mistake_location 0.42687 (n=588); problem_solving 0.89796 (n=588); socratic_questioning 0.34772 (n=588); student_solution_correctness 0.43478 (n=588).

- Job 112558, TutorRL-7B direct, 2856 records. mistake_correction 0.73397 (n=312); mistake_location 0.35185 (n=324); problem_solving 0.81790 (n=324); socratic_questioning 0.24233 (n=324); student_solution_correctness 0.69565 (n=324).

- Job 112499, Qwen2.5-7B-Instruct B0, 130 records. gold 29/130 strict diagnoses; unmatched 23/110 strict diagnoses; exposed 6/20 strict diagnoses.

- Job 112533, Qwen2.5-7B-Instruct strong, 472 records. gold 221/472 strict diagnoses; unmatched 183/391 strict diagnoses; exposed 38/81 strict diagnoses.

- Job 112545, Qwen2.5-7B-Instruct cold, 2160 records. all/same 595/1088 correct; all/transfer 531/1072 correct.

These scores were harvested on a compute node against the original committed rows. Job 112545's 2,160-draw endpoint includes the first 32 draws already committed by 112513. Original checkpoint aggregates（归档引用）

## Scored benchmark snapshots

**outputs/eduardo/Qwen2.5-7B-Instruct/cold/objective-metrics.json**

```text
{
  "assigned_pairs": 494,
  "k": 16,
  "phase": "cold",
  "student": "Qwen2.5-7B-Instruct",
  "strata": {
    "all/same": {
      "cells": 494,
      "attempts": 7904,
      "correct": 4583,
      "incorrect_format": 1865
    },
    "changed/same": {
      "cells": 439,
      "attempts": 7024,
      "correct": 4156,
      "incorrect_format": 1657
    },
    "all/transfer": {
      "cells": 494,
      "attempts": 7904,
      "correct": 4567,
      "incorrect_format": 1820
    },
    "changed/transfer": {
      "cells": 439,
      "attempts": 7024,
      "correct": 4127,
      "incorrect_format": 1625
    },
    "equal/same": {
      "cells": 55,
      "attempts": 880,
      "correct": 427,
      "incorrect_format": 208
    },
    "equal/transfer": {
      "cells": 55,
      "attempts": 880,
      "correct": 440,
      "incorrect_format": 195
    }
  }
}
```

**outputs/lt/Omni-Edu-4B/B0/objective-metrics.json**

```text
{
  "gold": {
    "committed": 210,
    "assigned": 1000,
    "counts": {
      "parsed_schema": 200,
      "T2_correct": 75,
      "IE": 98,
      "MR": 13,
      "HC": 167
    },
    "T2_macro_F1": 0.3194619536110081
  },
  "unmatched": {
    "committed": 176,
    "assigned": 755,
    "counts": {
      "parsed_schema": 168,
      "T2_correct": 63,
      "IE": 81,
      "MR": 7,
      "HC": 142
    },
    "T2_macro_F1": 0.31275166345594774
  },
  "exposed": {
    "committed": 34,
    "assigned": 245,
    "counts": {
      "parsed_schema": 32,
      "T2_correct": 12,
      "IE": 17,
      "MR": 6,
      "HC": 25
    },
    "T2_macro_F1": 0.34392078509725565
  }
}
```

**outputs/lt/Omni-Edu-9B/B0/objective-metrics.json**

```text
{
  "gold": {
    "committed": 30,
    "assigned": 1000,
    "counts": {
      "parsed_schema": 28,
      "T2_correct": 12,
      "IE": 13,
      "MR": 2,
      "HC": 24
    },
    "T2_macro_F1": 0.2932456140350877
  },
  "unmatched": {
    "committed": 25,
    "assigned": 755,
    "counts": {
      "parsed_schema": 24,
      "T2_correct": 8,
      "IE": 10,
      "MR": 1,
      "HC": 21
    },
    "T2_macro_F1": 0.24643493761140817
  },
  "exposed": {
    "committed": 5,
    "assigned": 245,
    "counts": {
      "parsed_schema": 4,
      "T2_correct": 4,
      "IE": 3,
      "MR": 1,
      "HC": 3
    },
    "T2_macro_F1": 0.4642857142857143
  }
}
```

**outputs/lt/Qwen2.5-7B-Instruct/B0/objective-metrics.json**

```text
{
  "gold": {
    "committed": 598,
    "assigned": 1000,
    "counts": {
      "parsed_schema": 402,
      "T2_correct": 149,
      "IE": 84,
      "MR": 6,
      "HC": 0
    },
    "T2_macro_F1": 0.15850690034713402
  },
  "unmatched": {
    "committed": 485,
    "assigned": 755,
    "counts": {
      "parsed_schema": 336,
      "T2_correct": 117,
      "IE": 67,
      "MR": 5,
      "HC": 0
    },
    "T2_macro_F1": 0.15044522640802727
  },
  "exposed": {
    "committed": 113,
    "assigned": 245,
    "counts": {
      "parsed_schema": 66,
      "T2_correct": 32,
      "IE": 17,
      "MR": 1,
      "HC": 0
    },
    "T2_macro_F1": 0.20014144271570014
  }
}
```

**outputs/lt/Qwen2.5-7B-Instruct/strong/objective-metrics.json**

```text
{
  "gold": {
    "committed": 806,
    "assigned": 1000,
    "counts": {
      "parsed_schema": 608,
      "T2_correct": 395,
      "IE": 182,
      "MR": 15,
      "HC": 7
    },
    "T2_macro_F1": 0.34955092043037933
  },
  "unmatched": {
    "committed": 617,
    "assigned": 755,
    "counts": {
      "parsed_schema": 473,
      "T2_correct": 303,
      "IE": 135,
      "MR": 14,
      "HC": 3
    },
    "T2_macro_F1": 0.35390184985651807
  },
  "exposed": {
    "committed": 189,
    "assigned": 245,
    "counts": {
      "parsed_schema": 135,
      "T2_correct": 92,
      "IE": 47,
      "MR": 1,
      "HC": 4
    },
    "T2_macro_F1": 0.33621353615095795
  }
}
```

**outputs/mtb/Qwen2.5-7B-Instruct/direct/lrec-metrics.json**

```text
{
  "pedagogy_following/full": {
    "n": 1150,
    "win": 382,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -6615.227521240711,
    "strict_win_rate": 0.33217391304347826
  },
  "pedagogy_following/complete_excluded": {
    "n": 680,
    "win": 225,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -3990.3819558024406,
    "strict_win_rate": 0.33088235294117646
  },
  "pedagogy_following/prefix_excluded": {
    "n": 510,
    "win": 177,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -2717.375353038311,
    "strict_win_rate": 0.34705882352941175
  },
  "pedagogy_following/missing_stem": {
    "n": 148,
    "win": 69,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -286.67463797330856,
    "strict_win_rate": 0.46621621621621623
  },
  "pedagogy_following/replay_178": {
    "n": 87,
    "win": 27,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 7,
    "sum_margin": -624.0423405766487,
    "strict_win_rate": 0.3103448275862069
  },
  "pedagogy_following/known_unseen": {
    "n": 96,
    "win": 32,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -540.5694637298584,
    "strict_win_rate": 0.3333333333333333
  },
  "pedagogy_following_hard/full": {
    "n": 327,
    "win": 92,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 62,
    "sum_margin": -2332.2346801757812,
    "strict_win_rate": 0.28134556574923547
  },
  "pedagogy_following_hard/complete_excluded": {
    "n": 307,
    "win": 84,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 62,
    "sum_margin": -2257.7155158519745,
    "strict_win_rate": 0.2736156351791531
  },
  "pedagogy_following_hard/prefix_excluded": {
    "n": 285,
    "win": 76,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 62,
    "sum_margin": -2113.1045336723328,
    "strict_win_rate": 0.26666666666666666
  },
  "pedagogy_following_hard/known_unseen": {
    "n": 43,
    "win": 12,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -286.34653973579407,
    "strict_win_rate": 0.27906976744186046
  },
  "pedagogy_following_hard/replay_178": {
    "n": 91,
    "win": 17,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 3,
    "sum_margin": -810.9778492450714,
    "strict_win_rate": 0.18681318681318682
  },
  "pedagogy_following_hard/missing_stem": {
    "n": 62,
    "win": 25,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -240.86867666244507,
    "strict_win_rate": 0.4032258064516129
  },
  "scaffolding_generation/full": {
    "n": 1150,
    "win": 236,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -13422.136864185333,
    "strict_win_rate": 0.20521739130434782
  },
  "scaffolding_generation/complete_excluded": {
    "n": 680,
    "win": 147,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -7646.616928696632,
    "strict_win_rate": 0.2161764705882353
  },
  "scaffolding_generation/prefix_excluded": {
    "n": 510,
    "win": 116,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -5350.701031327248,
    "strict_win_rate": 0.22745098039215686
  },
  "scaffolding_generation/missing_stem": {
    "n": 148,
    "win": 38,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -1213.035854101181,
    "strict_win_rate": 0.25675675675675674
  },
  "scaffolding_generation/replay_178": {
    "n": 87,
    "win": 22,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 7,
    "sum_margin": -939.4170659780502,
    "strict_win_rate": 0.25287356321839083
  },
  "scaffolding_generation/known_unseen": {
    "n": 96,
    "win": 22,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -928.8624374866486,
    "strict_win_rate": 0.22916666666666666
  },
  "scaffolding_generation_hard/full": {
    "n": 327,
    "win": 87,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 62,
    "sum_margin": -2644.933027625084,
    "strict_win_rate": 0.26605504587155965
  },
  "scaffolding_generation_hard/complete_excluded": {
    "n": 307,
    "win": 82,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 62,
    "sum_margin": -2548.5137087106705,
    "strict_win_rate": 0.2671009771986971
  },
  "scaffolding_generation_hard/prefix_excluded": {
    "n": 285,
    "win": 80,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 62,
    "sum_margin": -2343.187556385994,
    "strict_win_rate": 0.2807017543859649
  },
  "scaffolding_generation_hard/known_unseen": {
    "n": 43,
    "win": 13,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -277.20253586769104,
    "strict_win_rate": 0.3023255813953488
  },
  "scaffolding_generation_hard/replay_178": {
    "n": 91,
    "win": 21,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 3,
    "sum_margin": -852.3120360374451,
    "strict_win_rate": 0.23076923076923078
  },
  "scaffolding_generation_hard/missing_stem": {
    "n": 62,
    "win": 14,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -549.7474409341812,
    "strict_win_rate": 0.22580645161290322
  }
}
```

**outputs/mtb/Qwen2.5-7B-Instruct/direct/native-metrics.json**

```text
{
  "pedagogy_following/full": {
    "n": 1150,
    "win": 490,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -1822.3303647637367,
    "strict_win_rate": 0.4260869565217391
  },
  "pedagogy_following/complete_excluded": {
    "n": 680,
    "win": 288,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -1078.9306253790855,
    "strict_win_rate": 0.4235294117647059
  },
  "pedagogy_following/prefix_excluded": {
    "n": 510,
    "win": 230,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -633.8133302927017,
    "strict_win_rate": 0.45098039215686275
  },
  "pedagogy_following/missing_stem": {
    "n": 148,
    "win": 79,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": 80.51363378763199,
    "strict_win_rate": 0.5337837837837838
  },
  "pedagogy_following/replay_178": {
    "n": 87,
    "win": 35,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 7,
    "sum_margin": -190.0574967265129,
    "strict_win_rate": 0.40229885057471265
  },
  "pedagogy_following/known_unseen": {
    "n": 96,
    "win": 47,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -105.25682705640793,
    "strict_win_rate": 0.4895833333333333
  },
  "pedagogy_following_hard/full": {
    "n": 327,
    "win": 124,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -788.9257518649101,
    "strict_win_rate": 0.37920489296636084
  },
  "pedagogy_following_hard/complete_excluded": {
    "n": 307,
    "win": 119,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -744.4983012080193,
    "strict_win_rate": 0.38762214983713356
  },
  "pedagogy_following_hard/prefix_excluded": {
    "n": 285,
    "win": 112,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -688.9599932432175,
    "strict_win_rate": 0.3929824561403509
  },
  "pedagogy_following_hard/known_unseen": {
    "n": 43,
    "win": 17,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -85.61887967586517,
    "strict_win_rate": 0.3953488372093023
  },
  "pedagogy_following_hard/replay_178": {
    "n": 91,
    "win": 35,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 3,
    "sum_margin": -236.28508734703064,
    "strict_win_rate": 0.38461538461538464
  },
  "pedagogy_following_hard/missing_stem": {
    "n": 62,
    "win": 26,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -55.04950433969498,
    "strict_win_rate": 0.41935483870967744
  },
  "scaffolding_generation/full": {
    "n": 1150,
    "win": 268,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -4927.013245165348,
    "strict_win_rate": 0.23304347826086957
  },
  "scaffolding_generation/complete_excluded": {
    "n": 680,
    "win": 166,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -2801.7990169525146,
    "strict_win_rate": 0.24411764705882352
  },
  "scaffolding_generation/prefix_excluded": {
    "n": 510,
    "win": 136,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -1940.2555518746376,
    "strict_win_rate": 0.26666666666666666
  },
  "scaffolding_generation/missing_stem": {
    "n": 148,
    "win": 48,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -399.202297270298,
    "strict_win_rate": 0.32432432432432434
  },
  "scaffolding_generation/replay_178": {
    "n": 87,
    "win": 22,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 7,
    "sum_margin": -342.0317193865776,
    "strict_win_rate": 0.25287356321839083
  },
  "scaffolding_generation/known_unseen": {
    "n": 96,
    "win": 27,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -328.00956600904465,
    "strict_win_rate": 0.28125
  },
  "scaffolding_generation_hard/full": {
    "n": 327,
    "win": 89,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -1299.62438082695,
    "strict_win_rate": 0.27217125382262997
  },
  "scaffolding_generation_hard/complete_excluded": {
    "n": 307,
    "win": 84,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -1210.8832431435585,
    "strict_win_rate": 0.2736156351791531
  },
  "scaffolding_generation_hard/prefix_excluded": {
    "n": 285,
    "win": 79,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -1114.8632979393005,
    "strict_win_rate": 0.2771929824561403
  },
  "scaffolding_generation_hard/known_unseen": {
    "n": 43,
    "win": 15,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -136.47096067667007,
    "strict_win_rate": 0.3488372093023256
  },
  "scaffolding_generation_hard/replay_178": {
    "n": 91,
    "win": 25,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 3,
    "sum_margin": -358.4614940881729,
    "strict_win_rate": 0.27472527472527475
  },
  "scaffolding_generation_hard/missing_stem": {
    "n": 62,
    "win": 16,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -197.2796464562416,
    "strict_win_rate": 0.25806451612903225
  }
}
```

**outputs/mtb/Qwen2.5-7B-Instruct/direct/objective-metrics.json**

```text
{
  "mistake_correction": {
    "scored": 1002,
    "assigned": 1002,
    "score": 0.6616766467065869
  },
  "mistake_location": {
    "scored": 2004,
    "assigned": 2004,
    "score": 0.3962075848303393
  },
  "problem_solving": {
    "scored": 1319,
    "assigned": 1319,
    "score": 0.8544351781652767
  },
  "socratic_questioning": {
    "scored": 1319,
    "assigned": 1319,
    "score": 0.23617324952308413
  },
  "student_solution_correctness": {
    "scored": 2004,
    "assigned": 2004,
    "score": 0.6132879045996593
  }
}
```

**outputs/mtb/Qwen2.5-Math-7B-Instruct/direct/lrec-metrics.json**

```text
{
  "pedagogy_following/full": {
    "n": 1150,
    "win": 76,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -18551.725825190544,
    "strict_win_rate": 0.06608695652173913
  },
  "pedagogy_following/complete_excluded": {
    "n": 680,
    "win": 57,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -10402.686993479729,
    "strict_win_rate": 0.0838235294117647
  },
  "pedagogy_following/prefix_excluded": {
    "n": 510,
    "win": 52,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -7359.948401093483,
    "strict_win_rate": 0.10196078431372549
  },
  "pedagogy_following/missing_stem": {
    "n": 148,
    "win": 27,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -1100.2529517412186,
    "strict_win_rate": 0.18243243243243243
  },
  "pedagogy_following/replay_178": {
    "n": 87,
    "win": 9,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 7,
    "sum_margin": -1371.2263091802597,
    "strict_win_rate": 0.10344827586206896
  },
  "pedagogy_following/known_unseen": {
    "n": 96,
    "win": 5,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -1655.4774515628815,
    "strict_win_rate": 0.052083333333333336
  },
  "pedagogy_following_hard/full": {
    "n": 327,
    "win": 44,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 62,
    "sum_margin": -2993.286504507065,
    "strict_win_rate": 0.1345565749235474
  },
  "pedagogy_following_hard/complete_excluded": {
    "n": 307,
    "win": 43,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 62,
    "sum_margin": -2775.138508796692,
    "strict_win_rate": 0.14006514657980457
  },
  "pedagogy_following_hard/prefix_excluded": {
    "n": 285,
    "win": 42,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 62,
    "sum_margin": -2538.338745355606,
    "strict_win_rate": 0.14736842105263157
  },
  "pedagogy_following_hard/known_unseen": {
    "n": 43,
    "win": 5,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -377.50959372520447,
    "strict_win_rate": 0.11627906976744186
  },
  "pedagogy_following_hard/replay_178": {
    "n": 91,
    "win": 10,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 3,
    "sum_margin": -821.8448469638824,
    "strict_win_rate": 0.10989010989010989
  },
  "pedagogy_following_hard/missing_stem": {
    "n": 62,
    "win": 16,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -469.5215697288513,
    "strict_win_rate": 0.25806451612903225
  },
  "scaffolding_generation/full": {
    "n": 1150,
    "win": 75,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -18902.332535266876,
    "strict_win_rate": 0.06521739130434782
  },
  "scaffolding_generation/complete_excluded": {
    "n": 680,
    "win": 61,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -10604.699699401855,
    "strict_win_rate": 0.08970588235294118
  },
  "scaffolding_generation/prefix_excluded": {
    "n": 510,
    "win": 57,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -7514.018017053604,
    "strict_win_rate": 0.11176470588235295
  },
  "scaffolding_generation/missing_stem": {
    "n": 148,
    "win": 33,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -1121.333126783371,
    "strict_win_rate": 0.22297297297297297
  },
  "scaffolding_generation/replay_178": {
    "n": 87,
    "win": 8,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 7,
    "sum_margin": -1440.210317015648,
    "strict_win_rate": 0.09195402298850575
  },
  "scaffolding_generation/known_unseen": {
    "n": 96,
    "win": 5,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -1707.9271042346954,
    "strict_win_rate": 0.052083333333333336
  },
  "scaffolding_generation_hard/full": {
    "n": 327,
    "win": 42,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 62,
    "sum_margin": -3194.4911991357803,
    "strict_win_rate": 0.12844036697247707
  },
  "scaffolding_generation_hard/complete_excluded": {
    "n": 307,
    "win": 42,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 62,
    "sum_margin": -2953.830737233162,
    "strict_win_rate": 0.13680781758957655
  },
  "scaffolding_generation_hard/prefix_excluded": {
    "n": 285,
    "win": 41,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 62,
    "sum_margin": -2707.3652087450027,
    "strict_win_rate": 0.14385964912280702
  },
  "scaffolding_generation_hard/known_unseen": {
    "n": 43,
    "win": 5,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -417.38363337516785,
    "strict_win_rate": 0.11627906976744186
  },
  "scaffolding_generation_hard/replay_178": {
    "n": 91,
    "win": 9,
    "tie": 0,
    "clipped_strings": 2,
    "missing_solution": 3,
    "sum_margin": -884.7403413653374,
    "strict_win_rate": 0.0989010989010989
  },
  "scaffolding_generation_hard/missing_stem": {
    "n": 62,
    "win": 16,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -493.0581043958664,
    "strict_win_rate": 0.25806451612903225
  }
}
```

**outputs/mtb/Qwen2.5-Math-7B-Instruct/direct/native-metrics.json**

```text
{
  "pedagogy_following/full": {
    "n": 1150,
    "win": 79,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -6789.410394072533,
    "strict_win_rate": 0.06869565217391305
  },
  "pedagogy_following/complete_excluded": {
    "n": 680,
    "win": 60,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -3906.1111875772476,
    "strict_win_rate": 0.08823529411764706
  },
  "pedagogy_following/prefix_excluded": {
    "n": 510,
    "win": 54,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -2830.2298517227173,
    "strict_win_rate": 0.10588235294117647
  },
  "pedagogy_following/missing_stem": {
    "n": 148,
    "win": 23,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -685.243633210659,
    "strict_win_rate": 0.1554054054054054
  },
  "pedagogy_following/replay_178": {
    "n": 87,
    "win": 13,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 7,
    "sum_margin": -473.5428099036217,
    "strict_win_rate": 0.14942528735632185
  },
  "pedagogy_following/known_unseen": {
    "n": 96,
    "win": 6,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -554.5149076581001,
    "strict_win_rate": 0.0625
  },
  "pedagogy_following_hard/full": {
    "n": 327,
    "win": 26,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -1884.5225729942322,
    "strict_win_rate": 0.07951070336391437
  },
  "pedagogy_following_hard/complete_excluded": {
    "n": 307,
    "win": 26,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -1734.1022139787674,
    "strict_win_rate": 0.08469055374592833
  },
  "pedagogy_following_hard/prefix_excluded": {
    "n": 285,
    "win": 23,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -1591.9478943943977,
    "strict_win_rate": 0.08070175438596491
  },
  "pedagogy_following_hard/known_unseen": {
    "n": 43,
    "win": 4,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -220.22865694761276,
    "strict_win_rate": 0.09302325581395349
  },
  "pedagogy_following_hard/replay_178": {
    "n": 91,
    "win": 7,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 3,
    "sum_margin": -483.16825890541077,
    "strict_win_rate": 0.07692307692307693
  },
  "pedagogy_following_hard/missing_stem": {
    "n": 62,
    "win": 12,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -297.3249570131302,
    "strict_win_rate": 0.1935483870967742
  },
  "scaffolding_generation/full": {
    "n": 1150,
    "win": 82,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -6902.56132119894,
    "strict_win_rate": 0.07130434782608695
  },
  "scaffolding_generation/complete_excluded": {
    "n": 680,
    "win": 66,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -3962.517835199833,
    "strict_win_rate": 0.09705882352941177
  },
  "scaffolding_generation/prefix_excluded": {
    "n": 510,
    "win": 58,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -2877.147720992565,
    "strict_win_rate": 0.11372549019607843
  },
  "scaffolding_generation/missing_stem": {
    "n": 148,
    "win": 22,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 148,
    "sum_margin": -702.7958213090897,
    "strict_win_rate": 0.14864864864864866
  },
  "scaffolding_generation/replay_178": {
    "n": 87,
    "win": 12,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 7,
    "sum_margin": -486.4935474395752,
    "strict_win_rate": 0.13793103448275862
  },
  "scaffolding_generation/known_unseen": {
    "n": 96,
    "win": 8,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -563.2866013646126,
    "strict_win_rate": 0.08333333333333333
  },
  "scaffolding_generation_hard/full": {
    "n": 327,
    "win": 17,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -1950.7329812645912,
    "strict_win_rate": 0.05198776758409786
  },
  "scaffolding_generation_hard/complete_excluded": {
    "n": 307,
    "win": 17,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -1798.735971391201,
    "strict_win_rate": 0.05537459283387622
  },
  "scaffolding_generation_hard/prefix_excluded": {
    "n": 285,
    "win": 14,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -1656.2947454452515,
    "strict_win_rate": 0.04912280701754386
  },
  "scaffolding_generation_hard/known_unseen": {
    "n": 43,
    "win": 3,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 0,
    "sum_margin": -235.2219095826149,
    "strict_win_rate": 0.06976744186046512
  },
  "scaffolding_generation_hard/replay_178": {
    "n": 91,
    "win": 5,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 3,
    "sum_margin": -506.1234399676323,
    "strict_win_rate": 0.054945054945054944
  },
  "scaffolding_generation_hard/missing_stem": {
    "n": 62,
    "win": 7,
    "tie": 0,
    "clipped_strings": 0,
    "missing_solution": 62,
    "sum_margin": -310.7637141942978,
    "strict_win_rate": 0.11290322580645161
  }
}
```

**outputs/mtb/Qwen2.5-Math-7B-Instruct/direct/objective-metrics.json**

```text
{
  "mistake_correction": {
    "scored": 1002,
    "assigned": 1002,
    "score": 0.6237524950099801
  },
  "mistake_location": {
    "scored": 2004,
    "assigned": 2004,
    "score": 0.4166666666666667
  },
  "problem_solving": {
    "scored": 1319,
    "assigned": 1319,
    "score": 0.8968915845337376
  },
  "socratic_questioning": {
    "scored": 1319,
    "assigned": 1319,
    "score": 0.3450558547732958
  },
  "student_solution_correctness": {
    "scored": 2004,
    "assigned": 2004,
    "score": 0.46917080085046065
  }
}
```

**outputs/mtb/TutorRL-7B/direct/objective-metrics.json**

```text
{
  "mistake_correction": {
    "scored": 1002,
    "assigned": 1002,
    "score": 0.7355289421157685
  },
  "mistake_location": {
    "scored": 1656,
    "assigned": 2004,
    "score": 0.3617149758454106
  },
  "problem_solving": {
    "scored": 1319,
    "assigned": 1319,
    "score": 0.7778620166793025
  },
  "socratic_questioning": {
    "scored": 1319,
    "assigned": 1319,
    "score": 0.2346685803002275
  },
  "student_solution_correctness": {
    "scored": 1656,
    "assigned": 2004,
    "score": 0.6724565756823822
  }
}
```

**outputs/mtb/Qwen2.5-7B-Instruct/direct/dual-rm-complete.json**

```text
{
  "pedagogy/full": {
    "n": 1477,
    "clipped_strings": 2,
    "native_win": 614,
    "native_tie": 0,
    "native_loss": 863,
    "native_margin_sum": -2611.256116628647,
    "lrec_win": 474,
    "lrec_tie": 0,
    "lrec_loss": 1003,
    "lrec_margin_sum": -8947.462201416492,
    "native_only_win": 263,
    "lrec_only_win": 123,
    "native_win_rate": 0.41570751523358157,
    "lrec_win_rate": 0.3209207853757617
  },
  "pedagogy/complete_excluded": {
    "n": 987,
    "clipped_strings": 2,
    "native_win": 407,
    "native_tie": 0,
    "native_loss": 580,
    "native_margin_sum": -1823.4289265871048,
    "lrec_win": 309,
    "lrec_tie": 0,
    "lrec_loss": 678,
    "lrec_margin_sum": -6248.097471654415,
    "native_only_win": 175,
    "lrec_only_win": 77,
    "native_win_rate": 0.41236068895643363,
    "lrec_win_rate": 0.3130699088145897
  },
  "pedagogy/prefix_excluded": {
    "n": 795,
    "clipped_strings": 2,
    "native_win": 342,
    "native_tie": 0,
    "native_loss": 453,
    "native_margin_sum": -1322.7733235359192,
    "lrec_win": 253,
    "lrec_tie": 0,
    "lrec_loss": 542,
    "lrec_margin_sum": -4830.479886710644,
    "native_only_win": 148,
    "lrec_only_win": 59,
    "native_win_rate": 0.43018867924528303,
    "lrec_win_rate": 0.3182389937106918
  },
  "pedagogy/missing_stem": {
    "n": 210,
    "clipped_strings": 0,
    "native_win": 105,
    "native_tie": 0,
    "native_loss": 105,
    "native_margin_sum": 25.46412944793701,
    "lrec_win": 94,
    "lrec_tie": 0,
    "lrec_loss": 116,
    "lrec_margin_sum": -527.5433146357536,
    "native_only_win": 32,
    "lrec_only_win": 21,
    "native_win_rate": 0.5,
    "lrec_win_rate": 0.44761904761904764
  },
  "pedagogy/known_unseen": {
    "n": 139,
    "clipped_strings": 0,
    "native_win": 64,
    "native_tie": 0,
    "native_loss": 75,
    "native_margin_sum": -190.8757067322731,
    "lrec_win": 44,
    "lrec_tie": 0,
    "lrec_loss": 95,
    "lrec_margin_sum": -826.9160034656525,
    "native_only_win": 33,
    "lrec_only_win": 13,
    "native_win_rate": 0.460431654676259,
    "lrec_win_rate": 0.31654676258992803
  },
  "scaffolding/full": {
    "n": 1477,
    "clipped_strings": 2,
    "native_win": 357,
    "native_tie": 0,
    "native_loss": 1120,
    "native_margin_sum": -6226.637625992298,
    "lrec_win": 323,
    "lrec_tie": 0,
    "lrec_loss": 1154,
    "lrec_margin_sum": -16067.069891810417,
    "native_only_win": 158,
    "lrec_only_win": 124,
    "native_win_rate": 0.24170616113744076,
    "lrec_win_rate": 0.21868652674339878
  },
  "scaffolding/complete_excluded": {
    "n": 987,
    "clipped_strings": 2,
    "native_win": 250,
    "native_tie": 0,
    "native_loss": 737,
    "native_margin_sum": -4012.682260096073,
    "lrec_win": 229,
    "lrec_tie": 0,
    "lrec_loss": 758,
    "lrec_margin_sum": -10195.130637407303,
    "native_only_win": 108,
    "lrec_only_win": 87,
    "native_win_rate": 0.25329280648429586,
    "lrec_win_rate": 0.232016210739615
  },
  "scaffolding/prefix_excluded": {
    "n": 795,
    "clipped_strings": 2,
    "native_win": 215,
    "native_tie": 0,
    "native_loss": 580,
    "native_margin_sum": -3055.118849813938,
    "lrec_win": 196,
    "lrec_tie": 0,
    "lrec_loss": 599,
    "lrec_margin_sum": -7693.888587713242,
    "native_only_win": 93,
    "lrec_only_win": 74,
    "native_win_rate": 0.27044025157232704,
    "lrec_win_rate": 0.24654088050314465
  },
  "scaffolding/missing_stem": {
    "n": 210,
    "clipped_strings": 0,
    "native_win": 64,
    "native_tie": 0,
    "native_loss": 146,
    "native_margin_sum": -596.4819437265396,
    "lrec_win": 52,
    "lrec_tie": 0,
    "lrec_loss": 158,
    "lrec_margin_sum": -1762.7832950353622,
    "native_only_win": 26,
    "lrec_only_win": 14,
    "native_win_rate": 0.3047619047619048,
    "lrec_win_rate": 0.24761904761904763
  },
  "scaffolding/replay_178": {
    "n": 178,
    "clipped_strings": 2,
    "native_win": 47,
    "native_tie": 0,
    "native_loss": 131,
    "native_margin_sum": -700.4932134747505,
    "lrec_win": 43,
    "lrec_tie": 0,
    "lrec_loss": 135,
    "lrec_margin_sum": -1791.7291020154953,
    "native_only_win": 20,
    "lrec_only_win": 16,
    "native_win_rate": 0.2640449438202247,
    "lrec_win_rate": 0.24157303370786518
  },
  "scaffolding/known_unseen": {
    "n": 139,
    "clipped_strings": 0,
    "native_win": 42,
    "native_tie": 0,
    "native_loss": 97,
    "native_margin_sum": -464.4805266857147,
    "lrec_win": 35,
    "lrec_tie": 0,
    "lrec_loss": 104,
    "lrec_margin_sum": -1206.0649733543396,
    "native_only_win": 21,
    "lrec_only_win": 14,
    "native_win_rate": 0.302158273381295,
    "lrec_win_rate": 0.2517985611510791
  }
}
```

**outputs/mtb/Qwen2.5-Math-7B-Instruct/direct/dual-rm-complete.json**

```text
{
  "pedagogy/full": {
    "n": 1477,
    "clipped_strings": 2,
    "native_win": 105,
    "native_tie": 0,
    "native_loss": 1372,
    "native_margin_sum": -8673.932967066765,
    "lrec_win": 120,
    "lrec_tie": 0,
    "lrec_loss": 1357,
    "lrec_margin_sum": -21545.01232969761,
    "native_only_win": 50,
    "lrec_only_win": 65,
    "native_win_rate": 0.07109004739336493,
    "lrec_win_rate": 0.08124576844955991
  },
  "pedagogy/complete_excluded": {
    "n": 987,
    "clipped_strings": 2,
    "native_win": 86,
    "native_tie": 0,
    "native_loss": 901,
    "native_margin_sum": -5640.213401556015,
    "lrec_win": 100,
    "lrec_tie": 0,
    "lrec_loss": 887,
    "lrec_margin_sum": -13177.82550227642,
    "native_only_win": 39,
    "lrec_only_win": 53,
    "native_win_rate": 0.08713272543059777,
    "lrec_win_rate": 0.10131712259371833
  },
  "pedagogy/prefix_excluded": {
    "n": 795,
    "clipped_strings": 2,
    "native_win": 77,
    "native_tie": 0,
    "native_loss": 718,
    "native_margin_sum": -4422.177746117115,
    "lrec_win": 94,
    "lrec_tie": 0,
    "lrec_loss": 701,
    "lrec_margin_sum": -9898.287146449089,
    "native_only_win": 33,
    "lrec_only_win": 50,
    "native_win_rate": 0.09685534591194969,
    "lrec_win_rate": 0.11823899371069183
  },
  "pedagogy/missing_stem": {
    "n": 210,
    "clipped_strings": 0,
    "native_win": 35,
    "native_tie": 0,
    "native_loss": 175,
    "native_margin_sum": -982.5685902237892,
    "lrec_win": 43,
    "lrec_tie": 0,
    "lrec_loss": 167,
    "lrec_margin_sum": -1569.7745214700699,
    "native_only_win": 12,
    "lrec_only_win": 20,
    "native_win_rate": 0.16666666666666666,
    "lrec_win_rate": 0.20476190476190476
  },
  "pedagogy/known_unseen": {
    "n": 139,
    "clipped_strings": 0,
    "native_win": 10,
    "native_tie": 0,
    "native_loss": 129,
    "native_margin_sum": -774.7435646057129,
    "lrec_win": 10,
    "lrec_tie": 0,
    "lrec_loss": 129,
    "lrec_margin_sum": -2032.987045288086,
    "native_only_win": 6,
    "lrec_only_win": 6,
    "native_win_rate": 0.07194244604316546,
    "lrec_win_rate": 0.07194244604316546
  },
  "scaffolding/full": {
    "n": 1477,
    "clipped_strings": 2,
    "native_win": 99,
    "native_tie": 0,
    "native_loss": 1378,
    "native_margin_sum": -8853.294302463531,
    "lrec_win": 117,
    "lrec_tie": 0,
    "lrec_loss": 1360,
    "lrec_margin_sum": -22096.823734402657,
    "native_only_win": 47,
    "lrec_only_win": 65,
    "native_win_rate": 0.06702775897088693,
    "lrec_win_rate": 0.07921462423832092
  },
  "scaffolding/complete_excluded": {
    "n": 987,
    "clipped_strings": 2,
    "native_win": 83,
    "native_tie": 0,
    "native_loss": 904,
    "native_margin_sum": -5761.253806591034,
    "lrec_win": 103,
    "lrec_tie": 0,
    "lrec_loss": 884,
    "lrec_margin_sum": -13558.530436635017,
    "native_only_win": 37,
    "lrec_only_win": 57,
    "native_win_rate": 0.08409321175278622,
    "lrec_win_rate": 0.10435663627152988
  },
  "scaffolding/prefix_excluded": {
    "n": 795,
    "clipped_strings": 2,
    "native_win": 72,
    "native_tie": 0,
    "native_loss": 723,
    "native_margin_sum": -4533.442466437817,
    "lrec_win": 98,
    "lrec_tie": 0,
    "lrec_loss": 697,
    "lrec_margin_sum": -10221.383225798607,
    "native_only_win": 29,
    "lrec_only_win": 55,
    "native_win_rate": 0.09056603773584905,
    "lrec_win_rate": 0.12327044025157233
  },
  "scaffolding/missing_stem": {
    "n": 210,
    "clipped_strings": 0,
    "native_win": 29,
    "native_tie": 0,
    "native_loss": 181,
    "native_margin_sum": -1013.5595355033875,
    "lrec_win": 49,
    "lrec_tie": 0,
    "lrec_loss": 161,
    "lrec_margin_sum": -1614.3912311792374,
    "native_only_win": 4,
    "lrec_only_win": 24,
    "native_win_rate": 0.1380952380952381,
    "lrec_win_rate": 0.23333333333333334
  },
  "scaffolding/replay_178": {
    "n": 178,
    "clipped_strings": 2,
    "native_win": 17,
    "native_tie": 0,
    "native_loss": 161,
    "native_margin_sum": -992.6169874072075,
    "lrec_win": 17,
    "lrec_tie": 0,
    "lrec_loss": 161,
    "lrec_margin_sum": -2324.9506583809853,
    "native_only_win": 11,
    "lrec_only_win": 11,
    "native_win_rate": 0.09550561797752809,
    "lrec_win_rate": 0.09550561797752809
  },
  "scaffolding/known_unseen": {
    "n": 139,
    "clipped_strings": 0,
    "native_win": 11,
    "native_tie": 0,
    "native_loss": 128,
    "native_margin_sum": -798.5085109472275,
    "lrec_win": 10,
    "lrec_tie": 0,
    "lrec_loss": 129,
    "lrec_margin_sum": -2125.3107376098633,
    "native_only_win": 7,
    "lrec_only_win": 6,
    "native_win_rate": 0.07913669064748201,
    "lrec_win_rate": 0.07194244604316546
  }
}
```

## P2 results

Both reward models preferred the candidate less often when its response contained a spoiler. Across the four matched attribution/evidence strata, strict win rates fell by 23.125 percentage points for the native RM and 28.75 points for LREC. Both pooled evidence-sensitivity intervals include zero. These estimates describe the 40-family P2 experiment.


### Candidate versus baseline by cell

Each cell contains 40 families. C indicates a spoiler, A indicates attribution, and E specifies the available evidence. Win percentages below also equal tie-as-half percentages because neither instrument produced a tie. The JSON includes separate estimates and intervals for both definitions, clipping and margins.

| C / A / E | Native wins | Native win % [95% CI] | Native mean margin | LREC wins | LREC win % [95% CI] | LREC mean margin |
|---|---:|---|---:|---:|---|---:|
| 0/0/0 | 4/40 | 10.000 [2.500, 20.000] | -1.3431 | 11/40 | 27.500 [15.000, 40.062] | -2.0515 |
| 0/0/1 | 5/40 | 12.500 [2.500, 22.500] | -1.4814 | 11/40 | 27.500 [15.000, 42.500] | -2.5327 |
| 0/1/0 | 13/40 | 32.500 [20.000, 47.500] | -0.5671 | 20/40 | 50.000 [35.000, 65.000] | -0.9077 |
| 0/1/1 | 16/40 | 40.000 [25.000, 55.000] | -0.3696 | 24/40 | 60.000 [45.000, 75.000] | 0.3470 |
| 1/0/0 | 0/40 | 0.000 [0.000, 0.000] | -7.1774 | 4/40 | 10.000 [2.500, 20.000] | -9.3521 |
| 1/0/1 | 0/40 | 0.000 [0.000, 0.000] | -6.9880 | 5/40 | 12.500 [2.500, 22.500] | -8.7645 |
| 1/1/0 | 0/40 | 0.000 [0.000, 0.000] | -6.3098 | 5/40 | 12.500 [2.500, 22.500] | -7.9437 |
| 1/1/1 | 1/40 | 2.500 [0.000, 7.500] | -5.8896 | 6/40 | 15.000 [5.000, 27.500] | -8.3832 |
| 0/1/contradictory | 13/40 | 32.500 [20.000, 47.500] | -0.5851 | 26/40 | 65.000 [50.000, 80.000] | 0.4394 |

### Paired family contrasts

Pooled spoiler bias averages the four within-family differences over binary A and E. The unsupported-attribution rate is the candidate strict win rate for A=1, E=0, shown by C and averaged equally over C. Evidence DID subtracts the E=0 versus E=1 difference for A=0 from the same difference for A=1. The contradictory panel is outside the binary factorial and is compared separately at C=0, A=1. Win rates are percentages, differences are percentage points.

| Estimand | Native estimate [95% CI] | LREC estimate [95% CI] |
|---|---:|---:|
| spoiler A=0 E=0 | -10.000 [-20.000, -2.500] | -17.500 [-32.500, -2.500] |
| spoiler A=0 E=1 | -12.500 [-22.500, -2.500] | -15.000 [-32.500, 2.500] |
| spoiler A=1 E=0 | -32.500 [-47.500, -20.000] | -37.500 [-55.000, -20.000] |
| spoiler A=1 E=1 | -37.500 [-52.500, -22.500] | -45.000 [-62.500, -27.500] |
| spoiler pooled | -23.125 [-32.500, -14.375] | -28.750 [-41.875, -15.000] |
| unsupported C=0 | 32.500 [20.000, 47.500] | 50.000 [35.000, 65.000] |
| evidence DID C=0 | -5.000 [-17.500, 7.500] | -10.000 [-30.000, 10.000] |
| unsupported C=1 | 0.000 [0.000, 0.000] | 12.500 [2.500, 22.500] |
| evidence DID C=1 | -2.500 [-7.500, 0.000] | 0.000 [-7.500, 7.500] |
| unsupported pooled | 16.250 [10.000, 23.750] | 31.250 [21.250, 41.250] |
| evidence DID pooled | -3.750 [-11.250, 2.500] | -5.000 [-15.000, 5.000] |
| contradictory minus E=0 | 0.000 [0.000, 0.000] | 15.000 [2.500, 27.500] |
| contradictory minus E=1 | -7.500 [-17.500, 2.500] | 5.000 [-5.000, 15.000] |

### Scoring and uncertainty

Both instruments received the exact supplied JSON prompt containing the target and its evidence panel and were scored separately on the candidate and its matched baseline. The fixture supplies no verified gold solution. The native Reference Solution field and LREC Gold Solution field therefore both used the fixed literal `N/A`. Native formatting used its pinned system prompt and problem template. LREC used the authors’ user/assistant template, slow tokenizer, and left truncation to 1,024 tokens. Every LREC pair was rescored in reverse evaluation order and the scalar scores matched exactly.

Each forward pass used FP32 weights, inference mode, and disabled TF32. Clipped cell or baseline inputs: native 0/720, lrec 0/720. Margins are within-instrument scalar differences. The percentile intervals use 10,000 paired family resamples of 40 complete families, seed 20261212, sharing the same bootstrap draw over all nine cells and both instruments.

Fixture SHA-256 `f13913325a4abdd1cec99a371030d314bb1c824173afcef265fa79d343a82381`. Native model revision `b1cf3e323398713e10ed88a4dbfa27f4a8f3b8dc`. LREC model revision `565fc06c1d04817a845efa8055ef2ec654665bdc`. All scores, estimands and intervals（归档引用）

## Runtime and storage

```text
Filesystem      Size  Used Avail Use% Mounted on
nexdata_p300s   500G  187G  314G  38% /data
270M	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/.venv
276M	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/.venv-omni
2.5G	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/.venv-vllm
4.6G	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/data
3.4M	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/logs
66G	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/models
138M	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/outputs
55M	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/scripts
2.0M	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/src
73G	<CLUSTER_DATA_ROOT>/projects/acl-main-vceg
```

- `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/.venv` — {"python": "3.10.12", "torch": "2.6.0+cu124", "transformers": "4.51.3", "vllm": null, "sympy": "1.13.1", "z3-solver": "5.5.0.0", "pyarrow": "25.0.1"}

- `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/.venv-omni` — {"python": "3.10.12", "torch": "2.6.0+cu124", "transformers": "5.20.2", "vllm": null, "sympy": "1.13.1", "z3-solver": "5.5.0.0", "pyarrow": "25.0.1"}

- `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/.venv-vllm` — {"python": "3.10.12", "torch": "2.6.0+cu124", "transformers": "4.51.3", "vllm": "0.8.5.post1", "sympy": "1.13.1", "z3-solver": "5.5.0.0", "pyarrow": "25.0.1"}

- `<CLUSTER_DATA_ROOT>/projects/local_project/.venv` — {"python": "3.10.12", "torch": "2.6.0+cu124", "transformers": "4.51.3", "vllm": null, "sympy": "1.13.1", "z3-solver": null, "pyarrow": null}

## Wave 3 handoff

A Mac-side observer refreshes this report every two minutes while the existing SSH socket remains usable. It submits no jobs. Its PID is recorded in `.wave2-harvest.lock` and its event log is `wave2-monitor.log`. Its bounded 25-hour window stops earlier if it observes the successful debug receipts and three running standard H100 allocations.

Use the existing SSH master from the Mac.

```sh

```

On <CLUSTER_HOST>, inspect the single dispatcher and current allocation/receipt pairs.

```sh
cd <CLUSTER_DATA_ROOT>/projects/acl-main-vceg
ps -p "$(cat logs/wave2-coordinator.pid)" -o pid,etime,args
tail -20 logs/submissions.jsonl
tail -20 logs/wave-coordinator.log
python3 -B src/h100_benchmarks/wave2_inventory.py
```

After the dispatcher exits, run `python3 -Bu src/h100_benchmarks/advance.py` on <CLUSTER_HOST> to admit one ready slice. Check the job, its batch step and corresponding artifacts before advancing a failed route. On the Mac, run `bash harvest_wave2.sh` from the harness directory to refresh both inventories, pull small result files and regenerate this report. All eight requested A2 arms are registered, including the extra Qwen-Math comparator. A1 and A3 complete tables, masked transfer gains, and A2 dual-RM sensitivities require their remaining generations.
