from datetime import datetime, timedelta, timezone

from services.protect.url_scan import (
    FeedMetadata,
    MappingThreatIntelProvider,
    ProviderHit,
    StaticFeedProvider,
    UrlScanError,
    UrlScanner,
    canonicalize,
)


def test_canonicalize_removes_fragment_and_default_port():
    assert str(canonicalize(" HTTPS://Example.COM:443/a?b=1#tracking ")) == (
        "SplitResult(scheme='https', netloc='example.com', path='/a', query='b=1', fragment='')"
    )


def test_canonicalize_rejects_credentials_and_private_targets():
    for value in (
        "https://user:password@example.com/",
        "http://127.0.0.1/",
        "http://localhost/admin",
        "http://[::1]/",
    ):
        try:
            canonicalize(value)
        except UrlScanError:
            continue
        raise AssertionError(value)


def test_canonicalize_wraps_malformed_bracketed_host():
    try:
        canonicalize("http://[malformed/")
    except UrlScanError:
        return
    raise AssertionError("malformed host was accepted")


def test_scanner_returns_explainable_shortener_signal():
    result = UrlScanner().scan("http://bit.ly/example")
    assert result.verdict == "SUSPICIOUS"
    assert result.action == "REVIEW"
    assert "SHORTENER" in result.reasons[1]
    assert result.canonical_url == "http://bit.ly/example"


def test_provider_hit_blocks_and_keeps_provenance():
    provider = MappingThreatIntelProvider(
        "local-feed",
        {"https://example.com/fake": ProviderHit("local-feed", "high", "feed-row-7")},
    )
    result = UrlScanner((provider,)).scan("https://example.com/fake#fragment")
    assert result.verdict == "MALICIOUS"
    assert result.action == "BLOCK"
    assert result.provider_hits[0].provider == "local-feed"
    assert result.as_dict()["provider_hits"][0]["reference"] == "feed-row-7"


def test_clean_url_is_allow_with_caution_and_never_claims_verification():
    result = UrlScanner().scan("https://example.com/help")
    assert result.verdict == "NO_OBVIOUS_SIGNALS"
    assert result.action == "ALLOW_WITH_CAUTION"
    assert result.score == 0


def test_static_feed_preserves_license_source_and_expires():
    now = datetime.now(timezone.utc)
    metadata = FeedMetadata(
        "test-feed",
        "https://feeds.example.test/list",
        "CC BY 4.0",
        now - timedelta(minutes=1),
        now + timedelta(minutes=1),
    )
    provider = StaticFeedProvider.from_text(
        metadata, "# canonical URL feed\nhttps://example.com/bad#ignored\n"
    )
    result = UrlScanner((provider,)).scan("https://example.com/bad")
    hit = result.provider_hits[0]
    assert hit.source_url == metadata.source_url
    assert hit.license == metadata.license
    assert hit.reference.startswith("sha256:")

    expired = FeedMetadata(
        metadata.name,
        metadata.source_url,
        metadata.license,
        now - timedelta(minutes=2),
        now - timedelta(minutes=1),
    )
    assert (
        UrlScanner((StaticFeedProvider.from_text(expired, "https://example.com/bad"),))
        .scan("https://example.com/bad")
        .verdict
        == "NO_OBVIOUS_SIGNALS"
    )
