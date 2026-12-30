# Threat-intelligence URL checks

Protect now exposes `url-scan` through the authenticated loopback `/wallet` gateway. The check is deterministic and offline by default. It canonicalizes HTTP(S) URLs, removes fragments, rejects credentials and literal private or loopback hosts, and returns a score, action, reasons and provider provenance. It never opens the supplied URL.

The built-in checks are intentionally advisory. `ALLOW_WITH_CAUTION` means that no configured signal matched. It does not establish that a site is safe. `REVIEW` covers signals such as HTTP, URL shorteners and deep subdomains. A provider hit produces `BLOCK` and includes the provider name, source URL, license and feed hash when those fields are available.

## Feed adapter

`services/protect/url_scan.py` contains `StaticFeedProvider`. Feed ingestion is explicit and offline. A caller supplies the feed text and `FeedMetadata` with a source URL, license, UTC fetch time and expiry time. Expired feeds are ignored. Invalid entries fail ingestion instead of silently entering the set. The SHA-256 digest is returned as provenance on a hit.

This boundary is suitable for feeds such as URLhaus, OpenPhish or PhishTank after their terms, authentication and permitted use have been reviewed. The project does not bundle or fetch those feeds. URLhaus documents a malware-distribution URL API at <https://urlhaus.abuse.ch/api/>. OpenPhish documents a public feed and its non-commercial terms at <https://github.com/openphish/public_feed>. PhishTank lookup tooling demonstrates an expiring local cache at <https://github.com/Lookyloo/phishtank-lookup>. Google Safe Browsing has a separate lookup API at <https://developers.google.com/safe-browsing/v4/lookup-api>.

The provider interface also leaves room for a remote adapter. Such an adapter must keep API keys out of source, record license and freshness metadata, enforce timeouts, and validate resolved addresses before any fetch. A remote adapter must not weaken the local private-host rejection.

## Design references

- url.vet uses parallel URL checks, explainable reasons and a verdict. This project applies the explainability and provider separation without copying its network fetch behavior.
- Stripe Radar separates score, allow/block/review actions, lists and analyst feedback. The current endpoint adopts the score/action contract. Review labels and calibration remain future work.
- Neo4j fraud examples use shared-account, recipient and device graph features. The existing temporal graph module can provide those features in a later shadow-scoring experiment after benchmark calibration.

The current implementation stays sandbox-safe and does not claim a production detection rate.
