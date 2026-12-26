"""Exercise appeal submission and tracking against disposable wallet Core."""

import sys
from pathlib import Path
from threading import Thread
from uuid import UUID, uuid4

from playwright.sync_api import expect, sync_playwright
from sandbox import T, sandbox, uid
from run_incidents import analyst
from run_appeals import service

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.protect.server import gateway  # noqa: E402


def verify(w, app, browser):
    page = browser.new_page(viewport={"width": 375, "height": 812}, locale="vi-VN")
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(10000)

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    page.goto(app.origin + "/#" + app.start)
    page.locator("#recipient").select_option(index=5)
    page.locator("#amount").fill("5000")
    click("Kiểm tra giao dịch")
    expect(page.locator("#title")).to_have_text("Giao dịch bị từ chối")
    transfer = app.wallet.active["id"]
    page.locator("#dispute summary").click()
    expect(page.locator("#dispute")).to_contain_text("không mở lại giao dịch")

    def lost(route):
        assert route.request.post_data_json["action"] == "appeal-submit"
        result = route.fetch().json()
        assert result["status"] == "SUBMITTED"
        route.abort()

    page.route("**/wallet", lost, times=1)
    click("Khiếu nại quyết định từ chối")
    expect(page.locator("#appeal-update")).to_contain_text("Chưa xác định")
    click("Giao dịch mới")
    expect(page.locator("#title")).to_have_text("Tạo giao dịch")
    click("Kiểm tra lại khiếu nại")
    expect(page.locator("#appeal-update")).to_contain_text("Đã tiếp nhận")
    ref = w.sql(
        f"select id from appeals where tenant_id='{T}' and original_ref='{transfer}'"
    )
    assert str(UUID(ref)) == ref
    page.reload()
    expect(page.locator("#appeal-receipts")).to_contain_text(ref)
    click("Xem trạng thái khiếu nại")
    expect(page.locator("#appeal-state")).to_contain_text("Đã tiếp nhận")
    expect(page.locator("#appeal-state")).to_contain_text(ref)
    page.locator("#appeal-ref").fill(str(uuid4()))
    click("Tra cứu khiếu nại")
    expect(page.locator("#appeal-state")).to_contain_text("Không thể tra cứu")
    assert (
        w.sql(
            f"select state from transfer_intents where tenant_id='{T}' and id='{transfer}'"
        )
        == "DENIED"
    )
    assert (
        w.sql(
            f"select count(*) from ledger_postings where tenant_id='{T}' and transfer_id='{transfer}'"
        )
        == "0"
    )
    print(
        "PASS denied appeal survives lost reply, new draft, retry and reload with no posting"
    )

    page.locator("#recipient").select_option(index=1)
    page.locator("#amount").fill("5000")
    click("Kiểm tra giao dịch")
    expect(page.locator("#title")).to_have_text("Xác nhận chuyển tiền")
    expect(page.locator("#dispute")).to_be_hidden()
    click("Xác nhận chuyển tiền")
    expect(page.locator("#title")).to_have_text("Đã chuyển tiền")
    paid = app.wallet.active["id"]
    posting = w.sql(
        f"select id from ledger_postings where tenant_id='{T}' and transfer_id='{paid}'"
    )
    page.locator("#support summary").click()
    click("Gửi yêu cầu hỗ trợ giao dịch này")
    expect(page.locator("#support-result")).to_contain_text("Mã yêu cầu")
    incident = page.locator("#reference").input_value()
    assert str(UUID(incident)) == incident
    click("Tra cứu yêu cầu")
    expect(page.locator("#incident-state")).to_contain_text("Đã tiếp nhận")
    expect(page.locator("#dispute-outcome")).to_be_hidden()
    actor, _ = analyst(w)
    for version, action in enumerate(["triage", "investigate", "record_outcome"], 1):
        evidence = f"'{posting}','INCONCLUSIVE'" if version == 3 else "NULL,NULL"
        assert (
            w.sql(f"""begin;
          set local role sentinel_wallet;
          set local app.tenant_id='{T}';
          set local app.user_id='{actor}';
          select incident_act('{actor}',now()+interval '1 hour','{incident}',{version},
             '{action}',{evidence},'{uid().replace("-", "")}');
          commit;""")
            == "OK"
        )
    click("Tra cứu yêu cầu")
    expect(page.locator("#incident-state")).to_contain_text("Đã có kết quả")
    page.locator("#dispute-outcome summary").click()
    click("Khiếu nại kết quả hỗ trợ")
    expect(page.locator("#appeal-receipts li")).to_have_count(2)
    appeal = w.sql(
        f"select id from appeals where tenant_id='{T}' and original_ref='{incident}'"
    )
    assert str(UUID(appeal)) == appeal
    assert service(w, incident, 4, "close") == "OK"
    click("Tra cứu yêu cầu")
    expect(page.locator("#incident-state")).to_contain_text("Đã đóng")
    page.locator("#dispute-outcome summary").click()
    with page.expect_response(lambda r: r.url.endswith("/wallet")) as pending:
        click("Khiếu nại kết quả hỗ trợ")
    assert pending.value.json()["id"] == appeal
    expect(page.locator("#appeal-update")).to_contain_text("Đã tiếp nhận")
    expect(page.locator("#appeal-receipts li")).to_have_count(2)
    print("PASS same outcome receipt across OUTCOME_READY and CLOSED")
    expect(page.locator("#appeal-receipts li").first).to_contain_text(appeal)
    click("Xem thông báo mới nhất")
    expect(page.locator("#messages")).to_contain_text("Khiếu nại · Đã tiếp nhận")
    assert (
        w.sql(
            f"select id from ledger_postings where tenant_id='{T}' and transfer_id='{paid}'"
        )
        == posting
    )
    assert w.sql(f"select count(*) from appeals where tenant_id='{T}'") == "2"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    print(
        "PASS incident appeal after analyst outcome, two distinct receipts, inbox and unchanged payment"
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
