"""Reproduce the lossless, ordered EDUARDO test JSONL with PyArrow."""
import hashlib
import json
from pathlib import Path


INPUTS = Path(__file__).resolve().parents[1] / "external" / "inputs"
SOURCE_SHA256 = "109b45cf350cb70414a294ff999d4f545b06e9df91e02ec1a0a3b30783c46ec0"


def decode():
    import pyarrow.parquet as pq

    source = INPUTS / "eduardo.parquet"
    if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("Unexpected EDUARDO test file")
    rows = pq.ParquetFile(source).read(use_threads=False).to_pylist()
    if len(rows) != 500 or sum(r["transfer_problem"] is not None for r in rows) != 494:
        raise ValueError("Unexpected EDUARDO test rows")
    data = "".join(json.dumps(r, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
                   for r in rows).encode("utf-8")
    if [json.loads(line) for line in data.splitlines()] != rows:
        raise ValueError("JSONL round-trip mismatch")
    target = INPUTS / "eduardo.jsonl"
    if target.exists():
        if target.read_bytes() != data:
            raise ValueError("Existing EDUARDO JSONL differs")
    else:
        with target.open("xb") as stream:
            stream.write(data)
    print(hashlib.sha256(data).hexdigest(), target.name)


if __name__ == "__main__":
    decode()
