"""Provision private, reusable keys for a checkout-local synthetic wallet."""

import base64
from hashlib import sha256
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

import docker

from sandbox import IMAGE

ROOT = Path(__file__).resolve().parents[2]
STATE = Path.home() / ".scamguard" / sha256(os.fsencode(ROOT)).hexdigest()[:24]
KEYS = (
    "postgres",
    "wallet",
    "jwt",
    "hmac",
    "check",
    "evidence",
    "purge",
    "directory",
    "journal",
)
PROFILE = "SENTINEL_PROFILE=lite"


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def current_sid():
    import win32api
    import win32security as security
    from ntsecuritycon import TOKEN_QUERY

    token = security.OpenProcessToken(win32api.GetCurrentProcess(), TOKEN_QUERY)
    return security.GetTokenInformation(token, security.TokenUser)[0]


def private_root(parent):
    if parent.exists():
        return
    if os.name != "nt":
        parent.mkdir(mode=0o700)
        return
    import win32security as security
    import win32file
    from ntsecuritycon import CONTAINER_INHERIT_ACE, OBJECT_INHERIT_ACE, FILE_ALL_ACCESS

    acl = security.ACL()
    acl.AddAccessAllowedAceEx(
        security.ACL_REVISION,
        CONTAINER_INHERIT_ACE | OBJECT_INHERIT_ACE,
        FILE_ALL_ACCESS,
        current_sid(),
    )
    attrs = security.SECURITY_ATTRIBUTES()
    attrs.SECURITY_DESCRIPTOR.SetSecurityDescriptorDacl(True, acl, False)
    flags = security.SE_DACL_PROTECTED
    attrs.SECURITY_DESCRIPTOR.SetSecurityDescriptorControl(flags, flags)
    win32file.CreateDirectory(str(parent), attrs)


def private_acl(path):
    import win32security as security

    info = security.GetFileSecurity(
        str(path),
        security.OWNER_SECURITY_INFORMATION | security.DACL_SECURITY_INFORMATION,
    )
    acl = info.GetSecurityDescriptorDacl()
    user = current_sid()
    permitted = (
        user,
        security.CreateWellKnownSid(security.WinLocalSystemSid),
        security.CreateWellKnownSid(security.WinBuiltinAdministratorsSid),
        security.ConvertStringSidToSid("S-1-3-4"),
    )
    check(
        info.GetSecurityDescriptorOwner() == user
        and acl is not None
        and acl.GetAceCount() > 0,
        "unsafe owner",
    )
    for index in range(acl.GetAceCount()):
        header, _, sid = acl.GetAce(index)
        check(
            header[0] == security.ACCESS_ALLOWED_ACE_TYPE and sid in permitted,
            "unsafe permissions",
        )


def secure(path, *, directory=False):
    info = path.lstat()
    check(
        not (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ),
        "linked path",
    )
    if directory:
        check(stat.S_ISDIR(info.st_mode), "private directory")
    else:
        check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "private file")
    if os.name == "nt":
        private_acl(path)
    else:
        check(
            info.st_uid == os.getuid() and info.st_mode & 0o077 == 0,
            "unsafe permissions",
        )


def check_profile(root=ROOT):
    check(Path.cwd().resolve() == root, "repository root required")
    check(os.environ.get("SENTINEL_PROFILE", "lite") == "lite", "unsupported profile")
    path = root / ".env"
    if not path.exists():
        check(not path.is_symlink(), "linked profile")
        with path.open("x", encoding="ascii", newline="\n") as output:
            output.write(PROFILE + "\n")
    check(
        not path.is_symlink()
        and path.is_file()
        and path.stat().st_size <= 128
        and path.read_text(encoding="ascii").splitlines() == [PROFILE],
        "expected .env.example for lite",
    )


def read_keys(state):
    secure(state.parent, directory=True)
    secure(state, directory=True)
    folder = state / "keys"
    secure(folder, directory=True)
    check({item.name for item in folder.iterdir()} == set(KEYS), "incomplete key set")
    values = {}
    for name in KEYS:
        path = folder / name
        secure(path)
        check(path.stat().st_size == 64, "invalid private key")
        value = path.read_text(encoding="ascii")
        check(re.fullmatch("[a-f0-9]{64}", value), "invalid private key")
        values[name] = value
    check(len(set(values.values())) == len(KEYS), "key reuse")
    return values


def provision(state):
    private_root(state.parent)
    secure(state.parent, directory=True)
    if not state.exists():
        check(not state.is_symlink(), "linked state")
        with TemporaryDirectory(dir=state.parent) as temp:
            stage = Path(temp) / "lite"
            stage.mkdir(mode=0o700)
            keys = stage / "keys"
            keys.mkdir(mode=0o700)
            for name in KEYS:
                path = keys / name
                with path.open("xb") as output:
                    os.chmod(path, 0o600)
                    output.write(secrets.token_hex(32).encode("ascii"))
            read_keys(stage)
            stage.rename(state)
    return read_keys(state)


def wallet_environment(values):
    return {
        "WALLET_DATABASE_USER": "sandbox_api",
        "WALLET_DATABASE_PASSWORD": values["wallet"],
        "WALLET_JWT_KEY": base64.b64encode(bytes.fromhex(values["jwt"])).decode(),
        "WALLET_HMAC_KEY": base64.b64encode(bytes.fromhex(values["hmac"])).decode(),
    }


def local_docker():
    check(
        not any(
            os.getenv(key)
            for key in (
                "DOCKER_HOST",
                "DOCKER_CONTEXT",
                "DOCKER_TLS_VERIFY",
                "DOCKER_CERT_PATH",
            )
        ),
        "local default Docker required",
    )
    host = subprocess.check_output(
        ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
        text=True,
        timeout=15,
    ).strip()
    check(
        host
        in {
            "npipe:////./pipe/docker_engine",
            "npipe:////./pipe/dockerDesktopLinuxEngine",
            "unix:///var/run/docker.sock",
        },
        "local Docker required",
    )
    client = docker.from_env(timeout=20)
    try:
        info = client.info()
        check(info["OSType"] == "linux", "Linux containers required")
        check(
            info["ID"]
            and info["ID"]
            == subprocess.check_output(
                ["docker", "info", "--format", "{{.ID}}"], text=True, timeout=15
            ).strip(),
            "Docker engine mismatch",
        )
        return client
    except Exception:
        client.close()
        raise


def postgres_image(client):
    image = client.images.get(IMAGE)
    check(
        {IMAGE, "docker.io/library/" + IMAGE}.intersection(
            image.attrs.get("RepoDigests") or []
        ),
        "PostgreSQL image",
    )
    return image.id


def dependencies():
    import psycopg
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    check(
        sys.version_info[:2] == (3, 12) and psycopg.__version__ == "3.3.2" and AESGCM,
        "Python 3.12 and evidence dependencies required",
    )
    for name in ("java", "javac", "mvn", "docker"):
        check(shutil.which(name), "missing " + name)
    for name in ("java", "javac", "mvn"):
        cmd = [shutil.which(name), "-version"]
        version = subprocess.check_output(
            cmd, stderr=subprocess.STDOUT, text=True, timeout=25
        )
        check(
            re.search(
                {
                    "java": r'version "21[."]',
                    "javac": r"javac 21[.\s]",
                    "mvn": r"Java version: 21[.,]",
                }[name],
                version,
            ),
            "JDK 21 required",
        )
    client = local_docker()
    try:
        postgres_image(client)
        decoder = (
            (ROOT / "pipeline/evidence/isolated/inventory.txt")
            .read_text(encoding="utf8")
            .splitlines()[0]
        )
        check(
            client.images.get("scamguard-decoder:v1").id == decoder, "decoder inventory"
        )
        check(
            subprocess.check_output(
                [
                    "docker",
                    "image",
                    "inspect",
                    "--format={{.Id}}",
                    "scamguard-decoder:v1",
                ],
                text=True,
                timeout=15,
            ).strip()
            == decoder,
            "decoder context",
        )
    finally:
        client.close()


if __name__ == "__main__":
    try:
        dependencies()
        check_profile()
        provision(STATE)
    except (
        OSError,
        ValueError,
        docker.errors.DockerException,
        subprocess.SubprocessError,
    ) as exc:
        raise SystemExit(
            "Bootstrap failed: "
            + (str(exc) if type(exc) is ValueError else type(exc).__name__)
        ) from None
    print("PASS lite prerequisites and private keys")
