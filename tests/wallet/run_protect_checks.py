"""WF-01 Chrome checks with TLS Core, PostgreSQL and a synthetic V19 OCR result."""

import base64
import secrets
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import UUID

from playwright.sync_api import expect, sync_playwright

from run import check, check_journal
from run_evidence_requests import Worker, login
from run_incidents import payments
from run_restart_native import run
from run_upload import PNG
from sandbox import T, U
from pipeline.evidence.checks import CheckWorker
from pipeline.evidence.worker import derive
from services.protect.server import gateway

CANARY = "CHECK_PRIVATE_5417"


def synthetic_result(w, worker):
    eid = UUID(
        w.sql(f"select id from evidence_items where tenant_id='{T}' and owner_id='{U}'")
    )
    token = worker.job(eid, "claim")["token"]
    assert worker.job(eid, "scan_clean", token)["status"] == "PROCESSING"
    detail = derive(
        dict(
            words=[dict(text="OTP", box=[0, 0, 2, 3], confidence=0.95)],
            qr=["https://fraud.invalid/"],
        ),
        worker.secret,
        T,
    )
    assert worker.job(eid, "ready", token, detail)["status"] == "READY"
    return eid


def private_inputs_absent(w, app, page):
    with app.wallet.lock:
        recovery = app.wallet.recovery
        blob = recovery.db.execute(
            "SELECT payload FROM recovery WHERE id=1"
        ).fetchone()[0]
        checkpoint = recovery.cipher.decrypt(blob[:12], blob[12:], recovery.scope)
    storage = page.evaluate("JSON.stringify([localStorage, sessionStorage])").encode()
    for value in (CANARY.encode(), base64.b64encode(PNG)):
        assert value not in checkpoint and value not in storage
    for table in (
        "scam_checks",
        "wallet_results",
        "idempotency_keys",
        "outbox",
        "audit_log",
    ):
        assert CANARY not in w.sql(f"select row_to_json(t) from {table} t")


def verify(w, app, page, checks, images, png):
    before = payments(w)
    intents = w.sql("select to_jsonb(i) from transfer_intents i order by tenant_id,id")
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(15000)
    status = page.locator("#check-status")
    advice = page.locator("#check-advice")
    reference = page.locator("#check-reference")
    consent = page.locator("#check-consent")
    submit = page.locator("#check-submit")
    text = page.locator("#check-text")
    upload = page.locator("#check-image")

    def open_panel():
        expect(page.locator("#title")).to_have_text("Tạo giao dịch", timeout=15000)
        page.locator("#check-panel summary").click()

    def send():
        expect(consent).not_to_be_checked()
        expect(submit).to_be_disabled()
        consent.check()
        submit.click()

    def queued():
        expect(status).to_contain_text("Đang chờ kiểm tra", timeout=20000)
        return str(
            UUID(
                w.sql(
                    f"select id from scam_checks where tenant_id='{T}' and status='QUEUED'"
                )
            )
        )

    def withdraw():
        page.locator("#check-withdraw").click()
        expect(status).to_contain_text("Đã rút lại sự đồng ý", timeout=15000)
        expect(advice).not_to_be_visible()
        page.locator("#check-new").click()
        expect(status).to_contain_text("Chưa gửi nội dung")
        expect(text).to_have_value("")
        expect(upload).to_have_value("")

    page.goto(app.origin + "/#" + app.start)
    open_panel()
    expect(status).to_contain_text("Chưa gửi nội dung")
    text.fill(f"Gửi mã OTP 456789 để nhận tiền. {CANARY}")
    send()
    jid = queued()
    private_inputs_absent(w, app, page)
    assert checks.step() == "READY"
    expect(page.locator("#check-result")).to_contain_text(
        "Có dấu hiệu đáng ngờ", timeout=20000
    )
    expect(advice).to_contain_text("OTP")
    expect(advice).to_contain_text("kênh chính thức")
    expect(reference).to_contain_text("Văn bản")
    expect(reference).to_contain_text(jid)
    page.reload()
    open_panel()
    expect(reference).to_contain_text(jid, timeout=15000)
    expect(advice).to_contain_text("OTP")
    expect(text).to_have_value("")
    withdraw()
    expired = check(w.call("/scam-checks/" + jid), 200)
    assert expired["status"] == "EXPIRED" and set(expired) == {
        "id",
        "status",
        "version",
    }
    print(
        "PASS Chrome explicit consent, OTP warning, reload, withdrawal and expired receipt"
    )

    text.fill("Yêu cầu chuyển tiền")
    send()
    pending = queued()
    assert pending != jid
    page.locator("#check-cancel").click()
    expect(status).to_contain_text("Đã hủy kiểm tra", timeout=15000)
    assert check(w.call("/scam-checks/" + pending), 200)["status"] == "CANCELLED"
    assert checks.step() is None
    withdraw()
    print("PASS Chrome queued cancellation leaves no claimable job")

    page.locator("#recipient").select_option(index=1)
    recipient = page.locator("#recipient").input_value()
    page.locator("#amount").fill("5000")
    text.fill(f"Gửi tiền {CANARY}")
    upload.set_input_files(dict(name="synthetic.png", mimeType="image/png", buffer=PNG))
    send()
    expect(status).to_contain_text("Đang đọc ảnh", timeout=15000)
    assert checks.step() is None
    private_inputs_absent(w, app, page)
    eid = synthetic_result(w, images)
    mixed = queued()
    assert (
        w.sql(f"""select source_refs->0->>'evidence_id',source_refs->0->>'revision'
        from scam_checks where tenant_id='{T}' and id='{mixed}'
        and codes @> ARRAY['TRANSFER','OTP','FLAGGED']""")
        == f"{eid}|1"
    )
    assert checks.step() == "READY"
    expect(page.locator("#check-result")).to_contain_text(
        "Có dấu hiệu đáng ngờ", timeout=20000
    )
    expect(reference).to_contain_text("Văn bản và ảnh")
    expect(reference).to_contain_text(mixed)
    expect(advice).to_contain_text("liên kết")
    expect(page.locator("#check-panel a")).to_have_count(0)
    expect(page.locator("#check-panel")).not_to_contain_text("fraud.invalid")
    private_inputs_absent(w, app, page)
    withdraw()
    upload.set_input_files(dict(name="qr.png", mimeType="image/png", buffer=png))
    send()
    expect(status).to_contain_text("Đang đọc ảnh", timeout=15000)
    assert images.drain() == ["READY"]
    real = queued()
    assert (
        w.sql(f"""select count(*) from scam_checks j
        join evidence_results x on x.tenant_id=j.tenant_id and x.evidence_id::text=j.source_refs->0->>'evidence_id'
        where j.tenant_id='{T}' and j.id='{real}' and x.spans @> '[{{"code":"TRANSFER"}}]'
          and convert_from(x.extracted_entities,'UTF8')::jsonb @> '[{{"source":"QR","reputation":"UNKNOWN"}}]'""")
        == "1"
    )
    assert checks.step() == "READY"
    expect(advice).to_contain_text("kênh chính thức", timeout=15000)
    expect(reference).to_contain_text("Ảnh")
    expect(reference).to_contain_text(real)
    expect(status).not_to_contain_text("Chưa thấy dấu hiệu")
    expect(page.locator("#check-panel a")).to_have_count(0)
    expect(page.locator("#check-panel")).not_to_contain_text("synthetic.invalid")
    print(
        "PASS Chrome image-only TLS upload, isolated Vietnamese OCR, unknown QR, advisory and no links"
    )
    withdraw()

    text.fill(CANARY)
    upload.set_input_files(dict(name="private.png", mimeType="image/png", buffer=PNG))
    send()
    expect(status).to_contain_text("Đang đọc ảnh")
    page.locator("#check-panel summary").click()
    with page.context.new_page() as other:
        other.goto(app.origin)
        other.locator("#check-panel summary").click()
        expect(other.locator("#check-status")).to_contain_text("Đang đọc ảnh")
        other.locator("#check-withdraw").click()
        expect(other.locator("#check-status")).to_contain_text("Đã rút lại")
    with page.expect_request(
        lambda req: (
            req.url.endswith("/wallet")
            and req.post_data_json["action"] == "check-status"
        )
    ) as refresh:
        page.locator("#check-panel summary").click()
    assert "text" not in refresh.value.post_data_json
    expect(status).to_contain_text("Đã rút lại")
    assert checks.step() is None
    print(
        "PASS Chrome second tab withdrawal during OCR removes pending text before refresh"
    )
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    expect(page.locator("#recipient")).to_have_value(recipient)
    expect(page.locator("#amount")).to_have_value("5000")
    assert (
        w.sql("select to_jsonb(i) from transfer_intents i order by tenant_id,id")
        == intents
    )
    assert payments(w) == before
    check_journal(w)
    assert not errors, errors
    print(
        "PASS Chrome mixed input, TLS upload, synthetic V19 OCR and flagged QR, automatic polling, redaction and unchanged draft, intents and postings"
    )


def exercise(w):
    decoder, fixtures = subprocess.check_output(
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
    print("Decoder", decoder, "fixtures", fixtures)
    png = subprocess.check_output(
        ["docker", "run", "--rm", "--network=none", fixtures, "PNG"], timeout=45
    )
    with (
        TemporaryDirectory() as state,
        login(w, "check") as conn,
        login(w, "evidence") as evidence,
        gateway(
            w.url,
            w.token(),
            verify=w.verify,
            state_path=Path(state) / "protect.db",
            state_key=secrets.token_bytes(32),
        ) as app,
        sync_playwright() as pw,
        pw.chromium.launch(channel="chrome", headless=True) as browser,
    ):
        checks = CheckWorker(conn, T)
        images = Worker(
            evidence, T, w.env["WALLET_OBJECT_ROOT"], secrets.token_bytes(32), decoder
        )
        thread = Thread(target=app.serve_forever, daemon=True)
        thread.start()
        try:
            with browser.new_context(
                viewport={"width": 375, "height": 812}, locale="vi-VN"
            ) as context:
                verify(w, app, context.new_page(), checks, images, png)
        finally:
            app.shutdown()
            thread.join()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with TemporaryDirectory() as folder:
        run(Path(folder), exercise)
