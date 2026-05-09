"""curatorplug-atrium-citation: Constitutional compliance plugin for Curator.

Implements Atrium Constitution Principle 3 (Citation Chain Preservation) as a
verification layer over Curator's plugin ecosystem. Companion to
curatorplug-atrium-safety (Principle 2: Hash-Verify-Before-Move).

Per the v0.2 RATIFIED design (DMs ratified by Jake Leese 2026-05-08):

* DM-1: Advisory enforcement (log + audit, allow write to proceed).
* DM-2: Cross-source writes only require lineage; same-source writes (initial
  scans) are exempt. Plugin maintains a small state machine listening to
  ``migration.*`` audit events to identify which writes are cross-source.
* DM-3: Deferred sweep model. Real-time verification is v0.2+ work; v0.1 ships
  ``curator citation sweep`` CLI subcommand for retrospective gap detection.
* DM-4: Curator's existing audit log via ``actor='curatorplug.atrium_citation'``.
* DM-5: Setuptools entry point under ``[project.entry-points.curator]``.
* DM-6: Curator-only for v0.1; cross-product enforcement waits for SIP v1.0.

The plugin also serves Constitution Aim 10 (Fidelity) added in CONSTITUTION.md
v0.2: information moving through the constellation is preserved without loss
or distortion. Citation chain is the cross-cutting fidelity invariant for
derived information.
"""

from __future__ import annotations

__version__ = "0.1.0a0"

__all__ = ["__version__"]
