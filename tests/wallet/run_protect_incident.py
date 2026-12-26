"""Exercise incident recovery and tracking against disposable wallet Core."""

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
    page.locator("#recipient").select_option(index=1)
    page.locator("#amount").fill("5000")
    click("Kiểm tra giao dịch")
    expect(page.locator("#title")).to_have_text("Xác nhận chuyển tiền")
    expect(page.locator("#support")).to_be_hidden()
    click("Xác nhận chuyển tiền")
    paid()
    transfer = app.wallet.active["id"]
    receipt = page.locator("#receipt").inner_text()
    page.locator("#support summary").click()
    for snippet in (
        "Dừng chuyển thêm tiền",
        "kênh chính thức",
        "không tự động hoàn tiền",
    ):
        expect(page.locator("#support")).to_contain_text(snippet)

    def lose_receipt(route):
        assert route.request.post_data_json["action"] == "incident-submit"
        result = route.fetch().json()
        assert result["status"] == "RECEIVED" and result["version"] == 1
        route.abort()

    page.route("**/wallet", lose_receipt, times=1)
    click("Gửi yêu cầu hỗ trợ giao dịch này")
    expect(page.locator("#support-result")).to_contain_text("Chưa xác định kết quả gửi")
    expect(page.get_by_role("button", name="Giao dịch mới")).to_have_count(0)
    assert app.wallet.perform("new", {"id": transfer})["incident"]
    click("Kiểm tra lại yêu cầu")
    expect(page.locator("#support-result")).to_contain_text("Mã yêu cầu")
    ref = w.sql(
        f"select id from incidents where tenant_id='{T}' and original_ref='{transfer}'"
    )
    assert str(UUID(ref)) == ref
    page.reload()
    paid()
    expect(page.locator("#submit-incident")).to_be_hidden()
    expect(page.locator("#support-result")).to_contain_text(ref)
    expect(page.locator("#reference")).to_have_value(ref)
    assert page.locator("#receipt").inner_text() == receipt
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print(
        "PASS incident submission from posted transfer, lost reply, same receipt after retry and reload"
    )
    click("Giao dịch mới")
    expect(page.locator("#title")).to_have_text("Tạo giao dịch")
    expect(page.locator("#support")).to_be_hidden()
    click("Tra cứu yêu cầu")
    expect(page.locator("#timeline li")).to_have_count(1)
    expect(page.locator("#timeline li")).to_contain_text("Đã tiếp nhận")
    page.locator("#reference").fill(str(uuid4()))
    expect(page.locator("#timeline li")).to_have_count(0)
    click("Tra cứu yêu cầu")
    expect(page.locator("#incident-state")).to_contain_text("Không thể tra cứu")
    click("Xem thông báo mới nhất")
    expect(page.locator("#messages li").first).to_contain_text(
        "Yêu cầu hỗ trợ · Đã tiếp nhận"
    )
    assert w.sql(f"select count(*) from incidents where tenant_id='{T}'") == "1"
    assert (
        w.sql(
            f"select count(*) from ledger_postings where tenant_id='{T}' and transfer_id='{transfer}'"
        )
        == "1"
    )
    assert not errors, errors
    print(
        "PASS incident timeline, safe unknown ID, inbox and unchanged original posting"
    )
    page.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with (
        sandbox() as wallet,
        gateway(wallet.url, wallet.token()) as server,
        sync_playwright() as pw,
    ):
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with pw.chromium.launch(channel="chrome", headless=True) as chrome:
                verify(wallet, server, chrome)
        finally:
            server.shutdown()
