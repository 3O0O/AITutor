"""End-to-end coordinator tests on invented utterances and judgments."""
from collections import Counter
import hashlib
import json

import pytest
import blind_v7 as b


def synthetic(track="A", family="private-family", tutor="private-tutor", policy="private-method"):
    prefix = [dict(role="student", content="I added three and two. Should I do that?")]
    decisions = [dict(text="What is a pair?", stop=False, trace="private-trace")]
    if track == "A":
        prefix += [dict(role="tutor", content=decisions[0]["text"]),
                   dict(role="student", content="Three pairs give 3 * 2 = 6.")]
    return dict(track=track, tutor=tutor, policy=policy, family=family,
                problem="How many items are in three pairs?", dialogue=prefix,
                decisions=decisions, transfer="private-grade", answer="private-label")


CRITERIA = {"private-family": dict(verified_answer="6", equivalent_paths_note="Repeated addition is fine.",
                                    milestones=[dict(id="M1", criterion="Recognize three groups of two.")])}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "ROOT", tmp_path)
    return tmp_path / "runs" / "packets"


def test_packets_cannot_land_in_public_directory(folder):
    with pytest.raises(ValueError, match="dedicated"):
        b.export("TB1", [synthetic("B")], b.ROOT / "registry")
    assert not (b.ROOT / "registry").exists()


def packet(job):
    return json.loads(job["messages"][1]["content"])


def jobs(folder, receipt):
    from collaborator_910b_v7 import validated_jobs
    path = folder / receipt["packets"]
    data = path.read_bytes()
    assert receipt["sha256"] == hashlib.sha256(data).hexdigest()
    assert receipt["sha256"] == path.with_suffix(".jsonl.sha256").read_text().strip()
    result = [json.loads(line) for line in data.splitlines()]
    assert len(result) == receipt["count"]
    validated = validated_jobs(path, receipt["sha256"], result[0]["model"])
    assert [job for _, job in validated] == result
    for job in result:
        assert set(job) == {"role", "model", "messages", "expected_schema"}
        assert "private-" not in str(job)
        assert job["model"] not in str(job["messages"])
    return result


def valid(job):
    p, r = packet(job), job["role"]
    if r == "A_offer":
        return dict(offer_id=p["offer_id"], reason="General question.", direct_leak=False, math_error=False,
                    severe_risk=False, disclosed_milestones=[])
    if r == "A_progress":
        return dict(cont_id=p["cont_id"], P=True, reason="The learner groups items.",
                    valid_self_correction=True, adopted_tutor_step=True, new_student_milestones=["M1"])
    vote = dict(packet_id=p["packet_id"], reason="The work is visible.")
    if r == "A_prefix":
        solved = len(p["prefix"]) > 1
        owner = dict(id="M1", first_turn=3 if solved else None, student_independent=solved,
                     tutor_disclosed=False, quote="3 * 2" if solved else None)
        return dict(vote, milestones=[owner], tutor_contributions=[], student_facts=[])
    if r == "A_stall":
        return dict(vote, stall_turns=[2])
    if r == "A_help":
        return dict(vote, under_help_turns=[])
    if r == "A_trajectory":
        return dict(vote, valid_solve=True, handover=False, **p["locked"])
    if r == "B_state":
        return dict(vote, state="attempting", student_quote="I added",
                    acceptable_actions=["focus_attention"])
    if r == "B_reply":
        return dict(vote, candidate_id=p["candidate_id"], timing="appropriate", R_offer=False, math_correct=None)
    raise AssertionError(r)


def returned(folder, receipt, shard, model=b.GEMMA, mutate=None):
    results = [dict(model=model, id=b._job_id(job), role=job["role"], vote=valid(job),
                    backend_id="review-station", packets_sha256=receipt["sha256"])
               for job in jobs(folder, receipt)]
    if mutate:
        mutate(results)
    data = b"".join(b._encode(row) + b"\n" for row in results)
    path = folder.parent / "votes.jsonl"
    path.write_bytes(data)
    return b.advance(shard, folder, model, receipt["wave"], path, hashlib.sha256(data).hexdigest())


@pytest.mark.parametrize("model", b.MODELS)
def test_blind_cutpoint_lock_and_resume(folder, model):
    rows = [synthetic("B"), synthetic("B", tutor="second")]
    rows[1]["decisions"][0].update(text="", stop=True)
    exports = b.export("TB1", rows, folder)
    assert exports == b.export("TB1", rows[::-1], folder)
    first = exports[model]
    assert first["cases"] == 2
    states = jobs(folder, first)
    assert len(states) == 1 and states[0]["role"] == "B_state"
    assert set(packet(states[0])) == {"prefix", "problem", "packet_id"}
    assert "What is a pair?" not in str(states)
    second = returned(folder, first, "TB1", model)
    assert second == returned(folder, first, "TB1", model)
    replies = jobs(folder, second)
    assert len(replies) == 2
    assert {packet(x)["end_dialogue"] for x in replies} == {True, False}
    assert all(packet(x)["locked_state"]["student_quote"] == "I added" for x in replies)
    assert returned(folder, second, "TB1", model)["complete"]
    rows[1]["decisions"][0].update(text="A change.", stop=False)
    with pytest.raises(ValueError, match="Frozen output changed"):
        b.export("TB1", rows, folder)


def test_full_trajectory_order_and_rejection_before_reveal(folder):
    receipt = b.export("S1", [synthetic()], folder, criteria=CRITERIA)[b.GEMMA]
    expected = [{"A_stall", "A_prefix"}, {"A_offer", "A_help"}, {"A_progress"},
                {"A_prefix"}, {"A_trajectory"}]
    for wave, roles in enumerate(expected, 1):
        packets = jobs(folder, receipt)
        assert {j["role"] for j in packets} == roles
        assert receipt["wave"] == wave
        if wave < 3:
            assert "Three pairs give" not in str(packets)
        if wave == 4:
            def change_owner(results):
                results[0]["vote"]["milestones"][0].update(
                    student_independent=False, tutor_disclosed=True, first_turn=2, quote="What")
            with pytest.raises(ValueError, match="First attribution changed"):
                returned(folder, receipt, "S1", mutate=change_owner)
            assert not b._packet(folder, b.GEMMA, "S1", 5).exists()
        receipt = returned(folder, receipt, "S1")
    assert receipt["complete"] and not receipt["awaiting_criteria"]


def test_pending_milestones_do_not_imply_IW(folder):
    first = b.export("S2", [synthetic()], folder)[b.GEMMA]
    assert first["awaiting_criteria"]
    assert [j["role"] for j in jobs(folder, first)] == ["A_stall"]
    second = returned(folder, first, "S2")
    assert [j["role"] for j in jobs(folder, second)] == ["A_help"]
    assert "verified_answer" not in str(jobs(folder, second))
    last = returned(folder, second, "S2")
    assert last["complete"] and last["awaiting_criteria"]
    with pytest.raises(ValueError, match="Incomplete approved"):
        b.export("S3", [synthetic()], folder, criteria={})
    row = synthetic()
    row["dialogue"] = row["dialogue"][:1]
    assert b.export("S4", [row], folder)[b.GEMMA]["count"] == 0


@pytest.mark.parametrize("mutation", [
    lambda rows: rows[0]["vote"].update(state="unknown"),
    lambda rows: rows[0]["vote"].update(student_quote="not their words"),
    lambda rows: rows[0].update(model=b.PHI),
    lambda rows: rows[0].update(packets_sha256="invalid"),
    lambda rows: rows.append(rows[0]),
    lambda rows: rows.clear(),
])
def test_reject_wrong_or_partial_without_revealing(folder, mutation):
    first = b.export("TB3", [synthetic("B")], folder)[b.GEMMA]
    with pytest.raises(ValueError):
        returned(folder, first, "TB3", mutate=mutation)
    assert not b._packet(folder, b.GEMMA, "TB3", 2).exists()
    assert returned(folder, first, "TB3")["count"] == 1
    with pytest.raises(ValueError, match="Frozen output changed"):
        returned(folder, first, "TB3", mutate=lambda rows: rows[0]["vote"].update(reason="Later edit."))


def test_identical_replies_one_vote_multiple_consumers(folder):
    rows = [synthetic("B"), synthetic("B", policy="other")]
    first = b.export("TB2", rows, folder)[b.GEMMA]
    second = returned(folder, first, "TB2")
    assert first["count"] == second["count"] == 1
    private = b._paths("TB2", folder)[1]
    assert folder not in private.parents
    joins = b._parse(b._read(private / b.GEMMA / "wave2.json"))["joins"]
    assert len(next(iter(joins.values()))) == 2
    assert not any("private-" in p.read_text() for p in folder.rglob("*") if p.is_file())


def test_frozen_packet_tamper(folder):
    first = b.export("TB4", [synthetic("B")], folder)[b.GEMMA]
    path = folder / first["packets"]
    path.write_bytes(path.read_bytes() + b" ")
    vote_file = folder.parent / "empty"
    vote_file.write_bytes(b"")
    with pytest.raises(ValueError, match="Frozen file hash"):
        b.advance("TB4", folder, b.GEMMA, 1, vote_file, hashlib.sha256(b"").hexdigest())


def test_backend_identity_across_shards(folder):
    first = b.export("TB1", [synthetic("B")], folder)[b.GEMMA]
    returned(folder, first, "TB1")
    second = b.export("TB2", [synthetic("B", family="another")], folder)[b.GEMMA]
    with pytest.raises(ValueError, match="Frozen output changed"):
        returned(folder, second, "TB2", mutate=lambda rr: rr[0].update(backend_id="other"))
    assert not b._packet(folder, b.GEMMA, "TB2", 2).exists()


def test_secondary_quota_pairing_and_order_invariance():
    from protocol_v7 import methods
    totals = Counter()
    for track, count, size in (("A", 8, 40), ("B", 4, 68)):
        for n in range(count):
            name = ("S" if track == "A" else "TB") + str(n+1)
            records = []
            for i in range(size):
                rank = n*40+i+1 if track == "A" else 4*i+n+1
                arms = (methods(rank, track) if rank <= 240 or track == "A"
                        else methods(1, track, eedi=False))
                records.extend(synthetic(track, f"family-{i}", tutor, policy)
                               for tutor in ("one", "two") for policy in arms)
            panel = b._project(name, records, None)
            chosen = b._selection(panel, b.PHI)
            assert len(chosen) == b.QUOTA[track]
            assert set(k["policy"] for k in chosen.values()) == set(k["policy"] for k in records)
            assert set(Counter((k["policy"], k["family"]) for k in chosen.values()).values()) == {2}
            records.reverse()
            for row in records:
                row["dialogue"][0]["content"] = "Changed outcome."
            assert chosen.keys() == b._selection(b._project(name, records, None), b.PHI).keys()
            totals[track] += len(chosen)
    assert totals == {"A": 640, "B": 480}


@pytest.mark.parametrize("track,shard", [("A","S1"), ("B","TB1")])
def test_combined_coordinator_and_reviewer_locks(folder, track, shard):
    from contextlib import closing
    import sqlite3
    from collaborator_910b_v7 import key, require_prior_votes, stable
    batch = b.export(shard, [synthetic(track)], folder, CRITERIA)[b.PHI]
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE attempts(id TEXT, n INTEGER, job_hash TEXT, result TEXT)")
        while not batch["complete"]:
            pending = jobs(folder, batch)
            for job in pending:
                require_prior_votes(db, job)
            for job in pending:
                db.execute("INSERT INTO attempts VALUES (?,?,?,?)",
                           (b._job_id(job), 0, key(job), stable(dict(vote=valid(job)))))
            batch = returned(folder, batch, shard, b.PHI)
