
import pytest

import local_stack


def test_live_rejects_loopback_port_mismatch(tmp_path, monkeypatch):
    cert = tmp_path / "server.pem"
    cert.write_text("synthetic", encoding="ascii")
    record = {
        "nonce": "n",
        "at": __import__("time").time(),
        "port": "64943",
        "api_port": 65431,
        "jar": "digest",
        "url": "https://127.0.0.1:65432/api/v1",
        "cert": str(cert),
    }
    monkeypatch.setattr(local_stack, "STATE", tmp_path)
    monkeypatch.setattr(local_stack, "read", lambda name: record)
    monkeypatch.setattr(local_stack, "fingerprint", lambda: "digest")
    monkeypatch.setattr(local_stack, "secure", lambda *args, **kwargs: None)

    class UnexpectedRequest:
        def __init__(self):
            raise AssertionError("network probe should not run")

    monkeypatch.setattr(local_stack.requests, "Session", UnexpectedRequest)
    with pytest.raises(ValueError, match="unsafe service URL"):
        local_stack.live("n", "64943")
