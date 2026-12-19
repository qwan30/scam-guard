from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from pipeline.graph.temporal import Edge, Graph

T = datetime(2030, 1, 1, tzinfo=timezone.utc)
DAY = timedelta(days=1)


def edge(source="u", target="v", **kwargs):
    return Edge(
        "a",
        source,
        target,
        "SENT_TO",
        T,
        T,
        source_event_id=f"{source}-{target}",
        **kwargs,
    )


def test_cutoff_scope_and_bound(tmp_path):
    g = Graph(tmp_path / "g.db")
    g.add(edge())
    g.add(replace(edge("u", "x"), tenant="b"))
    g.add(replace(edge("v", "w"), available_at=T + DAY))
    assert g.neighbors("a", "u", T) == ()
    assert g.neighbors("a", "u", T + DAY / 2) == (("u", "v", "SENT_TO"),)
    assert g.neighbors("b", "u", T + DAY) == (("u", "x", "SENT_TO"),)
    assert len(g.neighbors("a", "u", T + DAY)) == 2
    for depth in (0, 3, True):
        with pytest.raises(ValueError):
            g.neighbors("a", "u", T, depth)
    with pytest.raises(OverflowError):
        g.neighbors("a", "u", T + DAY, limit=1)


def test_replay_and_late_revocation(tmp_path):
    path = tmp_path / "g.db"
    g = Graph(path)
    g.add(
        replace(
            edge(),
            revision=2,
            revoked=True,
            available_at=T + DAY,
            source_event_id="correction",
        )
    )
    g.add(edge())
    g.add(edge())
    with pytest.raises(ValueError):
        g.add(replace(edge(), revoked=True))
    reopened = Graph(path)
    assert reopened.traverse("a", "u", T + DAY / 2) == (edge(),)
    assert reopened.neighbors("a", "u", T + DAY) == ()


def test_expired_revision_does_not_restore_old_state(tmp_path):
    g = Graph(tmp_path / "g.db")
    g.add(edge())
    g.add(replace(edge(), revision=2, source_event_id="updated", valid_to=T + DAY))
    assert g.neighbors("a", "u", T + DAY) == ()


def test_scan_budget_includes_revoked_edges(tmp_path):
    g = Graph(tmp_path / "g.db", scan_limit=2)
    for target in "xyz":
        g.add(edge(target=target, revoked=True))
    with pytest.raises(OverflowError):
        g.neighbors("a", "u", T + DAY)


def test_invalid_provenance(tmp_path):
    g = Graph(tmp_path / "g.db")
    for change in (
        dict(source_event_id=" "),
        dict(revision=0),
        dict(occurred_at=T + DAY),
        dict(valid_to=T),
    ):
        with pytest.raises(ValueError):
            g.add(replace(edge(), **change))


def test_parallel_relationships_and_cycle_count_each_edge_once(tmp_path):
    g = Graph(tmp_path / "g.db", scan_limit=3)
    relationships = (
        replace(edge(), kind="REFERENCES", source_event_id="ref"),
        edge(),
        edge("v", "u"),
    )
    for relationship in relationships:
        g.add(relationship)
    assert g.traverse("a", "u", T + DAY, limit=3) == relationships
    with pytest.raises(OverflowError, match="result budget"):
        g.traverse("a", "u", T + DAY, limit=2)
