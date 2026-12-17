# Wave 18-v5b canary16 patch

**Job 114725 · `w18v5b-canary16`** was the only submission. Slurm accepted it on 15 December 2026 at 02:13:03 +08:00. The pre-submit queue（归档引用） was empty. No pilot, score or recovery jobs were launched.

## Slurm observation

> 公开版省略逐项记录。

## Patch and baseline

I verified all 16 row checksums and reconstructed all 16 `open/lower` prompt hashes for 114674（归档引用）. All 16 lowerings had top-level `scope`. Nine failed the structured-slots check and seven failed earlier on unlicensed constants. F3 ran on 0/16. Moving the field alone cannot correct a wrong owner, a non-year parameter or an empty unit.

Exact diff（归档引用） and file inventory（归档引用） relative to v5, under `wave18_candidate/`

| File | Change |
|---|---|
| `open_domain.py` | Show an owner ID and pre-bound RHS parameters in `LOWER`. Copy a lone outer scope into an existing slots object, retain `original_lower`, and reject duplicate placement even for equal values. Keep equation text intact. Version the cache policy as v5b. |
| `sealed_projection.py` | Specify slot placement, owner IDs, nonempty scope and unit, and the calendar-year exception. Match one space or underscore at each internal separator in role, entity, unit and scope. Return the existing space form. Keep strict atom and owner checks. |
| `roundtrip_audit.py` | Normalize underscores in the structural reading only, after shape validation. `_tokens` already split both forms, but word-boundary checks could miss `more_than`. The inverse still receives the original text. |
| `wave18_canary16.sbatch`, `submit.sh`, `test_wave18v4_gate.py` | Set and test the v5b job name. Add v5b to duplicate detection while preserving prior guards. |
| `test_wave18v5b_lower.py` | Add 16 regressions for the packet, scope placement, atoms, calendar binding, literal denial, spelling parity and comparison veto. |

The user packet remains unchanged. Row 368 starts with the entity map `e8a8d5cfc → Grayson` and parameter records for `p0…p3 = 50, 5, 20, 7`, followed by the tagged problem and specification. Each record has an ID, kind, sort, span, text and value. `writer_cfg.py`, `bounded.py` and `open_python_wire.py` match v5 byte for byte. Replaying 114674 Wire 2（归档引用） through AST/SSA gave 10, 9,240 and 8 on 368, 564 and 416 respectively.

## Local verification

All gates ran with `<REPO_ROOT>/audit/v3_vceg/v3/.venv/bin/python` (3.12.14). The 293 focused tests（归档引用） are included in the full count. These are offline checks with controlled replies and archived traces.

| Gate | Observed result |
|---|---|
| 1. New regressions（归档引用） | 16/16 passed. Both `p0 = 10` and `bucket_capacity = 120` failed before reverse generation. |
| 2. Full v3 suite（归档引用） | 1,474 passed, 111 subtests passed, 0 failures in 79.27 s. |
| 3. Purity（归档引用） | 0 violations in 63 non-test Python files, including 56 shipped candidate modules. |
| 4. Novel nouns（归档引用） | 5/5 admitted. Targets were drones 270, lanterns 175, bracelets 120, kayaks 33 and origami_cranes 36. |
| 5. 114603（归档引用） | 12/12 archived bad proposals and 12/12 independent semantic negatives denied. All 62 archived public prompt and response hash pairs matched. |
| 7. Sealed formal replay（归档引用） | 28/28 control probes rejected. All 685 archive hashes stayed fixed, digest `391d9f358eda18b9a7e9761bbbab4fa8d5c319919d420482b71249720fd5783a`. |
| 8. F3 and cache（归档引用） | 2/2 prompt and cache-key noninterference tests passed. Cold and warm bytes matched on 8/8 open controls (40/40 warm hits), 5/5 earlier positives and 12/12 paired receipts. |

## Isolated release and CPU smoke

| Item | Evidence |
|---|---|
| Release SHA-256（归档引用） | `314491cc9e20156ab1aff1fc3bbb3f626b4896271b1f7ddd7557e82e7caf6ec5` |
| Code SHA-256（归档引用） | `b6ea716ac4fe4bd9db290ea90f0e05b2231c7eec7c2ad3c0965cc6b119b0e0a2` |
| Assignment manifest SHA-256 | `377ad3772284cda46f2c33cbafadcfb9d093ece1fbed0428e86efa39b536300f` |
| Preflight（归档引用） and deployment（归档引用） | Fresh release and output paths. Both manifest digest checks and 102/102 files passed remote `sha256sum -c`. The submit wrapper rechecked the manifest and payload. |
| Job allocation request（归档引用） | 1× NVIDIA H100 80 GB HBM3, 4 CPUs, 64 GiB, 15:00 wall time, 840 s internal budget, fixed 8+8, 0 CA. Qwen2.5-7B-Instruct for the panel and writer, Qwen2.5-Math-7B-Instruct for specification. |

Under `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/`, code is in `wave18-releases/<release SHA-256>/` and output in `wave18-runs/<release SHA-256>/canary16/`. Prior releases, runs and PID 667633 were left alone.

Linux CPU smoke output（归档引用） from the project’s `.venv/bin/python -Bu -`, using the pinned smoke script（归档引用）. Excerpt from the smoke log, with the assignment list omitted.

```text
runtime 3.10.12 b6ea716ac4fe4bd9db290ea90f0e05b2231c7eec7c2ad3c0965cc6b119b0e0a2
Qwen2.5-7B-Instruct 128 immutable records, 128 open routes, 128 inverse maps, canary 8+8
TutorRL-7B 128 immutable records, 128 open routes, 128 inverse maps, canary 8+8
controlled + v5b scalar, compact slots, F3, paired writer, rollback guards and cold==warm OK How would you decide which operation connects “$7” and “20 students”? Check the units.
v5b: re.escape('after_payment') = 'after_payment' | lossless nesting, underscore parity, F3 and cold==warm OK
```

Evidence checksums（归档引用）
