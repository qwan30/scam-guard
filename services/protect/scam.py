"""Single outstanding advisory check per Protect session."""

import hmac
import re
from uuid import UUID, uuid4, uuid5


def fingerprint(wallet, text):
    scope = wallet.scam["generation"] + "/check/" + text
    return hmac.digest(wallet.token.encode(), scope.encode(), "sha256").hex()


def submit(wallet, data):
    item = wallet.scam
    text = data.get("text")
    if data.get("consent") is not True or (
        text is not None
        and (not isinstance(text, str) or not text.strip() or len(text) > 4096)
    ):
        return "INVALID_CHECK"
    try:
        image = wallet.image(data) if "media" in data or "content" in data else None
        digest = fingerprint(wallet, text) if text else None
    except (KeyError, ValueError, TypeError):
        return "INVALID_CHECK"
    if not image and not text:
        return "INVALID_CHECK"
    source = ("MIXED" if text else "IMAGE") if image else "TEXT"
    if "nonce" in item:
        if (
            source != item["source"]
            or digest != item["fingerprint"]
            or (image and item.get("digest") != image[2])
        ):
            return "FILE_MISMATCH"
    else:
        item.update(nonce=uuid4(), source=source, fingerprint=digest)
    if image and not item.get("submitted"):
        failure = wallet.store_image(item, *image)
        if failure:
            return failure["error"]
    if "consent" not in item:
        grant = wallet.core(
            "/consents",
            (
                str(item["nonce"]),
                None,
                dict(purpose="EVIDENCE_CHECK", policy_version="1"),
            ),
        )
        if grant.status_code != 201:
            return grant.json()["error_code"]
        item["consent"] = str(UUID(grant.json()["id"]))


def status(wallet, cancel):
    item = wallet.scam
    jid = item["id"]
    current = wallet.core("/scam-checks/" + jid)
    if current.status_code == 410:
        return dict(status="EXPIRED", id=jid)
    current.raise_for_status()
    result = current.json()
    if result["id"] != jid:
        raise ValueError()
    if cancel and result["status"] in ("QUEUED", "PROCESSING"):
        version = result["version"]
        response = wallet.core(
            "/internal/protect/scam-checks/" + jid + "/cancel",
            (str(uuid5(item["nonce"], f"cancel/{version}")), f'"{version}"', None),
        )
        if response.status_code not in (200, 409, 410, 412):
            response.raise_for_status()
        return status(wallet, False)
    view = dict(status=result["status"], id=jid)
    if result["status"] == "READY":
        view.update(label=result["label"], advice_key=result["advice_key"])
    return view


def enqueue(wallet, text):
    item = wallet.scam
    if not item.get("consent") or (
        item["source"] != "TEXT" and not item.get("submitted")
    ):
        return dict(status="RETRY")
    body = dict(consent_id=item["consent"])
    if "eid" in item:
        if not item.get("sending"):
            evidence = wallet.core("/evidence/" + item["eid"])
            if evidence.status_code in (403, 404, 410):
                return dict(status="EXPIRED")
            evidence.raise_for_status()
            state = evidence.json()["status"]
            if state in ("FAILED", "REJECTED"):
                return dict(status="FAILED")
            if state in ("DELETED", "EXPIRED"):
                return dict(status="EXPIRED")
            if state != "READY":
                return dict(status="SCANNING")
        body["evidence_ids"] = [item["eid"]]
    if item["fingerprint"]:
        if not text:
            return dict(status="RETRY", resume_text=bool(item.get("eid")))
        body["text"] = text
    item["sending"] = True
    response = wallet.core(
        "/scam-checks", (str(uuid5(item["nonce"], "check")), None, body)
    )
    if response.status_code in (403, 404, 410):
        return dict(status="EXPIRED")
    if response.status_code != 202:
        return dict(status="RETRY", error=response.json()["error_code"])
    item["id"] = str(UUID(response.json()["id"]))
    return status(wallet, False)


def check(wallet, action, data):
    item = wallet.scam
    gen = item["generation"]
    view = dict(generation=gen, status="RETRY" if "nonce" in item else "EMPTY")
    if item.get("withdrawn"):
        view["status"] = "WITHDRAWN"
    if action != "check-status" or "generation" in data or "text" in data:
        if data.get("generation") != gen:
            return dict(view, error="STALE_CHECK")
    if action == "check-new" and item.get("withdrawn"):
        wallet.scam = dict(generation=str(uuid4()))
        return dict(status="EMPTY", **wallet.scam)
    if item.get("withdrawn") or action == "check-new":
        return view
    if action == "check-status" and "nonce" not in item:
        return view
    if not wallet.url.startswith("https://"):
        return dict(view, error="TLS_REQUIRED")
    if item.get("withdrawing") or action == "check-withdraw":
        if "nonce" not in item:
            return view
        item["withdrawing"] = True
        revoked = wallet.withdraw_image(item)
        if revoked.status_code != 200:
            return dict(view, error=revoked.json()["error_code"])
        wallet.scam = dict(generation=gen, withdrawn=True)
        return dict(generation=gen, status="WITHDRAWN")
    text = data.get("text")
    if action == "check-submit":
        failure = submit(wallet, data)
        if failure:
            if "nonce" in item:
                view.update(status="RETRY", source=item["source"])
            if failure == "RESOURCE_EXPIRED":
                view["status"] = "EXPIRED"
            return dict(view, error=failure)
    elif text is not None and (
        not isinstance(text, str)
        or len(text) > 4096
        or fingerprint(wallet, text) != item["fingerprint"]
    ):
        return dict(view, error="FILE_MISMATCH")
    if "id" in item:
        return dict(
            generation=gen,
            source=item["source"],
            **status(wallet, action == "check-cancel"),
        )
    if action == "check-cancel":
        return dict(view, error="STALE_CHECK")
    return dict(generation=gen, source=item["source"], **enqueue(wallet, text))


def link(wallet, action, data):
    item = wallet.scam
    if (
        not wallet.url.startswith("https://")
        or not wallet.active
        or wallet.pending
        or item.get("source") not in ("IMAGE", "MIXED")
        or not item.get("id")
        or item.get("withdrawing")
        or item.get("withdrawn")
        or data.get("generation") != item["generation"]
        or data.get("check") != item["id"]
    ):
        return {"error": "STALE_CHECK"}
    tid = wallet.active["id"]
    tag = data.get("version")
    if (
        data.get("id") != tid
        or not isinstance(tag, str)
        or not re.fullmatch(r'"[1-9][0-9]{0,15}"', tag)
    ):
        return {"error": "VERSION_CONFLICT"}
    path = f"/internal/protect/transfers/{tid}/checks/{item['id']}"
    cmd = None
    if action == "link":
        key = str(uuid5(item["nonce"], f"link/{tid}/{tag}"))
        cmd = (key, tag, None)
    response = wallet.core(path, cmd)
    result = response.json()
    if response.status_code != 200:
        return {"error": result["error_code"]}
    if result["transfer_id"] != tid:
        raise ValueError()
    if action == "link-status":
        if response.headers["ETag"] != tag:
            return {"error": "VERSION_CONFLICT"}
        if result["status"] not in ("LINKED", "UNLINKED"):
            raise ValueError()
        return {"linked": result["status"] == "LINKED"}
    if result["status"] != "CANDIDATE":
        raise ValueError()
    current = wallet.perform("refresh", {})
    if (
        wallet.completion
        and current["transfer"].get("decision_id") != wallet.completion[0]
    ):
        wallet.completion = None
    return current
