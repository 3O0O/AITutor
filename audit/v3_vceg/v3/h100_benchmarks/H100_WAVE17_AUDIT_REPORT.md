# Wave 17 diagnostic audit and production release


## Diagnostic evidence


Build `48ee7b955685d9610940c3cd45dd2c8512e729f90389bc7b3b6240454b1c9505`. Combined receipt `8a9e1f6cc19ed01c696f79a4a703568e8c1c59fdaacd41a913e8aaa90f55b09e`. Solver log `269d9407c5270b8569f8f2fa8301978cfb08c109a3b387c96b0bbd99bf04d085`.

| Cohort | Items | JSON parsed / lowerings | Compiler sides admitted | Aligned items | Work-left passed / tested | Whole text passed / tested | Clean edits | False admissions¹ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pinned mtb | 4 | 12/12 | 8/8 | 3 | 1/1 | 1/1 | 1 | 0 |
| pinned lt | 4 | 12/12 | 3/16 | 0 | 0/0 | 0/0 | 0 | 0 |
| pinned eduardo | 4 | 15/16 | 0/8 | 0 | 0/0 | 0/0 | 0 | 0 |
| LT supplemental | 8 | 58/60 | 16/32 | 0 | 0/0 | 0/0 | 0 | 1 |
| MTB regressions | 5 | 12/12 | 10/10 | 4 | 4/4 | 4/4 | 4 | 0 |

¹ Includes one target-side feasible-domain error on LongTutor 9495. No complete historical candidate passed. A verified scalar answer alone does not certify the public domain.

## Release decisions

**MathTutorBench.** 18/18 compiler sides admitted. One of four pinned items and four of five regressions emitted clean edits. Every emitted reply matched the public quantity and left work for the learner. There were zero false admissions or defective edits in the nine reviewed MTB cases.

**LongTutor.** Zero of twelve target–anchor pairs qualified. The closest numerical match, 5734, returned 9 on both target wires and 4 on both anchor wires. The target relations differ: divisor 10 satisfies `d > 8`, but fails the second wire’s extra `4*d + 8 == 44` constraint. Lowering needs to preserve the unspecified dividend. For 9495, express the remainder bound as `0 < r < divisor` and require a faithful representation of both parity answers on the anchor. New independent alignment and historical-transfer evidence would still be required.

**EduardoRL.** Zero of four target pairs aligned, so no edit reached release. On 0/turn/1 the lowerer used undeclared b in `a*(b+c)==4` and failed scalar extremum projection. Preserve the three declared positive real variables and project only the requested minimum. The other three items require all-outcomes coverage, supported real optimization, and complete root-case coverage, respectively. These are repair targets for a future diagnostic.

## MathTutorBench regression targets

| Item | Wire 1 | Wire 2 | Public target | Dual alignment | Clean native edit |

## Item-by-item judgments

> 公开版省略逐项记录。

## Verbatim edits and CPU replay

> 公开版省略逐项记录。

## Dispatch and provenance

> 公开版省略逐项记录。

## Production checkpoints and scores

**LongTutor.** Job 113391 advanced all five baselines from 59 to 70 committed Gold cases. Each has 60 scored cases in the 755-case unmatched view. Job 113463 is the next slice.

| Arm | View | Scored / assigned | T1 IE / MR / HC | T2 accuracy | T2 macro F1 |
| --- | --- | --- | --- | --- | --- |
| CLEAR-Mem | gold | 70/1000 | 0.1857 / 0.0143 / 0.0000 | 20.00% | 0.1250 |
| CLEAR-Mem | unmatched | 60/755 | 0.1667 / 0.0167 / 0.0000 | 20.00% | 0.1250 |
| PLCD | gold | 70/1000 | 0.1857 / 0.0143 / 0.0000 | 20.00% | 0.1250 |
| PLCD | unmatched | 60/755 | 0.1667 / 0.0167 / 0.0000 | 20.00% | 0.1250 |
| RegulaTutor | gold | 70/1000 | 0.1857 / 0.0143 / 0.0000 | 20.00% | 0.1250 |
| RegulaTutor | unmatched | 60/755 | 0.1667 / 0.0167 / 0.0000 | 20.00% | 0.1250 |
| r | gold | 70/1000 | 0.1857 / 0.0143 / 0.0000 | 20.00% | 0.1250 |
| r | unmatched | 60/755 | 0.1667 / 0.0167 / 0.0000 | 20.00% | 0.1250 |
| u | gold | 70/1000 | 0.1857 / 0.0143 / 0.0000 | 20.00% | 0.1250 |
| u | unmatched | 60/755 | 0.1667 / 0.0167 / 0.0000 | 20.00% | 0.1250 |


**MathTutorBench Omni-Edu-4B direct.** Slurm slices 113454, 113466 and 113467 took the checkpoint from 2,304 to 2,532, 2,784 and 2,952 rows respectively, out of 10,602. Partial objective scores follow.

| Task | Scored / assigned | Score |
| --- | --- | --- |
| mistake_correction | 360/1002 | 0.7278 |
| mistake_location | 372/2004 | 0.5000 |
| problem_solving | 420/1319 | 0.7952 |
| socratic_questioning | 384/1319 | 0.3472 |
| student_solution_correctness | 384/2004 | 0.6120 |

## Artifacts

Full forensic review with all 25 before and after texts（归档引用） · Published semantic review（归档引用） · Live inventory and metrics（归档引用） · Diagnostic receipt（归档引用） · [Detailed benchmark tables](H100_WAVE17_STATUS.md).
