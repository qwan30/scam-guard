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
from run import check, check_journal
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
        page = browser.new_page()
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
        page.locator("#check-withdraw").click()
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
