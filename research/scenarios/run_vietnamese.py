"""Offline Vietnamese WF-01 regression scenarios using the wallet TLS harness."""

import secrets
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.evidence.checks import CheckWorker
from run import check, check_journal, problem
from run_evidence_requests import Worker, evidence, grant, login
from run_incidents import payments
from run_restart_native import run
from sandbox import T, uid

UNKNOWN = ("UNCERTAIN", "INSUFFICIENT_CONTEXT")
QUIET = ("NO_OBVIOUS_SIGNALS", "VERIFY_INDEPENDENTLY")
TRANSFER = ("UNCERTAIN", "VERIFY_TRANSFER")
RUSH = ("SUSPICIOUS", "VERIFY_TRANSFER")
OTP = ("SUSPICIOUS", "VERIFY_OTP")

PAIRS = (
    ("rent", ("Chuyển khoản tiền nhà", TRANSFER), ("Chuyển khoản gấp tiền nhà", RUSH)),
    ("family", ("Chuyen tien cho me", TRANSFER), ("Chuyen tien ngay cho me", RUSH)),
    ("code", ("Không chia sẻ OTP", UNKNOWN), ("Yêu cầu chia sẻ OTP", OTP)),
    (
        "password",
        ("Cảnh báo lộ mật khẩu", UNKNOWN),
        ("Hỏi mật khẩu", ("SUSPICIOUS", "VERIFY_PASSWORD")),
    ),
<<<<<<< HEAD
    ("education", ("Bài học về OTP", UNKNOWN), ("Hỏi OTP", OTP)),
    ("deposit", ("Đặt cọc tại quầy", QUIET), ("Đặt cọc cho người lạ", TRANSFER)),
=======
    ("education", ("Bài học về OTP", OTP), ("Hỏi OTP", OTP)),
    ("deposit", ("Đặt cọc tại quầy", QUIET), ("Đặt cọc cho người lạ", QUIET)),
>>>>>>> codex/v52-scenarios
    ("fragment", ("Biên nhận", QUIET), ("…", UNKNOWN)),
    (
        "link",
        ("Phiếu https://demo.invalid", ("UNCERTAIN", "VERIFY_LINK")),
        ("Phiếu khẩn cấp https://demo.invalid", ("SUSPICIOUS", "VERIFY_URGENCY")),
    ),
)


def verify(w):
    before = payments(w)
    intents = "SELECT to_jsonb(i) FROM transfer_intents i ORDER BY tenant_id,id"
    original = w.sql(intents)
    consent = grant(w)

    def submit(**fields):
        return w.call("/scam-checks", dict(consent_id=consent, **fields), key=uid())

    for fields in ({}, {"text": "   "}):
        problem(submit(**fields), 400, "MALFORMED_REQUEST")

    with login(w, "check") as conn:
        worker = CheckWorker(conn, T)
        assert worker.step() is None

        def observe(name, text, expected, **fields):
            job = check(submit(text=text, **fields), 202)
            assert job["status"] == "QUEUED"
            assert worker.step() == "READY"
            result = check(w.call("/scam-checks/" + job["id"]), 200)
            label, advice = expected
            assert result == dict(
                id=job["id"], status="READY", version=3, label=label, advice_key=advice
            ), (name, result)
            print(name, result["label"], result["advice_key"])

        for name, left, right in PAIRS:
            observe(name + "-A", *left)
            observe(name + "-B", *right)

        text = "Không chia sẻ mã"
        observe("local-A", text, UNKNOWN)
        with login(w, "evidence") as image_conn:
            images = Worker(
                image_conn,
                T,
                w.env["WALLET_OBJECT_ROOT"],
                secrets.token_bytes(32),
                None,
            )
            eid = evidence(w, images, consent)["evidence_id"]
        observe("local-B", text, ("SUSPICIOUS", "VERIFY_LINK"), evidence_ids=[eid])
        assert worker.step() is None

    assert payments(w) == before and w.sql(intents) == original
    check_journal(w)
    print("PASS paired receipts, rejected missing and blank input, unchanged payments")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with TemporaryDirectory() as folder:
        run(Path(folder), verify)
