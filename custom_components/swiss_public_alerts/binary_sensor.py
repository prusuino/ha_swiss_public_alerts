"""Binary sensor for the Swiss Public Alerts integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from . import AlertswissCoordinator, RuntimeData
from .api import Alert
from .const import SEVERITY_RANK
from .entity import AlertswissEntity
from .tracker import HOME, HOME_KEY, Place

# The coordinator fetches the data; entities never call the feeds themselves.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the binary sensor."""
    data: RuntimeData = entry.runtime_data
    if data.alertswiss is None:
        return
    async_add_entities(
        AffectedBinarySensor(data.alertswiss, place)
        for place in (data.tracker.places if data.tracker else [HOME])
    )


class AffectedBinarySensor(AlertswissEntity, BinarySensorEntity):
    """On when at least one alert area covers the place (home, a zone, or
    where a person is).

    No device class on purpose: "safety" would render as unsafe/safe in the
    frontend; the translation_key provides affected/not-affected state names
    and, through icons.json, the icon of each state.
    """

    def __init__(self, coordinator: AlertswissCoordinator, place: Place) -> None:
        if place.key == HOME_KEY:
            super().__init__(coordinator, "home_affected")
            self._attr_translation_key = "home_affected"
        else:
            super().__init__(coordinator, f"place_{place.key}_affected")
            self._attr_translation_key = "place_affected"
            self._attr_translation_placeholders = {"place": place.name}
        self._place = place

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self._place.moves and self._place.entity_id:
            self.async_on_remove(
                async_track_state_change_event(self.hass, [self._place.entity_id], self._moved)
            )

    @callback
    def _moved(self, _event: Event[EventStateChangedData]) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Not while the feed is down, nor when the zone was deleted or
        the position of the person is unknown."""
        return super().available and self._place.position(self.hass) is not None

    def _alerts(self) -> list[Alert]:
        position = self._place.position(self.hass)
        return self.coordinator.alerts_at(*position) if position else []

    @property
    def is_on(self) -> bool:
        return bool(self._alerts())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        alerts = self._alerts()
        if not alerts:
            return {"alert_count": 0}
        top = max(
            alerts,
            key=lambda a: (
                SEVERITY_RANK.get(a.severity, 0),
                a.published.timestamp() if a.published else 0,
            ),
        )
        return {
            "alert_count": len(alerts),
            **top.summary,
            "description": top.description,
            "instructions": list(top.instructions),
            "contact": top.contact,
            "alerts": self.coordinator.summaries(alerts, full=True),
        }
