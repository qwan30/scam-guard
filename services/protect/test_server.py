from unittest.mock import Mock
from uuid import uuid4

import pytest

from services.protect.server import Wallet, RECIPIENTS


def reply(status, **body):
    response = Mock(status_code=status, headers={"ETag": '"2"'})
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
