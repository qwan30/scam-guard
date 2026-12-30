"""Chrome recovery after losing successful Core responses and restarting Protect."""

import secrets
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import UUID

import requests
from playwright.sync_api import expect, sync_playwright

from run import check_journal
from sandbox import T, sandbox

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.protect.server import gateway  # noqa: E402


def verify(w, browser, state_path):
    token = w.token()
    key = secrets.token_bytes(32)
    calls = []
    previous_cookie = None

    @contextmanager
    def start(expected_title, drop=None):
        nonlocal previous_cookie
        with gateway(w.url, token, state_path=state_path, state_key=key) as app:
            request = app.wallet.session.request

            def intercept(method, url, **kwargs):
                response = request(method, url, **kwargs)
                if method == "POST" and url.startswith(w.url + "/transfers"):
                    path = url.removeprefix(w.url)
                    calls.append(
                        (
                            path,
                            kwargs["headers"]["Idempotency-Key"],
                            response.status_code,
                            response.json(),
                            response.headers.get("Idempotency-Replayed"),
                        )
                    )
                    if path == drop:
                        raise requests.ConnectionError("Simulated lost Core reply")
                return response

            app.wallet.session.request = intercept
            thread = Thread(target=app.serve_forever, daemon=True)
            thread.start()
            page = browser.new_page(
                viewport={"width": 375, "height": 812}, locale="vi-VN"
            )
            page.set_default_timeout(15000)
            try:
                if previous_cookie:
                    denied = requests.post(
                        app.origin + "/wallet",
                        headers={"Origin": app.origin},
                        cookies={"protect": previous_cookie},
                        json={"action": "open"},
                        timeout=5,
                    )
                    assert denied.status_code == 403
                    assert denied.json() == {"error": "AUTHENTICATION_REQUIRED"}
                page.goto(app.origin + "/#" + app.start)
                expect(page.locator("#title")).to_have_text(
                    expected_title, timeout=15000
                )
                current_cookie = next(
                    cookie["value"]
                    for cookie in page.context.cookies()
                    if cookie["name"] == "protect"
                )
                if previous_cookie:
                    assert current_cookie != previous_cookie
                previous_cookie = current_cookie
                yield page
            finally:
                page.close()
                app.shutdown()
                thread.join()

    with start("Tạo giao dịch", "/transfers") as page:
        page.locator("#recipient").select_option(index=1)
        page.locator("#amount").fill("5000")
        page.get_by_role("button", name="Kiểm tra giao dịch", exact=True).click()
        expect(page.locator("#title")).to_have_text("Cần kiểm tra trạng thái")
        assert len(calls) == 1 and calls[0][2] == 201
        transfer = str(UUID(calls[0][3]["transfer_id"]))

    confirm = f"/transfers/{transfer}/confirm"
    with start("Xác nhận chuyển tiền", confirm) as page:
        assert len(calls) == 2 and calls[0][:4] == calls[1][:4]
        assert calls[1][4] == "true"
        assert (
            w.sql(
                f"select count(*) from ledger_postings where tenant_id='{T}' and posting_type='PAYMENT'"
            )
            == "0"
        )
        page.get_by_role("button", name="Xác nhận chuyển tiền", exact=True).click()
        expect(page.locator("#title")).to_have_text("Cần kiểm tra trạng thái")
        assert len(calls) == 3 and calls[2][0] == confirm and calls[2][2] == 200
        assert calls[2][3]["state"] == "POSTED"

    with start("Đã chuyển tiền") as page:
        posting = w.sql(f"""select id from ledger_postings
            where tenant_id='{T}' and transfer_id='{transfer}' and posting_type='PAYMENT'""")
        assert str(UUID(posting)) == calls[2][3]["receipt_id"]
        expect(page.locator("#receipt")).to_contain_text(posting)
        page.reload()
        expect(page.locator("#receipt")).to_contain_text(posting)
        assert len(calls) == 3
        assert (
            w.sql(f"select count(*) from transfer_intents where tenant_id='{T}'") == "1"
        )
        assert (
            w.sql(
                f"select count(*) from ledger_postings where tenant_id='{T}' and posting_type='PAYMENT'"
            )
            == "1"
        )
        check_journal(w)
        print(
            "PASS Chrome gateway restarts reject old cookies, replay create with the original key and restore one posted receipt without resending confirmation"
        )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with (
        TemporaryDirectory() as folder,
        sandbox() as wallet,
        sync_playwright() as pw,
        pw.chromium.launch(channel="chrome", headless=True) as chrome,
    ):
        verify(wallet, chrome, Path(folder) / "protect.state")
