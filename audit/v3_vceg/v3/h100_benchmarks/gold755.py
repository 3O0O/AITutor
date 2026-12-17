import hashlib
import json
from pathlib import Path

FIELDS = ("memory", "diagnosis", "reason", "strategy", "content")


def signature(r):
    return json.dumps(
        [r[k] for k in FIELDS],
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def main():
    p = Path("data")
    gold = [
        json.loads(line)
        for line in (p / "LongTutor/XES3G5M/human_an_updated.jsonl")
        .read_text()
        .splitlines()
    ]
    known = {signature(r) for r in gold}
    hits = set()
    digest = hashlib.sha256()
    with (p / "masks/omni-train.jsonl").open("rb") as f:
        for n, line in enumerate(f, 1):
            digest.update(line)
            messages = json.loads(line)["messages"]
            text = next(
                (m["content"] for m in reversed(messages) if m["role"] == "assistant"),
                "",
            )
            try:
                obj = json.loads(text)
            except (ValueError, TypeError):
                continue
            if isinstance(obj, dict) and all(k in obj for k in FIELDS):
                sig = signature(obj)
                if sig in known:
                    hits.add(sig)
    assert (
        n == 69999
        and digest.hexdigest()
        == "7dae4223a009a772efd767d03ef6113dfe11e461b8d8dad4437b578142f84078"
    )
    keys = sorted(r["_key"] for r in gold if signature(r) not in hits)
    payload = ("\n".join(keys) + "\n").encode()
    h = hashlib.sha256(payload).hexdigest()
    assert (
        len(set(keys)) == 755
        and h == "2fbb9b16bfbcfe6a5f1c7c393a1edea54bd318a5ffcce7b4cc23374ac9982540"
    )
    (p / "masks/gold755.keys").write_bytes(payload)
    print(n, len(gold), len(keys), h)


if __name__ == "__main__":
    main()
