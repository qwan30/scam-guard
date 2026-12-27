"""Exercise optional owner-scoped payee verification against the live demo."""

from playwright.sync_api import expect, sync_playwright

from demo_protect import demo
from services.protect.server import Wallet
from run import check, check_journal, simultaneous
from run_incidents import payments
from sandbox import T, U, sandbox, uid


def verify(w):
    before = payments(w)
    with (
        demo(w) as server,
        sync_playwright() as pw,
        pw.chromium.launch(channel="chrome", headless=True) as chrome,
    ):
        page = chrome.new_page(viewport={"width": 320, "height": 740}, locale="vi-VN")
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(server.origin + "/#" + server.start)
        title = page.locator("#title")
        panel = page.locator("#payee-panel")
        result = page.locator("#payee-status")
        consent = page.locator("#payee-consent")
        verify = page.locator("#payee-verify")
        revoke = page.locator("#payee-withdraw")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        expect(title).to_have_text("Tạo giao dịch", timeout=15000)
        panel.locator("summary").click()
        expect(verify).to_be_hidden()
        expect(panel).to_contain_text("Tên gợi nhớ có thể khác")
        expect(result).to_contain_text("Chưa đối chiếu")
        assert w.sql("select count(*) from consents") == "0"
        outcomes = [
            "Tên dự kiến trong danh bạ khớp với tên đăng ký",
            "gần giống tên đăng ký",
            "không khớp với tên đăng ký",
            "Chưa thể đối chiếu tên",
        ]
        for n, expected in enumerate(outcomes, 1):
            page.locator("#recipient").select_option(index=n)
            page.locator("#amount").fill("5000")
            click("Kiểm tra giao dịch")
            expect(consent).to_be_visible(timeout=15000)
            expect(verify).to_be_disabled()
            expect(result).to_contain_text("Chưa đối chiếu")
            expect(page.locator("#payee-target")).to_contain_text(f"{n:04d}")
            recipient = page.locator("#payee").inner_text()
            consent.check()
            if n == 1:

                def lose(route):
                    if route.request.post_data_json["action"] != "payee-verify":
                        route.continue_()
                        return
                    assert route.fetch().json()["status"] == "MATCH"
                    route.abort()

                page.route("**/wallet", lose)
                verify.click()
                expect(result).to_contain_text("Chưa xác định")
                page.unroute("**/wallet", lose)
                page.reload()
                expect(title).to_have_text("Xác nhận chuyển tiền")
                panel.locator("summary").click()
            else:
                verify.click()
            expect(result).to_contain_text(expected, timeout=12000)
            expect(revoke).to_be_visible()
            expect(consent).not_to_be_checked()
            expect(page.locator("#payee")).to_have_text(recipient)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert w.sql("select count(*) from recipient_verifications") == str(n)
            if n == 1:
                w.sql(
                    f"update payee_directory set registered_name='Other' where tenant_id='{T}' and expected_name='An'"
                )
                page.locator("#payee-refresh").click()
                expect(result).to_contain_text("Kết quả đã hết hiệu lực")
                click("Cập nhật trạng thái")
                expect(title).to_have_text("Cần kiểm tra lại")
            click("Hủy giao dịch")
            expect(title).to_have_text("Đã hủy giao dịch")
            expect(verify).to_be_hidden()
            click("Giao dịch mới")
            expect(title).to_have_text("Tạo giao dịch")
        expect(revoke).to_be_visible()
        assert (
            w.sql(
                "select count(*) from consents where purpose='PAYEE_CHECK' and withdrawn_at is null"
            )
            == "1"
        )
        revoke.click()
        expect(result).to_contain_text("Đã rút lại")
        assert w.sql("select count(*) from consents where withdrawn_at is null") == "0"
        grant = dict(purpose="PAYEE_CHECK", policy_version="1")
        key = uid()
        original = check(w.call("/consents", grant, key=key), 201)
        for token in (w.token(user=U[:-1] + "2"), w.token(tenant=T[:-1] + "2")):
            other = Wallet(w.url, token, verify=w.verify)
            assert other.core("/internal/protect/payee-consent").json() == dict(
                active=False
            )
        page.locator("#payee-refresh").click()
        expect(result).to_contain_text("từ một yêu cầu trước")
        expect(panel).not_to_contain_text(original["id"])
        cancel = "/internal/protect/cancel-payee-grant"
        pending = uid()
        with server.wallet.lock:
            assert server.wallet.core(cancel, (pending, None, None)).status_code == 200
            assert (
                check(w.call("/consents", grant, key=pending), 409)["error_code"]
                == "STATE_CONFLICT"
            )
            assert (
                check(w.call("/consents/" + original["id"]), 200)["status"] == "ACTIVE"
            )

            def race(n):
                if n:
                    return server.wallet.core(cancel, (key, None, None))
                return w.call(
                    "/consents/" + original["id"] + "/withdraw", key=uid(), tag='"1"'
                )

            regular, interrupted = simultaneous(2, race)
        assert regular.status_code in (200, 412) and interrupted.status_code == 200
        assert (
            check(w.call("/consents/" + original["id"]), 200)["status"] == "WITHDRAWN"
        )
        page.locator("#payee-refresh").click()
        expect(result).to_contain_text("Đã rút lại")
        print(
            "PASS owner-only grant recovery, delayed grant cancellation, concurrent regular and interrupted withdrawal"
        )
        assert payments(w) == before and not errors, errors
        check_journal(w)
        print(
            "PASS 320px Chrome explicit payee consent, four directory outcomes, lost reply, stale read, unchanged recipients and withdrawal after cancellation with zero postings"
        )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox(tls=True) as wallet:
        verify(wallet)
