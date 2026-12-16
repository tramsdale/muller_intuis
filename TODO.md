# TODO

Deferred findings from the code-cleanup review on 2026-12-16. These were
left alone because they're either genuinely risky to fix without more
care, or they're judgment calls rather than unambiguous dead code/bugs.
See git history around that date for the full review and the safe fixes
that were already applied.

## 1. ~~`sensor.py`: hot-water room misclassification~~ (fixed 2026-12-16)

Fixed: the immediate-processing pass now reuses the same handlers created
and listener-registered by the first loop instead of building a second,
differently-classified set. Confirmed from live logs that the first
loop's module-type-only classification was the one actually driving
ongoing updates, so this didn't orphan any real statistic history - it
just stopped creating a second, never-updated-again
`muller_intuis_hot_water_energy_...` series for bathroom/utility rooms
with no real water-heater module on every restart.

**Follow-up for you to do manually:** the phantom `hot_water` statistics
already created by past restarts are still sitting in the database. This
fix only stops new ones from appearing - remove the existing phantom
entries yourself via Developer Tools → Statistics (search for
`muller_intuis_hot_water_energy_...` entries for Boot Room, Master
Ensuite, Family Bathroom, Bedroom 2 ensuite, and Mezzanine Bathroom).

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
items 2-3 above (and anything else in the config-entry code paths) need to
be exercised and tested for the first time, not assumed to work because
they look structurally similar to the YAML path.
