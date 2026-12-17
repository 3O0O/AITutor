from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import ssl
from tempfile import TemporaryDirectory
import urllib.error
from unittest.mock import Mock

import pytest

from audit.v3_vceg.v3.gate1_v3 import transport_v3 as wire
from audit.v3_vceg.v3.gate1_v3.tests.test_transport_v3 import response


def setup(monkeypatch, endpoint, send):
    monkeypatch.setattr(wire, "_env", lambda _: ("transport-fixture-secret", endpoint))
    monkeypatch.setattr(wire.urllib.request, "build_opener", lambda *_: Mock(open=send))
    monkeypatch.setattr(wire.Transport, "_pace", lambda *_: None)


def ask(transport, key):
    return transport.ask(key, "gpt-5-mini", "Answer accurately.", {})


def test_shared_failover_is_durable_and_cache_keeps_original_identity(monkeypatch):
    endpoints = []

    def send(req, timeout):
        endpoints.append(req.full_url)
        assert wire.JSON_INSTRUCTION in json.loads(req.data)["messages"][0]["content"]
        if req.full_url == wire.PRIMARY:
            raise urllib.error.URLError(ssl.SSLEOFError())
        return response('{"accepted":true}')

    setup(monkeypatch, wire.PRIMARY, send)
    with TemporaryDirectory(dir=wire.HERE) as tmp:
        with closing(wire.Transport(Path(tmp))) as t, ThreadPoolExecutor(max_workers=4) as pool:
            assert all(pool.map(lambda i: ask(t, str(i))["accepted"], range(4)))
        with closing(wire.Transport(Path(tmp))) as t:
            assert ask(t, "0") == ask(t, "new") == {"accepted": True}
        assert endpoints == [wire.PRIMARY]*2 + [wire.ALTERNATE]*5
        with closing(sqlite3.connect(t.path)) as db:
            assert db.execute("SELECT endpoint,route_event FROM attempts WHERE endpoint='primary' ORDER BY id").fetchall() == [
                ("primary", "connect_failure_1"), ("primary", "failover_after_two")]
            assert db.execute("SELECT COUNT(*) FROM attempts WHERE status='valid'").fetchone() == (5,)


def test_intervening_http_response_resets_connect_streak(monkeypatch):
    endpoints = []
    def send(req, timeout):
        endpoints.append(req.full_url)
        if len(endpoints) in (1, 3):
            raise urllib.error.URLError(ConnectionRefusedError())
        return response('{"ok":true}')
    setup(monkeypatch, wire.PRIMARY, send)
    with TemporaryDirectory(dir=wire.HERE) as tmp, closing(wire.Transport(Path(tmp))) as t:
        assert ask(t, "one") == ask(t, "two") == {"ok": True}
    assert endpoints == [wire.PRIMARY]*4


@pytest.mark.parametrize("endpoint,exception,n", [
    (wire.PRIMARY, ssl.SSLCertVerificationError(), 1),
    ("https://test.invalid/v1/chat/completions", ConnectionRefusedError(), 4),
])
def test_certificate_failure_and_custom_endpoints_do_not_redirect(monkeypatch, endpoint, exception, n):
    endpoints = []
    def send(req, timeout):
        endpoints.append(req.full_url)
        raise urllib.error.URLError(exception)
    setup(monkeypatch, endpoint, send)
    with TemporaryDirectory(dir=wire.HERE) as tmp, closing(wire.Transport(Path(tmp))) as t:
        with pytest.raises(wire.TransportError):
            ask(t, "test")
    assert endpoints == [endpoint]*n


def test_http_access_denial_never_changes_provider_endpoint(monkeypatch):
    import io
    endpoints = []
    def send(req, timeout):
        endpoints.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b"Forbidden"))
    setup(monkeypatch, wire.PRIMARY, send)
    with TemporaryDirectory(dir=wire.HERE) as tmp, closing(wire.Transport(Path(tmp))) as t:
        with pytest.raises(wire.TransportError, match="HTTP 403"):
            ask(t, "test")
    assert endpoints == [wire.PRIMARY]


def test_all_archived_runs_are_readonly():
    from audit.v3_vceg.v3.gate1_v3.run_io import ARCHIVE, ARCHIVE_R2, SMOKE_R3, output_path
    for archive in (ARCHIVE, ARCHIVE_R2, SMOKE_R3):
        with pytest.raises(ValueError, match="writable"):
            output_path(archive / "releases.json")
