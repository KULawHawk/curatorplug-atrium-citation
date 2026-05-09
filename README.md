# curatorplug-atrium-citation

A Curator plugin verifying Atrium Constitution **Principle 3 (Citation Chain Preservation)**: information that originated in a sourced document maintains a chain back to that source through every transformation.

**Status:** v0.1.0 (Beta) — first functional release. Sweep + CLI + audit emission shipped 2026-05-08. 34/34 unit tests passing.
**Authority:** Subordinate to [Atrium](https://github.com/KULawHawk/Atrium) `CONSTITUTION.md` v0.3.
**Companion plugins:** [`curatorplug-atrium-safety`](https://github.com/KULawHawk/curatorplug-atrium-safety) (Principle 2: Hash-Verify-Before-Move).

## Status: v0.1.0 (Beta)

First functional release. The deferred-sweep model is implemented end-to-end:

- Sweep walks Curator's audit log + lineage repo to find files with migration events but no inbound lineage edges.
- `curator-citation` CLI provides `sweep`, `status`, and `version` subcommands.
- All emissions go to Curator's audit log under `actor='curatorplug.atrium_citation'` per DM-4 RATIFIED.
- 34/34 unit tests pass: 13 sweep tests + 8 audit-emission tests + 7 CLI tests + 6 smoke tests.

### Quick start

```powershell
curator-citation sweep            # run a sweep, print findings
curator-citation sweep --quiet    # summary only, suppress per-gap detail
curator-citation sweep --no-audit # don't emit audit events (read-only mode)
curator-citation status           # show recent sweep audit events without rerunning
curator-citation --help           # full command listing
```

Exit codes: `0` (no findings), `1` (gaps found), `2` (errors during sweep).

### What's still pending (v0.2+)

- Cross-source detection refinement. The current sweep treats every migration event as needing lineage; same-source moves may produce false positives. Once Curator's audit log carries an explicit `cross_source` flag in `migration.move`/`migration.copy` details, the sweep can filter to true cross-source events only (closer to DM-2's stated scope).
- Real-time enforcement option (toggle, default off). v0.1's `curator_source_write_post` hook is scaffolding only; v0.2 may add observation recording for live citation-state tracking.
- Cross-product enforcement. Per DM-6 RATIFIED, this waits for SIP v1.0.
- Curator subcommand integration. When Curator's CLI gains a plugin-extension API, this CLI can register as `curator citation sweep` rather than the standalone `curator-citation sweep`.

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
