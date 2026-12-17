"""A completed panel can be verified after a source-only correction."""
import pytest

from audit.v3_vceg.v3.gate1_v3.run_io import HERE, ROOT, sha
from audit.v3_vceg.v3.gate1_v3.verify_v3 import committed_inventory


def test_replay_requires_completed_run_and_committed_source_bytes(tmp_path):
    key = str((HERE / "formal_gen_v3.py").relative_to(ROOT))
    snapshot = tmp_path / "locked_sources" / "formal_gen_v3.py"
    old = {"sources":{key:sha(b"original")}, "libraries":{"solver":"1"}}
    current = {**old, "sources":{key:sha(b"revised")}}
    lock = {"inventory":old}
    assert committed_inventory(tmp_path,old,lock) == old
    with pytest.raises(ValueError,match="completed sealed"):
        committed_inventory(tmp_path,current,lock)
    for name in ("generation_manifest.json", "panel.json"):
        (tmp_path / name).write_text("{}")
    with pytest.raises(ValueError,match="Missing locked"):
        committed_inventory(tmp_path,current,lock)
    snapshot.parent.mkdir()
    snapshot.write_bytes(b"original")
    assert committed_inventory(tmp_path,current,lock) == old
    assert current["sources"][key] == sha(b"revised")
    with pytest.raises(ValueError,match="runtime mismatch"):
        committed_inventory(tmp_path,{**current,"libraries":{}},lock)
    snapshot.write_bytes(b"modified")
    with pytest.raises(ValueError,match="snapshot digest"):
        committed_inventory(tmp_path,current,lock)
