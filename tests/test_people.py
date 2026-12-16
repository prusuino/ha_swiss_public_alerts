"""Persons as places that move."""
from __future__ import annotations

import json

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from custom_components.swiss_public_alerts.const import DOMAIN
from custom_components.swiss_public_alerts.diagnostics import async_get_config_entry_diagnostics

from .common import HOME, Feeds, circle_item, entity_id, feed, item, refresh, setup
from .test_tracker import Heard

URI = (46.76970, 8.67591)  # inside the circle of circle_item()
NEAR_URI = (46.79, 8.67591)  # 2 km beside it
AWAY = (46.2, 9.5)


async def _go(hass: HomeAssistant, position: tuple[float, float] | None, state: str = "not_home") -> None:
    where = {"latitude": position[0], "longitude": position[1]} if position else {}
    hass.states.async_set("person.anna", state, {"friendly_name": "Anna", **where})
    await hass.async_block_till_done()


async def _setup(hass: HomeAssistant, feeds: Feeds, position=AWAY, **options):
    hass.config.latitude, hass.config.longitude = HOME
    await _go(hass, position)
    entry = await setup(hass, feeds, {"people": ["person.anna"], **options})
    event = entity_id(hass, entry, "place_person_anna_alert", "event")
    return entry, entity_id(hass, entry, "place_person_anna_affected", "binary_sensor"), Heard(hass, event)


async def test_travelling_into_an_alert_and_out_of_it(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = feed(circle_item("POA-1-1"))
    entry, sensor, heard = await _setup(hass, feeds)
    assert hass.states.get(sensor).name == "Alertswiss Anna affected"
    assert hass.states.get(sensor).state == "off"

    # no refresh needed: the move is enough
    await _go(hass, URI)
    assert hass.states.get(sensor).state == "on"
    [event] = heard.take()
    assert (event["event_type"], event["identifier"], event["affected"]) == ("issued", "POA-1-1", True)

    # out and in again, also over a reload: nothing new
    await _go(hass, AWAY)
    assert hass.states.get(sensor).state == "off"
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    heard.take()
    await _go(hass, URI)
    assert heard.take() == []

    # escalated while away: told on the way back in
    await _go(hass, AWAY)
    feeds.alertswiss = feed(circle_item("POA-1-2", severity="severe"))
    await refresh(hass, entry)
    assert heard.take() == []
    await _go(hass, URI)
    assert [(e["event_type"], e["previous_severity"]) for e in heard.take()] == [("escalated", "minor")]

    feeds.alertswiss = feed(circle_item("POA-1-3", allClear=True))
    await refresh(hass, entry)
    assert [e["event_type"] for e in heard.take()] == ["all_clear"]


async def test_what_ends_after_leaving_is_not_told(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = feed(circle_item("POA-1-1"), circle_item("POA-2-1"))
    entry, _, heard = await _setup(hass, feeds)
    await _go(hass, URI)
    assert len(heard.take()) == 2
    await _go(hass, AWAY)
    feeds.alertswiss = feed(circle_item("POA-1-2", allClear=True))  # and POA-2 is gone
    await refresh(hass, entry)
    await _go(hass, URI)  # into an area with an all-clear
    assert heard.take() == []


async def test_at_home_only_the_home_location_reports(hass: HomeAssistant, feeds: Feeds) -> None:
    entry, sensor, heard = await _setup(hass, feeds, AWAY)
    await _go(hass, HOME, "home")
    heard_home = Heard(hass, entity_id(hass, entry, "home_alert", "event"))
    feeds.alertswiss = feed(item("POA-1-1"))
    await refresh(hass, entry)
    assert hass.states.get(sensor).state == "on"
    assert len(heard_home.take()) == 1 and heard.take() == []
    # still inside the same area after leaving the house
    await _go(hass, (46.51, 7.51))
    assert heard.take() == []


async def test_along_the_edge(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = feed(circle_item("POA-1-1"))
    _, _, heard = await _setup(hass, feeds, nearby_km=5)
    await _go(hass, NEAR_URI)
    [event] = heard.take()
    assert event["event_type"] == "issued" and event["affected"] is False
    await _go(hass, URI)
    [event] = heard.take()
    assert event["event_type"] == "escalated" and event["affected"] is True
    await _go(hass, NEAR_URI)
    await _go(hass, URI)
    assert heard.take() == []


async def test_without_a_position(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = feed(circle_item("POA-1-1"))
    entry, sensor, heard = await _setup(hass, feeds, URI)
    await _go(hass, None)
    assert hass.states.get(sensor).state == "unavailable"
    await _go(hass, URI)
    assert hass.states.get(sensor).state == "on"
    assert heard.take() == []  # known since the setup


async def test_nothing_names_the_person_and_a_deleted_one_is_reported(hass: HomeAssistant, feeds: Feeds) -> None:
    entry, _, _ = await _setup(hass, feeds)
    assert "anna" not in json.dumps(await async_get_config_entry_diagnostics(hass, entry)).lower()
    hass.states.async_remove("person.anna")
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"zone_missing_{entry.entry_id}")
    assert issue.translation_placeholders == {"zones": "person.anna"}
    hass.config_entries.async_update_entry(entry, options={"people": []})
    await hass.async_block_till_done()
    assert "person_anna" not in str([s.entity_id for s in hass.states.async_all()])
