"""Follows every alert of every watched place from one refresh to the next.

The sensors answer "is this place affected right now?". They cannot say that
a second alert was added to the first, that an information became an alarm,
or that the authority gave the all-clear. The tracker compares the alerts of
each place with the ones seen at the refresh before and hands the
differences to the event entities.

What was seen is stored, so a restart neither repeats an alert that was
already announced nor swallows one published in the meantime. A failed
refresh is skipped for the same reason: the comparison is always with the
last answer of the feed, however long ago that was.

With a distance set in the options, an alert whose area ends within it is
followed like one that covers the place. Its events say so (`affected` is
false, `area_distance_km` tells how far), and when its area is extended over
the place that counts as an escalation.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CoreState, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store

from .api import Alert, alert_key
from .const import (
    DOMAIN,
    EVENT_ALL_CLEAR,
    EVENT_ENDED,
    EVENT_ESCALATED,
    EVENT_ISSUED,
    EVENT_UPDATED,
    SEVERITY_RANK,
)

if TYPE_CHECKING:
    from . import AlertswissCoordinator

STORAGE_VERSION = 1
HOME_KEY = "home"

# Automations arm their triggers while Home Assistant starts. Events wait a
# moment longer, so that an alert published during the restart is heard.
SETTLE_SECONDS = 10


@dataclass(frozen=True)
class Place:
    """A watched place: the home location or a zone."""

    key: str
    name: str
    zone_entity_id: str | None = None

    def position(self, hass: HomeAssistant) -> tuple[float, float] | None:
        """Where the place is now; None when its zone is gone."""
        if self.zone_entity_id is None:
            return hass.config.latitude, hass.config.longitude
        if (state := hass.states.get(self.zone_entity_id)) is None:
            return None
        latitude, longitude = state.attributes.get("latitude"), state.attributes.get("longitude")
        return None if latitude is None or longitude is None else (latitude, longitude)


HOME = Place(HOME_KEY, "")


@callback
def resolve_places(hass: HomeAssistant, zone_entity_ids: list[str]) -> tuple[list[Place], list[str]]:
    """The places for the chosen zones, and the zones that do not exist.

    The key comes from the zone's own unique id where it has one, so the
    entities of a place survive a renamed zone.
    """
    registry = er.async_get(hass)
    places, missing = [], []
    for zone_entity_id in zone_entity_ids:
        if (state := hass.states.get(zone_entity_id)) is None:
            missing.append(zone_entity_id)
            continue
        zone = registry.async_get(zone_entity_id)
        key = zone.unique_id if zone is not None else zone_entity_id.split(".", 1)[1]
        places.append(Place(key, state.name, zone_entity_id))
    return places, missing


def _by_key(alerts: list[Alert]) -> dict[str, Alert]:
    """Alerts by the part of their id that stays the same over revisions.

    Should two alerts in one feed share that part, it does not tell them
    apart and each keeps its full id.
    """
    count = Counter(alert_key(a.identifier) for a in alerts)
    return {
        key if count[key := alert_key(a.identifier)] == 1 else a.identifier: a
        for a in alerts
    }


def _remember(alert: Alert, affected: bool, clear: bool = False) -> dict[str, Any]:
    return {
        "identifier": alert.identifier,
        "severity": alert.severity,
        "title": alert.title,
        "affected": affected,
        "clear": clear,
    }


def _details(alert: Alert, previous: dict[str, Any] | None, distance: float | None) -> dict[str, Any]:
    return {
        "identifier": alert.identifier,
        "title": alert.title,
        "description": alert.description,
        "instructions": list(alert.instructions),
        "contact": alert.contact,
        "severity": alert.severity,
        "previous_severity": previous["severity"] if previous else None,
        "affected": distance == 0,
        # never rounded down to 0: that means "inside"
        "area_distance_km": max(round(distance, 1), 0.1) if distance else distance,
        "hazard": alert.event,
        "publisher": alert.publisher,
        "published": alert.published.isoformat() if alert.published else None,
        "areas": list(alert.area_descriptions),
        "nation_wide": alert.nation_wide,
        "canton_code": alert.canton_code,
        "link": alert.link,
        "machine_translated": alert.machine_translated,
    }


def compare(
    known: dict[str, dict[str, Any]],
    active: list[Alert],
    clears: list[Alert],
    clears_here: set[str],
    distances: dict[str, float | None],
) -> tuple[list[tuple[str, dict[str, Any]]], dict[str, dict[str, Any]]]:
    """What changed for one place since `known`: the events, and the new state.

    `active` are the alerts that cover the place or end near enough to it,
    `distances` how far the area of each alert is (0: the place is inside),
    by full id. `clears` are all the
    all-clear messages in the feed: one for an alert known here counts
    whatever its area says. Of the others only those in `clears_here` (full
    ids of the ones covering the place, or near enough) matter.
    """
    events: list[tuple[str, dict[str, Any]]] = []
    now: dict[str, dict[str, Any]] = {}
    active_by_key, clear_by_key = _by_key(active), _by_key(clears)

    for key, alert in active_by_key.items():
        before = known.get(key)
        distance = distances[alert.identifier]
        now[key] = _remember(alert, distance == 0)
        if before is None or before["clear"]:
            events.append((EVENT_ISSUED, _details(alert, None, distance)))
            continue
        # stored before 1.12.0: only alerts covering the place were known
        reached = distance == 0 and not before.get("affected", True)
        old, new = SEVERITY_RANK.get(before["severity"], 0), SEVERITY_RANK.get(alert.severity, 0)
        if reached or (old and new > old):
            events.append((EVENT_ESCALATED, _details(alert, before, distance)))
        elif before["identifier"] != alert.identifier or before["severity"] != alert.severity:
            events.append((EVENT_UPDATED, _details(alert, before, distance)))

    for key, alert in clear_by_key.items():
        if key in now:
            continue
        before = known.get(key)
        if before is None and alert.identifier not in clears_here:
            continue
        distance = distances[alert.identifier]
        now[key] = _remember(alert, distance == 0, clear=True)
        if before is None or not before["clear"]:
            events.append((EVENT_ALL_CLEAR, _details(alert, before, distance)))

    for key, before in known.items():
        if key not in now and not before["clear"]:
            details = {k: before[k] for k in ("identifier", "title", "severity")}
            events.append((EVENT_ENDED, {**details, "affected": before.get("affected", True)}))
    return events, now


class AlertTracker:
    """Compares the alerts of every place and tells the event entities."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, coordinator: AlertswissCoordinator, places: list[Place]
    ) -> None:
        self._hass = hass
        self._entry = entry
        self._coordinator = coordinator
        self.places = places
        self._store: Store[dict[str, Any]] = async_store(hass, entry.entry_id)
        self._known: dict[str, dict[str, dict[str, Any]]] = {}
        self._filter: tuple[str, int] | None = None
        self._listeners: dict[str, Callable[[str, dict[str, Any]], None]] = {}

    async def async_load(self) -> None:
        """Read what was known before the restart or reload."""
        if stored := await self._store.async_load():
            self._known = stored["places"]
            self._filter = (stored["minimum_severity"], stored.get("nearby_km", 0))

    @callback
    def async_listen(self, place: Place, listener: Callable[[str, dict[str, Any]], None]) -> Callable[[], None]:
        """Hear the events of one place."""
        self._listeners[place.key] = listener

        @callback
        def _stop() -> None:
            self._listeners.pop(place.key, None)

        return _stop

    @callback
    def async_start(self) -> None:
        """Begin to compare: at once, or when Home Assistant has started."""

        @callback
        def _begin(_now: Any = None) -> None:
            self._entry.async_on_unload(self._coordinator.async_add_listener(self.async_process))
            self.async_process()

        @callback
        def _started(_hass: HomeAssistant) -> None:
            self._entry.async_on_unload(async_call_later(self._hass, SETTLE_SECONDS, _begin))

        # not is_running: that is already true while Home Assistant starts
        if self._hass.state is CoreState.running:
            _begin()
        else:
            self._entry.async_on_unload(async_at_started(self._hass, _started))

    @callback
    def async_process(self) -> None:
        """Compare the last answer of the feed with what was known."""
        coordinator = self._coordinator
        if not coordinator.last_update_success or coordinator.data is None:
            return
        # With another minimum severity or distance alerts come and go although
        # nothing happened out there: take over the new state without events.
        minimum, nearby = chosen = (coordinator.minimum_severity, coordinator.nearby_km)
        silent = self._filter != chosen
        known_before = self._known
        after: dict[str, dict[str, dict[str, Any]]] = {}
        clears = [a for a in coordinator.data.alerts if a.all_clear]
        for place in self.places:
            position = place.position(self._hass)
            if position is None:  # the zone was deleted; the repair notice says so
                if place.key in known_before:
                    after[place.key] = known_before[place.key]
                continue
            distances = {a.identifier: a.area_distance_km(*position) for a in coordinator.data.alerts}
            near = {i for i, km in distances.items() if km is not None and km <= nearby}
            active = [a for a in coordinator.relevant_alerts() if a.identifier in near]
            here = {a.identifier for a in clears if coordinator.passes(a) and a.identifier in near}
            events, after[place.key] = compare(known_before.get(place.key, {}), active, clears, here, distances)
            if silent or place.key not in known_before:
                continue  # a new place starts with what is there
            if (listener := self._listeners.get(place.key)) is not None:
                for event_type, details in events:
                    listener(event_type, details)
        if after != known_before or silent:
            self._known, self._filter = after, chosen
            self._hass.async_create_task(
                self._store.async_save({"minimum_severity": minimum, "nearby_km": nearby, "places": after}),
                f"{DOMAIN} save known alerts",
            )


def async_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """The file with the known alerts of an entry."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}")
