"""Exercise the interactive demo with live workers and a synthetic QR fixture."""

import subprocess
import time
from pathlib import Path
from threading import Event
from unittest.mock import patch
from uuid import UUID

import requests
from playwright.sync_api import expect, sync_playwright
from demo_protect import demo, CheckWorker
from run import check, check_journal, control, problem, send
from run_incidents import payments
from sandbox import T, sandbox


def verify(w):
    terminate = Event()
    original = CheckWorker.expire

    def fail_on_signal(worker):
        if terminate.is_set():
            raise RuntimeError("SYNTHETIC_PRIVATE_ERROR")
        return original(worker)

    with patch.object(CheckWorker, "expire", fail_on_signal):
        try:
            exercise(w, terminate)
        except RuntimeError as exc:
            assert str(exc) == "Demo worker stopped (check)" and terminate.is_set()
            print(
                "PASS stopped demo rejects new HTTP requests after worker failure and suppresses exception details"
            )
        else:
            raise AssertionError("Demo worker failure was swallowed")


def exercise(w, terminate):
    before = payments(w)
    png = subprocess.check_output(
        [
            "docker",
            "run",
            "--rm",
            "--network=none",
            "scamguard-decoder:fixtures",
            "PNG",
        ],
        timeout=45,
    )
    with (
        demo(w) as server,
        sync_playwright() as pw,
        pw.chromium.launch(channel="chrome", headless=True) as browser,
    ):
        page = browser.new_page(viewport={"width": 375, "height": 812})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.clock.install()
        page.goto(server.origin + "/#" + server.start)
        expect(page.locator("#title")).to_have_text("Tạo giao dịch", timeout=15000)
        page.locator("#deletion-panel summary").click()
        expect(page.locator("#deletion-status")).to_contain_text(
            "Chưa có yêu cầu xóa ảnh"
        )
        page.locator("#deletion-panel summary").click()
        page.locator("#check-panel summary").click()
        page.locator("#check-text").fill("Gửi mã OTP để chuyển khoản")
        page.locator("#check-image").set_input_files(
            dict(name="synthetic.png", mimeType="image/png", buffer=png)
        )
        page.locator("#check-consent").check()
        page.locator("#check-submit").click()
        expect(page.locator("#check-advice")).to_contain_text(
            "kênh chính thức", timeout=60000
        )
        with server.wallet.lock:
            jid = str(UUID(server.wallet.scam["id"]))
            eid = str(UUID(server.wallet.scam["eid"]))
        assert check(w.call("/scam-checks/" + jid), 200)["status"] == "READY"
        root = Path(w.env["WALLET_OBJECT_ROOT"]) / T / "EVIDENCE_CHECK" / eid
        assert any(p.is_file() for p in root.rglob("*"))
        print(
            "PASS demo automatic mixed check with isolated OCR and scoped check worker"
        )

        def click(title):
            page.get_by_role("button", name=title, exact=True).click()

        title = page.locator("#title")
        link = page.locator("#check-link")
        note = page.locator("#check-link-status")
        expect(link).to_be_hidden()
        page.locator("#recipient").select_option(index=2)
        page.locator("#amount").fill("5000000")
        click("Kiểm tra giao dịch")
        expect(title).to_have_text("Kiểm tra người nhận", timeout=15000)
        click("Tôi đã kiểm tra người nhận")
        expect(title).to_have_text("Đã ghi nhận xác nhận cảnh báo")
        expect(note).to_contain_text("5.000.000")
        expect(note).to_contain_text("Bình")
        link.focus()
        with page.expect_response(
            lambda response: (
                response.url.endswith("/wallet")
                and response.request.post_data_json["action"] == "link-status"
            )
        ):
            page.clock.fast_forward(15100)
        expect(link).to_be_focused()
        with server.wallet.lock:
            tid = str(UUID(server.wallet.active["id"]))
            completion = server.wallet.completion[1]
        previous = w.call("/transfers/" + tid)
        assert "CONFIRM" in check(previous, 200)["allowed_actions"]
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

        def lose_link(route):
            if route.request.post_data_json["action"] != "link":
                route.continue_()
                return
            result = route.fetch().json()
            assert result["transfer"]["intent_version"] == 2
            route.abort()

        page.route("**/wallet", lose_link)
        link.click()
        expect(title).to_have_text("Cần kiểm tra trạng thái", timeout=18000)
        page.unroute("**/wallet", lose_link)

        def delay_checks(route):
            time.sleep(0.5)
            route.continue_()

        page.route("**/checks.js", delay_checks, times=1)
        page.reload()
        expect(title).to_have_text("Kiểm tra người nhận", timeout=15000)
        page.locator("#check-panel summary").click()
        expect(note).to_contain_text("Đã gắn ảnh")
        expect(note).not_to_contain_text(eid)
        expect(link).to_be_hidden()
        assert (
            w.sql(f"""SELECT count(*) FROM evidence_bindings b JOIN scam_checks j
            ON j.tenant_id=b.tenant_id AND j.id='{jid}'
            WHERE b.tenant_id='{T}' AND b.intent_id='{tid}' AND b.evidence_id='{eid}'
              AND b.evidence_revision=(j.source_refs->0->>'revision')::bigint
              AND b.binding_status='ACTIVE' AND b.relationship='CANDIDATE'""")
            == "1"
        )
        fresh = check(w.call("/transfers/" + tid), 200)
        assert fresh["decision_id"] != previous.json()["decision_id"]
        assert "CONFIRM_WARNING" in fresh["allowed_actions"]
        problem(
            send(
                w, previous, body=dict(control(previous), completion_ids=[completion])
            ),
            412,
            "VERSION_CONFLICT",
        )
        click("Hủy giao dịch")
        expect(title).to_have_text("Đã hủy giao dịch")
        expect(link).to_be_hidden()
        assert payments(w) == before and not errors, errors
        click("Giao dịch mới")
        expect(title).to_have_text("Tạo giao dịch")
        print(
            "PASS Chrome selected image, exact revision, lost response, fresh WARN, rejected stale confirmation, cancellation without posting"
        )
        page.locator("#recipient").select_option(index=1)
        page.locator("#amount").fill("5000")
        click("Kiểm tra giao dịch")
        expect(title).to_have_text("Xác nhận chuyển tiền")
        expect(link).to_be_visible()
        held = {}

        def hold_reply(route):
            action = route.request.post_data_json["action"]
            if action in ("link", "check-withdraw"):
                held[action] = (route, route.fetch())
            else:
                route.continue_()

        page.route("**/wallet", hold_reply)

        def hold_click(button, action):
            button.click()
            for _ in range(100):
                if action in held:
                    return held[action]
                page.wait_for_timeout(50)
            raise AssertionError(action)

        first, bound = hold_click(link, "link")
        assert bound.json()["transfer"]["intent_version"] == 2
        second, revoked = hold_click(page.locator("#check-withdraw"), "check-withdraw")
        assert revoked.json()["status"] == "WITHDRAWN"
        page.locator("#check-panel summary").click()
        second.fulfill(response=revoked)
        expect(page.locator("#check-withdraw")).to_be_enabled()
        with page.expect_response(
            lambda r: (
                r.url.endswith("/wallet")
                and r.request.post_data_json["action"] == "sync-transfer"
            )
        ) as refreshed:
            first.fulfill(response=bound)
        assert refreshed.value.json()["transfer"]["intent_version"] == 3
        page.unroute("**/wallet", hold_reply)
        expect(page.get_by_role("button", name="Hủy giao dịch")).to_be_enabled()
        click("Hủy giao dịch")
        expect(title).to_have_text("Đã hủy giao dịch")
        click("Giao dịch mới")
        expect(title).to_have_text("Tạo giao dịch")
        print(
            "PASS Chrome closed panel during withdrawal discards delayed link response and cancels the latest intent"
        )
        page.locator("#check-panel summary").click()
        expect(page.locator("#check-status")).to_contain_text(
            "Đã rút lại", timeout=15000
        )
        assert check(w.call("/scam-checks/" + jid), 200)["status"] == "EXPIRED"
        rid = str(
            UUID(
                w.sql(
                    f"select id from deletion_requests where tenant_id='{T}' and source_ref='{eid}'"
                )
            )
        )
        for _ in range(40):
            receipt = check(w.call("/deletion-requests/" + rid), 200)
            if receipt["status"] == "COMPLETED_ONLINE":
                break
            time.sleep(0.5)
        assert (
            receipt["status"] == "COMPLETED_ONLINE"
            and receipt["exception_code"] == "BACKUP_PENDING"
        ), receipt["status"]
        assert not any(p.is_file() for p in root.rglob("*"))
        assert (
            w.sql(f"select count(*) from evidence_results where evidence_id='{eid}'")
            == "0"
        )
        page.reload()
        expect(page.locator("#title")).to_have_text("Tạo giao dịch", timeout=15000)
        page.locator("#deletion-panel summary").click()
        history = page.locator("#deletion-list li")
        expect(history).to_have_count(1)
        expect(history).to_contain_text(rid)
        expect(history).to_contain_text("Đã xóa trực tuyến")
        expect(history).to_contain_text("Bản sao lưu vẫn đang chờ xóa")
        expect(history).to_contain_text("Thời điểm sớm nhất")
        expect(history).not_to_contain_text(eid)
        page.route("**/wallet", lambda route: route.abort(), times=1)
        page.locator("#deletion-latest").click()
        expect(page.locator("#deletion-status")).to_contain_text("Chưa tải được")
        expect(history).to_have_count(0)
        page.locator("#deletion-latest").click()
        expect(history).to_contain_text(rid)
        print(
            "PASS Chrome owner history after reload, backup warning, no evidence identifier and lost response recovery"
        )
        assert payments(w) == before
        check_journal(w)
        print(
            "PASS demo withdrawal, online image and OCR erasure, owner receipt BACKUP_PENDING and unchanged payments"
        )

        terminate.set()
        with requests.Session() as client:
            client.trust_env = False
            for _ in range(30):
                try:
                    client.get(server.origin, timeout=2)
                except requests.ConnectionError:
                    break
                time.sleep(0.1)
            else:
                raise AssertionError("Demo still serving after worker failure")
        assert server.socket.fileno() == -1


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox(tls=True) as wallet:
        verify(wallet)
