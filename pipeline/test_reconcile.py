import pytest
from pipeline import reconcile


@pytest.mark.parametrize("mode", ["onCe", "", "off"])
def test_unknown_worker_mode_fails_closed(mode, monkeypatch, capsys):
    monkeypatch.setattr(
        reconcile.os,
        "environ",
        dict(
            RECONCILE_URL="unused",
            RECONCILE_TENANT="unused",
            RECONCILE_WORKER=mode,
            RECONCILE_PASSWORD="unused",
            RECONCILE_OBSERVER_PASSWORD="unused",
        ),
    )

    def unexpected(*args, **kwargs):
        pytest.fail("unexpected reconciliation or worker action")

    monkeypatch.setattr(reconcile, "reconcile", unexpected)
    monkeypatch.setattr(reconcile, "observer_command", unexpected)
    assert reconcile.main() == 2
    assert capsys.readouterr().out == ""


def test_worker_does_not_silently_ignore_settlement_target(monkeypatch, capsys):
    monkeypatch.setattr(
        reconcile.os,
        "environ",
        dict(
            RECONCILE_URL="unused",
            RECONCILE_TENANT="unused",
            RECONCILE_WORKER="once",
            RECONCILE_OBSERVER_PASSWORD="unused",
            RECONCILE_SETTLEMENT_REF="unexpected",
        ),
    )
    monkeypatch.setattr(
        reconcile, "observer_command", lambda *args: pytest.fail("worker action")
    )
    assert reconcile.main() == 2
    assert capsys.readouterr().out == ""
