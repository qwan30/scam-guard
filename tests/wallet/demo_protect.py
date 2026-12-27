"""Interactive demo. Only the disposable fixture can issue simulated step-up proofs."""

import hashlib
import secrets
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from threading import Event, Thread

from sandbox import T, U, sandbox, uid

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.protect.server import gateway, NAMES, RECIPIENTS  # noqa: E402
from pipeline.evidence.context import account_key  # noqa: E402
from pipeline.evidence.checks import CheckWorker  # noqa: E402
from pipeline.evidence.purge import Purger  # noqa: E402
from run_evidence_requests import Worker, login  # noqa: E402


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


def decoder_id():
    inventory = (
        Path(__file__).resolve().parents[2] / "pipeline/evidence/isolated/inventory.txt"
    )
    expected = inventory.read_text(encoding="utf8").splitlines()[0]
    actual = subprocess.run(
        ["docker", "image", "inspect", "--format={{.Id}}", "scamguard-decoder:v1"],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if actual.returncode or actual.stdout.strip() != expected:
        raise RuntimeError(
            "Verify the local decoder image against pipeline/evidence/isolated/inventory.txt before starting Protect."
        )
    return expected


def poll(stop, task, label, shutdown):
    while not stop.is_set():
        try:
            task()
        except Exception:
            print(
                f"Demo worker stopped ({label}). Restart the disposable session.",
                file=sys.stderr,
                flush=True,
            )
            stop.set()
            shutdown()
            raise RuntimeError(f"Demo worker stopped ({label})") from None
        stop.wait(0.5)


def directory(wallet, secret):
    for n, (recipient, name) in enumerate(zip(RECIPIENTS, NAMES, strict=True), 1):
        key = account_key(secret, T, "970436", f"{n:08d}")
        registered = {2: "Binh", 3: "An"}.get(n, name)
        entity = uid()
        wallet.sql(f"""
            INSERT INTO canonical_entities(tenant_id,id,canonical_type,institution,account_key,owner_epoch,source_authority,valid_from,status,revision)
            VALUES('{T}','{entity}','ACCOUNT','970436','{key}',1,'MOCK_DIRECTORY',now(),'ACTIVE',1);
            INSERT INTO payee_directory(tenant_id,recipient_id,destination_ref,canonical_id,owner_epoch,expected_name,registered_name,valid_until,unavailable)
            SELECT tenant_id,id,destination_ref,'{entity}',1,'{name}','{registered}',now()+interval '2 hours',{n in (4, 8)}
            FROM recipients WHERE tenant_id='{T}' AND id='{recipient}' AND owner_id='{U}';
            """)


@contextmanager
def demo(wallet):
    decoder = decoder_id()
    root = Path(wallet.env["WALLET_OBJECT_ROOT"])
    store = root / T
    store.mkdir(mode=0o700)
    with (store / ".store-id").open("x", encoding="ascii") as marker:
        marker.write(T)
    stop = Event()
    with (
        TemporaryDirectory() as state,
        TemporaryDirectory() as journal,
        login(wallet, "check") as checks,
        login(wallet, "evidence") as images,
        login(wallet, "purge") as deletion,
        gateway(
            wallet.url,
            wallet.token(),
            verify=wallet.verify,
            state_path=Path(state) / "session.db",
            state_key=secrets.token_bytes(32),
        ) as app,
        ThreadPoolExecutor(max_workers=3) as pool,
    ):
        worker = CheckWorker(checks, T)
        secret = secrets.token_bytes(32)
        directory(wallet, secret)
        reader = Worker(images, T, root, secret, decoder)
        purger = Purger(deletion, T, root, journal, secrets.token_bytes(32))
        purger.archive.provision()

        def process():
            worker.expire()
            worker.step()

        def fail_closed():
            app.shutdown()
            app.socket.close()

        server = Thread(target=app.serve_forever)
        server.start()
        jobs = []
        try:
            for name, task in (
                ("check", process),
                ("OCR", reader.drain),
                ("purge", purger.drain),
            ):
                jobs.append(pool.submit(poll, stop, task, name, fail_closed))
            yield app
        finally:
            stop.set()
            app.shutdown()
            server.join()
        for job in jobs:
            job.result()


if __name__ == "__main__":
    with sandbox(tls=True) as wallet, demo(wallet) as app:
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
