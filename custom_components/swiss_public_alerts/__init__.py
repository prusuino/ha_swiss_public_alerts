"""The Swiss Public Alerts integration."""

from __future__ import annotations

import logging
from datetime import timedelta
from pathlib import Path
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import Alert, AlertswissApiError, AlertswissClient, FeedData
from .issues import IssueReporter, async_clear_entry_issues
from .static_files import async_serve_files
from .const import (
    ALERTSWISS_WEBSITE,
    CONF_DATA_SOURCES,
    CONF_LANGUAGE,
    CONF_MINIMUM_SEVERITY,
    CONF_NEARBY_KM,
    CONF_PEOPLE,
    CONF_PLACES,
    CONF_PLZ,
    CONF_UPDATE_INTERVAL,
    DEFAULT_DATA_SOURCES,
    DEFAULT_LANGUAGE,
    DEFAULT_MINIMUM_SEVERITY,
    DEFAULT_NEARBY_KM,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    MAX_HEARTBEAT_AGE_SECONDS,
    SEVERITY_RANK,
    SOURCE_ALERTSWISS,
    SOURCE_HAZARDS,
    STATIC_URL_BASE,
)
from .hazard_map import async_register_view
from .hazards import (
    HazardLocation,
    HazardsApiError,
    HazardsClient,
    HazardsData,
    find_location,
    load_locations,
)
from .tracker import HOME, AlertTracker, Place, async_store, resolve_places

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["binary_sensor", "event", "geo_location", "sensor"]


class AlertswissCoordinator(DataUpdateCoordinator[FeedData]):
    """Coordinator polling the Alertswiss feed."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.client = AlertswissClient(
            async_get_clientsession(hass), self._option(entry, CONF_LANGUAGE, DEFAULT_LANGUAGE)
        )
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=self._option(entry, CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL)
            ),
        )
        self.issues = IssueReporter(hass, entry.entry_id)

    @staticmethod
    def _option(entry: ConfigEntry, key: str, default: Any) -> Any:
        return entry.options.get(key, entry.data.get(key, default))

    @property
    def minimum_severity(self) -> str:
        return str(self._option(self.entry, CONF_MINIMUM_SEVERITY, DEFAULT_MINIMUM_SEVERITY))

    @property
    def nearby_km(self) -> int:
        """Up to which distance alerts beside a place are announced; 0: not."""
        return int(self._option(self.entry, CONF_NEARBY_KM, DEFAULT_NEARBY_KM))

    def passes(self, alert: Alert) -> bool:
        """Whether an alert reaches the configured minimum severity.

        One without a severity this integration knows always does: better
        an alert too many than one that stays hidden."""
        rank = SEVERITY_RANK.get(alert.severity, 0)
        return rank == 0 or rank >= SEVERITY_RANK.get(self.minimum_severity, 1)

    def apply_options(self) -> None:
        """Apply changed options without reloading the entry."""
        self.client.language = self._option(self.entry, CONF_LANGUAGE, DEFAULT_LANGUAGE)
        self.update_interval = timedelta(
            seconds=self._option(self.entry, CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL)
        )

    async def _async_update_data(self) -> FeedData:
        try:
            feed = await self.client.async_fetch()
        except AlertswissApiError as err:
            self.issues.failure("unreachable", {"host": "alertswiss.ch"}, suffix="alertswiss")
            raise UpdateFailed(
                str(err),
                translation_domain=DOMAIN,
                translation_key="alertswiss_unreachable",
                translation_placeholders={"error": str(err)},
            ) from err
        self.issues.clear("unreachable", suffix="alertswiss")
        if (feed.heartbeat_age_seconds or 0) > MAX_HEARTBEAT_AGE_SECONDS:
            self.issues.raise_now("feed_stale", {"website": ALERTSWISS_WEBSITE})
        else:
            self.issues.clear("feed_stale")
        if feed.unreadable:
            self.issues.raise_now(
                "alert_unreadable", {"alerts": ", ".join(feed.unreadable), "website": ALERTSWISS_WEBSITE}
            )
        else:
            self.issues.clear("alert_unreadable")
        return feed

    # ---- filtered views used by all platforms -------------------------------

    def relevant_alerts(self) -> list[Alert]:
        """Active (non all-clear) alerts at or above the configured severity."""
        if self.data is None:
            return []
        return [alert for alert in self.data.alerts if not alert.all_clear and self.passes(alert)]

    def alerts_at(self, latitude: float, longitude: float) -> list[Alert]:
        """Relevant alerts whose area covers a location."""
        return [alert for alert in self.relevant_alerts() if alert.covers(latitude, longitude)]

    def home_alerts(self) -> list[Alert]:
        """Relevant alerts whose area covers the Home Assistant home location."""
        return self.alerts_at(self.hass.config.latitude, self.hass.config.longitude)

    def summaries(self, alerts: list[Alert], full: bool = False) -> list[dict[str, Any]]:
        """Alert summaries enriched with the distance from the home location.

        With full=True the (potentially long) description and instructions are
        included — used only for the small home-alerts list to keep the
        Switzerland-wide sensor attributes lean.
        """
        lat = self.hass.config.latitude
        lon = self.hass.config.longitude
        result = []
        for alert in alerts:
            distance = alert.distance_km(lat, lon)
            summary = {
                **alert.summary,
                "distance_km": round(distance, 1) if distance is not None else None,
            }
            if full:
                summary["description"] = alert.description
                summary["instructions"] = list(alert.instructions)
                summary["contact"] = alert.contact
            result.append(summary)
        return result


class HazardsCoordinator(DataUpdateCoordinator[HazardsData]):
    """Coordinator polling the naturgefahren.ch danger levels."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, location: HazardLocation) -> None:
        self.entry = entry
        self.client = HazardsClient(
            async_get_clientsession(hass),
            AlertswissCoordinator._option(entry, CONF_LANGUAGE, DEFAULT_LANGUAGE),
            location,
        )
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_hazards",
            update_interval=timedelta(
                seconds=AlertswissCoordinator._option(
                    entry, CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL
                )
            ),
        )
        self.issues = IssueReporter(hass, entry.entry_id)

    def apply_options(self) -> None:
        """Apply changed options without reloading the entry."""
        self.client.language = AlertswissCoordinator._option(
            self.entry, CONF_LANGUAGE, DEFAULT_LANGUAGE
        )
        self.update_interval = timedelta(
            seconds=AlertswissCoordinator._option(
                self.entry, CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL
            )
        )

    async def _async_update_data(self) -> HazardsData:
        try:
            hazards = await self.client.async_fetch()
        except HazardsApiError as err:
            self.issues.failure("unreachable", {"host": "naturgefahren.ch"}, suffix="hazards")
            raise UpdateFailed(
                str(err),
                translation_domain=DOMAIN,
                translation_key="hazards_unreachable",
                translation_placeholders={"error": str(err)},
            ) from err
        self.issues.clear("unreachable", suffix="hazards")
        return hazards


class RuntimeData:
    """Per-entry runtime data holding the active coordinators."""

    def __init__(
        self,
        alertswiss: AlertswissCoordinator | None,
        hazards: HazardsCoordinator | None,
        tracker: AlertTracker | None = None,
    ) -> None:
        self.alertswiss = alertswiss
        self.hazards = hazards
        self.tracker = tracker


type SwissPublicAlertsConfigEntry = ConfigEntry[RuntimeData]


def enabled_sources(entry: ConfigEntry) -> list[str]:
    """The data sources enabled for this entry (pre-1.1.0 entries: Alertswiss)."""
    return list(AlertswissCoordinator._option(entry, CONF_DATA_SOURCES, DEFAULT_DATA_SOURCES))


@callback
def _remove_dropped_places(hass: HomeAssistant, entry: ConfigEntry, places: list[Place]) -> None:
    """Delete the entities of zones and people that are no longer chosen."""
    registry = er.async_get(hass)
    prefix = f"{entry.entry_id}_place_"
    wanted = {f"{prefix}{place.key}_{suffix}" for place in places for suffix in ("affected", "alert")}
    for known in er.async_entries_for_config_entry(registry, entry.entry_id):
        if known.unique_id.startswith(prefix) and known.unique_id not in wanted:
            registry.async_remove(known.entity_id)


async def async_setup_entry(hass: HomeAssistant, entry: SwissPublicAlertsConfigEntry) -> bool:
    """Set up Swiss Public Alerts from a config entry."""
    if not hass.data.get(f"{DOMAIN}_static_registered"):
        # Claimed before the await so two entries setting up at once do not
        # register twice. The card is checked for a new version on every page
        # load; the images keep the long cache they always had.
        hass.data[f"{DOMAIN}_static_registered"] = True
        await async_serve_files(
            hass,
            STATIC_URL_BASE,
            Path(__file__).parent / "static",
            other_cache_control="public, max-age=2678400",
        )

    async_register_view(hass)

    sources = enabled_sources(entry)

    alertswiss = None
    if SOURCE_ALERTSWISS in sources:
        alertswiss = AlertswissCoordinator(hass, entry)

    hazards = None
    if SOURCE_HAZARDS in sources:
        plz = AlertswissCoordinator._option(entry, CONF_PLZ, "")
        locations = await hass.async_add_executor_job(load_locations)
        location = find_location(locations, str(plz))
        if location is None:
            _LOGGER.error(
                "Postal code %s not found in the hazard location dataset; "
                "natural hazard sensors are unavailable",
                plz,
            )
            # Does not fix itself: say so under Repairs (withdrawn on unload,
            # so a corrected postal code in the options clears it).
            IssueReporter(hass, entry.entry_id).raise_now("plz_unknown", {"plz": str(plz)})
        else:
            hazards = HazardsCoordinator(hass, entry, location)

    # Each source stands on its own: one that does not answer now must not
    # keep the other from warning. Its entities are unavailable until it does.
    coordinators = [c for c in (alertswiss, hazards) if c is not None]
    for coordinator in coordinators:
        await coordinator.async_refresh()
    if coordinators and not any(c.last_update_success for c in coordinators):
        error = coordinators[0].last_exception
        raise ConfigEntryNotReady(
            str(error),
            translation_domain=DOMAIN,
            translation_key=getattr(error, "translation_key", None),
            translation_placeholders=getattr(error, "translation_placeholders", None),
        ) from error

    tracker = None
    zones = list(AlertswissCoordinator._option(entry, CONF_PLACES, []))
    people = list(AlertswissCoordinator._option(entry, CONF_PEOPLE, []))
    if alertswiss is not None:
        places, missing = resolve_places(hass, zones, people)
        if missing:
            IssueReporter(hass, entry.entry_id).raise_now("zone_missing", {"zones": ", ".join(missing)})
        else:
            _remove_dropped_places(hass, entry, places)
        tracker = AlertTracker(hass, entry, alertswiss, [HOME, *places])
        await tracker.async_load()

    entry.runtime_data = RuntimeData(alertswiss, hazards, tracker)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if tracker is not None:
        tracker.async_start()

    async def _options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
        # Source or location changes require a full reload; everything else
        # (language, severity, interval) is applied in place.
        new_sources = enabled_sources(entry)
        new_plz = str(AlertswissCoordinator._option(entry, CONF_PLZ, ""))
        new_zones = AlertswissCoordinator._option(entry, CONF_PLACES, [])
        new_people = AlertswissCoordinator._option(entry, CONF_PEOPLE, [])
        new_watched = (set(new_sources), set(new_zones), set(new_people))
        if new_watched != (set(sources), set(zones), set(people)) or (
            SOURCE_HAZARDS in new_sources
            and (hazards is None or hazards.client.location.plz != new_plz)
        ):
            await hass.config_entries.async_reload(entry.entry_id)
            return
        for coordinator in (alertswiss, hazards):
            if coordinator is not None:
                coordinator.apply_options()
                await coordinator.async_request_refresh()

    entry.async_on_unload(entry.add_update_listener(_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SwissPublicAlertsConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        async_clear_entry_issues(hass, entry.entry_id)
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: SwissPublicAlertsConfigEntry) -> None:
    """Delete the stored alerts together with the entry."""
    await async_store(hass, entry.entry_id).async_remove()
