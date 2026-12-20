import io
from hashlib import sha256

import pytest

from pipeline.batch.publish import Rejected
from research.benchmark_audit import checked_rows, verified_bytes


def test_stream_hash_and_duplicate_keys(tmp_path):
    original = b'{"known_at":null}\n'
    pin = sha256(original).hexdigest()
    assert list(checked_rows(io.BytesIO(original), pin)) == [{"known_at": None}]
    with pytest.raises(Rejected, match="record_digest"):
        list(checked_rows(io.BytesIO(original * 2), pin))
    ambiguous = b'{"label":"positive","label":"unknown"}\n'
    with pytest.raises(Rejected, match="duplicate_field"):
        list(checked_rows(io.BytesIO(ambiguous), sha256(ambiguous).hexdigest()))
    path = tmp_path / "manifest.json"
    path.write_bytes(ambiguous)
    with pytest.raises(Rejected, match="pins"):
        verified_bytes(path, pin)
