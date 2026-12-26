import sys
from unittest.mock import Mock

import pytest

from pipeline.stream import __main__ as cli


@pytest.mark.parametrize(
    "args",
    [
        ["redeliver", "--topic", "payments.posted.v1"],
        ["redeliver", "--scope", "replay-test"],
        ["redrive"],
        ["redrive", "--approval", "invalid"],
        [
            "redrive",
            "--approval",
            "00000000-0000-4000-8000-000000000004",
            "--scope",
            "replay-test",
        ],
        [
            "redrive",
            "--approval",
            "00000000-0000-4000-8000-000000000004",
            "--topic",
            "payments.posted.v1",
        ],
        ["redeliver", "--approval", "00000000-0000-4000-8000-000000000004"],
    ],
)
def test_invalid_recovery_cannot_publish(monkeypatch, args):
    connect = Mock()
    publish = Mock()
    monkeypatch.setattr(cli.psycopg, "connect", connect)
    monkeypatch.setattr(cli, "publisher", publish)
    monkeypatch.setattr(sys, "argv", ["stream", *args])
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 2
    connect.assert_not_called()
    publish.assert_not_called()
