"""The shipped blueprints, run as real automations on the faked feeds."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.components import automation
from homeassistant.components.blueprint import models
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import yaml as yaml_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.swiss_public_alerts.api import AlertswissApiError

from .common import Feeds, entity_id, feed, item, refresh, setup
from .test_feeds import BOTH, _hazards

FOLDER = Path(__file__).parent.parent / "blueprints" / "automation"


async def _use(hass: HomeAssistant, name: str, inputs: dict) -> list:
    """An automation from a blueprint; returns the notifications it sends."""
    phone_entry = MockConfigEntry(domain="mobile_app")
    phone_entry.add_to_hass(hass)
    phone = dr.async_get(hass).async_get_or_create(
        config_entry_id=phone_entry.entry_id, identifiers={("mobile_app", "x")}, name="My Phone"
    )
    sent = async_mock_service(hass, "notify", "mobile_app_my_phone")
    blueprint = models.Blueprint(
        yaml_util.load_yaml(str(FOLDER / name)),
        expected_domain="automation",
        path=name,
        schema=automation.config.AUTOMATION_BLUEPRINT_SCHEMA,
    )
    assert blueprint.validate() is None
    with patch.object(models.DomainBlueprints, "_load_blueprint", return_value=blueprint):
        assert await async_setup_component(hass, "automation", {"automation": {
            "alias": "From blueprint",
            "use_blueprint": {"path": name, "input": {"notify_device": phone.id, **inputs}},
        }})
        await hass.async_block_till_done()
    assert hass.states.get("automation.from_blueprint").state == "on"
    return sent


async def test_alert_notification(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.alertswiss = feed()
    entry = await setup(hass, feeds)
    sent = await _use(hass, "alert_notification.yaml", {"alert_event": [entity_id(hass, entry, "home_alert", "event")]})

    feeds.alertswiss = feed(item("POA-1-1"), item("POA-2-1", severity="severe", title={"title": "Chemieunfall"}))
    await refresh(hass, entry)
    assert [c.data["title"] for c in sent] == ["⚠️ Hochwasser Aare", "🚨 Chemieunfall"]
    assert sent[0].data["message"] == "Kanton Bern\nDer Pegel steigt weiter.\nKeller meiden."

    # an outage, a reload and a mere update: nothing is said twice
    feeds.alertswiss = AlertswissApiError("down")
    await refresh(hass, entry)
    feeds.alertswiss = feed(item("POA-1-2"), item("POA-2-1", severity="severe"))
    await refresh(hass, entry)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(sent) == 2

    feeds.alertswiss = feed(item("POA-1-3", severity="severe"), item("POA-2-2", allClear=True, title={"title": "Entwarnung"}))
    await refresh(hass, entry)
    assert [c.data["title"] for c in sent[2:]] == ["🚨 Hochwasser Aare", "✅ Entwarnung"]


async def test_hazard_level_notification(hass: HomeAssistant, feeds: Feeds) -> None:
    feeds.hazards = _hazards(3)
    entry = await setup(hass, feeds, BOTH)
    sent = await _use(hass, "hazard_level_notification.yaml", {"hazard_sensors": [entity_id(hass, entry, "hazard_wind")], "level": 4})
    feeds.hazards = _hazards(4)
    await refresh(hass, entry)
    [call] = sent
    assert call.data["title"] == "⚠️ Naturgefahrenportal Wind danger level: 4"
    assert call.data["message"] == "Zürich: Sturm Böen bis 110 km/h"


@pytest.mark.parametrize("path", sorted(FOLDER.glob("*.yaml")), ids=lambda p: p.name)
def test_every_blueprint_names_its_own_address(path: Path) -> None:
    assert yaml_util.load_yaml(str(path))["blueprint"]["source_url"].endswith(f"/blueprints/automation/{path.name}")
