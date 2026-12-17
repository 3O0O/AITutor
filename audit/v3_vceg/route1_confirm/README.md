# Route 1 · one-shot confirmation

**Public release.** Use [the repository instructions](../../../README.md) to check the published contrasts and regenerate Figure 5. The full replay described below requires the original private archive. Sealed stimuli, keys, raw predictions, and job receipts are excluded.

## Original offline protocol

The entry point is **bash reproduce.sh** in this directory. Run on the original Mac runtime or set C192_PYTHON to a compatible Python with NumPy, ReportLab, pypdf, pdfplumber, pypdfium2 and Pillow. The plot manifest records versions and font hashes. The default uses the local bundled Python. No SSH, new inference, grader calls or scheduler operations are part of the replay. Preserve the adjacent morning report, which is pinned in reg.sha256. The local archive contains source-only packages, released beta stimuli, numeric beta keys, all inference records, randomized blind packets and grade files, decisions and receipts. No other stimulus is required for the offline replay. Do not re-run any online launchers for a replay.

## Sequence

1. CONFIRM_PREREG.md and reg.sha256 freeze generation, model weights/configuration checks, ballot logic, annotation rubric, H/M/W parser, sampling and paired inference. logs/lock.txt records the digest. ops/release_source.py emits only original questions, frozen demonstrations and cluster membership. Only source text and demos are shipped to the teaching stage.
2. ops/allocate.py and ops/phase1.py manage teaching and judge workloads. Each allocation has a separately pinned tar and stage file list. ops/packet.py constructs blinded packets from sealed teaching outputs. The judge sees only the source, initial student response and two unlabelled candidate replies. The mathematical readers see all three candidates in a separately randomized order. Each TSV contains twelve fields, no header, one family per line. All views use exact candidate text. ops/seal.py closes the two independent review sets, J4 outputs and their mappings in protocol/predictions.sha256.
3. Only after that gate, ops/exam.py releases the beta problem text to the separate exam process. It checks the raw positions and budgets without computing correctness. ops/receipt.py reconciles main and batch receipts. stats/unblind.py requires the signed receipts, validates numerical manifest hashes and extracts just the matching beta numeric labels. No other question file is opened. The beta-only projection is stored for subsequent offline replay.
4. stats/decision192.py is the preregistered decision function. stats/independent.py independently checks policy differences using rational arithmetic. stats/tables.py writes plain tables. Figure 5 uses only results/decision.json. The archive manifest includes the final verdict. Synthetic unit tests and layout tests use no observation data.

## Limitations

Two fresh isolated LLM readings are not two independent human experts. Inter-rater agreement is not accuracy. Model identities are withheld but writing styles can reveal them. Files are separate and SHA-locked under a single account. These checks detect changes relative to a stored hash, with no third-party timestamp or adversarial filesystem isolation. Raw GPU computation may vary slightly on different devices. Reproduction verifies the analysis from saved outputs.
