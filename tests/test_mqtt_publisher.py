from unittest.mock import MagicMock

import pytest

from core.controller import BATTERY_CHARGE, BATTERY_HOLD, BATTERY_NORMAL, BATTERY_SELFCONTROL, Controller
from core.mqtt_publisher import OVERRIDE_STATUS_TOPIC, SELECTED_STATUS_TOPIC, STATUS_TOPIC, MqttPublisher


class Message:
    def __init__(self, topic, payload):
        self.topic = topic
        self.payload = payload.encode()


@pytest.fixture
def publisher(batteries):
    controller = Controller(meter=None, batteries=batteries, initial_mode=BATTERY_SELFCONTROL)
    pub = MqttPublisher(controller, batteries)
    pub.client = MagicMock()
    return pub


def send(pub, topic, payload):
    pub.on_mqtt_message(None, None, Message(topic, payload))


def published(pub):
    return {c.args[0]: c.args[1] for c in pub.client.publish.call_args_list}


@pytest.mark.parametrize(("payload", "mode"), [("Hold", BATTERY_HOLD), (" charge ", BATTERY_CHARGE), ("2", BATTERY_HOLD)])
def test_mode_command_accepts_labels_and_numbers(publisher, payload, mode):
    send(publisher, "mmbc/control/batterymode", payload)
    assert publisher.controller.base_mode == mode


def test_invalid_mode_command_selects_normal(publisher):
    send(publisher, "mmbc/control/batterymode", "turbo")
    assert publisher.controller.mode == BATTERY_NORMAL


def test_override_command_publishes_resulting_state(publisher):
    send(publisher, "mmbc/control/override", "hold")
    assert published(publisher) == {
        STATUS_TOPIC: "Hold",
        SELECTED_STATUS_TOPIC: "Selfcontrol",
        OVERRIDE_STATUS_TOPIC: "Hold",
    }


@pytest.mark.parametrize("payload", ["", "none", "off", "release", "Normal", "1"])
def test_override_release_returns_to_selected_mode(publisher, payload):
    send(publisher, "mmbc/control/override", "charge")
    send(publisher, "mmbc/control/override", payload)
    assert publisher.controller.override_mode is None
    assert publisher.controller.mode == BATTERY_SELFCONTROL


@pytest.mark.parametrize("payload", ["selfcontrol", "evcc", "5", "turbo"])
def test_invalid_override_is_ignored(publisher, payload):
    send(publisher, "mmbc/control/override", "hold")
    send(publisher, "mmbc/control/override", payload)
    assert publisher.controller.override_mode == BATTERY_HOLD


def test_connect_subscribes_again(publisher):
    reason = MagicMock(is_failure=False)
    publisher.on_mqtt_connect(publisher.client, None, None, reason, None)
    topics = [c.args[0] for c in publisher.client.subscribe.call_args_list]
    assert topics == ["mmbc/control/batterymode", "mmbc/control/override"]
