"""Offline canary selection, slice accounting, resume and queue discipline."""
import json
import os
import sqlite3
import subprocess
import sys
from types import SimpleNamespace

import pytest

from . import manifest, pilot128 as pilot, release


def test_canary_fixed_task_prefixes_in_manifest_order():
    rows = manifest.load_manifest()["rows"]
    records = {r["key"]: r for r in reversed(rows)}
    selected = pilot.canary_records(records)
    for task in ("scaffolding", "pedagogy"):
        assert [r for r in selected.values() if r["task"] == task] == [
            r for r in rows if r["task"] == task][:8]
    assert list(selected) == [r["key"] for r in rows if r["key"] in selected]
    assert len(selected) == 16
    with pytest.raises(ValueError):
        pilot.canary_records(selected)


def test_canary_commits_and_resumes_in_its_own_panel(monkeypatch, tmp_path):
    records = {item["key"]: dict(key=item["key"], text="  Original.\n", prompt_sha="c"*64)
               for item in manifest.load_manifest()["rows"]}
    monkeypatch.setattr(manifest, "load_direct", lambda root, model: records)
    monkeypatch.setattr(pilot, "pins", lambda root: dict(seed=42))
    monkeypatch.setattr(pilot, "load_handles", lambda *a, **kw: kw["deadline"])
    clock = SimpleNamespace(now=0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(pilot, "time", clock)
    out = tmp_path / ("d"*64)
    out.mkdir()
    work = out / "canary16"
    keys = pilot.canary_keys()
    seen = []

    def pair(row, handles, cache, run):
        assert cache.path == work / "public_specs.sqlite" and run == out.name
        i = keys.index(row["key"])
        seen.append(i)
        if len(seen) == 5:
            clock.now = handles  # in-flight row must be replayed on the next slice
        status = ("pass", "reject", "not_run", "pass")[i % 4]
        base = row["text"]
        reply = "  Check the subtotal.\n" if i % 4 == 0 else base
        receipt = None
        if reply != base:
            receipt = dict(cached_b_sha256=pilot.sha(base), candidate_sha256=pilot.sha(reply))
            receipt["receipt_sha256"] = pilot.digest(receipt)
        return (dict(key=row["key"], draft_model=pilot.GENERAL, run_sha256=run, prompt_sha=row["prompt_sha"],
                     family="open_domain", admitted=status == "pass", reason="edit" if reply != base else "keep",
                     rank=0, r_rank=0, b=base, r=base, vceg=reply, template=base,
                     receipt=receipt, template_receipt=None, f3_status=status),
                dict(cache_hits=0, cache_lookups=0, seconds=0.125))

    def execute(deadline):
        pilot.generate(tmp_path, out, pilot.GENERAL, deadline, canary16=True)
        return json.loads((work / "summary.json").read_bytes())

    monkeypatch.setattr(pilot, "paired", pair)
    empty = execute(0)
    assert empty["committed"] == 0 and empty["admission_rate"] is empty["f3_rejection_rate"] is None
    first = execute(1)
    assert first["committed"] == 4 and not first["complete"]
    report = execute(2)
    assert report == execute(3)
    assert seen == [*range(5), *range(4, 16)]
    assert report["committed"] == report["assigned"] == 16 and report["complete"]
    assert report["open_domain_admission_rate"] == report["admission_rate"] == .5
    assert report["f3_rejection_rate"] == 4 / 12 and report["f3_not_run"] == 4
    assert report["edited"] == 4 and report["edit_rate"] == .25 and report["edits_per_admission"] == .5
    edits = [json.loads(line) for line in (work / "edits.jsonl").read_text().splitlines()]
    assert [e["key"] for e in edits] == list(keys[::4])
    assert all(e["b"] == "  Original.\n" and e["vceg"] == "  Check the subtotal.\n" for e in edits)
    assert list(out.iterdir()) == [work]
    with sqlite3.connect(work / (pilot.GENERAL + ".sqlite")) as db:
        with pytest.raises(ValueError, match="invalid resume"):
            pilot.check_resume(db, records, pilot.GENERAL, out.name, dict(seed=42))


@pytest.mark.parametrize("occupied,arm", [(3, "canary16"), (2, "canary16"), (2, "qwen")])
def test_staged_submission_offline(tmp_path, occupied, arm):
    # Shell functions replace all scheduler contacts. The production hash check
    # is covered by test_pilot_release and the generated packet check below.
    release_dir = tmp_path / "wave18-releases" / ("a"*64)
    release_dir.mkdir(parents=True)
    interpreter = tmp_path / ".venv-vllm" / "bin" / "python"
    interpreter.parent.mkdir(parents=True)
    interpreter.symlink_to(sys.executable)
    script = (release.ROOT / "submit.sh").read_text().replace("root=" + release.PROJECT, 'root="$TEST_ROOT"')
    stubs = """
sha256sum() { if [[ "$2" == "-" ]]; then cat >/dev/null; fi; }
flock() { true; }
squeue() { printf "%s\\n" "$TEST_QUEUE"; }
sbatch() { printf "%s\\n" "$@" >> submitted; echo 1234; }
"""
    queue = "\n".join(f"{i+1}|other-{i}|PENDING" for i in range(occupied))
    result = subprocess.run(["bash", "-c", stubs + script, "submit.sh", arm], cwd=release_dir,
                            env=dict(os. environ, TEST_ROOT=str(tmp_path), TEST_QUEUE=queue),
                            text=True, capture_output=True, check=True)
    capture = release_dir / "submitted"
    if occupied == 3:
        assert "Deferred: 3 slots occupied" in result.stdout and not capture.exists()
    else:
        assert f"Submitted {arm} 1234" in result.stdout
        name = "wave18_canary16.sbatch" if arm == "canary16" else "wave18_pilot_qwen.sbatch"
        assert capture.read_text().splitlines()[-1] == name and name in release.SCRIPTS
        assert f"exec bash launch.sh {arm}" in (release.ROOT / name).read_text()
        assert "--canary16 --seconds 840" in (release.ROOT / "launch.sh").read_text()


def test_release_includes_all_slurm_entry_points():
    expected = {"wave18_canary16.sbatch", "wave18_pilot_qwen.sbatch",
                "wave18_pilot_tutorrl.sbatch", "wave18_pilot_score.sbatch"}
    assert {s for s in release.SCRIPTS if s.endswith(".sbatch")} == expected


def test_publish_denies_stale_or_missing_gate_before_remote_contact(monkeypatch, tmp_path):
    from . import open_domain_screen as screen

    def no_contact(*args, **kwargs):
        pytest.fail("preflight drift must prevent any remote calls")

    evidence = tmp_path / "evidence"
    gate = evidence / "v2"
    gate.mkdir(parents=True)
    (gate / "pytest.log").write_bytes(b"synthetic CPU test")
    (gate / "SHA256SUMS").write_bytes(b"synthetic digest table")
    build = release.sha((gate / "SHA256SUMS").read_bytes())
    monkeypatch.setattr(release, "ROOT", tmp_path)
    monkeypatch.setattr(release, "payload", lambda: (build, {"SHA256SUMS": (gate / "SHA256SUMS").read_bytes()}))
    monkeypatch.setattr(release, "code_hash", lambda: "fixture")
    monkeypatch.setattr(release.subprocess, "run", no_contact)
    (gate / "gate.json").write_text(json.dumps(dict(release_sha256=build, code_sha256="fixture",
        pytest_exit=0, passed=882, pytest_sha256=release.sha((gate / "pytest.log").read_bytes()))))
    report = dict(counts={"open_domain": 128}, rows=[{}] * 128)
    monkeypatch.setattr(screen, "pilot_screen", lambda: report)
    preflight = evidence / "public_screen_v2.json"
    preflight.write_text("{}")
    with pytest.raises(ValueError, match="eligibility"):
        release.publish(build)
    preflight.write_bytes(manifest.serialize(report))
    with pytest.raises(ValueError, match="local gate"):
        release.publish(build)


def test_canary_engine_deadline_does_not_return_partial_generation(monkeypatch):
    from contextlib import nullcontext
    from . import run

    clock = SimpleNamespace(now=0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(run, "time", clock)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(inference_mode=nullcontext))
    inputs = SimpleNamespace(shape=(1, 8), size=lambda _: 8)

    class TokenBatch(dict):
        input_ids = inputs

        def to(self, device):
            assert device == "cuda"
            return self

    def tokenizer(*args, **kwargs):
        return TokenBatch()
    tokenizer.pad_token_id = 0

    calls = []

    class StubOutput:
        def __getitem__(self, index):
            return None

    def generate(**options):
        calls.append(options)
        clock.now = 7
        return StubOutput()

    engine = run.Engine.__new__(run.Engine)
    engine.window = 128
    engine.tokenizer = tokenizer
    engine.model = SimpleNamespace(generate=generate)
    engine.deadline = 7
    for _ in range(2):
        with pytest.raises(TimeoutError, match="slice expired"):
            engine.generate(["public stem"], 100, [])
    assert len(calls) == 1 and calls[0]["max_time"] == 7


def test_arm_launch_paths_and_soft_limits(tmp_path):
    build = "e"*64
    release_dir = tmp_path / "wave18-releases" / build
    release_dir.mkdir(parents=True)
    script = (release.ROOT / "launch.sh").read_text().replace("root=" + release.PROJECT, 'root="$TEST_ROOT"')
    stubs = """
sha256sum() { if [[ "$2" == "-" ]]; then cat >/dev/null; fi; }
exec() {
    printf '%s\\n' "$HOME" "$HF_HOME" "$XDG_CACHE_HOME" "$TMPDIR" "$CUDA_CACHE_PATH" "$HF_HUB_CACHE" \\
                 "$TORCH_HOME" "$TRITON_CACHE_DIR" "$TORCHINDUCTOR_CACHE_DIR" "$SQLITE_TMPDIR" "$@"
    exit 0
}
"""
    for arm in ("canary16", "qwen", "tutorrl", "score"):
        result = subprocess.run(["bash", "-c", stubs + script, "launch.sh", arm], cwd=release_dir,
                                env=dict(os. environ, TEST_ROOT=str(tmp_path)), text=True,
                                capture_output=True, check=True)
        output = tmp_path / "wave18-runs" / build / arm
        lines = result.stdout.splitlines()
        assert all(path.startswith(str(output) + "/") and os.path.isdir(path) for path in lines[:10])
        assert lines[lines.index("--out")+1] == str(output)
        assert lines[-2:] == ["--seconds", "840" if arm in ("canary16", "score") else "3000"]
        if arm != "score":
            expected = pilot.TUTOR if arm == "tutorrl" else pilot.GENERAL
            assert lines[lines.index("--model")+1] == expected
            assert ("--canary16" in lines) == (arm == "canary16")


def test_independent_pilot_databases_deadlines_and_score_inputs(monkeypatch, tmp_path):
    from . import pilot_rm as rm

    out = tmp_path / "wave18-runs" / ("f"*64)
    for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE",
                 "HF_HUB_DISABLE_IMPLICIT_TOKEN"):
        monkeypatch.setenv(name, "1")
    records = {item["key"]: dict(key=item["key"], text="original", prompt_sha="c"*64,
                                  question="Q", history=[]) for item in manifest.load_manifest()["rows"]}
    scored = {k: dict(row, score_context=dict(question="Q", history=[], teacher="T", solution="A"))
              for k, row in records.items()}
    monkeypatch.setattr(manifest, "load_direct", lambda root, model: records)
    monkeypatch.setattr(manifest, "load_score_records", lambda root, model: scored)
    monkeypatch.setattr(pilot, "pins", lambda root: dict(seed=42))
    clock = SimpleNamespace(now=0)
    clock.monotonic = lambda: clock.now
    monkeypatch.setattr(pilot, "time", clock)

    def pair(row, handles, cache, run):
        model, deadline = handles
        assert cache.path == out / manifest.PANEL_DIR[model] / "public_specs.sqlite"
        assert run == out.name
        if clock.now == 0:
            assert deadline == 3000
            clock.now = 3000
            raise TimeoutError()
        base = row["text"]
        return (dict(key=row["key"], draft_model=model, run_sha256=run, prompt_sha=row["prompt_sha"],
                     admitted=False, reason="keep", rank=0, r_rank=0, b=base, r=base, vceg=base,
                     template=base, receipt=None, template_receipt=None),
                dict(cache_hits=0, cache_lookups=0, seconds=.5))

    monkeypatch.setattr(pilot, "paired", pair)
    monkeypatch.setattr(pilot, "load_handles", lambda root, model, pins, deadline: (model, deadline))
    for model, arm in manifest.PANEL_DIR.items():
        work = out / arm
        monkeypatch.setattr(sys, "argv", ["pilot128", "--root", str(tmp_path), "--out", str(work),
                                          "--model", model, "--seconds", "3000"])
        clock.now = 0
        pilot.main()
        with sqlite3.connect(work / (model + ".sqlite")) as db:
            assert db.execute("SELECT count(*) FROM rows").fetchone()[0] == 0
        pilot.main()
        assert (work / "inference.json").is_file()
        assert (work / "public_specs.sqlite").is_file()
    assert {p.name for p in out.iterdir()} == {"qwen", "tutorrl"}
    read = rm.read
    refs = dict.fromkeys([*records, *range(2954 - len(records))])
    monkeypatch.setattr(rm, "read", lambda path, sql, expected=None: refs if expected else read(path, sql))
    panels, _, _ = rm.inputs(tmp_path, out)
    assert all(len(panels[model]) == 128 for model in pilot.BACKBONES)
    (out / "tutorrl" / "inference.json").write_text("{}")
    with pytest.raises(ValueError, match="configurations differ"):
        rm.inputs(tmp_path, out)
