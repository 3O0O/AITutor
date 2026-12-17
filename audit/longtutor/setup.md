# Checkout, dependencies and Mac readiness

The checkout is `<REPO_ROOT>/third_party/LongTutor`. Origin is `https://github.com/liano3/LongTutor.git`. `git rev-parse HEAD` returned **`ba40af3b9e976f5960c42a15a645c0e9c3a7d718`**. `git ls-tree -r HEAD` gave the complete release tree below. `.git/` is local clone metadata. There is no tracked LICENSE, COPYING, NOTICE, pyproject.toml or lockfile. README lines 132–134 refer to the paper. Its Table 5 specifies **CC BY 4.0 for data and MIT for evaluation scripts**. [Pinned repository](https://github.com/liano3/LongTutor/tree/ba40af3b9e976f5960c42a15a645c0e9c3a7d718) · [Paper Table 5](https://aclanthology.org/2026.acl-long.1371.pdf#page=13)

```text
LongTutor/
  .gitignore
  README.md
  data/
    MOOCRadar/
      pipeline_an.jsonl
      questions.jsonl
      sequences_long.jsonl
    XES3G5M/
      human_an_updated.jsonl
      pipeline_an_scale.jsonl
      questions.jsonl
      sequences_long.jsonl
  requirements.txt
  scripts/
    compute_ai_tutor_eval_metrics.py
    compute_history_stats.py
    data_processing.py
    eval_ai_tutor.py
    gpt_memory_diagnose.py
    openai_helper.py
```

## Dependencies and actual imports

[requirements.txt, lines 1–8](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/requirements.txt) lists the following minimums.

```text
openai>=1.0.0
tqdm>=4.0.0
rouge-score>=0.1.2
numpy>=1.23.0
scipy>=1.9.0
scikit-learn>=1.1.0
matplotlib>=3.7.0
seaborn>=0.12.0
```

The Python AST of every tracked script, including function-local imports, gives this module inventory. Transitive dependencies are outside this table.

| Script under `scripts/` | Imported modules |
|---|---|
| [compute_ai_tutor_eval_metrics.py](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/compute_ai_tutor_eval_metrics.py) | `argparse`, `collections`, `concurrent.futures`, `dataclasses`, `json`, `openai_helper`, `os`, `pathlib`, `rouge_score`, `sys`, `tqdm`, `typing` |
| [compute_history_stats.py](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/compute_history_stats.py) | `collections`, `json`, `matplotlib.pyplot`, `numpy`, `openai_helper`, `pathlib`, `seaborn`, `typing` |
| [data_processing.py](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/data_processing.py) | `ast`, `csv`, `datetime`, `json`, `openai_helper`, `pathlib`, `random`, `scipy.stats`, `sklearn.metrics`, `typing` |
| [eval_ai_tutor.py](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/eval_ai_tutor.py) | `argparse`, `concurrent.futures`, `dataclasses`, `gpt_memory_diagnose`, `openai_helper`, `os`, `pathlib`, `sys`, `time`, `tqdm`, `typing` |
| [gpt_memory_diagnose.py](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/gpt_memory_diagnose.py) | `argparse`, `dataclasses`, `hashlib`, `json`, `openai_helper`, `os`, `pathlib`, `sys`, `tqdm`, `typing` |
| [openai_helper.py](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/openai_helper.py) | `datetime`, `functools`, `hashlib`, `json`, `openai`, `os`, `pathlib`, `random`, `time`, `typing` |

## Local interpreters and installed packages

> 公开版省略逐项记录。

## README commands, verbatim

These are transcriptions. The generation, inference and scoring commands invoke remote services when configured. The gold inference example points to an intermediate absent from the clone. README lines 60–68 explain dataset-specific reconstruction. The frozen files supplied with this audit are ready-to-use inputs.

**Setup** · [README lines 29–31](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/README.md#L29)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Credentials** · [README lines 42–43](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/README.md#L42)

```bash
export OPENAI_API_KEY="..."
# export OPENAI_BASE_URL="https://your-openai-compatible-endpoint/v1"
```

**Build MOOCRadar history** · [README lines 63–63](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/README.md#L63)

```bash
python scripts/compute_history_stats.py
```

**Synthesize benchmark items** · [README lines 75–78](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/README.md#L75)

```bash
python scripts/gpt_memory_diagnose.py \
	--input data/MOOCRadar/history_features_lastq.jsonl \
	--output data/MOOCRadar/pipeline_an.jsonl \
	--model gpt-5
```

**Gold inference** · [README lines 93–99](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/README.md#L93)

```bash
python scripts/eval_ai_tutor.py \
	--input data/XES3G5M/history_features_lastq.jsonl \
	--tests data/XES3G5M/human_an_updated.jsonl \
	--output data/XES3G5M/preds.jsonl \
	--model gpt-5 \
	--temperature 0 \
	--workers 4
```

**Compute metrics** · [README lines 107–112](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/README.md#L107)

```bash
python scripts/compute_ai_tutor_eval_metrics.py \
	--pred data/XES3G5M/preds.jsonl \
	--gold data/XES3G5M/human_an_updated.jsonl \
	--out data/XES3G5M/metrics.jsonl \
	--model gpt-5 \
	--temperature 0
```

