from unittest.mock import Mock
from uuid import uuid4
from http.client import HTTPConnection
from threading import Thread
import time

import pytest
import requests

from services.protect.server import (
    Gateway,
    Handler,
    RECIPIENTS,
    Wallet,
    parse_ca_setting,
    gateway,
    parse_session_duration,
)


def reply(http_status, **body):
    response = Mock(status_code=http_status, headers={"ETag": '"2"'})
    response.json.return_value = body
    return response


@pytest.mark.parametrize(
    "raw,expected",
    [
        (None, True),
        ("true", True),
        ("1", True),
        ("false", False),
        ("0", False),
        ("C:/certs/core.pem", "C:/certs/core.pem"),
    ],
)
def test_parse_ca_setting_accepts_boolean_values_and_bundle_paths(raw, expected):
    assert parse_ca_setting(raw) == expected


def test_parse_ca_setting_rejects_empty_value():
    with pytest.raises(ValueError):
        parse_ca_setting("  ")


@pytest.mark.parametrize("raw", ["0", "-1", "nan", "inf", "bad"])
def test_parse_session_duration_rejects_invalid_values(raw):
    with pytest.raises(ValueError):
        parse_session_duration(raw, "SESSION", 10)


def test_static_assets_accept_cache_busting_query_strings():
    server = Gateway(("127.0.0.1", 0), Handler)
    worker = Thread(target=server.serve_forever)
    worker.start()
    try:
        host, port = server.server_address
        response = requests.get(f"http://{host}:{port}/style.css?v=20261229", timeout=2)
        assert response.status_code == 200
        assert response.headers["Content-Type"].startswith("text/css")
    finally:
        server.shutdown()
        worker.join(timeout=2)
        server.server_close()


def test_metrics_expose_bounded_request_labels_and_trace_header():
    server = gateway("http://127.0.0.1:9000/api/v1", "test")
    server.wallet.perform = Mock(return_value={})
    worker = Thread(target=server.serve_forever)
    worker.start()
    try:
        response = requests.get(server.origin + "/metrics", timeout=2)
        assert response.status_code == 200
        assert response.headers["Content-Type"].startswith("text/plain")
        assert len(response.headers["X-Request-ID"]) == 32
        assert "protect_requests_total" in response.text
        response = requests.get(server.origin + "/metrics", timeout=2)
        assert 'route="/metrics"' in response.text
    finally:
        server.shutdown()
        worker.join(timeout=2)
        server.server_close()


def test_core_calls_reuse_request_trace_id_with_new_span():
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    wallet.trace_id = "a" * 32
    wallet.session.request = Mock(return_value=reply(200))
    wallet.core("/wallet")
    headers = wallet.session.request.call_args.kwargs["headers"]
    assert headers["X-Request-ID"] == "a" * 32
    assert headers["traceparent"].startswith("00-" + "a" * 32 + "-")


def test_bootstrap_rotates_cookie_and_rejects_previous_session():
    server = gateway("http://127.0.0.1:9000/api/v1", "test")
    server.wallet.perform = Mock(return_value={})
    worker = Thread(target=server.serve_forever)
    worker.start()
    try:
        old_cookie = server.cookie
        response = requests.post(
            server.origin + "/start",
            headers={"Origin": server.origin},
            json={"code": server.start},
            timeout=2,
        )
        assert response.status_code == 200
        new_cookie = response.cookies["protect"]
        assert new_cookie != old_cookie
        assert new_cookie == server.cookie

        stale = requests.post(
            server.origin + "/wallet",
            cookies={"protect": old_cookie},
            data=b"{bad",
            headers={
                "Origin": server.origin,
                "Content-Type": "application/json",
            },
            timeout=2,
        )
        assert stale.status_code == 403
        assert stale.json() == {"error": "AUTHENTICATION_REQUIRED"}

        valid = requests.post(
            server.origin + "/wallet",
            headers={"Origin": server.origin},
            cookies={"protect": new_cookie},
            json={"action": "open"},
            timeout=2,
        )
        assert valid.status_code == 200
        server.wallet.perform.assert_called_once_with("open", {"action": "open"})
    finally:
        server.shutdown()
        worker.join(timeout=2)
        server.server_close()


def test_idle_expiry_rejects_cookie_and_requires_fresh_bootstrap():
    server = gateway(
        "http://127.0.0.1:9000/api/v1",
        "test",
        session_idle_seconds=1,
        session_absolute_seconds=10,
    )
    server.wallet.perform = Mock(return_value={})
    worker = Thread(target=server.serve_forever)
    worker.start()
    try:
        bootstrap = requests.post(
            server.origin + "/start",
            headers={"Origin": server.origin},
            json={"code": server.start},
            timeout=2,
        )
        cookie = bootstrap.cookies["protect"]
        server.session_last_seen = time.monotonic() - 2
        expired = requests.post(
            server.origin + "/wallet",
            headers={
                "Origin": server.origin,
                "Content-Type": "application/json",
            },
            cookies={"protect": cookie},
            json={"action": "open"},
            timeout=2,
        )
        assert expired.status_code == 403
        assert expired.json() == {"error": "AUTHENTICATION_REQUIRED"}
        assert server.start
        assert server.cookie != cookie

        reauth = requests.post(
            server.origin + "/start",
            headers={"Origin": server.origin},
            json={"code": server.start},
            timeout=2,
        )
        assert reauth.status_code == 200
        assert reauth.cookies["protect"] == server.cookie
    finally:
        server.shutdown()
        worker.join(timeout=2)
        server.server_close()


def test_absolute_expiry_wins_over_recent_activity():
    server = gateway(
        "http://127.0.0.1:9000/api/v1",
        "test",
        session_idle_seconds=1,
        session_absolute_seconds=2,
    )
    server.wallet.perform = Mock(return_value={})
    worker = Thread(target=server.serve_forever)
    worker.start()
    try:
        bootstrap = requests.post(
            server.origin + "/start",
            headers={"Origin": server.origin},
            json={"code": server.start},
            timeout=2,
        )
        cookie = bootstrap.cookies["protect"]
        server.session_started_at = time.monotonic() - 3
        server.session_last_seen = time.monotonic()
        expired = requests.post(
            server.origin + "/wallet",
            headers={
                "Origin": server.origin,
                "Content-Type": "application/json",
            },
            cookies={"protect": cookie},
            json={"action": "open"},
            timeout=2,
        )
        assert expired.status_code == 403
        assert expired.json() == {"error": "AUTHENTICATION_REQUIRED"}
        assert server.start
    finally:
        server.shutdown()
        worker.join(timeout=2)
        server.server_close()


def test_malformed_content_length_closes_authenticated_connection():
    server = gateway("http://127.0.0.1:9000/api/v1", "test")
    worker = Thread(target=server.serve_forever)
    worker.start()
    connection = HTTPConnection(*server.server_address, timeout=2)
    try:
        connection.putrequest("POST", "/wallet")
        connection.putheader("Origin", server.origin)
        connection.putheader("Content-Type", "application/json")
        connection.putheader("Cookie", "protect=" + server.cookie)
        connection.putheader("Content-Length", "invalid")
        connection.endheaders()
        response = connection.getresponse()
        assert response.status == 400
        assert response.getheader("Connection") == "close"
        response.read()
    finally:
        connection.close()
        server.shutdown()
        worker.join(timeout=2)
        server.server_close()


def test_url_scan_is_local_and_returns_reasons():
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    result = wallet.perform(
        "url-scan", {"action": "url-scan", "url": "http://bit.ly/example"}
    )
    assert result["action"] == "REVIEW"
    assert result["verdict"] == "SUSPICIOUS"
    assert any(reason.startswith("SHORTENER:") for reason in result["reasons"])


def test_url_scan_rejects_private_target_without_network_call():
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    assert wallet.perform(
        "url-scan", {"action": "url-scan", "url": "http://127.0.0.1/"}
    ) == {"error": "INVALID_URL"}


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


def test_appeal_pending_survives_new_transfer_and_same_key_retry():
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    ref, transfer = str(uuid4()), str(uuid4())
    wallet.active = {"id": transfer}
    denied = reply(200, state="DENIED")
    draft = reply(200, items=[dict(balance_minor=1000)])
    ack = reply(201, id=ref, status="SUBMITTED", version=1)
    data = dict(source="transfer", resource=transfer, version='"2"')
    wallet.core = Mock(side_effect=[denied, TimeoutError(), denied, draft, ack])
    with pytest.raises(TimeoutError):
        wallet.perform("appeal-submit", data)
    wallet.perform("new", {"id": transfer})
    assert wallet.active is None
    assert wallet.perform("appeal-submit", data)["id"] == ref
    assert wallet.core.call_args_list[1] == wallet.core.call_args_list[-1]
    assert wallet.core.call_args_list[-1].args[1][2]["resource_ref"] == transfer


@pytest.mark.parametrize("status,version", [("CLOSED", 3), ("OUTCOME_READY", 2)])
def test_appeal_binds_incident_outcome(status, version):
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    ref, incident = str(uuid4()), str(uuid4())
    wallet.core = Mock(
        side_effect=[reply(200, status=status, version=version), reply(201, id=ref)]
    )
    assert (
        wallet.perform(
            "appeal-submit", dict(source="incident", resource=incident, version=2)
        )["id"]
        == ref
    )
    assert wallet.core.call_args_list[1].args[1][2] == {
        "resource_ref": incident,
        "reason_code": "INCIDENT_OUTCOME_2",
    }


@pytest.mark.parametrize(
    "source,status",
    [("incident", "INVESTIGATING"), ("transfer", "HELD"), ("transfer", "POSTED")],
)
def test_appeal_requires_eligible_reference(source, status):
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    resource = str(uuid4())
    wallet.active = {"id": resource}
    wallet.core = Mock(return_value=reply(200, state=status, status=status, version=2))
    result = wallet.perform(
        "appeal-submit",
        dict(
            source=source,
            resource=resource,
            version=2 if source == "incident" else '"2"',
        ),
    )
    assert result["rejected"] and wallet.core.call_count == 1


def test_closed_appeal_shares_outcome_identity_and_rejects_stale_submission():
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    ref, incident = str(uuid4()), str(uuid4())
    data = dict(source="incident", resource=incident, version=4)
    ack = reply(201, id=ref)
    wallet.core = Mock(
        side_effect=[
            reply(200, status="OUTCOME_READY", version=4),
            ack,
            ack,
            reply(200, status="CLOSED", version=5),
        ]
    )
    assert wallet.perform("appeal-submit", data)["id"] == ref
    assert wallet.perform("appeal-submit", data)["id"] == ref
    assert wallet.perform("appeal-submit", data | {"version": 5})["rejected"]
    assert len(wallet.appeals) == 1
    assert wallet.core.call_args_list[1] == wallet.core.call_args_list[2]


def request_wallet():
    wallet = Wallet("https://127.0.0.1:9000/api/v1", "test")
    rid = str(uuid4())
    detail = reply(
        200,
        id=rid,
        purpose="EVIDENCE_CHECK",
        status="OPEN",
        deadline="2030-01-01T00:00:00Z",
        overdue=False,
    )
    return wallet, rid, detail


def test_ambiguous_consent_cancellation_never_grants():
    import requests

    wallet, rid, detail = request_wallet()
    wallet.core = Mock(
        side_effect=[
            detail,
            requests.ConnectionError(),
            detail,
            reply(200, status="CANCELLED"),
        ]
    )
    with pytest.raises(requests.ConnectionError):
        wallet.supplement(
            dict(
                request=rid,
                step="upload",
                media="image/png",
                content="iVBORw0KGgo=",
                consent=True,
            )
        )
    assert wallet.supplement(dict(request=rid, step="withdraw"))["state"] == "WITHDRAWN"
    original = wallet.core.call_args_list[1].args[1][0]
    assert wallet.core.call_args.args == (
        "/internal/protect/cancel-evidence-grant",
        (original, None, None),
    )


def test_upload_requires_explicit_consent_and_bound_tls_capability():
    wallet, rid, detail = request_wallet()
    wallet.core = Mock(
        side_effect=[
            detail,
            detail,
            reply(201, id=str(uuid4())),
            reply(
                201, id=str(uuid4()), upload_url="https://other.invalid/object-upload/x"
            ),
        ]
    )
    wallet.session.put = Mock()
    for consent in (False, True):
        with pytest.raises(ValueError):
            wallet.supplement(
                dict(
                    request=rid,
                    step="upload",
                    media="image/png",
                    content="iVBORw0KGgo=",
                    consent=consent,
                )
            )
    wallet.session.put.assert_not_called()
    assert wallet.core.call_count == 4
    with pytest.raises(ValueError):
        Wallet(wallet.url, "test", verify=False)


def test_reconcile_already_withdrawn_consent():
    wallet, rid, detail = request_wallet()
    wallet.supplements[rid] = dict(nonce=uuid4(), consent=str(uuid4()))
    wallet.core = Mock(
        side_effect=[
            detail,
            reply(412, error_code="VERSION_CONFLICT"),
            reply(200, status="WITHDRAWN"),
            detail,
        ]
    )
    for step in ("withdraw", "status"):
        state = wallet.supplement(dict(request=rid, step=step))
        assert (
            state["state"] == "WITHDRAWN"
            and state["can_decline"]
            and not state["can_withdraw"]
        )
    assert wallet.core.call_count == 4


def test_report_retries_same_identity_after_lost_core_response():
    import requests

    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    subject = str(uuid4())
    wallet.active = {"id": subject}
    rid = str(uuid4())
    wallet.core = Mock(
        side_effect=[
            requests.ConnectionError(),
            reply(201, id=rid, status="RECEIVED", version=1),
            reply(200, id=rid, status="TRIAGED", version=2),
        ]
    )
    data = dict(subject=subject, reason="IMPERSONATION")
    with pytest.raises(requests.ConnectionError):
        wallet.perform("report-submit", data)
    wallet.active = None
    assert wallet.perform("report-submit", data)["id"] == rid
    assert wallet.core.call_args_list[0] == wallet.core.call_args_list[1]
    assert wallet.perform("report-submit", data)["status"] == "TRIAGED"
    wallet.core.assert_called_with("/reports/" + rid)


def test_report_rejects_unrelated_transfer_and_free_text():
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    wallet.core = Mock()
    for subject, reason in [
        (str(uuid4()), "SUSPECTED_SCAM"),
        (next(iter(RECIPIENTS)), "free text"),
    ]:
        with pytest.raises(ValueError):
            wallet.perform("report-submit", dict(subject=subject, reason=reason))
    wallet.core.assert_not_called()


def test_report_conflict_removes_pending_retry():
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    wallet.core = Mock(return_value=reply(409, error_code="STATE_CONFLICT"))
    data = dict(subject=next(iter(RECIPIENTS)), reason="IMPERSONATION")
    assert wallet.perform("report-submit", data) == {
        "error": "STATE_CONFLICT",
        "rejected": True,
    }
    assert not wallet.reports


def report_image():
    return dict(media="image/png", content="iVBORw0KGgo=", consent=True)


def test_report_attachment_requires_tls_and_explicit_consent():
    data = dict(subject=next(iter(RECIPIENTS)), reason="IMPERSONATION")
    wallet = Wallet("http://127.0.0.1:9000/api/v1", "test")
    wallet.core = Mock()
    assert wallet.perform("report-submit", data | report_image()) == {
        "error": "TLS_REQUIRED"
    }
    wallet.core.assert_not_called()
    wallet, _, _ = request_wallet()
    wallet.core = Mock()
    with pytest.raises(ValueError):
        wallet.perform("report-submit", data | report_image() | {"consent": False})
    assert not wallet.reports
    wallet.core.assert_not_called()


def test_report_attachment_preserves_original_across_upload_and_submit_retries():
    import requests

    wallet, _, _ = request_wallet()
    data = dict(subject=next(iter(RECIPIENTS)), reason="IMPERSONATION")
    eid, rid = str(uuid4()), str(uuid4())
    cap = reply(
        201,
        id=eid,
        upload_url=wallet.url.removesuffix("/api/v1")
        + "/object-upload/"
        + eid
        + "/"
        + "x" * 32,
    )
    wallet.session.put = Mock(side_effect=[requests.Timeout(), reply(204)])
    wallet.core = Mock(
        side_effect=[
            reply(201, id=str(uuid4())),
            cap,
            cap,
            reply(202),
            reply(200, status="PROCESSING"),
            reply(200, status="READY"),
            requests.Timeout(),
            reply(201, id=rid),
            reply(200, id=rid, status="TRIAGED"),
        ]
    )

    def submit(**image):
        return wallet.perform("report-submit", data | image)

    with pytest.raises(requests.Timeout):
        submit(**report_image())
    assert submit() == {"error": "FILE_REQUIRED"}
    assert submit(attachment=False) == {"error": "FILE_MISMATCH"}
    changed = report_image() | {"content": "iVBORw0KGgoA"}
    assert submit(**changed) == {"error": "FILE_MISMATCH"}
    assert submit(**report_image()) == {"pending": True}
    with pytest.raises(requests.Timeout):
        submit()
    assert submit(**changed) == {"error": "FILE_MISMATCH"}
    assert submit()["id"] == rid
    assert submit()["status"] == "TRIAGED"
    calls = wallet.core.call_args_list
    assert calls[1] == calls[2]
    assert calls[6] == calls[7]
    assert calls[6].args[1][2] == dict(
        subject_ref=data["subject"], reason_code=data["reason"], evidence_ids=[eid]
    )
    assert report_image()["content"] not in repr(wallet.reports)


def test_report_retry_before_first_upload_and_after_terminal_rejection():
    wallet, _, _ = request_wallet()
    data = dict(subject=next(iter(RECIPIENTS)), reason="IMPERSONATION")
    wallet.core = Mock()
    assert wallet.perform("report-submit", data | {"attachment": True}) == {
        "error": "FILE_REQUIRED"
    }
    wallet.core.assert_not_called()
    eid, rid = str(uuid4()), str(uuid4())
    cap = reply(
        201,
        id=eid,
        upload_url=wallet.url.removesuffix("/api/v1")
        + "/object-upload/"
        + eid
        + "/"
        + "x" * 32,
    )
    wallet.session.put = Mock(return_value=reply(204))
    wallet.core.side_effect = [
        reply(201, id=str(uuid4())),
        cap,
        reply(202),
        reply(200, status="FAILED"),
        reply(201, id=rid),
    ]
    assert wallet.perform("report-submit", data | report_image()) == {
        "error": "EVIDENCE_UNAVAILABLE",
        "rejected": True,
    }
    assert not wallet.reports
    assert wallet.perform("report-submit", data)["id"] == rid
    assert "evidence_ids" not in wallet.core.call_args.args[1][2]


def test_expired_report_upload_releases_draft_for_new_attempt():
    wallet, _, _ = request_wallet()
    data = dict(subject=next(iter(RECIPIENTS)), reason="IMPERSONATION")
    rid = str(uuid4())
    wallet.core = Mock(
        side_effect=[
            reply(201, id=str(uuid4())),
            reply(410, error_code="RESOURCE_EXPIRED"),
            reply(201, id=rid),
        ]
    )
    assert wallet.perform("report-submit", data | report_image()) == {
        "error": "EVIDENCE_UNAVAILABLE",
        "rejected": True,
    }
    assert not wallet.reports
    assert wallet.perform("report-submit", data)["id"] == rid
    assert "evidence_ids" not in wallet.core.call_args.args[1][2]


@pytest.mark.parametrize("next_state", ["EXPIRED", "HELD", "RETRY_REQUIRED"])
def test_funds_rejection_reads_current_transfer_without_reconfirming(next_state):
    wallet = Wallet("https://127.0.0.1:9000/api/v1", "test")
    transfer, decision = str(uuid4()), str(uuid4())
    wallet.active = dict(id=transfer, wasHeld=True)
    released = reply(
        200,
        state="ALLOW_READY",
        decision_id=decision,
        intent_version=1,
        allowed_actions=["CONFIRM"],
    )
    released.headers["X-Control-Nonce"] = str(uuid4())
    retry = reply(
        200,
        state="RETRY_REQUIRED",
        decision_id=decision,
        user_notice={"message_key": "INSUFFICIENT_FUNDS_AFTER_REVIEW"},
    )
    retry.headers["ETag"] = '"3"'
    changed = reply(
        200,
        state=next_state,
        decision_id=str(uuid4()) if next_state == "RETRY_REQUIRED" else decision,
    )
    changed.headers["ETag"] = '"5"'
    wallet.core = Mock(
        side_effect=[
            released,
            reply(422, error_code="INSUFFICIENT_FUNDS_AFTER_REVIEW"),
            retry,
            retry,
            changed,
        ]
    )
    rejected = wallet.perform("confirm", dict(id=transfer, version='"2"'))
    assert rejected["transfer"] == retry.json()
    assert rejected["version"] == '"3"'
    assert wallet.pending is None
    assert wallet.perform("open", {}) == rejected
    assert wallet.perform("refresh", {})["transfer"] == changed.json()
    assert [c.args[0] for c in wallet.core.call_args_list] == [
        "/transfers/" + transfer + suffix for suffix in ("", "/confirm", "", "", "")
    ]


def test_missing_confirm_reply_does_not_imply_insufficient_funds_or_repeat_payment():
    wallet = Wallet("https://127.0.0.1:9000/api/v1", "test")
    wallet.active = dict(id=str(uuid4()), wasHeld=True)
    decision = str(uuid4())
    wallet.pending = ("confirm", (str(uuid4()), '"1"', dict(decision_id=decision)))
    wallet.core = Mock(
        return_value=reply(200, state="RETRY_REQUIRED", decision_id=decision)
    )
    retry = wallet.perform("open", {})
    assert retry["transfer"]["state"] == "RETRY_REQUIRED"
    assert "user_notice" not in retry["transfer"] and wallet.pending is None
    wallet.core.assert_called_once_with("/transfers/" + wallet.active["id"])
