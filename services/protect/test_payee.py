import secrets
from unittest.mock import Mock
from uuid import uuid4

import pytest
from requests import Timeout

from services.protect.server import Wallet, gateway
from services.protect.test_server import reply

URL = "https://127.0.0.1:8443/api/v1"


def test_lost_grant_restart_and_withdrawal(tmp_path):
    scope = dict(state_path=tmp_path / "wallet.db", state_key=secrets.token_bytes(32))
    with gateway(URL, "test", **scope) as server:
        wallet = server.wallet
        wallet.active = dict(id=str(uuid4()))
        target = dict(id=wallet.active["id"], version='"2"')
        wallet.core = Mock(return_value=reply(200, active=False))
        state = wallet.perform("payee-status", target)
        del wallet.core
        data = dict(target, generation=state["generation"], consent=True)
        wallet.session.request = Mock(
            side_effect=[reply(200, state="WARN_PENDING"), Timeout()]
        )
        with pytest.raises(Timeout):
            wallet.perform("payee-verify", data)
        grant = wallet.session.request.call_args.kwargs["headers"]["Idempotency-Key"]
    with gateway(URL, "test", **scope) as server:
        wallet = server.wallet
        wallet.core = Mock(
            side_effect=[
                Timeout(),
                reply(200, status="CANCELLED"),
                reply(200, active=False),
            ]
        )
        assert wallet.perform("payee-status", {})["active"]
        with pytest.raises(Timeout):
            wallet.perform("payee-withdraw", data)
        assert wallet.perform("payee-status", {})["status"] == "WITHDRAWN"
        assert wallet.core.call_args_list[1].args == (
            "/internal/protect/cancel-payee-grant",
            (grant, None, None),
        )
        assert wallet.perform("payee-verify", data)["error"] == "STALE_CHECK"
        assert wallet.core.call_count == 3


def test_payee_transfer_scope_and_recovery():
    w = Wallet(URL, "test")
    w.active = dict(id=str(uuid4()))
    target = dict(id=w.active["id"], version='"2"')
    w.core = Mock(return_value=reply(200, active=False))
    state = w.perform("payee-status", target)
    data = dict(target, generation=state["generation"], consent=True)
    w.core = Mock()
    for bad in (dict(consent=1), dict(id="other"), dict(generation=None)):
        assert w.perform("payee-verify", dict(data, **bad))["error"]
    w.pending = ("confirm", ())
    assert w.perform("payee-verify", data)["error"]
    w.core.assert_not_called()
    w.pending = None
    current = reply(200, state="ALLOW_READY")
    consent = str(uuid4())
    vid = str(uuid4())
    result = reply(
        200,
        id=vid,
        status="CLOSE_MATCH",
        expires_at="2030-01-01T00:00:00Z",
        method="MOCK_DIRECTORY",
    )
    w.core.side_effect = [
        current,
        reply(201, id=consent, status="ACTIVE"),
        Timeout(),
        current,
        reply(201, id=vid),
        result,
        reply(200, active=True, id=consent),
        reply(410, error_code="RESOURCE_EXPIRED"),
    ]
    with pytest.raises(Timeout):
        w.perform("payee-verify", data)
    first = w.core.call_args
    assert first.args[1][2] == dict(consent_id=consent, method="MOCK_DIRECTORY")
    assert w.perform("payee-verify", data)["status"] == "CLOSE_MATCH"
    assert w.core.call_args_list[-2] == first
    assert w.perform("payee-verify", data)["error"] == "STALE_CHECK"
    assert w.perform("payee-status", target)["status"] == "EXPIRED"
    assert w.completion is w.pending is None


@pytest.mark.parametrize("lost", [True, False])
def test_duplicate_grant_cannot_claim_other_consent_withdrawn(lost):
    w = Wallet(URL, "test")
    w.active = dict(id=str(uuid4()))
    original = str(uuid4())
    data = dict(
        id=w.active["id"], version='"2"', generation=w.payee["generation"], consent=True
    )
    responses = [reply(200, state="ALLOW_READY")]
    if lost:
        responses.extend([Timeout(), reply(200, status="CANCELLED")])
    else:
        responses.append(reply(409, error_code="STATE_CONFLICT"))
    w.core = Mock(
        side_effect=[
            *responses,
            reply(200, active=True, id=original),
            reply(200, status="WITHDRAWN"),
            reply(200, active=False),
        ]
    )
    if lost:
        with pytest.raises(Timeout):
            w.perform("payee-verify", data)
        result = w.perform("payee-withdraw", data)
    else:
        result = w.perform("payee-verify", data)
    assert (
        result["active"]
        and result["status"] == "EXISTING"
        and original not in str(result)
    )
    assert w.perform("payee-withdraw", data)["error"] == "STALE_CHECK"
    assert w.perform("payee-withdraw", result)["status"] == "WITHDRAWN"
    assert w.core.call_args_list[-2].args[0] == f"/consents/{original}/withdraw"
