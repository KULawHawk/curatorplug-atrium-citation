# `curatorplug-atrium-citation` v0.2 — Design Addendum

**Status:** Awaiting DM ratification.
**Date:** 2026-05-09
**Authority:** Subordinate to `DESIGN.md` (v0.1 RATIFIED 2026-05-08). This document covers ONLY the v0.1 → v0.2 delta. Read v0.1 DESIGN.md first for context.

**Companion documents:**
- `DESIGN.md` — v0.1 RATIFIED design. DM-1 through DM-6 still apply unchanged.
- `Curator/CHANGELOG.md` — v1.6.1 entry: "schema-symmetric migration audit details" — this is the upstream change that unblocks v0.2.
- `Curator/src/curator/services/migration.py` — `_audit_move` / `_audit_copy` / phase 2 inline emissions (the four sites that now emit `cross_source` / `src_source_id` / `dst_source_id` uniformly).

---

## 1. Why v0.2 exists (what changed upstream)

The v0.1 sweep flagged EVERY `migration.move` / `migration.copy` event without a corresponding inbound lineage edge — even same-source moves, where lineage is preserved trivially via `curator_id` constancy and an explicit edge would be pure noise. The `sweep.py` module's docstring acknowledged this:

> DM-2 RATIFIED says "cross-source writes only" should require lineage edges. However, the migration.move and migration.copy audit details that Curator's MigrationService emits do NOT include a cross_source flag... For v0.1 we adopt a more conservative invariant... v0.2 can refine the cross-source filter once we have actual data on what users encounter.

**Curator v1.6.1 (2026-05-09) closed this gap.** Every migration audit event now carries `cross_source: bool`, `src_source_id: str`, and `dst_source_id: str` in details, regardless of which of the four emission code paths produced it (phase 1 same-source, phase 1 cross-source, phase 2 same-source, phase 2 cross-source).

v0.2 of this plugin uses that flag to honor DM-2 RATIFIED's actual intent: **flag only genuine cross-source events.**

---

## 2. Scope of v0.2 changes

### 2.1 In scope

- `CitationSweep` constructor gains a `cross_source_only: bool = True` kwarg; sweep filters events accordingly.
- `_examine_event` reads `event.details["cross_source"]` and skips same-source events when filtering is on.
- Legacy events (pre-v1.6.1, no `cross_source` field) handled per DM-7 below.
- `curator-citation sweep` CLI gains an `--all-events` flag to opt back into v0.1-style "flag everything" behavior.
- `SweepReport` gains `events_filtered_same_source: int` field for transparency.
- New audit-event detail key on `compliance.citation_sweep_completed`: `filter_mode: str` (`"cross-source-only"` or `"all-events"`).

### 2.2 Out of scope (deferred to v0.3+)

- New audit hookspec for source-id-aware writes outside `MigrationService` (third-party plugin writes via `curator_source_write` directly). Separate work; possibly never needed if `MigrationService` is the only path.
- Plugin-managed lineage edge auto-creation (the v0.1 DESIGN explicitly rules this out as "papering over").
- Cross-product propagation checks (Atrium SIP-level concern).
- Soft-enforcement mode (DM-1 ratified advisory; no v0.2 reason to revisit).

---

## 3. DMs awaiting ratification

### DM-7 — How to handle legacy audit events (pre-v1.6.1, no `cross_source` field)

**Question.** When the sweep encounters a `migration.move` or `migration.copy` audit event whose `details` dict lacks the `cross_source` key (because the event was emitted by Curator < v1.6.1), what should the cross-source-only filter do with it?

**Options:**

- **(a) Treat as same-source** — skip in cross-source-only mode. Optimistic: assume legacy events were mostly same-source.
- **(b) Treat as cross-source** — flag in cross-source-only mode. Pessimistic: assume legacy events COULD be cross-source and need review.
- **(c) Treat as unknown, log warning, surface as `errors`** — neither flag nor skip; record an entry in `SweepReport.errors` with message "legacy audit event, cannot determine cross_source-ness." Transparent: tells the user exactly how many events fell back.

**Recommendation: (b) Treat as cross-source.**

Rationale: This is an *audit* tool. If we err, we err toward visibility — a false positive (flagging a same-source legacy event) wastes review time but loses no data; a false negative (skipping a genuine cross-source legacy event) silently hides a citation gap, which is a Constitution Principle 4 violation (No Silent Failures). The pessimistic default also creates a natural incentive to refresh audit data: users who see "lots of legacy events flagged" know to re-run sweeps after Curator upgrades. Once Curator v1.6.1+ is in place for any meaningful period, legacy events age out of the sweep window naturally.

(a) is too optimistic — legacy events ARE the ones most likely to harbor real provenance issues.
(c) is appealing for transparency but creates a third bucket that downstream consumers (CLI rendering, future dashboard) have to handle. Two buckets (gap vs. no-gap) is cleaner.

**RATIFICATION STATUS:** Awaiting Jake's ratification.

---

### DM-8 — Default filter mode

**Question.** Should the v0.2 sweep default to cross-source-only filtering, or default to v0.1-compatible "flag all events" mode?

**Options:**

- **(a) Default to cross-source-only.** This honors DM-2 RATIFIED's actual intent. Users who want v0.1 behavior pass `--all-events`.
- **(b) Default to all-events.** Backward-compatible with v0.1; users who want the cleaner cross-source filter opt in via `--cross-source-only`.
- **(c) Default to cross-source-only AND change major version (v0.2 → v1.0)** to signal the breaking behavior change.

**Recommendation: (a) Default to cross-source-only.**

Rationale: DM-2 RATIFIED was explicit that cross-source writes are the citation-relevant ones; v0.1 only flagged everything as a workaround for the missing audit data. Now that the data exists, the default behavior should match the original ratified intent. The `--all-events` opt-in remains for users who want the stricter discipline (e.g., who DO want to track lineage for same-source moves).

The behavior change is technically a minor breaking change (existing users running `curator-citation sweep` will see fewer gaps), but:
1. The previous behavior was explicitly documented as a temporary workaround in `sweep.py`'s module docstring.
2. The plugin is at v0.x — semver allows breaking changes between minor versions in the 0.x range.
3. The change can only DECREASE flag counts, never increase them. Users who relied on v0.1 noise levels can opt back in via `--all-events`.

(b) keeps the workaround forever and forces every future user to remember to pass a flag to get the actual ratified behavior.
(c) is overkill — v0.x semver doesn't require a major bump for behavior tweaks, and bumping to 1.0 implies a "this is stable forever" signal that's premature.

**RATIFICATION STATUS:** Awaiting Jake's ratification.

---

### DM-9 — CLI flag naming for opt-out

**Question.** What's the CLI flag for opting out of cross-source-only filtering (i.e., getting v0.1 "flag everything" behavior)?

**Options:**

- **(a) `--all-events`** — boolean opt-in for v0.1-style "flag all migration events."
- **(b) `--filter-mode {cross-source|all}`** — explicit mode selector with `cross-source` as default.
- **(c) `--no-filter`** — boolean negation of the default filter.

**Recommendation: (a) `--all-events`.**

Rationale: `--all-events` is the most direct natural-language description of what the flag does. `--filter-mode` is overengineered for two values. `--no-filter` is awkwardly negated and implies the absence of a filter mode rather than a choice between two.

If a third filter mode ever lands (e.g., "cross-source-and-named-only" for plugins that use display_name semantics), the API can switch to `--filter-mode` then. Until then, two booleans (`--all-events` and the implicit default) is fine.

**RATIFICATION STATUS:** Awaiting Jake's ratification.

---

### DM-10 — Backward compat for `CitationSweep(...)` constructor

**Question.** v0.2 adds a `cross_source_only: bool = True` constructor kwarg to `CitationSweep`. v0.1's constructor was `CitationSweep(audit_repo, lineage_repo, *, audit_limit=100_000)`. Should v0.2:

**Options:**

- **(a) Add the kwarg with a default of `True`** — existing callers work, new behavior is on by default. Matches DM-8.
- **(b) Add the kwarg with a default of `False`** — existing callers work, new behavior is opt-in. Contradicts DM-8.
- **(c) Keep v0.1 constructor signature, add a `set_filter_mode()` method** — even more conservative; existing code is bit-identical.

**Recommendation: (a) Add the kwarg with default of `True`.**

Rationale: Matches DM-8. If DM-8 lands as "default to cross-source-only," then the constructor default has to follow suit — otherwise CLI behavior and library behavior diverge, which is exactly the kind of inconsistency that drove v1.6.1. v0.1 callers (if any) get the new behavior automatically; tests need updating but that's expected for any v0.x → v0.x change.

(b) creates a divergence between CLI default and library default.
(c) is overengineering: nothing about the constructor pattern suggests a setter is needed.

**RATIFICATION STATUS:** Awaiting Jake's ratification.

---

### DM-11 — Sweep audit-event schema additions

**Question.** What new fields should `compliance.citation_sweep_completed` audit events include in their `details` dict to surface the v0.2 filter mode?

**Options:**

- **(a) Add `filter_mode: str` and `events_filtered_same_source: int`** — minimal; just enough to reconstruct what the sweep did.
- **(b) Add (a) plus `cross_source_filter_default_changed_in: "v0.2.0"`** — more explicit historical marker.
- **(c) No new fields; rely on plugin version embedded in actor name** — minimal info, callers infer from version.

**Recommendation: (a).**

Rationale: Two new fields capture everything a downstream consumer needs to know:
1. `filter_mode`: which mode the sweep ran in (`"cross-source-only"` or `"all-events"`).
2. `events_filtered_same_source`: how many events the filter excluded (vs. examined).

Together these let a future dashboard or query reconstruct what happened. (b) is over-explicit (the version is implicit in the audit_id ordering anyway); (c) loses queryability.

**RATIFICATION STATUS:** Awaiting Jake's ratification.

---

## 4. Implementation outline (P1 — once DMs ratified)

### 4.1 `sweep.py` changes

```python
class CitationSweep:
    def __init__(
        self,
        audit_repo: Any,
        lineage_repo: Any,
        *,
        audit_limit: int = 100_000,
        cross_source_only: bool = True,  # v0.2 NEW (DM-8 + DM-10)
    ) -> None:
        ...
        self.cross_source_only = cross_source_only

    def _examine_event(self, event: Any, report: SweepReport) -> None:
        ...
        # v0.2: skip same-source events when filtering (DM-7 + DM-8)
        if self.cross_source_only:
            details = event.details or {}
            if "cross_source" in details:
                if details["cross_source"] is False:
                    report.events_filtered_same_source += 1
                    return
            # else: legacy event (pre-Curator-v1.6.1), treat as cross-source (DM-7)
        ...
```

### 4.2 `SweepReport` changes

```python
@dataclass
class SweepReport:
    ...
    events_filtered_same_source: int = 0  # v0.2 NEW (DM-11)

    def summary_dict(self) -> dict[str, Any]:
        return {
            ...
            "events_filtered_same_source": self.events_filtered_same_source,
            "filter_mode": ...,  # passed in by caller from CitationSweep instance
        }
```

### 4.3 `cli.py` changes

```python
@app.command()
def sweep(
    ...,
    all_events: bool = typer.Option(
        False, "--all-events",
        help="Flag all migration events including same-source. Opts out "
             "of v0.2's default cross-source-only filter (matches v0.1 "
             "behavior).",
    ),
):
    ...
    sweeper = CitationSweep(
        audit_repo, lineage_repo, audit_limit=limit,
        cross_source_only=not all_events,  # DM-8
    )
```

### 4.4 `audit.py` changes

`emit_sweep_completed` augmented to include `filter_mode` and `events_filtered_same_source` in the audit event's `details` (DM-11).

### 4.5 Tests (estimated +8 to +12 new tests)

- `test_cross_source_only_filter_skips_same_source_events`
- `test_cross_source_only_filter_includes_cross_source_events`
- `test_legacy_events_without_cross_source_flag_treated_as_cross_source` (DM-7)
- `test_all_events_mode_includes_same_source_events`
- `test_default_constructor_kwarg_is_cross_source_only_true` (DM-10)
- `test_sweep_completed_audit_includes_filter_mode_field` (DM-11)
- `test_sweep_completed_audit_includes_events_filtered_count` (DM-11)
- `test_cli_no_flag_defaults_to_cross_source_only`
- `test_cli_all_events_flag_disables_filter`

### 4.6 Backward compat verification

- All existing v0.1 tests should still pass with adjustments only where they relied on v0.1's "flag everything" behavior. Test fixtures that emit `migration.move` events will need to add `cross_source: True` (or `False` to assert filtering) to details.
- The plugin's published API (`CitationSweep`, `SweepReport`, the three audit event actions) is unchanged in name; only `CitationSweep.__init__` adds a kwarg with default.

### 4.7 README + CHANGELOG

- README.md: update CLI usage section to mention `--all-events`.
- CHANGELOG.md: full `[0.2.0]` entry documenting the DM ratifications and behavior change.

---

## 5. Estimated effort

P1 implementation: ~2-3 hours including tests. Closer to 2 if no unexpected interactions surface; closer to 3 if `audit.py`'s emit functions or test fixtures need refactoring.

P2 (optional polish): JSON output mode for sweep CLI, `--cross-source-only` as an explicit alias of the default for documentation symmetry.

---

## 6. Document log

* **2026-05-09:** v0.2 design addendum drafted. 5 new DMs awaiting Jake ratification (DM-7 through DM-11). Implementation gated on ratification per the same flow used for v0.1.
