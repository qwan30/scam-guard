"""Exercise the Vietnamese transfer surface against an isolated Core and database."""

import sys
import time
from pathlib import Path
from threading import Thread

import requests
from playwright.sync_api import sync_playwright, expect
from sandbox import T, sandbox
from demo_protect import issue

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.protect.server import gateway  # noqa: E402


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cases"))
from run_cases import analyst, check, uid  # noqa: E402


def provision_staff(w):
    author, token = analyst(w)
    reviewer, peer = analyst(w)
    w.sql(f"""insert into role_grants(tenant_id,id,user_id,role,scope,granted_at)
              values('{T}',gen_random_uuid(),'{reviewer}','REVIEWER','CASE_QUEUE',now())""")
    return author, token, peer


def decide(w, intent, disposition, staff):
    author, token, peer = staff
    cid = w.sql(
        f"select case_id from review_requests where tenant_id='{T}' and intent_id='{intent}'"
    )
    base = "/cases/" + cid
    check(
        w.call(
            base + "/assign", {"assignee_id": author}, key=uid(), tag='"1"', token=token
        ),
        200,
    )
    (item,) = check(w.call(base + "/review-requests", token=token), 200)["items"]
    assert item["intent_id"] == intent
    route = "/review-requests/" + item["id"]
    body = dict(review_request_id=item["id"], reason_code="MANUAL_REVIEW")
    check(
        w.call(
            route + "/proposals",
            dict(body, disposition=disposition),
            key=uid(),
            tag=f'"{item["version"]}"',
            token=token,
        ),
        200,
    )
    pending = check(w.call(route, token=peer), 200)
    check(
        w.call(
            route + "/approvals",
            dict(body, proposal_hash=pending["proposal_hash"]),
            key=uid(),
            tag=f'"{pending["version"]}"',
            token=peer,
        ),
        200,
    )


def verify(w, app, browser):
    page = browser.new_page(viewport={"width": 375, "height": 812}, locale="vi-VN")
    page.set_default_timeout(9000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))

    def click(text, timeout=9000):
        button = page.get_by_role("button", name=text, exact=True)
        expect(button).to_be_visible(timeout=timeout)
        expect(button).to_be_enabled(timeout=timeout)
        button.click()

    def title(text):
        expect(page.locator("#title")).to_have_text(text, timeout=10000)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

    def draft(n):
        title("Tạo giao dịch")
        page.locator("#recipient").select_option(index=n)
        page.locator("#amount").fill("5000")
        click("Kiểm tra giao dịch")

    assert (
        requests.post(
            app.origin + "/wallet", json={"action": "open"}, timeout=5
        ).status_code
        == 403
    )
    code = app.start
    page.goto(app.origin + "/#" + code)
    title("Tạo giao dịch")
    assert page.url == app.origin + "/" and not page.evaluate("document.cookie")
    assert (
        requests.post(
            app.origin + "/start",
            headers={"Origin": app.origin},
            json={"code": code},
            timeout=5,
        ).status_code
        == 403
    )
    print("PASS loopback session, one-time bootstrap and missing origin rejection")

    for width in (360, 768, 1024, 1280, 1600, 375):
        page.set_viewport_size({"width": width, "height": 812})
        for panel in ("check-panel", "report-panel"):
            summary = page.locator(f"#{panel} summary")
            expect(summary).to_be_visible()
            assert summary.bounding_box()["height"] >= 44, (panel, width)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    report = page.locator("#report-panel summary")
    report.press("Enter")
    expect(page.locator("#report-form")).to_be_visible()
    report.press("Space")
    expect(page.locator("#report-form")).to_be_hidden()
    expect(report).to_be_focused()
    print("PASS 12 disclosure targets at six widths and keyboard report toggle")

    page.locator("#check-panel summary").press("Enter")
    expect(page.locator("#url-scan-form")).to_be_visible()
    page.locator("#url-scan-input").fill("http://bit.ly/example")
    click("Kiểm tra liên kết")
    expect(page.locator("#url-scan-result")).to_contain_text("Có tín hiệu đáng ngờ")
    expect(page.locator("#url-scan-result")).to_contain_text(
        "SHORTENER: short-link host hides the final destination"
    )
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert (
        page.evaluate("document.activeElement && document.activeElement.id")
        == "url-scan-result"
    )
    page.locator("#url-scan-input").fill("http://127.0.0.1/")
    click("Kiểm tra liên kết")
    expect(page.locator("#url-scan-result")).to_contain_text(
        "Liên kết không hợp lệ hoặc trỏ đến địa chỉ nội bộ"
    )
    print("PASS URL scanner verdict, explainable reason and private-host rejection")

    def while_typing(route):
        response = route.fetch()
        page.locator("#amount").fill("500")
        route.fulfill(response=response)

    page.route("**/wallet", while_typing, times=1)
    click("Xem thông báo mới nhất")
    expect(page.locator("#inbox-status")).to_have_text("Chưa có thông báo.")
    page.keyboard.type("00")
    expect(page.locator("#amount")).to_have_value("50000")
    print("PASS delayed inbox response preserves amount input focus and digits")
    draft(1)
    title("Xác nhận chuyển tiền")

    def lose_reply(route):
        assert route.request.post_data_json["action"] == "confirm"
        response = route.fetch()
        assert response.json()["transfer"]["state"] == "POSTED"
        route.abort()

    page.route("**/wallet", lose_reply, times=1)
    click("Xác nhận chuyển tiền")
    title("Cần kiểm tra trạng thái")
    page.reload()
    title("Đã chuyển tiền")
    receipt = page.locator("#receipt").inner_text()
    posting = w.sql(
        f"SELECT id FROM ledger_postings WHERE tenant_id='{T}' AND posting_type='PAYMENT'"
    )
    assert posting and posting in receipt
    page.reload()
    title("Đã chuyển tiền")
    assert page.locator("#receipt").inner_text() == receipt
    print("PASS ALLOW lost confirmation response, reload and stable receipt")
    click("Giao dịch mới")
    for n in [2, 7, 3]:
        draft(n)
        if n == 3:
            title("Xác minh danh tính")
            proof = issue(w, app)
            assert proof
            page.locator("#code").fill(proof)
            click("Xác minh danh tính")
        else:
            title("Kiểm tra người nhận")
            expect(
                page.get_by_role("button", name="Xác nhận chuyển tiền")
            ).to_have_count(0)
            if n == 7:
                expect(page.locator("#notice")).to_contain_text("Thông tin còn thiếu")
            expect(page.locator("#notice")).to_contain_text(
                ". Hãy gọi cho người nhận qua số bạn đã biết"
            )
            page.get_by_role("button", name="Tôi đã kiểm tra người nhận").dblclick(
                delay=145
            )
        expect(page.get_by_role("button", name="Xác nhận chuyển tiền")).to_be_visible()
        expect(page.get_by_role("button", name="Xác nhận chuyển tiền")).to_be_enabled()
        assert (
            w.sql(
                f"SELECT count(*) FROM ledger_postings WHERE tenant_id='{T}' AND transfer_id='{app.wallet.active['id']}'"
            )
            == "0"
        )
        page.reload()
        if n == 3:
            expect(page.locator("#notice")).to_contain_text("Đã xác minh danh tính")
        else:
            title("Đã ghi nhận xác nhận cảnh báo")
        click("Xác nhận chuyển tiền")
        title("Đã chuyển tiền")
        click("Giao dịch mới")
    print(
        "PASS WARN, DEGRADED and STEP_UP with external fixture proof, reload after completion and explicit confirm"
    )
    for n in [4, 5, 6, 8]:
        draft(n)
        title(
            {4: "Đang chờ xem xét", 5: "Giao dịch bị từ chối"}.get(
                n, "Cần kiểm tra lại"
            )
        )
        expect(page.get_by_role("button", name="Xác nhận chuyển tiền")).to_have_count(0)
        if n == 6:
            w.sql("""CREATE FUNCTION reject_decision() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN RAISE EXCEPTION 'fixture persistence outage' USING ERRCODE='08006'; END $$;
                CREATE TRIGGER persistence_outage BEFORE INSERT ON risk_decisions
                FOR EACH ROW EXECUTE FUNCTION reject_decision()""")
            try:
                click("Đánh giá lại")
                title("Cần kiểm tra trạng thái")
            finally:
                w.sql("DROP TRIGGER persistence_outage ON risk_decisions")
            old = app.wallet.pending
            assert old[0] == "reevaluate"
            page.reload()
            expect(page.locator("#error")).to_contain_text("đang được xử lý")
            assert app.wallet.pending == old
            time.sleep(35)
            recovered = False
            last_error = ""
            for attempt in range(12):
                status_button = page.get_by_role(
                    "button", name="Kiểm tra trạng thái", exact=True
                )
                expect(status_button).to_be_visible(timeout=20000)
                expect(status_button).to_be_enabled(timeout=20000)
                status_button.click()
                try:
                    expect(page.locator("#title")).to_have_text(
                        "Cần kiểm tra lại", timeout=5000
                    )
                    recovered = True
                    break
                except AssertionError:
                    last_error = page.locator("#error").inner_text()
                    assert "đang được xử lý" in last_error, last_error
                    if attempt < 11:
                        page.wait_for_timeout(5000)
            assert recovered, f"K4 did not recover after status retries: {last_error}"
            assert app.wallet.pending is None
            print(
                "PASS K4 browser GET and same-key reevaluation across lease expiry after failed decision write"
            )
        if n != 5:
            click("Hủy giao dịch")
            title("Đã hủy giao dịch")
        click("Giao dịch mới")
    title("Tạo giao dịch")
    assert (
        w.sql(
            f"SELECT count(*) FROM ledger_postings WHERE tenant_id='{T}' AND posting_type='PAYMENT'"
        )
        == "4"
    )
    assert not errors, errors
    print(
        "PASS HELD, DENIED, RETRY_REQUIRED, UNAVAILABLE, cancellation and exactly four postings across eight intents"
    )
    staff = provision_staff(w)
    for outcome in ("DENY", "RELEASE"):
        draft(4)
        title("Đang chờ xem xét")
        intent = app.wallet.active["id"]

        def payments():
            return w.sql(
                f"SELECT count(*) FROM ledger_postings WHERE tenant_id='{T}' AND transfer_id='{intent}'"
            )

        decide(w, intent, outcome, staff)
        assert payments() == "0"
        click("Cập nhật trạng thái")
        expected = (
            "Giao dịch bị từ chối" if outcome == "DENY" else "Xác nhận chuyển tiền"
        )
        title(expected)
        page.reload()
        title(expected)
        assert payments() == "0"
        if outcome == "DENY":
            expect(
                page.get_by_role("button", name="Xác nhận chuyển tiền")
            ).to_have_count(0)
            click("Giao dịch mới")
        else:
            expect(page.locator("#notice")).to_contain_text(
                "Giao dịch có thể tiếp tục. Tiền chưa chuyển."
            )
            click("Xác nhận chuyển tiền")
            title("Đã chuyển tiền")
            page.reload()
            title("Đã chuyển tiền")
            assert payments() == "1"
        print(
            f"PASS HELD {outcome} via assigned analyst and peer API, refresh and reload without posting, explicit payer confirmation only on release"
        )
    assert not errors, errors
    click("Xem thông báo mới nhất")
    rows = page.locator("#messages li")
    expect(rows).to_have_count(5)
    expect(rows.first).to_contain_text("đã được ghi sổ")
    first = w.sql(
        f"select id from customer_notifications where tenant_id='{T}' order by created_at desc,id desc limit 1"
    )
    rows.first.get_by_role("button", name="Đánh dấu đã đọc").click()
    expect(rows.first).to_contain_text("Đã đọc lúc")
    assert (
        w.sql(
            f"select delivery_status from customer_notifications where id='{first}' and acknowledged_at is not null"
        )
        == "PENDING"
    )
    click("Xem thông báo cũ hơn")
    expect(page.locator("#messages li").first).not_to_contain_text("Đã đọc lúc")
    page.reload()
    title("Đã chuyển tiền")
    click("Xem thông báo mới nhất")
    expect(rows.first).to_contain_text("Đã đọc lúc")
    assert payments() == "1" and not errors
    print(
        "PASS in-app notification pagination, pending acknowledgment, reload and unchanged posting"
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
        server_thread = Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        try:
            with pw.chromium.launch(channel="chrome", headless=True) as chrome:
                verify(wallet, server, chrome)
        finally:
            server.shutdown()
            server.server_close()
            server_thread.join(timeout=5)
