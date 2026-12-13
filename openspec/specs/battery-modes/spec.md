# battery-modes Specification

## Purpose

The battery modes MMBC can run, how a mode is selected, and how an external system can temporarily override it.

## Requirements

### Requirement: Mode identifiers

MMBC SHALL support the modes 1 `Normal`, 2 `Hold`, 3 `Charge`, 4 `Selfcontrol` and 5 `Evcc`, accepted by number or by label in any case. MMBC SHALL start in Normal mode.

#### Scenario: Startup
- **WHEN** MMBC starts
- **THEN** Normal mode runs

### Requirement: Normal mode

Normal mode SHALL follow the grid: charge from surplus and discharge to cover consumption (see `battery-control`).

#### Scenario: Normal covers consumption
- **WHEN** the house consumes 800 W in Normal mode
- **THEN** batteries discharge with 800 W

### Requirement: Hold mode

Hold mode SHALL charge from surplus and never discharge.

#### Scenario: Hold blocks discharging
- **WHEN** the house consumes 800 W in Hold mode
- **THEN** all batteries are idle

#### Scenario: Hold still charges from surplus
- **WHEN** the house exports 800 W of surplus in Hold mode
- **THEN** batteries are charged with 800 W

### Requirement: Charge mode

Charge mode SHALL charge every battery at full power regardless of the grid, without deadband, limited only by the grid import limit (see `grid-import-limit`).

#### Scenario: Charge mode ignores the grid
- **WHEN** Charge mode runs with two batteries and no grid import limit
- **THEN** both batteries charge at 2500 W

### Requirement: Selfcontrol mode

Selfcontrol SHALL release Modbus control of all batteries and write no setpoints, so the batteries manage themselves. Every other mode SHALL take Modbus control of all batteries.

#### Scenario: Switching to Selfcontrol
- **WHEN** Selfcontrol is selected
- **THEN** every battery is released and the control cycle writes nothing

### Requirement: Unavailable modes fall back to Normal

Selfcontrol SHALL be unavailable when `SELF_CONTROL_AVAILABLE` is false, and Evcc SHALL be unavailable when no EVCC host is configured. Selecting an unavailable mode SHALL run Normal instead.

#### Scenario: Evcc without EVCC host
- **WHEN** Evcc is selected and `EVCC_HOST` is not set
- **THEN** Normal mode runs

### Requirement: Temporary override

An external system SHALL be able to force Hold or Charge on top of the selected mode. MMBC SHALL keep the selected mode and the override apart: the override runs while set, and releasing it SHALL return to the selected mode. Only Hold and Charge SHALL be accepted as override; other values are ignored.

#### Scenario: Override on top of Selfcontrol
- **WHEN** Selfcontrol is selected and an override to Hold is set
- **THEN** Hold runs and MMBC takes Modbus control

#### Scenario: Releasing the override
- **WHEN** the Hold override is released while Selfcontrol is selected
- **THEN** Selfcontrol runs again and the batteries are released

#### Scenario: Invalid override
- **WHEN** an override to Selfcontrol is requested
- **THEN** it is ignored and the running mode does not change

### Requirement: Selecting a mode drops the override

Selecting a mode SHALL drop an active override, so an explicit choice always wins.

#### Scenario: Selecting a mode drops the override
- **WHEN** a Charge override is active and the user selects Hold
- **THEN** Hold runs and there is no override

### Requirement: Mode changes are atomic with respect to the control cycle

A mode change SHALL NOT take effect in the middle of a control cycle.

#### Scenario: Mode change during a cycle
- **WHEN** a mode change arrives while a control cycle is writing setpoints
- **THEN** the change is applied after that cycle finishes
