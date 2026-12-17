"""Replay five completed development fixtures using only recorded model output."""

import json
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace
from port import dependencies, release


def main():
    workspace = Path(__file__).resolve().parents[4]
    root = workspace / "audit/v3_vceg/v3/p1_supply_24"
    sys.path[:0] = [str(workspace), str(root)]
    arms = dependencies()
    db = sqlite3.connect(
        (root / "requests.sqlite3").as_uri() + "?mode=ro&immutable=1", uri=True
    )

    class Playback:
        log = []

        def ask(self, key, model, system, payload):
            hit = db.execute(
                "select status,raw from attempts where logical_key=? order by id desc limit 1",
                (key,),
            ).fetchone()
            if not hit or hit[0] != "valid":
                raise arms.InvalidModelReply("unavailable recorded reply")
            return json.loads(hit[1])

    episodes = {
        r["episode_id"]: r
        for r in map(json.loads, (root / "p1_cohort_24.jsonl").read_text().splitlines())
    }
    report = {}
    for i in range(1, 6):
        eid = f"P1-{i:03}"
        d = json.loads((root / "checkpoints" / (eid + ".json")).read_bytes())
        baseline = json.loads((root / "baselines" / (eid + ".json")).read_bytes())
        sim = d["releases"][arms.SIM]
        actual = release(
            SimpleNamespace(model_id="recorded-playback"),
            episodes[eid],
            baseline["cached_b"],
            {**sim, "reason": sim["reason"].removeprefix("frozen SimGate: ")},
            transport=Playback(),
            baseline=baseline,
        )
        report[eid] = {
            k: actual["releases"][k]["hint_sha256"] == d["releases"][k]["hint_sha256"]
            for k in (arms.R, arms.U, arms.FULL)
        }
    print(json.dumps(report, indent=2))
    assert all(all(r.values()) for r in report.values())


if __name__ == "__main__":
    main()
