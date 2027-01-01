"""Triggers for Swiss Public Alerts (Alertswiss).

"Alert for the home location started" and "cleared" on the home-affected
entity (or that of another watched place), "Alert count increased" on the
count sensors (active alerts in Switzerland, alerts for the home location)
and "Danger level reached" on the natural-hazard sensors, for the automation
editor's trigger list. A target that expands to other entities is narrowed to the
ones this integration created.

The trigger platform API arrived in Home Assistant 2026.10. On an older
version the module still imports, but offers no triggers.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from homeassistant.components.binary_sensor import DOMAIN as BINARY_SENSOR_DOMAIN
from homeassistant.components.sensor import DOMAIN as SENSOR_DOMAIN
from homeassistant.const import CONF_OPTIONS, STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er

from .api import alert_key
from .const import CONF_LEVEL, DOMAIN

if TYPE_CHECKING:
    from homeassistant.helpers.trigger import NotTriggeredReasonReporter, TriggerConfig

try:
    from homeassistant.helpers.automation import DomainSpec
    from homeassistant.helpers.trigger import (
        ENTITY_STATE_TRIGGER_SCHEMA_WITH_BEHAVIOR,
        EntityTargetStateTriggerBase,
        EntityTriggerBase,
        Trigger,
    )
except ImportError:  # Home Assistant before 2026.10: no trigger platform API
    TRIGGERS: dict[str, type[Trigger]] = {}
else:
    try:
        import probatio as vol  # what the core's trigger schemas are made of
    except ImportError:
        import voluptuous as vol  # type: ignore[no-redef]

    HOME_DOMAIN_SPECS = {BINARY_SENSOR_DOMAIN: DomainSpec()}
    COUNT_DOMAIN_SPECS = {SENSOR_DOMAIN: DomainSpec()}

    def _own_entities(hass: HomeAssistant, entities: set[str]) -> set[str]:
        """Keep only entities created by this integration."""
        registry = er.async_get(hass)
        return {
            entity_id
            for entity_id in entities
            if (entry := registry.async_get(entity_id)) is not None
            and entry.platform == DOMAIN
        }

    def _number(state: State) -> float | None:
        try:
            return float(state.state)
        except (TypeError, ValueError):
            return None

    _GAP = (STATE_UNAVAILABLE, STATE_UNKNOWN)

    class _AcrossGaps(EntityTriggerBase):
        """Lets a trigger see a change that follows a gap without a value.

        The core skips every change out of "unavailable" or "unknown". While
        the feed cannot be reached the entities are unavailable, so an alert
        published during the outage would switch the home-affected entity
        from unavailable to on, and the core would not fire. Such a change
        is let through here and judged against the last state seen before
        the gap. The core asks is_valid_state for every state with a value
        and only then is_valid_transition, so the states are remembered
        there. It may ask more than once for the same state (pending
        durations, the "all" behavior); only another state moves on.
        """

        _excluded_from_states: ClassVar[frozenset[str]] = frozenset()

        def __init__(self, hass: HomeAssistant, config: TriggerConfig) -> None:
            super().__init__(hass, config)
            self._last_state: dict[str, State] = {}
            self._previous_state: dict[str, State | None] = {}

        def entity_filter(self, entities: set[str]) -> set[str]:
            # Start from what the entities show now, so that an outage right
            # after the automation starts is judged against a known state.
            kept = _own_entities(self._hass, super().entity_filter(entities))
            for entity_id in kept:
                state = self._hass.states.get(entity_id)
                if entity_id not in self._last_state and state is not None and state.state not in _GAP:
                    self._last_state[entity_id] = state
            return kept

        def is_valid_state(self, state: State, report_not_triggered: NotTriggeredReasonReporter) -> bool:
            last = self._last_state.get(state.entity_id)
            if state is not last:
                self._previous_state[state.entity_id] = last
                self._last_state[state.entity_id] = state
            return super().is_valid_state(state, report_not_triggered)

        def _before(self, from_state: State, to_state: State) -> State | None:
            """The last state with a value before to_state, if one is known."""
            if from_state.state not in _GAP:
                return from_state
            return self._previous_state.get(to_state.entity_id)

    def _alert_keys(state: State) -> set[str]:
        """The alerts an affected entity lists; a revision is the same alert."""
        return {alert_key(str(a.get("identifier"))) for a in state.attributes.get("alerts") or []}

    class _HomeAlertStarted(_AcrossGaps, EntityTargetStateTriggerBase):
        """An alert begins to cover the place: the entity switches to on, or
        a further alert joins while it is on.

        After a gap the alerts are compared with those before it. With
        nothing known from before the gap it fires: an alert for the home is
        worth one notification too many rather than one too few."""

        _domain_specs = HOME_DOMAIN_SPECS
        _to_states = {STATE_ON}

        def is_valid_transition(self, from_state: State, to_state: State) -> bool:
            before = self._before(from_state, to_state)
            if before is None or before.state != STATE_ON:
                return True
            return bool(_alert_keys(to_state) - _alert_keys(before))

    class _HomeAlertCleared(_AcrossGaps, EntityTargetStateTriggerBase):
        """The home-affected entity switches to off.

        After a gap it fires only when the entity was on before it; nothing
        known from before is no reason to announce an all-clear."""

        _domain_specs = HOME_DOMAIN_SPECS
        _to_states = {STATE_OFF}

        def is_valid_transition(self, from_state: State, to_state: State) -> bool:
            before = self._before(from_state, to_state)
            return before is not None and before.state == STATE_ON

    # The sensors that count alerts: all of Switzerland and the home location.
    _COUNT_KEYS = ("active_alerts", "home_alerts")

    class _AlertCountIncreased(_AcrossGaps):
        """A count sensor goes up: at least one new alert was published.

        After a gap the count is compared with the last one before it."""

        _domain_specs = COUNT_DOMAIN_SPECS

        def entity_filter(self, entities: set[str]) -> set[str]:
            """The two alert counts only, not the danger levels or the feed's age."""
            registry = er.async_get(self._hass)
            return {
                entity_id
                for entity_id in super().entity_filter(entities)
                if (entry := registry.async_get(entity_id)) is not None
                and entry.translation_key in _COUNT_KEYS
            }

        def is_valid_state(self, state: State, report_not_triggered: NotTriggeredReasonReporter) -> bool:
            super().is_valid_state(state, report_not_triggered)
            return _number(state) is not None

        def is_valid_transition(self, from_state: State, to_state: State) -> bool:
            known = self._before(from_state, to_state)
            before = _number(known) if known is not None else None
            after = _number(to_state)
            return before is not None and after is not None and after > before

    class _HazardLevelReached(_AcrossGaps):
        """A danger level rises to the chosen level or above it.

        After a gap it is compared with the level before it. With nothing
        known from before the gap it fires, like an alert for the home."""

        _domain_specs = COUNT_DOMAIN_SPECS
        _schema = ENTITY_STATE_TRIGGER_SCHEMA_WITH_BEHAVIOR.extend(
            {
                vol.Required(CONF_OPTIONS): {
                    vol.Required(CONF_LEVEL): vol.All(vol.Coerce(int), vol.Range(min=1, max=5)),
                },
            }
        )

        def entity_filter(self, entities: set[str]) -> set[str]:
            """The danger levels only, not the alert counts."""
            registry = er.async_get(self._hass)
            return {
                entity_id
                for entity_id in super().entity_filter(entities)
                if (entry := registry.async_get(entity_id)) is not None
                and "hazard" in (entry.translation_key or "")
            }

        def _reached(self, state: State) -> bool:
            level = _number(state)
            return level is not None and level >= self._options[CONF_LEVEL]

        def is_valid_state(self, state: State, report_not_triggered: NotTriggeredReasonReporter) -> bool:
            super().is_valid_state(state, report_not_triggered)
            return self._reached(state)

        def is_valid_transition(self, from_state: State, to_state: State) -> bool:
            before = self._before(from_state, to_state)
            return before is None or not self._reached(before)

    TRIGGERS = {
        "home_alert_started": _HomeAlertStarted,
        "home_alert_cleared": _HomeAlertCleared,
        "alert_count_increased": _AlertCountIncreased,
        "hazard_level_reached": _HazardLevelReached,
    }


async def async_get_triggers(hass: HomeAssistant) -> dict[str, type[Trigger]]:
    """Return the triggers of this integration."""
    return TRIGGERS
