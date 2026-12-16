"""Alerts that end near a place: the distance to an area, the option, and the
events of such alerts."""
from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant

from .common import HOLE, HOME, SQUARE, Feeds, circle_item, entity_id, feed, item, parse, refresh
from .test_blueprints import _use
from .test_tracker import _setup

# 7.65 km east of the test home; with a radius of 3 km it ends 4.65 km away.
EAST = ("46.5", "7.6")


def _east(identifier: str, radius: str = "3", **changes) -> dict:
    return circle_item(identifier, *EAST, radius, **changes)


def _areas(polygon: list, *holes: list) -> list:
    return [{"polygons": [{"coordinates": polygon, "excludes": [{"coordinates": h} for h in holes]}]}]


def test_distance_to_the_edge_of_an_area() -> None:
    square = parse(item())
    assert square.area_distance_km(*HOME) == 0
    # beside an edge, and beyond a corner
    assert square.area_distance_km(46.5, 8.1) == pytest.approx(7.65, abs=0.01)
    assert square.area_distance_km(47.1, 7.5) == pytest.approx(11.12, abs=0.01)
    assert square.area_distance_km(47.1, 8.1) == pytest.approx(13.47, abs=0.05)
    assert parse(_east("POA-1")).area_distance_km(*HOME) == pytest.approx(4.65, abs=0.02)
    assert parse(item(nationWide=True, areas=[])).area_distance_km(*HOME) == 0
    assert parse(item(areas=[])).area_distance_km(*HOME) is None


def test_distance_out_of_a_cut_out_zone() -> None:
    alert = parse(item(areas=_areas(SQUARE, HOLE)))
    assert not alert.covers(*HOME)
    assert alert.area_distance_km(*HOME) == pytest.approx(7.65, abs=0.01)


async def test_off_by_default(hass: HomeAssistant, feeds: Feeds) -> None:
    entry, _, heard = await _setup(hass, feeds)
    feeds.alertswiss = feed(_east("POA-1-1"))
    await refresh(hass, entry)
    assert heard.take() == []


async def test_the_life_of_an_alert_nearby(hass: HomeAssistant, feeds: Feeds) -> None:
    entry, _, heard = await _setup(hass, feeds, {"nearby_km": 5})
    affected = entity_id(hass, entry, "home_affected", "binary_sensor")

    feeds.alertswiss = feed(_east("POA-1-1"), _east("POA-2-1", radius="2"))  # the second ends 5.65 km away
    await refresh(hass, entry)
    [event] = heard.take()
    assert (event["event_type"], event["identifier"]) == ("issued", "POA-1-1")
    assert event["affected"] is False and event["area_distance_km"] == pytest.approx(4.7, abs=0.06)
    assert hass.states.get(affected).state == "off"

    # extended over the home: the same severity, but it got serious here
    feeds.alertswiss = feed(_east("POA-1-2", radius="9"))
    await refresh(hass, entry)
    [event] = heard.take()
    assert event["event_type"] == "escalated" and event["affected"] is True and event["area_distance_km"] == 0
    assert hass.states.get(affected).state == "on"

    feeds.alertswiss = feed(_east("POA-1-3"))
    await refresh(hass, entry)
    [event] = heard.take()
    assert event["event_type"] == "updated" and event["affected"] is False

    feeds.alertswiss = feed()
    await refresh(hass, entry)
    [event] = heard.take()
    assert event["event_type"] == "ended" and event["affected"] is False


async def test_all_clear_nearby(hass: HomeAssistant, feeds: Feeds) -> None:
    entry, _, heard = await _setup(hass, feeds, {"nearby_km": 5})
    feeds.alertswiss = feed(_east("POA-1-1", allClear=True), _east("POA-2-1", radius="2", allClear=True))
    await refresh(hass, entry)
    assert [(e["event_type"], e["identifier"]) for e in heard.take()] == [("all_clear", "POA-1-1")]


async def test_just_outside_is_never_told_as_inside(hass: HomeAssistant, feeds: Feeds) -> None:
    entry, _, heard = await _setup(hass, feeds, {"nearby_km": 1})
    feeds.alertswiss = feed(_east("POA-1-1", radius="7.64"))
    await refresh(hass, entry)
    [event] = heard.take()
    assert event["affected"] is False and event["area_distance_km"] == 0.1


async def test_another_distance_is_no_event(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = feed(_east("POA-1-1"))
    entry, _, heard = await _setup(hass, feeds)
    hass.config_entries.async_update_entry(entry, options={"nearby_km": 5})
    await hass.async_block_till_done()
    await refresh(hass, entry)
    assert heard.take() == []
    feeds.alertswiss = feed(_east("POA-1-1", severity="severe"))
    await refresh(hass, entry)
    assert [e["event_type"] for e in heard.take()] == ["escalated"]


async def test_alerts_stored_by_an_older_version(hass: HomeAssistant, feeds: Feeds, hass_storage) -> None:
    entry, eid, heard = await _setup(hass, feeds)
    feeds.alertswiss = feed(item("POA-1-1"))
    await refresh(hass, entry)
    [event] = heard.take()
    assert event["affected"] is True
    told = hass.states.get(eid).state  # when the last event was
    stored = hass_storage[f"swiss_public_alerts.{entry.entry_id}"]["data"]
    stored.pop("nearby_km")
    stored["places"]["home"]["POA-1"].pop("affected")
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await refresh(hass, entry)
    assert hass.states.get(eid).state == told
    heard.take()
    feeds.alertswiss = feed(item("POA-1-1"), item("POA-2-1"))
    await refresh(hass, entry)
    assert [e["identifier"] for e in heard.take()] == ["POA-2-1"]


async def test_the_blueprint_names_the_distance(hass: HomeAssistant, feeds: Feeds) -> None:
    entry, eid, _ = await _setup(hass, feeds, {"nearby_km": 5})
    sent = await _use(hass, "alert_notification.yaml", {"alert_event": [eid]})
    feeds.alertswiss = feed(_east("POA-1-1"), item("POA-2-1"))
    await refresh(hass, entry)
    assert sorted(c.data["title"] for c in sent) == ["⚠️ Bristenstrasse gesperrt (4.7 km)", "⚠️ Hochwasser Aare"]
