"""Event entities for the Swiss Public Alerts integration: one per watched
place, with an event for every single alert (see tracker.py)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import AlertswissCoordinator, RuntimeData
from .const import EVENT_TYPES
from .entity import AlertswissEntity
from .tracker import HOME_KEY, AlertTracker, Place

# The coordinator fetches the data; entities never call the feeds themselves.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up one event entity per place."""
    data: RuntimeData = entry.runtime_data
    if data.alertswiss is None or data.tracker is None:
        return
    async_add_entities(AlertEvent(data.alertswiss, data.tracker, place) for place in data.tracker.places)


class AlertEvent(AlertswissEntity, EventEntity):
    """The last thing that happened to an alert covering the place, or one
    within the distance set in the options."""

    _attr_event_types = EVENT_TYPES

    def __init__(self, coordinator: AlertswissCoordinator, tracker: AlertTracker, place: Place) -> None:
        if place.key == HOME_KEY:
            super().__init__(coordinator, "home_alert")
            self._attr_translation_key = "home_alert"
        else:
            super().__init__(coordinator, f"place_{place.key}_alert")
            self._attr_translation_key = "place_alert"
            self._attr_translation_placeholders = {"place": place.name}
        self._tracker = tracker
        self._place = place

    @property
    def available(self) -> bool:
        """Always: what happened last stays true while the feed is down, and
        a return from "unavailable" would look like a new event to state
        triggers. The sensors tell whether the feed can be read."""
        return True

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._tracker.async_listen(self._place, self._alert_event))

    @callback
    def _alert_event(self, event_type: str, details: dict[str, Any]) -> None:
        self._trigger_event(event_type, details)
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        """A refresh alone is no event; the tracker calls when there is one."""
