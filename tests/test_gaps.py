"""Situations in which an alert used to go unnoticed, each with the real
entry on faked feeds: a second alert for the home, a severity the scale does
not know, one source down while Home Assistant starts, a broken feed item."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from custom_components.swiss_public_alerts.api import AlertswissApiError, AlertswissClient
from custom_components.swiss_public_alerts.hazards import HazardsApiError

from .common import Feeds, entity_id, feed, item, refresh, setup
from .test_feeds import BOTH, _hazards, _Session
from .test_trigger_condition import _automation

STARTED = "swiss_public_alerts.home_alert_started"


async def test_a_second_alert_for_the_home_starts_too(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = feed(item("POA-1-1"))
    entry = await setup(hass, feeds)
    home = entity_id(hass, entry, "home_affected", "binary_sensor")
    calls = await _automation(hass, trigger={"trigger": STARTED, "target": {"entity_id": home}})

    feeds.alertswiss = feed(item("POA-1-1"), item("POA-2-1", severity="severe"))
    await refresh(hass, entry)
    assert len(calls) == 1

    # one ends, another begins: the count stays the same
    feeds.alertswiss = feed(item("POA-2-1", severity="severe"), item("POA-3-1"))
    await refresh(hass, entry)
    assert len(calls) == 2

    # a revision of a known alert is no new one, neither is one alert fewer
    feeds.alertswiss = feed(item("POA-2-2", severity="severe"), item("POA-3-1"))
    await refresh(hass, entry)
    feeds.alertswiss = feed(item("POA-3-1"))
    await refresh(hass, entry)
    assert len(calls) == 2

    # a second one that appears while the feed cannot be read
    feeds.alertswiss = AlertswissApiError("down")
    await refresh(hass, entry)
    feeds.alertswiss = feed(item("POA-3-1"), item("POA-4-1"))
    await refresh(hass, entry)
    assert len(calls) == 3


async def test_an_unknown_severity_is_shown_at_every_setting(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = feed(item("POA-1-1", severity="extreme"))
    entry = await setup(hass, feeds, {"minimum_severity": "severe"})
    assert hass.states.get(entity_id(hass, entry, "active_alerts")).state == "1"
    assert hass.states.get(entity_id(hass, entry, "home_affected", "binary_sensor")).state == "on"


async def test_one_source_down_at_the_start_does_not_stop_the_other(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = feed(item("POA-1-1"))
    feeds.hazards = HazardsApiError("down")
    entry = await setup(hass, feeds, BOTH)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(entity_id(hass, entry, "home_affected", "binary_sensor")).state == "on"
    assert hass.states.get(entity_id(hass, entry, "hazard_wind")).state == "unavailable"

    feeds.hazards = _hazards()
    await refresh(hass, entry)
    assert hass.states.get(entity_id(hass, entry, "hazard_wind")).state == "3"


async def test_both_sources_down_at_the_start_are_tried_again(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = AlertswissApiError("down")
    feeds.hazards = HazardsApiError("down")
    entry = await setup(hass, feeds, BOTH)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_a_broken_item_does_not_take_the_others_with_it(caplog) -> None:
    broken = item("POA-9-1", title="no object but a text")
    client = AlertswissClient(_Session({"actual.json": {"alerts": [broken, item("POA-1-1")]}}), "de")
    for _ in range(2):
        data = await client.async_fetch()
    assert [a.identifier for a in data.alerts] == ["POA-1-1"]
    assert caplog.text.count("POA-9-1") == 1  # said once, not at every refresh
