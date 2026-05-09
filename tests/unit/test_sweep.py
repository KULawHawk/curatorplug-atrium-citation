"""Unit tests for CitationSweep.

Tests use minimal stub repos rather than a real Curator runtime so they're
fast and don't require Curator's full bootstrap. The contract being tested:

* sweep.run() queries audit_repo for migration.move + migration.copy events
* For each event, it queries lineage_repo.get_edges_to(curator_id)
* If edges empty -> add to gaps; else -> increment files_with_lineage
* Errors during per-event inspection are captured in report.errors,
  not raised
* report.completed_at is always set, even on early return
* report.duration_seconds is non-negative
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from curatorplug.atrium_citation.sweep import (
    CitationGap,
    CitationSweep,
    SweepReport,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_audit_event(
    *,
    audit_id: int,
    curator_id: UUID,
    action: str = "migration.move",
    src_path: str = "/old/path.txt",
    dst_path: str = "/new/path.txt",
    occurred_at: datetime | None = None,
    cross_source: bool | None = None,
    src_source_id: str | None = None,
    dst_source_id: str | None = None,
) -> SimpleNamespace:
    """Construct a stub object that quacks like a Curator AuditEntry.

    v0.2: ``cross_source`` / ``src_source_id`` / ``dst_source_id`` mirror
    the Curator v1.6.1 schema-symmetric audit details. When ``cross_source``
    is None (default), the resulting event has NO cross_source key in
    details -- simulates a legacy event from Curator < v1.6.1.
    """
    details = {"src_path": src_path, "dst_path": dst_path}
    if cross_source is not None:
        details["cross_source"] = cross_source
    if src_source_id is not None:
        details["src_source_id"] = src_source_id
    if dst_source_id is not None:
        details["dst_source_id"] = dst_source_id
    return SimpleNamespace(
        audit_id=audit_id,
        actor="curator.migrate",
        action=action,
        entity_type="file",
        entity_id=str(curator_id),
        occurred_at=occurred_at or datetime.now(timezone.utc),
        details=details,
    )


class StubAuditRepo:
    """A minimal AuditRepository stand-in for tests."""

    def __init__(self, move_events: list, copy_events: list) -> None:
        self._move = move_events
        self._copy = copy_events
        self.query_calls: list[dict] = []

    def query(self, **kwargs):
        self.query_calls.append(kwargs)
        action = kwargs.get("action")
        if action == "migration.move":
            return self._move
        if action == "migration.copy":
            return self._copy
        return []


class StubLineageRepo:
    """A minimal LineageRepository stand-in for tests.

    edges_by_to maps curator_id -> list of edge stubs. Files with empty
    list (or missing key) are treated as having no inbound edges.
    """

    def __init__(self, edges_by_to: dict[UUID, list] | None = None) -> None:
        self.edges_by_to = edges_by_to or {}
        self.get_calls: list[UUID] = []

    def get_edges_to(self, curator_id: UUID):
        self.get_calls.append(curator_id)
        return self.edges_by_to.get(curator_id, [])


# ---------------------------------------------------------------------------
# Empty / trivial cases
# ---------------------------------------------------------------------------


def test_run_with_no_migration_events_returns_empty_report():
    """No migration events -> no gaps, no errors, no lineage queries."""
    audit = StubAuditRepo(move_events=[], copy_events=[])
    lineage = StubLineageRepo()

    report = CitationSweep(audit, lineage).run()

    assert report.migration_events_examined == 0
    assert report.gap_count == 0
    assert report.files_with_lineage == 0
    assert report.errors == []
    assert report.completed_at is not None
    assert report.duration_seconds is not None
    assert report.duration_seconds >= 0


def test_run_completes_even_when_audit_query_returns_partial():
    """Move events but no copy events still completes a sweep."""
    cid = uuid4()
    audit = StubAuditRepo(
        move_events=[_make_audit_event(audit_id=1, curator_id=cid)],
        copy_events=[],
    )
    lineage = StubLineageRepo({cid: ["dummy_edge"]})

    report = CitationSweep(audit, lineage).run()

    assert report.migration_events_examined == 1
    assert report.files_with_lineage == 1
    assert report.gap_count == 0


# ---------------------------------------------------------------------------
# Gap detection
# ---------------------------------------------------------------------------


def test_file_with_inbound_edge_is_not_a_gap():
    """A migration event WITH a corresponding lineage edge is fine."""
    cid = uuid4()
    audit = StubAuditRepo(
        move_events=[_make_audit_event(audit_id=42, curator_id=cid)],
        copy_events=[],
    )
    lineage = StubLineageRepo({cid: ["edge1"]})

    report = CitationSweep(audit, lineage).run()

    assert report.gap_count == 0
    assert report.files_with_lineage == 1


def test_file_with_no_inbound_edges_is_a_gap():
    """A migration event with no inbound edges produces a CitationGap."""
    cid = uuid4()
    audit = StubAuditRepo(
        move_events=[
            _make_audit_event(
                audit_id=99,
                curator_id=cid,
                src_path="local:/a",
                dst_path="drive:/b",
            )
        ],
        copy_events=[],
    )
    lineage = StubLineageRepo()  # no edges

    report = CitationSweep(audit, lineage).run()

    assert report.gap_count == 1
    assert report.files_with_lineage == 0
    gap = report.gaps[0]
    assert isinstance(gap, CitationGap)
    assert gap.curator_id == cid
    assert gap.audit_action == "migration.move"
    assert gap.audit_id == 99
    assert gap.src_path == "local:/a"
    assert gap.dst_path == "drive:/b"


def test_mixed_move_and_copy_events_classified_independently():
    """Move events and copy events are both examined; gaps from either show up."""
    cid_move_with_edge = uuid4()
    cid_move_without_edge = uuid4()
    cid_copy_with_edge = uuid4()
    cid_copy_without_edge = uuid4()

    audit = StubAuditRepo(
        move_events=[
            _make_audit_event(audit_id=1, curator_id=cid_move_with_edge),
            _make_audit_event(audit_id=2, curator_id=cid_move_without_edge),
        ],
        copy_events=[
            _make_audit_event(
                audit_id=3,
                curator_id=cid_copy_with_edge,
                action="migration.copy",
            ),
            _make_audit_event(
                audit_id=4,
                curator_id=cid_copy_without_edge,
                action="migration.copy",
            ),
        ],
    )
    lineage = StubLineageRepo(
        {
            cid_move_with_edge: ["edge_a"],
            cid_copy_with_edge: ["edge_b"],
            # cid_move_without_edge and cid_copy_without_edge have no edges
        }
    )

    report = CitationSweep(audit, lineage).run()

    assert report.migration_events_examined == 4
    assert report.files_with_lineage == 2
    assert report.gap_count == 2

    gap_actions = {g.audit_action for g in report.gaps}
    assert gap_actions == {"migration.move", "migration.copy"}

    gap_ids = {g.curator_id for g in report.gaps}
    assert gap_ids == {cid_move_without_edge, cid_copy_without_edge}


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------


def test_invalid_uuid_in_entity_id_recorded_as_error():
    """Malformed entity_id is recorded in errors, doesn't crash sweep."""
    bad_event = SimpleNamespace(
        audit_id=1,
        actor="curator.migrate",
        action="migration.move",
        entity_type="file",
        entity_id="not-a-uuid",
        occurred_at=datetime.now(timezone.utc),
        details={},
    )

    audit = StubAuditRepo(move_events=[bad_event], copy_events=[])
    lineage = StubLineageRepo()

    report = CitationSweep(audit, lineage).run()

    assert report.gap_count == 0
    assert len(report.errors) == 1
    assert report.errors[0][0] == "not-a-uuid"
    assert "invalid UUID" in report.errors[0][1]


def test_lineage_repo_exception_recorded_as_error_not_raised():
    """If get_edges_to raises, that's an error in the report -- sweep continues."""
    cid_ok = uuid4()
    cid_failing = uuid4()

    class FlakyLineageRepo:
        def __init__(self):
            self.calls = 0

        def get_edges_to(self, curator_id):
            self.calls += 1
            if curator_id == cid_failing:
                raise RuntimeError("simulated db error")
            return ["edge"]

    audit = StubAuditRepo(
        move_events=[
            _make_audit_event(audit_id=1, curator_id=cid_ok),
            _make_audit_event(audit_id=2, curator_id=cid_failing),
        ],
        copy_events=[],
    )
    lineage = FlakyLineageRepo()

    report = CitationSweep(audit, lineage).run()

    # The OK file got counted; the failing one is in errors
    assert report.files_with_lineage == 1
    assert report.gap_count == 0
    assert len(report.errors) == 1
    assert str(cid_failing) == report.errors[0][0]
    assert "simulated db error" in report.errors[0][1]


def test_event_with_none_entity_id_is_skipped_silently():
    """Events without entity_id (shouldn't happen for migration.* but defend)."""
    weird_event = SimpleNamespace(
        audit_id=1,
        actor="curator.migrate",
        action="migration.move",
        entity_type="file",
        entity_id=None,
        occurred_at=datetime.now(timezone.utc),
        details={},
    )

    audit = StubAuditRepo(move_events=[weird_event], copy_events=[])
    lineage = StubLineageRepo()

    report = CitationSweep(audit, lineage).run()

    assert report.migration_events_examined == 1
    assert report.gap_count == 0
    assert report.files_with_lineage == 0
    assert report.errors == []


def test_event_with_non_file_entity_type_is_skipped():
    """Migration events on non-file entities (future-proofing) are skipped."""
    bundle_event = SimpleNamespace(
        audit_id=1,
        actor="curator.migrate",
        action="migration.move",
        entity_type="bundle",
        entity_id=str(uuid4()),
        occurred_at=datetime.now(timezone.utc),
        details={},
    )

    audit = StubAuditRepo(move_events=[bundle_event], copy_events=[])
    lineage = StubLineageRepo()

    report = CitationSweep(audit, lineage).run()

    assert report.migration_events_examined == 1
    assert report.gap_count == 0
    assert report.errors == []


# ---------------------------------------------------------------------------
# Report serialization
# ---------------------------------------------------------------------------


def test_sweep_report_summary_dict_is_complete():
    """summary_dict() includes all fields needed for audit emission."""
    cid = uuid4()
    audit = StubAuditRepo(
        move_events=[_make_audit_event(audit_id=1, curator_id=cid)],
        copy_events=[],
    )
    lineage = StubLineageRepo()

    report = CitationSweep(audit, lineage).run()
    summary = report.summary_dict()

    assert "started_at" in summary
    assert "completed_at" in summary
    assert "duration_seconds" in summary
    assert summary["migration_events_examined"] == 1
    assert summary["files_with_lineage"] == 0
    assert summary["gap_count"] == 1
    assert summary["error_count"] == 0


def test_citation_gap_as_dict_serializes_uuid_and_datetime():
    """CitationGap.as_dict() must return JSON-serializable types."""
    import json

    cid = uuid4()
    when = datetime(2026, 5, 8, 12, 0, 0, tzinfo=timezone.utc)
    gap = CitationGap(
        curator_id=cid,
        audit_action="migration.move",
        audit_occurred_at=when,
        src_path="local:/a",
        dst_path="drive:/b",
        audit_id=42,
    )

    d = gap.as_dict()
    # Should not raise -- proves all values are JSON-friendly
    json.dumps(d)

    assert d["curator_id"] == str(cid)
    assert d["audit_occurred_at"] == when.isoformat()
    assert d["src_path"] == "local:/a"
    assert d["dst_path"] == "drive:/b"
    assert d["audit_id"] == 42


# ---------------------------------------------------------------------------
# Audit-limit handling
# ---------------------------------------------------------------------------


def test_audit_limit_passed_through_to_audit_repo_query():
    """Sweep with a custom audit_limit must pass that limit to audit_repo.query."""
    audit = StubAuditRepo(move_events=[], copy_events=[])
    lineage = StubLineageRepo()

    sweeper = CitationSweep(audit, lineage, audit_limit=42)
    sweeper.run()

    # Both the move and copy queries should use limit=42
    assert all(call.get("limit") == 42 for call in audit.query_calls)
    actions_queried = {call.get("action") for call in audit.query_calls}
    assert actions_queried == {"migration.move", "migration.copy"}


# ===========================================================================
# v0.2: cross-source filter (DM-7 + DM-8 + DM-10 + DM-11 RATIFIED 2026-05-09)
# ===========================================================================


class TestV02DefaultConstructor:
    """DM-10: cross_source_only kwarg defaults to True."""

    def test_default_kwarg_is_cross_source_only_true(self):
        sweeper = CitationSweep(StubAuditRepo([], []), StubLineageRepo())
        assert sweeper.cross_source_only is True

    def test_explicit_kwarg_can_disable_filter(self):
        sweeper = CitationSweep(
            StubAuditRepo([], []), StubLineageRepo(),
            cross_source_only=False,
        )
        assert sweeper.cross_source_only is False


class TestV02CrossSourceFilter:
    """DM-7 + DM-8: cross-source-only filter behavior."""

    def test_filter_skips_same_source_events(self):
        """Events with cross_source: False are filtered out and counted
        in events_filtered_same_source."""
        cid = uuid4()
        same_source = _make_audit_event(
            audit_id=1, curator_id=cid,
            cross_source=False,
            src_source_id="local", dst_source_id="local",
        )
        audit = StubAuditRepo(move_events=[same_source], copy_events=[])
        lineage = StubLineageRepo()  # no edges

        report = CitationSweep(
            audit, lineage, cross_source_only=True,
        ).run()

        assert report.events_filtered_same_source == 1
        assert report.gap_count == 0  # NOT flagged as a gap
        assert report.files_with_lineage == 0
        # And lineage was never even queried for the filtered event
        assert len(lineage.get_calls) == 0

    def test_filter_includes_cross_source_events(self):
        """Events with cross_source: True are NOT filtered."""
        cid = uuid4()
        cross_source = _make_audit_event(
            audit_id=1, curator_id=cid,
            cross_source=True,
            src_source_id="local", dst_source_id="gdrive:src_drive",
        )
        audit = StubAuditRepo(move_events=[cross_source], copy_events=[])
        lineage = StubLineageRepo()  # no edges -> gap

        report = CitationSweep(
            audit, lineage, cross_source_only=True,
        ).run()

        assert report.events_filtered_same_source == 0
        assert report.gap_count == 1
        assert report.gaps[0].curator_id == cid

    def test_filter_handles_mixed_events(self):
        """Filter correctly partitions a mixed stream of events."""
        same_cid = uuid4()
        cross_cid = uuid4()
        events = [
            _make_audit_event(
                audit_id=1, curator_id=same_cid,
                cross_source=False, src_source_id="local", dst_source_id="local",
            ),
            _make_audit_event(
                audit_id=2, curator_id=cross_cid,
                cross_source=True,
                src_source_id="local", dst_source_id="gdrive:x",
            ),
        ]
        audit = StubAuditRepo(move_events=events, copy_events=[])
        lineage = StubLineageRepo()  # no edges

        report = CitationSweep(
            audit, lineage, cross_source_only=True,
        ).run()

        assert report.events_filtered_same_source == 1
        assert report.gap_count == 1  # only the cross-source event
        assert report.gaps[0].curator_id == cross_cid

    def test_filter_applies_to_both_move_and_copy_actions(self):
        """Same-source migration.copy events are also filtered."""
        copy_cid = uuid4()
        events = [
            _make_audit_event(
                audit_id=1, curator_id=copy_cid,
                action="migration.copy",
                cross_source=False, src_source_id="local", dst_source_id="local",
            ),
        ]
        audit = StubAuditRepo(move_events=[], copy_events=events)
        lineage = StubLineageRepo()

        report = CitationSweep(
            audit, lineage, cross_source_only=True,
        ).run()

        assert report.events_filtered_same_source == 1
        assert report.gap_count == 0


class TestV02LegacyEvents:
    """DM-7: legacy events (no cross_source key) treated as cross-source."""

    def test_legacy_event_without_cross_source_field_treated_as_cross_source(self):
        """Pessimistic default: missing cross_source key -> flag if no
        lineage edge. Errs toward visibility per DM-7."""
        cid = uuid4()
        # No cross_source key in details (legacy from Curator < v1.6.1)
        legacy = _make_audit_event(audit_id=1, curator_id=cid)
        audit = StubAuditRepo(move_events=[legacy], copy_events=[])
        lineage = StubLineageRepo()  # no edges -> gap

        report = CitationSweep(
            audit, lineage, cross_source_only=True,
        ).run()

        assert report.events_filtered_same_source == 0
        assert report.gap_count == 1
        assert report.gaps[0].curator_id == cid

    def test_legacy_event_with_lineage_edge_not_flagged(self):
        """Legacy event WITH inbound edge: not a gap; counts as having lineage."""
        cid = uuid4()
        legacy = _make_audit_event(audit_id=1, curator_id=cid)
        audit = StubAuditRepo(move_events=[legacy], copy_events=[])
        lineage = StubLineageRepo(edges_by_to={cid: ["some_edge"]})

        report = CitationSweep(
            audit, lineage, cross_source_only=True,
        ).run()

        assert report.gap_count == 0
        assert report.files_with_lineage == 1


class TestV02AllEventsMode:
    """cross_source_only=False reverts to v0.1 'flag everything' behavior."""

    def test_all_events_mode_includes_same_source_events(self):
        cid = uuid4()
        same_source = _make_audit_event(
            audit_id=1, curator_id=cid,
            cross_source=False,
            src_source_id="local", dst_source_id="local",
        )
        audit = StubAuditRepo(move_events=[same_source], copy_events=[])
        lineage = StubLineageRepo()  # no edges -> gap

        report = CitationSweep(
            audit, lineage, cross_source_only=False,
        ).run()

        # In all-events mode, same-source events DO get flagged
        assert report.events_filtered_same_source == 0
        assert report.gap_count == 1
        assert report.gaps[0].curator_id == cid


class TestV02ReportSchema:
    """DM-11: SweepReport gains filter_mode + events_filtered_same_source fields."""

    def test_default_run_filter_mode_is_cross_source_only(self):
        report = CitationSweep(
            StubAuditRepo([], []), StubLineageRepo(),
        ).run()
        assert report.filter_mode == "cross-source-only"

    def test_all_events_run_filter_mode_is_all_events(self):
        report = CitationSweep(
            StubAuditRepo([], []), StubLineageRepo(),
            cross_source_only=False,
        ).run()
        assert report.filter_mode == "all-events"

    def test_summary_dict_includes_v02_fields(self):
        report = CitationSweep(
            StubAuditRepo([], []), StubLineageRepo(),
        ).run()
        d = report.summary_dict()
        assert "filter_mode" in d
        assert "events_filtered_same_source" in d
        assert d["filter_mode"] == "cross-source-only"
        assert d["events_filtered_same_source"] == 0

    def test_summary_dict_reflects_filtered_count(self):
        cid = uuid4()
        ss = _make_audit_event(
            audit_id=1, curator_id=cid,
            cross_source=False,
            src_source_id="local", dst_source_id="local",
        )
        audit = StubAuditRepo(move_events=[ss], copy_events=[])
        report = CitationSweep(audit, StubLineageRepo()).run()
        d = report.summary_dict()
        assert d["events_filtered_same_source"] == 1
