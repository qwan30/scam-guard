"""Deterministic URL risk checks for the disposable Protect sandbox."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from typing import Protocol
from urllib.parse import SplitResult, urlsplit, urlunsplit


class UrlScanError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ProviderHit:
    provider: str
    confidence: str = "high"
    reference: str | None = None
    source_url: str | None = None
    license: str | None = None


class ThreatIntelProvider(Protocol):
    name: str

    def lookup(self, canonical_url: str) -> ProviderHit | None: ...


@dataclass(frozen=True, slots=True)
class UrlScanResult:
    url: str
    canonical_url: str
    score: int
    verdict: str
    action: str
    reasons: tuple[str, ...]
    provider_hits: tuple[ProviderHit, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "url": self.url,
            "canonical_url": self.canonical_url,
            "score": self.score,
            "verdict": self.verdict,
            "action": self.action,
            "reasons": list(self.reasons),
            "provider_hits": [
                {
                    "provider": hit.provider,
                    "confidence": hit.confidence,
                    **({"reference": hit.reference} if hit.reference else {}),
                    **({"source_url": hit.source_url} if hit.source_url else {}),
                    **({"license": hit.license} if hit.license else {}),
                }
                for hit in self.provider_hits
            ],
        }


_SHORTENERS = frozenset(
    {
        "bit.ly",
        "goo.gl",
        "is.gd",
        "t.co",
        "tinyurl.com",
        "cutt.ly",
        "rb.gy",
    }
)
_HOST_RE = re.compile(r"^[a-z0-9.-]+$")


def _host_is_public(host: str) -> bool:
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return True
    return not (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_unspecified
        or address.is_reserved
    )


def canonicalize(raw: str) -> SplitResult:
    if not isinstance(raw, str) or not raw or len(raw) > 2048:
        raise UrlScanError("invalid URL")
    try:
        parsed = urlsplit(raw.strip())
    except ValueError:
        raise UrlScanError("invalid URL") from None
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise UrlScanError("only HTTP(S) URLs are supported")
    if parsed.username is not None or parsed.password is not None:
        raise UrlScanError("URL credentials are not allowed")
    host = parsed.hostname.rstrip(".").lower()
    try:
        host = host.encode("idna").decode("ascii")
        port = parsed.port
    except (UnicodeError, ValueError):
        raise UrlScanError("invalid URL host") from None
    if (
        not host
        or any(not label for label in host.split("."))
        or not _HOST_RE.fullmatch(host)
        or not _host_is_public(host)
    ):
        raise UrlScanError("private or invalid URL host")
    if port is not None and not 1 <= port <= 65535:
        raise UrlScanError("invalid URL port")
    if port in {80, 443} and (
        (parsed.scheme.lower(), port) in (("http", 80), ("https", 443))
    ):
        port = None
    netloc = host if port is None else f"{host}:{port}"
    path = parsed.path or "/"
    return SplitResult(parsed.scheme.lower(), netloc, path, parsed.query, "")


def _reason(code: str, detail: str) -> str:
    return f"{code}: {detail}"


class UrlScanner:
    def __init__(self, providers: tuple[ThreatIntelProvider, ...] = ()) -> None:
        self._providers = tuple(providers)

    def scan(self, raw: str) -> UrlScanResult:
        parsed = canonicalize(raw)
        canonical = urlunsplit(parsed)
        reasons: list[str] = []
        score = 0
        if parsed.scheme != "https":
            score += 20
            reasons.append(_reason("NO_TLS", "URL does not use HTTPS"))
        if parsed.hostname and any(
            label.startswith("xn--") for label in parsed.hostname.split(".")
        ):
            score += 20
            reasons.append(
                _reason("PUNYCODE_HOST", "hostname uses internationalized encoding")
            )
        if parsed.hostname and parsed.hostname in _SHORTENERS:
            score += 15
            reasons.append(
                _reason("SHORTENER", "short-link host hides the final destination")
            )
        if parsed.hostname and parsed.hostname.replace(".", "").isdigit():
            score += 20
            reasons.append(_reason("NUMERIC_HOST", "numeric host is harder to verify"))
        if parsed.hostname and parsed.hostname.count(".") >= 4:
            score += 10
            reasons.append(
                _reason("DEEP_SUBDOMAIN", "hostname has many subdomain labels")
            )
        hits = tuple(
            hit
            for provider in self._providers
            if (hit := provider.lookup(canonical)) is not None
        )
        if hits:
            score = 100
            reasons.append(
                _reason(
                    "THREAT_INTEL_HIT",
                    ", ".join(sorted({hit.provider for hit in hits})),
                )
            )
        score = min(score, 100)
        if score >= 80:
            verdict, action = "MALICIOUS", "BLOCK"
        elif score >= 35:
            verdict, action = "SUSPICIOUS", "REVIEW"
        else:
            verdict, action = "NO_OBVIOUS_SIGNALS", "ALLOW_WITH_CAUTION"
        return UrlScanResult(
            raw,
            canonical,
            score,
            verdict,
            action,
            tuple(reasons),
            hits,
        )


class MappingThreatIntelProvider:
    """Small deterministic provider used by tests and local demonstrations."""

    def __init__(self, name: str, entries: dict[str, ProviderHit]) -> None:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("provider name")
        self.name = name
        self._entries = dict(entries)

    def lookup(self, canonical_url: str) -> ProviderHit | None:
        hit = self._entries.get(canonical_url)
        if hit is None:
            return None
        if hit.provider != self.name:
            return ProviderHit(
                self.name,
                hit.confidence,
                hit.reference,
                hit.source_url,
                hit.license,
            )
        return hit


@dataclass(frozen=True, slots=True)
class FeedMetadata:
    name: str
    source_url: str
    license: str
    fetched_at: datetime
    expires_at: datetime

    def __post_init__(self) -> None:
        if (
            not all(
                isinstance(value, str)
                for value in (self.name, self.source_url, self.license)
            )
            or not self.name.strip()
            or not self.source_url.strip()
            or not self.license.strip()
        ):
            raise ValueError("feed metadata")
        if (
            not isinstance(self.fetched_at, datetime)
            or not isinstance(self.expires_at, datetime)
            or self.fetched_at.tzinfo != timezone.utc
            or self.expires_at.tzinfo != timezone.utc
        ):
            raise ValueError("feed timestamps must be UTC")
        if self.expires_at <= self.fetched_at:
            raise ValueError("feed expiry")


class StaticFeedProvider:
    """Offline URL feed adapter with provenance, license and expiry metadata."""

    def __init__(
        self, metadata: FeedMetadata, urls: frozenset[str], digest: str
    ) -> None:
        self.name = metadata.name
        self.metadata = metadata
        self._urls = urls
        self._digest = digest

    @classmethod
    def from_text(
        cls,
        metadata: FeedMetadata,
        text: str,
    ) -> "StaticFeedProvider":
        if not isinstance(text, str):
            raise ValueError("feed text")
        urls = set()
        for line in text.splitlines():
            value = line.strip()
            if not value or value.startswith("#"):
                continue
            urls.add(urlunsplit(canonicalize(value)))
        return cls(metadata, frozenset(urls), sha256(text.encode("utf-8")).hexdigest())

    def lookup(self, canonical_url: str) -> ProviderHit | None:
        if datetime.now(timezone.utc) >= self.metadata.expires_at:
            return None
        if canonical_url not in self._urls:
            return None
        return ProviderHit(
            self.name,
            "high",
            f"sha256:{self._digest}",
            self.metadata.source_url,
            self.metadata.license,
        )
