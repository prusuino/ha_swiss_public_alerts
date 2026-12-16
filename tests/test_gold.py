"""What existing users rely on and what the translation files carry: the
entity ids and unique ids, the entity that is off for new installations, the
icons in icons.json and the translated error messages."""
from __future__ import annotations

import json
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.swiss_public_alerts.api import AlertswissApiError
from custom_components.swiss_public_alerts.const import DOMAIN, EVENT_TYPES, HAZARD_TYPES
from custom_components.swiss_public_alerts.hazards import HazardsApiError

from .common import DATA, HOME, Feeds, entity_id, feed, item, refresh, setup
from .test_feeds import BOTH, _hazards

COMPONENT = Path(__file__).parent.parent / "custom_components" / DOMAIN

# unique id suffix -> entity id on an English instance, as documented in the README
ALERTSWISS_IDS = {
    "active_alerts": "sensor.alertswiss_active_alerts_switzerland",
    "home_alerts": "sensor.alertswiss_alerts_for_home_location",
    "heartbeat_age": "sensor.alertswiss_feed_heartbeat_age",
    "home_affected": "binary_sensor.alertswiss_home_location_affected",
    "home_alert": "event.alertswiss_alert_for_the_home_location",
}
HAZARD_IDS = {
    "hazard_wind": "sensor.naturgefahrenportal_wind_danger_level",
    "hazard_thunderstorm": "sensor.naturgefahrenportal_thunderstorm_danger_level",
    "hazard_rain": "sensor.naturgefahrenportal_rain_danger_level",
    "hazard_snow": "sensor.naturgefahrenportal_snow_danger_level",
    "hazard_slippery_roads": "sensor.naturgefahrenportal_slippery_roads_danger_level",
    "hazard_heat_wave": "sensor.naturgefahrenportal_heat_wave_danger_level",
    "hazard_frost": "sensor.naturgefahrenportal_frost_danger_level",
    "hazard_forestfire": "sensor.naturgefahrenportal_forest_fire_danger_level",
    "hazard_flood": "sensor.naturgefahrenportal_flood_danger_level",
    "hazard_avalanches": "sensor.naturgefahrenportal_avalanche_danger_level",
    "hazard_drought": "sensor.naturgefahrenportal_drought_danger_level",
    "hazard_earthquake": "sensor.naturgefahrenportal_earthquake_danger_level",
    "highest_hazard": "sensor.naturgefahrenportal_highest_danger_level",
}
LANGUAGE_FILES = ("strings.json", "translations/en.json", "translations/de.json", "translations/fr.json", "translations/it.json")


def _json(name: str) -> dict:
    return json.loads((COMPONENT / name).read_text(encoding="utf-8"))


async def test_entity_ids_unique_ids_and_names_are_unchanged(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = feed(item("POA-HOME"))
    feeds.hazards = _hazards()
    entry = await setup(hass, feeds, BOTH)
    registry = er.async_get(hass)

    ours = {
        e.unique_id: e.entity_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
        if e.domain != "geo_location"
    }
    assert ours == {f"{entry.entry_id}_{suffix}": eid for suffix, eid in {**ALERTSWISS_IDS, **HAZARD_IDS}.items()}
    assert len(HAZARD_IDS) == len(HAZARD_TYPES) + 1

    # the marker: unique id from the entry and the alert, object id from the alert's title
    marker = registry.async_get_entity_id("geo_location", DOMAIN, f"{entry.entry_id}_POA-HOME")
    assert marker == "geo_location.hochwasser_aare"
    assert hass.states.get(marker).name == "Hochwasser Aare"

    # the friendly names: the device name in front of the name from the translations
    assert hass.states.get(ALERTSWISS_IDS["active_alerts"]).name == "Alertswiss Active alerts Switzerland"
    assert hass.states.get(ALERTSWISS_IDS["home_affected"]).name == "Alertswiss Home location affected"
    assert hass.states.get(HAZARD_IDS["hazard_forestfire"]).name == "Naturgefahrenportal Forest fire danger level"
    assert hass.states.get(HAZARD_IDS["highest_hazard"]).name == "Naturgefahrenportal Highest danger level"


async def test_the_heartbeat_age_is_off_for_new_installations(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.hazards = _hazards()
    entry = await setup(hass, feeds, BOTH)
    registry = er.async_get(hass)
    disabled = [e.unique_id for e in er.async_entries_for_config_entry(registry, entry.entry_id) if e.disabled_by is not None]
    assert disabled == [f"{entry.entry_id}_heartbeat_age"]
    heartbeat = registry.async_get(ALERTSWISS_IDS["heartbeat_age"])
    assert heartbeat.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert hass.states.get(heartbeat.entity_id) is None


async def test_an_existing_heartbeat_age_stays_enabled(hass: HomeAssistant, feeds: Feeds) -> None:
    """An installation from before: the entity is in the registry, enabled."""
    hass.config.latitude, hass.config.longitude = HOME
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, title="Swiss Public Alerts", data=DATA)
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    before = registry.async_get_or_create(
        "sensor", DOMAIN, f"{entry.entry_id}_heartbeat_age", config_entry=entry, suggested_object_id="alertswiss_feed_heartbeat_age"
    )
    assert before.disabled_by is None
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(before.entity_id).disabled_by is None
    assert hass.states.get(ALERTSWISS_IDS["heartbeat_age"]).state == "5.0"


def test_every_entity_has_its_icon_in_icons_json() -> None:
    icons = _json("icons.json")["entity"]
    names = _json("strings.json")["entity"]
    sensors = (set(ALERTSWISS_IDS) - {"home_affected", "home_alert"}) | set(HAZARD_IDS)
    assert set(icons["sensor"]) == set(names["sensor"]) == sensors
    assert icons["binary_sensor"]["home_affected"] == {"default": "mdi:home-outline", "state": {"on": "mdi:home-alert"}}
    assert set(icons["binary_sensor"]) == set(names["binary_sensor"]) == {"home_affected", "place_affected"}
    assert set(icons["event"]) == set(names["event"]) == {"home_alert", "place_alert"}
    for event in names["event"].values():
        assert set(event["state_attributes"]["event_type"]["state"]) == set(EVENT_TYPES)
    assert icons["geo_location"] == {"alert": {"default": "mdi:alert"}}
    assert icons["sensor"]["hazard_slippery_roads"]["default"] == "mdi:snowflake-alert"
    # no icon is set in the code any more
    for module in ("sensor.py", "binary_sensor.py", "event.py", "geo_location.py", "const.py"):
        assert "mdi:" not in (COMPONENT / module).read_text(encoding="utf-8"), module


async def test_icons_come_from_the_translation_key(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = feed(item("POA-HOME"))
    entry = await setup(hass, feeds)
    registry = er.async_get(hass)
    for suffix, domain in (("active_alerts", "sensor"), ("home_alerts", "sensor"), ("home_affected", "binary_sensor")):
        eid = entity_id(hass, entry, suffix, domain)
        assert "icon" not in hass.states.get(eid).attributes
        assert registry.async_get(eid).translation_key == suffix
    marker = registry.async_get_entity_id("geo_location", DOMAIN, f"{entry.entry_id}_POA-HOME")
    assert registry.async_get(marker).translation_key == "alert"
    assert "icon" not in hass.states.get(marker).attributes


async def test_a_failed_refresh_carries_a_translated_message(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.hazards = _hazards()
    entry = await setup(hass, feeds, BOTH)

    feeds.alertswiss = AlertswissApiError("Error fetching Alertswiss feed: timeout")
    feeds.hazards = HazardsApiError("Unexpected dangers.json structure")
    await refresh(hass, entry)

    for coordinator, key, plain in (
        (entry.runtime_data.alertswiss, "alertswiss_unreachable", "Error fetching Alertswiss feed: timeout"),
        (entry.runtime_data.hazards, "hazards_unreachable", "Unexpected dangers.json structure"),
    ):
        err = coordinator.last_exception
        assert isinstance(err, UpdateFailed)
        assert err.translation_domain == DOMAIN
        assert err.translation_key == key
        assert err.translation_placeholders == {"error": plain}


def test_the_error_messages_exist_in_every_language() -> None:
    for name in LANGUAGE_FILES:
        messages = _json(name)["exceptions"]
        assert set(messages) == {"alertswiss_unreachable", "hazards_unreachable"}, name
        for text in messages.values():
            assert "{error}" in text["message"], name
    assert _json("strings.json") == _json("translations/en.json")
