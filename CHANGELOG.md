# Changelog

## 1.14.1 — 2027-01-01

- **Fixed: *Alert count increased* fired for other sensors.** With a device, an area or a label as target, the trigger also fired when a hazard level rose or the age of the feed grew. It now looks at the two alert counts only. For hazard levels there is the trigger *Hazard level reached*.

## 1.14.0 — 2026-12-27

- **New: ask your voice assistant about alerts.** "Is there an alert, and what should I do?", "How high is the forest fire danger in Chur?" If your assistant uses a language model with access to Assist, it can now read the alerts in force with the instructions of the authority, by canton if you like, and the danger levels of any place where that source is switched on. Nothing to set up; it needs Home Assistant 2026.10 or newer. Whether one of your places or persons is affected is only told where you have exposed that sensor.
- **Fixed: a postal code could not be removed by emptying the field.** Home Assistant leaves an emptied field out of the answer, and the dialog put the old text back.

## 1.13.0 — 2026-12-22

- **Fixed: the cards showed "✅ no alerts" while Alertswiss could not be reached.** They now say that the alerts are unknown.
- **Fixed: an active alert was reported as over when a new version of it could not be read.** It stays active in its last readable version, and a notice under Repairs names alerts that cannot be read at all.
- If nothing in the feed can be read, the entities become unavailable instead of showing 0 alerts.
- New notice under Repairs when Alertswiss still answers but has not updated its alerts for more than half an hour.
- A natural hazard warning without a readable level is shown as unknown instead of 0.

## 1.12.0 — 2026-12-17

Alerts follow you when you are out, and you can hear of the ones next door.

- **New: people on the move.** Choose persons under *Configure*, and each gets its own *affected* sensor and event entity that follow their position: you hear of an alert issued where they are, and when they travel into the area of an active one. It needs a location in Home Assistant, such as a phone with the Companion app. The position never leaves Home Assistant.
- **New: alerts nearby.** Under *Configure* you can set a distance of up to 50 km. The event entities then also report alerts whose area ends that close to your home, one of your zones or a person on the move, with the distance and whether the place itself is affected. Off by default, so nothing changes unless you want it. If you use the blueprint *notify on every alert for a place*, import it again: it then writes the distance into the title.
- **Platinum** on the Home Assistant quality scale: the whole integration is strictly typed, and mypy checks it on every push. Nothing changes for your entities, settings or automations.

## 1.11.0 — 2026-12-16

No alert goes unnoticed any more, and not only for your home.

- **New: an event for every single alert.** The event entity *Alert for the home location* reports when an alert is issued, escalated (information → warning → alarm), updated, ended with an all-clear or no longer listed, each with the text of that very alert. Until now a second alert stayed silent while a first one was active, and so did an escalation. What was announced is stored: a restart or an outage of the feed repeats nothing and loses nothing.
- **New: the official all-clear**, with the authority's own text, as an event.
- **New: more places.** Choose any Home Assistant zones under *Configure*: work, a holiday home, your parents' place. Each gets its own *affected* sensor and its own event entity.
- **New trigger: *Danger level reached*** for the natural-hazard levels, for example forest fire danger level 4.
- **Two new blueprints:** *notify on every alert for a place* and *notify on a natural-hazard danger level*. The older home blueprint keeps working; the new one is the better choice.
- **Fixed: *Alert for the home location started* ignored a second alert** while the first one was active. If you use this trigger, it now fires for each alert.
- **Fixed: an alert with an unknown severity was hidden**, even at the lowest setting. It is now always shown, on the cards too.
- **Fixed: one source held up the other.** When naturgefahren.ch did not answer while Home Assistant started, the Alertswiss alerts did not start either, and the other way round. Each source now starts on its own.
- **Fixed: one malformed entry in the feed made all alerts unavailable.** It is now skipped and named in the log once.
- **Changed: new installations refresh every 2 minutes** instead of every 10. Your own setting stays as it is; you can change it under *Configure*.
- Entity ids and unique ids of the existing entities are unchanged. The card file changed: reload the dashboard once if a card looks old.

## 1.10.1 — 2026-12-15

- **README rewritten.** Short highlights at the top, the features as chapters of their own before the installation, then automations and troubleshooting. All links are full links, so they also work where the README is shown outside GitHub.
- Nothing changes in how the integration works.

## 1.10.0 — 2026-12-01

- **Quality scale: Gold.** The icons of all entities now come from the translation files (`icons.json`) instead of the code, the two errors a refresh can end with (Alertswiss or the Natural Hazards Portal cannot be read) carry a translated message in German, English, French and Italian, and the diagnostic sensor *Feed heartbeat age* is disabled by default.
- **What you notice:** nothing on an existing installation. Entity ids, names, values, units and history are unchanged, and *Feed heartbeat age* stays enabled where it already exists; only new installations start with it disabled (enable it on the *Alertswiss* device page). One detail for templates: the entities no longer carry an `icon` state attribute, since Home Assistant now takes the icon from the integration's icon file; the icons shown are the same as before.

## 1.9.1 — 2026-11-30

- **The card updates itself.** The card file is no longer cached by the browser for 31 days: the browser now asks Home Assistant on every page load whether the file has changed and gets a short "not modified" until an update of the integration brings a new one. Existing resource entries keep working as they are, with or without a `?v=…` at the end. Right after this update a browser can still hold the old copy; one hard reload (Ctrl+F5, or "Reset frontend cache" in the Companion app) settles that for good. The images of the card keep their long cache.

## 1.9.0 — 2026-11-24

- **Hazard maps for cards.** The integration now offers the danger level of every region for forest fire, flood and drought to dashboard cards. The *Switzerland* card of [Swiss Meteo](https://github.com/prusuino/ha_swiss_meteo) (1.9.0 or newer) shows them as layers. The data is the open geodata of the Federal Office for the Environment FOEN; it is read only when a card asks, kept for half an hour and then only transferred again when it changed (0.1 to 1 MB per map).
- No new entities and nothing to configure.

## 1.8.2 — 2026-11-24

- **Diagnostics without distances.** The diagnostics download no longer contains distances: the state of the map markers (their distance from the home zone), distance sensors and every distance field are redacted, like the coordinates already were. The points they lead to are public, so a handful of distances was enough to work out where they were measured from. If you posted a diagnostics file publicly, consider removing it.

## 1.8.1 — 2026-11-23

- **Fixed: an alert published during a feed outage did not fire the triggers.** While Alertswiss cannot be reached the entities are unavailable, and Home Assistant ignores every change out of "unavailable". An alert for the home location that appeared during such an outage switched the sensor from unavailable to on, and *Alert for the home location started* stayed silent; *Alert count increased* and *cleared* had the same gap. The triggers now compare with the state before the outage: a new alert fires, one that was already active does not fire a second time, and *cleared* fires only when there was an alert before.

## 1.8.0 — 2026-11-23

Checked against the live Alertswiss feed of 23 November 2026 (eight alerts, all four languages).

- **Fixed: alerts whose area is a circle were missed.** Alertswiss describes an area as a polygon or as a circle around a point (a closed road, a single building). Circles were ignored: such an alert never counted for the home location, had no map marker and no distance. A home inside the circle is now reported as affected, and the alert gets its marker at the circle's centre.
- **Fixed: zones cut out of an area counted as affected.** An area can exclude zones inside it; a home in such a zone is no longer reported as affected.
- **Fixed: links without "https://" were lost.** Authorities often enter a bare address such as `www.example.ch`; the cards showed no link then. Such addresses now get `https://`. The further links an authority attaches are available as the attribute `links` (address and text) and shown on the alert card.
- **Changed: the canton comes from the feed.** The canton of an alert (`canton_code`, used for the coat of arms and the canton filter of the cards) is read from the area's region code instead of being guessed from the publisher's name, which stays the fallback. The new attribute `cantons` lists all of them when an alert spans several.
- **New: contact and machine translation.** The home-affected sensor carries the authority's `contact` text; `machine_translated` tells when Alertswiss translated an alert automatically. The alert card shows both.
- **New: `onset` on the natural-hazard sensors**, the time a warning begins, next to `expires`.
- **Quality scale Silver.** Parallel updates are declared and the test suite grew from 12 to 54 tests covering 98 % of the code; the test workflow fails below 95 %. The card file changed: reload the dashboard with Ctrl+F5 / Cmd+Shift+R if the alert card does not show the new lines.

## 1.7.3 — 2026-11-19

- The Home Assistant Marketplace lists the integration under *Weather & alerts → Public warnings*. The repository is marked as made for Switzerland. Nothing changes in how the integration works.

## 1.7.2 — 2026-11-09

- **Card hardening.** The cards no longer trust attribute values: alert links are only rendered when they are http(s) URLs, the canton coat of arms is only loaded for a known canton code, the distance is coerced to a number and the severity colour lookup matches own keys only. Follow-up to the HACS review of Swiss Lottery by @frenck.

## 1.7.1 — 2026-11-09

- **Version on the service card.** The integration's version now appears on its service card under Settings → Devices & services, where the entities are listed.

## 1.7.0 — 2026-11-09

- **Quality scale Bronze.** The integration keeps its coordinators in the config entry's runtime data, the README gained removal instructions and a quality-scale section, and the manifest declares the **bronze** tier. A test suite (alert parsing, canton detection, point-in-area test, postal code lookup, hazard level aggregation, config flow with source and postal code checks, unreachable feed, single entry and the options flow) runs on every push. No change to entities or configuration.

## 1.6.0 — 2026-11-08

- **New: repair notices.** A notice under **Settings → Repairs** when Alertswiss or the natural hazard portal has not answered for three refreshes in a row (it clears itself with the next successful refresh), and when the configured postal code is unknown to the hazard portal, with a pointer to *Configure*. In all four languages.

## 1.5.1 — 2026-11-06

- **Fixed: the diagnostics download could contain private values.** The entry's unique id went out unredacted: depending on the integration it holds the coordinates of the entry or, for a VKF entry of Swiss Hail Protection, the device serial. The text of the last error could also repeat a request URL. The unique id, the entry title and the entry's name and location fields are now redacted, and only the type of the last error is reported. If you have shared a diagnostics file from the previous version, consider it exposed.

## 1.5.0 — 2026-11-06

- **New: diagnostics download.** The entry menu under **Settings → Devices & services** offers *Download diagnostics*: the entry's configuration, what was last fetched and the current state of its entities, with coordinates, credentials and other personal values redacted and long lists cut. Attach it to an issue report.

## 1.4.0 — 2026-11-06

- **New: triggers and conditions in the automation editor** (Home Assistant 2026.10 / 2026.11 or newer). *Alert for the home location started*, *… cleared* and *Alert count increased* appear in the trigger list, *Home location is affected* and *… is not affected* in the condition list, in all four languages. Each targets the integration's own entities, with the usual *for* and behaviour options. On older versions the entries are simply not offered.
- **New: a blueprint, *notify on an alert for the home location*.** One-click import from the README: picks the "home location affected" sensor and your phone, and sends title, publisher, description and the official behaviour instructions; an action field takes your own steps with the text as `{{ message }}`.

## 1.3.2 — 2026-11-05

- **Maintenance release for the Home Assistant Marketplace.** Home Assistant 2026.11 replaces HACS with the built-in Marketplace (Settings → Marketplace); the README now describes installation and updates through it. The release ships the integration as a zip asset, which the Marketplace (and HACS) download in one piece.
- **Changed: the declared minimum Home Assistant version is 2025.4** (was 2024.12). The code itself needs nothing newer than before; this aligns the floor across the author's integrations to the version they are tested against.
- No functional changes. Existing entities, their ids and your configuration are unchanged.

## 1.3.1 — 2026-08-29

- **Fixed: `map: false` now removes the map.** The option only dropped a view with the path `map`. This integration's strategy places the map as a section inside its single view, so the option had no visible effect. The bundled strategy core (1.1.1) now also strips map cards out of every view, and a section left with nothing but its heading goes with them — the map section disappears, in the dashboard strategy and in the view strategy alike.
- **Fixed: `max_columns` is honoured by the view strategy.** The view flavour hardcoded two columns and discarded the option; it now uses it, and falls back to the generated view's own column count when the option is missing or invalid.
- **Fixed: the view strategy dropped the header.** The header text above the sections was lost when the strategy filled a single view of your own dashboard; it is kept now.
- **Fixed: the published time of an alert is HTML-escaped like every other feed value.** When a date could not be parsed, the alert card and the list card fell back to the raw string from the feed and inserted it into the page unescaped. The Alertswiss feed has always delivered parsable dates, so nothing has shown up wrongly — but the escaping now holds for every feed-derived value without exception.
- README: the option table describes what `title`, `max_columns` and `map: false` do in this integration's layout, and that the same options apply when the strategy fills a single view.
- Nothing to do on your side. The card file changed: if the old copy is still served after the update, do a hard reload or raise the `?v=` on the resource URL (e.g. `?v=1.3.1`).

## 1.3.0 — 2026-08-29

- **Fixed: map markers go unavailable while the Alertswiss feed is unreachable**, as the sensors already did. Until now a marker kept showing its last known alert indefinitely, however stale the data behind it was; it now follows the feed and comes back by itself once the feed does.
- **Fixed: expired alerts left dead markers behind.** When an alert expired, its marker was taken off the map but its entity registry entry stayed and came back on every restart as an `unavailable` entity flagged *restored* — over time that added up to dozens of dead `geo_location.*` entities. Expired alerts are now removed from the entity registry too, and existing leftovers are cleaned up once on the next start. Nothing to do on your side; markers of alerts that are still live are untouched.
- **New: strategy options.** Keys under `strategy:` are now honoured — `map: false`, `title`, `max_columns`. Unknown keys are ignored, so a typo cannot break the dashboard.
- **New: view strategy.** Next to the dashboard strategy the card file now also registers `ll-strategy-view-...`, so a single view of your own dashboard can be filled by the strategy (`views: - strategy: {type: custom:...}`) while every other view stays hand-editable. Until now the only way to change anything was *Take control*, which permanently stops the dashboard from following your config entries.
- Documented: an entity id follows the localized entity name (`sensor.alertswiss_active_alerts_switzerland` on an English instance, `sensor.alertswiss_aktive_meldungen_schweiz` on a German one), so it differs between installations, and a map marker's id follows the alert title. The README now shows how to look up the ids and how to address markers independently of the language — the map card's `geo_location_sources` and the `source` attribute in templates.
- README: the installation instructions now describe the HACS default listing, with a My Home Assistant button that opens the integration directly in HACS.
- Nothing to do on your side: no migration runs, no configuration changes, and every live entity keeps its entity id and its history — the only entities that disappear are the dead markers described above.

## 1.2.0

The integration no longer creates or deletes dashboards and Lovelace
resources. Writing into another component's storage is not something an
integration should do on its own initiative, and the previous implementation
relied on internal Home Assistant APIs that carry no stability guarantee.

**Breaking:**

- The automatically created "Alerts" dashboard is gone. Existing dashboards
  are left untouched — this release simply stops creating, extending and
  deleting them. If you want to keep the dashboard you already have, do
  nothing; it is now yours to edit freely.
- The bundled cards are no longer registered as a Lovelace resource
  automatically. Register the file once under **Settings → Dashboards → ⋮ →
  Resources** with the URL `/swiss_public_alerts/static/alertswiss-ticker-card.js`
  and type *JavaScript module*.

**New:**

- A **dashboard strategy** replaces the auto-created dashboard. It builds the
  same layout — ticker, "At home" section, map, full list, and the natural
  hazard levels when enabled — but generates it in the browser at display
  time, without writing anything to your Lovelace storage. Create an empty
  dashboard and set `strategy: {type: custom:swiss-public-alerts}` in the raw
  configuration editor; the README has step-by-step instructions. Unlike a
  copied YAML config, it follows along when config entries are added or
  removed.

**Fixed:**

- Map marker entities that a user made visible by hand are no longer hidden
  again on every restart. New entities are still hidden by default so they
  don't flood the auto-generated overview map; existing ones are no longer
  rewritten.

**Other:**

- Minimum Home Assistant version declared as 2024.12.0, matching what the
  options flow actually requires. It was previously declared as 2024.7.0,
  where the options dialog would have failed.

## 1.1.0

- New optional data source: natural hazard danger levels from the Natural
  Hazards Portal of the Confederation (naturgefahren.ch — MeteoSwiss, FOEN,
  SLF, SED)
- Data sources are selectable during setup and in the options (default:
  Alertswiss only, existing installations are unaffected)
- One sensor per hazard process (wind, thunderstorm, rain, snow, slippery
  roads, heat wave, frost, forest fire, flood, avalanches, drought,
  earthquake) with the official danger level 1–5 as state (0 = no warning),
  plus a "highest danger level" sensor across all processes
- Location matching via Swiss postal code using the portal's own warning
  regions (separate region systems per specialist agency)
- Outlook (pre-warning) levels, expiry time, and the official description
  text as sensor attributes

## 1.0.1

- Declare `http` and `lovelace` as manifest dependencies (hassfest validation)

## 1.0.0

Initial release.

- Polls the public Alertswiss feed (10-minute default interval, configurable)
- Point-in-polygon matching of the official alert area polygons against the
  Home Assistant home location — "home affected" as a binary sensor with the
  full alert (description, instructions, link) as attributes
- Sensors for all active alerts in Switzerland and for alerts covering the
  home location, each with per-alert summaries (canton, severity, published
  time, distance from home)
- Map markers (`geo_location`) with Alertswiss-style severity symbols,
  hidden from auto-generated maps and shown only on explicit map cards
- Three bundled Lovelace cards with visual editors: scrolling ticker,
  home-alert detail view (with paging), filterable alert list — filters by
  canton, distance from home, and minimum severity
- Automatically created "Alerts" dashboard (removed again with the
  integration)
- Cantonal coat-of-arms support in all cards
- German, English, French, and Italian translations
- Filters out test alerts and all-clear messages; nationwide alerts always
  pass the card filters
