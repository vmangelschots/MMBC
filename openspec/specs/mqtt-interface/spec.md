# mqtt-interface Specification

## Purpose

The MQTT topics MMBC publishes and listens to, and its Home Assistant auto-discovery. These topic names and payloads are a public interface used by Home Assistant, EVCC and other systems: changing them is a breaking change.

## Requirements

### Requirement: Connection

MMBC SHALL connect to `MQTT_HOST`:`MQTT_PORT` (default `localhost:1883`), with `MQTT_USERNAME`/`MQTT_PASSWORD` when both are set. It SHALL keep retrying when the broker is unreachable, also at startup, and after every (re)connect SHALL subscribe to its control topics, publish discovery (when enabled) and publish the mode state again.

#### Scenario: Broker restart
- **WHEN** the broker restarts and MMBC reconnects
- **THEN** mode commands on `mmbc/control/batterymode` work again

#### Scenario: Broker down at startup
- **WHEN** the broker is not reachable when MMBC starts
- **THEN** the controller runs and MQTT connects once the broker is up

### Requirement: Battery metrics

Every 3 seconds MMBC SHALL publish, under `MQTT_TOPIC_PREFIX` (default `mmbc/virtual`):

- combined: `soc` (average), `power` (sum; positive = discharging), `state` (`charging` below −100 W, `discharging` above 100 W, else `idle`), `charged_energy`, `discharged_energy` (kWh), `target_action` and `target_power` (last decision, same sign convention as `power`);
- per battery `n` (1-based): `battery<n>/soc`, `battery<n>/power`, `battery<n>/charged_energy`, `battery<n>/discharged_energy`.

#### Scenario: Target power while charging
- **WHEN** the controller last charged with 3200 W in total
- **THEN** `target_action` is `charge` and `target_power` is `-3200`

### Requirement: Mode command topic

MMBC SHALL listen on `mmbc/control/batterymode` for a mode label or number (case-insensitive, see `battery-modes`). An invalid payload SHALL select Normal.

#### Scenario: Numeric mode
- **WHEN** `2` is received on `mmbc/control/batterymode`
- **THEN** Hold is selected

### Requirement: Override command topic

MMBC SHALL listen on `mmbc/control/override` for `Hold`/`2` or `Charge`/`3`, and treat `Normal`, `1`, `none`, `off`, `release` and an empty payload as releasing the override. Other payloads SHALL be ignored.

#### Scenario: Release with Normal
- **WHEN** `1` is received on `mmbc/control/override` while a Hold override is active
- **THEN** the override is released

### Requirement: Mode status topics

After each mode or override command, and after every connect, MMBC SHALL publish, retained: `mmbc/status/batterymode` (the mode that runs), `mmbc/status/selectedmode` (the selected mode) and `mmbc/status/override` (`Hold`, `Charge` or `None`).

#### Scenario: Override state is published
- **WHEN** Selfcontrol is selected and `hold` is received on `mmbc/control/override`
- **THEN** `mmbc/status/batterymode` is `Hold`, `mmbc/status/selectedmode` is `Selfcontrol` and `mmbc/status/override` is `Hold`

#### Scenario: Refused mode is reported
- **WHEN** `Evcc` is selected but no EVCC host is configured
- **THEN** `mmbc/status/batterymode` is `Normal`

### Requirement: EVCC topics

When an EVCC host is configured, MMBC SHALL publish `evcc/action` (or `unavailable`), `evcc/charge`, `evcc/discharge`, `evcc/actionable` and `evcc/following` (`ON`/`OFF`) under the topic prefix in every mode.

#### Scenario: No suggestion
- **WHEN** no usable suggestion is available
- **THEN** `evcc/action` is `unavailable` and `evcc/actionable` and `evcc/following` are `OFF`

### Requirement: Home Assistant discovery

Unless `MQTT_HA_DISCOVERY` is false, MMBC SHALL publish retained discovery configs under `homeassistant/` for: the combined battery device with its sensors, one device per battery (without the combined-only `state`, `target_action` and `target_power`), a `select` for the battery mode whose options only include available modes, diagnostic sensors for the selected mode and the override, and — when EVCC is configured — the EVCC sensors and binary sensors.

#### Scenario: Unavailable mode hidden
- **WHEN** `SELF_CONTROL_AVAILABLE` is false
- **THEN** the battery mode select does not offer `Selfcontrol`
