"""Live checks for evidence revocation and owner-only deletion receipts."""

from uuid import UUID
from http.client import HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit
import ssl
import time

import requests

from run_upload import (
    DIGEST,
    PNG,
    T,
    U,
    expect,
    grant,
    put,
    rejected,
    sandbox,
    simultaneous,
    uid,
    upload_body,
)


def delete(w, path, key, version, token=None):
    return w.call(path, method="DELETE", key=key, tag=f'"{version}"', token=token)


def check_receipt(w, receipt, outsiders):
    assert receipt["status"] == "ACCESS_REVOKED"
    assert set(receipt) == {
        "id",
        "version",
        "status",
        "updated_at",
        "eligible_completion_at",
        "exception_code",
    }
    route = "/deletion-requests/" + str(UUID(receipt["id"]))
    assert expect(w.call(route), 200) == receipt
    for token in outsiders:
        assert w.call(route, token=token).status_code in (403, 404)


def run(w):
    consent = grant(w)
    body = upload_body(consent)

    def initiate():
        return expect(w.call("/evidence/uploads", body, key=uid()), 201)

    cap = initiate()
    path = "/evidence/" + cap["id"]
    assert put(w, cap["upload_url"]).status_code == 204
    finish = uid()

    def complete():
        return w.call(path + "/complete", dict(sha256=DIGEST), key=finish, tag='"1"')

    version = expect(complete(), 202)["version"]
    key = uid()
    outsiders = (w.token(user=U[:-1] + "2"), w.token(tenant=T[:-1] + "2"))
    for token in outsiders:
        assert delete(w, path, uid(), version, token).status_code in (403, 404)
    assert delete(w, path, uid(), version - 1).status_code == 412
    replies = simultaneous(3, lambda _: delete(w, path, key, version))
    receipt = expect(replies[0], 202)
    assert all(expect(reply, 202) == receipt for reply in replies[1:])
    assert expect(delete(w, path, key, version), 202) == receipt
    assert delete(w, path, key, version + 1).status_code == 409
    check_receipt(w, receipt, outsiders)
    rejected(w.call(path))
    rejected(complete())

    def receipt_id(item):
        eid = UUID(item["id"])
        rows = w.sql(
            f"SELECT id FROM deletion_requests WHERE tenant_id='{T}' AND source_ref='{eid}'"
        )
        return str(UUID(rows))

    assert receipt_id(cap) == receipt["id"]
    pending = initiate()
    pending_path = "/evidence/" + pending["id"]
    check_receipt(w, expect(delete(w, pending_path, uid(), 1), 202), outsiders)
    rejected(put(w, pending["upload_url"]))

    race = initiate()
    url = urlsplit(race["upload_url"])
    directory = (
        Path(w.env["WALLET_OBJECT_ROOT"])
        / T
        / "EVIDENCE_CHECK"
        / str(UUID(race["id"]))
        / "1"
    )
    connection = HTTPSConnection(
        url.hostname,
        url.port,
        context=ssl.create_default_context(cafile=w.verify),
        timeout=15,
    )
    try:
        connection.putrequest("PUT", url.path)
        connection.putheader("X-Request-ID", uid())
        connection.putheader("Authorization", "Bearer " + w.token())
        connection.putheader("Content-Type", "image/png")
        connection.putheader("Content-Length", str(len(PNG)))
        connection.endheaders(PNG[:8])
        for _ in range(100):
            if list(directory.glob("incoming-*.part")):
                break
            time.sleep(0.05)
        else:
            raise AssertionError("PUT never staged")
        check_receipt(
            w, expect(delete(w, "/evidence/" + race["id"], uid(), 1), 202), outsiders
        )
        connection.send(PNG[8:])
        assert connection.getresponse().status == 404
        assert not list(directory.iterdir())
    finally:
        connection.close()

    unused = initiate()
    stored = initiate()
    assert put(w, stored["upload_url"]).status_code == 204
    extra = initiate()
    withdraw = w.call(f"/consents/{consent}/withdraw", key=uid(), tag='"1"')
    assert expect(withdraw, 200)["status"] == "WITHDRAWN"
    rejected(put(w, unused["upload_url"]))
    rejected(
        w.call(
            "/evidence/" + stored["id"] + "/complete",
            dict(sha256=DIGEST),
            key=uid(),
            tag='"1"',
        )
    )
    for item in (unused, stored):
        rejected(w.call("/evidence/" + item["id"]))
        route = "/deletion-requests/" + receipt_id(item)
        check_receipt(w, expect(w.call(route), 200), outsiders)
    assert receipt_id(cap) == receipt["id"]
    check_receipt(w, receipt, outsiders)

    def page(query="", token=None):
        return requests.get(
            w.url.removesuffix("/api/v1") + "/internal/protect/deletions" + query,
            headers={
                "Authorization": "Bearer " + (token or w.token()),
                "X-Request-ID": uid(),
            },
            timeout=15,
            verify=w.verify,
        )

    first = page()
    assert first.status_code == 200, first.status_code
    assert first.headers["Cache-Control"] == "no-store"
    rows = first.json()["items"]
    assert len(rows) == 5
    cursor = first.json()["next_cursor"]
    assert cursor == rows[-1]["id"]
    second = page("?cursor=" + cursor).json()
    assert len(second["items"]) == 1 and second["next_cursor"] is None
    rows += second["items"]
    assert {r["id"] for r in rows} == {
        receipt_id(i) for i in (cap, pending, race, unused, stored, extra)
    }
    for row in rows:
        assert row == expect(w.call("/deletion-requests/" + row["id"]), 200)
    for token in outsiders:
        assert page(token=token).json() == {"items": [], "next_cursor": None}
        assert page("?cursor=" + cursor, token).status_code == 404
    for query in (
        "?cursor=no",
        "?cursor=" + cursor + "&cursor=" + cursor,
        "?owner=" + U,
    ):
        bad = page(query)
        assert bad.status_code == 400, (query, bad.status_code)
    assert page("?cursor=" + uid()).status_code == 404
    print(
        "PASS owner-only deletion history, keyset pagination, cursor isolation and exact public receipt parity"
    )
    print("PASS logical deletion, replay, owner receipts and withdrawal fencing")


if __name__ == "__main__":
    with sandbox(tls=True) as wallet:
        run(wallet)
