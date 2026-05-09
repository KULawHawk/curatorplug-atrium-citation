"""Custom exceptions raised by curatorplug-atrium-citation.

Currently empty by design. Per DM-1 (advisory enforcement, RATIFIED 2026-05-08),
the plugin does NOT raise to refuse writes -- citation gaps are logged and
audited but never block the write itself. This module exists as a placeholder
for v0.2+ if the design evolves toward a soft-enforcement mode (DM-1 option b),
in which case ``CitationError`` would be defined here.

For now, the only error pattern the plugin uses is structured logging + audit
log entries with ``action='compliance.citation_gap'``.
"""

from __future__ import annotations

__all__: list[str] = []  # no exceptions exported in v0.1
