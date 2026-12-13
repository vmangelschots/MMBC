import time
import threading
import paho.mqtt.client as mqtt
from core.config_loader import get_config_bool, get_config_value
from core.controller import BATTERY_EVCC, BATTERY_NORMAL, OVERRIDE_MODES
import os
import json
from dotenv import load_dotenv
from utils.logger import get_logger

load_dotenv()

MQTT_HOST = get_config_value("MQTT_HOST","localhost")
MQTT_PORT = int(get_config_value("MQTT_PORT", 1883))
MQTT_TOPIC_PREFIX = get_config_value("MQTT_TOPIC_PREFIX","mmbc/virtual")

MQTT_HA_DISCOVERY = get_config_bool("MQTT_HA_DISCOVERY", True)
MQTT_USERNAME = get_config_value("MQTT_USERNAME")
MQTT_PASSWORD = get_config_value("MQTT_PASSWORD")

HA_DISCOVERY_PREFIX = "homeassistant"
DEVICE_ID = "MMBC_Combined_Battery"
DEVICE_NAME = "MMBC Combined Battery"

CONTROL_TOPIC = "mmbc/control/batterymode"
OVERRIDE_TOPIC = "mmbc/control/override"
STATUS_TOPIC = "mmbc/status/batterymode"
SELECTED_STATUS_TOPIC = "mmbc/status/selectedmode"
OVERRIDE_STATUS_TOPIC = "mmbc/status/override"

class MqttPublisher:
    def __init__(self,controller, batteries, interval=10):
        self.controller = controller
        self.batteries = batteries
        self.interval = interval
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"mmbc-pub-{os.getpid()}")
        self.client.on_connect = self.on_mqtt_connect
        self.client.on_disconnect = self.on_mqtt_disconnect
        self.client.on_message = self.on_mqtt_message
        # paho reconnects by itself while its loop runs; back off up to a minute.
        self.client.reconnect_delay_set(min_delay=1, max_delay=60)

        self.thread = threading.Thread(target=self._run, daemon=True)
        self.running = False
        self.logger = get_logger('MqttPublisher')

    MODE_LABELS = {1: "Normal", 2: "Hold", 3: "Charge", 4: "Selfcontrol", 5: "Evcc"}
    MODE_VALUES = {label.lower(): value for value, label in MODE_LABELS.items()}

    # Payloads on the override topic that mean "release the override"
    RELEASE_PAYLOADS = ("", "none", "off", "release", "normal", str(BATTERY_NORMAL))

    def _publish_mode_state(self):
        """Publish the mode MMBC runs, the one that was selected, and the override.

        The controller can refuse a mode (e.g. selfcontrol or evcc when unavailable)
        and an override can be running on top of the selected one, so always report
        the resulting state instead of what was requested.
        """
        mode_label = self.MODE_LABELS.get(self.controller.mode, "Normal")
        selected_label = self.MODE_LABELS.get(self.controller.base_mode, "Normal")
        override_label = self.MODE_LABELS.get(self.controller.override_mode, "None")

        self.client.publish(STATUS_TOPIC, mode_label, retain=True)
        self.client.publish(SELECTED_STATUS_TOPIC, selected_label, retain=True)
        self.client.publish(OVERRIDE_STATUS_TOPIC, override_label, retain=True)
        self.logger.info(f"[MQTT] Battery mode: {mode_label} (selected: {selected_label}, override: {override_label})")

    def _parse_mode(self, payload: str) -> int | None:
        if payload in self.MODE_VALUES:
            return self.MODE_VALUES[payload]
        if payload.isdigit() and int(payload) in self.MODE_LABELS:
            return int(payload)
        return None

    def on_mqtt_message(self,client, userdata, msg):
        payload = msg.payload.decode().strip().lower()
        if msg.topic == CONTROL_TOPIC:
            self._handle_mode_command(payload)
        elif msg.topic == OVERRIDE_TOPIC:
            self._handle_override_command(payload)

    def _handle_mode_command(self, payload: str):
        mode = self._parse_mode(payload)
        if mode is None:
            mode = BATTERY_NORMAL  # Default to normal if invalid
            self.logger.warning(f"[MQTT] Invalid battery mode received: {payload}. Defaulting to 'normal'.")

        self.controller.set_battery_mode(mode)
        self._publish_mode_state()

    def _handle_override_command(self, payload: str):
        """Temporary Hold/Charge from an external system, EVCC in practice.

        EVCC forces Hold while it fast-charges a car and sends Normal (`1`) when it
        is done. It does not know which mode was selected here, so that release
        returns MMBC to the selected mode instead of forcing Normal.
        """
        if payload in self.RELEASE_PAYLOADS:
            self.controller.set_override_mode(None)
            self._publish_mode_state()
            return

        mode = self._parse_mode(payload)
        if mode is None or mode not in OVERRIDE_MODES:
            self.logger.warning(f"[MQTT] Invalid battery mode override received: {payload}. Ignoring it.")
            return

        self.controller.set_override_mode(mode)
        self._publish_mode_state()

    def on_mqtt_connect(self, client, userdata, flags, reason_code, properties):
        """Runs after every (re)connect: subscriptions and discovery do not survive one."""
        if reason_code.is_failure:
            self.logger.error(f"[MQTT] Connection to {MQTT_HOST}:{MQTT_PORT} refused: {reason_code}")
            return
        self.logger.info(f"[MQTT] Connected to {MQTT_HOST}:{MQTT_PORT}")
        if MQTT_HA_DISCOVERY:
            self.publish_discovery_config()
        client.subscribe(CONTROL_TOPIC)
        client.subscribe(OVERRIDE_TOPIC)
        self._publish_mode_state()

    def on_mqtt_disconnect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            self.logger.warning(f"[MQTT] Disconnected ({reason_code}), reconnecting")

    def start(self):
        if MQTT_USERNAME and MQTT_PASSWORD:
            self.client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
        # connect_async + loop_start keeps retrying in the background, also when the
        # broker is not reachable yet at startup.
        self.client.connect_async(MQTT_HOST, MQTT_PORT, 60)
        self.client.loop_start()
        self.running = True
        self.thread.start()

    def stop(self):
        self.running = False
        self.client.loop_stop()
        self.client.disconnect()

    def publish_discovery_config(self):
        sensors = [
            {
                "name": "SoC",
                "key": "soc",
                "unit": "%",
                "device_class": "battery"
            },
            {
                "name": "Power",
                "key": "power",
                "unit": "W",
                "device_class": "power"
            },
            {
                "name": "State",
                "key": "state",
                "unit": "",
                "device_class": None,
                "combined_only": True
            },
            {
                "name": "Target Action",
                "key": "target_action",
                "unit": "",
                "device_class": None,
                "combined_only": True
            },
            {
                "name": "Target Power",
                "key": "target_power",
                "unit": "W",
                "device_class": "power",
                "combined_only": True
            },
            {
                "name": "Charged Energy",
                "key": "charged_energy",
                "unit": "kWh",
                "device_class": "energy",
                "state_class": "total_increasing"
            },
            {
                "name": "Discharged Energy",
                "key": "discharged_energy",
                "unit": "kWh",
                "device_class": "energy",
                "state_class": "total_increasing"
            }
        ]

        # Combined metrics
        for sensor in sensors:
            topic = f"{HA_DISCOVERY_PREFIX}/sensor/{DEVICE_ID}_{sensor['key']}/config"
            payload = {
                "name": f"{sensor['name']}",
                "state_topic": f"{MQTT_TOPIC_PREFIX}/{sensor['key']}",
                "unique_id": f"{DEVICE_ID}_{sensor['key']}",
                "device": {
                    "identifiers": [DEVICE_ID],
                    "name": DEVICE_NAME,
                    "manufacturer": "MMBC",
                    "model": "VirtualBattery"
                }
            }
            if sensor["unit"]:
                payload["unit_of_measurement"] = sensor["unit"]
            if sensor["device_class"]:
                payload["device_class"] = sensor["device_class"]
                payload["state_class"] = sensor.get("state_class", "measurement")

            self.client.publish(topic, json.dumps(payload), retain=True)

        # Per-battery metrics
        for index, battery in enumerate(self.batteries, start=1):
            device_id = f"MMBC_Battery_{index}"
            device_name = f"MMBC Battery {index} ({battery.name})"
            for sensor in sensors:
                if sensor.get("combined_only"):
                    continue  # these only exist for the combined battery

                topic = f"{HA_DISCOVERY_PREFIX}/sensor/{device_id}_{sensor['key']}/config"
                payload = {
                    "name": f"{device_name} {sensor['name']}",
                    "state_topic": f"{MQTT_TOPIC_PREFIX}/battery{index}/{sensor['key']}",
                    "unique_id": f"{device_id}_{sensor['key']}",
                    "device": {
                        "identifiers": [device_id],
                        "name": device_name,
                        "manufacturer": "MMBC",
                        "model": "VirtualBattery"
                    }
                }
                if sensor["unit"]:
                    payload["unit_of_measurement"] = sensor["unit"]
                if sensor["device_class"]:
                    payload["device_class"] = sensor["device_class"]
                    payload["state_class"] = sensor.get("state_class", "measurement")

                self.client.publish(topic, json.dumps(payload), retain=True)

        # Battery mode switch
        switch_payload = {
            "name": "MMBC Battery Mode",
            "unique_id": "mmbc_batterymode_select",
            "state_topic": STATUS_TOPIC,
            "command_topic": CONTROL_TOPIC,
            "options": ["Normal", "Hold", "Charge"]
                       + (["Selfcontrol"] if self.controller.self_control_available else [])
                       + (["Evcc"] if self.controller.evcc_available else []),
            "icon": "mdi:battery-settings",
            "device": {
                "identifiers": [DEVICE_ID],
                "name": DEVICE_NAME,
                "manufacturer": "MMBC",
                "model": "VirtualBattery"
            }
        }
        self.client.publish(
            f"{HA_DISCOVERY_PREFIX}/select/mmbc_batterymode/config",
            json.dumps(switch_payload),
            retain=True
        )

        # The select above shows the mode that is running, which can be an override.
        # These two show where it comes from.
        mode_sensors = [
            {
                "name": "Selected Battery Mode",
                "key": "selectedmode",
                "state_topic": SELECTED_STATUS_TOPIC,
                "icon": "mdi:battery-heart-variant"
            },
            {
                "name": "Battery Mode Override",
                "key": "modeoverride",
                "state_topic": OVERRIDE_STATUS_TOPIC,
                "icon": "mdi:battery-lock"
            }
        ]
        for sensor in mode_sensors:
            payload = {
                "name": sensor["name"],
                "state_topic": sensor["state_topic"],
                "unique_id": f"{DEVICE_ID}_{sensor['key']}",
                "icon": sensor["icon"],
                "entity_category": "diagnostic",
                "device": {
                    "identifiers": [DEVICE_ID],
                    "name": DEVICE_NAME,
                    "manufacturer": "MMBC",
                    "model": "VirtualBattery"
                }
            }
            self.client.publish(
                f"{HA_DISCOVERY_PREFIX}/sensor/{DEVICE_ID}_{sensor['key']}/config",
                json.dumps(payload),
                retain=True
            )

        self.publish_evcc_discovery_config()

    def publish_evcc_discovery_config(self):
        """Discovery configs for what the EVCC optimizer is asking for.

        These belong to the same device as the other combined metrics, they are only
        grouped by their "EVCC" name prefix.
        """
        if not self.controller.evcc_available:
            return

        device = {
            "identifiers": [DEVICE_ID],
            "name": DEVICE_NAME,
            "manufacturer": "MMBC",
            "model": "VirtualBattery"
        }

        sensors = [
            {"name": "EVCC Suggested Action", "key": "action", "unit": "", "device_class": None},
            {"name": "EVCC Suggested Charge", "key": "charge", "unit": "W", "device_class": "power"},
            {"name": "EVCC Suggested Discharge", "key": "discharge", "unit": "W", "device_class": "power"},
        ]
        for sensor in sensors:
            payload = {
                "name": sensor["name"],
                "state_topic": f"{MQTT_TOPIC_PREFIX}/evcc/{sensor['key']}",
                "unique_id": f"{DEVICE_ID}_evcc_{sensor['key']}",
                "device": device
            }
            if sensor["unit"]:
                payload["unit_of_measurement"] = sensor["unit"]
            if sensor["device_class"]:
                payload["device_class"] = sensor["device_class"]
                payload["state_class"] = "measurement"

            self.client.publish(
                f"{HA_DISCOVERY_PREFIX}/sensor/{DEVICE_ID}_evcc_{sensor['key']}/config",
                json.dumps(payload),
                retain=True
            )

        binary_sensors = [
            {"name": "EVCC Actionable", "key": "actionable", "icon": "mdi:check-decagram"},
            {"name": "EVCC Following", "key": "following", "icon": "mdi:link-variant"},
        ]
        for sensor in binary_sensors:
            payload = {
                "name": sensor["name"],
                "state_topic": f"{MQTT_TOPIC_PREFIX}/evcc/{sensor['key']}",
                "unique_id": f"{DEVICE_ID}_evcc_{sensor['key']}",
                "payload_on": "ON",
                "payload_off": "OFF",
                "icon": sensor["icon"],
                "device": device
            }
            self.client.publish(
                f"{HA_DISCOVERY_PREFIX}/binary_sensor/{DEVICE_ID}_evcc_{sensor['key']}/config",
                json.dumps(payload),
                retain=True
            )

    def _publish_evcc_state(self):
        """Publish what EVCC asks for, and whether MMBC is acting on it.

        The suggestion is published whenever an EVCC host is configured, also outside
        Evcc mode, so you can watch what the optimizer would do before switching to it.
        """
        if not self.controller.evcc_available:
            return

        prefix = f"{MQTT_TOPIC_PREFIX}/evcc"
        suggestion = self.controller.optimizer.get_suggestion()

        if suggestion is None:
            self.client.publish(f"{prefix}/action", "unavailable")
            self.client.publish(f"{prefix}/charge", 0)
            self.client.publish(f"{prefix}/discharge", 0)
            self.client.publish(f"{prefix}/actionable", "OFF")
            self.client.publish(f"{prefix}/following", "OFF")
            return

        following = self.controller.mode == BATTERY_EVCC and suggestion.actionable
        self.client.publish(f"{prefix}/action", suggestion.action)
        self.client.publish(f"{prefix}/charge", suggestion.charge)
        self.client.publish(f"{prefix}/discharge", suggestion.discharge)
        self.client.publish(f"{prefix}/actionable", "ON" if suggestion.actionable else "OFF")
        self.client.publish(f"{prefix}/following", "ON" if following else "OFF")

    def _run(self):
        while self.running:
            try:
                total_power = 0
                total_soc = 0
                count = 0
                total_charged = 0
                total_discharged = 0
                index = 0
                for battery in self.batteries:
                    index += 1
                    soc = battery.get_soc()
                    power = battery.get_current_wattage()
                    charged = battery.get_total_charged_kwh()
                    discharged = battery.get_total_discharged_kwh()
                    total_soc += soc
                    total_power += power
                    total_charged += charged
                    total_discharged += discharged
                    count += 1
                    self.client.publish(f"{MQTT_TOPIC_PREFIX}/battery{index}/soc", soc)
                    self.client.publish(f"{MQTT_TOPIC_PREFIX}/battery{index}/power", power)
                    self.client.publish(f"{MQTT_TOPIC_PREFIX}/battery{index}/charged_energy", round(charged, 3))
                    self.client.publish(f"{MQTT_TOPIC_PREFIX}/battery{index}/discharged_energy", round(discharged, 3))

                avg_soc = round(total_soc / count, 2) if count else 0
                state = "idle"
                if total_power > 100:
                    state = "discharging"
                elif total_power < -100:
                    state = "charging"

                # What the controller last asked for, using the same sign convention
                # as `power`: positive = discharging, negative = charging.
                target_action = self.controller.last_action
                target_power = self.controller.last_action_power
                if target_action == "charge":
                    target_power = -target_power
                elif target_action != "discharge":
                    target_power = 0

                self.client.publish(f"{MQTT_TOPIC_PREFIX}/soc", avg_soc)
                self.client.publish(f"{MQTT_TOPIC_PREFIX}/power", total_power)
                self.client.publish(f"{MQTT_TOPIC_PREFIX}/state", state)
                self.client.publish(f"{MQTT_TOPIC_PREFIX}/charged_energy", round(total_charged, 3))
                self.client.publish(f"{MQTT_TOPIC_PREFIX}/discharged_energy", round(total_discharged, 3))
                self.client.publish(f"{MQTT_TOPIC_PREFIX}/target_action", target_action)
                self.client.publish(f"{MQTT_TOPIC_PREFIX}/target_power", target_power)
                self._publish_evcc_state()

            except Exception as e:
                self.logger.error(f"[MQTT] Error during publish: {e}")

            time.sleep(self.interval)
