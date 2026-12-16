# TODO

Deferred findings from the code-cleanup review on 2026-12-16. These were
left alone because they're either genuinely risky to fix without more
care, or they're judgment calls rather than unambiguous dead code/bugs.
See git history around that date for the full review and the safe fixes
that were already applied.

## 1. `sensor.py`: hot-water room misclassification (higher risk)

`_setup_energy_statistics_handlers` classifies whether a room is a
"hot water" vs "heating" room using two different checks:

- The first loop (which creates the real, listener-registered handler)
  checks only module types (`NWH`/`NMW`/`WH`/`WATER_HEATER`).
- The second loop (which fires one immediate `handle_coordinator_update()`
  if `energy_coordinator.data` is already populated - which it usually is
  by the time this runs) *also* OR's in
  `room.room_type in ["bathroom", "utility"]`.

For a bathroom/utility room with no detected water-heater module, these
two checks disagree, producing two different `energy_type` values and
thus two different `unique_id`/`statistic_id` values for the same room -
one of which belongs to a handler that's never actually wired up to the
coordinator's ongoing updates.

**Why this is risky to just fix:** whichever classification is "live"
today has already been writing to a specific `muller_intuis:...`
statistic_id, with real history attached. Changing the logic could orphan
that history and start a new statistic series for the affected room(s) -
the same kind of dashboard discontinuity as the `mean_type`/cumulative-sum
incidents already fixed this cycle.

**Before fixing:** check Developer Tools → Statistics for the actual
current statistic_ids in use for each room, decide whether any need
renaming/migrating, then unify the two checks (the module-type check is
probably the correct one - `room_type` alone doesn't mean there's
actually a water heater device in that room).

Also: the second loop constructs a brand-new
`MullerIntuisEnergyStatisticsHandler` per room just to call
`.handle_coordinator_update()` once, then discards it - should reuse the
handler already created and listener-registered in the first loop instead
of building a second one that may have a different `energy_type`.

## 2. `__init__.py`: `async_setup` bypasses the coordinator's refresh machinery

`async_setup` calls `data_coordinator._async_update_data()` directly
instead of `data_coordinator.async_refresh()`. `_async_update_data` is
meant to be invoked *by* the coordinator's own refresh wrapper, not called
standalone - as written, `coordinator.data`/`coordinator.last_update_success`
are never set by this call, so the one API round-trip it does is thrown
away, and entities depending on `last_update_success` (e.g. climate's
`available` property) stay in their initial state until the next scheduled
30s refresh happens on its own.

**Why this is risky to just fix:** this is live, startup-critical code.
Swapping in `async_refresh()` should be the right fix, but changing
integration startup sequencing without testing against the real API/HA
restart cycle risks a regression that's only visible after a restart in
production.

## 3. Collapse the `async_setup_entry`/`async_setup_platform` duplication

`__init__.py`, `climate.py`, `water_heater.py`, and `sensor.py` each
duplicate ~90% of their platform-setup logic between the config-entry path
(`async_setup_entry`) and the YAML path (`async_setup_platform`). This is
how the bugs fixed in this cleanup round (the `entry.runtime_data`
mistake, the unique_id mismatch, the broken default-entity API calls)
happened in the first place - the two copies drift out of sync.

**Why this is risky to just fix:** `async_setup_entry` is currently
unreachable (no `config_flow.py` exists), so any shared helper extracted
from it is untestable on that side. Doing this refactor safely means
verifying the live YAML path doesn't regress, ideally with a test or a
manual restart-and-check before merging.

## 4. `sensor.py`: `_compare_overlapping_statistics` (judgment call, low urgency)

This method downloads a 12-hour lookback window and does per-timestamp
floating-point comparisons purely to produce one `_LOGGER.info` line if
discrepancies are found - `changes_detected`'s result has no effect on
control flow (`_upload_sum_statistics` is called unconditionally based on
`api_statistics` truthiness). It's not exactly dead code - the diagnostic
logging has real value for catching calculation bugs - but it's worth
deciding deliberately whether to keep it as-is, simplify it, or remove it,
rather than removing it as part of a "just delete dead code" pass.

## 5. Add a config flow

Several of the above only matter in `async_setup_entry`, which can't run
today because there's no `config_flow.py`. If a config flow is ever added,
items 1-3 above (and anything else in the config-entry code paths) need to
be exercised and tested for the first time, not assumed to work because
they look structurally similar to the YAML path.
