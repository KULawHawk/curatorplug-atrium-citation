"""Deferred citation-chain sweep for atrium-citation.

The sweep is the v0.1 mechanism for detecting citation-chain gaps per DM-3
RATIFIED 2026-05-08. It walks Curator's audit log + lineage repository at
sweep time (not at write time) and reports files that were moved or copied
through a migration but lack a corresponding inbound lineage edge.

DESIGN NOTE on scope vs. DM-2 (UPDATED for v0.2):
DM-2 RATIFIED says "cross-source writes only" should require lineage edges.
v0.1 was unable to honor this directly: only the cross-source phase 2
emission path produced ``cross_source: True`` in audit details; the other
three migration emission paths (phase 1 same-source, phase 1 cross-source,
phase 2 same-source) emitted nothing. Filtering on a partially-populated
field would have produced false negatives. v0.1 took the conservative path
of flagging every migration event, accepting the noise as a workaround.

Curator v1.6.1 (2026-05-09) closed that gap: every migration.move and
migration.copy audit event now carries ``cross_source``, ``src_source_id``,
and ``dst_source_id`` keys uniformly. v0.2 of this plugin uses that flag
to honor DM-2 RATIFIED's actual intent.

FILTER MODES (v0.2, DM-8 RATIFIED 2026-05-09):
* ``cross_source_only=True`` (default): skip events where details say
  ``cross_source: False``. Same-source moves preserve lineage trivially
  via curator_id constancy and don't represent provenance gaps.
* ``cross_source_only=False`` (opt-in via CLI ``--all-events``): flag
  every migration event regardless of cross_source flag. Matches v0.1
  behavior.

LEGACY EVENTS (v0.2, DM-7 RATIFIED 2026-05-09):
Audit events from Curator < v1.6.1 lack the cross_source key entirely.
When ``cross_source_only=True``, these legacy events are treated as
cross-source and flagged (pessimistic / err toward visibility), since
false negatives silently hide citation gaps which violates Constitution
Principle 4 (No Silent Failures).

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
        events_filtered_same_source: number of same-source events the
            cross_source_only filter excluded from analysis (v0.2; DM-11).
            Always 0 when sweep ran with cross_source_only=False.
        gaps: list of CitationGap entries -- files that lacked any inbound
            lineage edge despite having a migration audit event.
        errors: list of (curator_id, error_message) for files where the
            sweep failed to inspect (e.g., DB error). Always empty in
            normal operation.
        filter_mode: which mode the sweep ran in: 'cross-source-only' or
            'all-events' (v0.2; DM-11). Set by CitationSweep.run() based
            on its constructor kwarg.
    """

    started_at: datetime
    completed_at: datetime | None = None
    migration_events_examined: int = 0
    files_with_lineage: int = 0
    events_filtered_same_source: int = 0  # v0.2 DM-11
    gaps: list[CitationGap] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)
    filter_mode: str = "cross-source-only"  # v0.2 DM-11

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
            "events_filtered_same_source": self.events_filtered_same_source,  # v0.2
            "gap_count": self.gap_count,
            "error_count": len(self.errors),
            "filter_mode": self.filter_mode,  # v0.2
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
        cross_source_only: if True (v0.2 default per DM-8), skip events
            whose audit details say ``cross_source: False`` (same-source
            migrations preserve lineage trivially via curator_id
            constancy). Legacy events from Curator < v1.6.1 lack the
            cross_source key and are treated as cross-source per DM-7
            (pessimistic; err toward visibility). Set to False for v0.1-
            compatible behavior of flagging every migration event.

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
        cross_source_only: bool = True,
    ) -> None:
        self.audit_repo = audit_repo
        self.lineage_repo = lineage_repo
        self.audit_limit = audit_limit
        self.cross_source_only = cross_source_only

    def run(self) -> SweepReport:
        """Execute the sweep and return a populated report.

        The sweep does NOT emit audit events itself -- callers (typically the
        CLI) are responsible for emitting compliance.citation_sweep_started
        before run() and compliance.citation_sweep_completed (with the
        report's summary) after. This separation keeps the sweep pure
        (input -> output, no side effects) and makes it easy to test.
        """
        report = SweepReport(
            started_at=datetime.now(timezone.utc),
            filter_mode=(
                "cross-source-only" if self.cross_source_only else "all-events"
            ),
        )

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

        # v0.2: cross-source-only filter (DM-7 + DM-8 RATIFIED 2026-05-09)
        details = event.details or {}
        if self.cross_source_only:
            if "cross_source" in details:
                if details["cross_source"] is False:
                    # Genuine same-source event from Curator >= v1.6.1.
                    # Lineage is preserved trivially via curator_id
                    # constancy -- not a citation gap.
                    report.events_filtered_same_source += 1
                    return
                # else: cross_source is True -- proceed to lineage check
            # else: legacy event (Curator < v1.6.1, no cross_source key).
            # DM-7 RATIFIED: treat as cross-source (pessimistic; err toward
            # visibility). Continue to lineage check.

        try:
            inbound_edges = self.lineage_repo.get_edges_to(curator_id)
        except Exception as exc:  # noqa: BLE001 - we want to capture ANY storage failure
            report.errors.append((str(curator_id), f"lineage query failed: {exc}"))
            return

        if inbound_edges:
            report.files_with_lineage += 1
            return

        # Gap: this file has a migration event but no inbound lineage edge.
        gap = CitationGap(
            curator_id=curator_id,
            audit_action=event.action,
            audit_occurred_at=event.occurred_at,
            src_path=details.get("src_path"),
            dst_path=details.get("dst_path"),
            audit_id=event.audit_id,
        )
        report.gaps.append(gap)
