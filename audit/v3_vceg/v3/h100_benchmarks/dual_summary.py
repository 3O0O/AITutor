"""Compare both instruments on exactly the same committed candidate/teacher pairs."""

from collections import Counter, defaultdict
import json
from pathlib import Path
import sqlite3
import sys
from run import P, H


def main(model, arm):
    root = P / "outputs/mtb" / model / arm
    m = json.loads((H / "mtb_overlap.json").read_text())
    with sqlite3.connect(f"file:{root}/native.sqlite?mode=ro", uri=True) as db:
        db.execute("attach database ? as lrec", (f"file:{root}/lrec.sqlite?mode=ro",))
        pairs = list(
            db.execute(
                "select n.key,n.a-n.b,l.a-l.b,l.clipped from scores n join lrec.scores l using(key)"
            )
        )
    assert len(pairs) == len({p[0] for p in pairs}) <= 2954
    if len(pairs) < 2954:
        (root / "dual-rm-progress.json").write_text(json.dumps(dict(scored_pairs=len(pairs), required=2954)))
        return
    stats = defaultdict(Counter)
    for key, n, l, clip in pairs:
        family = "pedagogy" if key.startswith("pedagogy") else "scaffolding"
        frames = m[key.replace("pedagogy_following", "scaffolding_generation")]
        for frame in ["full"] + [
            k
            for k, v in frames.items()
            if v and (k != "replay_178" or family == "scaffolding")
        ]:
            s = stats[family + "/" + frame]
            s["n"] += 1
            s["clipped_strings"] += clip
            for name, d in (("native", n), ("lrec", l)):
                s[name + "_win"] += d > 0
                s[name + "_tie"] += d == 0
                s[name + "_loss"] += d < 0
                s[name + "_margin_sum"] += d
            s["native_only_win"] += n > 0 and l <= 0
            s["lrec_only_win"] += l > 0 and n <= 0
    for family in ("scaffolding", "pedagogy"):
        for frame, expected in (
            ("full", 1477),
            ("complete_excluded", 987),
            ("prefix_excluded", 795),
            ("known_unseen", 139),
        ):
            assert stats[family + "/" + frame]["n"] == expected
    assert stats["scaffolding/replay_178"]["n"] == 178
    for s in stats.values():
        for inst in ("native", "lrec"):
            s[inst + "_win_rate"] = s[inst + "_win"] / s["n"]
    (root / "dual-rm-complete.json").write_text(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:])
