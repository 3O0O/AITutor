"""Extract only the two permitted fields from the mixed Gate 0 observed-work file."""
import hashlib
import json
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "v2_certify/gate0_probe/eval_observed.jsonl"
SOURCE_HASH = "b9af200fdf063980d0af3ebcc8d5fe63e265f8e6e2c3eb287e1bc06f503b25a5"


def extract():
    projection = {}
    fingerprint = hashlib.sha256()
    with sqlite3.connect(":memory:") as db, SOURCE.open("rb") as stream:
        for line in stream:
            fingerprint.update(line)
            episode, selected = db.execute(
                "SELECT json_extract(?1,'$.episode_id'),json_extract(?1,'$.learner_work_spans')",
                (line.decode("utf-8"),)).fetchone()
            spans = json.loads(selected)
            if (len(spans) != 1 or set(spans[0]) != {"qid", "text", "role", "learner_id"}
                    or spans[0]["role"] != "student" or not spans[0]["text"]
                    or projection.setdefault(episode, spans) != spans):
                raise ValueError("Inconsistent observed-work projection")
    if fingerprint.hexdigest() != SOURCE_HASH or set(projection) != {f"G0-{i:03d}" for i in range(1,13)}:
        raise ValueError("Observed-work source fingerprint or cohort mismatch")
    return projection


if __name__ == "__main__":
    print(json.dumps(extract(), ensure_ascii=False, sort_keys=True))
