import subprocess
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from redis import Redis

from pipeline.features.windows import Attempt, offline, online, project

IMAGE = "redis@sha256:7aec734b2bb298a1d769fd8729f13b8514a41bf90fcdd1f38ec52267fbaa8ee6"
_DOCKER_UNAVAILABLE = False
DOCKER_UNAVAILABLE_MESSAGE = "Docker Linux engine unavailable; start Docker Desktop before running feature integration"


@pytest.fixture(scope="session")
def docker_ready():
    global _DOCKER_UNAVAILABLE
    if _DOCKER_UNAVAILABLE:
        pytest.fail(DOCKER_UNAVAILABLE_MESSAGE)
    try:
        subprocess.run(
            ["docker", "info"],
            check=True,
            timeout=5,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        _DOCKER_UNAVAILABLE = True
        pytest.fail(DOCKER_UNAVAILABLE_MESSAGE)
    return True


@pytest.fixture
def cache(docker_ready):
    def docker(*args):
        return subprocess.check_output(["docker", *args], text=True, timeout=10).strip()

    container = docker("run", "-d", "--rm", "-p", "127.0.0.1::6379", IMAGE)
    try:
        port = int(docker("port", container, "6379/tcp").split(":")[-1])
        with Redis(port=port) as client:
            assert client.ping()
            yield client
    finally:
        subprocess.run(
            ["docker", "stop", "-t", "1", container],
            check=False,
            timeout=5,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def test_cutoffs(cache):
    tenant, sender, other = [str(uuid4()) for _ in range(3)]
    now = datetime(2030, 1, 2, tzinfo=UTC)

    def at(seconds):
        return now + timedelta(seconds=seconds)

    def attempt(seconds, available, scope=tenant):
        return Attempt(
            scope, sender, str(uuid4()), at(seconds), at(available), 9007199254740993
        )

    first = attempt(-2, 0)
    from dataclasses import replace

    revoked = replace(first, revision=2, available_at=at(1), revoked=True)
    rows = [
        first,
        first,
        revoked,
        attempt(0, 0),
        attempt(-10, 1),
        attempt(-86400, -86400),
        attempt(-86401, 0),
        attempt(-3, 0, other),
    ]
    for row in reversed(rows):
        project(cache, row)
    for t, n in [(now, 2), (at(1), 2), (at(-1), 1)]:
        assert (
            online(cache, tenant, sender, t)
            == offline(rows, tenant, sender, t)
            == (n, n * first.amount_vnd)
        )
    with pytest.raises(ValueError):
        project(cache, replace(first, amount_vnd=3000))


def test_snapshot(cache, tmp_path):
    from pipeline.batch.publish import digest, publish
    from pipeline.batch.test_publish import sender, setup_batch, tenant
    from pipeline.features.windows import from_snapshot

    grant = setup_batch(tmp_path)
    snapshot = publish(tmp_path, tmp_path / "lake", grant)
    with pytest.raises(ValueError, match="release_digest"):
        list(from_snapshot(snapshot, grant, "0" * 64))
    rows = list(from_snapshot(snapshot, grant, digest(snapshot / "manifest.json")))
    assert len(rows) == 1
    for row in rows:
        project(cache, row)
    decision = rows[0].event_time + timedelta(microseconds=1)
    assert (
        online(cache, tenant, sender, decision)
        == offline(rows, tenant, sender, decision)
        == (1, 5000)
    )


def test_conflicting_superseded_revision():
    from dataclasses import replace

    tenant, sender, intent = [str(uuid4()) for _ in range(3)]
    t = datetime(2030, 1, 2, tzinfo=UTC)
    row = Attempt(tenant, sender, intent, t, t, 10)
    rows = [row, replace(row, amount_vnd=20), replace(row, revision=2)]
    for order in (rows, reversed(rows)):
        with pytest.raises(ValueError, match="conflicting revision"):
            offline(order, tenant, sender, t + timedelta(seconds=1))


def test_signed_replay(cache, tmp_path, monkeypatch):
    from time import time
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from pipeline.batch.registry import Registry, Approval
    from pipeline.batch.publish import Rejected
    from pipeline.batch.test_publish import setup_batch, tenant, sender, receiver
    from pipeline.features.replay import Replay

    key = Ed25519PrivateKey.generate()
    registry = Registry(tmp_path / "vault", {tenant: key.public_key()})
    a = Approval(
        setup_batch(tmp_path), "loader", int(time()) + 600, 1, 2, 500000, 0, 1000000
    )
    h = registry.stage(tmp_path, a, key.sign(a.message()), "loader")
    replay = Replay(registry, cache, a, "loader")
    with pytest.raises(Rejected):
        replay.build()
    registry.release(a, key.sign(a.message(h)), "loader")
    assert replay.build() == replay.build() == 1
    now = datetime(2026, 1, 1, tzinfo=UTC)
    after = now + timedelta(microseconds=1)
    assert replay.read(sender, now) == (0, 0)
    assert replay.read(sender, after) == (1, 5000)
    assert online(cache, tenant, sender, after) == (0, 0)
    with pytest.raises(Rejected):
        Replay(registry, cache, a, "other").read(sender, after)
    with pytest.raises(Rejected):
        replay.read(receiver, after)
    (entry,) = cache.scan_iter(match="replay:*")
    assert 0 < cache.ttl(entry) <= 600
    cache.set(entry, b"[]")
    with pytest.raises(Rejected, match="cache_unavailable"):
        replay.read(sender, after)
    cache.delete(entry)
    with pytest.raises(Rejected, match="cache_unavailable"):
        replay.read(sender, after)
    assert replay.build() == 1
    get = cache.get

    def race(name):
        data = get(name)
        registry.revoke(a, key.sign(a.message("revoke")))
        return data

    monkeypatch.setattr(cache, "get", race)
    with pytest.raises(Rejected, match="revoked"):
        replay.read(sender, after)
    assert get(entry)
    with pytest.raises(Rejected):
        replay.build()
    with pytest.raises(Rejected):
        replay.read(sender, after)
    from redis.exceptions import ConnectionError

    def disconnected(*args):
        raise ConnectionError()

    with monkeypatch.context() as m:
        m.setattr(cache, "eval", disconnected)
        with pytest.raises(ConnectionError):
            replay.purge()
    restarted = Replay(registry, cache, a, "loader")
    assert restarted.purge() == 1
    assert not get(entry)
    assert restarted.purge() == 0


@pytest.mark.parametrize("scenario", ["first", "rebuild", "lost_reply"])
def test_replay_write_recovery(cache, tmp_path, monkeypatch, scenario):
    from time import time
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from pipeline.batch.registry import Registry, Approval
    from pipeline.batch.publish import Rejected
    from pipeline.batch.test_publish import setup_batch, tenant
    from pipeline.features.replay import Replay

    key = Ed25519PrivateKey.generate()
    registry = Registry(tmp_path / "vault", {tenant: key.public_key()})
    a = Approval(
        setup_batch(tmp_path), "loader", int(time()) + 600, 1, 2, 500000, 0, 1000000
    )
    h = registry.stage(tmp_path, a, key.sign(a.message()), "loader")
    registry.release(a, key.sign(a.message(h)), "loader")
    replay = Replay(registry, cache, a, "loader")
    if scenario == "rebuild":
        replay.build()
    original = cache.eval

    def interrupt(*args):
        if scenario == "lost_reply":
            original(*args)
            raise ConnectionError()
        registry.revoke(a, key.sign(a.message("revoke")))
        if scenario == "rebuild":
            assert replay.purge() == 1
        return original(*args)

    with monkeypatch.context() as m:
        m.setattr(
            cache,
            "eval",
            lambda *args: original(*args) if "DEL" in args[0] else interrupt(*args),
        )
        with pytest.raises(ConnectionError if scenario == "lost_reply" else Rejected):
            replay.build()
    registry.revoke(a, key.sign(a.message("revoke")))
    restarted = Replay(registry, cache, a, "loader")
    assert restarted.purge() == (0 if scenario == "rebuild" else 1)
    (marker,) = cache.scan_iter(match="replay:*")
    assert marker.endswith(b":blocked") and cache.get(marker) == b"1"
