import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import unicodedata
import pyarrow.parquet as pq


def canon(s):
    return " ".join(unicodedata.normalize("NFKC", s or "").casefold().split())


def turns(r):
    return tuple((canon(t["user"]), canon(t["text"])) for t in r["dialog_history"])


def masks(fixtures, native):
    train = pq.read_table(
        fixtures / "rm-data/data/train-00000-of-00001.parquet"
    ).to_pylist()
    assert len(train) == 8136
    seen = {canon(r["problem"]) for r in train}
    index = defaultdict(list)
    for r in train:
        t = turns(r)
        for i, first in enumerate(t):
            index[canon(r["problem"]), first].append((t, i))

    def hit(stem, t):
        return bool(t) and any(
            hist[i : i + len(t)] == t for hist, i in index[stem, t[0]]
        )

    replay = {
        (r["task"], r["source_index"])
        for r in json.loads((fixtures / "full_clean320_key.json").read_text()).values()
        if r["task"].startswith("scaffolding")
    }
    out = {}
    for suffix in ("", "_hard"):
        name = "scaffolding_generation" + suffix
        for i, r in enumerate(
            json.loads(
                (
                    native / "datasets" / ("mathdial_bridge" + suffix + ".json")
                ).read_text()
            )
        ):
            t = turns(r)
            stem = canon(r["problem"])
            out[f"{name}/{i}"] = {
                "complete_excluded": not hit(stem, t),
                "prefix_excluded": not hit(stem, t[:-1]),
                "known_unseen": bool(stem) and stem not in seen,
                "missing_stem": not stem,
                "replay_178": (name, i) in replay and not hit(stem, t),
            }
    counts = Counter(k for o in out.values() for k, v in o.items() if v)
    print(dict(counts))
    assert [
        counts[k]
        for k in ("complete_excluded", "prefix_excluded", "known_unseen", "replay_178")
    ] == [987, 795, 139, 178]
    return out


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    for k in ("fixtures", "native", "output"):
        a.add_argument(k, type=Path)
    p = a.parse_args()
    p.output.write_text(json.dumps(masks(p.fixtures, p.native), sort_keys=True) + "\n")
