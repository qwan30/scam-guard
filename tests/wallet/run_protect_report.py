"""Exercise report recovery and tracking against disposable wallet Core."""

import sys
from pathlib import Path
from threading import Thread
from uuid import UUID, uuid4

from playwright.sync_api import expect, sync_playwright
from sandbox import T, sandbox

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.protect.server import gateway  # noqa: E402


def verify(w, app, browser):
    page = browser.new_page(viewport={"width": 375, "height": 812}, locale="vi-VN")
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(10000)

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def paid():
        expect(page.locator("#title")).to_have_text("Đã chuyển tiền")

    page.goto(app.origin + "/#" + app.start)
    expect(page.locator("#title")).to_have_text("Tạo giao dịch")
    page.locator("#report-panel summary").click()
    subject = page.locator("#report-subject")
    reason = page.locator("#report-reason")
    result = page.locator("#report-result")
    history = page.locator("#report-history button")
    subject.select_option(index=1)
    reason.select_option("IMPERSONATION")

    def lose_receipt(route):
        assert route.request.post_data_json["action"] == "report-submit"
        assert route.fetch().json()["status"] == "RECEIVED"
        route.abort()

    page.route(
        "**/wallet",
        lambda route: route.fulfill(json={"error": "STATE_CONFLICT", "rejected": True}),
        times=1,
    )
    click("Gửi báo cáo")
    expect(result).to_contain_text("Không thể thay đổi")
    expect(history).to_have_count(0)
    page.route("**/wallet", lose_receipt, times=1)
    click("Gửi báo cáo")
    expect(result).to_contain_text("Chưa xác định")
    history.click()
    expect(result).to_contain_text("Đã nhận báo cáo")
    rid = str(UUID(page.locator("#report-id").input_value()))
    expect(history).to_have_count(1)
    page.reload()
    expect(page.locator("#title")).to_have_text("Tạo giao dịch")
    page.locator("#report-panel summary").click()
    history.click()
    expect(result).to_contain_text(rid)
    page.locator("#report-id").fill(str(uuid4()))
    click("Tra cứu báo cáo")
    expect(result).to_contain_text("Không tìm thấy")
    assert w.sql(f"select count(*) from reports where tenant_id='{T}'") == "1"
    print(
        "PASS Chrome pre-payment report, lost receipt recovery, reload and safe unknown ID"
    )

    page.locator("#recipient").select_option(index=1)
    page.locator("#amount").fill("5000")
    click("Kiểm tra giao dịch")
    expect(page.locator("#title")).to_have_text("Xác nhận chuyển tiền")
    click("Xác nhận chuyển tiền")
    paid()
    transfer = app.wallet.active["id"]
    receipt = page.locator("#receipt").inner_text()
    subject.select_option(transfer)
    reason.select_option("URGENT_PAYMENT")
    click("Gửi báo cáo")
    expect(result).to_contain_text("Đã nhận báo cáo")
    second = str(UUID(page.locator("#report-id").input_value()))
    assert rid != second
    assert (
        w.sql(
            f"select transaction_id from reports where tenant_id='{T}' and id='{second}'"
        )
        == transfer
    )
    expect(history).to_have_count(2)
    for index in (2, 3, 4, 5):
        subject.select_option(index=index)
        reason.select_option("SUSPECTED_SCAM")
        click("Gửi báo cáo")
        if index < 5:
            expect(history).to_have_count(index + 1)
            expect(history.last).to_contain_text("Xem báo cáo")
    expect(result).to_contain_text("giới hạn")
    assert w.sql(f"select count(*) from reports where tenant_id='{T}'") == "5"
    assert page.locator("#receipt").inner_text() == receipt
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors, errors
    print(
        "PASS Chrome transaction report, owner quota, mobile width and unchanged receipt"
    )
    page.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with (
        sandbox(tls=True) as wallet,
        gateway(wallet.url, wallet.token(), verify=wallet.verify) as server,
        sync_playwright() as pw,
    ):
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with pw.chromium.launch(channel="chrome", headless=True) as chrome:
                verify(wallet, server, chrome)
        finally:
            server.shutdown()
