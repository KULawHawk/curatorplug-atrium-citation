"""Deferred citation-chain sweep for atrium-citation.

The sweep is the v0.1 mechanism for detecting citation-chain gaps per DM-3
RATIFIED 2026-05-08. It walks Curator's audit log + lineage repository at
sweep time (not at write time) and reports files that were moved or copied
through a migration but lack a corresponding inbound lineage edge.

DESIGN NOTE on scope vs. DM-2:
DM-2 RATIFIED says "cross-source writes only" should require lineage edges.
However, the ``migration.move`` and ``migration.copy`` audit details that
Curator's MigrationService emits do NOT include a ``cross_source`` flag, only
``src_path``, ``dst_path``, ``size``, ``xxhash3_128``. Determining
cross-source-ness retroactively from audit logs would require correlating
each path to a registered source's root path -- doable but brittle.

For v0.1 we adopt a more conservative invariant: every ``migration.move`` or
``migration.copy`` event SHOULD have a corresponding inbound lineage edge for
its ``entity_id`` (the file's curator_id). Same-source moves between
registered locations also benefit from lineage tracking (Constitution
Principle 3 says lineage chains "must survive every transformation," not
just cross-source ones). This may surface false positives for legitimate
same-source operations that intentionally don't track lineage; v0.2 can
refine the cross-source filter once we have actual data on what users
encounter.

The sweep is OBSERVATION ONLY (DM-1 RATIFIED advisory mode). It NEVER
modifies files or repository state -- it queries, classifies, and reports.
Audit events are emitted by ``audit.py`` for the sweep's lifecycle.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from loguru import logger


# Audit actions the sweep is interested in. ``migration.move`` re-points
# the index to the destination path (source trashed); ``migration.copy``
# leaves both src and dst in place. Both should have lineage edges.
_MIGRATION_ACTIONS = ("migration.move", "migration.copy")


@dataclass(frozen=True)
class CitationGap:
    """A single file that was migrated but has no inbound lineage edge.

    Treated as advisory: the sweep records the gap; the user reviews and
    decides whether to address it (e.g., re-run a classifier to detect the
    edge, or accept that this particular move is intentionally untracked).
    """

    curator_id: UUID
    audit_action: str  # 'migration.move' or 'migration.copy'
    audit_occurred_at: datetime
    src_path: str | None
    dst_path: str | None
    audit_id: int

    def as_dict(self) -> dict[str, Any]:
        """Serialize for audit-log emission. Datetime -> ISO string."""
        return {
            "curator_id": str(self.curator_id),
            "audit_action": self.audit_action,
            "audit_occurred_at": self.audit_occurred_at.isoformat(),
            "src_path": self.src_path,
            "dst_path": self.dst_path,
            "audit_id": self.audit_id,
        }


@dataclass
class SweepReport:
    """Result of a citation sweep.

    Fields:
        started_at: when the sweep began (UTC).
        completed_at: when the sweep finished (UTC). None if still running.
        migration_events_examined: total number of migration.move + migration.copy
            audit events the sweep walked.
        files_with_lineage: number of those files that had at least one
            inbound lineage edge (no gap).
        gaps: list of CitationGap entries -- files that lacked any inbound
            lineage edge despite having a migration audit event.
        errors: list of (curator_id, error_message) for files where the
            sweep failed to inspect (e.g., DB error). Always empty in
            normal operation.
    """

    started_at: datetime
    completed_at: datetime | None = None
    migration_events_examined: int = 0
    files_with_lineage: int = 0
    gaps: list[CitationGap] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)

    @property
    def gap_count(self) -> int:
        return len(self.gaps)

    @property
    def duration_seconds(self) -> float | None:
        if self.completed_at is None:
            return None
        return (self.completed_at - self.started_at).total_seconds()

    def summary_dict(self) -> dict[str, Any]:
        """Serialize for audit-log emission of compliance.citation_sweep_completed."""
        return {
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "duration_seconds": self.duration_seconds,
            "migration_events_examined": self.migration_events_examined,
            "files_with_lineage": self.files_with_lineage,
            "gap_count": self.gap_count,
            "error_count": len(self.errors),
        }


class CitationSweep:
    """Walks Curator's audit log + lineage repository to detect citation gaps.

    The sweep is stateless across calls -- each ``run()`` is independent.
    Pass in the Curator runtime (or just the audit_repo + lineage_repo
    references) and the sweep does the rest.

    Args:
        audit_repo: Curator's AuditRepository instance.
        lineage_repo: Curator's LineageRepository instance.
        audit_limit: maximum migration events to examine in one sweep.
            Defaults to 100_000 (effectively all). Lower values make the
            sweep cheaper but may miss older events.

    Example:
        >>> from curator.cli.runtime import build_runtime
        >>> rt = build_runtime()
        >>> sweep = CitationSweep(rt.audit_repo, rt.lineage_repo)
        >>> report = sweep.run()
        >>> print(f"Found {report.gap_count} gaps in {report.migration_events_examined} events")
    """

    def __init__(
        self,
        audit_repo: Any,
        lineage_repo: Any,
        *,
        audit_limit: int = 100_000,
    ) -> None:
        self.audit_repo = audit_repo
        self.lineage_repo = lineage_repo
        self.audit_limit = audit_limit

    def run(self) -> SweepReport:
        """Execute the sweep and return a populated report.

        The sweep does NOT emit audit events itself -- callers (typically the
        CLI) are responsible for emitting compliance.citation_sweep_started
        before run() and compliance.citation_sweep_completed (with the
        report's summary) after. This separation keeps the sweep pure
        (input -> output, no side effects) and makes it easy to test.
        """
        report = SweepReport(started_at=datetime.now(timezone.utc))

        try:
            # Collect all migration.* events for both move and copy actions.
            # AuditRepository.query orders by occurred_at DESC so most-recent
            # events come first. For each event, we check the file's lineage
            # state.
            move_events = self.audit_repo.query(
                action="migration.move",
                limit=self.audit_limit,
            )
            copy_events = self.audit_repo.query(
                action="migration.copy",
                limit=self.audit_limit,
            )
            all_events = list(move_events) + list(copy_events)
            report.migration_events_examined = len(all_events)

            for event in all_events:
                self._examine_event(event, report)

        finally:
            # Even on exception, complete the report so partial results
            # are still readable.
            report.completed_at = datetime.now(timezone.utc)

        logger.info(
            "CitationSweep: examined {n} migration events, "
            "found {g} gaps and {e} errors in {d:.2f}s",
            n=report.migration_events_examined,
            g=report.gap_count,
            e=len(report.errors),
            d=report.duration_seconds or 0.0,
        )

        return report

    def _examine_event(self, event: Any, report: SweepReport) -> None:
        """Check one migration audit event for an associated lineage edge.

        Mutates ``report`` in place: appends to ``gaps`` or increments
        ``files_with_lineage`` depending on outcome. Catches and records
        any exception in ``report.errors`` so one bad event doesn't sink
        the entire sweep.
        """
        if event.entity_id is None or event.entity_type != "file":
            # Non-file migration events (shouldn't exist for migration.* but
            # defend against future variants).
            return

        try:
            curator_id = UUID(event.entity_id)
        except (ValueError, TypeError) as exc:
            report.errors.append((event.entity_id, f"invalid UUID: {exc}"))
            return

        try:
            inbound_edges = self.lineage_repo.get_edges_to(curator_id)
        except Exception as exc:  # noqa: BLE001 - we want to capture ANY storage failure
            report.errors.append((str(curator_id), f"lineage query failed: {exc}"))
            return

        if inbound_edges:
            report.files_with_lineage += 1
            return

        # Gap: this file has a migration event but no inbound lineage edge.
        details = event.details or {}
        gap = CitationGap(
            curator_id=curator_id,
            audit_action=event.action,
            audit_occurred_at=event.occurred_at,
            src_path=details.get("src_path"),
            dst_path=details.get("dst_path"),
            audit_id=event.audit_id,
        )
        report.gaps.append(gap)
