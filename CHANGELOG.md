# Changelog

All notable changes to `curatorplug-atrium-citation` are documented here. Format inspired by [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) with semver versioning where reasonable.

## [0.2.0] — 2026-05-09 — Cross-source filter (DM-2 RATIFIED finally honored)

**Headline:** v0.2 implements the cross-source filter that DM-2 RATIFIED 2026-05-08 specified but v0.1 couldn't deliver. Curator v1.6.1 (also 2026-05-09) made `migration.move` and `migration.copy` audit details schema-symmetric across all four emission paths (`cross_source` / `src_source_id` / `dst_source_id` now always present). With reliable cross-source data in audit details, the citation sweep now filters to genuine cross-source events by default — same-source moves preserve lineage trivially via curator_id constancy and aren't citation gaps.

### DMs ratified for v0.2 (2026-05-09)

* **DM-7** — Legacy events (Curator < v1.6.1, no `cross_source` key): treated as cross-source (pessimistic; err toward visibility per Constitution Principle 4).
* **DM-8** — Default filter mode: `cross-source-only`. Honors DM-2 RATIFIED's actual intent.
* **DM-9** — CLI opt-out flag: `--all-events` (boolean). Gets v0.1-style behavior.
* **DM-10** — `CitationSweep(...)` constructor backward compat: new `cross_source_only=True` kwarg with default matching DM-8.
* **DM-11** — New `compliance.citation_sweep_completed` audit-event details: `filter_mode: str` and `events_filtered_same_source: int`.

Full design doc: `DESIGN_V0_2.md` (committed `8513a58`).

### Added

* **`CitationSweep.cross_source_only` kwarg** (default `True`) — controls whether the sweep filters out same-source events (`details["cross_source"] is False`). When `True` and the event has `cross_source: False`, the sweep skips it and increments `report.events_filtered_same_source`.
* **`SweepReport.events_filtered_same_source`** field (int, default 0) — transparency metric: how many same-source events the filter excluded vs. examined.
* **`SweepReport.filter_mode`** field (str, default `"cross-source-only"`) — string label for the mode the sweep ran in. Persisted in audit details so future queries / dashboards can reconstruct sweep behavior.
* **`SweepReport.summary_dict()`** updated to include both new fields.
* **`curator-citation sweep --all-events`** CLI flag — boolean opt-in for v0.1-style "flag every migration event" behavior. Default unflagged = cross-source-only.
* **CLI summary output** updated to print `filtered same-source: N` and `mode: cross-source-only|all-events` alongside the existing event counts and gap totals.
* **12 new unit tests** in `tests/unit/test_sweep.py` (`TestV02DefaultConstructor`, `TestV02CrossSourceFilter`, `TestV02LegacyEvents`, `TestV02AllEventsMode`, `TestV02ReportSchema`):
  * Default kwarg is `True`; explicit kwarg can disable.
  * Filter skips events with `cross_source: False` and counts them in `events_filtered_same_source`.
  * Filter includes events with `cross_source: True`.
  * Filter handles mixed-event streams correctly (only cross-source flagged).
  * Filter applies to both `migration.move` AND `migration.copy` actions.
  * Legacy events without `cross_source` key treated as cross-source (DM-7).
  * Legacy events WITH lineage edges still don't get flagged.
  * `--all-events` mode flags same-source events (v0.1 behavior).
  * `filter_mode` field correctly set to `cross-source-only` or `all-events`.
  * `summary_dict()` includes both new v0.2 fields.
  * `events_filtered_same_source` count reflects filtered events accurately.

### Changed

* **`sweep.py` module docstring** updated to document v0.2 behavior, mark v0.1 design note as superseded, and explain DM-7 and DM-8 with their ratification dates.
* **`CitationSweep.run()`** now sets `report.filter_mode` based on its `cross_source_only` kwarg before returning.
* **`CitationSweep._examine_event()`** gains the cross-source filter check before the lineage-edge query. Filter logic: if `cross_source_only` is True AND `details["cross_source"]` is False, skip with `events_filtered_same_source += 1`. Legacy events (no `cross_source` key) fall through to the lineage check (DM-7 pessimistic default).
* **`tests/unit/test_plugin.py::test_module_imports`** updated to expect `__version__ == "0.2.0"`.
* **`__init__.py`** version bumped 0.1.0 → 0.2.0.
* **`pyproject.toml`** version bumped 0.1.0 → 0.2.0.

### Compatibility

* **Behavior change is intentional and one-directional.** v0.2 reports STRICTLY FEWER gaps than v0.1 on the same data — it can never invent gaps that didn't exist before. Users who relied on v0.1's full noise level can opt back in via `--all-events`.
* **Library API addition only.** `CitationSweep(...)` accepts an additional kwarg with default; no removed args, no renamed args. Existing v0.1 callers continue to work unchanged (and now get the v0.2 default behavior, which matches DM-2 RATIFIED's original intent).
* **47/47 plugin tests pass** (35 from v0.1 + 12 new v0.2 tests). One test (`test_module_imports`) updated for the version bump but otherwise the v0.1 test set is unchanged.

### What's now unblocked

* Constitution Principle 3 verification at scale: users running periodic sweeps on production audit logs no longer get drowned in same-source-move noise. Real citation gaps surface clearly.
* Future cross-product work (Atrium SIP-level): with the `src_source_id` / `dst_source_id` keys also in details (Curator v1.6.1), a future v0.3 can refine the sweep to surface specific cross-product flow patterns (e.g., `local → gdrive:research_archive` flows that warrant Conclave-style provenance metadata).

### Out of scope (deferred to v0.3+)

* New audit hookspec for source-id-aware writes outside `MigrationService` (third-party plugins writing via `curator_source_write` directly).
* Plugin-managed lineage edge auto-creation (v0.1 explicitly ruled this out as "papering over").
* Cross-product propagation checks (Atrium SIP-level concern).
* Soft-enforcement mode (DM-1 RATIFIED advisory; no v0.2 reason to revisit).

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
