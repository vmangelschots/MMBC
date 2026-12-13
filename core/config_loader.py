import os
import json
from utils.logger import get_logger

OPTIONS_FILE = "/data/options.json"

_TRUE = ("1", "true", "yes", "on")
_FALSE = ("0", "false", "no", "off")


def get_config_value(key: str, default=None):
    """Get a config value from /data/options.json or environment."""
    # Try options.json (Home Assistant add-on)
    try:
        with open(OPTIONS_FILE) as f:
            options = json.load(f)
            if key in options:
                return options[key]
    except Exception:
        get_logger("Config").debug(f"Failed to read {OPTIONS_FILE} for key: {key}. Using environment value.")

    # Fallback to environment
    return os.getenv(key, default)


def get_config_bool(key: str, default: bool) -> bool:
    """Get a boolean config value.

    options.json holds real booleans, the environment holds strings, so both are
    accepted. An empty or unrecognised value falls back to the default.
    """
    value = get_config_value(key)
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    if text:
        get_logger("Config").warning(f"{key}={value!r} is not a boolean, using default {default}")
    return default
