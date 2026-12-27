"""The tools for a voice assistant with a language model: the alerts with the
authority's instructions, the danger levels of any place, and the own places
only where their sensor is exposed. Everything goes through Home Assistant's
Assist API, where a conversation agent finds the tools."""
from __future__ import annotations

import pytest
from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component

from custom_components.swiss_public_alerts.api import AlertswissApiError
from custom_components.swiss_public_alerts.const import CONF_DATA_SOURCES, DOMAIN, SOURCE_HAZARDS
from custom_components.swiss_public_alerts.hazards import HazardsApiError, load_locations
from custom_components.swiss_public_alerts.llm import find_named

from .common import Feeds, circle_item, entity_id, feed, item, refresh, setup
from .test_feeds import BOTH, _dangers, _hazards

ALERTS = f"{DOMAIN}__get_alerts"
HAZARDS = f"{DOMAIN}__get_natural_hazards"


@pytest.fixture
async def assist(hass: HomeAssistant, feeds: Feeds) -> Feeds:
    for component in ("homeassistant", "llm"):
        assert await async_setup_component(hass, component, {})
    return feeds


def _expose(hass: HomeAssistant, entry, exposed: bool) -> None:
    for entity in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        async_expose_entity(hass, "conversation", entity.entity_id, exposed)


async def _instance(hass: HomeAssistant, assistant: str | None = "conversation") -> llm.APIInstance:
    context = llm.LLMContext(platform="test", context=Context(), language="de", assistant=assistant, device_id=None)
    return await llm.async_get_api(hass, llm.LLM_API_ASSIST, context)


async def _names(hass: HomeAssistant) -> set[str]:
    return {tool.name for tool in (await _instance(hass)).tools if tool.name.startswith(DOMAIN)}


async def _call(hass: HomeAssistant, tool: str, assistant: str | None = "conversation", **args) -> llm.ToolResult:
    instance = await _instance(hass, assistant)
    chosen = next(each for each in instance.tools if each.name == tool)
    return await chosen.async_call(hass, llm.ToolInput(tool, args), instance.llm_context)


async def test_each_source_brings_its_tool(hass: HomeAssistant, assist: Feeds) -> None:
    assert await _names(hass) == set()
    entry = await setup(hass, assist)
    assert await _names(hass) == {ALERTS}
    await hass.config_entries.async_unload(entry.entry_id)
    assert await _names(hass) == set()


async def test_only_the_danger_levels(hass: HomeAssistant, assist: Feeds) -> None:
    assist.hazards = _hazards()
    await setup(hass, assist, {**BOTH, CONF_DATA_SOURCES: [SOURCE_HAZARDS]})
    assert await _names(hass) == {HAZARDS}
    prompt = (await _instance(hass)).api_prompt
    assert "danger level" in prompt and "Alertswiss" not in prompt


async def test_the_alert_at_home_comes_first_with_what_to_do(hass: HomeAssistant, assist: Feeds) -> None:
    assist.alertswiss = feed(
        *(circle_item(f"POA-C{number}-1", severity="severe") for number in range(4)), item("POA-1-1", severity="minor"),
        item("POA-9-1", allClear=True),
    )
    entry = await setup(hass, assist)
    _expose(hass, entry, True)
    result = await _call(hass, ALERTS)
    assert not result.error
    assert (result.data["alerts_in_force"], result.data["own_places_checked"]) == (5, ["home"])
    first, second = result.data["alerts"][:2]
    assert (first["title"], first["affects"], first["instructions"]) == ("Hochwasser Aare", ["home"], ["Keller meiden."])
    assert first["contact"] == "Polizeinotruf: 117" and first["cantons"] == ["BE"]
    # the others are many: without their texts
    assert second["title"] == "Bristenstrasse gesperrt" and "affects" not in second and "description" not in second
    assert "warning" not in result.data


async def test_own_places_are_told_only_where_they_are_exposed(hass: HomeAssistant, assist: Feeds) -> None:
    hass.states.async_set("person.anna", "not_home", {"friendly_name": "Anna", "latitude": 46.7697, "longitude": 8.6759})
    assist.alertswiss = feed(item(), circle_item())
    entry = await setup(hass, assist, {"people": ["person.anna"]})
    _expose(hass, entry, False)
    result = await _call(hass, ALERTS)
    assert "own_places_checked" not in result.data and all("affects" not in found for found in result.data["alerts"])
    # a handful of alerts carries the whole text anyway
    assert all(found["instructions"] for found in result.data["alerts"])

    async_expose_entity(hass, "conversation", entity_id(hass, entry, "place_person_anna_affected", "binary_sensor"), True)
    result = await _call(hass, ALERTS)
    assert result.data["own_places_checked"] == ["Anna"]
    assert (result.data["alerts"][0]["title"], result.data["alerts"][0]["affects"]) == ("Bristenstrasse gesperrt", ["Anna"])
    assert "own_places_checked" not in (await _call(hass, ALERTS, assistant=None)).data

    # where nothing is known of where a person is, nothing is claimed
    hass.states.async_set("person.anna", "unknown", {"friendly_name": "Anna"})
    assert "own_places_checked" not in (await _call(hass, ALERTS)).data


async def test_the_alerts_of_a_canton(hass: HomeAssistant, assist: Feeds) -> None:
    assist.alertswiss = feed(item(), circle_item(), item("POA-CH-1", nationWide=True, title={"title": "Landesweit"}, areas=[]))
    await setup(hass, assist)
    for name in ("Uri", "ur", "Kanton Uri"):
        result = await _call(hass, ALERTS, canton=name)
        assert result.data["canton"] == "UR"
        assert {found["title"] for found in result.data["alerts"]} == {"Bristenstrasse gesperrt", "Landesweit"}
    assert (await _call(hass, ALERTS, canton="Genève")).data["alerts_in_force"] == 1
    result = await _call(hass, ALERTS, canton="Atlantis")
    assert result.error and "Atlantis" in result.data["error"]


async def test_a_quiet_day_an_old_feed_and_none_at_all(hass: HomeAssistant, assist: Feeds) -> None:
    entry = await setup(hass, assist)
    result = await _call(hass, ALERTS)
    assert not result.error and (result.data["alerts_in_force"], result.data["alerts"]) == (0, [])
    assist.alertswiss = feed(heartbeat=7200)
    await refresh(hass, entry)
    assert "there may be more" in (await _call(hass, ALERTS)).data["warning"]
    assist.alertswiss = AlertswissApiError("down")
    await refresh(hass, entry)
    result = await _call(hass, ALERTS)
    assert result.error and "www.alert.swiss" in result.data["error"]


async def test_the_danger_levels_at_home_and_elsewhere(hass: HomeAssistant, assist: Feeds) -> None:
    assist.hazards = _hazards()
    entry = await setup(hass, assist, BOTH)
    _expose(hass, entry, False)
    result = await _call(hass, HAZARDS)
    assert result.error and "Ask for a place" in result.data["error"]

    _expose(hass, entry, True)
    result = await _call(hass, HAZARDS)
    assert (result.data["place"], result.data["highest_level"]) == ("8001 Zürich", 3)
    assert result.data["levels"]["wind"] == 3 and result.data["levels"]["forestfire"] == 0
    assert "level_not_known" not in result.data
    [wind] = result.data["hazards"]
    assert (wind["hazard"], wind["level"], wind["description"]) == ("wind", 3, "Sturm Böen bis 110 km/h")

    # nothing was read yet that covers other places
    client = entry.runtime_data.hazards.client
    result = await _call(hass, HAZARDS, place="Davos Platz")
    assert result.error and "naturgefahren.ch" in result.data["error"]
    raw = _dangers()
    raw["hazards"]["snow"] = [{"warnlevel": 1, "areas": [186]}, {"warnlevel": 4, "areas": [186], "is_outlook": True}]
    raw["hazards"]["rain"] = [{"warnlevel": "?", "areas": [186]}]
    client._cached_raw, client._cached_version = raw, "v1"
    result = await _call(hass, HAZARDS, place="7270")
    assert (result.data["place"], result.data["highest_level"]) == ("7270 Davos Platz", 1)
    assert result.data["hazards"] == [{"hazard": "snow", "level": 1, "announced_level": 4}]
    assert result.data["level_not_known"] == ["rain"] and "rain" not in result.data["levels"]
    result = await _call(hass, HAZARDS, place="Davos")
    assert result.data["place"].startswith("72") and len(result.data["other_places_with_a_similar_name"]) >= 1
    result = await _call(hass, HAZARDS, place="Atlantis")
    assert result.error and "Atlantis" in result.data["error"]

    assist.hazards = HazardsApiError("down")
    await refresh(hass, entry)
    assert (await _call(hass, HAZARDS)).error


def test_places_by_name_and_postal_code() -> None:
    locations = load_locations()
    assert [place.name for place in find_named(locations, "8001 Zürich")] == ["Zürich"]
    assert [place.name for place in find_named(locations, "ZURICH")] == ["Zürich"]
    assert find_named(locations, "0000") == find_named(locations, "") == find_named(locations, "?") == []
