# configuration Specification

## Purpose

Where MMBC reads its settings from and which settings exist, for both the Docker image and the Home Assistant add-on.

## Requirements

### Requirement: Sources

Each setting SHALL be read from `/data/options.json` (Home Assistant add-on) when that file contains the key, and otherwise from the environment, which may be filled from a `.env` file. Boolean settings SHALL accept real booleans as well as `true/false`, `1/0`, `yes/no` and `on/off` in any case; an empty or unrecognised value uses the default.

#### Scenario: Add-on option wins
- **WHEN** options.json sets `SELF_CONTROL_AVAILABLE` to `false` and the environment sets it to `true`
- **THEN** Selfcontrol is unavailable

### Requirement: Battery settings

MMBC SHALL configure up to three batteries from `BATTERY_<n>_IP`, `BATTERY_<n>_ADDRESS` and `BATTERY_<n>_PORT` (default 502). Battery 1 is required; batteries 2 and 3 SHALL be skipped when their IP or address is missing or the address is 0.

#### Scenario: Missing first battery
- **WHEN** `BATTERY_1_IP` or `BATTERY_1_ADDRESS` is not set
- **THEN** MMBC refuses to start with an error naming both settings

#### Scenario: Unused add-on battery slot
- **WHEN** `BATTERY_2_IP` is set but `BATTERY_2_ADDRESS` is 0
- **THEN** battery 2 is skipped

### Requirement: Meter setting

`P1_HOST` SHALL configure the HomeWizard P1 meter. Without it the grid SHALL be read as 0 W.

#### Scenario: No meter
- **WHEN** `P1_HOST` is not set
- **THEN** MMBC runs and treats the grid as balanced

### Requirement: MQTT settings

MMBC SHALL read `MQTT_HOST` (default `localhost`), `MQTT_PORT` (default 1883), `MQTT_TOPIC_PREFIX` (default `mmbc/virtual`), `MQTT_USERNAME` and `MQTT_PASSWORD` (used when both are set) and `MQTT_HA_DISCOVERY` (default true).

#### Scenario: Discovery disabled
- **WHEN** `MQTT_HA_DISCOVERY` is `false`
- **THEN** no Home Assistant discovery configs are published

### Requirement: Feature settings

`SELF_CONTROL_AVAILABLE` (default true) SHALL control whether Selfcontrol is offered. `GRID_MAX_IMPORT_WATTS` SHALL configure the grid import limit (see `grid-import-limit`). `EVCC_HOST`, `EVCC_BATTERY_NAME` and `EVCC_POLL_SECONDS` (default 30) SHALL configure the EVCC optimizer (see `evcc-optimizer`).

#### Scenario: Selfcontrol disabled
- **WHEN** `SELF_CONTROL_AVAILABLE` is `false`
- **THEN** selecting Selfcontrol runs Normal

### Requirement: Version

MMBC SHALL log its version at startup, taken from `MMBC_VERSION` (set from the git tag when the image is built), or `dev` when it is not set.

#### Scenario: Released image
- **WHEN** the image built for tag `v2.1.0` starts
- **THEN** the log shows version `2.1.0`
