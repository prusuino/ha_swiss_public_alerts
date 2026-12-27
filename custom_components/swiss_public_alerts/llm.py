"""Questions about official alerts for a voice assistant that uses a language model.

Home Assistant (2026.10 and newer) asks this platform for its tools when a
conversation agent with access to Assist handles a request. The model can
then answer "is there an alert, and what should I do?" with the authority's
own words, and "how high is the forest fire danger in Chur?" from the federal
natural hazards portal where that source is switched on. The tools only read
what the coordinators hold; nothing is requested.

Which places are watched, and whether an alert covers one of them, is told
only for those whose "affected" sensor is exposed to the assistant: it says
where someone lives, or where a person is, and the model may run in a cloud.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, override

import probatio

from homeassistant.components.homeassistant import async_should_expose
from homeassistant.components.llm import LLMTools
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.llm import (
    LLM_API_ASSIST,
    LLMContext,
    Tool,
    ToolAnnotations,
    ToolInput,
    ToolResult,
)

from . import SwissPublicAlertsConfigEntry
from .api import Alert, _clean_text
from .const import CANTON_KEYWORDS, DOMAIN, HAZARD_TYPES, MAX_HEARTBEAT_AGE_SECONDS, SEVERITY_RANK
from .hazards import HazardLocation, HazardsData, find_location, load_locations
from .tracker import HOME_KEY, Place

MAX_ALERTS = 10
# With more alerts than this, only those at an own place carry the whole text.
MAX_WHOLE = 3

_ANNOTATIONS = ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=True)
_NO_ALERTS = "The alerts cannot be read right now. See www.alert.swiss."
_NO_LEVELS = "The danger levels cannot be read right now. See www.naturgefahren.ch."

ALERTS_PROMPT = (
    "For questions about official alerts in Switzerland (Alertswiss: sirens, water, fire, storms, power, police) use the "
    "tool swiss_public_alerts__get_alerts. Pass the instructions of the authority on as they are and add none of your "
    "own. In an emergency the numbers are 112, 117 (police), 118 (fire) and 144 (ambulance)."
)
HAZARDS_PROMPT = (
    "For the danger level of natural hazards in Switzerland (wind, thunderstorm, rain, snow, slippery roads, heat, frost, "
    "forest fire, flood, avalanches, drought) use swiss_public_alerts__get_natural_hazards. Levels go from 1 (none or "
    "minor) to 5 (very high). 0 is not a level: no level is published there right now; never call that no danger."
)


def _plain(text: Any) -> str:
    folded = unicodedata.normalize("NFKD", str(text or "").casefold())
    letters = "".join(char for char in folded if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", letters).split())


_CANTONS = {_plain(name): code for name, code in CANTON_KEYWORDS.items()} | {
    code: code for code in set(CANTON_KEYWORDS.values())
}


def _filled(**values: Any) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value not in (None, "", [], False)}


@callback
def _entry(hass: HomeAssistant) -> SwissPublicAlertsConfigEntry | None:
    """The entry; there is never more than one."""
    entries: list[SwissPublicAlertsConfigEntry] = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0] if entries else None


@callback
def _may_see(
    hass: HomeAssistant, assistant: str | None, entry: SwissPublicAlertsConfigEntry, domain: str, suffix: str
) -> bool:
    """Whether an entity of the entry is exposed to the assistant."""
    if assistant is None:
        return False
    entity_id = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{suffix}")
    return entity_id is not None and async_should_expose(hass, assistant, entity_id)


@callback
def _places(hass: HomeAssistant, assistant: str | None, entry: SwissPublicAlertsConfigEntry) -> list[Place]:
    """The watched places the assistant may know of."""
    tracker = entry.runtime_data.tracker
    return [
        place
        for place in (tracker.places if tracker is not None else [])
        if _may_see(
            hass,
            assistant,
            entry,
            "binary_sensor",
            "home_affected" if place.key == HOME_KEY else f"place_{place.key}_affected",
        )
    ]


def _alert(alert: Alert, affected: list[str], whole: bool) -> dict[str, Any]:
    record = _filled(
        title=alert.title,
        event=alert.event,
        severity=alert.severity,
        affects=affected,
        areas=list(alert.area_descriptions),
        cantons=[code.upper() for code in alert.cantons],
        all_of_switzerland=alert.nation_wide,
        publisher=alert.publisher,
        published=alert.published.isoformat() if alert.published else None,
        link=alert.link,
    )
    if whole:
        record |= _filled(
            description=alert.description, instructions=list(alert.instructions), contact=alert.contact
        )
    return record


class GetAlertsTool(Tool):
    """The alerts in force."""

    name = f"{DOMAIN}__get_alerts"
    title = "Get official alerts"
    description = (
        "Get the official alerts of the Swiss authorities (Alertswiss) in force right now, with what to do. Those that "
        "affect one of the user's own places come first. An empty list means that there is none."
    )
    annotations = _ANNOTATIONS
    integration = DOMAIN
    parameters = probatio.Schema(
        {
            probatio.Optional(
                "canton", description="Only alerts of this canton: name or two letters. Leave out for all of Switzerland."
            ): str
        }
    )

    @override
    async def async_call(self, hass: HomeAssistant, tool_input: ToolInput, llm_context: LLMContext) -> ToolResult:
        """Read the alerts."""
        args = self.parameters(tool_input.tool_args)
        entry = _entry(hass)
        feed = entry.runtime_data.alertswiss if entry is not None else None
        if entry is None or feed is None or not feed.last_update_success:
            return ToolResult(data={"error": _NO_ALERTS}, error=True)
        alerts = feed.relevant_alerts()
        out: dict[str, Any] = {}
        if asked := _plain(args.get("canton")):
            canton = _CANTONS.get(re.sub(r"^(kanton|canton|cantone) ", "", asked))
            if canton is None:
                error = f"{args['canton']!r} is not a canton. Leave it out for all of Switzerland."
                return ToolResult(data={"error": error}, error=True)
            out["canton"] = canton.upper()
            alerts = [
                alert for alert in alerts if alert.nation_wide or canton in (*alert.cantons, alert.canton_code)
            ]

        places = [
            ("home" if place.key == HOME_KEY else place.name, position)
            for place in _places(hass, llm_context.assistant, entry)
            if (position := place.position(hass)) is not None
        ]
        affected = {
            alert.identifier: [name for name, position in places if alert.covers(*position)] for alert in alerts
        }
        alerts.sort(key=lambda alert: (not affected[alert.identifier], -SEVERITY_RANK.get(alert.severity, 0)))
        out["alerts_in_force"] = len(alerts)
        if places:
            out["own_places_checked"] = [name for name, _ in places]
        out["alerts"] = [
            _alert(alert, affected[alert.identifier], len(alerts) <= MAX_WHOLE or bool(affected[alert.identifier]))
            for alert in alerts[:MAX_ALERTS]
        ]
        if (feed.data.heartbeat_age_seconds or 0) > MAX_HEARTBEAT_AGE_SECONDS or feed.data.unreadable:
            out["warning"] = "The feed is old or incomplete: there may be more alerts. See www.alert.swiss."
        return ToolResult(data=out)


def _hazards(data: HazardsData) -> list[dict[str, Any]]:
    """The hazards in force or announced, the highest first."""
    shown = [state for state in data.states.values() if max(state.level, state.outlook_level or 0) >= 2]
    shown.sort(key=lambda state: -max(state.level, state.outlook_level or 0))
    return [
        {
            "hazard": state.hazard_type.replace("-", " "),
            "level": state.level,
            **_filled(
                announced_level=state.outlook_level,
                begins=state.onset_iso,
                ends=state.expires_iso,
                description=_clean_text(state.description),
            ),
        }
        for state in shown
    ]


def find_named(locations: list[dict[str, Any]], query: str) -> list[HazardLocation]:
    """The places a postal code or a name means, one per name."""
    if code := re.match(r"\s*(\d{4})\b", query):
        found = find_location(locations, code[1])
        return [found] if found is not None else []
    wanted = _plain(query)
    named = [loc for loc in locations if _plain(loc.get("name")) == wanted]
    named = named or [loc for loc in locations if wanted and _plain(loc.get("name")).startswith(f"{wanted} ")]
    places: dict[str, HazardLocation] = {}
    for loc in named:
        if loc["name"] not in places and (place := find_location([loc], str(loc.get("plz")))) is not None:
            places[loc["name"]] = place
    return list(places.values())


class GetNaturalHazardsTool(Tool):
    """The danger levels of a place."""

    name = f"{DOMAIN}__get_natural_hazards"
    title = "Get natural hazard levels"
    description = (
        "Get the federal danger levels of natural hazards at a place in Switzerland: wind, thunderstorm, rain, snow, "
        "slippery roads, heat wave, frost, forest fire, flood, avalanches, drought. Those at level 2 or higher come with "
        "their description."
    )
    annotations = _ANNOTATIONS
    integration = DOMAIN
    parameters = probatio.Schema(
        {probatio.Optional("place", description="Town or postal code. Leave out for the user's own place."): str}
    )

    @override
    async def async_call(self, hass: HomeAssistant, tool_input: ToolInput, llm_context: LLMContext) -> ToolResult:
        """Read the levels."""
        query = (self.parameters(tool_input.tool_args).get("place") or "").strip()
        entry = _entry(hass)
        source = entry.runtime_data.hazards if entry is not None else None
        if entry is None or source is None or not source.last_update_success:
            return ToolResult(data={"error": _NO_LEVELS}, error=True)
        others: list[HazardLocation] = []
        data: HazardsData | None
        if query:
            found = find_named(await hass.async_add_executor_job(load_locations), query)
            if not found:
                error = f"No place in Switzerland is called {query!r}. Try the postal code."
                return ToolResult(data={"error": error}, error=True)
            place, *others = found
            data = source.client.at(place)
        elif _may_see(hass, llm_context.assistant, entry, "sensor", "highest_hazard"):
            place, data = source.client.location, source.data
        else:
            return ToolResult(data={"error": "The user's own place is not known here. Ask for a place."}, error=True)
        if data is None:
            return ToolResult(data={"error": _NO_LEVELS}, error=True)
        out: dict[str, Any] = {
            "place": f"{place.plz} {place.name}",
            "highest_level": data.max_level,
            "levels": {kind.replace("-", " "): state.level for kind, state in data.states.items()},
            "hazards": _hazards(data),
        }
        if unknown := [kind.replace("-", " ") for kind in HAZARD_TYPES if kind not in data.states]:
            out["level_not_known"] = unknown
        if others:
            out["other_places_with_a_similar_name"] = [f"{other.plz} {other.name}" for other in others[:5]]
        return ToolResult(data=out)


@callback
def async_get_tools(hass: HomeAssistant, llm_context: LLMContext, api_id: str) -> LLMTools | None:
    """The tools of the sources that are switched on, for Assist."""
    entry = _entry(hass)
    if api_id != LLM_API_ASSIST or entry is None:
        return None
    tools: list[Tool] = []
    prompts: list[str] = []
    if entry.runtime_data.alertswiss is not None:
        tools.append(GetAlertsTool())
        prompts.append(ALERTS_PROMPT)
    if entry.runtime_data.hazards is not None:
        tools.append(GetNaturalHazardsTool())
        prompts.append(HAZARDS_PROMPT)
    return LLMTools(tools=tools, prompt=" ".join(prompts)) if tools else None
