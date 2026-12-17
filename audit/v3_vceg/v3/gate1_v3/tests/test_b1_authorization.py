from copy import deepcopy
import shutil

import pytest

from audit.v3_vceg.v3.gate1_v3 import b1_authorization as auth
from audit.v3_vceg.v3.gate1_v3.run_io import MICRO_R6, PROTOCOL, archive_inventory, output_path, read
from audit.v3_vceg.v3.gate1_v3.pipeline_v3 import inventory


def test_b1_authorizes_pinned_micro_and_repeatable_read_only_replay():
    before = archive_inventory(MICRO_R6)
    # The historical permission belongs to the exact B1 generation mechanism.
    b1_lock = read(MICRO_R6.parent / "full_v3" / "protocol_lock.json")
    authorization = auth.authorize_full_b1(b1_lock["inventory"])
    assert authorization["b1_pipeline_sha256"] == b1_lock["pipeline_sha256"]
    with pytest.raises(ValueError, match="Generation mechanism changed"):
        auth.authorize_full_b1(inventory(read(PROTOCOL)))
    assert authorization["distinct_offline_tests_passed"] == 382
    assert authorization["micro_r6_controls_passed"] == 6
    assert authorization["scope"] == {"outcome_only":40, "observed_work":12}
    assert authorization["micro_r6_metrics_sha256"] == auth.METRICS_SHA256
    assert archive_inventory(MICRO_R6) == before
    with pytest.raises(ValueError, match="writable"):
        output_path(MICRO_R6 / "requests.sqlite3")


@pytest.mark.parametrize("filename", ["micro_r6_metrics.json", "offline_tests.json"])
def test_b1_denies_modified_archived_authorization(monkeypatch, tmp_path, filename):
    for name in ("micro_r6_metrics.json", "offline_tests.json", "artifact_manifest.json"):
        shutil.copyfile(MICRO_R6 / name, tmp_path / name)
    with (tmp_path / filename).open("ab") as stream:
        stream.write(b" ")
    monkeypatch.setattr(auth,"MICRO_R6",tmp_path)
    with pytest.raises(ValueError, match="digest mismatch"):
        auth.authorize_full_b1({})


def test_r6_receipt_cannot_authorize_a_changed_model_or_rewriter():
    original = read(MICRO_R6 / "protocol_lock.json")["inventory"]
    changed = deepcopy(original)
    changed["policy"]["generation_model"] += "-changed"
    with pytest.raises(ValueError, match="policy or runtime"):
        auth._unchanged_generation(original, changed)
    changed = deepcopy(original)
    filename = next(k for k in changed["sources"] if k.endswith("/rewrite_gen_v3.py"))
    changed["sources"][filename] = "0"*64
    with pytest.raises(ValueError, match="Generation mechanism changed"):
        auth._unchanged_generation(original, changed)


def test_full_launcher_denies_unverified_receipt_before_opening_run(monkeypatch):
    from audit.v3_vceg.v3.gate1_v3 import pipeline_v3

    def unexpected_run(_):
        pytest.fail("Full run opened before checking R6 authorization")

    monkeypatch.setattr(auth, "METRICS_SHA256", "0" * 64)
    monkeypatch.setattr(pipeline_v3, "run_lock", unexpected_run)
    with pytest.raises(ValueError, match="digest mismatch"):
        pipeline_v3.run(cohort="full", skip_judges=True)
