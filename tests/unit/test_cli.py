"""Unit tests for the curator-citation CLI.

Tests the Typer app in isolation using ``CliRunner`` -- no real Curator
runtime is built. We patch ``_build_runtime`` to return stubs so the CLI
exercises its argument parsing, output formatting, and exit codes
without database I/O.
"""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from typer.testing import CliRunner

from curatorplug.atrium_citation.cli import app
from curatorplug.atrium_citation.sweep import CitationGap, SweepReport


runner = CliRunner()


# ---------------------------------------------------------------------------
# Stubs
# ---------------------------------------------------------------------------


class _CapturingAuditRepo:
    """Capture audit_repo.log + audit_repo.query calls for verification."""

    def __init__(self, query_results=None) -> None:
        self.log_calls = []
        self.query_results = query_results or {}

    def log(self, actor, action, *, entity_type=None, entity_id=None,
            details=None, when=None):
        self.log_calls.append({
            "actor": actor,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "details": details,
        })

    def query(self, **kwargs):
        action = kwargs.get("action")
        return self.query_results.get(action, [])


class _StubLineageRepo:
    def __init__(self, edges_by_to=None):
        self.edges_by_to = edges_by_to or {}

    def get_edges_to(self, curator_id):
        return self.edges_by_to.get(curator_id, [])


def _runtime(audit_repo, lineage_repo):
    """Build a minimal runtime stub with the two repos atrium-citation needs."""
    return SimpleNamespace(audit_repo=audit_repo, lineage_repo=lineage_repo)


# ---------------------------------------------------------------------------
# version subcommand
# ---------------------------------------------------------------------------


def test_version_prints_plugin_version():
    """``curator-citation version`` reports the package version."""
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert "curatorplug-atrium-citation" in result.stdout
    # We don't hardcode the version string here -- just verify the package
    # name made it through.


# ---------------------------------------------------------------------------
# sweep subcommand
# ---------------------------------------------------------------------------


def test_sweep_with_no_events_returns_zero_exit_code():
    """A clean sweep (no events, no gaps) exits 0."""
    audit = _CapturingAuditRepo()  # all queries return []
    lineage = _StubLineageRepo()

    with patch(
        "curatorplug.atrium_citation.cli._build_runtime",
        return_value=_runtime(audit, lineage),
    ):
        result = runner.invoke(app, ["sweep"])

    assert result.exit_code == 0
    assert "completed" in result.stdout.lower()
    assert "gaps: 0" in result.stdout


def test_sweep_with_gaps_returns_exit_code_1():
    """A sweep that finds gaps exits with code 1 (advisory finding)."""
    cid = uuid4()
    move_event = SimpleNamespace(
        audit_id=42,
        actor="curator.migrate",
        action="migration.move",
        entity_type="file",
        entity_id=str(cid),
        occurred_at=datetime.now(timezone.utc),
        details={"src_path": "local:/a", "dst_path": "drive:/b"},
    )
    audit = _CapturingAuditRepo(query_results={"migration.move": [move_event]})
    lineage = _StubLineageRepo()  # no edges -> gap

    with patch(
        "curatorplug.atrium_citation.cli._build_runtime",
        return_value=_runtime(audit, lineage),
    ):
        result = runner.invoke(app, ["sweep"])

    assert result.exit_code == 1
    assert "gaps: 1" in result.stdout
    assert str(cid) in result.stdout
    assert "local:/a" in result.stdout
    assert "drive:/b" in result.stdout


def test_sweep_emits_audit_events_by_default():
    """``sweep`` (no flags) emits sweep_started + per-gap + sweep_completed."""
    cid = uuid4()
    move_event = SimpleNamespace(
        audit_id=1,
        actor="curator.migrate",
        action="migration.move",
        entity_type="file",
        entity_id=str(cid),
        occurred_at=datetime.now(timezone.utc),
        details={"src_path": "a", "dst_path": "b"},
    )
    audit = _CapturingAuditRepo(query_results={"migration.move": [move_event]})
    lineage = _StubLineageRepo()

    with patch(
        "curatorplug.atrium_citation.cli._build_runtime",
        return_value=_runtime(audit, lineage),
    ):
        runner.invoke(app, ["sweep"])

    actions = [call["action"] for call in audit.log_calls]
    assert "compliance.citation_sweep_started" in actions
    assert "compliance.citation_gap" in actions
    assert "compliance.citation_sweep_completed" in actions


def test_sweep_with_no_audit_flag_skips_emissions():
    """``sweep --no-audit`` runs the sweep but doesn't write audit events."""
    cid = uuid4()
    move_event = SimpleNamespace(
        audit_id=1,
        actor="curator.migrate",
        action="migration.move",
        entity_type="file",
        entity_id=str(cid),
        occurred_at=datetime.now(timezone.utc),
        details={"src_path": "a", "dst_path": "b"},
    )
    audit = _CapturingAuditRepo(query_results={"migration.move": [move_event]})
    lineage = _StubLineageRepo()

    with patch(
        "curatorplug.atrium_citation.cli._build_runtime",
        return_value=_runtime(audit, lineage),
    ):
        runner.invoke(app, ["sweep", "--no-audit"])

    assert audit.log_calls == []


def test_sweep_quiet_flag_suppresses_per_gap_output():
    """``sweep --quiet`` prints summary but not per-gap detail lines."""
    cid = uuid4()
    move_event = SimpleNamespace(
        audit_id=1,
        actor="curator.migrate",
        action="migration.move",
        entity_type="file",
        entity_id=str(cid),
        occurred_at=datetime.now(timezone.utc),
        details={"src_path": "secret_path", "dst_path": "b"},
    )
    audit = _CapturingAuditRepo(query_results={"migration.move": [move_event]})
    lineage = _StubLineageRepo()

    with patch(
        "curatorplug.atrium_citation.cli._build_runtime",
        return_value=_runtime(audit, lineage),
    ):
        result = runner.invoke(app, ["sweep", "--quiet"])

    assert result.exit_code == 1  # gaps still cause non-zero exit
    # Summary still shown
    assert "gaps: 1" in result.stdout
    # Per-gap line suppressed
    assert "secret_path" not in result.stdout


# ---------------------------------------------------------------------------
# status subcommand
# ---------------------------------------------------------------------------


def test_status_with_no_events_prints_helpful_message():
    """``status`` when no events exist tells user how to run a sweep."""
    audit = _CapturingAuditRepo()
    lineage = _StubLineageRepo()

    with patch(
        "curatorplug.atrium_citation.cli._build_runtime",
        return_value=_runtime(audit, lineage),
    ):
        result = runner.invoke(app, ["status"])

    assert result.exit_code == 0
    assert "no citation-sweep audit events" in result.stdout.lower()
    assert "curator-citation sweep" in result.stdout


def test_status_lists_recent_audit_events():
    """``status`` shows the most recent compliance.citation_* events."""
    started_event = SimpleNamespace(
        audit_id=1,
        actor="curatorplug.atrium_citation",
        action="compliance.citation_sweep_started",
        entity_type=None,
        entity_id=None,
        occurred_at=datetime(2026, 5, 8, 10, 0, tzinfo=timezone.utc),
        details={},
    )
    completed_event = SimpleNamespace(
        audit_id=2,
        actor="curatorplug.atrium_citation",
        action="compliance.citation_sweep_completed",
        entity_type=None,
        entity_id=None,
        occurred_at=datetime(2026, 5, 8, 10, 1, tzinfo=timezone.utc),
        details={"gap_count": 3},
    )
    audit = _CapturingAuditRepo(query_results={
        "compliance.citation_sweep_started": [started_event],
        "compliance.citation_sweep_completed": [completed_event],
        "compliance.citation_gap": [],
    })

    with patch(
        "curatorplug.atrium_citation.cli._build_runtime",
        return_value=_runtime(audit, _StubLineageRepo()),
    ):
        result = runner.invoke(app, ["status"])

    assert result.exit_code == 0
    # Both events appear, completed first (sorted DESC by timestamp)
    sweep_completed_idx = result.stdout.find("compliance.citation_sweep_completed")
    sweep_started_idx = result.stdout.find("compliance.citation_sweep_started")
    assert sweep_completed_idx >= 0 and sweep_started_idx >= 0
    assert sweep_completed_idx < sweep_started_idx
