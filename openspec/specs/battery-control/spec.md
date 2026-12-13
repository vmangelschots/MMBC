# battery-control Specification

## Purpose

How MMBC turns the grid reading into charge, discharge or idle setpoints for one or more batteries, so that grid import and export stay near zero. This covers the behaviour shared by all modes that MMBC controls itself; which mode runs is described in `battery-modes`.

## Requirements

### Requirement: Control cycle

The controller SHALL run a control cycle every 3 seconds. Each cycle SHALL read the net grid power from the meter (0 when no meter is configured), add the power the batteries currently deliver to get the house power on its own (`adjusted_power`), and then decide what to do according to the running mode.

Power uses these sign conventions: the meter is positive when importing from the grid; a battery is positive when discharging and negative when charging.

#### Scenario: Battery output is added back to the meter reading
- **WHEN** the meter reads 300 W import and the batteries deliver 500 W
- **THEN** the controller treats the house as consuming 800 W

#### Scenario: A failed cycle does not stop the controller
- **WHEN** a cycle raises an error, for example because a battery SoC cannot be read
- **THEN** the error is logged and the next cycle runs as scheduled

### Requirement: Deadband

In Normal and Hold behaviour the controller SHALL set all batteries to idle when `adjusted_power` is within ±30 W. Forced charging (Charge mode, EVCC `charge`) SHALL NOT apply the deadband.

#### Scenario: Small imbalance is ignored
- **WHEN** `adjusted_power` is 25 W in Normal mode
- **THEN** all batteries are set to idle

### Requirement: Follow the grid

In Normal behaviour the controller SHALL charge with the surplus when `adjusted_power` is negative and discharge to cover the consumption when it is positive.

#### Scenario: Surplus is charged
- **WHEN** the house exports 1200 W of surplus in Normal mode
- **THEN** batteries are charged with 1200 W in total

#### Scenario: Consumption is covered
- **WHEN** the house consumes 800 W in Normal mode
- **THEN** batteries are discharged with 800 W in total

### Requirement: Battery eligibility

A battery SHALL only be charged while its SoC is below 100 % and only be discharged while its SoC is above 11 %.

#### Scenario: Empty battery is not discharged
- **WHEN** every battery has a SoC of 11 % or lower and the house consumes power
- **THEN** no battery is discharged

### Requirement: Battery selection and splitting

The controller SHALL use as few batteries as needed, at most 2500 W per battery. For charging, eligible batteries are ordered from lowest to highest SoC; for discharging from highest to lowest. The total power SHALL be split evenly over the batteries used, and the other batteries SHALL be set to idle.

The ordering SHALL be cached for 5 minutes and recalculated earlier when a battery in the cached list is no longer eligible.

#### Scenario: Single battery below 2500 W
- **WHEN** 800 W must be discharged and two batteries have 40 % and 60 % SoC
- **THEN** only the 60 % battery discharges, at 800 W

#### Scenario: Load split over batteries
- **WHEN** 4000 W must be discharged with two eligible batteries
- **THEN** both batteries discharge at 2000 W

#### Scenario: Per-battery cap
- **WHEN** 7000 W must be discharged with two eligible batteries
- **THEN** both batteries discharge at 2500 W

### Requirement: Last decision is reported

The controller SHALL remember its last decision as an action (`charge`, `discharge`, `idle` or `selfcontrol`) and the total target power, so it can be published.

#### Scenario: Decision after discharging
- **WHEN** the controller discharges two batteries at 2000 W each
- **THEN** the last action is `discharge` with a power of 4000 W
