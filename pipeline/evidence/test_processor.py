from pipeline.evidence.processor import EvidenceStore


def test_text_and_revocation(tmp_path):
    store = EvidenceStore(tmp_path)
    store.upload(
        "evidence-1",
        "t1",
        "c1",
        "text/plain",
        "Khẩn cấp, chuyen khoan https://sandbox.invalid/a".encode(),
    )
    result = store.process("evidence-1", "t1", "c1")
    assert result.status == "READY"
    assert result.spans and result.links
    store.upload("evidence-2", "t1", "c2", "text/plain", b"otp")
    store.revoke_consent("t1", "c2")
    assert store.process("evidence-2", "t1", "c2").status == "CANCELLED"


def test_image_sanitizes_and_scope(tmp_path):
    from PIL import Image

    source = tmp_path / "input.png"
    Image.new("RGB", (40, 40), (1, 2, 3)).save(source)
    store = EvidenceStore(tmp_path / "store")
    store.upload("evidence-3", "t1", "c1", "image/png", source.read_bytes())
    assert store.process("evidence-3", "t1", "c1").status == "READY"
    assert Image.open(tmp_path / "store" / "ready" / "evidence-3.png").getexif() == {}
    try:
        store.result("evidence-3", "t2")
        raise AssertionError("scope bypass")
    except PermissionError:
        pass


def test_withdraw_ready(tmp_path):
    import pytest

    store = EvidenceStore(tmp_path)
    store.upload("evidence-4", "t", "c", "text/plain", b"otp https://sandbox.invalid/x")
    assert store.submit("evidence-4", "t", "c").result(timeout=5).spans
    store.revoke_consent("t", "c")
    hidden = store.result("evidence-4", "t")
    assert not hidden.spans and not hidden.links
    assert not list(store.raw.iterdir())
    with pytest.raises(PermissionError):
        EvidenceStore(tmp_path).upload("evidence-5", "t", "c", "text/plain", b"otp")


def test_revoke_during_processing(tmp_path, monkeypatch):
    from threading import Event
    from PIL import Image
    from io import BytesIO

    buf = BytesIO()
    Image.new("RGB", (40, 40)).save(buf, "PNG")
    store = EvidenceStore(tmp_path)
    store.upload("evidence-6", "t", "c", "image/png", buf.getvalue())
    started, release = Event(), Event()
    original = Image.open

    def delayed(*args, **kwargs):
        started.set()
        assert release.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(Image, "open", delayed)
    work = store.submit("evidence-6", "t", "c")
    assert started.wait(5)
    EvidenceStore(tmp_path).revoke_consent("t", "c")
    release.set()
    assert work.result(timeout=5).status == "CANCELLED"
    assert not list(store.ready.iterdir())


def test_sanitized_jpeg_and_type_mismatch(tmp_path):
    from io import BytesIO
    from PIL import Image

    raw = BytesIO()
    exif = Image.Exif()
    exif[270] = "private"
    Image.new("RGB", (50, 50)).save(raw, "JPEG", exif=exif, icc_profile=b"private")
    store = EvidenceStore(tmp_path)
    store.upload("evidence-7", "t", "c", "image/jpeg", raw.getvalue())
    store.upload("evidence-8", "t", "d", "image/png", raw.getvalue())
    assert store.process("evidence-8", "t", "d").status == "REJECTED"
    assert store.process("evidence-7", "t", "c").status == "READY"
    with Image.open(store.ready / "evidence-7.png") as img:
        assert not img.getexif() and not img.info
    store.revoke_consent("t", "c")
    assert not list(store.ready.iterdir())
    assert not list(store.raw.iterdir())


def test_locked_file_does_not_block_other_purges(tmp_path, monkeypatch):
    import pytest
    from pathlib import Path

    store = EvidenceStore(tmp_path)
    for eid in ("evidence-a", "evidence-b"):
        store.upload(eid, "t", "c", "text/plain", b"otp")
    original = Path.unlink

    def locked(path, **kwargs):
        if path.name == "item-evidence-a.bin":
            raise PermissionError("locked")
        original(path, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", locked)
        with pytest.raises(OSError, match="purge pending"):
            store.revoke_consent("t", "c")
        assert len(list(store.raw.iterdir())) == 1
    EvidenceStore(tmp_path).revoke_consent("t", "c")
    assert not list(store.raw.iterdir())
