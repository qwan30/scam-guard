"""Run with an archived and packaged V27 tree at build/pre-v28."""

from pathlib import Path

from run import create, send, problem, sandbox, check_journal


if __name__ == "__main__":
    with sandbox(tls=True, previous=Path("build/pre-v28")) as w:
        original = create(w)
        assert original.json()["action"] == "ALLOW"
        w.upgrade()
        assert (
            w.sql(
                "SELECT count(*) FROM authority_epochs WHERE resource_type='POLICY' AND epoch=2 AND resource_version=2"
            )
            == "2"
        )
        problem(send(w, original), 409, "REEVALUATION_REQUIRED")
        fresh = create(w)
        assert (
            fresh.json()["state"] == "RETRY_REQUIRED" and fresh.json()["action"] is None
        )
        assert (
            w.sql("SELECT count(*) FROM ledger_postings WHERE transfer_id IS NOT NULL")
            == "0"
        )
        check_journal(w)
        print(
            "PASS populated V27→V28 invalidated UUID ALLOW across upgrade, missing authority blocked new transfer"
        )
