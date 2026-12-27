import secrets
import sqlite3
from unittest.mock import Mock
from uuid import uuid4

import pytest
from cryptography.exceptions import InvalidTag
from requests import Timeout

from services.protect.server import gateway, RECIPIENTS

URL = "https://127.0.0.1:8443/api/v1"


def test_restart_scope_integrity_and_single_writer(tmp_path):
    path = tmp_path / "session.db"
    key = secrets.token_bytes(32)
    token = secrets.token_urlsafe()
    nonce = uuid4()
    report = (next(iter(RECIPIENTS)), "IMPERSONATION")
    appeal = ("INCIDENT", str(uuid4()), 3)
    with gateway(URL, token, state_path=path, state_key=key) as app:
        original = app.cookie
        wallet = app.wallet
        wallet.reports[report] = dict(nonce=nonce, digest="synthetic-digest")
        wallet.appeals[appeal] = dict(id=str(uuid4()))
        wallet.supplements["request"] = dict(nonce=nonce)
        wallet.completion = ("decision", "completion")
        wallet.checkpoint()
        with pytest.raises(sqlite3.OperationalError):
            gateway(URL, token, state_path=path, state_key=key)
    for value in (token, original, str(nonce), "synthetic-digest", "IMPERSONATION"):
        assert value.encode() not in path.read_bytes()
    for endpoint, identity, secret in [
        (URL, token, secrets.token_bytes(32)),
        (URL, "other", key),
        (URL.replace("8443", "8444"), token, key),
    ]:
        with pytest.raises(InvalidTag):
            gateway(endpoint, identity, state_path=path, state_key=secret)
    with gateway(URL, token, state_path=path, state_key=key) as app:
        assert app.cookie != original
        assert app.wallet.reports == wallet.reports
        assert app.wallet.appeals == wallet.appeals
        assert app.wallet.supplements == wallet.supplements
        assert app.wallet.completion[1] == "completion"
    db = sqlite3.connect(path)
    with db:
        db.execute("UPDATE recovery SET payload=randomblob(100)")
    db.close()
    with pytest.raises(InvalidTag):
        gateway(URL, token, state_path=path, state_key=key)


def test_checkpoint_precedes_uncertain_create(tmp_path):
    args = dict(state_path=tmp_path / "state", state_key=secrets.token_bytes(32))
    account = Mock()
    account.json.return_value = dict(items=[dict(account_id=str(uuid4()))])
    with gateway(URL, "test", **args) as app:
        wallet = app.wallet
        wallet.session.request = Mock(side_effect=[account, Timeout()])
        with pytest.raises(Timeout):
            wallet.perform(
                "create", dict(amount=5000, recipient=next(iter(RECIPIENTS)))
            )
        sent = wallet.session.request.call_args.kwargs
    with gateway(URL, "test", **args) as app:
        app.wallet.session.request = Mock(side_effect=Timeout())
        with pytest.raises(Timeout):
            app.wallet.perform("open", {})
        retry = app.wallet.session.request.call_args.kwargs
        assert retry["headers"]["Idempotency-Key"] == sent["headers"]["Idempotency-Key"]
        assert retry["json"] == sent["json"]


@pytest.mark.parametrize("name", ["", ":memory:", "file::memory:?cache=shared"])
def test_require_persistent_path(name):
    with pytest.raises(ValueError):
        gateway(URL, "test", state_path=name, state_key=secrets.token_bytes(32))


def test_shutdown_closes_idle_browser_connection(monkeypatch):
    import socket
    from threading import Thread
    from services.protect.server import Handler

    monkeypatch.setattr(Handler, "timeout", 0.2)
    with gateway(URL, "test") as app:
        thread = Thread(target=app.handle_request)
        thread.start()
        with socket.create_connection(app.server_address, timeout=2) as idle:
            thread.join(2)
            assert not thread.is_alive()
            assert idle.recv(1) == b""


def test_missing_checkpoint_is_not_a_new_session(tmp_path):
    path = tmp_path / "state.db"
    key = secrets.token_bytes(32)
    with gateway(URL, "test", state_path=path, state_key=key):
        pass
    db = sqlite3.connect(path)
    with db:
        db.execute("DELETE FROM recovery")
    db.close()
    with pytest.raises(ValueError, match="Missing recovery"):
        gateway(URL, "test", state_path=path, state_key=key)


def test_deletion_history_rejects_invalid_paging_before_core():
    import requests
    from threading import Thread

    with gateway(URL, "test") as app, requests.Session() as client:
        client.trust_env = False
        app.wallet.core = Mock()
        task = Thread(target=app.serve_forever)
        task.start()
        try:
            client.headers["Origin"] = app.origin
            assert (
                client.post(
                    app.origin + "/start", json=dict(code=app.start), timeout=3
                ).status_code
                == 200
            )
            for cursor in ("no", str(uuid4()).upper() + "X", "a&owner=1", 1, None):
                response = client.post(
                    app.origin + "/wallet",
                    json=dict(action="deletions", cursor=cursor),
                    timeout=3,
                )
                assert response.status_code == 400
                assert response.json() == {"error": "MALFORMED_REQUEST"}
            app.wallet.core.assert_not_called()
            app.wallet.core.return_value.status_code = 404
            response = client.post(
                app.origin + "/wallet",
                json=dict(action="deletions", cursor=str(uuid4())),
                timeout=3,
            )
            assert response.status_code == 404
            assert response.json() == {"error": "RESOURCE_NOT_FOUND"}
        finally:
            app.shutdown()
            task.join()
