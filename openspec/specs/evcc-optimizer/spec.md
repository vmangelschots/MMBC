# evcc-optimizer Specification

## Purpose

Reading battery suggestions from EVCC's experimental optimizer and acting on them in Evcc mode.

## Requirements

### Requirement: Reading the suggestion

When `EVCC_HOST` is set, MMBC SHALL read `<EVCC_HOST>/api/state` (adding `http://` when no scheme is given) and take the `suggestion` of a device under `battery.devices`. With `EVCC_BATTERY_NAME` set, the device SHALL be matched case-insensitively on its `name` or `title`; otherwise the first device with `controllable: true` is used. Actions SHALL be compared case-insensitively and charge/discharge powers rounded to non-negative whole watts.

#### Scenario: Battery matched on title
- **WHEN** `EVCC_BATTERY_NAME` is `combined marstek` and a device has title `Combined Marstek`
- **THEN** that device's suggestion is used

#### Scenario: Battery not found
- **WHEN** no device matches `EVCC_BATTERY_NAME`
- **THEN** there is no suggestion and the available devices are logged

### Requirement: Polling and staleness

The EVCC state SHALL be fetched at most once per `EVCC_POLL_SECONDS` (default 30 s). When EVCC cannot be read, the last suggestion SHALL be kept for 600 s after it was last read successfully, and dropped after that.

#### Scenario: EVCC unreachable for a short while
- **WHEN** EVCC stops answering and the last good suggestion is 300 s old
- **THEN** the last suggestion is still used

#### Scenario: EVCC unreachable for too long
- **WHEN** the last good suggestion is more than 600 s old
- **THEN** there is no suggestion

### Requirement: Hold discharge suggestion

In Evcc mode a `holddischarge` suggestion, and the former `hold`, SHALL run Hold behaviour: never discharge, still charge from surplus.

#### Scenario: Hold discharge
- **WHEN** EVCC suggests `holddischarge` and the house consumes 800 W
- **THEN** all batteries are idle

#### Scenario: Former hold action
- **WHEN** EVCC suggests `hold`
- **THEN** MMBC behaves as for `holddischarge`

### Requirement: Charge suggestion

In Evcc mode a `charge` suggestion with a power above 0 SHALL charge at the larger of the suggested power and the available surplus, limited by the grid import limit and without deadband.

#### Scenario: Charge never below surplus
- **WHEN** EVCC suggests charging at 1000 W and there is 1800 W of surplus
- **THEN** batteries charge with 1800 W

### Requirement: Discharge suggestion

In Evcc mode a `discharge` suggestion SHALL run Normal behaviour with the discharge capped at the suggested power (uncapped when it is 0). It SHALL never discharge into the grid.

#### Scenario: Capped discharge
- **WHEN** EVCC suggests discharging at 500 W and the house consumes 1200 W
- **THEN** batteries discharge with 500 W

#### Scenario: Discharge suggestion during surplus
- **WHEN** EVCC suggests discharging and the house exports 300 W
- **THEN** batteries charge with 300 W

### Requirement: Fallback to Normal

In Evcc mode any other action, a suggestion with `actionable: false`, or no suggestion at all SHALL run Normal behaviour.

#### Scenario: Not actionable
- **WHEN** the suggestion has `actionable: false`
- **THEN** Normal behaviour runs

### Requirement: Suggestion is observable

When an EVCC host is configured, MMBC SHALL publish the suggestion in every mode, together with whether it is currently acting on it (see `mqtt-interface`).

#### Scenario: Watching EVCC outside Evcc mode
- **WHEN** Normal mode runs and EVCC suggests `charge`
- **THEN** the suggestion is published and `following` is `OFF`
