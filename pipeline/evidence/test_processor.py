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
