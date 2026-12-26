"""G16 owner attachment and recovery in Chrome against TLS Core and isolated OCR."""

import json
import secrets
import subprocess
from threading import Thread
from unittest.mock import patch
from uuid import UUID

import requests
from playwright.sync_api import expect, sync_playwright

from run import check, check_journal, create
from run_evidence_requests import Worker, deadline, login, refs
from run_incidents import analyst, payments
from sandbox import T, U, sandbox, uid
from services.protect.server import gateway


def assign(w):
    actor, token = analyst(w)
    held = check(create(w, 4), 201)
    assert held["state"] == "HELD"
    intent = UUID(held["transfer_id"])
    cid = UUID(
        w.sql(
            f"select case_id from review_requests where tenant_id='{T}' and intent_id='{intent}'"
        )
    )
    path = f"/cases/{cid}"
    case = check(
        w.call(
            path + "/assign", dict(assignee_id=actor), token=token, key=uid(), tag='"1"'
        ),
        200,
    )
    assert case["version"] == 2

    def snapshot():
        return payments(w), w.sql(f"""select to_jsonb(i),to_jsonb(r)
            from transfer_intents i join review_requests r on (i.tenant_id,i.id)=(r.tenant_id,r.intent_id)
            where i.tenant_id='{T}' and i.id='{intent}'""")

    def solicit():
        due = deadline(300)
        body = dict(owner_ref=U, purpose="EVIDENCE_CHECK", deadline=due)
        result = check(
            w.call(
                path + "/evidence-requests", body, token=token, key=uid(), tag='"2"'
            ),
            201,
        )
        assert result["status"] == "OPEN" and result["version"] == 1
        url = (
            w.url.removesuffix("/api/v1")
            + "/internal/protect/evidence-requests/"
            + result["id"]
        )
        for auth, status in [
            (w.token(), 200),
            (w.token(user=U[:-1] + "2"), 404),
            (w.token(tenant=T[:-1] + "2"), 404),
            (token, 403),
        ]:
            detail = requests.get(
                url,
                verify=w.verify,
                headers={"Authorization": "Bearer " + auth, "X-Request-ID": uid()},
                timeout=10,
            )
            assert detail.status_code == status, (
                status,
                detail.status_code,
                detail.text[:150],
            )
            if status == 200:
                assert (
                    detail.headers["ETag"] == '"1"'
                    and "no-store" in detail.headers["Cache-Control"]
                )
        return str(UUID(result["id"])), due

    return actor, snapshot, solicit


def lost_reply(page, wallet, rid, state):
    core = wallet.core
    attempts = []

    def intercept(path, command=None):
        result = core(path, command)
        if path == f"/evidence-requests/{rid}/responses":
            attempts.append(
                (command, result.headers.get("Idempotency-Replayed"), result.json())
            )
            if len(attempts) == 1:
                raise requests.ConnectionError("simulated loss after commit")
        return result

    with patch.object(wallet, "core", intercept):
        page.locator("#supplement-send").click()
        state("UNKNOWN")
        page.locator("#supplement-refresh").click()
        state("FULFILLED")
    assert len(attempts) == 2
    first, retry = attempts
    assert first[0] == retry[0] and first[1] == "false" and retry[1] == "true"
    assert first[2] == retry[2] == dict(id=rid, version=2, status="FULFILLED")


def cancel_uncertain_grant(w, wallet):
    body = dict(purpose="EVIDENCE_CHECK", policy_version="1")

    def count():
        return w.sql(
            f"select count(*) from consents where tenant_id='{T}' and principal_id='{U}'"
        )

    for committed in [False, True]:
        nonce = uid()
        if committed:
            cid = check(w.call("/consents", body, key=nonce), 201)["id"]
        before = count()
        for _ in range(2):
            result = wallet.core(
                "/internal/protect/cancel-evidence-grant", (nonce, None, None)
            )
            assert result.status_code == 200, result.text[:150]
        late = w.call("/consents", body, key=nonce)
        assert late.status_code == (410 if committed else 409), late.text[:150]
        assert count() == before
        if committed:
            assert check(w.call("/consents/" + cid), 200)["status"] == "WITHDRAWN"
    print(
        "PASS cancellation fences delayed grants and withdraws committed grants without creating a new consent"
    )


def verify(w, app, browser, worker, png):
    actor, snapshot, solicit = assign(w)
    before = snapshot()
    cancel_uncertain_grant(w, app.wallet)
    page = browser.new_page(viewport={"width": 375, "height": 812}, locale="vi-VN")
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(25000)
    page.goto(app.origin + "/#" + app.start)
    expect(page.locator("#title")).to_have_text("Tạo giao dịch")

    def state(value):
        status = page.locator("#supplement-status")
        expect(status).to_be_visible()
        expect(status).to_have_attribute("data-state", value)
        assert status.inner_text().strip()
        assert page.evaluate(
            "document.documentElement.scrollWidth <= innerWidth && document.querySelector('#supplement').scrollWidth <= document.querySelector('#supplement').clientWidth"
        )

    def open_request():
        rid, due = solicit()
        page.locator("#latest").click()
        page.locator(f'[data-supplement-open="{rid}"]').click()
        state("NEW")
        date = page.evaluate("iso => new Date(iso).toLocaleString('vi-VN')", due)
        expect(page.locator("#supplement-deadline")).to_contain_text(date)
        return rid

    rid = open_request()
    upload = page.locator("#supplement-upload")
    consent = page.locator("#supplement-consent")
    expect(consent).not_to_be_checked()
    expect(upload).to_be_disabled()
    page.locator("#supplement-file").set_input_files(
        dict(name="synthetic.png", mimeType="image/png", buffer=png)
    )
    expect(upload).to_be_disabled()
    consent.check()
    expect(upload).to_be_enabled()
    upload.click()
    state("PROCESSING")
    assert worker.drain() == ["READY"]
    page.locator("#supplement-refresh").click()
    state("READY")
    assert refs(w, actor, rid) == ""
    assert (
        w.sql(
            f"select state from evidence_requests where tenant_id='{T}' and id='{rid}'"
        )
        == "OPEN"
    )
    assert snapshot() == before
    lost_reply(page, app.wallet, rid, state)
    eid, revision = refs(w, actor, rid).split("|")
    assert str(UUID(eid)) == eid and revision == "1"
    decoded = json.loads(
        w.sql(f"""select jsonb_build_object('spans',spans,'entities',convert_from(extracted_entities,'UTF8')::jsonb)
        from evidence_results where tenant_id='{T}' and evidence_id='{eid}' and revision=1""")
    )
    assert decoded["spans"][0]["code"] == "TRANSFER"
    assert decoded["entities"][0]["source"] == "QR"
    assert (
        w.sql(f"""select count(*) from outbox where tenant_id='{T}' and aggregate_id='{rid}'
        and event_type='evidence.requests.status.v1' and payload->>'status'='FULFILLED'""")
        == "1"
    )
    print(
        "PASS Chrome owner inbox deadline, explicit consent, TLS upload, real OCR and QR, separate confirmation and same receipt after Core response loss"
    )
    page.locator("#supplement-withdraw").click()
    state("WITHDRAWN")
    assert refs(w, actor, rid) == ""
    assert (
        w.sql(f"""select c.withdrawn_at is not null from evidence_items e join consents c
        on (e.tenant_id,e.consent_id)=(c.tenant_id,c.id) where e.tenant_id='{T}' and e.id='{eid}'""")
        == "t"
    )
    page.locator("#supplement-close").click()
    second = open_request()
    page.locator("#supplement-file").set_input_files(
        dict(name="synthetic.png", mimeType="image/png", buffer=png)
    )
    consent.check()
    upload.click()
    state("PROCESSING")
    assert worker.drain() == ["READY"]
    page.locator("#supplement-refresh").click()
    state("READY")
    cid = app.wallet.supplements[second]["consent"]
    check(w.call(f"/consents/{cid}/withdraw", key=uid(), tag='"1"'), 200)
    page.locator("#supplement-close").click()
    page.locator(f'[data-supplement-open="{second}"]').click()
    state("WITHDRAWN")
    expect(page.locator("#supplement-send")).to_be_hidden()
    page.locator("#supplement-decline").click()
    state("DECLINED")
    assert (
        w.sql(
            f"select state,version from evidence_requests where tenant_id='{T}' and id='{second}'"
        )
        == "DECLINED|2"
    )
    assert snapshot() == before
    check_journal(w)
    assert not errors, errors
    print(
        "PASS Chrome withdrawal hides references, separate decline, unchanged hold, review and ledger"
    )
    page.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    image, fixtures = subprocess.check_output(
        [
            "docker",
            "image",
            "inspect",
            "--format={{.Id}}",
            "scamguard-decoder:v1",
            "scamguard-decoder:fixtures",
        ],
        text=True,
    ).splitlines()
    print("Decoder", image, "fixtures", fixtures)
    png = subprocess.check_output(
        ["docker", "run", "--rm", "--network=none", fixtures, "PNG"], timeout=45
    )
    with (
        sandbox(tls=True) as wallet,
        login(wallet, "evidence") as conn,
        gateway(wallet.url, wallet.token(), verify=wallet.verify) as server,
        sync_playwright() as pw,
    ):
        worker = Worker(
            conn, T, wallet.env["WALLET_OBJECT_ROOT"], secrets.token_bytes(32), image
        )
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with pw.chromium.launch(channel="chrome", headless=True) as chrome:
                verify(wallet, server, chrome, worker, png)
        finally:
            server.shutdown()
