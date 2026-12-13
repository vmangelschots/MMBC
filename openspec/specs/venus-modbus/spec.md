# venus-modbus Specification

## Purpose

How MMBC talks to a Marstek Venus E battery over Modbus TCP: taking control, writing setpoints and reading state without overloading or confusing the battery.

## Requirements

### Requirement: Control mode

MMBC SHALL take control by writing `0x55aa` to register 42000 and release it by writing `0x55bb`. While in control, it SHALL check register 42000 at least every 60 seconds and write `0x55aa` again when the battery lost control mode, for example after a power cycle. On shutdown it SHALL release control and close the connection.

#### Scenario: Control lost after power cycle
- **WHEN** the battery restarts and register 42000 no longer holds `0x55aa`
- **THEN** MMBC writes `0x55aa` again within 60 seconds

#### Scenario: Shutdown
- **WHEN** MMBC receives SIGTERM or SIGINT
- **THEN** every battery is released before the process exits

### Requirement: Setpoints

Charging SHALL write 1 to register 42010, 0 to 42021 and the power to 42020. Discharging SHALL write 2 to 42010, 0 to 42020 and the power to 42021. Idle SHALL write 0 to all three. A register SHALL only be written when its value differs from the last value written successfully; a failed write SHALL be retried on the next cycle.

#### Scenario: Unchanged setpoint
- **WHEN** the controller asks for the same charge power two cycles in a row
- **THEN** the registers are written only once

### Requirement: Reading state

SoC SHALL be read from register 32104, power as a signed 32-bit value from registers 32202–32203 (positive = discharging), and the total charged and discharged energy from 33000–33001 and 33002–33003 (in units of 10 Wh). A failed SoC read SHALL raise an error; a failed power read SHALL return the last setpoint; a failed energy read SHALL return 0.

#### Scenario: Negative power
- **WHEN** registers 32202–32203 hold `0xFFFF` `0xFB50`
- **THEN** the power is −1200 W

### Requirement: Connection handling

A lost connection SHALL be retried with exponential backoff, up to 10 seconds between attempts. After a reconnect every register SHALL be written again instead of trusting the write cache.

#### Scenario: Battery reboots
- **WHEN** the connection drops and comes back
- **THEN** the next setpoint is written even if it equals the last one written before the drop

### Requirement: One request at a time

All Modbus requests to a battery SHALL be serialised, because the control loop and the MQTT publisher read and write from different threads.

#### Scenario: Concurrent access
- **WHEN** the MQTT publisher reads the SoC while the control loop writes a setpoint
- **THEN** the two requests run one after the other on the connection
