# Changelog

All notable changes to `curatorplug-atrium-citation` are documented here. Format inspired by [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) with semver versioning where reasonable.

## [0.1.0] — 2026-05-08 — Initial release (P1 implementation)

**Headline:** First functional release. The deferred citation-chain sweep is implemented, the `curator-citation` CLI is shipped, audit events are emitted to Curator's audit log per DM-4 RATIFIED, and 34/34 unit tests pass. v0.1 ships with all six DMs ratified by Jake Leese 2026-05-08.

### Added

- **`sweep.py`** — `CitationSweep` class with `run() -> SweepReport`. Walks Curator's audit log for `migration.move` + `migration.copy` events; for each, queries `lineage_repo.get_edges_to(curator_id)`; if no inbound edges exist, records a `CitationGap`. Conservative invariant: every migration event SHOULD have a corresponding inbound lineage edge (slightly broader than DM-2's "cross-source only" because the audit log doesn't directly tag cross-source-ness; v0.2 may refine).
- **`audit.py`** — emission helpers (`emit_sweep_started`, `emit_gap`, `emit_sweep_completed`, plus `emit_full_sweep` convenience). All emissions go to Curator's audit log under `actor='curatorplug.atrium_citation'` per DM-4 RATIFIED. All emissions are best-effort: exceptions are logged but never raised, so per-DM-1 advisory mode the plugin never refuses to proceed.
- **`cli.py`** — Typer-based CLI exposed via `[project.scripts]` as `curator-citation`. Three subcommands:
  - `curator-citation sweep` — run a sweep, print the report, emit audit events. Flags: `--db`, `--limit`, `--quiet`, `--no-audit`. Exit code 0 (no findings), 1 (gaps found), 2 (errors during sweep).
  - `curator-citation status` — show recent `compliance.citation_*` audit events without running a sweep. Flag: `--db`, `--limit`.
  - `curator-citation version` — print plugin version.
  Per DM-3 RATIFIED, the CLI ships as a separate `console_scripts` entry rather than a `curator citation` subcommand because Curator's CLI doesn't yet have a plugin-extension hook. Future work: register as a Curator subcommand once Curator gains that API.
- **`pyproject.toml`** — added `[project.scripts]` declaring `curator-citation = curatorplug.atrium_citation.cli:main`. Added `typer>=0.9` dependency (already a transitive dep via Curator). Bumped `Development Status` classifier from Alpha (3) to Beta (4) to reflect functional release.
- **Tests** — 28 new unit tests across three new modules:
  - `tests/unit/test_sweep.py` — 13 tests covering empty/trivial cases, gap detection (move + copy + mixed), error handling (invalid UUIDs, lineage-repo exceptions, None entity_id, non-file entity_type), report serialization, and audit-limit pass-through.
  - `tests/unit/test_audit_emission.py` — 8 tests covering each emission helper's actor/action/details and exception-swallowing behavior, plus the `emit_full_sweep` convenience for both with-gaps and zero-gap cases.
  - `tests/unit/test_cli.py` — 7 tests using Typer's `CliRunner` and patched `_build_runtime` to exercise CLI argument parsing, output formatting, exit codes, and audit emission across the `sweep` + `status` + `version` subcommands.
- **CLI integration verified manually:** `curator-citation version` prints "curatorplug-atrium-citation 0.1.0"; `--help` displays subcommand listing; `sweep --help` displays full option set.

### Changed

- **Version bumped** from `0.1.0a0` (alpha scaffolding) to `0.1.0` (first functional release).
- **`__init__.py`** updated to reflect new version. Smoke test in `tests/unit/test_plugin.py::test_module_imports` updated accordingly.
- **`plugin.py`** unchanged from v0.1.0a0 — the post-write hook still logs "P1 stub" markers because the deferred-sweep model (DM-3 RATIFIED) does not require real-time observation. The hook scaffolding is preserved for v0.2+ when (if) the design adds real-time enforcement.
- **`exceptions.py`** unchanged — still empty per DM-1 advisory mode.

### Constitutional context for v0.1.0

This release lands two days into the Atrium Constitution's life:

- v0.1 of CONSTITUTION.md was drafted 2026-05-08 with six Aims + five Non-Negotiable Principles.
- v0.2 added four Aims (Comprehensiveness, Validity, Reliability, Fidelity) at positions 7–10 the same day.
- v0.3 reordered those four Aims to positions 2–5 the same day, so measurement-quality aims outrank operational-quality aims when they conflict.

This plugin enforces **Principle 3 (Citation Chain Preservation)** as its primary mandate, but post-Constitution-v0.3 it additionally serves **Aim 5 (Fidelity)**: information moving through the constellation is preserved without loss or distortion. Citation chain is the cross-cutting fidelity invariant for derived information.

### Known limitations

- **No real-time enforcement.** The plugin's `curator_source_write_post` hook is scaffolding only; gaps are detected only at sweep time per DM-3 RATIFIED. Same-source moves and cross-source moves are treated identically by the sweep (every migration event needs a lineage edge); v0.2 may add a `--cross-source-only` flag once the audit log carries the cross-source flag.
- **No automatic gap repair.** The plugin reports gaps; it never attempts to populate missing lineage edges. Repair would require re-deriving provenance from filesystem state, which is fundamentally lossy.
- **Curator-only.** Per DM-6 RATIFIED, cross-product enforcement (e.g., verifying a Curator-derived file imported into APEX retains its lineage) waits for SIP v1.0.
- **CLI is a separate console script.** `curator-citation sweep` rather than `curator citation sweep`. When Curator gains a plugin-CLI extension API, this can be rewritten.

### Test totals after v0.1.0

- Plugin suite: 34/34 passing (was 6/6 in v0.1.0a0).
- Curator regression slice: 471/471 passing (unchanged; v1.4.0 baseline 444 + P1/P2/P3 work 27 = 471).
- Companion plugin atrium-safety: 75/75 passing (unchanged).

### Compatibility

- Curator: tested informally against Curator v1.4.0 (the version that introduced the v1.4.0 cross-source overwrite/rename surface). The plugin needs Curator v1.1.2+ for `curator_plugin_init` and v1.1.3+ for `curator_audit_event`. The CLI uses Curator's `build_runtime()` from `curator.cli.runtime`.
- Python: 3.11+ (matching Curator + atrium-safety).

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
