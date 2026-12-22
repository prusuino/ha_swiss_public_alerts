"""An answer that arrives but cannot be read, or that nobody updates any
more, is no all-clear: the client on a faked web session, and the entry."""
from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from custom_components.swiss_public_alerts.api import AlertswissApiError, AlertswissClient
from custom_components.swiss_public_alerts.const import DOMAIN

from .common import SQUARE, Feeds, entity_id, feed, item, refresh, setup
from .test_feeds import _Session

# The fixture `feeds` replaces the method on the class.
FETCH = AlertswissClient.async_fetch

BROKEN = {"instructions": 5}


class Source:
    """A client whose feed answers with the given items."""

    def __init__(self) -> None:
        self.client = AlertswissClient(None, "de")

    async def __call__(self, *items, **raw):
        self.client._session = _Session({"actual.json": {"alerts": list(items), **raw}})
        return await FETCH(self.client)


async def test_an_unreadable_revision_keeps_the_version_before() -> None:
    source = Source()
    await source(item("POA-1-1"), item("POA-2-1"))
    for _ in range(2):  # not only for one refresh
        data = await source(item("POA-1-2", **BROKEN), item("POA-2-1"))
        assert [a.identifier for a in data.alerts] == ["POA-1-1", "POA-2-1"]
        assert data.unreadable == ()
    data = await source(item("POA-1-2", **BROKEN))  # the only one left
    assert [a.identifier for a in data.alerts] == ["POA-1-1"]
    data = await source(item("POA-1-3"))
    assert [a.identifier for a in data.alerts] == ["POA-1-3"]
    assert (await source()).alerts == ()  # gone from the feed: over


async def test_a_feed_nothing_of_which_can_be_read_is_an_error() -> None:
    source = Source()
    with pytest.raises(AlertswissApiError):
        await source(item("POA-1-1", **BROKEN), "garbage", {"title": "no id"})
    with pytest.raises(AlertswissApiError):
        await FETCH(AlertswissClient(_Session({"actual.json": {"alerts": {"0": item()}}}), "de"))
    # next to readable ones, or test alerts, they are named
    data = await source(item("POA-1-1", **BROKEN), "garbage", item("POA-2-1"))
    assert [a.identifier for a in data.alerts] == ["POA-2-1"] and data.unreadable == ("POA-1-1", "?")
    assert (await source({"testAlert": True})).alerts == ()


async def test_bare_texts_are_read_and_a_lost_area_is_an_error() -> None:
    source = Source()
    (alert,) = (await source(item("POA-1-1", title="Hochwasser", description="Text", contact=117, areas=[{"description": "Bern", "polygons": [{"coordinates": SQUARE}]}]))).alerts
    assert (alert.title, alert.description, alert.contact, alert.area_descriptions) == ("Hochwasser", "Text", "", ("Bern",))
    assert alert.covers(46.5, 7.5)
    # without its area the alert would concern nobody: keep the one before
    (alert,) = (await source(item("POA-1-2", areas=[{"polygons": [{"coordinates": "46.0,7.0 47.0,8.0"}]}]))).alerts
    assert alert.identifier == "POA-1-1" and alert.covers(46.5, 7.5)


def _events(hass: HomeAssistant, entity: str) -> list[str]:
    heard: list[str] = []
    hass.bus.async_listen("state_changed", lambda e: heard.append(e.data["new_state"].attributes.get("event_type")) if e.data["entity_id"] == entity else None)
    return heard


async def test_an_active_alarm_does_not_end_because_it_cannot_be_read(hass: HomeAssistant, feeds: Feeds) -> None:
    source = Source()
    feeds.alertswiss = await source(item("POA-1-1", severity="severe"))
    entry = await setup(hass, feeds)
    home = entity_id(hass, entry, "home_affected", "binary_sensor")
    heard = _events(hass, entity_id(hass, entry, "home_alert", "event"))

    feeds.alertswiss = await source(item("POA-1-2", severity="severe", **BROKEN), item("POA-9-1", nationWide=False, areas=[]))
    await refresh(hass, entry)
    assert hass.states.get(home).state == "on"

    # after a restart the version before is not known any more
    source = Source()
    feeds.alertswiss = await source(item("POA-1-2", severity="severe", **BROKEN), item("POA-9-1", areas=[]))
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert "ended" not in heard
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"alert_unreadable_{entry.entry_id}")
    assert issue.translation_placeholders == {"alerts": "POA-1-2", "website": "www.alert.swiss"}

    # readable again: the same alert, revised, and then its real end
    feeds.alertswiss = await source(item("POA-1-3", severity="severe"))
    await refresh(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"alert_unreadable_{entry.entry_id}") is None
    assert "issued" not in heard and heard[-1] == "updated"
    feeds.alertswiss = await source()
    await refresh(hass, entry)
    assert heard[-1] == "ended"


async def test_a_feed_nobody_updates_raises_a_notice(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = feed(item("POA-1-1"), heartbeat=1700)
    entry = await setup(hass, feeds)
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, f"feed_stale_{entry.entry_id}") is None
    feeds.alertswiss = feed(item("POA-1-1"), heartbeat=1900)
    await refresh(hass, entry)
    assert issues.async_get_issue(DOMAIN, f"feed_stale_{entry.entry_id}")
    assert hass.states.get(entity_id(hass, entry, "home_affected", "binary_sensor")).state == "on"  # what is known stays
    feeds.alertswiss = feed(item("POA-1-1"), heartbeat=None)
    await refresh(hass, entry)
    assert issues.async_get_issue(DOMAIN, f"feed_stale_{entry.entry_id}") is None
