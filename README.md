# Swiss Public Alerts (Alertswiss)

![Swiss Public Alerts](assets/readme_header.png)

[![marketplace_badge](https://img.shields.io/badge/Marketplace-Default-41BDF5.svg)](https://hacs.xyz/docs/marketplace/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/prusuino/ha_swiss_public_alerts/blob/main/LICENSE)
[![Release](https://img.shields.io/github/v/release/prusuino/ha_swiss_public_alerts)](https://github.com/prusuino/ha_swiss_public_alerts/releases)
[![Validate](https://github.com/prusuino/ha_swiss_public_alerts/actions/workflows/validate.yml/badge.svg)](https://github.com/prusuino/ha_swiss_public_alerts/actions/workflows/validate.yml)
[![Tests](https://github.com/prusuino/ha_swiss_public_alerts/actions/workflows/tests.yml/badge.svg)](https://github.com/prusuino/ha_swiss_public_alerts/actions/workflows/tests.yml)
[![Home Assistant](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fprusuino%2Fha_swiss_public_alerts%2Fmain%2Fhacs.json&query=%24.homeassistant&label=Home%20Assistant&suffix=%2B&color=41BDF5)](https://www.home-assistant.io/)
[![Quality scale](https://img.shields.io/badge/Quality%20Scale-Platinum-e5e4e2.svg)](https://developers.home-assistant.io/docs/core/integration-quality-scale/)
[![Downloads](https://img.shields.io/github/downloads/prusuino/ha_swiss_public_alerts/total?label=Downloads&color=brightgreen)](https://github.com/prusuino/ha_swiss_public_alerts/releases)
<a href="https://www.buymeacoffee.com/prusuino"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="20"></a>

A Home Assistant custom integration for the official Swiss public alerts from **Alertswiss**, the alerting platform of the **Federal Office for Civil Protection (FOCP/BABS)** and the cantons: fire bans, natural hazards, drinking-water contamination, evacuation orders, siren tests, and other official alerts.

Optionally, it also tracks the **natural hazard danger levels** for your location from the **Natural Hazards Portal of the Confederation** ([naturgefahren.ch](https://www.naturgefahren.ch/)) — the joint hazard assessment of MeteoSwiss, FOEN, SLF, and the Swiss Seismological Service.

## Highlights

- **Knows whether your home is affected**: your home location is tested against the official area of every alert, not a radius guess
- **Every single alert counts**: a second alert, an escalation from information to alarm and the official all-clear each arrive as an event of their own, with the full text
- **More than home**: work, a holiday home or your parents' place, any zone gets its own sensor and its own events
- **Wherever you are**: choose a person, and the alerts follow the position of their phone
- **Nearby too, if you like**: set a distance, and alerts that end a few kilometres from you are reported as well
- **The full official text**: alert text and behaviour instructions on the sensor, test alerts filtered out
- **Natural hazard danger levels**: optionally the levels from naturgefahren.ch for twelve processes, with a sensor for the highest one
- **Alerts on the map and in numbers**: one marker per alert with a severity symbol, the number of alerts nationwide and for your home
- **Three dashboard cards**: ticker, alert and list, filtered by canton, distance or severity, plus a dashboard strategy
- **Hazard maps for cards**: the danger level of every region for forest fire, flood and drought
- **For automations**: four triggers, two conditions and ready-made notification blueprints, no templates needed
- **Ask your voice assistant**: with a language model behind it, it tells what is going on and what the authority says to do ([how it works](https://github.com/prusuino/ha_swiss_public_alerts#voice-assistant))

![The bundled cards on a dashboard: ticker, alert details with the machine translation note and the links of the authority, a map and the list of all alerts](assets/screenshot_dashboard.png)

[![Open in Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=prusuino&repository=ha_swiss_public_alerts&category=integration)

The hazard maps are open geodata of the FOEN, shown as layers by the *Switzerland* card of [Swiss Meteo](https://github.com/prusuino/ha_swiss_meteo) and read only when a card asks. Setup takes a minute: pick the sources, the language and the minimum severity. Names are in German, English, French and Italian.

## Background

Alertswiss publishes every alert with the **exact polygon of the affected area**. This integration uses that to answer the one question that matters: **is my home affected?** Instead of a simple radius check, your Home Assistant home location is tested against the official area polygons (point-in-polygon), so a "whole canton of X" alert matches if — and only if — you live there. Zones an authority cuts out of an area do not match, and an area given as a circle around a point (a closed road, a single building) is matched by its radius.

## What it provides

| Entity | Description |
|---|---|
| `binary_sensor` **Home location affected** | `on` when at least one active alert area covers your home. Attributes carry the full alert: title, description, official **behaviour instructions**, the authority's `contact` text, publisher, severity, published time, `link` and the further `links` the authority attached (address and text), `canton_code` and `cantons`, and `machine_translated` when Alertswiss translated the alert automatically — everything an automation needs to send a useful notification. All matching alerts are included in an `alerts` attribute |
| `event` **Alert for the home location** | One event for everything that happens to an alert covering your home: `issued`, `escalated` (a higher severity), `updated`, `all_clear` and `ended` (no longer listed, without an all-clear). Attributes carry that very alert: title, description, instructions, contact, severity and `previous_severity`, publisher, link, and `affected` and `area_distance_km` (see [Alerts nearby](https://github.com/prusuino/ha_swiss_public_alerts#alerts-nearby)). See [Events](https://github.com/prusuino/ha_swiss_public_alerts#events-every-single-alert) |
| `binary_sensor` **… affected** and `event` **Alert for …** per zone and person | The same two entities for every zone and every person you choose, see [More places](https://github.com/prusuino/ha_swiss_public_alerts#more-places) and [People on the move](https://github.com/prusuino/ha_swiss_public_alerts#people-on-the-move) |
| `sensor` **Active alerts Switzerland** | Number of active alerts nationwide, with per-alert summaries (canton code, severity, published time, distance from home) as attributes |
| `sensor` **Alerts for home location** | Number of active alerts covering your home |
| `sensor` **Feed heartbeat age** | Diagnostic: age of the Alertswiss feed heartbeat. **Disabled by default** on new installations; enable it on the *Alertswiss* device page if you want to watch the feed |
| `geo_location.*` — see [Entity ids](https://github.com/prusuino/ha_swiss_public_alerts#entity-ids) | One map marker per alert with an Alertswiss-style severity symbol (red diamond / orange triangle / blue circle) and the alert's summary as attributes; the marker goes unavailable while the feed is unreachable and is removed for good, entity registry entry included, once the alert expires. Hidden from auto-generated maps — they appear only on map cards that reference the `swiss_public_alerts` source explicitly |

Test alerts are filtered out everywhere. All-clear messages do not count as active alerts, they arrive as an event. An alert with a severity the integration does not know is always shown, whatever minimum severity you chose. Entity ids follow your Home Assistant language — see [Entity ids](https://github.com/prusuino/ha_swiss_public_alerts#entity-ids).

## Events: every single alert

The *home location affected* sensor answers "is there an alert right now?". It stays `on` when a second alert joins the first, so it cannot tell you about that one. The event entity does: the integration follows every alert from refresh to refresh by its official number and reports what changed.

- A revision by the authority is the same alert: `updated`, or `escalated` when the severity rose.
- The all-clear comes with the authority's own text.
- What was already announced is stored. After a restart of Home Assistant or an outage of the feed nothing is repeated, and an alert published in the meantime is announced then.
- Right after the installation, and for a newly added zone or person, the alerts already active are taken as known.

## More places

Under **Configure → More places (zones)** you choose any of your Home Assistant zones, for example work, a holiday home or your parents' place. Each gets its own *affected* sensor and its own event entity, with the same exact area check as your home. Create zones under **Settings → Areas, labels & zones**; only the centre of the zone counts, not its radius. A zone that is removed from the list takes its entities with it; one that was deleted in Home Assistant raises a notice under **Settings → Repairs**.

## People on the move

Under **Configure → People on the move** you choose persons of your Home Assistant. Each gets an *affected* sensor and an event entity that follow them, so you hear of an alert where you are and not only where you live:

- An event arrives when an alert is issued where the person is, and also when they travel into the area of one that is already active.
- Leaving the area announces nothing, because the danger goes on there, and coming back does not announce the same alert again unless it was escalated.
- While the person is at home only the events of the home location report; otherwise everything would arrive twice. What is active at home is not announced again on leaving the house.
- The person needs a device with a location, for example a phone with the Home Assistant Companion app. The integration knows the position only as recently as Home Assistant does, on the road often some minutes late. Without a position the sensor is unavailable.
- The position stays in your Home Assistant: the integration always loads the alerts for all of Switzerland and compares them there.

This does not replace the Alertswiss app on your phone.

## Alerts nearby

An alert often ends at a municipal or cantonal border a short way from your door. Under **Configure → Alerts nearby as well** you set a distance from 1 to 50 km; the default is 0, off. The event entities of your home, your zones and your people then also report alerts whose area ends within that distance:

- `affected` tells whether the place itself lies inside the area, and `area_distance_km` how far away the area ends (0 inside of it). The distance is measured to the edge of the area, not to its centre.
- When an alert nearby is extended over the place, that arrives as `escalated`.
- The *affected* sensors, the number of alerts for the home location and the triggers and conditions built on them keep to the exact area.
- The minimum severity applies here too. Changing the distance announces nothing; the alerts already active are taken as known.

The blueprint *notify on every alert for a place* writes the distance into the title. If you imported it before version 1.12.0, import it again to get that.

## Natural hazard danger levels (optional)

When the **"Natural hazard danger levels"** data source is enabled, the integration additionally polls the Natural Hazards Portal of the Confederation and matches its official warning regions against a Swiss postal code you choose:

| Entity | Description |
|---|---|
| `sensor` **danger level** per hazard process | One sensor each for **wind, thunderstorm, rain, snow, slippery roads, heat wave, frost, forest fire, flood, avalanches, drought, and earthquake**. The state is the official danger level **1–5** (0 = no warning); attributes carry the official description text, the outlook (pre-warning) level, and the times the warning begins (`onset`) and ends (`expires`) |
| `sensor` **Highest danger level** | The maximum across all twelve processes — a single convenient trigger for notifications, with all per-process levels as attributes |

The two sources complement each other: Alertswiss carries the **official alerts and cantonal orders** (e.g. a fire ban), the portal carries the underlying **danger levels for every process at every level** — including the moderate levels that never reach Alertswiss. The same five-level federal danger scale is used by both.

Both data sources can be enabled or disabled at any time via the integration options; the default is Alertswiss only.

## Entity ids

The entity ids are not fixed: Home Assistant derives the object id from the entity's name when the entity is first created, and the entity names are localized. The same sensor is `sensor.alertswiss_active_alerts_switzerland` on an English instance and `sensor.alertswiss_aktive_meldungen_schweiz` on a German one; the binary sensor is `binary_sensor.alertswiss_home_location_affected` / `binary_sensor.alertswiss_zuhause_betroffen`, a danger level `sensor.naturgefahrenportal_wind_danger_level` / `sensor.naturgefahrenportal_gefahrenstufe_wind` (French `sensor.alertswiss_alertes_actives_suisse`, Italian `sensor.alertswiss_allerte_attive_svizzera`, and so on). The examples in this README use the English form. To find yours, open **Settings → Devices & services → Swiss Public Alerts**: the *Alertswiss* and *Naturgefahrenportal* devices list every entity with its id. Each entity also has a fixed unique id (the config entry plus a key such as `active_alerts` or `home_affected`), which is what the bundled dashboard strategy uses to find the entities — so it works in any language.

The map markers are different again: a marker is named after the alert's title, so its object id changes from alert to alert (`geo_location.waldbrandgefahr_kanton_bern` style, in the configured feed language). Do not address markers by entity id — use their `source` attribute, which is always `swiss_public_alerts`:

- **Map card** — `geo_location_sources` draws every marker of this integration (also the ones hidden from the auto-generated overview) and follows alerts as they come and go:

  ```yaml
  type: map
  geo_location_sources:
    - swiss_public_alerts
  entities:
    - zone.home
  ```

- **Templates** — filter the `geo_location` domain on the `source` attribute instead of naming entities:

  ```jinja
  {{ states.geo_location
     | selectattr('attributes.source', 'eq', 'swiss_public_alerts')
     | selectattr('attributes.severity', 'eq', 'severe')
     | map(attribute='name') | list }}
  ```

  This lists the current alarms (severity *severe*), in any language.

## Voice assistant

If your voice assistant uses a language model (one of Home Assistant's conversation integrations for cloud or local models, with **Assist** selected under *Control Home Assistant*), it can look up the official alerts by itself, from Home Assistant 2026.10 on. There is nothing to configure. Ask for example:

- "Is there an alert, and what should I do?"
- "Are there any alerts in the canton of Uri?"
- "How high is the forest fire danger in Chur?" (with the natural hazard levels switched on)

Good to know:

- **The authority's own words.** The assistant gets the text and the instructions of the alert and is told to pass them on as they are.
- **Your places.** Expose *Home location affected*, or the *affected* sensor of a zone or a person, to the assistant (**Settings → Voice assistants → Expose**), and it can say whether an alert covers that place. Without that, neither the place nor the person is mentioned. What you ask, and the answers, go to the model you have chosen.
- **Any place for the danger levels.** Town or postal code; for your own place, expose the sensor for the highest level.
- **It does not replace the siren.** An assistant answers when asked. For being told, use the [events](https://github.com/prusuino/ha_swiss_public_alerts#events-every-single-alert) and notifications.
- **Only reading.** The tools use what the integration has read anyway and ask nobody.
- **Not without a language model.** Home Assistant's built-in assistant only understands fixed sentences and does not use this.

## Automations

### Blueprint: notify on every alert for a place

The repository ships a blueprint that sends a notification to your phone for every Alertswiss alert that covers your home location, one of your zones or the place where a person is: when it is issued, when it is escalated and when the all-clear is given, with the official description and the behaviour instructions. Import it once, then create an automation from it and pick the *Alert for the home location* event entity and your phone. For a person on the move, add their event entity too:

[![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fprusuino%2Fha_swiss_public_alerts%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Falert_notification.yaml)

An action field takes your own steps (a text-to-speech announcement, lights); the text is available there as `{{ message }}`.

The older blueprint *notify on an alert for the home location* keeps working. It listens to the sensor, so it misses a second alert and repeats an active one after an outage; switch to the new one when convenient.

### Blueprint: notify on a natural-hazard danger level

Sends a notification when a danger level rises to the level you choose, for example forest fire danger level 4 (Home Assistant 2026.10 or newer):

[![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fprusuino%2Fha_swiss_public_alerts%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhazard_level_notification.yaml)

### Triggers and conditions in the automation editor

On Home Assistant 2026.10 or newer the integration adds its own entries to the automation editor:

| Trigger | Fires when |
|---|---|
| **Alert for the home location started** | an alert begins to cover the home location, or the zone or person whose sensor you target: the sensor switches on, or a further alert joins while it is on. Also when the alert was published while the feed could not be reached; one that was already active before such an outage does not fire again |
| **Alert for the home location cleared** | it switches off — after an outage only when it was on before |
| **Alert count increased** | a count sensor goes up – a new alert was published, for all of Switzerland or for the home location, depending on the sensor you target; after an outage the count is compared with the one before it |
| **Danger level reached** | a natural-hazard danger level rises to the level you choose or above it |

On 2026.11 or newer there are also two conditions, **Home location is affected** and **Home location is not affected**. Each entry targets the integration's own entities; the usual *for* duration and behaviour options apply.

The same in YAML, here a new alert anywhere in Switzerland while the home location is not affected (English entity ids):

```yaml
triggers:
  - trigger: swiss_public_alerts.alert_count_increased
    target:
      entity_id: sensor.alertswiss_active_alerts_switzerland
conditions:
  - condition: swiss_public_alerts.home_is_not_affected
    target:
      entity_id: binary_sensor.alertswiss_home_location_affected
```

### Building it yourself

The event entity is designed for notifications: the alert text and the official behaviour instructions are right there in its attributes. `not_from: unavailable` keeps the last event from being repeated after a restart. The example uses the English entity id; see [Entity ids](https://github.com/prusuino/ha_swiss_public_alerts#entity-ids) for yours:

```yaml
triggers:
  - trigger: state
    entity_id: event.alertswiss_alert_for_the_home_location
    not_from: unavailable
    not_to:
      - unavailable
      - unknown
conditions:
  - condition: template
    value_template: "{{ trigger.to_state.attributes.event_type in ['issued', 'escalated', 'all_clear'] }}"
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: "⚠️ {{ trigger.to_state.attributes.title }}"
      message: >-
        {{ trigger.to_state.attributes.publisher }}:
        {{ trigger.to_state.attributes.description }}
```

## Bundled cards & dashboard

The integration ships three Lovelace cards, all with a **visual editor** and available in the normal card picker:

| Card | Description |
|---|---|
| **Alertswiss Ticker** (`custom:alertswiss-ticker-card`) | A scrolling news-ticker line of the active alerts: severity symbol, cantonal coat of arms, event and publisher |
| **Alertswiss Alert** (`custom:alertswiss-alert-card`) | Full detail view of the alert affecting your home — description, behaviour instructions, official link. If several alerts affect your home, page through them with ‹ › |
| **Alertswiss List** (`custom:alertswiss-list-card`) | A compact, filterable list of alerts with coat of arms, severity dot, published time and distance |

Ticker and list can be **filtered** in the visual editor: by canton(s), by maximum distance from home, and by minimum severity. Nationwide alerts always pass the filters.

The integration serves the card file but does not write to your dashboard configuration — registering the resource and building a dashboard are two short, one-time steps.

### 1. Register the card resource (once)

1. Go to **Settings → Dashboards → ⋮ (top right) → Resources → + Add resource**. The *Resources* entry is only shown when **Advanced mode** is enabled in your user profile (click your name at the bottom of the sidebar).
2. URL: `/swiss_public_alerts/static/alertswiss-ticker-card.js`
3. Resource type: **JavaScript module**
4. Reload the page.

### 2a. Ready-made dashboard (recommended)

The integration includes a **dashboard strategy** that builds the whole dashboard for you at display time — ticker, a "At home" section, the map, the full list, and the natural hazard levels when that source is enabled. Nothing is written to your configuration, and the dashboard follows along when config entries are added or removed.

Create a new empty dashboard (**Settings → Dashboards → + Add dashboard**; the strategy also appears in that dialog), then open **⋮ → Raw configuration editor** and replace its contents with:

```yaml
strategy:
  type: custom:swiss-public-alerts
views: []
```

### Adjusting the strategy

A strategy dashboard has no card editor — the layout is generated fresh on every load. You still have two ways to shape it without giving that up:

**Options.** Anything you add under `strategy:` is passed to the recipe:

```yaml
strategy:
  type: custom:swiss-public-alerts
  title: My title
  max_columns: 3
views: []
```

| Option | Effect |
|---|---|
| `title` | dashboard title |
| `max_columns` | column count of the generated view (default 2) |
| `map: false` | leave out the map section |

**One view inside your own dashboard.** Instead of a separate dashboard, let the strategy fill a single view of one you already have. Open your dashboard's raw configuration editor and add a view:

```yaml
views:
  - title: Home
    # ... your own cards ...
  - title: Swiss Public Alerts
    strategy:
      type: custom:swiss-public-alerts
```

That view is regenerated like the full dashboard is, so new config entries still appear by themselves, while every other view stays yours to edit. The same options work here too, placed next to `type:` under `strategy:` — `title` then names the view, `max_columns` sets its column count, and `map: false` leaves out the map section.

> **Take control** (⋮ menu) turns a strategy dashboard into a static one you can edit card by card — but it is one-way: the dashboard stops following your config entries from then on. Prefer the two approaches above.

### 2b. Or build the cards yourself

```yaml
type: custom:alertswiss-ticker-card
entity: sensor.alertswiss_active_alerts_switzerland
```

```yaml
type: custom:alertswiss-alert-card
entity: binary_sensor.alertswiss_home_location_affected
```

```yaml
type: custom:alertswiss-list-card
entity: sensor.alertswiss_active_alerts_switzerland
show_time: true
show_distance: true
```

```yaml
type: map
geo_location_sources:
  - swiss_public_alerts
entities:
  - zone.home
default_zoom: 8
```

The entity ids above are the English form; on a German, French or Italian instance they differ — see [Entity ids](https://github.com/prusuino/ha_swiss_public_alerts#entity-ids) for the localized forms and how to look yours up.

> **After updating the integration:** nothing to do. The browser asks Home Assistant on every page load whether the card file has changed, so a new version arrives on its own. Only right after the update to the first version that does this, a browser can still hold the old copy for up to a month: reload once with Ctrl+F5 / Cmd+Shift+R (in the Companion app: Settings → Companion app → Debugging → Reset frontend cache).

## Language

Config flow, entity names, and the bundled cards follow your Home Assistant language — German, English, French, and Italian are supported, with English as the fallback.

## Installation

### Home Assistant Marketplace (recommended)

1. Open **Settings → Marketplace** (Home Assistant 2026.11 or newer; on older versions open **HACS**), search for **"Swiss Public Alerts"** and download it — or use the button, which opens the integration directly in your Marketplace:

   [![Open in Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=prusuino&repository=ha_swiss_public_alerts&category=integration)

2. Restart Home Assistant.

The integration is listed in the Marketplace default catalog (formerly the HACS default store), so no custom repository is needed.

### Manual

1. Copy the `custom_components/swiss_public_alerts` folder into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.

## Setup

1. Go to **Settings → Devices & Services → Add Integration**.
2. Search for **"Swiss Public Alerts"**.
3. Select the **data sources** (Alertswiss alerts and/or natural hazard danger levels), and for the danger levels enter your **Swiss postal code**. Optionally pick **more places**: zones that are watched like your home, **people on the move**, and a distance for **alerts nearby**.
4. Choose the feed language, the minimum severity to track (information / warning / alarm), and the update interval (120 seconds by default; installations from before 1.11.0 keep theirs, often 600).
5. Done — the entities and the map markers appear automatically. For a dashboard, see [Bundled cards & dashboard](https://github.com/prusuino/ha_swiss_public_alerts#bundled-cards--dashboard).

All options can be changed later via the integration's **Configure** button without re-adding it.

## Removal

1. **Settings → Devices & services → Swiss Public Alerts**, open the entry's menu (⋮) and choose **Delete**. The entities, their history, the map markers and the device go with the entry.
2. If you registered the bundled cards as dashboard resources, remove them under **Settings → Dashboards → Resources** and delete the dashboard built with them.
3. Remove the integration itself in the **Marketplace** (or HACS), then restart Home Assistant. With a manual installation, delete `custom_components/swiss_public_alerts` instead.

## Troubleshooting

- **The entity ids of the examples do not exist on my instance.** The ids follow the language of your Home Assistant when an entity is first created; the examples use the English form. See [Entity ids](https://github.com/prusuino/ha_swiss_public_alerts#entity-ids) for the localized forms and how to look yours up.
- **"Home location affected" stays off although there is an alert nearby.** The sensor tests the home location against the official area, not a radius; to hear of alerts beside it, set a distance (see [Alerts nearby](https://github.com/prusuino/ha_swiss_public_alerts#alerts-nearby)). Also, zones an authority cut out of an area do not match, and an alert without any area cannot be matched at all (see [Background](https://github.com/prusuino/ha_swiss_public_alerts#background) and [Notes](https://github.com/prusuino/ha_swiss_public_alerts#notes)).
- **The sensor of a person is unavailable.** Home Assistant knows no position for them: the person needs a device with a location, and the Companion app the permission to send it (see [People on the move](https://github.com/prusuino/ha_swiss_public_alerts#people-on-the-move)).
- **A siren test or an all-clear does not show.** Test alerts are filtered out, and an all-clear is no active alert: it arrives as an event (see [What it provides](https://github.com/prusuino/ha_swiss_public_alerts#what-it-provides)).
- **There are no danger level sensors.** The default is Alertswiss only. Enable the data source and enter your Swiss postal code in the integration's **Configure** dialog (see [Natural hazard danger levels](https://github.com/prusuino/ha_swiss_public_alerts#natural-hazard-danger-levels-optional)). A postal code unknown to the hazard portal raises a notice under **Settings → Repairs**.
- **The alert markers are not on my map.** They are hidden from auto-generated maps and appear only on map cards that reference the `swiss_public_alerts` source (see [Entity ids](https://github.com/prusuino/ha_swiss_public_alerts#entity-ids)).
- **The feed heartbeat age sensor is missing.** It is disabled by default on new installations; enable it on the *Alertswiss* device page (see [What it provides](https://github.com/prusuino/ha_swiss_public_alerts#what-it-provides)).
- **The cards are not in the card picker.** The card file is not registered as a dashboard resource yet: the integration serves it but does not write to your dashboard configuration. See [Register the card resource](https://github.com/prusuino/ha_swiss_public_alerts#1-register-the-card-resource-once).
- **A card still looks like the old version after an update.** A browser can hold the old copy of the card file: reload once with Ctrl+F5 / Cmd+Shift+R (see the note at the end of [Bundled cards & dashboard](https://github.com/prusuino/ha_swiss_public_alerts#bundled-cards--dashboard)).
- **Everything is "unavailable".** The feed could not be reached; the sensors and the map markers of that source turn unavailable rather than reporting stale data. After three failed refreshes in a row a notice appears under **Settings → Repairs** and disappears once the data is back (see [Notes](https://github.com/prusuino/ha_swiss_public_alerts#notes)). The dashboard cards then say that Alertswiss cannot be reached instead of "no alerts".
- **A notice says that the feed is out of date, or that an alert could not be read.** Alertswiss answered, but its data has not been updated for more than half an hour, or contains an alert in a form this integration does not know. An alert that was readable before stays active in its last readable version until it leaves the feed. Check the Alertswiss app until the notice disappears.
- **Something else.** Switch on debug logging on the integration's page (**Enable debug logging**), reproduce the problem, switch it off again and attach the log together with the entry's **Download diagnostics** file to an [issue](https://github.com/prusuino/ha_swiss_public_alerts/issues). Coordinates and distances are redacted; entity ids and names can contain a place name.

## Quality scale

The integration declares **Platinum** on the [Home Assistant integration quality scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/). Bronze: a config flow with tests, unique ids for every entity, brand images, installation and removal instructions, a connection check before an entry is created, no duplicate entries, runtime data on the config entry. Silver on top of it: the entities and the map markers turn unavailable when a feed cannot be read and that is logged once, the entry unloads cleanly, every setup and Configure parameter is documented, parallel updates are declared, and the tests cover more than 95 % of the code (the test workflow fails below that). Gold on top of that: a device per data source, a diagnostics download, repair notices, entity names, icons and error messages from the translation files in German, English, French and Italian, the rarely needed feed heartbeat age disabled by default, and documentation of the data updates, use cases, examples, known limitations and troubleshooting. Platinum on top of that: the integration is fully asynchronous, uses Home Assistant's own web session, and every function is typed; mypy checks that in strict mode on every push. The tier is self-assessed, as it is for every custom integration; the per-rule status is in `custom_components/swiss_public_alerts/quality_scale.yaml`.

## Notes

- **Repairs.** When Alertswiss or the natural hazard portal has not answered for three refreshes in a row, when the configured postal code is unknown to the hazard portal, or when a chosen zone or person no longer exists, a notice appears under **Settings → Repairs** that says what happened and what to do; it disappears on its own once the data is back or the postal code is corrected.
- The feed endpoint is the one the Alertswiss website itself uses, and the danger levels come from the published data of the Natural Hazards Portal website; neither is a formally documented API and both may change without notice. If a source becomes unreachable or changes, its entities — the map markers included — become `unavailable` rather than reporting stale data.
- The postal-code-to-warning-region mapping is bundled with the integration as a snapshot of the portal's public location list; it is refreshed with integration updates.
- An alert without any area (no polygon and no circle) cannot be matched against your home and gets no map marker; nationwide alerts always match. The canton of an alert is the one the feed names for its area; the publisher's name is only the fallback.
- This integration is unofficial and not affiliated with, endorsed by, or supported by the FOCP/BABS or Alertswiss.
- **This is informational only.** For official alerting, use the [Alertswiss app](https://www.alert.swiss/) with its push notifications — it is the authoritative channel, works when your smart home does not, and reaches you without the delay of a position reported by Home Assistant.
- **Download diagnostics** (entry menu under **Settings → Devices & services**) gives the entry's configuration, what the integration last fetched and the current state of its entities, with coordinates, distances, credentials and the entry's title and unique id redacted. Entity ids and names stay readable and can contain a place name (those of your zones are redacted), so look through the file before attaching it to a public issue.

## Data source & license

This integration reads the publicly published Alertswiss feed. That content is copyright of the Swiss federal authorities and licensed under **[CC BY-NC-SA 2.5](https://creativecommons.org/licenses/by-nc-sa/2.5/)** — free-of-charge, non-commercial use with the required source reference **"Quelle: www.alertswiss.ch"**, which every entity of this integration carries as its `attribution` attribute. The optional danger levels are read from the published data of the Natural Hazards Portal of the Confederation; those entities carry the attribution **"Quelle: www.naturgefahren.ch"**. See [NOTICE.md](https://github.com/prusuino/ha_swiss_public_alerts/blob/main/NOTICE.md) for details, including the provenance of the bundled cantonal coats of arms.

## Disclaimer

This integration is provided **as-is, without any warranty**. Data is retrieved from a third-party published source and may be inaccurate, delayed, incomplete, or unavailable. **Never rely on this integration as your sole source for safety-critical decisions or emergency alerting** — install the official Alertswiss app and follow the instructions of the authorities. The author(s) accept **no responsibility or liability** for any damage, injury, loss, missed or incorrect alerts, or other issues arising from using this integration, whether it stops working, behaves unexpectedly, or never worked correctly for your setup in the first place.

## License

Source code: MIT — see [LICENSE](https://github.com/prusuino/ha_swiss_public_alerts/blob/main/LICENSE). Alert data: CC BY-NC-SA 2.5 (Swiss federal authorities) — see [NOTICE.md](https://github.com/prusuino/ha_swiss_public_alerts/blob/main/NOTICE.md).

## Related integrations

More Home Assistant integrations from the same author:

- [Swiss Waters](https://github.com/prusuino/ha_swiss_waters) — live water temperature, water level, discharge and flood danger levels of Swiss rivers and lakes
- [Swiss Charging Stations](https://github.com/prusuino/ha_swiss_charging_stations) — real-time availability and prices of public EV charging stations in Switzerland
- [Austrian Charging Stations](https://github.com/prusuino/ha_austrian_charging_stations) — real-time availability of public EV charging stations in Austria
- [Swiss Transport](https://github.com/prusuino/ha_swiss_transport) — live public-transport departure boards and saved connections
- [Swiss Parking](https://github.com/prusuino/ha_swiss_parking) — live free parking spaces in Swiss cities
- [Swiss Electricity Price](https://github.com/prusuino/ha_swiss_electricity_price) — electricity tariffs of any Swiss grid operator (ElCom)
- [Swiss Solar Reference Price](https://github.com/prusuino/ha_swiss_solar_reference_price) — the Swiss solar reference market price (SFOE)
- [Swiss Earthquakes](https://github.com/prusuino/ha_swiss_earthquakes) — recent Swiss earthquakes on the built-in map
- [Swiss Avalanche Bulletin](https://github.com/prusuino/ha_swiss_avalanche_bulletin) — the official SLF avalanche bulletin for your location
- [Innoxel Master 3](https://github.com/prusuino/ha_innoxel_master3) — local control of the Innoxel Master 3 home-automation system
- [Swiss Hail Protection](https://github.com/prusuino/ha_swiss_hail_protection) — Swiss hail warnings for your blinds: the official VKF hail-protection signal or the MeteoSwiss hail radar around your location
- [Swiss Lottery](https://github.com/prusuino/ha_swiss_lottery) — the latest Swiss Lotto, EuroMillions and EuroDreams draws from Swisslos, your tickets checked against every draw, with a dashboard card
- [Swiss Meteo](https://github.com/prusuino/ha_swiss_meteo) — MeteoSwiss open data: local forecast, live station values, official warnings, pollen, station history and dashboard cards
- [Swiss Solar Forecast](https://github.com/prusuino/ha_swiss_solar_forecast) — PV production forecast from the MeteoSwiss local forecast and the Sonnendach solar cadastre
- [Marstek Venus Surplus Control](https://github.com/prusuino/ha_venus_surplus_control) — runs a Marstek Venus battery from PV surplus, also next to an inverter battery
- [Swiss Shared Mobility](https://github.com/prusuino/ha_swiss_shared_mobility) — shared bikes, e-scooters and cars available near you in Switzerland
- [RD30 Digital Interface](https://github.com/prusuino/ha_rd30) — 30 contact inputs of an AK MODUL-BUS RD30 over a serial device server
- [Swiss Webcams](https://github.com/prusuino/ha_swiss_webcams) — the weather cameras of MeteoSwiss and any webcam of your own, with a card for panoramas

## Support

If this integration is useful to you, you can support its development:

<a href="https://www.buymeacoffee.com/prusuino"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="41"></a>
