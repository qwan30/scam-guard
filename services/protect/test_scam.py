import base64
import secrets
from unittest.mock import Mock
from uuid import uuid4

import pytest
from requests import Timeout

from services.protect.server import Wallet, gateway
from services.protect.test_server import reply

URL = "https://127.0.0.1:8443/api/v1"
TEXT = "synthetic CANARY-941 OTP"
IMAGE = dict(
    media="image/jpeg", content=base64.b64encode(b"\xff\xd8\xffsynthetic").decode()
)


def command(wallet, **kwargs):
    state = wallet.perform("check-status", {})
    return dict(generation=state["generation"], consent=True, **kwargs)


@pytest.mark.parametrize(
    "payload",
    [
        {},
        dict(text="   "),
        dict(text=5),
        dict(text="x" * 4097),
        dict(text="ok", media="image/png"),
        dict(text="ok", content="invalid"),
        dict(text="ok", consent=1),
        dict(text="ok", consent=False),
    ],
)
def test_invalid_does_not_create_consent(payload):
    wallet = Wallet(URL, "test")
    wallet.core = Mock()
    data = command(wallet)
    data.update(payload)
    assert wallet.perform("check-submit", data)["error"] == "INVALID_CHECK"
    assert wallet.perform("check-status", {})["status"] == "EMPTY"
    wallet.core.assert_not_called()


def test_replay_after_lost_response_and_restart(tmp_path):
    scope = dict(state_path=tmp_path / "session", state_key=secrets.token_bytes(32))
    receipt = str(uuid4())
    with gateway(URL, "test", **scope) as app:
        w = app.wallet
        w.session.request = Mock(side_effect=[reply(201, id=str(uuid4())), Timeout()])
        data = command(w, text=TEXT)
        with pytest.raises(Timeout):
            w.perform("check-submit", data)
        original = w.session.request.call_args.kwargs["headers"]["Idempotency-Key"]
    with gateway(URL, "test", **scope) as app:
        w = app.wallet
        assert TEXT not in repr(w.scam)
        w.session.request = Mock(
            side_effect=[
                reply(202, id=receipt),
                reply(200, id=receipt, status="QUEUED", version=1),
            ]
        )
        assert w.perform("check-status", {})["status"] == "RETRY"
        assert (
            w.perform("check-submit", dict(data, text="different"))["error"]
            == "FILE_MISMATCH"
        )
        assert w.perform("check-submit", data)["status"] == "QUEUED"
        assert (
            w.session.request.call_args_list[0].kwargs["headers"]["Idempotency-Key"]
            == original
        )


def test_withdraw_before_grant_response_blocks_stale_tab():
    w = Wallet(URL, "test")
    data = command(w, text=TEXT)
    gen = dict(generation=data["generation"])
    w.core = Mock(side_effect=[Timeout(), Timeout(), reply(200)])
    with pytest.raises(Timeout):
        w.perform("check-submit", data)
    with pytest.raises(Timeout):
        w.perform("check-withdraw", gen)
    assert w.perform("check-status", {})["status"] == "WITHDRAWN"
    assert w.core.call_args.args[0] == "/internal/protect/cancel-evidence-grant"
    assert w.perform("check-new", gen)["generation"] != gen["generation"]
    assert w.perform("check-submit", data)["error"] == "STALE_CHECK"
    assert w.core.call_count == 3


def test_image_waits_for_ocr_and_requires_same_text():
    w = Wallet(URL, "test")
    data = command(w, text=TEXT, **IMAGE)

    def upload(item, *args):
        item.update(consent=str(uuid4()), eid=str(uuid4()), submitted=True)

    w.store_image = Mock(side_effect=upload)
    jid = str(uuid4())
    w.core = Mock(
        side_effect=[
            reply(200, status="PROCESSING"),
            reply(200, status="READY"),
            reply(200, status="READY"),
            reply(202, id=jid),
            reply(200, id=jid, status="QUEUED", version=1),
        ]
    )
    assert w.perform("check-submit", data)["status"] == "SCANNING"
    assert TEXT not in repr(w.scam) and IMAGE["content"] not in repr(w.scam)
    assert w.perform("check-status", {})["status"] == "RETRY"
    assert (
        w.perform(
            "check-status", dict(generation=data["generation"], text="different")
        )["error"]
        == "FILE_MISMATCH"
    )
    assert (
        w.perform("check-status", dict(generation=data["generation"], text=TEXT))[
            "status"
        ]
        == "QUEUED"
    )
    assert w.core.call_args_list[-2].args[1][2]["evidence_ids"] == [w.scam["eid"]]


def test_cancel_rereads_latest_and_lost_response():
    w = Wallet(URL, "test")
    data = command(w, text=TEXT)
    jid = str(uuid4())
    w.core = Mock(
        side_effect=[
            reply(201, id=str(uuid4())),
            reply(202, id=jid),
            reply(200, id=jid, status="QUEUED", version=1),
            reply(200, id=jid, status="PROCESSING", version=2),
            Timeout(),
            reply(200, id=jid, status="CANCELLED", version=3),
        ]
    )
    assert w.perform("check-submit", data)["status"] == "QUEUED"
    with pytest.raises(Timeout):
        w.perform("check-cancel", dict(generation=data["generation"]))
    assert w.core.call_args.args[1][1] == '"2"'
    assert w.perform("check-status", {})["status"] == "CANCELLED"


def test_no_plaintext_transport():
    w = Wallet(URL.replace("https", "http"), "test")
    w.core = Mock()
    assert w.perform("check-submit", command(w, text=TEXT))["error"] == "TLS_REQUIRED"
    w.core.assert_not_called()


def test_tabs_cannot_reuse_verdict_for_different_input():
    w = Wallet(URL, "test")
    data = command(w, text=TEXT)
    jid = str(uuid4())
    ready = reply(
        200,
        id=jid,
        status="READY",
        version=3,
        label="SUSPICIOUS",
        advice_key="VERIFY_OTP",
    )
    w.core = Mock(
        side_effect=[reply(201, id=str(uuid4())), reply(202, id=jid), ready, ready]
    )
    original = w.perform("check-submit", data)
    for item, error in [
        (dict(data, text="other"), "FILE_MISMATCH"),
        (dict(data, **IMAGE), "FILE_MISMATCH"),
        (dict(data, consent=False), "INVALID_CHECK"),
    ]:
        result = w.perform("check-submit", item)
        assert (
            result.get("error") == error
            and "label" not in result
            and "id" not in result
        )
    assert w.perform("check-submit", data) == original
    assert w.core.call_count == 4


def test_link_scopes_and_retries_without_payment():
    w = Wallet(URL, "test")
    tid, jid = str(uuid4()), str(uuid4())
    w.active = dict(id=tid)
    w.scam.update(nonce=uuid4(), id=jid, source="IMAGE", eid=str(uuid4()))
    data = dict(id=tid, version='"2"', generation=w.scam["generation"], check=jid)
    w.core = Mock()
    for field in ("id", "generation", "check"):
        assert w.perform("link", dict(data, **{field: str(uuid4())})).get("error")
    w.scam["withdrawing"] = True
    assert w.perform("link", data).get("error")
    del w.scam["withdrawing"]
    w.scam["source"] = "TEXT"
    assert w.perform("link", data).get("error")
    w.scam["source"] = "IMAGE"
    w.pending = ("confirm", ("pending", '"2"', {}))
    assert w.perform("link", data).get("error")
    assert w.perform("sync-transfer", data) == {"error": "VERSION_CONFLICT"}
    assert w.pending[0] == "confirm"
    w.core.assert_not_called()
    w.pending = None
    w.completion = ("old", "ack")
    w.core.side_effect = [
        Timeout(),
        reply(200, status="CANDIDATE", transfer_id=tid),
        reply(200, state="WARN_PENDING", decision_id="new"),
        reply(200, status="LINKED", transfer_id=tid),
        reply(412, error_code="VERSION_CONFLICT"),
    ]
    with pytest.raises(Timeout):
        w.perform("link", data)
    assert w.perform("link", data)["transfer"]["decision_id"] == "new"
    assert w.completion is None
    first, second, read = w.core.call_args_list
    assert first == second and first.args[1][1:] == ('"2"', None)
    assert first.args[0] == f"/internal/protect/transfers/{tid}/checks/{jid}"
    assert read.args == ("/transfers/" + tid,)
    assert w.perform("link-status", data) == {"linked": True}
    assert w.perform("link", data) == {"error": "VERSION_CONFLICT"}
    w.completion = ("new", "latest-ack")
    w.core.side_effect = [
        reply(200, status="CANDIDATE", transfer_id=tid),
        reply(
            200, state="WARN_PENDING", decision_id="new", allowed_actions=["CONFIRM"]
        ),
    ]
    assert w.perform("link", data)["transfer"]["decision_id"] == "new"
    assert w.completion == ("new", "latest-ack")
