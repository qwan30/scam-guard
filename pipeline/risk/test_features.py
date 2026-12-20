from datetime import datetime, timedelta, UTC
import pytest
from pipeline.risk.features import rows


def stamp(hours):
    return (datetime(2025, 1, 1, tzinfo=UTC) + timedelta(hours=hours)).isoformat()


def tx(i, h, delay=0, **kw):
    return dict(
        dict(
            intent_id=str(i),
            tenant_id="t",
            sender_id="s",
            recipient_id="r",
            device_id="d",
            amount_vnd=7,
            event_time=stamp(h),
            available_at=stamp(h + delay),
        ),
        **kw,
    )


def test_windows():
    result = list(
        rows(
            [
                tx(1, 0, 2),
                tx(2, 1),
                tx(3, 1),
                tx(4, 2),
                tx(5, 24),
                tx(6, 720),
                tx(7, 1441),
            ]
        )
    )
    assert [v[1:6] for _, v in result] == [(0, 0, 0, 0, 0)] * 3 + [
        (3, 21, 3, 3, 1),
        (4, 28, 4, 4, 1),
        (0, 0, 0, 5, 1),
        (0, 0, 0, 0, 0),
    ]
    assert [v[-1] for _, v in result] == [1, 1, 1, 0, 0, 0, 0]


def test_late_and_isolation():
    result = list(
        rows(
            [
                tx(1, 0, 721),
                tx(1, 1, tenant_id="other"),
                tx(2, 25, sender_id="other"),
                tx(3, 721),
            ]
        )
    )
    assert result[-1][1] == (7, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0)
    assert result[1][1][-1] == 1


def test_duplicate_and_order():
    assert len(list(rows([tx(1, 0), tx(1, 0)]))) == 1
    for bad in [
        tx(1, 0, amount_vnd=4),
        tx(2, -1),
        tx(2, 2, -1),
        tx(2, 3, event_time="2025-01-01"),
        tx(3, 4, label="positive"),
    ]:
        with pytest.raises(ValueError):
            list(rows([tx(1, 0), bad]))


def test_payee():
    data = [
        tx(
            i,
            i,
            payee_status=s,
            payee_expires_at=stamp(i + 2),
            payee_available_at=stamp(i + int(i == 3)),
        )
        for i, s in enumerate(["MATCH", "CLOSE_MATCH", "NO_MATCH", "MATCH"])
    ]
    assert [v[6:10] for _, v in rows(data)] == [
        (1, 0, 0, 0),
        (0, 1, 0, 0),
        (0, 0, 1, 0),
        (0, 0, 0, 1),
    ]


def test_against_point_in_time_scan():
    from random import Random

    rng = Random(42)
    events = []
    expected = []
    for i in range(400):
        now = i // 3 * 9
        tenant, sender, recipient, device = (
            str(rng.randrange(k)) for k in (2, 3, 4, 5)
        )
        events.append(
            tx(
                i,
                now,
                rng.randrange(50),
                tenant_id=tenant,
                sender_id=sender,
                recipient_id=recipient,
                device_id=device,
                amount_vnd=i + 1,
            )
        )
        prior = [
            e
            for e in events
            if e["tenant_id"] == tenant
            and e["event_time"] < stamp(now)
            and e["available_at"] <= stamp(now)
        ]
        history = [e for e in prior if e["sender_id"] == sender]
        recent = [e for e in history if e["event_time"] >= stamp(now - 24)]
        month = [e for e in history if e["event_time"] >= stamp(now - 720)]
        expected.append(
            (
                str(i),
                (
                    i + 1,
                    len(recent),
                    sum(e["amount_vnd"] for e in recent),
                    sum(
                        e["recipient_id"] == recipient
                        and e["event_time"] >= stamp(now - 24)
                        for e in prior
                    ),
                    sum(e["recipient_id"] == recipient for e in month),
                    int(any(e["device_id"] == device for e in month)),
                    0,
                    0,
                    0,
                    1,
                    int(not history),
                ),
            )
        )
    assert list(rows(events)) == expected


@pytest.mark.parametrize("expiry", [None, stamp(1000), stamp(999)])
def test_explicit_live_payee_required(expiry):
    old = tx(
        1,
        1000,
        payee_status="MATCH",
        payee_available_at=stamp(0),
        payee_expires_at=expiry,
    )
    assert list(rows([old]))[0][1][6:10] == (0, 0, 0, 1)
