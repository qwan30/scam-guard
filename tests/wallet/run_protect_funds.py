"""RC-T13 through Protect, assigned review, Core and the payment journal."""

from threading import Thread
from unittest.mock import patch

import requests
from playwright.sync_api import expect, sync_playwright

from run import check, check_journal, create, problem, send
from run_incidents import payments
from run_protect import decide, gateway, provision_staff
from sandbox import T, sandbox


def exercise(w, app, page, staff, amount, loss):
    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def balance():
        return check(w.call("/wallet/accounts"), 200)["items"][0]["balance_minor"]

    title = page.locator("#title")
    notice = page.locator("#notice")
    expect(title).to_have_text("Tạo giao dịch")
    before = balance()
    assert amount <= before < 2 * amount
    page.locator("#recipient").select_option(index=4)
    page.locator("#amount").fill(str(amount))
    click("Kiểm tra giao dịch")
    expect(title).to_have_text("Đang chờ xem xét")
    expect(notice).to_contain_text(
        "Tiền chưa chuyển. Số dư chưa bị giữ và sẽ được kiểm tra lại khi xác nhận"
    )
    intent = app.wallet.active["id"]
    route = "/transfers/" + intent

    def compete(expected):
        assert check(w.call(route), 200)["state"] == expected
        assert balance() == before
        check(send(w, create(w, 1, amount=amount)), 200)
        assert check(w.call(route), 200)["state"] == expected
        assert balance() == before - amount
        return payments(w)

    during_hold = loss != "browser"
    if during_hold:
        saved = compete("HELD")
    decide(w, intent, "RELEASE", staff)
    click("Cập nhật trạng thái")
    expect(title).to_have_text("Xác nhận chuyển tiền")
    released = w.call(route)
    decision = check(released, 200)["decision_id"]
    if not during_hold:
        saved = compete("ALLOW_READY")
    assert payments(w) == saved and balance() == before - amount
    if loss == "browser":

        def drop(response):
            assert response.request.post_data_json["action"] == "confirm"
            response.fetch()
            response.abort()

        page.route("**/wallet", drop, times=1)

    confirmations = []
    core = app.wallet.core

    def record(path, command=None):
        result = core(path, command)
        if path == route + "/confirm":
            confirmations.append(result)
            if loss == "core":
                raise requests.Timeout()
        return result

    with patch.object(app.wallet, "core", record):
        click("Xác nhận chuyển tiền")
        if loss:
            expect(title).to_have_text("Cần kiểm tra trạng thái")
            page.reload()
        expect(title).to_have_text("Cần kiểm tra lại")
        (failure,) = confirmations
        problem(failure, 422, "INSUFFICIENT_FUNDS_AFTER_REVIEW")
        for reload in (False, True):
            if reload:
                page.reload()
            expect(notice).to_have_text(
                "Số dư không đủ khi xác nhận sau khi duyệt. Tiền chưa chuyển. Hãy kiểm tra số dư rồi chọn Đánh giá lại hoặc hủy giao dịch."
            )
            expect(
                page.get_by_role("button", name="Xác nhận chuyển tiền")
            ).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert app.wallet.active["id"] == intent
        assert len(confirmations) == 1

    retry = check(w.call(route), 200)
    assert (
        retry["state"] == "RETRY_REQUIRED" and "CONFIRM" not in retry["allowed_actions"]
    )

    def revoked():
        assert (
            w.sql(f"""select status,consumed_at is null from review_grants
            where tenant_id='{T}' and intent_id='{intent}'""")
            == "REVOKED|t"
        )
        assert (
            w.sql(f"""select count(*) from payment_authorizations
            where tenant_id='{T}' and intent_id='{intent}'""")
            == "0"
        )
        assert payments(w) == saved and balance() == before - amount

    revoked()
    assert retry["user_notice"]["message_key"] == "INSUFFICIENT_FUNDS_AFTER_REVIEW"
    problem(send(w, released), 412, "VERSION_CONFLICT")
    assert check(w.call(route), 200) == retry
    revoked()
    click("Đánh giá lại")
    expect(title).to_have_text("Đang chờ xem xét")
    expect(notice).not_to_contain_text("Số dư không đủ")
    fresh = check(w.call(route), 200)
    assert fresh["state"] == "HELD" and fresh["decision_id"] != decision
    assert "CONFIRM" not in fresh["allowed_actions"]
    assert fresh["user_notice"]["message_key"] != "INSUFFICIENT_FUNDS_AFTER_REVIEW"
    click("Hủy giao dịch")
    expect(title).to_have_text("Đã hủy giao dịch")
    assert check(w.call(route), 200)["state"] == "CANCELLED"
    revoked()
    check_journal(w)
    print(
        "PASS RC-T13",
        f"loss={loss} debit={'HELD' if during_hold else 'ALLOW_READY'}",
        "422, reload, revoked unused grant, stale 412, fresh HOLD, cancellation and only the competing debit",
    )
    click("Giao dịch mới")


def verify(w):
    with (
        gateway(w.url, w.token(), verify=w.verify) as app,
        sync_playwright() as pw,
        pw.chromium.launch(channel="chrome", headless=True) as chrome,
    ):
        Thread(target=app.serve_forever, daemon=True).start()
        try:
            page = chrome.new_page(
                viewport={"width": 320, "height": 740}, locale="vi-VN"
            )
            page.set_default_timeout(15000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(app.origin + "/#" + app.start)
            staff = provision_staff(w)
            exercise(w, app, page, staff, 6000000, "core")
            exercise(w, app, page, staff, 3000000, "browser")
            exercise(w, app, page, staff, 750000, None)
            assert not errors, errors
        finally:
            app.shutdown()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox(tls=True) as wallet:
        verify(wallet)
