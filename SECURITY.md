# Security Policy

## Supported Versions

Only the latest release is supported. Please update to the latest version before reporting an issue.

## Reporting a Vulnerability

What it contacts: `alertswiss.ch` for the alerts, `naturgefahren.ch` for the danger levels (when switched on), and — only when a dashboard card asks for a hazard map — `data.geo.admin.ch` for the open geodata of the FOEN. The requests carry no location: the feed always covers all of Switzerland, and the positions of your home, zones and (when you choose them) persons are compared with it inside your Home Assistant. The file it keeps (`.storage/swiss_public_alerts.<entry id>`) holds which alerts were announced for which place, no coordinates. The maps are served to signed-in users of your Home Assistant under `/api/swiss_public_alerts/hazard_map`.

This integration only reads publicly published data from its official Swiss data source over HTTPS — it does not handle credentials, pass on personal data, or have write access to any external system. If you still believe you have found a security issue (e.g. in how data is parsed or how entities are exposed), please report it privately via [GitHub Security Advisories](../../security/advisories/new) rather than opening a public issue.

For anything that is not security-sensitive (bugs, feature requests), please use the regular [Issues](../../issues) tab instead.

A voice assistant with a language model can use this integration, from Home Assistant 2026.10 on. What is asked, and the answer, then go to the model the user has chosen, which may run in a cloud. Which places and persons are watched, and whether an alert affects them, is passed on only where their *affected* sensor is exposed to the assistant; the place of the danger levels only where the sensor for the highest level is.
