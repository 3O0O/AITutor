"""Independent post-write readback of the frozen Stage 0 family split and packets."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import html
import json
import os
import re
import sqlite3
from contextlib import closing

os.umask(0o077)
BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data/LongTutor/XES3G5M"
OUT = BASE / "option1-runs/stage0"
PACKETS = OUT / "stage0_packets"
SUMMARY = OUT / "summary"


def get(path):
    return json.loads(path.read_text())


def sha(text):
    return sha256(text.encode()).hexdigest()


summary = get(SUMMARY / "lt_cpu.json")
inputs = get(OUT / "lt_cpu_inputs.json")
split = get(OUT / "lt_cpu_private.json")
family = split["target_family"]
panels = split["groups"]
seq = {r["uid"]: r["sequence"] for r in map(json.loads, (DATA / "sequences_long.jsonl").open())
       if r["uid"] in family}
target = {u: s[-1]["question"] for u, s in seq.items()}
assert split["target_id"] == target
truth = {r["_key"].split("||")[0]: r["diagnosis"][0]
         for r in map(json.loads, (DATA / "human_an_updated.jsonl").open())}
assert set(seq) == set(truth)
assert sha((OUT / "lt_cpu_inputs.json").read_text()) == summary["inputs_sha256"]
assert Counter(z["failure"] for z in inputs["stress"]) == {None: 16, "B0": 8, "strong": 8}
assert sorted(z["uid"] for z in inputs["stress"]) == sorted(panels["stress"])
assert [z["uid"] for z in inputs["calibration"]] == panels["calibration"]
seen = set(split["excluded_families"])
seen_uid = set(summary["exclusion"]["audited_uids"])
for k, uids in panels.items():
    assigned = {family[u] for u in uids}
    assert not (seen_uid & set(uids) or seen & assigned)
    seen_uid.update(uids)
    seen.update(assigned)
    if k != "tp":
        assert len(assigned) == len(set(uids)) == len(uids)
    if k in ("stage1", "calibration"):
        assert not (assigned & set(split["judge_prior_families"]))

failure = Counter()
stored = {}
for arm in ("B0", "strong"):
    path = BASE / "outputs/lt/Qwen2.5-7B-Instruct" / arm / "generations.sqlite"
    with closing(sqlite3.connect("file:"+str(path)+"?mode=ro", uri=True)) as db:
        for k, record in db.execute("select key, record from results"):
            u = k.partition("||")[0]
            if u not in panels["calibration"] + panels["stress"]:
                continue
            value = json.loads(record)["text"].strip()
            if value.startswith("```") and value.endswith("```"):
                value = value.partition("\n")[2][:-3]
            try:
                stored[u, arm] = json.loads(value)["content"]
            except json.JSONDecodeError as e:
                assert e.msg.startswith("Invalid \\escape")
                assert {"uid": u, "failure": arm} in inputs["stress"]
                failure[arm] += 1
assert failure == {"B0": 8, "strong": 8}
for name, abbr in [("lt_tp_15pairs", "tp"), ("lt_t3_24pairs", "t3")]:
    packet = (PACKETS / (name + "_blind.md")).read_text()
    key = PACKETS / "sealed_keys" / (name + "_key.json")
    assert sha(packet) == get(key)["packet_sha256"] == summary["packets"][abbr]["packet_sha256"]
    assert sha(key.read_text()) == summary["packets"][abbr]["sealed_key_sha256"]
    assert not re.search(r"\[\d+\]|\|\||\b(?:uid|qid|id|Q\d+|B0|strong|qwen\w*|omni\w*)\b|question_|_image", packet, re.I)
    pieces = re.split(r"(?m)^## 第 \d+ 组\n", packet)[1:]
    rows = get(key)["pairs"]
    assert len(pieces) == len(rows) == summary["packets"][abbr]["pairs"]
    used = set()
    for i, (piece, row) in enumerate(zip(pieces, rows), 1):
        assert i == row["pair"]
        if abbr == "tp":
            assert piece.count("<li>") == 398
            x, y = [row[s]["uid"] for s in "AB"]
            assert x != y and {truth[x], truth[y]} == {"T", "P"}
            assert truth[row[row["forced_choice"]]["uid"]] == "T"
            assert target[x] == row["A"]["qid"] and target[y] == row["B"]["qid"]
            assert row["same_target"] == (target[x] == target[y])
            assert used.isdisjoint({family[x], family[y]})
            used.update([family[x], family[y]])
        else:
            inp = inputs["calibration"][i-1]
            assert row["uid"] == inp["uid"] and inp["pair"] == i
            for side in "AB":
                title = "### Response " + side
                visible = piece.partition(title)[2].split("<p>", 1)[1].partition("</p>")[0]
                display = html.unescape(visible.replace("<br>", "\n"))
                assert display == inp[side] == stored[row["uid"], row[side]["source"]]
                assert sha(display) == row[side]["text_sha256"]

# If every historical item also creates an edge, quantify how many
# independent learner components can possibly be formed in this dataset.
def components(all_events):
    roots = {u: u for u in seq}

    def find(u):
        while roots[u] != u:
            roots[u] = roots[roots[u]]
            u = roots[u]
        return u

    first = {}
    for u, series in seq.items():
        for e in (series if all_events else series[-1:]):
            old = first.setdefault(e["question"], u)
            roots[find(old)] = find(u)
    return Counter(find(u) for u in seq)


overlap = {}
for k, uids in panels.items():
    all_other = {target[u] for g, x in panels.items() if g != k for u in x}
    named = set(summary["exclusion"]["audited_targets"])
    history_qs = [{e["question"] for e in seq[u][:-1]} for u in uids]
    overlap[k] = dict(learners=len(uids),
                      histories_containing_other_panel_targets=sum(bool(qs & all_other) for qs in history_qs),
                      histories_containing_named_audit_targets=sum(bool(qs & named) for qs in history_qs))
check = dict(packet_hashes_match=True, key_positions_match=True, visible_responses_verified=48,
             escape_cases_verified=sum(failure.values()), target_only_qid_components=len(components(False)),
             target_only_stem_components=len(set(family.values())),
             all_events_qid_components=len(components(True)),
             largest_all_events_component=max(components(True).values()),
             public_history_overlap=overlap)
(SUMMARY / "lt_cpu_verify.json").write_text(json.dumps(check, indent=2) + "\n")
print(check)
