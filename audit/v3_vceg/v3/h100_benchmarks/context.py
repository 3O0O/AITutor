import json
import tempfile
from pathlib import Path
from transformers import AutoConfig, AutoTokenizer
from run import P
from tasks import longtutor


def main():
    model = "Qwen2.5-7B-Instruct"
    path = P / "models" / model
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
    cfg = AutoConfig.from_pretrained(path, local_files_only=True)
    window = cfg.max_position_embeddings
    assert window >= 32768
    counts = {}
    for arm in ("B0", "strong"):
        with tempfile.TemporaryDirectory(dir="/tmp", ignore_cleanup_errors=True) as tmp:
            lengths = []
            for r in longtutor(
                P / "src/longtutor_scripts",
                P / "data/LongTutor/XES3G5M",
                arm,
                Path(tmp),
            ):
                ids = tok.apply_chat_template(
                    r["messages"], tokenize=True, add_generation_prompt=True
                )
                lengths.append(len(ids))
        counts[arm] = dict(
            rows=len(lengths),
            max_input=max(lengths),
            min_input=min(lengths),
            window=window,
            output_reserve=3000,
            overflow=sum(v + 3000 > window for v in lengths),
        )
    (P / "outputs/context.json").write_text(json.dumps(counts, indent=2))
    print(counts)
    if any(r["overflow"] for r in counts.values()):
        raise ValueError("scope exceeds native window")


if __name__ == "__main__":
    main()
