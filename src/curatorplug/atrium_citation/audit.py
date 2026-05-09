"""Audit-log emission helpers for atrium-citation.

Per DM-4 RATIFIED 2026-05-08, the plugin uses Curator's existing audit log
under ``actor='curatorplug.atrium_citation'``. Three actions are emitted
across a sweep's lifecycle:

* ``compliance.citation_sweep_started`` -- one event when sweep begins.
  Details: sweep parameters (audit_limit).
* ``compliance.citation_gap`` -- one event per gap found. Details: the
  full CitationGap as a dict (curator_id, audit_action, src_path, dst_path).
* ``compliance.citation_sweep_completed`` -- one event when sweep finishes.
  Details: SweepReport.summary_dict().

All emissions are best-effort: an exception during audit emission is logged
but never raises, since per DM-1 RATIFIED the plugin never refuses to
proceed on observation failures.
"""

from __future__ import annotations

from typing import Any

from loguru import logger

from curatorplug.atrium_citation.sweep import CitationGap, SweepReport


# Constants matching plugin.py for consistency.
_ACTOR = "curatorplug.atrium_citation"
_ACTION_SWEEP_STARTED = "compliance.citation_sweep_started"
_ACTION_GAP = "compliance.citation_gap"
_ACTION_SWEEP_COMPLETED = "compliance.citation_sweep_completed"


def emit_sweep_started(audit_repo: Any, *, audit_limit: int) -> None:
    """Log that a sweep is starting. Best-effort.

    Args:
        audit_repo: Curator's AuditRepository instance.
        audit_limit: the audit_limit parameter the sweep is using.
    """
    try:
        audit_repo.log(
            actor=_ACTOR,
            action=_ACTION_SWEEP_STARTED,
            details={"audit_limit": audit_limit},
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "atrium_citation: failed to emit {action} audit event: {exc}",
            action=_ACTION_SWEEP_STARTED,
            exc=exc,
        )


def emit_gap(audit_repo: Any, gap: CitationGap) -> None:
    """Log a single citation gap. Best-effort.

    Args:
        audit_repo: Curator's AuditRepository instance.
        gap: the CitationGap to record.
    """
    try:
        audit_repo.log(
            actor=_ACTOR,
            action=_ACTION_GAP,
            entity_type="file",
            entity_id=str(gap.curator_id),
            details=gap.as_dict(),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "atrium_citation: failed to emit {action} audit event for {cid}: {exc}",
            action=_ACTION_GAP,
            cid=gap.curator_id,
            exc=exc,
        )


def emit_sweep_completed(audit_repo: Any, report: SweepReport) -> None:
    """Log that a sweep has finished. Best-effort.

    Args:
        audit_repo: Curator's AuditRepository instance.
        report: the populated SweepReport.
    """
    try:
        audit_repo.log(
            actor=_ACTOR,
            action=_ACTION_SWEEP_COMPLETED,
            details=report.summary_dict(),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "atrium_citation: failed to emit {action} audit event: {exc}",
            action=_ACTION_SWEEP_COMPLETED,
            exc=exc,
        )


def emit_full_sweep(audit_repo: Any, report: SweepReport, *, audit_limit: int) -> None:
    """Convenience: emit sweep_started + per-gap + sweep_completed in order.

    The CLI typically calls ``emit_sweep_started`` BEFORE running the sweep
    so the start event has the correct timestamp. This helper is for cases
    where a caller wants to retroactively log a completed sweep (e.g.,
    replaying a sweep result for testing). The 'started' event will have
    the report's started_at as occurred_at if audit_repo.log supports the
    'when' kwarg; otherwise it'll be the current time.

    Most callers should use ``emit_sweep_started`` before calling
    ``CitationSweep.run()`` and ``emit_sweep_completed`` after, with
    per-gap emissions interspersed via ``emit_gap`` for each gap.
    """
    emit_sweep_started(audit_repo, audit_limit=audit_limit)
    for gap in report.gaps:
        emit_gap(audit_repo, gap)
    emit_sweep_completed(audit_repo, report)
