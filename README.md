# sunpower

[![TeamCity](https://img.shields.io/github/checks-status/COO-Utilities/sunpower/main?label=TeamCity)](http://plum.caltech.edu:8112/buildConfiguration/CooUtilities_sunpower) [![version](https://img.shields.io/github/v/tag/COO-Utilities/sunpower?sort=semver&label=version)](https://github.com/COO-Utilities/sunpower/tags) ![python](https://img.shields.io/badge/python-%E2%89%A53.10-blue) <!-- teamcity-status -->

A collection of Python interfaces for communicating with HISPEC FEI components.

## Features

- Query device status, error, and firmware version
- Get and set target temperature
- Get and set user commanded power
- Get reject and cold head temperatures
- Turn cooler on or off
- Supports both serial and TCP (socket) connections with error handling

## Requirements

- Python 3.10 or later
- Install base class from https://github.com/COO-Utilities/hardware_device_base

## Installation

```bash
pip install .
```

## Usage
### Serial Connection
```python
from sunpower_cryocooler import SunpowerCryocooler

controller = SunpowerCryocooler()
controller.connect("/dev/ttyUSB0", 9600, con_type="serial")

# Full STATUS report (list of reply lines)
print("\n".join(controller.get_cryo_status()))

# Temperature control
controller.set_target_temp(80.0)
controller.turn_on_cooler()
print(f"Target temp:    {controller.get_target_temp()} K")
print(f"Cold head temp: {controller.get_cold_head_temp()} K")
print(f"Reject temp:    {controller.get_reject_temp()} C")

# Power
controller.set_commanded_power(10.0)
print(f"Commanded power: {controller.get_commanded_power()} W")
print(f"Measured power:  {controller.get_measured_power()} W")

# Errors (int, 0 = no error; see Error Codes below)
error = controller.get_error()
if error:
    print(f"Controller error code: {error} ({error:06b})")

controller.turn_off_cooler()
controller.disconnect()
```

### TCP Connection
```python
from sunpower_cryocooler import SunpowerCryocooler

controller = SunpowerCryocooler()
controller.connect("192.168.29.100", 10016, con_type="tcp")

# Full STATUS report (list of reply lines)
print("\n".join(controller.get_cryo_status()))

# Temperature control
controller.set_target_temp(80.0)
controller.turn_on_cooler()
print(f"Target temp:    {controller.get_target_temp()} K")
print(f"Cold head temp: {controller.get_cold_head_temp()} K")
print(f"Reject temp:    {controller.get_reject_temp()} C")

# Power
controller.set_commanded_power(10.0)
print(f"Commanded power: {controller.get_commanded_power()} W")
print(f"Measured power:  {controller.get_measured_power()} W")

# Errors (int, 0 = no error; see Error Codes below)
error = controller.get_error()
if error:
    print(f"Controller error code: {error} ({error:06b})")

controller.turn_off_cooler()
controller.disconnect()
```

### Error Codes

Sunpower controller errors are returned as integers with a six-digit binary code as follows:
- 000000 (0) No Error
- 000001 (1) Over Current
- 000010 (2) Jumper Error
- 000100 (4) Serial Communication Error
- 001000 (8) Non-Volatile Memory Error
- 010000 (16) Watchdog Error
- 100000 (32) Temperature Sensor Error

The controller reports the code as a binary string (e.g. `101000`);
`get_error()` converts it to an integer (e.g. `40` = Temperature Sensor Error +
Non-Volatile Memory Error). The combination of all errors spans values from 0 to 63.
`get_error()` returns `None` if the controller does not reply or the reply cannot be parsed.

## 🧪 Testing
Unit tests are located in `tests/` directory and use `pytest` with `unittest.mock` to simulate hardware behavior — no physical sunpower controller is required.

To run all tests from the project root:

```bash
pytest
```

## Class Diagram

Below is a class diagram of the added methods and attributes for the sunpower.
See the README for the hardware_device_base module for the inherited methods and
attributes.

```mermaid
classDiagram
    class SunpowerCryocooler {
        +Str con_type
        +Float read_timeout
        +serial.Serial ser
        +socket sock
        _send_and_read() List[str]
        +get_atomic_value(item) Union[float, int, str, None]
        +get_cryo_status() List[str]
        +get_control_mode() List[str]
        +get_model() List[str]
        +get_sensor() List[str]
        +get_error() Union[int, None]
        +get_version() Union[float, str]
        +get_cold_head_temp() Union[float, str]
        +get_reject_temp() Union[float, str]
        +get_target_temp() Union[float, str]
        +set_target_temp(temp_kelvin) Union[float, str]
        +get_measured_power() Union[float, None]
        +get_commanded_power() Union[float, str]
        +get_current_commanded_power() Union[float, None]
        +set_commanded_power(watts) Union[float, str]
        +turn_on_cooler() Union[bool, str]
        +set_cooler_to_power_mode() Union[bool, str]
        +turn_off_cooler() Union[bool, str]
        +get_pid_p() / set_pid_p(p)
        +get_pid_i() / set_pid_i(p)
        +get_pid_d() / set_pid_d(p)
    }
```
