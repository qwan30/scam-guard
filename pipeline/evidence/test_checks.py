import pytest

from pipeline.evidence.checks import assess


@pytest.mark.parametrize(
    ("codes", "uncertain", "label", "advice"),
    [
        (["LINK", "FLAGGED"], True, "SUSPICIOUS", "VERIFY_LINK"),
        ([], False, "NO_OBVIOUS_SIGNALS", "VERIFY_INDEPENDENTLY"),
        ([], True, "UNCERTAIN", "INSUFFICIENT_CONTEXT"),
        (["LINK", "LINK"], False, "UNCERTAIN", "VERIFY_LINK"),
        (["OTP"], True, "UNCERTAIN", "INSUFFICIENT_CONTEXT"),
        (["OTP"], False, "SUSPICIOUS", "VERIFY_OTP"),
        (["URGENCY", "TRANSFER"], False, "SUSPICIOUS", "VERIFY_TRANSFER"),
        (["PASSWORD", "LINK"], False, "SUSPICIOUS", "VERIFY_PASSWORD"),
    ],
)
def test_advice(codes, uncertain, label, advice):
    assert assess(codes, uncertain) == (label, advice)


def test_unknown_input_fails_closed():
    with pytest.raises(ValueError):
        assess(["UNKNOWN"], False)
    with pytest.raises(ValueError):
        assess([], None)
