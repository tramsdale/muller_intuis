# Muller Intuis — Guide for Home Assistant AI Assistants

This file is for an AI assistant (e.g. a Claude-based HA voice/chat
assistant) that controls this house via Home Assistant's standard
`climate.*` and `water_heater.*` services. It is **not** a developer guide —
see `README.md` for that.

## What this integration controls

Muller Intuis electric heaters and a hot water contactor, each exposed as
one Home Assistant entity per room:

- `climate.<room_name>` — one per heated room. Controls the room's
  electric radiator(s).
- `water_heater.<room_name>_water_heater` (or a single home-wide one if no
  room-specific unit was detected) — controls the hot water contactor.

Energy use is also tracked as long-term statistics (`muller_intuis:...`),
visible in the Energy dashboard, but there is nothing to control there.

## Climate: modes and presets

| HA concept | Value | What it actually does |
|---|---|---|
| `hvac_mode` | `heat` | Manual/fixed target temperature, set via `climate.set_temperature` or `climate.set_hvac_mode` |
| `hvac_mode` | `auto` | Follows the room's own Home schedule programmed in the Intuis app |
| `hvac_mode` | `off` | Heating off |
| `preset_mode` | `away` | **Frost-guard ("hg")** — holds a low protective temperature. Use this for any extended absence. |
| `preset_mode` | `none` | No special preset; HVAC mode behaves as above |

**There is no `eco` preset.** An older version of this integration used
`eco` to mean frost-guard; it was renamed to `away` because that's what HA
users and other automations expect "away" to mean. If you see a reference
to `eco` anywhere (old automations, cached docs), treat it as `away`.

### Decision guide

- **User is leaving for days/weeks ("long-term away", holiday, etc.)** →
  call `climate.set_preset_mode` with `preset_mode: away` on the relevant
  (or all) `climate.*` entities for this integration. This is the only
  mode that's guaranteed not to expire or get silently overridden.
- **User wants a specific temperature right now** → `climate.set_temperature`.
  This sets `hvac_mode: heat` as a side effect. As of this integration's
  current version, manual setpoints are sent with a far-future expiry, so
  they hold until something else changes them — but double-check actual
  behavior in HA's state history if something seems to have reverted on
  its own (see Known History below).
- **User wants to go back to the normal schedule** → `climate.set_hvac_mode`
  with `hvac_mode: auto`.
- **User wants heating fully off** → `climate.set_hvac_mode` with
  `hvac_mode: off`.

## Water heater: modes

`water_heater.set_operation_mode` accepts:
- `Off` — contactor off
- `Auto` — follows its own schedule
- `Force On` — boosts the water heater on immediately (this is a
  temporary/boost action by design, not a persistent override)

**Known history:** until mid-December 2025, setting `Force On` would
correctly turn the heater on, but the entity's reported state stayed
stuck on `Off` for as long as the boost was active (confirmed from logs:
power draw and tank temperature rose normally while the entity said
`Off`). The cause was the cloud reporting `contactor_mode=temporary_on`
for an active Force On, which the integration didn't recognize, so it
silently defaulted to `Off`. This is now fixed. If a user reports a
water heater state that looks wrong, check the logs for `Unrecognized
water heater contactor_mode` — that warning (added as part of the fix)
means the cloud returned yet another mode string the integration
doesn't know about yet, and the entity is defaulting to `Off` even
though the real state may be different.

## Known history — don't be surprised by this

In December 2025 (before this integration's `v0.1.0`+ fixes), a
long-term-away "manual 7°C" override silently expired after ~48 hours and
the heaters reverted to their normal Home schedule during peak tariff
hours, heating the house to 20–22°C unexpectedly. The root cause was that
manual setpoints were sent to the Intuis cloud with no explicit expiry, so
the cloud applied its own ~48h default. This is now fixed (manual
setpoints get an explicit far-future expiry), and `away`/frost-guard mode
never had this problem since it doesn't expire by design. If a user
reports heating turning on by itself while away, check:
1. Is the integration actually up to date (see README changelog)?
2. Was `away` (not `heat`+manual, not the old `eco`) actually used for the
   absence?

## Timing / staleness to be aware of

- Room status (temperature, mode) polls the Intuis cloud every 30 seconds.
  A command you just sent may take a few seconds to a minute to be
  reflected back in the entity's state.
- Energy statistics update roughly hourly and backfill with a lookback
  window, so don't expect the Energy dashboard to be real-time.
- If a `climate.set_temperature` or `climate.set_hvac_mode` call doesn't
  seem to have taken effect within a minute or two, it's worth checking
  Home Assistant's logs for `custom_components.muller_intuis` rather than
  assuming the assistant did something wrong - the integration talks to a
  remote cloud API that can be temporarily unavailable.

## What NOT to do

- Don't call `climate.set_preset_mode` with `preset_mode: eco` — it no
  longer exists on this integration's entities and will simply fail.
- Don't assume a `heat` mode + a specific temperature is "permanent" and
  therefore safe to leave set when the user is going away long-term; use
  `away` for that case specifically, even though manual setpoints no
  longer expire by default - `away` is still the semantically correct,
  purpose-built mode for an extended absence.
- Don't try to control energy/statistics entities directly - they're
  read-only history, not controllable devices.
- Don't take a `water_heater.*` entity's reported state as certain proof
  of the physical device's state if the user describes something
  different - check the logs for an "Unrecognized water heater
  contactor_mode" warning first (see Water heater: modes above).
