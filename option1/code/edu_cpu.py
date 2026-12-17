"""Stage 0. Rejoin cached grades and prompt digests read-only, freeze disjoint sources.

Run from acl-main-vceg under the 3.10 .venv with CUDA_VISIBLE_DEVICES empty.
No inference, new grading, mutation of stored ledgers or network retrieval.
"""
from collections import Counter, defaultdict
from contextlib import closing
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import random
import sqlite3
import sys
import time

ROOT = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
H = ROOT / "src/h100_benchmarks"
sys.path.insert(0, str(H))
import eduardo
from transformers import AutoTokenizer

RUN = ROOT / "option1-runs/stage0"
SUMMARY = RUN / "summary"
Q = "Qwen2.5-7B-Instruct"
TR = "TutorRL-7B"
E = "Eduardo-4b"
EDU = ROOT / "outputs/eduardo"
SEALS = EDU / "rollouts" / Q
BASE = EDU / Q
PARQUET = ROOT / "data/eduardoRL-transfer-dataset/data/test-00000-of-00001.parquet"
TEMPLATES = (ROOT / "data/EduardoRL-e75a257c710a19d674b72267008613f8b7be09bc"
             / "eduardo/configs/prompts")
KIND = ("same", "transfer")
PROMPTS = {p.stem: p.read_text().strip() for p in TEMPLATES.glob("*.txt")}
CONTROL = {
    "Cold": [(4583, 1865), (4567, 1820)],
    TR: [(4916, 1253), (4907, 1369)],
    E: [(2557, 697), (2528, 857)],
}
SEAL_SHA = {TR: "f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1",
            E: "d34ba3f1c2a14b51e6564e967b6acb4abef8c24c74be201d3f6ede72896ed65b"}


def digest(x):
    return sha256(x.encode() if isinstance(x, str) else x).hexdigest()


def sha_file(path):
    return digest(path.read_bytes())


def read_only(path):
    return closing(sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True))


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def freeze(rows, sealed):
    """Exclude cited and reconstructed IDs before any use of stored outcomes."""
    ix = sorted(rows)
    by_history = {
        "analysis_178_duplicate": [231, 414],
        "analysis_207_six": [92, 172, 176, 207, 215, 222],
        "analysis_221_240": [34, 45, 75, 94, 109, 114, 137, 146, 150, 236,
                             38, 51, 52, 63, 80, 86, 119, 129, 196, 204],
        "analysis_300": [183, 61, 249, 138, 264, 271, 329, 169, 275, 477, 68, 392,
                         119, 436, 33, 284, 133, 47, 277, 145, 23, 128, 369, 285],
        "blueprint_r2_sha_order": sorted(ix, key=lambda i: digest("r2|" + str(i)))[:24],
    }
    assert by_history["analysis_300"] == random.Random(20261215).sample(ix, 24)
    assert {394, 54, 23, 103, 104, 72, 438, 141, 18, 68, 13} <= set(by_history["blueprint_r2_sha_order"])
    assert set(range(500)) - set(ix) == {100, 261, 266, 325, 370, 482}
    assert rows[231]["source_sha256"] == rows[414]["source_sha256"]
    ban = set().union(*by_history.values())
    blocked = {rows[i]["source_sha256"] for i in ban}
    banned = sorted(i for i in ix if rows[i]["source_sha256"] in blocked)
    eligible = sorted(set(ix) - set(banned))
    rng = random.Random(42)
    rng.shuffle(eligible)
    assert len({rows[i]["source_sha256"] for i in eligible}) == len(eligible)
    natural = eligible[:96]
    pool = eligible[96:]
    # Public existence of the assigned move only. No grade, test or answer filters.
    def draw(n, move, models):
        matches = [i for i in pool if all(len(sealed[m][i]["turns"]) >= 2 * move
                                         for m in models)]
        picks = matches[:n]
        assert len(picks) == n
        for i in picks:
            pool.remove(i)
        return [{"idx": i, "move": move} for i in picks]
    interface = draw(16, 1, [TR]) + draw(16, 2, [TR])
    timing = []
    for move in (1, 2, 3, 4):
        timing.extend(draw(4, move, [TR, E]))
    rng.shuffle(timing)
    chosen = natural + [x["idx"] for x in interface + timing]
    assert len(set(chosen)) == 144 and not set(chosen).intersection(banned)
    manifest = dict(seed=42, exclusions=by_history, excluded_indices=banned,
                    invalid_indices=sorted(set(range(500)) - set(ix)),
                    stage1_natural_96=natural, stage1_interface_32=interface, timing=timing)
    m = RUN / "edu_split.json"
    write(m, manifest)
    for name, tag in ((TR, "TR"), (E, "E")):
        public = []
        for x in timing:
            row = sealed[name][x["idx"]]
            prefix = row["turns"][:2*x["move"] - 1]
            assert prefix[-1]["role"] == "student"
            public.append(dict(**x, turns=prefix, problem=row["problem"]))
        write(RUN / ("edu_prefix_" + tag + ".json"), public)
    # Kept away from the tutor/controller processes until all live work is complete.
    write(RUN / "edu_post_inputs.json",
          {x["idx"]: rows[x["idx"]]["extra_info"] for x in timing})
    return dict(manifest_sha256=sha_file(m), excluded=by_history, blocked_indices=banned,
                blocked_source_count=len(blocked), eligible_sources=len(eligible),
                reserve_natural=96, reserve_interface=32, timing=16,
                timing_move_counts=dict(Counter(x["move"] for x in timing)), overlap=0)


def prompt_pair(tokenizer, problem, transfer, turns):
    sys_msg = dict(role="system", content=PROMPTS["student_prompt"].format(problem=problem))
    base = [sys_msg]
    for turn in turns:
        if turn["role"] == "student":
            base.append(dict(role="assistant", content=turn["content"]))
        else:
            assert turn["role"] == "teacher"
            base.append(dict(role="user", content="(hidden)"))
    sentinel = [dict(role="teacher", content="MASK_INVARIANCE_CANARY")
                if t["role"] == "teacher" else t for t in turns]
    rendered = {}
    for kind, variant in (("same", ""), ("transfer", transfer)):
        final = (PROMPTS["student_final_transfer_prompt"].replace("{transfer_problem}", variant)
                 if variant else PROMPTS["student_final_prompt"])
        msgs = base + [dict(role="user", content=final)]
        assert msgs == eduardo.assessment(PROMPTS, problem, variant, turns)
        assert msgs == eduardo.assessment(PROMPTS, problem, variant, sentinel)
        text = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True,
                                             enable_thinking=False)
        if kind == "same":
            assert transfer not in text
        else:
            assert text.count(transfer) == 1
        rendered[kind] = (digest(text), len(tokenizer.encode(text, add_special_tokens=False)))
    assert rendered["same"][0] != rendered["transfer"][0]
    return rendered


def replay(arm, rows, seal, tok, cold):
    phase = SEAL_SHA.get(arm, "cold")
    path = BASE / phase
    meta = json.loads((path / "objective-metrics.json").read_text())
    rates = json.loads((path / "cell-rates.json").read_text())
    assert meta["student"] == Q and meta["phase"] == phase and meta["k"] == 16
    wanted = sorted(rows)[:252 if arm == E else 494]
    if arm == E:
        assert set(wanted) == set(range(253)) - {100}
    keys = [(i, k) for i in wanted for k in KIND]
    assert set(rates) == {f"{i}/{k}" for i, k in keys}
    with read_only(path / "grade-cache.sqlite") as db:
        grade = {h: (hits, malformed) for h, hits, malformed in
                 db.execute("SELECT digest,correct,malformed FROM grades")}
    assert len(grade) == len(keys)
    totals = {k: Counter() for k in KIND}
    truth = {}
    layout_missing = 0
    joined = set()
    with read_only(path / "attempts.sqlite") as db:
        it = iter(db.execute("SELECT idx,kind,draw,record FROM attempts ORDER BY idx,kind,draw"))
        for i in wanted:
            info = rows[i]["extra_info"]
            history = seal[i]["turns"] if seal else []
            pair = prompt_pair(tok, info["problem"], info["transfer_problem"], history)
            for k in KIND:
                count = totals[k]
                texts = []
                for d in range(16):
                    a, b, c, payload = next(it)
                    assert (a, b, c) == (i, k, d)
                    r = json.loads(payload)
                    assert r["draw"] == d
                    assert (r["prompt_sha256"], r["input_tokens"]) == pair[k]
                    assert 0 <= r["output_tokens"] <= 800
                    if "batch_cells" in r:
                        assert r["batch_cells"][r["batch_position"]] == [i, k]
                    else:
                        layout_missing += 1
                    assert "batch_seed" in r
                    count.update(draws=1, cap800=int(r["output_tokens"] == 800),
                                 out_tokens=r["output_tokens"], in_tokens=r["input_tokens"])
                    texts.append(r["text"])
                ans = info["answer" if k == "same" else "transfer_answer"]
                h = digest(json.dumps([ans, texts], ensure_ascii=False))
                good, malformed = grade[h]
                joined.add(h)
                assert rates[f"{i}/{k}"] == good / 16
                assert 0 <= good <= 16 and 0 <= malformed <= 16
                truth[i, k] = good
                count.update(correct=good, incorrect_format=malformed,
                             masked_turns_per_cell_sum=sum(t["role"] == "teacher" for t in history))
        assert next(it, None) is None
    assert joined == set(grade)
    result = {}
    for j, k in enumerate(KIND):
        counter = totals[k]
        assert (counter["correct"], counter["incorrect_format"]) == CONTROL[arm][j]
        assert meta["strata"]["all/" + k] == dict(cells=len(wanted), attempts=counter["draws"],
                                                   correct=counter["correct"],
                                                   incorrect_format=counter["incorrect_format"])
        exact = Fraction(counter["correct"], counter["draws"])
        gains, deltas, shifts = [], [], Counter()
        for i in wanted:
            p = truth[i, k]
            c = cold[i, k] if cold else p
            gains.append(Fraction(p - c, 16))
            deltas.append(Fraction(p - c, 16 - c if p > c else 16))
            shifts[f"{int(c >= 9)}{int(p >= 9)}"] += 1
        gain = sum(gains) / len(gains)
        delta = sum(deltas) / len(deltas)
        if cold:
            assert meta[k]["paired"] == len(wanted)
            assert abs(float(gain) - meta[k]["raw"]) < 1e-14
            assert abs(float(delta) - meta[k]["normalized"]) < 1e-14
        result[k] = dict(status="REPLAYED", n=len(wanted), **counter, raw=float(exact),
                         raw_exact=str(exact), gain=float(gain), gain_exact=str(gain),
                         delta=float(delta), delta_exact=str(delta), majority=dict(shifts),
                         prompt_digest_matches=counter["draws"], teacher_leaks=0, variant_mixups=0)
    details = dict(phase=phase, joined_grade_digests=len(joined), draws_without_batch_layout=layout_missing,
                   attempts_sha256=sha_file(path / "attempts.sqlite"),
                   grades_sha256=sha_file(path / "grade-cache.sqlite"))
    return result, details, truth


def main():
    start = time.monotonic()
    SUMMARY.mkdir(parents=True, exist_ok=True)
    rows = {r["source_index"]: r for r in eduardo.examples(PARQUET)}
    seals, turns = {}, {}
    for arm in (TR, E):
        f = SEALS / arm / "sealed.jsonl"
        assert sha_file(f) == SEAL_SHA[arm]
        data = {r["source_index"]: r for r in map(json.loads, f.read_text().splitlines())}
        assert set(data) == set(rows)
        seals[arm] = data
        calls = Counter()
        for i, record in data.items():
            assert record["source_sha256"] == rows[i]["source_sha256"]
            assert record["problem"] == rows[i]["extra_info"]["problem"]
            assert len(record["turns"]) <= 22
            assert len(record["turns"]) == len(record["calls"]) + 1
            assert rows[i]["extra_info"]["transfer_problem"] not in record["problem"]
            for j, call in enumerate(record["calls"]):
                role = call["role"]
                assert role == record["turns"][j + 1]["role"]
                assert role == ("student" if j % 2 else "teacher")
                cap = 500 if role == "student" else 4192
                assert call["out_tokens"] <= cap
                calls[role] += 1
                calls[role+"_capped"] += int(call["out_tokens"] == cap)
                calls[role+"_tokens"] += call["out_tokens"]
        turns[arm] = dict(calls, n=len(rows), ends=dict(Counter(r["end"] for r in data.values())))
    split = freeze(rows, seals)
    tokenizer = AutoTokenizer.from_pretrained(ROOT / "models" / Q, padding_side="left",
                                               local_files_only=True)
    arms, detail, cold = {}, {}, {}
    for name in ("Cold", TR, E):
        arms[name], detail[name], truth = replay(name, rows, seals.get(name), tokenizer, cold)
        if name == "Cold":
            cold = truth
    assert not (SEALS / Q / "sealed.jsonl").exists()
    inventory = sorted(p.parent.name for p in BASE.glob("*/attempts.sqlite"))
    assert inventory == sorted(["cold", *SEAL_SHA.values()])
    arms[Q] = {k: dict(status="UNAVAILABLE", expected_n=494,
                       reason="No stored Q-as-tutor seal, attempts or grade ledger. Q is the student.")
               for k in KIND}
    out = dict(arms=arms, replay=detail, expected_cells=8, verified_cells=6,
               ledger_inventory=inventory, student=Q, rollouts=turns, split=split,
               source_sha256=sha_file(PARQUET), status="BLOCKED_MISSING_Q_TUTOR",
               seconds=time.monotonic() - start)
    write(SUMMARY / "edu_cpu.json", out)
    print(json.dumps({k: out[k] for k in ("arms", "seconds", "status", "rollouts")}, indent=2))


if __name__ == "__main__":
    main()
