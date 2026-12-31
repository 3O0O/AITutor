"""Synthetic structural tests. No dataset, model, downloads, or historical access."""
from collections import Counter
import json
from pathlib import Path

import pytest

import prepare_shards_v7 as s


def letters(i):
    return "".join(chr(97+(i//(26**j))%26) for j in range(3))


def pair(i):
    return dict(problem="Count seeds for "+letters(i), transfer_problem="Count leaves for "+letters(i),
                answer="1", transfer_answer="2", pre_solve_rate=(i%7)/7)


def test_rank_strata_and_determinism():
    rows = [pair(i) for i in range(347)]
    chosen, report = s.select_a(rows, {})
    assert not report["excluded"]
    assert chosen == s.balanced(reversed(range(347)), rows)
    for n in (40, 80, 100, 160, 320):
        assert Counter(q for _, q in chosen[:n]) == {k: n//4 for k in range(1, 5)}
    assert len(set(i for i, q in chosen)) == 347
    for q in range(1, 4):
        assert max(rows[i]["pre_solve_rate"] for i, j in chosen if j == q) <= min(
            rows[i]["pre_solve_rate"] for i, j in chosen if j == q+1)


def test_source_or_target_and_five_view_conflicts():
    rows = [pair(i) for i in range(8)]
    bad = s.a.Block()
    bad.add(0, [])
    for i, key in enumerate(s.a.VIEWS, 1):
        digest = s.a.fingerprints(rows[i]["transfer_problem" if i%2 else "problem"])[i-1]
        bad.views[key].add(digest)
    rows[5]["transfer_answer"] = rows[5]["answer"]
    rows[6]["problem"] = rows[7]["transfer_problem"]
    chosen, report = s.select_a(rows, {"old": bad})
    assert len(chosen) == 1 and chosen[0][0] in {6, 7}
    assert all(report["excluded"]["historical_"+v] == 1 for v in ("id", *s.a.VIEWS))
    assert not any(report["overlap"]["old"].values())


def test_eedi_prefix_firewall():
    d = "1"
    idx, stems = {d: dict(problem_id="test")}, {d: "Add integers."}
    seq = [("tutor", "How?"), ("student", "I add 3."), ("student", "And 2."), ("tutor", "private")]
    def make(messages):
        return s.eedi_candidate(idx, {d: messages}, stems, set(), d)
    row = make(seq)
    assert row["online_context"]["dialogue_prefix"][-1] == dict(role="student", content="I add 3.\nAnd 2.")
    assert "private" not in s.a.dump(row)
    assert make(seq[:-1]) is None
    assert make([("tutor", ""), *seq[1:]]) is None
    assert make([seq[0], ("student", "Use the screen"), seq[-1]]) is None
    assert s.eedi_candidate(idx, {d: seq}, stems, {d}, d) is None
    for text in ("", "A diagram", "Which is right?"):
        stems[d] = text
        assert make(seq) is None


def case(src, i):
    ctx = dict(problem_text="Task "+src+letters(i),
               dialogue_prefix=[dict(role="student", content="A complete turn")])
    return dict(cutpoint_id=f"{src}:{i}:3", source_dataset=src, problem_id=src+str(i),
                online_context=ctx, **ctx)


def cases(n):
    return {src: {i: case(src, i) for i in range(n if src == "eedi" else 16)}
            for src in s.SOURCES}


def test_eedi_disjoint_ids_prefixes_templates_and_nested_subset():
    candidates = cases(121)
    source = candidates["eedi"]
    source[1]["problem_id"] = source[2]["problem_id"]
    source[3]["problem_text"] = "Find 12"
    source[4]["problem_text"] = "Find 14"
    indices, report = s.select_b(candidates, [case("eedi", 5)], {})
    assert len(indices["eedi"]) == 118
    assert not ({1, 2} <= set(indices["eedi"]) or {3, 4} <= set(indices["eedi"]))
    assert 5 not in indices["eedi"]
    assert sum(report["excluded_dialogues"].values()) == 3


def test_shards_stage_assignments_and_dual_tutor_cost():
    rows = [pair(i) for i in range(347)]
    a, seen = s.materialize_a(rows, s.balanced(range(len(rows)), rows))
    assert all(set(r["online_input"]) == {"family_id", "problem"} for r in a)
    assert [r["rank"] for r in a if r["diagnostic"]] == list(range(1, 81))
    candidates = cases(240)
    order_b, _ = s.select_b(candidates, [], {})
    b, cross = s.materialize_b(candidates, order_b, seen)
    assert not any(cross.values())
    outputs, shards, stage2 = s.package(a, b, order_b)
    assert all(spec["sha256"] == s.a.sha(outputs[spec["file"]])
               for spec in [*shards.values(), *stage2.values()])
    assert all(shards["TB"+str(i)]["count"] == 68 for i in range(1, 5))
    assert all(shards["S"+str(i)]["count"] == 40 for i in range(1, 9))
    assert shards["S9"]["stage"] == 2 and shards["S9"]["count"] == 27
    assert stage2["Repair160"]["arms"] == dict.fromkeys(s.REPAIR, 160)
    assert stage2["Nemo80"]["arms"] == dict.fromkeys(s.CORE, 80)
    assert stage2["Repeat40"]["indices"] == shards["S1"]["indices"]
    for track, expected in (("A", 4240), ("B", 4608)):
        assert 2*sum(sum(sh["arms"].values()) for sh in shards.values()
                     if sh["stage"] == 1 and sh["track"] == track) == expected
    raw = s.registry_bytes(dict(shards=shards, stage2=stage2))
    for deny in ("problem", "answer", "family_id", "dialogue_id", "cutpoint_id"):
        assert deny.encode() not in raw


def test_atomic_drift_refusal_and_preliminary_guard(tmp_path):
    path = tmp_path/"shards/S1.jsonl"
    data = s.lines([dict(rank=1)])
    s.install(path, data)
    s.install(path, data, verify=True)
    assert path.stat().st_mode & 0o077 == 0
    with pytest.raises(ValueError):
        s.install(path, b"changed")
    assert path.read_bytes() == data
    spec = dict(file="shards/S1.jsonl", count=1, indices=[0], sha256=s.a.sha(data))
    reg = dict(seed=s.SEED, verified=False, shards=dict(S1=spec), stage2={})
    with pytest.raises(ValueError, match="status"):
        s.verify_outputs(tmp_path, reg)
    s.verify_outputs(tmp_path, reg, True)
    path.write_bytes(b"bad")
    with pytest.raises(ValueError, match="Digest"):
        s.verify_outputs(tmp_path, reg, True)


@pytest.mark.parametrize("dest", ["registry", "tests", "private/../registry", "runs/link"])
def test_reject_public_or_linked_outputs(monkeypatch, tmp_path, dest):
    monkeypatch.setattr(s, "HOME", tmp_path)
    (tmp_path/"runs").mkdir()
    (tmp_path/"runs/link").symlink_to(tmp_path/"registry", target_is_directory=True)
    with pytest.raises(ValueError, match="remain"):
        s.run(tmp_path/dest, download=True)
    assert not (tmp_path/"registry").exists()
