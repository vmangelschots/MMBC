# grid-import-limit Specification

## Purpose

An optional cap on grid import while charging, for the Belgian capacity tariff (capaciteitstarief), which bills the highest 15-minute average import of the month.

## Requirements

### Requirement: Charge headroom

When `GRID_MAX_IMPORT_WATTS` is set to a positive number, the total charge power SHALL be limited so that the house consumption (excluding the batteries) plus the charge power stays at or below the limit. When it is not set, empty, not a number or not positive, charging SHALL NOT be limited.

#### Scenario: Limit leaves partial headroom
- **WHEN** the limit is 8000 W, the house consumes 5000 W and Charge mode runs with two batteries
- **THEN** each battery charges at 1500 W

#### Scenario: Limit already reached
- **WHEN** the limit is 8000 W and the house consumes 8500 W in Charge mode
- **THEN** all batteries are idle

#### Scenario: Headroom above battery capacity
- **WHEN** the limit is 8000 W and the house consumes 1000 W in Charge mode with two batteries
- **THEN** each battery charges at its maximum of 2500 W

### Requirement: Where the limit applies

The limit SHALL apply to Charge mode, to EVCC `charge` suggestions and to the charge paths of Normal and Hold. In Charge mode the headroom SHALL be split evenly across all batteries.

#### Scenario: EVCC charge is throttled
- **WHEN** the limit is 8000 W, the house consumes 7000 W and EVCC suggests charging at 2000 W
- **THEN** batteries charge with 1000 W in total

### Requirement: No meter

Without a meter the house consumption is unknown; the total charge power SHALL then be capped at the limit itself.

#### Scenario: Limit without meter
- **WHEN** the limit is 3000 W, no meter is configured and Charge mode runs with two batteries
- **THEN** each battery charges at 1500 W
