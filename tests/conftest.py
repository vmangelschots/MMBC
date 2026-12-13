import pytest

from interfaces.battery_interface import BatteryInterface
from interfaces.meter_interface import MeterInterface
from interfaces.optimizer_interface import OptimizerInterface


class StubBattery(BatteryInterface):
    """A battery with a fixed SoC that records what the controller asks of it."""

    def __init__(self, name: str, soc: float = 50, power: int = 0):
        self.name = name
        self.soc = soc
        self.power = power  # +W = discharge, -W = charge
        self.controlled = None  # True after acquire_control, False after release
        self.fail_soc = False

    def get_soc(self) -> float:
        if self.fail_soc:
            raise Exception("Failed to read SOC")
        return self.soc

    def get_current_wattage(self) -> int:
        return self.power

    def charge(self, watts: int) -> None:
        self.power = -watts

    def discharge(self, watts: int) -> None:
        self.power = watts

    def idle(self) -> None:
        self.power = 0

    def get_total_charged_kwh(self) -> float:
        return 0.0

    def get_total_discharged_kwh(self) -> float:
        return 0.0

    def acquire_control(self) -> None:
        self.controlled = True

    def release(self) -> None:
        self.controlled = False


class StubMeter(MeterInterface):
    """Reports the grid as the house load minus what the batteries deliver."""

    def __init__(self, house_power: int, batteries: list[StubBattery]):
        self.house_power = house_power  # positive = consuming
        self.batteries = batteries

    def get_net_power(self) -> int:
        return self.house_power - sum(b.power for b in self.batteries)


class StubOptimizer(OptimizerInterface):
    def __init__(self, suggestion=None):
        self.suggestion = suggestion

    def get_suggestion(self):
        return self.suggestion


@pytest.fixture
def batteries():
    return [StubBattery("b1", soc=40), StubBattery("b2", soc=60)]
