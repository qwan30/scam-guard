import sys
from unittest.mock import Mock

import pytest

from pipeline.stream import __main__ as cli


@pytest.mark.parametrize(
    "args", [["--topic", "payments.posted.v1"], ["--scope", "replay-test"]]
)
def test_invalid_recovery_cannot_publish(monkeypatch, args):
    connect = Mock()
    publish = Mock()
    monkeypatch.setattr(cli.psycopg, "connect", connect)
    monkeypatch.setattr(cli, "publisher", publish)
    monkeypatch.setattr(sys, "argv", ["stream", "redeliver", *args])
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 2
    connect.assert_not_called()
    publish.assert_not_called()
