import sys
import importlib.util
from pathlib import Path

import docker
import pytest


sys.path.insert(0, str(Path(__file__).parents[1] / "tests" / "wallet"))
from sandbox import DockerUnavailable, require_docker  # noqa: E402

DB_RUN_PATH = Path(__file__).with_name("db") / "run.py"
DB_SPEC = importlib.util.spec_from_file_location("db_run", DB_RUN_PATH)
db_run = importlib.util.module_from_spec(DB_SPEC)
DB_SPEC.loader.exec_module(db_run)


def test_require_docker_reports_unavailable_engine(monkeypatch):
    def unavailable(*, timeout):
        assert timeout == 5
        raise docker.errors.DockerException("engine unavailable")

    monkeypatch.setattr(docker, "from_env", unavailable)
    with pytest.raises(DockerUnavailable, match="Docker Linux engine unavailable"):
        require_docker()


def test_require_docker_closes_client_after_success(monkeypatch):
    class Client:
        closed = False

        def ping(self):
            return True

        def close(self):
            self.closed = True

    client = Client()

    def create_client(*, timeout):
        assert timeout == 5
        return client

    monkeypatch.setattr(docker, "from_env", create_client)
    require_docker()
    assert client.closed


def test_require_docker_converts_ping_timeout_and_closes_client(monkeypatch):
    class Client:
        closed = False

        def ping(self):
            raise docker.errors.DockerException("API timeout")

        def close(self):
            self.closed = True

    client = Client()
    monkeypatch.setattr(docker, "from_env", lambda *, timeout: client)
    with pytest.raises(DockerUnavailable, match="Docker Linux engine unavailable"):
        require_docker()
    assert client.closed


def test_database_preflight_bounds_sdk_timeout(monkeypatch):
    def unavailable(*, timeout):
        assert timeout == 5
        raise docker.errors.DockerException("engine unavailable")

    monkeypatch.setattr(docker, "from_env", unavailable)
    with pytest.raises(RuntimeError, match="Docker Linux engine unavailable"):
        db_run.require_docker()
