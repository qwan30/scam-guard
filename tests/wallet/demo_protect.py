"""Interactive demo. Only the disposable fixture can issue simulated step-up proofs."""

import hashlib
import sys
from pathlib import Path
from threading import Thread

from sandbox import T, U, sandbox, uid

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.protect.server import gateway  # noqa: E402


def issue(wallet, app):
    with app.wallet.lock:
        if not app.wallet.active:
            return None
        decision = app.wallet.status().json()
        if "STEP_UP" not in decision.get("allowed_actions", []):
            return None
        proof = uid()
        digest = hashlib.sha256(proof.encode()).hexdigest()
        wallet.sql(f"""INSERT INTO wallet_proofs(tenant_id,proof_digest,session_id,decision_id,expires_at)
            VALUES ('{T}','{digest}','{U}','{decision["decision_id"]}',now()+interval '1 minute')""")
        return proof


if __name__ == "__main__":
    with (
        sandbox(tls=True) as wallet,
        gateway(wallet.url, wallet.token(), verify=wallet.verify) as app,
    ):
        Thread(target=app.serve_forever, daemon=True).start()
        try:
            print(
                "Mở liên kết một lần trong cửa sổ riêng tư",
                app.origin + "/#" + app.start,
                flush=True,
            )
            while True:
                command = input(
                    "Nhập proof để cấp mã mô phỏng hoặc quit để thoát > "
                ).strip()
                if command == "quit":
                    break
                if command == "proof":
                    print(issue(wallet, app) or "Không có yêu cầu xác minh.")
        finally:
            app.shutdown()
