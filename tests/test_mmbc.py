import json

import pytest

import mmbc
from core import config_loader


class FakeVenus:
    def __init__(self, ip, unit_id, name, port):
        self.ip, self.unit_id, self.name, self.port = ip, unit_id, name, port


@pytest.fixture
def addon_options(monkeypatch, tmp_path):
    """Write options.json the way the Home Assistant add-on does."""
    monkeypatch.setattr(mmbc, "VenusBattery", FakeVenus)

    def write(**options):
        path = tmp_path / "options.json"
        path.write_text(json.dumps(options))
        monkeypatch.setattr(config_loader, "OPTIONS_FILE", str(path))

    return write


def test_unused_addon_battery_slots_are_skipped(addon_options):
    # The add-on fills every slot with address 1 and an empty IP by default.
    addon_options(
        BATTERY_1_IP="10.0.0.1", BATTERY_1_ADDRESS=1, BATTERY_1_PORT=502,
        BATTERY_2_IP="", BATTERY_2_ADDRESS=1, BATTERY_2_PORT=502,
        BATTERY_3_IP="10.0.0.3", BATTERY_3_ADDRESS=2, BATTERY_3_PORT=8899,
    )
    batteries = mmbc.load_batteries()
    assert [(b.name, b.ip, b.unit_id, b.port) for b in batteries] == [
        ("VenusBattery1", "10.0.0.1", 1, 502),
        ("VenusBattery3", "10.0.0.3", 2, 8899),
    ]


def test_first_battery_is_required(addon_options):
    addon_options(BATTERY_1_IP="", BATTERY_1_ADDRESS=1)
    with pytest.raises(ValueError, match="BATTERY_1_IP"):
        mmbc.load_batteries()


def test_unset_optional_addon_options_disable_features(addon_options, monkeypatch):
    # Optional add-on options without a value are left out of options.json.
    for key in ("GRID_MAX_IMPORT_WATTS", "EVCC_HOST"):
        monkeypatch.delenv(key, raising=False)
    addon_options(BATTERY_1_IP="10.0.0.1", BATTERY_1_ADDRESS=1, SELF_CONTROL_AVAILABLE=False)
    assert mmbc.load_grid_max_import() is None
    assert mmbc.load_optimizer() is None
    assert config_loader.get_config_bool("SELF_CONTROL_AVAILABLE", True) is False
