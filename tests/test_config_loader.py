import json

import pytest

from core import config_loader
from core.config_loader import get_config_bool, get_config_value


@pytest.fixture(autouse=True)
def no_options_file(monkeypatch, tmp_path):
    monkeypatch.setattr(config_loader, "OPTIONS_FILE", str(tmp_path / "missing.json"))


@pytest.mark.parametrize(("value", "expected"), [("true", True), ("False", False), ("1", True), ("off", False), ("", True), ("maybe", True)])
def test_bool_from_environment(monkeypatch, value, expected):
    monkeypatch.setenv("SOME_FLAG", value)
    assert get_config_bool("SOME_FLAG", True) is expected


def test_bool_default_when_unset(monkeypatch):
    monkeypatch.delenv("SOME_FLAG", raising=False)
    assert get_config_bool("SOME_FLAG", False) is False


def test_options_file_wins_over_environment(monkeypatch, tmp_path):
    options = tmp_path / "options.json"
    options.write_text(json.dumps({"SOME_FLAG": False, "P1_HOST": "http://p1"}))
    monkeypatch.setattr(config_loader, "OPTIONS_FILE", str(options))
    monkeypatch.setenv("SOME_FLAG", "true")
    assert get_config_bool("SOME_FLAG", True) is False
    assert get_config_value("P1_HOST") == "http://p1"
