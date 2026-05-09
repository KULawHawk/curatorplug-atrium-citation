"""Unit tests for audit-emission helpers.

Tests verify that the helpers call audit_repo.log() with the right
actor + action + details, and that exceptions during emission are
caught and logged but never raised.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from curatorplug.atrium_citation.audit import (
    emit_full_sweep,
    emit_gap,
    emit_sweep_completed,
    emit_sweep_started,
)
from curatorplug.atrium_citation.sweep import CitationGap, SweepReport


_ACTOR = "curatorplug.atrium_citation"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class StubAuditRepoLogger:
    """Captures audit_repo.log calls for verification."""

    def __init__(self, *, raise_exc: Exception | None = None) -> None:
        self.calls: list[dict] = []
        self.raise_exc = raise_exc

    def log(self, actor, action, *, entity_type=None, entity_id=None,
            details=None, when=None):
        if self.raise_exc:
            raise self.raise_exc
        self.calls.append({
            "actor": actor,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "details": details,
            "when": when,
        })


def _make_gap() -> CitationGap:
    return CitationGap(
        curator_id=uuid4(),
        audit_action="migration.move",
        audit_occurred_at=datetime.now(timezone.utc),
        src_path="local:/a",
        dst_path="drive:/b",
        audit_id=1,
    )


def _make_report(*, gap_count: int = 0) -> SweepReport:
    started = datetime.now(timezone.utc)
    report = SweepReport(started_at=started)
    report.completed_at = started
    report.migration_events_examined = gap_count
    report.gaps = [_make_gap() for _ in range(gap_count)]
    return report


# ---------------------------------------------------------------------------
# emit_sweep_started
# ---------------------------------------------------------------------------


def test_emit_sweep_started_uses_correct_actor_and_action():
    repo = StubAuditRepoLogger()

    emit_sweep_started(repo, audit_limit=500)

    assert len(repo.calls) == 1
    call = repo.calls[0]
    assert call["actor"] == _ACTOR
    assert call["action"] == "compliance.citation_sweep_started"
    assert call["details"] == {"audit_limit": 500}
    assert call["entity_type"] is None
    assert call["entity_id"] is None


def test_emit_sweep_started_swallows_exceptions():
    """Per DM-1 advisory: audit emission failures must not raise."""
    repo = StubAuditRepoLogger(raise_exc=RuntimeError("audit log down"))

    # Must not raise
    emit_sweep_started(repo, audit_limit=100)
    # Stub never recorded the call (it raised first)
    assert repo.calls == []


# ---------------------------------------------------------------------------
# emit_gap
# ---------------------------------------------------------------------------


def test_emit_gap_uses_correct_action_and_carries_gap_details():
    repo = StubAuditRepoLogger()
    gap = _make_gap()

    emit_gap(repo, gap)

    assert len(repo.calls) == 1
    call = repo.calls[0]
    assert call["actor"] == _ACTOR
    assert call["action"] == "compliance.citation_gap"
    assert call["entity_type"] == "file"
    assert call["entity_id"] == str(gap.curator_id)
    assert call["details"] == gap.as_dict()


def test_emit_gap_swallows_exceptions():
    repo = StubAuditRepoLogger(raise_exc=ValueError("oops"))
    gap = _make_gap()

    emit_gap(repo, gap)  # must not raise


# ---------------------------------------------------------------------------
# emit_sweep_completed
# ---------------------------------------------------------------------------


def test_emit_sweep_completed_carries_report_summary():
    repo = StubAuditRepoLogger()
    report = _make_report(gap_count=3)

    emit_sweep_completed(repo, report)

    assert len(repo.calls) == 1
    call = repo.calls[0]
    assert call["actor"] == _ACTOR
    assert call["action"] == "compliance.citation_sweep_completed"
    assert call["details"] == report.summary_dict()
    assert call["details"]["gap_count"] == 3


def test_emit_sweep_completed_swallows_exceptions():
    repo = StubAuditRepoLogger(raise_exc=RuntimeError("boom"))
    report = _make_report()

    emit_sweep_completed(repo, report)  # must not raise


# ---------------------------------------------------------------------------
# emit_full_sweep convenience
# ---------------------------------------------------------------------------


def test_emit_full_sweep_emits_started_then_gaps_then_completed():
    """The convenience helper emits all three phases in the right order."""
    repo = StubAuditRepoLogger()
    report = _make_report(gap_count=2)

    emit_full_sweep(repo, report, audit_limit=200)

    # 1 started + 2 gaps + 1 completed = 4 calls
    assert len(repo.calls) == 4
    actions = [c["action"] for c in repo.calls]
    assert actions == [
        "compliance.citation_sweep_started",
        "compliance.citation_gap",
        "compliance.citation_gap",
        "compliance.citation_sweep_completed",
    ]


def test_emit_full_sweep_with_zero_gaps_emits_just_two_events():
    """If the report has no gaps, only started + completed events are emitted."""
    repo = StubAuditRepoLogger()
    report = _make_report(gap_count=0)

    emit_full_sweep(repo, report, audit_limit=50)

    assert len(repo.calls) == 2
    actions = [c["action"] for c in repo.calls]
    assert actions == [
        "compliance.citation_sweep_started",
        "compliance.citation_sweep_completed",
    ]
