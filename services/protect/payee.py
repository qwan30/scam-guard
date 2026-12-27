"""Owner-initiated directory checks under separate, revocable consent."""

import re
from uuid import UUID, uuid4, uuid5


def current_grant(wallet):
    result = wallet.core("/internal/protect/payee-consent")
    result.raise_for_status()
    grant = result.json()
    if type(grant["active"]) is not bool:
        raise ValueError()
    return str(UUID(grant["id"])) if grant["active"] else None


def reset(item, consent):
    item.clear()
    item["generation"] = str(uuid4())
    if consent:
        item.update(consent=consent, existing=True)
    else:
        item["withdrawn"] = True


def payee(wallet, action, data):
    item = wallet.payee

    def view(status, **extra):
        return dict(
            generation=item["generation"],
            active="consent" in item or "grant" in item,
            status=status,
            **extra,
        )

    if action != "payee-status" and data.get("generation") != item["generation"]:
        return view("EMPTY", error="STALE_CHECK")
    if not wallet.url.startswith("https://"):
        return view("EMPTY", error="TLS_REQUIRED")
    if item.get("withdrawing") or action == "payee-withdraw":
        if "grant" not in item and "consent" not in item:
            return view("EMPTY")
        item["withdrawing"] = True
        if "consent" in item:
            key = str(uuid5(UUID(item["generation"]), "withdraw"))
            response = wallet.core(
                "/consents/" + item["consent"] + "/withdraw", (key, '"1"', None)
            )
            if response.status_code not in (200, 409, 410, 412):
                return view("PENDING", error="WITHDRAWAL_PENDING")
        else:
            response = wallet.core(
                "/internal/protect/cancel-payee-grant", (item["grant"], None, None)
            )
            if (
                response.status_code != 200
                or response.json().get("status") != "CANCELLED"
            ):
                return view("PENDING", error="WITHDRAWAL_PENDING")
        active = current_grant(wallet)
        if active and active == item.get("consent"):
            return view("PENDING", error="WITHDRAWAL_PENDING")
        reset(item, active)
        return view("EXISTING" if active else "WITHDRAWN")
    tid = data.get("id")
    tag = data.get("version")
    if action == "payee-status":
        if "consent" not in item and "grant" in item:
            return view("PENDING")
        active = current_grant(wallet)
        if active != item.get("consent"):
            reset(item, active)
        if item.get("withdrawn"):
            return view("WITHDRAWN")
        if item.get("existing"):
            return view("EXISTING")
        if not active or tid is None or item.get("transfer") != tid:
            return view("PENDING" if item.get("pending") else "EMPTY")
    if (
        not wallet.active
        or tid != wallet.active["id"]
        or not isinstance(tag, str)
        or not re.fullmatch(r'"[1-9][0-9]{0,15}"', tag)
    ):
        return view("EMPTY", error="VERSION_CONFLICT")
    route = f"/transfers/{tid}/recipient-verifications"
    if action == "payee-verify":
        if data.get("consent") is not True or wallet.pending:
            return view("EMPTY", error="STATE_CONFLICT")
        current = wallet.status()
        if current.headers["ETag"] != tag or current.json()["state"] in (
            "CANCELLED",
            "POSTED",
            "DENIED",
            "EXPIRED",
        ):
            return view("EMPTY", error="VERSION_CONFLICT")
        item.pop("withdrawn", None)
        item.pop("existing", None)
        item.pop("verification", None)
        item.update(transfer=tid, pending=True)
        if "consent" not in item:
            item.setdefault("grant", str(uuid4()))
            grant = wallet.core(
                "/consents",
                (item["grant"], None, dict(purpose="PAYEE_CHECK", policy_version="1")),
            )
            if grant.status_code != 201:
                if grant.json()["error_code"] in ("STATE_CONFLICT", "RESOURCE_EXPIRED"):
                    active = current_grant(wallet)
                    reset(item, active)
                    return view("EXISTING" if active else "EXPIRED")
                return view("PENDING", error=grant.json()["error_code"])
            item["consent"] = str(UUID(grant.json()["id"]))
        body = dict(consent_id=item["consent"], method="MOCK_DIRECTORY")
        key = str(uuid5(UUID(item["generation"]), f"{tid}/{tag}"))
        result = wallet.core(route, (key, tag, body))
        if result.status_code != 201:
            if (
                result.status_code in (404, 409, 410, 412)
                and result.json()["error_code"] != "OPERATION_IN_PROGRESS"
            ):
                item.update(generation=str(uuid4()), pending=False)
            if result.status_code in (404, 410):
                return view("UNAVAILABLE")
            return view("PENDING", error=result.json()["error_code"])
        item.update(
            verification=str(UUID(result.json()["id"])),
            generation=str(uuid4()),
            pending=False,
        )
    if "verification" not in item:
        return view("PENDING" if item.get("pending") else "UNAVAILABLE")
    result = wallet.core(route + "/" + item["verification"])
    if result.status_code in (404, 410):
        return view("EXPIRED")
    result.raise_for_status()
    value = result.json()
    if value["id"] != item["verification"] or value["method"] != "MOCK_DIRECTORY":
        raise ValueError()
    return view(value["status"], expires_at=value["expires_at"])
