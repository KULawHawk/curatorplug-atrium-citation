"""The Pluggy hookimpl class for atrium-citation.

This is the integration boundary between the plugin and Curator's plugin
runtime. Curator discovers this class via the setuptools entry point:

    [project.entry-points.curator]
    atrium_citation = "curatorplug.atrium_citation.plugin:plugin"

Per the v0.2 RATIFIED design (Jake Leese 2026-05-08):

* DM-1 (Advisory): the plugin NEVER raises to refuse a write. The post-write
  hook records observations; gap detection happens in the deferred sweep.
* DM-2 (Cross-source only): the plugin maintains a state machine listening
  to ``migration.*`` audit events to identify which writes are cross-source.
  Same-source writes (initial scans) are exempt from citation requirement.
* DM-3 (Deferred sweep): real-time verification is v0.2+ work. v0.1 ships a
  ``curator citation sweep`` CLI subcommand that runs retrospective queries.

THIS FILE IS THE v0.1 SCAFFOLDING -- the hookimpl methods are present but the
real verification logic (state machine, sweep query, audit emission) is the
P1 implementation cycle. The current methods log "P1 stub" markers so a
mistakenly-deployed v0.1 alpha is observably not-yet-functional.

Per the bottom-of-file convention (mirroring atrium-safety/plugin.py), the
module-level instance ``plugin = AtriumCitationPlugin()`` is what the entry
point binds to. Pointing the entry point at the class itself causes pluggy
to treat hookimpl methods as unbound, which fails with "missing positional
argument" errors at first hook invocation.
"""

from __future__ import annotations

from typing import Any

from loguru import logger

# Import @hookimpl from Curator's plugin namespace -- the decorator that
# marks methods as Pluggy hook implementations bound to the "curator"
# project namespace (created in curator.plugins.hookspecs via
# pluggy.HookspecMarker("curator")).
try:
    from curator.plugins import hookimpl
except ImportError:
    # Curator is not installed. The plugin will be unusable, but importing
    # the module shouldn't raise -- this lets ``pip install -e .`` succeed
    # for local development before Curator is installed alongside.
    import pluggy
    hookimpl = pluggy.HookimplMarker("curator")  # type: ignore[assignment]


# Audit-event constants (per DM-4 RATIFIED)
_ACTOR = "curatorplug.atrium_citation"
_ACTION_SWEEP_STARTED = "compliance.citation_sweep_started"
_ACTION_GAP = "compliance.citation_gap"
_ACTION_SWEEP_COMPLETED = "compliance.citation_sweep_completed"


class AtriumCitationPlugin:
    """Curator plugin verifying Atrium Constitution Principle 3.

    Auto-instantiated by Curator's plugin manager at runtime via the
    setuptools entry point. Users normally never instantiate this directly.

    v0.1 (alpha) state: scaffolding only. The hookimpl methods log "P1 stub"
    markers and do not yet perform real verification. P1 implementation
    cycle adds:

    * Cross-source detection state machine (DM-2 option ii) listening to
      ``migration.*`` audit events.
    * Per-write observation recording (in-memory, persisted on shutdown).
    * Deferred sweep CLI subcommand (``curator citation sweep``) that walks
      file_repo + lineage_repo to find cross-source writes without
      corresponding lineage edges.
    * Audit emission for sweep_started / citation_gap / sweep_completed
      events per DM-4 RATIFIED.
    """

    def __init__(self) -> None:
        """Initialize the plugin.

        v0.1 holds no real state. v0.2+ will store:

        * ``self.pm`` (pluggy.PluginManager) from ``curator_plugin_init``,
          used for calling ``curator_audit_event`` and any future Curator
          hooks the plugin needs.
        * ``self._cross_source_writes`` (dict[file_id, dict]) maintained by
          the state machine listening to ``migration.*`` audit events.
        """
        self.pm: Any = None  # populated by curator_plugin_init when available
        logger.debug(
            "curatorplug.atrium_citation v0.1.0a0: plugin instantiated "
            "(scaffolding-only; P1 implementation pending DM ratification "
            "+ Curator core review)"
        )

    @hookimpl
    def curator_plugin_init(self, pm: Any) -> None:
        """Capture the pluggy reference for calling other Curator hooks.

        v1.1.2+ Curator passes its plugin manager to every plugin via this
        hook. We store it for later use in audit emission via
        ``curator_audit_event`` (v1.1.3+) and for any future cross-plugin
        coordination.

        Falls back gracefully if pm is None (older Curator) -- the plugin
        will simply skip audit emission rather than crash.
        """
        self.pm = pm
        logger.debug(
            "curatorplug.atrium_citation: received plugin manager via "
            "curator_plugin_init; audit emission enabled"
        )

    @hookimpl
    def curator_source_write_post(
        self,
        source_id: str,
        file_id: str,
        src_xxhash: str | None,
        written_bytes_len: int,
    ) -> None:
        """Record a write observation for the deferred-sweep state machine.

        Per DM-1 (RATIFIED): this hook NEVER raises. Citation gaps surface
        via the sweep, not via runtime refusal. The bytes have already been
        written (and hash-verified by Curator + atrium-safety if installed)
        by the time this hook fires; we're observation-only here.

        Per DM-2 (RATIFIED): we don't yet know whether this write is
        cross-source. The cross-source determination happens in the state
        machine listening to ``migration.*`` audit events. v0.1 scaffolding
        records every write; P1 will filter to cross-source only.
        """
        # P1 STUB: real implementation records the observation in the
        # in-memory state machine and cross-references with audit events.
        logger.trace(
            "curatorplug.atrium_citation: observed write "
            "(source_id={s}, file_id={f}, size={sz}) -- P1 stub, not yet recorded",
            s=source_id, f=file_id, sz=written_bytes_len,
        )


# Module-level instance bound by the setuptools entry point. See the
# explanatory note in __init__.py and the matching pattern in
# curatorplug-atrium-safety/src/curatorplug/atrium_safety/plugin.py for
# why this is an instance, not the class.
plugin = AtriumCitationPlugin()
