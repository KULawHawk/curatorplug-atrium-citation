# curatorplug-atrium-citation

A Curator plugin verifying Atrium Constitution **Principle 3 (Citation Chain Preservation)**: information that originated in a sourced document maintains a chain back to that source through every transformation.

**Status:** v0.1.0a0 (alpha) — scaffolding only. P1 implementation pending. DMs ratified 2026-05-08.
**Authority:** Subordinate to [Atrium](https://github.com/KULawHawk/Atrium) `CONSTITUTION.md` v0.2.
**Companion plugins:** [`curatorplug-atrium-safety`](https://github.com/KULawHawk/curatorplug-atrium-safety) (Principle 2: Hash-Verify-Before-Move).

---

## What this plugin does (when complete)

The Atrium Constitution Principle 3 says lineage chains must survive every transformation. Curator's `MigrationService` already creates `lineage_edges` rows for cross-source moves and renames, but:

1. There's no enforcement that *third-party* code paths bypassing `MigrationService` create the corresponding lineage edge.
2. There's no observability — the user has no answer to "show me every cross-source write in the last week without a corresponding lineage edge."

This plugin closes those gaps via:

- **Observation-only post-write hook** that records cross-source writes (advisory, never refuses — per DM-1 RATIFIED).
- **Deferred sweep CLI** (`curator citation sweep`) that retrospectively identifies citation gaps (DM-3 RATIFIED).
- **Audit emission** to Curator's existing audit log under `actor='curatorplug.atrium_citation'` (DM-4 RATIFIED).

The plugin is **strictly additive** — installing it never breaks a working Curator installation. Uninstalling reverts to current behavior.

---

## Status: v0.1.0a0 alpha (scaffolding-only)

This release contains the package skeleton, hookimpl method signatures, and DM-ratified design. **No real verification logic yet.** The hookimpl methods log "P1 stub" markers when invoked.

### What works in v0.1.0a0

- The plugin loads via setuptools entry point and registers with Curator's plugin manager.
- `curator_plugin_init` captures the plugin manager reference.
- `curator_source_write_post` accepts hook calls without raising.
- The package is structurally complete: pyproject.toml + namespace package + tests + DESIGN.md + CHANGELOG.

### What's coming in v0.1.0 (P1 cycle)

- Cross-source detection state machine (DM-2 option ii) listening to `migration.*` audit events.
- Deferred sweep implementation that walks `file_repo` + `lineage_repo` to find gaps.
- `curator citation sweep` and `curator citation status` CLI subcommands.
- Audit emission for `compliance.citation_sweep_started`, `compliance.citation_gap`, `compliance.citation_sweep_completed`.
- Real unit tests beyond the scaffolding smoke tests.

---

## Install (development)

This plugin is not yet on PyPI. Development install:

```powershell
# 1. Install Jake's Curator first (the plugin imports from `curator`)
cd C:\Users\jmlee\Desktop\AL\Curator
.\.venv\Scripts\Activate.ps1
pip install -e .

# 2. Install this plugin in the same venv
cd C:\Users\jmlee\Desktop\AL\curatorplug-atrium-citation
pip install -e .

# 3. Verify Curator auto-discovered the plugin
curator --version  # plugin registration happens at startup
```

A successful registration appears in Curator's debug log as a Pluggy `register` event for `curatorplug.atrium_citation`.

---

## Design

The full design rationale, decision-making process, and implementation walkthrough is in `DESIGN.md` (this repo) — also mirrored at `Curator/docs/CURATORPLUG_ATRIUM_CITATION_DESIGN.md` for git-backed durability.

Six DMs were raised in the design doc and ratified by Jake Leese on 2026-05-08:

| DM | Topic | Ratified value |
|---|---|---|
| DM-1 | Enforcement mode | **Advisory** (log + audit, allow write to proceed) |
| DM-2 | Scope of citation requirement | **Cross-source writes only** |
| DM-3 | Verification mechanism | **Deferred sweep** (`curator citation sweep` CLI) |
| DM-4 | Audit channel | **Curator's existing audit log** via `actor='curatorplug.atrium_citation'` |
| DM-5 | Plugin registration | **Setuptools entry point** under `[project.entry-points.curator]` |
| DM-6 | Cross-product scope | **Curator-only for v0.1** (cross-product enforcement waits for SIP v1.0) |

---

## License

MIT.

---

## See also

- [Atrium Constitution](https://github.com/KULawHawk/Atrium) v0.2 — the governance document this plugin enforces.
- [Curator](https://github.com/KULawHawk/Curator) — the host system; this plugin is a third-party extension to Curator's plugin ecosystem.
- [`curatorplug-atrium-safety`](https://github.com/KULawHawk/curatorplug-atrium-safety) — companion plugin enforcing Principle 2 (Hash-Verify-Before-Move).
