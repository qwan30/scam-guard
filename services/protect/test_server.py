from unittest.mock import Mock
from uuid import uuid4

import pytest

from services.protect.server import Wallet, RECIPIENTS


def reply(http_status, **body):
    response = Mock(status_code=http_status, headers={"ETag": '"2"'})
    response.json.return_value = body
    return response


@pytest.mark.parametrize(
    "status,code,state",
    [
        (409, "REEVALUATION_REQUIRED", "RETRY_REQUIRED"),
        (410, "RESOURCE_EXPIRED", "EXPIRED"),
    ],
)
def test_stored_create_error_reads_original_without_repeat(status, code, state):
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    target = str(uuid4())
    stored = reply(200, transfer_id=target, state=state)
    wallet.core = Mock(
        side_effect=[
            reply(200, items=[{"account_id": str(uuid4())}]),
            reply(status, error_code=code, operation_ref=target),
            stored,
            stored,
        ]
    )
    result = wallet.perform(
        "create", {"recipient": next(iter(RECIPIENTS)), "amount": 1000}
    )
    assert result["transfer"]["state"] == state
    assert wallet.perform("open", {}) == result
    assert wallet.pending is None
    assert [call.args[0] for call in wallet.core.call_args_list] == [
        "/wallet/accounts",
        "/transfers",
        "/transfers/" + target,
        "/transfers/" + target,
    ]


@pytest.mark.parametrize("value", [123, True, None, {}, [], "bad-id"])
def test_invalid_notification_id_never_calls_core(value):
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    wallet.core = Mock()
    with pytest.raises(ValueError):
        wallet.perform("ack", {"action": "ack", "notification": value, "version": 1})
    wallet.core.assert_not_called()


def test_incident_retry_uses_original_transfer_and_key():
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    transfer, ref = str(uuid4()), str(uuid4())
    wallet.active = {"id": transfer}
    paid = reply(200, state="POSTED")
    receipt = reply(201, id=ref, status="RECEIVED")
    wallet.core = Mock(side_effect=[paid, TimeoutError(), paid, paid, receipt])
    request = {"id": transfer, "version": '"2"', "transfer_ids": [str(uuid4())]}
    with pytest.raises(TimeoutError):
        wallet.perform("incident-submit", request)
    assert wallet.perform("new", request)["incidentPending"]
    assert wallet.perform("incident-submit", request) == receipt.json()
    first, second = wallet.core.call_args_list[1::3]
    assert first == second
    assert first.args[0] == "/incidents"
    assert first.args[1][2] == {
        "transfer_ids": [transfer],
        "reason_code": "SUSPECTED_SCAM",
    }
    assert wallet.active["incident"] == ref
    assert wallet.pending is None


@pytest.mark.parametrize("state", ["HELD", "DENIED", "ALLOW_READY"])
def test_incident_requires_posted_transfer(state):
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    wallet.active = {"id": str(uuid4())}
    wallet.core = Mock(return_value=reply(200, state=state))
    data = {"id": wallet.active["id"], "version": '"2"'}
    assert wallet.perform("incident-submit", data) == {"error": "STATE_CONFLICT"}
    wallet.core.assert_called_once_with("/transfers/" + data["id"])


def test_incident_lookup_rejects_path_injection():
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    wallet.core = Mock()
    with pytest.raises(ValueError):
        wallet.perform("incident-read", {"incident": "../transfers"})
    wallet.core.assert_not_called()


def test_incident_history_refuses_mixed_revisions():
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    ref = str(uuid4())
    detail = reply(200, id=ref, version=2, status="TRIAGED")
    timeline = reply(200, items=[{"status": "RECEIVED"}])
    timeline.headers["ETag"] = '"1"'
    wallet.core = Mock(side_effect=[detail, timeline])
    assert wallet.perform("incident-read", {"incident": ref}) == {
        "error": "VERSION_CONFLICT"
    }
