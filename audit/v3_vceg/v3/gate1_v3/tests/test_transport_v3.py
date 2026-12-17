"""No-network regressions for wire formatting, metering and resumability."""
from contextlib import closing
import io
import json
import sqlite3
from tempfile import TemporaryDirectory
from unittest.mock import Mock

import pytest

from audit.v3_vceg.v3.gate1_v3 import transport_v3 as wire


class Reply(io.BytesIO):
    status = 200


def response(content):
    return Reply(wire.encoded({"model":"gpt-5-mini","id":"mock","choices":[
        {"finish_reason":"stop","message":{"content":content}}],
        "usage":{"prompt_tokens":11,"completion_tokens":9,"total_tokens":20}}))


def test_reopening_ledger_uses_one_metered_json_request(monkeypatch):
    monkeypatch.setattr(wire, "_env", lambda _p: ("test-only-placeholder", "https://test.invalid/v1/chat/completions"))
    opener = Mock()
    opener.open.return_value = response('{"accepted":true}')
    monkeypatch.setattr(wire.urllib.request, "build_opener", lambda *_: opener)
    with TemporaryDirectory(dir=wire.HERE) as tmp:
        from pathlib import Path
        for _ in range(2):
            transport = wire.Transport(Path(tmp))
            try:
                assert transport.ask("condition/episode/test","gpt-5-mini","Emit a decision.",{}) == {"accepted":True}
            finally:
                transport.close()
        assert opener.open.call_count == 1
        body = json.loads(opener.open.call_args.args[0].data)
        assert body["messages"][0]["content"].count("Return one JSON object.") == 1
        assert body["response_format"] == {"type":"json_object"} and body["reasoning_effort"] == "low"
        with closing(sqlite3.connect(transport.path)) as db:
            assert db.execute("SELECT status,http,total_tokens FROM attempts").fetchall() == [("valid",200,20)]


def test_credential_reflection_and_oracle_isolation(monkeypatch):
    marker = "unit-test-reflection-sentinel"
    monkeypatch.setattr(wire, "_env", lambda _p: (marker, "https://test.invalid/v1/chat/completions"))
    opener = Mock()
    opener.open.return_value = response(marker)
    monkeypatch.setattr(wire.urllib.request, "build_opener", lambda *_: opener)
    with TemporaryDirectory(dir=wire.HERE) as tmp:
        from pathlib import Path
        transport = wire.Transport(Path(tmp))
        with pytest.raises(ValueError,match="Oracle"):
            transport.ask("outcome_only/G0-001/formal","gpt-5-mini","",{"ref":{"target_official_components":[]}})
        with pytest.raises(wire.TransportError,match="invalid_provider"):
            transport.ask("condition/episode/transport","gpt-5-mini","",{})
        transport.close()
        assert opener.open.call_count == 1
        assert marker.encode() not in transport.path.read_bytes()
        with closing(sqlite3.connect(transport.path)) as db:
            assert db.execute("SELECT status,raw FROM attempts").fetchall() == [("invalid_provider",None)]


def test_malformed_compiler_completion_consumes_one_side_attempt_across_restarts(monkeypatch):
    from pathlib import Path
    monkeypatch.setattr(wire, "_env", lambda _p: ("test-only-placeholder", "https://test.invalid/v1/chat/completions"))
    opener = Mock()
    opener.open.return_value = response("not a JSON object")
    monkeypatch.setattr(wire.urllib.request, "build_opener", lambda *_: opener)
    with TemporaryDirectory(dir=wire.HERE) as tmp:
        for _ in range(2):
            transport = wire.Transport(Path(tmp))
            try:
                with pytest.raises(wire.InvalidModelReply, match="Compiler response"):
                    transport.ask("condition/episode/target/primary", "gpt-5-mini", "", {})
            finally:
                transport.close()
        assert opener.open.call_count == 1


def test_archive_cannot_be_a_write_destination():
    from audit.v3_vceg.v3.gate1_v3.run_io import ARCHIVE, output_path
    for path in (ARCHIVE, ARCHIVE/"report.json"):
        with pytest.raises(ValueError, match="writable"):
            output_path(path)
    with pytest.raises(ValueError, match="writable"):
        wire.Transport(ARCHIVE)
