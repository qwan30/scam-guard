# Telemetry runbook

This repository has correlation fields in Core audit and outbox records. Protect now creates one opaque trace identifier per browser request, returns it as `X-Request-ID`, and forwards it to Core as `X-Request-ID` plus a W3C `traceparent` with a new span. Do not put tenant identifiers, bearer tokens, evidence bytes, OCR text, recipient names or model inputs in logs or metric labels.

## Required signals

Use the SLI definitions in [slo-map.yaml](slo-map.yaml). Export counters and histograms with bounded labels only.

| Signal | Required labels | Alert input |
|---|---|---|
| request count | route, method, status class | availability denominator |
| request latency | route, outcome | NFR-01, NFR-16 |
| decision state | action, result class | degraded and unavailable split |
| queue age | lane, state | NFR-18 |
| event lag | topic, consumer group | NFR-09 |
| reconciliation | result class | NFR-19 |
| purge and restore | operation, result class | NFR-10, NFR-21 |

## Runtime surface

The loopback gateway exposes `GET /metrics` in Prometheus text format. Core exposes `GET /actuator/metrics` with bounded method, route class, status class, request count, duration sum/count and fixed duration buckets at 50ms, 100ms, 250ms, 400ms, 750ms, 1s, 2.5s, 5s and 10s. Both exporters store counters in process memory, so a restart resets the counters and the endpoints are not replacements for a production metrics backend.

## Release checks

1. Confirm every request has an opaque correlation ID and that retries retain the same command key.
2. Confirm error responses expose a safe error code and correlation ID only.
3. Confirm dashboards include failed, timed-out and degraded requests in the denominator.
4. Confirm alerts have an owner, a threshold, a runbook link and a test notification destination.
5. Redact logs before exporting them. Run the secret scan and the isolation tests again after changing instrumentation.

For the current capacity evidence, run `python tests/wallet/run_capacity_probe.py` with Docker Desktop active. Preserve the JSON output under `docs/evidence/` with the host, offered rate, client count, pool size, status counts, Core request counters and p50/p95/p99 values. A completed request count does not establish the latency target. Treat any missed target as a release finding.

The gateway metrics endpoint is a sandbox exporter. The manifest records telemetry as `partial` because scraping, alert routing, retention and dashboard ownership still require an approved production deployment. The SLO file is a target map, not measured production evidence.
