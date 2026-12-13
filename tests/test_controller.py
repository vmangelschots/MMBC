import pytest

from core.controller import (
    BATTERY_CHARGE,
    BATTERY_EVCC,
    BATTERY_HOLD,
    BATTERY_NORMAL,
    BATTERY_SELFCONTROL,
    Controller,
)
from interfaces.optimizer_interface import Suggestion
from tests.conftest import StubMeter, StubOptimizer


def make(batteries, house_power=0, mode=BATTERY_NORMAL, **kwargs):
    meter = StubMeter(house_power, batteries)
    return Controller(meter=meter, batteries=batteries, initial_mode=mode, **kwargs)


def powers(batteries):
    return [b.power for b in batteries]


# --- Normal mode -----------------------------------------------------------


def test_normal_discharges_highest_soc_battery_to_cover_load(batteries):
    c = make(batteries, house_power=800)
    c.run_once()
    assert powers(batteries) == [0, 800]
    assert (c.last_action, c.last_action_power) == ("discharge", 800)


def test_normal_charges_lowest_soc_battery_from_surplus(batteries):
    c = make(batteries, house_power=-1200)
    c.run_once()
    assert powers(batteries) == [-1200, 0]


def test_normal_idles_inside_deadband(batteries):
    c = make(batteries, house_power=25)
    c.run_once()
    assert powers(batteries) == [0, 0]
    assert c.last_action == "idle"


def test_adjusted_power_includes_current_battery_output(batteries):
    """The meter only sees what is left after the batteries, the controller adds it back."""
    batteries[1].power = 500  # already discharging
    c = make(batteries, house_power=800)
    c.run_once()
    assert powers(batteries) == [0, 800]


def test_large_load_is_split_across_batteries(batteries):
    c = make(batteries, house_power=4000)
    c.run_once()
    assert powers(batteries) == [2000, 2000]


def test_power_per_battery_is_capped(batteries):
    c = make(batteries, house_power=7000)
    c.run_once()
    assert powers(batteries) == [2500, 2500]


def test_empty_battery_is_not_discharged(batteries):
    batteries[0].soc = 11
    batteries[1].soc = 10
    c = make(batteries, house_power=800)
    c.run_once()
    assert powers(batteries) == [0, 0]


def test_full_battery_is_not_charged(batteries):
    batteries[0].soc = 100
    c = make(batteries, house_power=-800)
    c.run_once()
    assert powers(batteries) == [0, -800]


# --- Hold and Charge mode --------------------------------------------------


def test_hold_never_discharges(batteries):
    c = make(batteries, house_power=800, mode=BATTERY_HOLD)
    c.run_once()
    assert powers(batteries) == [0, 0]


def test_hold_still_charges_from_surplus(batteries):
    c = make(batteries, house_power=-800, mode=BATTERY_HOLD)
    c.run_once()
    assert powers(batteries) == [-800, 0]


def test_charge_mode_charges_all_batteries_at_full_power(batteries):
    c = make(batteries, house_power=500, mode=BATTERY_CHARGE)
    c.run_once()
    assert powers(batteries) == [-2500, -2500]


@pytest.mark.parametrize(
    ("house_power", "expected"),
    [
        (5000, [-1500, -1500]),  # 3000W headroom split evenly
        (1000, [-2500, -2500]),  # headroom above the battery limit
        (8500, [0, 0]),  # already above the limit
    ],
)
def test_charge_mode_respects_grid_import_limit(batteries, house_power, expected):
    c = make(batteries, house_power=house_power, mode=BATTERY_CHARGE, grid_max_import=8000)
    c.run_once()
    assert powers(batteries) == expected


def test_grid_limit_without_meter_caps_total_charge_at_the_limit(batteries):
    c = Controller(meter=None, batteries=batteries, initial_mode=BATTERY_CHARGE, grid_max_import=3000)
    c.run_once()
    assert powers(batteries) == [-1500, -1500]


# --- Selfcontrol -----------------------------------------------------------


def test_selfcontrol_releases_batteries_and_writes_nothing(batteries):
    batteries[0].power = 300
    c = make(batteries, house_power=800, mode=BATTERY_SELFCONTROL)
    c.run_once()
    assert [b.controlled for b in batteries] == [False, False]
    assert powers(batteries) == [300, 0]
    assert c.last_action == "selfcontrol"


def test_selfcontrol_falls_back_to_normal_when_unavailable(batteries):
    c = make(batteries, mode=BATTERY_SELFCONTROL, self_control_available=False)
    assert c.mode == BATTERY_NORMAL
    assert [b.controlled for b in batteries] == [True, True]


# --- Evcc mode -------------------------------------------------------------


def evcc(batteries, suggestion, house_power):
    return make(batteries, house_power=house_power, mode=BATTERY_EVCC, optimizer=StubOptimizer(suggestion))


def test_evcc_mode_falls_back_to_normal_without_optimizer(batteries):
    c = make(batteries, mode=BATTERY_EVCC)
    assert c.mode == BATTERY_NORMAL


@pytest.mark.parametrize("action", ["holddischarge", "hold"])
def test_evcc_hold_blocks_discharge(batteries, action):
    c = evcc(batteries, Suggestion(action), house_power=800)
    c.run_once()
    assert powers(batteries) == [0, 0]


@pytest.mark.parametrize("action", ["holddischarge", "hold"])
def test_evcc_hold_charges_from_surplus(batteries, action):
    c = evcc(batteries, Suggestion(action), house_power=-800)
    c.run_once()
    assert powers(batteries) == [-800, 0]


def test_evcc_charge_uses_suggested_power(batteries):
    c = evcc(batteries, Suggestion("charge", charge=1500), house_power=400)
    c.run_once()
    assert powers(batteries) == [-1500, 0]


def test_evcc_charge_never_below_solar_surplus(batteries):
    c = evcc(batteries, Suggestion("charge", charge=1000), house_power=-1800)
    c.run_once()
    assert powers(batteries) == [-1800, 0]


def test_evcc_charge_respects_grid_import_limit(batteries):
    c = make(
        batteries,
        house_power=7000,
        mode=BATTERY_EVCC,
        optimizer=StubOptimizer(Suggestion("charge", charge=2000)),
        grid_max_import=8000,
    )
    c.run_once()
    assert powers(batteries) == [-1000, 0]


def test_evcc_discharge_is_capped_at_suggestion(batteries):
    c = evcc(batteries, Suggestion("discharge", discharge=500), house_power=1200)
    c.run_once()
    assert powers(batteries) == [0, 500]


def test_evcc_discharge_never_exports(batteries):
    c = evcc(batteries, Suggestion("discharge", discharge=2000), house_power=-300)
    c.run_once()
    assert powers(batteries) == [-300, 0]


@pytest.mark.parametrize(
    "suggestion",
    [None, Suggestion("holddischarge", actionable=False), Suggestion("normal"), Suggestion("somethingnew")],
)
def test_evcc_falls_back_to_normal(batteries, suggestion):
    c = evcc(batteries, suggestion, house_power=800)
    c.run_once()
    assert powers(batteries) == [0, 800]


# --- Selected mode and override --------------------------------------------


def test_override_runs_on_top_of_selected_mode(batteries):
    c = make(batteries, mode=BATTERY_SELFCONTROL)
    c.set_override_mode(BATTERY_HOLD)
    assert (c.mode, c.base_mode, c.override_mode) == (BATTERY_HOLD, BATTERY_SELFCONTROL, BATTERY_HOLD)
    assert [b.controlled for b in batteries] == [True, True]


def test_releasing_override_returns_to_selected_mode(batteries):
    c = make(batteries, mode=BATTERY_SELFCONTROL)
    c.set_override_mode(BATTERY_HOLD)
    c.set_override_mode(None)
    assert (c.mode, c.override_mode) == (BATTERY_SELFCONTROL, None)
    assert [b.controlled for b in batteries] == [False, False]


def test_selecting_a_mode_drops_the_override(batteries):
    c = make(batteries, mode=BATTERY_NORMAL)
    c.set_override_mode(BATTERY_CHARGE)
    c.set_battery_mode(BATTERY_HOLD)
    assert (c.mode, c.base_mode, c.override_mode) == (BATTERY_HOLD, BATTERY_HOLD, None)


@pytest.mark.parametrize("mode", [BATTERY_NORMAL, BATTERY_SELFCONTROL, BATTERY_EVCC, 99])
def test_only_hold_and_charge_can_be_overridden(batteries, mode):
    c = make(batteries, mode=BATTERY_NORMAL)
    c.set_override_mode(mode)
    assert c.override_mode is None
    assert c.mode == BATTERY_NORMAL


# --- Robustness ------------------------------------------------------------


def test_failed_cycle_does_not_stop_the_controller(batteries, monkeypatch):
    c = make(batteries, house_power=800)
    batteries[0].fail_soc = True

    class Stop(Exception):
        pass

    sleeps = []

    def fake_sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 2:
            raise Stop

    monkeypatch.setattr("core.controller.time.sleep", fake_sleep)
    with pytest.raises(Stop):
        c.run_forever()
    assert len(sleeps) == 2  # survived the failing cycle and went on to the next
