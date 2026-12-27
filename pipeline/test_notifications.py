import signal
import sys
from unittest.mock import Mock
from uuid import UUID

import pytest

from pipeline import notifications


@pytest.fixture
def worker(monkeypatch):
    monkeypatch.setenv("NOTIFICATION_DSN", "private")
    mock = Mock(return_value=0)
    monkeypatch.setattr(notifications, "dispatch", mock)
    monkeypatch.setattr(sys, "argv", ["worker", "--tenant", str(UUID(int=1))])
    return mock


@pytest.mark.parametrize(
    "args",
    [
        ["--cycles", "1"],
        ["--interval", "0"],
        ["--interval", "3601"],
        ["--interval", "1", "--cycles", "0"],
    ],
)
def test_reject_invalid_schedule(worker, args):
    sys.argv.extend(args)
    with pytest.raises(SystemExit) as exc:
        notifications.main()
    assert exc.value.code == 2
    worker.assert_not_called()


@pytest.mark.parametrize("expire", [False, True])
def test_shutdown_finishes_active_batch(worker, monkeypatch, expire):
    handlers = {}
    monkeypatch.setattr(signal, "signal", handlers.__setitem__)
    sys.argv.extend(["--interval", "1"])
    monkeypatch.setenv("REQUEST_DSN", "requests")
    if expire:
        sys.argv.append("--expire-requests")

    def finish(*_, expire_requests):
        handlers[signal.SIGTERM](signal.SIGTERM, None)
        return 1

    worker.side_effect = finish
    notifications.main()
    worker.assert_called_once_with(
        "requests" if expire else "private", UUID(int=1), 100, expire_requests=expire
    )


def test_database_error_does_not_leak_dsn_or_report_success(worker, capsys):
    worker.side_effect = notifications.psycopg.OperationalError("private")
    with pytest.raises(SystemExit) as exc:
        notifications.main()
    assert exc.value.code == 1
    result = capsys.readouterr()
    assert not result.out and "private" not in result.err


def test_idle_shutdown_does_not_wait_full_interval(worker):
    import _thread
    import time
    from threading import Timer

    previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
    sys.argv.extend(["--interval", "3", "--cycles", "2"])
    timer = Timer(0.15, _thread.interrupt_main)
    worker.side_effect = lambda *_, expire_requests: timer.start()
    try:
        started = time.monotonic()
        notifications.main()
        assert time.monotonic() - started < 1.5
        worker.assert_called_once_with(
            "private", UUID(int=1), 100, expire_requests=False
        )
    finally:
        if timer.ident is not None:
            timer.cancel()
            timer.join()
        for sig, handler in previous.items():
            signal.signal(sig, handler)
