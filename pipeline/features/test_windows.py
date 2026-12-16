import subprocess
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from redis import Redis

from pipeline.features.windows import Attempt, offline, online, project

IMAGE = "redis@sha256:7aec734b2bb298a1d769fd8729f13b8514a41bf90fcdd1f38ec52267fbaa8ee6"


@pytest.fixture
def cache():
    def docker(*args):
        return subprocess.check_output(["docker", *args], text=True).strip()

    container = docker("run", "-d", "--rm", "-p", "127.0.0.1::6379", IMAGE)
    try:
        port = int(docker("port", container, "6379/tcp").split(":")[-1])
        with Redis(port=port) as client:
            assert client.ping()
            yield client
    finally:
        docker("stop", "-t", "1", container)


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
