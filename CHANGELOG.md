# Changelog

All notable changes to `curatorplug-atrium-citation` are documented here. Format inspired by [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) with semver versioning where reasonable.

## [0.1.0a0] — 2026-05-08 — Initial scaffolding (alpha)

**Headline:** Repo bootstrap. DMs ratified by Jake Leese 2026-05-08; v0.1 scaffolding ships pyproject.toml + entry-point declaration + namespace-package layout + hookimpl scaffolding + minimal tests + DESIGN.md v0.2 RATIFIED. **No real verification logic yet** — that's the P1 implementation cycle.

### Added

- **Repo skeleton** matching `curatorplug-atrium-safety/` layout:
  - `pyproject.toml` declaring the `[project.entry-points.curator]` mapping `atrium_citation = "curatorplug.atrium_citation.plugin:plugin"` (per DM-5 RATIFIED).
  - `src/curatorplug/atrium_citation/` namespace package (so `curatorplug.*` namespace can be shared with sibling plugins).
  - `src/curatorplug/atrium_citation/__init__.py` exposing `__version__`.
  - `src/curatorplug/atrium_citation/plugin.py` with `AtriumCitationPlugin` class + module-level `plugin = AtriumCitationPlugin()` instance bound by the entry point. Hookimpl methods present but log "P1 stub" markers.
  - `src/curatorplug/atrium_citation/exceptions.py` (empty per DM-1 RATIFIED advisory mode; placeholder for v0.2+ if soft-enforcement is later adopted).
  - `src/curatorplug/atrium_citation/py.typed` marker for PEP 561 type-info distribution.
  - `tests/conftest.py` with `fresh_plugin` fixture.
  - `tests/unit/test_plugin.py` with 6 smoke tests covering: module import, plugin instantiation, `curator_plugin_init` pm capture, `curator_source_write_post` advisory contract (does not raise), v0.1 exception-export emptiness.
- **`DESIGN.md`** v0.2 — DMs RATIFIED. Six DMs (DM-1 through DM-6) all ratified by Jake Leese 2026-05-08 via chat reply "1c". Implementation cleared.
- **`README.md`** with status, install instructions, DM ratification table, and links to companion projects.
- **`.gitignore`** matching `curatorplug-atrium-safety` (Python build artifacts, virtual envs, test caches, IDE files).

### Constitutional context

- The plugin enforces Atrium Constitution **Principle 3 (Citation Chain Preservation)** as a verification layer over Curator's plugin ecosystem.
- After Atrium Constitution v0.2 ratification (also 2026-05-08), the plugin additionally serves **Aim 10 (Fidelity)** added in v0.2: information moving through the constellation is preserved without loss or distortion. Citation chain is the cross-cutting fidelity invariant for derived information.
- Companion plugin `curatorplug-atrium-safety` v0.3.0 enforces Principle 2 (Hash-Verify-Before-Move). The two plugins are independent (Aim 3 Self-sufficiency); install any subset.

### Out of scope for v0.1.0a0

Captured here so future revisions know what was deliberately deferred:

- Real verification logic. The hookimpl methods are scaffolding; P1 cycle implements:
  - Cross-source detection state machine (DM-2 option ii) listening to `migration.*` audit events.
  - Deferred sweep walking `file_repo` + `lineage_repo` for gap detection.
  - `curator citation sweep` + `curator citation status` CLI subcommands.
  - Audit emission via `curator_audit_event` (Curator v1.1.3+) under `actor='curatorplug.atrium_citation'`.
- Real-time enforcement. DM-3 RATIFIED deferred sweep; real-time mode is v0.2+.
- Cross-product enforcement. DM-6 RATIFIED Curator-only; SIP v1.0 enables cross-product.
- Automatic gap repair. The plugin reports gaps; it never attempts to populate missing lineage edges (would require re-deriving provenance from filesystem state, which is fundamentally lossy).

### Compatibility

- Curator: tested informally against Curator v1.4.0 (the version that introduced `curator_source_rename` and the v1.4.0 cross-source overwrite/rename surface). The plugin needs Curator v1.1.2+ for `curator_plugin_init` and v1.1.3+ for `curator_audit_event`. v0.1 ships the scaffolding for both; older Curator versions cause graceful degradation rather than crashes.
- Python: 3.11+ (matching Curator + atrium-safety).
