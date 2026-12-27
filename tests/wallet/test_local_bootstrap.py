import os

import pytest

import local_bootstrap as local


@pytest.fixture
def state(tmp_path):
    return tmp_path / "private" / "state"


def test_invalid_environment_creates_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SENTINEL_PROFILE", "full")
    with pytest.raises(ValueError, match="unsupported profile"):
        local.check_profile(tmp_path)
    assert not (tmp_path / ".env").exists()


def test_preserve_profile(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SENTINEL_PROFILE", raising=False)
    local.check_profile(tmp_path)
    path = tmp_path / ".env"
    assert path.read_text() == local.PROFILE + "\n"
    path.write_bytes(b"EXISTING=preserve\n")
    with pytest.raises(ValueError):
        local.check_profile(tmp_path)
    assert path.read_bytes() == b"EXISTING=preserve\n"


def test_reuse_keys(state):
    first = local.provision(state)
    assert len(set(first.values())) == len(local.KEYS)
    assert first == local.provision(state)
    assert set(local.wallet_environment(first)) == {
        "WALLET_DATABASE_USER",
        "WALLET_DATABASE_PASSWORD",
        "WALLET_JWT_KEY",
        "WALLET_HMAC_KEY",
    }


@pytest.mark.parametrize(
    "fault", ["linked", "malformed", "partial", "reused", "extra", "public"]
)
def test_never_repair_untrusted_state(state, fault):
    first = local.provision(state)
    keys = state / "keys"
    item = keys / "jwt"
    if fault == "linked":
        (state / "alias").hardlink_to(item)
    elif fault == "malformed":
        item.write_bytes(b"X" * 64)
    elif fault == "partial":
        item.rename(state / "moved")
    elif fault == "reused":
        item.write_text(first["wallet"])
    elif fault == "extra":
        (keys / "extra").write_bytes(b"")
    elif os.name == "nt":
        import win32security as w

        acl = w.ACL()
        acl.AddAccessAllowedAce(w.ACL_REVISION, 1, w.CreateWellKnownSid(w.WinWorldSid))
        w.SetNamedSecurityInfo(
            str(item),
            w.SE_FILE_OBJECT,
            w.DACL_SECURITY_INFORMATION,
            None,
            None,
            acl,
            None,
        )
    else:
        item.chmod(0o644)
    with pytest.raises(ValueError):
        local.provision(state)
    assert (keys / "hmac").read_text() == first["hmac"]


def test_reject_remote_docker(monkeypatch):
    monkeypatch.setenv("DOCKER_HOST", "tcp://example.invalid:2375")
    with pytest.raises(ValueError, match="local default"):
        local.local_docker()


@pytest.mark.parametrize(
    "engine,reason",
    [("windows", "Linux containers"), ("linux", "Docker engine mismatch")],
)
def test_incompatible_engine_closed(monkeypatch, engine, reason):
    from unittest.mock import Mock

    for name in (
        "DOCKER_HOST",
        "DOCKER_CONTEXT",
        "DOCKER_TLS_VERIFY",
        "DOCKER_CERT_PATH",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(
        local.subprocess,
        "check_output",
        Mock(side_effect=["unix:///var/run/docker.sock", "other"]),
    )
    client = Mock()
    client.info.return_value = {"OSType": engine, "ID": "current"}
    monkeypatch.setattr(local.docker, "from_env", lambda **kw: client)
    with pytest.raises(ValueError, match=reason):
        local.local_docker()
    client.close.assert_called_once()


def test_postgres_config_is_distinct_from_registry_digest():
    from unittest.mock import Mock

    client = Mock()
    image = client.images.get.return_value
    image.id = "sha256:" + "1" * 64
    image.attrs = {"RepoDigests": ["docker.io/library/" + local.IMAGE]}
    assert local.postgres_image(client) == image.id
    client.images.get.assert_called_once_with(local.IMAGE)
    image.attrs = {"RepoDigests": ["postgres@" + image.id]}
    with pytest.raises(ValueError, match="PostgreSQL image"):
        local.postgres_image(client)
