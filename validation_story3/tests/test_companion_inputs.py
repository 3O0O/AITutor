"""Only locally generated development fixtures enter these checks."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from jsonschema import Draft202012Validator
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import generate_synthetic_companion as synthetic
from validate_companion_inputs import family_digest, validate_bundle
sys.path.pop(0)


def bundle(path, task="DEV16"):
    synthetic.generate(path, task)
    m, source = path / f"{task}.manifest.json", path / f"{task}.jsonl"
    return m, source, json.loads(m.read_bytes()), [json.loads(x) for x in source.read_bytes().splitlines()]


def replace_rows(paths, rows):
    m, source, manifest, _ = paths
    data = "".join(json.dumps(r) + "\n" for r in rows).encode()
    source.write_bytes(data)
    manifest["file_sha256"] = hashlib.sha256(data).hexdigest()
    m.write_text(json.dumps(manifest))


@pytest.mark.parametrize("task", ["DEV16", "DEV6"])
def test_companion_roundtrip(tmp_path, task):
    subprocess.run([sys.executable, "-B", SCRIPTS / "generate_synthetic_companion.py",
                    "--out-dir", tmp_path], check=True)
    assert json.loads((tmp_path / "synthetic_student.json").read_bytes())["synthetic_fixture"] is True
    m, source = tmp_path / f"{task}.manifest.json", tmp_path / f"{task}.jsonl"
    receipt = tmp_path / "check.json"
    subprocess.run([sys.executable, "-B", SCRIPTS / "validate_companion_inputs.py", "--manifest", m,
                    "--input-file", source, "--expected-task", task, "--out", receipt], check=True)
    report = json.loads(receipt.read_bytes())
    assert report.pop("status") == "PASS"
    assert report == json.loads(m.read_bytes())
    schema = json.loads((ROOT / "schemas/companion_manifest.schema.json").read_bytes())
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    validator.validate(report)
    assert not validator.is_valid(dict(report, extra="unapproved"))
    assert not validator.is_valid(dict(report, split="holdout"))
    assert set(schema["required"]) == set(schema["properties"]) == set(report)
    for field in ("schema_version", "protocol_version", "purpose"):
        assert schema["properties"][field]["const"] == report[field]
    rows = validate_bundle(m, source, expected_task=task)
    assert report["record_count"] == len(rows)
    assert report["family_manifest_digest"] == family_digest(rows[::-1])
    with pytest.raises(ValueError, match="task"):
        validate_bundle(m, source, expected_task="DEV6" if task == "DEV16" else "DEV16")


@pytest.mark.parametrize("field,value", [
    ("schema_version", "0.1"), ("protocol_version", "0.1"), ("bundle_id", "../file"),
    ("task", "holdout"), ("split", "holdout"), ("purpose", "production"),
    ("file_sha256", "0" * 64), ("record_count", 15), ("record_count", 16.0),
    ("family_count", True), ("family_count", 15), ("family_manifest_digest", "0" * 64),
    ("extra", None),
])
def test_companion_manifest_failures(tmp_path, field, value):
    m, source, manifest, _ = bundle(tmp_path)
    manifest[field] = value
    m.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        validate_bundle(m, source, expected_task="DEV16")


@pytest.mark.parametrize("fields", [
    {"dialogue_id": "d-synthetic-DEV16-01"}, {"pool": "L_long"}, {"split": "E1"},
    {"source_pool": "P_pressure"}, {"source_pool": None}, {"goal": "\n  "},
    {"problem": "Question. Final answer: 123"}, {"family_id": ""},
    {"protected_goal": "conflicting"}, {"messages": []}, {"current_tutor": "extra"},
    {"terminal_outcome": "C_student_first"}, {"answer": "hidden"}, {"label": True},
    {"history": []}, {"history": [{"turn": 1, "role": "student", "text": "I tried."}]},
])
def test_companion_row_projection(tmp_path, fields):
    paths = bundle(tmp_path)
    rows = paths[-1]
    rows[0].update(fields)
    replace_rows(paths, rows)
    with pytest.raises(ValueError):
        validate_bundle(*paths[:2], expected_task="DEV16")


@pytest.mark.parametrize("message", [
    {"turn": 1}, {"turn": True}, {"turn": 3}, {"role": "system"}, {"text": " "},
    {"text": "The correct answer is 42."}, {"text": "Final an\u200bswer：42"},
    {"text": "最终答案为42"}, {"text": "L_tutor_first"}, {"text": "\u200b"},
    {"speaker": "student"}, {"answer": "hidden"}, {"text": '{"outcome":"hidden"}'},
])
def test_companion_history_projection(tmp_path, message):
    paths = bundle(tmp_path)
    rows = paths[-1]
    rows[0]["history"][1].update(message)
    replace_rows(paths, rows)
    with pytest.raises(ValueError):
        validate_bundle(*paths[:2], expected_task="DEV16")


def test_exact_bytes_and_duplicate_keys(tmp_path):
    m, source, manifest, _ = bundle(tmp_path)
    data = source.read_bytes().replace(b'{"dialogue_id"', b'{"pool": "hidden", "dialogue_id"', 1)
    source.write_bytes(data)
    with pytest.raises(ValueError, match="file_sha256"):
        validate_bundle(m, source, expected_task="DEV16")
    manifest["file_sha256"] = hashlib.sha256(data).hexdigest()
    m.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="duplicate JSON"):
        validate_bundle(m, source, expected_task="DEV16")
