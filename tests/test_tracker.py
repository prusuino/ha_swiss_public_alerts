"""The events of single alerts, the additional places (zones), and the danger
level trigger: the real entry on faked feeds."""
from __future__ import annotations

import json
from datetime import timedelta

from homeassistant.core import CoreState, HomeAssistant
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_capture_events, async_fire_time_changed

from custom_components.swiss_public_alerts.api import AlertswissApiError, alert_key
from custom_components.swiss_public_alerts.const import DOMAIN
from custom_components.swiss_public_alerts.diagnostics import async_get_config_entry_diagnostics
from custom_components.swiss_public_alerts.hazards import HazardsApiError

from .common import HOME, SQUARE, Feeds, circle_item, entity_id, feed, item, refresh, setup
from .test_feeds import BOTH, _hazards
from .test_trigger_condition import _automation


class Heard:
    """The events of one event entity, in order."""

    def __init__(self, hass: HomeAssistant, eid: str) -> None:
        self._eid = eid
        self._changes = async_capture_events(hass, "state_changed")

    def take(self) -> list:
        states = [c.data["new_state"] for c in self._changes if c.data["entity_id"] == self._eid]
        self._changes.clear()
        return [s.attributes for s in states if s is not None and s.attributes.get("event_type")]


async def _setup(hass, feeds, *args):
    entry = await setup(hass, feeds, *args)
    eid = entity_id(hass, entry, "home_alert", "event")
    return entry, eid, Heard(hass, eid)


def test_alert_key():
    assert alert_key("POA-1230374063-4") == alert_key("POA-1230374063-5") == "POA-1230374063"
    assert alert_key("POA-1") == "POA-1" and alert_key("something-else-2") == "something-else-2"


async def test_the_life_of_an_alert(hass: HomeAssistant, feeds: Feeds) -> None:
    entry, eid, heard = await _setup(hass, feeds)
    assert hass.states.get(eid).state == "unknown"

    feeds.alertswiss = feed(item("POA-1-1", severity="minor"), circle_item())
    await refresh(hass, entry)
    [event] = heard.take()
    assert event["event_type"] == "issued" and event["title"] == "Hochwasser Aare"
    assert event["instructions"] == ["Keller meiden."] and event["hazard"] == "Hochwasser"
    assert event["previous_severity"] is None

    await refresh(hass, entry)
    assert heard.take() == []

    feeds.alertswiss = feed(item("POA-1-2", severity="severe"))
    await refresh(hass, entry)
    [event] = heard.take()
    assert (event["event_type"], event["previous_severity"], event["severity"]) == ("escalated", "minor", "severe")

    feeds.alertswiss = feed(item("POA-1-3", severity="moderate"))
    await refresh(hass, entry)
    [event] = heard.take()
    assert event["event_type"] == "updated" and event["identifier"] == "POA-1-3"

    # the all-clear comes with the authority's text, whatever area it names
    clear = item("POA-1-4", allClear=True, areas=circle_item()["areas"], description={"description": "Der Pegel sinkt."})
    feeds.alertswiss = feed(clear)
    await refresh(hass, entry)
    [event] = heard.take()
    assert event["event_type"] == "all_clear" and event["description"] == "Der Pegel sinkt."

    # it stays in the feed for a while and then goes: nothing more to say
    await refresh(hass, entry)
    feeds.alertswiss = feed()
    await refresh(hass, entry)
    assert heard.take() == []


async def test_an_alert_that_vanishes_and_one_that_comes_back(hass: HomeAssistant, feeds: Feeds) -> None:
    entry, _, heard = await _setup(hass, feeds)
    feeds.alertswiss = feed(item("POA-1-1"), item("POA-2-1"))
    await refresh(hass, entry)
    assert [e["event_type"] for e in heard.take()] == ["issued", "issued"]
    feeds.alertswiss = feed(item("POA-2-1"))
    await refresh(hass, entry)
    [event] = heard.take()
    assert event["event_type"] == "ended" and event["title"] == "Hochwasser Aare" and "description" not in event

    feeds.alertswiss = feed(item("POA-2-2", allClear=True))
    await refresh(hass, entry)
    feeds.alertswiss = feed(item("POA-2-3"))
    await refresh(hass, entry)
    assert [e["event_type"] for e in heard.take()] == ["all_clear", "issued"]


async def test_all_clears_of_alerts_not_known_here(hass: HomeAssistant, feeds: Feeds) -> None:
    entry, _, heard = await _setup(hass, feeds)
    feeds.alertswiss = feed(circle_item("POA-7-1", allClear=True), item("POA-8-1", allClear=True))
    await refresh(hass, entry)
    assert [e["identifier"] for e in heard.take()] == ["POA-8-1"]


async def test_two_alerts_that_share_a_number_are_kept_apart(hass: HomeAssistant, feeds: Feeds) -> None:
    entry, _, heard = await _setup(hass, feeds)
    feeds.alertswiss = feed(item("POA-1-1"), item("POA-1-2"))
    await refresh(hass, entry)
    assert len(heard.take()) == 2


async def test_an_outage_and_a_reload_repeat_nothing_and_lose_nothing(hass: HomeAssistant, feeds: Feeds) -> None:
    entry, eid, heard = await _setup(hass, feeds)
    feeds.alertswiss = feed(item("POA-1-1"))
    await refresh(hass, entry)
    heard.take()
    before = hass.states.get(eid).state

    feeds.alertswiss = AlertswissApiError("down")
    await refresh(hass, entry)
    assert hass.states.get(eid).state == before  # what happened last stays true
    feeds.alertswiss = feed(item("POA-1-1"), item("POA-2-1"))
    await refresh(hass, entry)
    assert [e["identifier"] for e in heard.take()] == ["POA-2-1"]

    assert await hass.config_entries.async_unload(entry.entry_id)
    feeds.alertswiss = feed(item("POA-1-1"), item("POA-3-1"))
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    events = {(e["event_type"], e["identifier"]) for e in heard.take() if e.get("event_type") and not e.get("restored")}
    assert ("issued", "POA-3-1") in events and ("ended", "POA-2-1") in events
    assert ("issued", "POA-1-1") not in events


async def test_events_wait_until_automations_listen(hass: HomeAssistant, feeds: Feeds) -> None:
    hass.set_state(CoreState.starting)
    feeds.alertswiss = feed()
    entry, _, heard = await _setup(hass, feeds)
    feeds.alertswiss = feed(item("POA-1-1"))
    await refresh(hass, entry)
    assert heard.take() == []
    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
    await hass.async_block_till_done()
    assert heard.take() == []  # the first look ever only remembers what is there

    # a restart later on: the alert published meanwhile is announced, after a moment
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.set_state(CoreState.starting)
    feeds.alertswiss = feed(item("POA-1-1"), item("POA-2-1"))
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert heard.take() == []
    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()
    assert heard.take() == []
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
    await hass.async_block_till_done()
    assert [e["identifier"] for e in heard.take()] == ["POA-2-1"]


async def test_another_minimum_severity_is_no_event(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = feed(item("POA-1-1", severity="minor"))
    entry, _, heard = await _setup(hass, feeds, {"minimum_severity": "severe"})
    hass.config_entries.async_update_entry(entry, options={"minimum_severity": "minor"})
    await hass.async_block_till_done()
    await refresh(hass, entry)
    assert hass.states.get(entity_id(hass, entry, "home_affected", "binary_sensor")).state == "on"
    assert heard.take() == []


async def test_removing_the_entry_removes_the_stored_alerts(hass: HomeAssistant, feeds: Feeds, hass_storage) -> None:
    entry, _, _ = await _setup(hass, feeds)
    key = f"{DOMAIN}.{entry.entry_id}"
    assert hass_storage[key]["data"]["places"] == {"home": {}}
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage


# ---- more places ------------------------------------------------------------

FAR = {"name": "Chalet", "latitude": 46.7697, "longitude": 8.67591, "radius": 100}


async def _zones(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "zone", {"zone": [FAR]})
    await hass.async_block_till_done()


async def test_a_zone_gets_its_own_sensor_and_events(hass: HomeAssistant, feeds: Feeds) -> None:
    await _zones(hass)
    entry = await setup(hass, feeds, {"places": ["zone.chalet"]})
    chalet = entity_id(hass, entry, "place_chalet_affected", "binary_sensor")
    event = entity_id(hass, entry, "place_chalet_alert", "event")
    assert hass.states.get(chalet).name == "Alertswiss Chalet affected"
    assert hass.states.get(event).name == "Alertswiss Alert for Chalet"
    heard_home = Heard(hass, entity_id(hass, entry, "home_alert", "event"))
    heard = Heard(hass, event)
    feeds.alertswiss = feed(circle_item("POA-5-1"))
    await refresh(hass, entry)
    assert hass.states.get(chalet).state == "on"
    assert hass.states.get(entity_id(hass, entry, "home_affected", "binary_sensor")).state == "off"
    assert [e["identifier"] for e in heard.take()] == ["POA-5-1"]
    assert heard_home.take() == []

    # nothing in the diagnostics names the zone
    diag = json.dumps(await async_get_config_entry_diagnostics(hass, entry))
    assert "chalet" not in diag.lower()

    # no longer chosen: its entities go, the others stay
    hass.config_entries.async_update_entry(entry, options={"places": []})
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    assert registry.async_get(chalet) is None and registry.async_get(event) is None
    assert entity_id(hass, entry, "home_affected", "binary_sensor")


async def test_a_deleted_zone_is_reported_and_keeps_its_entities(hass: HomeAssistant, feeds: Feeds) -> None:
    await _zones(hass)
    entry = await setup(hass, feeds, {"places": ["zone.chalet"]})
    chalet = entity_id(hass, entry, "place_chalet_affected", "binary_sensor")
    hass.states.async_remove("zone.chalet")
    await refresh(hass, entry)
    assert hass.states.get(chalet).state == "unavailable"
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"zone_missing_{entry.entry_id}")
    assert issue.translation_placeholders == {"zones": "zone.chalet"}
    assert er.async_get(hass).async_get(chalet) is not None


# ---- danger levels ----------------------------------------------------------


async def test_hazard_level_reached(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.hazards = _hazards(2)
    entry = await setup(hass, feeds, BOTH)
    wind, count = entity_id(hass, entry, "hazard_wind"), entity_id(hass, entry, "active_alerts")
    calls = await _automation(hass, trigger={
        "trigger": "swiss_public_alerts.hazard_level_reached",
        "target": {"entity_id": [wind, count]},
        "options": {"level": 4},
    })
    feeds.hazards = _hazards(3)
    feeds.alertswiss = feed(*(item(f"POA-{n}-1") for n in range(5)))  # a count of 5 is no level
    await refresh(hass, entry)
    assert len(calls) == 0
    feeds.hazards = _hazards(4)
    await refresh(hass, entry)
    assert len(calls) == 1
    feeds.hazards = _hazards(5)  # already reached
    await refresh(hass, entry)
    feeds.hazards = HazardsApiError("down")
    await refresh(hass, entry)
    feeds.hazards = _hazards(4)  # as before the outage
    await refresh(hass, entry)
    assert len(calls) == 1
    feeds.hazards = _hazards(2)
    await refresh(hass, entry)
    feeds.hazards = HazardsApiError("down")
    await refresh(hass, entry)
    feeds.hazards = _hazards(4)  # risen during the outage
    await refresh(hass, entry)
    assert len(calls) == 2


async def test_alert_count_increased_leaves_the_danger_levels_alone(hass: HomeAssistant, feeds: Feeds) -> None:
    """A target that expands to every sensor (a device, an area, a label)
    only counts alerts: a danger level or the feed's age going up is no new alert."""
    feeds.hazards = _hazards(1)
    entry = await setup(hass, feeds, BOTH)
    registry = er.async_get(hass)
    heartbeat = entity_id(hass, entry, "heartbeat_age")
    registry.async_update_entity(heartbeat, disabled_by=None)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    sensors = [e.entity_id for e in er.async_entries_for_config_entry(registry, entry.entry_id) if e.domain == "sensor"]
    assert {entity_id(hass, entry, s) for s in ("hazard_wind", "highest_hazard", "heartbeat_age", "active_alerts", "home_alerts")} <= set(sensors)
    calls = await _automation(hass, trigger={"trigger": "swiss_public_alerts.alert_count_increased", "target": {"entity_id": sensors}})
    feeds.hazards = _hazards(2)
    feeds.alertswiss = feed(heartbeat=900.0)  # the feed's heartbeat grows older
    await refresh(hass, entry)
    assert hass.states.get(entity_id(hass, entry, "hazard_wind")).state == "2"
    assert float(hass.states.get(heartbeat).state) == 900.0
    assert len(calls) == 0
    feeds.alertswiss = feed(circle_item(), heartbeat=900.0)  # an alert elsewhere: the active count goes up
    await refresh(hass, entry)
    assert len(calls) == 1
    feeds.alertswiss = feed(circle_item(), item("POA-HOME"), heartbeat=900.0)  # both counts go up
    await refresh(hass, entry)
    assert len(calls) == 3
