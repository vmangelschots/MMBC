import pytest

from optimizers import evcc_optimizer
from optimizers.evcc_optimizer import EvccOptimizer


class Response:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


def state(*devices):
    return {"battery": {"devices": list(devices)}}


def device(name, title, action="holddischarge", controllable=True, **suggestion):
    return {
        "name": name,
        "title": title,
        "controllable": controllable,
        "suggestion": {"action": action, "charge": 0, "discharge": 0, "actionable": True, **suggestion},
    }


@pytest.fixture
def api(monkeypatch):
    """Serve the given EVCC state, or raise when it is an exception."""
    holder = {"state": None, "calls": 0}

    def get(url, timeout):
        holder["calls"] += 1
        if isinstance(holder["state"], Exception):
            raise holder["state"]
        return Response(holder["state"])

    monkeypatch.setattr(evcc_optimizer.requests, "get", get)
    return holder


def test_host_without_scheme_gets_http():
    assert EvccOptimizer("evcc.local:7070").url == "http://evcc.local:7070/api/state"


def test_reads_suggestion_of_first_controllable_battery(api):
    api["state"] = state(
        device("db:1", "Other", action="charge", controllable=False),
        device("db:14", "Combined Marstek", action="Discharge", discharge="1416.4"),
    )
    s = EvccOptimizer("evcc").get_suggestion()
    assert (s.action, s.discharge, s.actionable) == ("discharge", 1416, True)


@pytest.mark.parametrize("wanted", ["db:14", "combined marstek"])
def test_battery_is_matched_on_name_or_title(api, wanted):
    api["state"] = state(device("db:1", "First", action="charge"), device("db:14", "Combined Marstek"))
    s = EvccOptimizer("evcc", battery_name=wanted).get_suggestion()
    assert s.action == "holddischarge"


def test_unknown_battery_gives_no_suggestion(api):
    api["state"] = state(device("db:1", "First"))
    assert EvccOptimizer("evcc", battery_name="nope").get_suggestion() is None


def test_state_is_cached_for_poll_interval(api, monkeypatch):
    api["state"] = state(device("db:1", "First"))
    now = [1000.0]
    monkeypatch.setattr(evcc_optimizer.time, "time", lambda: now[0])
    opt = EvccOptimizer("evcc", poll_interval=30)
    opt.get_suggestion()
    now[0] += 10
    opt.get_suggestion()
    assert api["calls"] == 1
    now[0] += 30
    opt.get_suggestion()
    assert api["calls"] == 2


def test_last_suggestion_is_kept_until_max_age(api, monkeypatch):
    api["state"] = state(device("db:1", "First"))
    now = [1000.0]
    monkeypatch.setattr(evcc_optimizer.time, "time", lambda: now[0])
    opt = EvccOptimizer("evcc", poll_interval=30, max_age=600)
    assert opt.get_suggestion() is not None

    api["state"] = ConnectionError("EVCC down")
    now[0] += 300
    assert opt.get_suggestion() is not None
    now[0] += 301
    assert opt.get_suggestion() is None
