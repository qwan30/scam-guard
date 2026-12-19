# WP07 temporal projection

The offline SQLite projection supports authorized callers querying one tenant. Each revision carries its source event, validity and availability. Traversal uses one read snapshot and limits both scanned versions and returned edges. Rebuild older derived databases from canonical events before use.

Run python -m pytest pipeline/graph -q. The six local regression tests cover the projection only. Kafka ingestion, investigator authorization, aggregate serving, Neo4j, calibration, B3 through B4a and Gate C comparisons remain open.

Independent review found that traversal skipped parallel edges and cycles. The corrected implementation expands each node once and counts every visible relationship. The reviewer confirmed three edges at limit three and overflow at limit two. All six graph tests passed. The combined graph, evidence, features, batch and lineage suite passed 32 tests with Docker Redis.
