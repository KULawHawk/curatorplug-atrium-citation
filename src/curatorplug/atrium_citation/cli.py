"""CLI entry point for ``curator-citation``.

Curator's own CLI does not (as of v1.4.0) expose an extension hook for
plugin-contributed subcommands. Per DM-3 RATIFIED 2026-05-08, this plugin
ships its OWN console script -- ``curator-citation`` -- that imports
Curator's runtime and operates on the same DB. Two subcommands:

* ``curator-citation sweep`` -- run a full citation sweep, print the
  report, and emit audit events for the sweep lifecycle.
* ``curator-citation status`` -- print recent compliance.citation_*
  audit events without running a sweep, so the user can review past
  sweep results.

Both subcommands respect Curator's standard config-resolution behavior
(reads ``curator.toml`` from the standard search order, honors
``--db`` override).

Future work (v0.2+): if Curator exposes a plugin-CLI hook
(``curator_register_subcommand`` or similar), this CLI can register as
``curator citation sweep`` instead of ``curator-citation sweep``. The
current console-script approach is a pragmatic v0.1 trade-off.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import typer
from loguru import logger

from curatorplug.atrium_citation import __version__
from curatorplug.atrium_citation.audit import (
    emit_gap,
    emit_sweep_completed,
    emit_sweep_started,
)
from curatorplug.atrium_citation.sweep import CitationSweep, SweepReport


app = typer.Typer(
    name="curator-citation",
    help=(
        "Citation-chain sweep CLI for Curator. Detects files that were "
        "moved/copied via migration but lack inbound lineage edges. "
        "Implements Atrium Constitution Principle 3 (Citation Chain "
        "Preservation) as a deferred-sweep verification layer."
    ),
    no_args_is_help=True,
)


def _build_runtime(db_path: Path | None) -> Any:
    """Build a Curator runtime, honoring --db override.

    Imported lazily so importing this module doesn't pull in all of Curator
    (matters for ``curator-citation --help`` which shouldn't need Curator's
    full bootstrap to print help text).
    """
    from curator.cli.runtime import build_runtime

    return build_runtime(db_path_override=db_path)


@app.command()
def sweep(
    db: Path | None = typer.Option(
        None,
        "--db",
        help="Override DB path. Defaults to standard config search order.",
    ),
    limit: int = typer.Option(
        100_000,
        "--limit",
        help="Max migration audit events to examine. Default 100,000.",
    ),
    quiet: bool = typer.Option(
        False,
        "--quiet",
        "-q",
        help="Suppress per-gap output; print only summary line.",
    ),
    no_audit: bool = typer.Option(
        False,
        "--no-audit",
        help=(
            "Skip emitting audit events (sweep_started, citation_gap, "
            "sweep_completed). Useful for read-only inspection of an "
            "archived DB. Default: emit all three actions per DM-4."
        ),
    ),
    all_events: bool = typer.Option(
        False,
        "--all-events",
        help=(
            "Flag all migration events including same-source. Opts out "
            "of v0.2's default cross-source-only filter (matches v0.1 "
            "behavior). Per DM-8 RATIFIED 2026-05-09, the sweep filters "
            "to cross-source events by default since same-source moves "
            "preserve lineage trivially via curator_id constancy."
        ),
    ),
) -> None:
    """Run a citation-chain sweep and print the report."""
    rt = _build_runtime(db)
    audit_repo = rt.audit_repo
    lineage_repo = rt.lineage_repo

    sweeper = CitationSweep(
        audit_repo, lineage_repo,
        audit_limit=limit,
        cross_source_only=not all_events,  # v0.2 DM-8 + DM-9
    )

    if not no_audit:
        emit_sweep_started(audit_repo, audit_limit=limit)

    report: SweepReport = sweeper.run()

    # Emit per-gap audit events even before printing, so an interrupted
    # CLI still leaves an audit trail of what was found.
    if not no_audit:
        for gap in report.gaps:
            emit_gap(audit_repo, gap)
        emit_sweep_completed(audit_repo, report)

    # Print the report.
    typer.echo(
        f"\nCitation sweep completed in {report.duration_seconds:.2f}s "
        f"(events examined: {report.migration_events_examined}, "
        f"with lineage: {report.files_with_lineage}, "
        f"filtered same-source: {report.events_filtered_same_source}, "
        f"gaps: {report.gap_count}, errors: {len(report.errors)}, "
        f"mode: {report.filter_mode})"
    )

    if report.gaps and not quiet:
        typer.echo(f"\nCitation gaps ({report.gap_count}):")
        for i, gap in enumerate(report.gaps, start=1):
            typer.echo(
                f"  [{i}] {gap.audit_action} "
                f"curator_id={gap.curator_id} "
                f"src_path={gap.src_path} "
                f"dst_path={gap.dst_path}"
            )

    if report.errors:
        typer.echo(f"\nErrors ({len(report.errors)}):", err=True)
        for entity_id, msg in report.errors:
            typer.echo(f"  entity_id={entity_id}: {msg}", err=True)

    # Exit code: 0 if no gaps and no errors, 1 if gaps found, 2 if errors.
    # Advisory mode (DM-1) means non-zero exit is INFORMATIONAL only -- it
    # signals "there are findings to review," not "the sweep failed."
    if report.errors:
        raise typer.Exit(code=2)
    if report.gaps:
        raise typer.Exit(code=1)


@app.command()
def status(
    db: Path | None = typer.Option(
        None,
        "--db",
        help="Override DB path. Defaults to standard config search order.",
    ),
    limit: int = typer.Option(
        20,
        "--limit",
        help="Max compliance.citation_* audit entries to show. Default 20.",
    ),
) -> None:
    """Show recent citation-sweep audit events without running a new sweep.

    Lists the most recent compliance.citation_sweep_started,
    compliance.citation_gap, and compliance.citation_sweep_completed events
    in the audit log. Useful for reviewing past sweep results or confirming
    that audit emissions are reaching the log.
    """
    rt = _build_runtime(db)
    audit_repo = rt.audit_repo

    # Query each action separately so we can interleave them by timestamp.
    sweep_started = audit_repo.query(
        actor="curatorplug.atrium_citation",
        action="compliance.citation_sweep_started",
        limit=limit,
    )
    gaps = audit_repo.query(
        actor="curatorplug.atrium_citation",
        action="compliance.citation_gap",
        limit=limit,
    )
    sweep_completed = audit_repo.query(
        actor="curatorplug.atrium_citation",
        action="compliance.citation_sweep_completed",
        limit=limit,
    )

    all_events = list(sweep_started) + list(gaps) + list(sweep_completed)
    all_events.sort(key=lambda e: e.occurred_at, reverse=True)
    all_events = all_events[:limit]

    if not all_events:
        typer.echo(
            "No citation-sweep audit events found. Run "
            "'curator-citation sweep' to perform a sweep."
        )
        return

    typer.echo(f"Recent citation-sweep audit events (most recent first):\n")
    for event in all_events:
        typer.echo(
            f"  {event.occurred_at.isoformat()} | {event.action:40s} | "
            f"id={event.audit_id} entity={event.entity_id or '-'}"
        )


@app.command()
def version() -> None:
    """Print the plugin version and exit."""
    typer.echo(f"curatorplug-atrium-citation {__version__}")


def main() -> None:  # pragma: no cover - thin wrapper
    """Console-script entry point declared in pyproject.toml."""
    app()


if __name__ == "__main__":  # pragma: no cover
    main()
