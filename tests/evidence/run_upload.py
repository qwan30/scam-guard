"""Exercise the evidence upload lifecycle against a TLS wallet and PostgreSQL."""

import base64
import hashlib
import sys
from pathlib import Path
from uuid import UUID

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "wallet"))
from run import T, U, sandbox, simultaneous, uid

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
DIGEST = hashlib.sha256(PNG).hexdigest()
MEDIA = "image/png"


def expect(response, code):
    assert response.status_code == code, (response.request.method, response.status_code)
    return response.json()


def grant(w, purpose="EVIDENCE_CHECK"):
    body = dict(purpose=purpose, policy_version="1")
    return expect(w.call("/consents", body, key=uid()), 201)["id"]


def upload_body(consent):
    return dict(
        consent_id=consent, media_type=MEDIA, size_bytes=len(PNG), sha256=DIGEST
    )


def rejected(response):
    assert 400 <= response.status_code < 500, response.status_code


def put(w, url, *, token=None, data=PNG, media=MEDIA):
    assert url.startswith(w.env["WALLET_UPLOAD_ORIGIN"] + "/object-upload/")
    headers = {"X-Request-ID": uid(), "Content-Type": media}
    if token != "":
        headers["Authorization"] = "Bearer " + (token or w.token())
    return requests.put(
        url,
        headers=headers,
        data=data,
        verify=w.verify,
        timeout=25,
        allow_redirects=False,
    )


def run(w):
    consent = grant(w)
    body = upload_body(consent)
    key = uid()
    cap = expect(w.call("/evidence/uploads", body, key=key), 201)
    assert (cap["status"], cap["version"]) == ("INITIATED", 1)
    assert expect(w.call("/evidence/uploads", body, key=key), 201) == cap
    url = cap["upload_url"]
    eid = str(UUID(cap["id"]))
    path = "/evidence/" + eid
    root = Path(w.env["WALLET_OBJECT_ROOT"])
    revision = root / T / "EVIDENCE_CHECK" / eid / "1"

    def complete(*, digest=DIGEST, token=None, key=None, tag='"1"'):
        return w.call(
            path + "/complete",
            dict(sha256=digest),
            key=key or uid(),
            tag=tag,
            token=token,
        )

    wrong = upload_body(grant(w, "PAYEE_CHECK"))
    assert w.call("/evidence/uploads", wrong, key=uid()).status_code == 403
    for size in (0, 10_000_001):
        rejected(w.call("/evidence/uploads", dict(body, size_bytes=size), key=uid()))

    peer = w.token(user=U[:-1] + "2")
    foreign = w.token(tenant=T[:-1] + "2")
    for token in (peer, foreign):
        rejected(w.call("/evidence/uploads", body, key=uid(), token=token))
        rejected(w.call(path, token=token))
        rejected(put(w, url, token=token))

    rejected(complete())
    rejected(put(w, url, token=""))
    prefix, signature = url.rsplit("/", 1)
    forged = ("0" if signature[0] != "0" else "1") + signature[1:]
    rejected(put(w, prefix + "/" + forged))
    rejected(put(w, url, media="image/jpeg"))
    for data in (PNG[:-1], PNG + b"x", PNG[:-1] + b"x"):
        rejected(put(w, url, data=data))
    assert not any(p.is_file() for p in root.rglob("*"))

    w.sql("""
        CREATE FUNCTION abort_put() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'forced rollback'; END $$;
        CREATE CONSTRAINT TRIGGER abort_put AFTER UPDATE ON evidence_items
        DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION abort_put();
    """)
    assert put(w, url).status_code in (500, 503)
    w.sql("DROP TRIGGER abort_put ON evidence_items; DROP FUNCTION abort_put()")
    assert (
        w.sql(f"SELECT stored_at IS NULL FROM evidence_items WHERE id='{eid}'") == "t"
    )
    assert not any(p.is_file() for p in root.rglob("*"))
    results = simultaneous(3, lambda _: put(w, url))
    assert sum(r.status_code == 204 for r in results) == 1
    for r in results:
        if r.status_code != 204:
            rejected(r)
    rejected(put(w, url))
    assert expect(w.call("/evidence/uploads", body, key=key), 201) == cap
    (target,) = revision.iterdir()
    assert target.read_bytes() == PNG
    assert expect(w.call(path), 200)["status"] == "INITIATED"
    for token in (peer, foreign):
        rejected(complete(token=token))
    bad = uid()
    for _ in range(2):
        assert (
            expect(complete(digest="0" * 64, key=bad), 409)["error_code"]
            == "STATE_CONFLICT"
        )
    assert expect(complete(key=bad), 409)["error_code"] == "IDEMPOTENCY_CONFLICT"
    stale = uid()
    assert complete(tag='"2"', key=stale).status_code == 412
    assert expect(complete(key=stale), 409)["error_code"] == "IDEMPOTENCY_CONFLICT"
    assert complete(tag='"2"').status_code == 412
    target.write_bytes(PNG[:-1] + b"x")
    assert complete().status_code == 503
    assert expect(w.call(path), 200)["status"] == "INITIATED"
    target.write_bytes(PNG)
    finish = uid()
    uploaded = expect(complete(key=finish), 202)
    assert (uploaded["id"], uploaded["status"], uploaded["version"]) == (
        eid,
        "UPLOADED",
        2,
    )
    assert expect(complete(key=finish), 202) == uploaded
    assert expect(w.call(path), 200) == uploaded
    rejected(put(w, url))
    assert expect(w.call("/evidence/uploads", body, key=key), 201) == cap
    (target,) = revision.iterdir()
    assert target.read_bytes() == PNG

    events = w.sql(
        f"SELECT event_type FROM outbox WHERE tenant_id='{T}' AND aggregate_id='{eid}'"
    ).splitlines()
    assert events.count("evidence.submitted.v1") == 1
    assert events.count("evidence.status.v1") == 1
    payloads = w.sql(f"SELECT payload FROM outbox WHERE aggregate_id='{eid}'")
    for private in (signature, str(root), base64.b64encode(PNG).decode(), PNG.hex()):
        assert private not in payloads and private not in str(uploaded)

    expired = expect(w.call("/evidence/uploads", body, key=uid()), 201)
    w.sql(
        "UPDATE evidence_items SET upload_expires_at=now()-interval '1 second' "
        f"WHERE tenant_id='{T}' AND id='{UUID(expired['id'])}'"
    )
    assert (
        expect(put(w, expired["upload_url"]), 410)["error_code"] == "RESOURCE_EXPIRED"
    )

    pending = expect(w.call("/evidence/uploads", body, key=uid()), 201)
    withdraw = w.call(f"/consents/{consent}/withdraw", key=uid(), tag='"1"')
    assert expect(withdraw, 200)["status"] == "WITHDRAWN"
    assert expect(put(w, pending["upload_url"]), 403)["error_code"] == "FORBIDDEN"
    rejected(complete(key=finish))
    rejected(complete(key=bad, digest="0" * 64))
    rejected(w.call("/evidence/uploads", body, key=key))
    assert w.call("/evidence/uploads", body, key=uid()).status_code == 403
    assert [p for p in root.rglob("*") if p.is_file()] == [target]
    print(
        "PASS evidence TLS upload, scope, integrity, one-use race, completion and withdrawal"
    )


if __name__ == "__main__":
    with sandbox(tls=True) as wallet:
        run(wallet)
