"""WF-05 Chrome report attachment recovery against TLS Core and isolated OCR."""

import json
import secrets
import subprocess
from threading import Thread
from uuid import UUID

from playwright.sync_api import expect, sync_playwright

from run import check_journal
from run_evidence_requests import Worker, login
from run_incidents import payments
from sandbox import T, U, sandbox
from services.protect.server import gateway


def verify(w, app, browser, worker, png):
    before = payments(w)
    page = browser.new_page(viewport={"width": 375, "height": 812}, locale="vi-VN")
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(15000)

    def open_panel():
        expect(page.locator("#title")).to_have_text("Tạo giao dịch")
        page.locator("#report-panel summary").click()

    page.goto(app.origin + "/#" + app.start)
    open_panel()
    page.locator("#report-subject").select_option(index=1)
    page.locator("#report-reason").select_option("IMPERSONATION")
    result = page.locator("#report-result")
    history = page.locator("#report-history button")
    consent = page.locator("#report-consent")
    upload = page.locator("#report-file")
    send = page.get_by_role("button", name="Gửi báo cáo", exact=True)
    page.route("**/wallet", lambda route: route.abort(), times=2)
    send.click()
    expect(result).to_contain_text("Chưa xác định")
    upload.set_input_files(dict(name="synthetic.png", mimeType="image/png", buffer=png))
    expect(consent).not_to_be_checked()
    consent.check()
    send.click()
    expect(result).to_contain_text("Chưa xác định")
    history.click()
    expect(result).to_contain_text("Chọn lại ảnh ban đầu")
    assert not app.wallet.reports
    send.click()
    expect(result).to_contain_text("Đang kiểm tra ảnh")
    assert w.sql(f"select count(*) from reports where tenant_id='{T}'") == "0"
    page.reload()
    open_panel()
    expect(upload).to_have_value("")
    expect(history).to_contain_text("Thử gửi lại")
    history.click()
    expect(result).to_contain_text("Đang kiểm tra ảnh")
    assert worker.drain() == ["READY"]
    expect(result).to_contain_text("Đã nhận báo cáo", timeout=30000)
    rid = str(UUID(page.locator("#report-id").input_value()))
    page.reload()
    open_panel()
    expect(history).to_have_count(1)
    history.click()
    expect(result).to_contain_text(rid)
    assert w.sql(f"select count(*) from reports where tenant_id='{T}'") == "1"
    assert w.sql(f"select count(*) from evidence_items where tenant_id='{T}'") == "1"
    proof = json.loads(
        w.sql(f"""select jsonb_build_object('revision',l.revision,'spans',x.spans,
        'entities',convert_from(x.extracted_entities,'UTF8')::jsonb)
        from report_evidence_items l join evidence_results x using(tenant_id,evidence_id,revision)
        join evidence_items e on (e.tenant_id,e.id)=(l.tenant_id,l.evidence_id)
        join consents c on (c.tenant_id,c.id)=(e.tenant_id,e.consent_id)
        where l.tenant_id='{T}' and l.report_id='{rid}' and e.owner_id='{U}'
          and c.principal_id='{U}' and c.purpose='EVIDENCE_CHECK' and c.withdrawn_at is null
          and e.state='READY' and e.scan_state='CLEAN'""")
    )
    assert proof["revision"] == 1
    assert proof["spans"][0]["code"] == "TRANSFER"
    assert proof["entities"][0]["source"] == "QR"
    assert payments(w) == before
    check_journal(w)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors, errors
    print(
        "PASS Chrome report attachment, explicit consent, TLS, pending reload and retry, isolated OCR and QR, one linked revision and unchanged postings"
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
