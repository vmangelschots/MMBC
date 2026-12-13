import os
import signal
import sys
from dotenv import load_dotenv
from core.config_loader import get_config_bool, get_config_value
from core.controller import Controller
from core.mqtt_publisher import MqttPublisher
from batteries.venus_battery import VenusBattery
from meters.homewizard_p1_meter import HomeWizardP1Meter
from optimizers.evcc_optimizer import EvccOptimizer
from utils.logger import get_logger

load_dotenv()

MAX_BATTERIES = 3
# Set at image build time from the git tag, see the Dockerfile.
VERSION = os.getenv("MMBC_VERSION", "dev")

logger = get_logger('MMBC')


def load_batteries() -> list[VenusBattery]:
    """Create a VenusBattery for every BATTERY_<n>_IP / BATTERY_<n>_ADDRESS pair."""
    batteries = []
    for n in range(1, MAX_BATTERIES + 1):
        ip = get_config_value(f"BATTERY_{n}_IP")
        # An address of 0 means "not used", as the add-on options default to it.
        address = int(get_config_value(f"BATTERY_{n}_ADDRESS") or 0)
        if not ip or not address:
            if n == 1:
                raise ValueError("BATTERY_1_IP and BATTERY_1_ADDRESS must be set.")
            logger.info(f"BATTERY_{n}_IP and BATTERY_{n}_ADDRESS not set. Skipping battery {n}.")
            continue
        port = int(get_config_value(f"BATTERY_{n}_PORT", 502))
        logger.info(f"Battery {n} at {ip}:{port} (unit {address}).")
        batteries.append(VenusBattery(ip=ip, unit_id=address, name=f"VenusBattery{n}", port=port))
    return batteries


def load_grid_max_import() -> int | None:
    """Optional capacity tariff cap: never import more than this many watts from the grid."""
    value = get_config_value("GRID_MAX_IMPORT_WATTS")
    if value is None or str(value).strip() == "":
        logger.info("GRID_MAX_IMPORT_WATTS not set. Charging is not limited by grid import.")
        return None
    try:
        watts = int(value)
    except (TypeError, ValueError):
        logger.error(f"GRID_MAX_IMPORT_WATTS is not a number: {value!r}. Ignoring it, charging will not be limited.")
        return None
    if watts <= 0:
        logger.error(f"GRID_MAX_IMPORT_WATTS must be a positive number of watts, got {watts}. Ignoring it, charging will not be limited.")
        return None
    logger.info(f"Grid import limited to {watts}W. Charging will be throttled to stay below it.")
    return watts


def load_optimizer() -> EvccOptimizer | None:
    """Optional EVCC optimizer: enables the Evcc battery mode. Not set = mode unavailable."""
    evcc_host = get_config_value("EVCC_HOST")
    if not evcc_host:
        logger.info("EVCC_HOST not set. Evcc mode is not available.")
        return None
    evcc_battery = get_config_value("EVCC_BATTERY_NAME") or None
    poll_interval = int(get_config_value("EVCC_POLL_SECONDS", 30))
    logger.info(f"EVCC optimizer enabled at {evcc_host} (battery: {evcc_battery or 'first controllable'}, polled every {poll_interval}s).")
    return EvccOptimizer(host=evcc_host, battery_name=evcc_battery, poll_interval=poll_interval)


def main():
    logger.info(f"Starting MMBC (Multiple Marstek Battery Controller) version {VERSION}")

    meter_host = get_config_value("P1_HOST")
    if meter_host:
        meter = HomeWizardP1Meter(host=meter_host)
    else:
        logger.info("P1_HOST not set. Not using a HomeWizard P1 meter.")
        meter = None

    controller = Controller(
        meter=meter,
        batteries=load_batteries(),
        interval_seconds=3,
        self_control_available=get_config_bool("SELF_CONTROL_AVAILABLE", True),
        grid_max_import=load_grid_max_import(),
        optimizer=load_optimizer(),
    )
    mqtt = MqttPublisher(controller, batteries=controller.batteries, interval=3)

    def handle_shutdown(signum, frame):
        logger.info("Shutting down gracefully...")
        mqtt.stop()
        controller.shutdown_all()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    mqtt.start()
    controller.run_forever()


if __name__ == "__main__":
    main()
