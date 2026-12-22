"""Client for the Alertswiss public alert feed."""

from __future__ import annotations

import html
import logging
import math
import re
from dataclasses import dataclass, field
from typing import Any
from datetime import datetime

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import (
    ALERT_URL_TEMPLATE,
    CANTON_KEYWORDS,
    DEFAULT_TIMEOUT,
    FEED_URL_TEMPLATE,
    SEVERITY_UNKNOWN,
)

_LOGGER = logging.getLogger(__name__)

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t\r\f\v ]+")

EARTH_RADIUS_KM = 6371.0088

# Longest keywords first so e.g. "appenzell ausserrhoden" wins over "uri".
_CANTON_PATTERNS = [
    (re.compile(rf"\b{re.escape(kw)}\b"), code)
    for kw, code in sorted(CANTON_KEYWORDS.items(), key=lambda kv: -len(kv[0]))
]


def detect_canton(publisher: str | None) -> str | None:
    """Derive the two-letter canton code from a publisher name."""
    if not publisher:
        return None
    text = publisher.lower()
    for pattern, code in _CANTON_PATTERNS:
        if pattern.search(text):
            return code
    return None


def alert_key(identifier: str) -> str:
    """The part of an alert's id that stays the same when it is revised.

    Alertswiss counts the revisions at the end: "POA-1230374063-4" replaces
    "POA-1230374063-3". An id of another shape is its own key.
    """
    match = re.fullmatch(r"(POA-\d+)-\d+", identifier)
    return match.group(1) if match else identifier


class AlertswissApiError(Exception):
    """Raised when the Alertswiss feed cannot be fetched or parsed."""


def _clean_text(value: str | None) -> str:
    """Strip HTML tags and normalize whitespace."""
    if not value:
        return ""
    text = _TAG_RE.sub(" ", value)
    text = html.unescape(text)
    return _WS_RE.sub(" ", text).strip()


def _text_in(value: Any, key: str) -> str:
    """The text of a field that the feed wraps in an object; a bare text is
    taken as it is."""
    if isinstance(value, dict):
        value = value.get(key)
    return _clean_text(value) if isinstance(value, str) else ""


def _is_test(item: dict[str, Any]) -> bool:
    return bool(item.get("testAlert") or item.get("technicalTestAlert"))


def _parse_published(reference: str | None) -> datetime | None:
    """Extract the ISO timestamp from the CAP reference field.

    The reference has the form "sender,identifier,2026-07-17T12:18:25+02:00";
    the localized "sent"/"publishDate" strings are not machine-readable.
    """
    if not reference:
        return None
    try:
        return datetime.fromisoformat(reference.rsplit(",", 1)[-1])
    except ValueError:
        return None


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two WGS84 points in kilometers."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def _ring(pairs: Any) -> tuple[tuple[float, float], ...]:
    """The (lat, lon) vertices of a coordinate list; unreadable pairs are skipped."""
    coords = []
    for pair in pairs or []:
        try:
            coords.append((float(pair[0]), float(pair[1])))
        except (TypeError, ValueError, IndexError):
            continue
    return tuple(coords)


def _web_link(value: str | None) -> str | None:
    """A link as the feed gives it, made usable.

    Authorities often enter a bare host ("www.example.ch"); that gets https.
    Anything that is not a web address (mailto:, javascript:, text) is dropped.
    """
    link = (value or "").strip()
    if not link or any(c.isspace() for c in link):
        return None
    if re.match(r"^https?://", link, re.I):
        return link
    if re.match(r"^www\.[\w.-]+\.[a-z]{2,}(/.*)?$", link, re.I):
        return "https://" + link
    return None


def _point_in_polygon(lat: float, lon: float, polygon: tuple[tuple[float, float], ...]) -> bool:
    """Ray-casting point-in-polygon test on (lat, lon) vertex tuples."""
    inside = False
    n = len(polygon)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        yi, xi = polygon[i]
        yj, xj = polygon[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _km_to_ring(lat: float, lon: float, ring: tuple[tuple[float, float], ...]) -> float:
    """Distance from a point to the nearest edge of an outline.

    On a plane laid through the point: exact enough over the distances asked
    for here (metres over tens of kilometres).
    """
    north = EARTH_RADIUS_KM * math.pi / 180
    east = north * math.cos(math.radians(lat))
    points = [((p_lon - lon) * east, (p_lat - lat) * north) for p_lat, p_lon in ring]
    nearest = math.inf
    for index, (bx, by) in enumerate(points):
        ax, ay = points[index - 1]
        dx, dy = bx - ax, by - ay
        length = dx * dx + dy * dy
        along = min(1.0, max(0.0, -(ax * dx + ay * dy) / length)) if length else 0.0
        nearest = min(nearest, math.hypot(ax + along * dx, ay + along * dy))
    return nearest


@dataclass(frozen=True)
class Alert:
    """One active Alertswiss alert."""

    identifier: str
    title: str
    description: str
    event: str
    severity: str
    publisher: str
    published: datetime | None
    link: str
    instructions: tuple[str, ...]
    area_descriptions: tuple[str, ...]
    nation_wide: bool
    all_clear: bool
    polygons: tuple[tuple[tuple[float, float], ...], ...] = field(repr=False)
    centroid: tuple[float, float] | None
    canton_code: str | None
    # Zones cut out of a polygon, one tuple of rings per entry of `polygons`.
    holes: tuple[tuple[tuple[tuple[float, float], ...], ...], ...] = field(default=(), repr=False)
    # Areas given as a circle: (lat, lon, radius in km).
    circles: tuple[tuple[float, float, float], ...] = field(default=(), repr=False)
    cantons: tuple[str, ...] = ()
    links: tuple[tuple[str, str], ...] = ()
    contact: str = ""
    machine_translated: bool = False

    def covers(self, lat: float, lon: float) -> bool:
        """Whether the given location lies inside any affected area.

        An area is a polygon, minus the zones the authority cut out of it,
        or a circle around a point.
        """
        if self.nation_wide:
            return True
        for index, poly in enumerate(self.polygons):
            if not _point_in_polygon(lat, lon, poly):
                continue
            holes = self.holes[index] if index < len(self.holes) else ()
            if not any(_point_in_polygon(lat, lon, hole) for hole in holes):
                return True
        return any(haversine_km(lat, lon, c_lat, c_lon) <= radius for c_lat, c_lon, radius in self.circles)

    def area_distance_km(self, lat: float, lon: float) -> float | None:
        """Distance from the given location to the edge of the nearest
        affected area: 0 inside of it, None for an alert without an area."""
        if self.covers(lat, lon):
            return 0.0
        rings = [ring for ring in self.polygons if len(ring) >= 3]
        rings += [hole for holes in self.holes for hole in holes if len(hole) >= 3]
        distances = [_km_to_ring(lat, lon, ring) for ring in rings]
        distances += [haversine_km(lat, lon, c_lat, c_lon) - radius for c_lat, c_lon, radius in self.circles]
        return min(distances, default=None)

    def distance_km(self, lat: float, lon: float) -> float | None:
        """Distance from the given location to the alert area centroid."""
        if self.centroid is None:
            return None
        return haversine_km(lat, lon, self.centroid[0], self.centroid[1])

    @property
    def summary(self) -> dict[str, Any]:
        """Compact representation for entity attributes."""
        return {
            "identifier": self.identifier,
            "title": self.title,
            "event": self.event,
            "severity": self.severity,
            "publisher": self.publisher,
            "published": self.published.isoformat() if self.published else None,
            "areas": list(self.area_descriptions),
            "nation_wide": self.nation_wide,
            "canton_code": self.canton_code,
            "cantons": list(self.cantons),
            "link": self.link,
            "links": [{"href": href, "text": text} for href, text in self.links],
            "machine_translated": self.machine_translated,
        }


@dataclass(frozen=True)
class FeedData:
    """Parsed state of the Alertswiss feed."""

    alerts: tuple[Alert, ...]
    heartbeat_age_seconds: float | None
    # Ids of alerts that are in the feed, but that nothing readable is known of.
    unreadable: tuple[str, ...] = ()


class AlertswissClient:
    """Minimal async client for the Alertswiss JSON feed."""

    def __init__(self, session: ClientSession, language: str) -> None:
        self._session = session
        self.language = language
        self._unreadable: set[str] = set()
        self._last: dict[str, Alert] = {}

    async def async_fetch(self) -> FeedData:
        """Fetch and parse the current feed."""
        url = FEED_URL_TEMPLATE.format(language=self.language)
        try:
            async with self._session.get(
                url, timeout=ClientTimeout(total=DEFAULT_TIMEOUT)
            ) as resp:
                resp.raise_for_status()
                raw = await resp.json(content_type=None)
        except (ClientError, TimeoutError) as err:
            raise AlertswissApiError(f"Error fetching Alertswiss feed: {err}") from err

        if not isinstance(raw, dict) or not isinstance(raw.get("alerts"), list):
            raise AlertswissApiError("Unexpected Alertswiss feed structure")

        heartbeat_ms = raw.get("heartbeatAgeInMillis")
        heartbeat = heartbeat_ms / 1000 if isinstance(heartbeat_ms, (int, float)) else None

        alerts = []
        unreadable = []
        readable = 0
        for item in raw["alerts"]:
            try:
                if not isinstance(item, dict) or not (_is_test(item) or item.get("identifier")):
                    raise ValueError("no identifier")
                alert = self._parse_alert(item)
            except (AttributeError, TypeError, ValueError) as err:
                # One malformed entry must not hide the others, and it is no
                # end of the alert either: the version before goes on.
                identifier = str(item.get("identifier")) if isinstance(item, dict) else "?"
                if identifier not in self._unreadable:
                    self._unreadable.add(identifier)
                    _LOGGER.warning("Alertswiss alert %s could not be read: %r", identifier, err)
                if (before := self._last.get(alert_key(identifier))) is not None:
                    alerts.append(before)
                else:
                    unreadable.append(identifier)
                continue
            readable += 1
            if alert is not None:
                alerts.append(alert)
        if unreadable and not readable:
            # Not one bad entry but another format: that is no quiet day.
            raise AlertswissApiError("None of the alerts in the feed could be read")
        self._last = {alert_key(alert.identifier): alert for alert in alerts}
        return FeedData(tuple(alerts), heartbeat, tuple(unreadable))

    def _parse_alert(self, item: Any) -> Alert | None:
        """Parse one alert, skipping test alerts and malformed entries."""
        if not isinstance(item, dict):
            return None
        if _is_test(item):
            return None
        identifier = item.get("identifier")
        if not identifier:
            return None

        polygons: list[tuple[tuple[float, float], ...]] = []
        holes: list[tuple[tuple[tuple[float, float], ...], ...]] = []
        circles: list[tuple[float, float, float]] = []
        cantons: list[str] = []
        area_descriptions: list[str] = []
        for area in item.get("areas") or []:
            if not isinstance(area, dict):
                continue
            desc = _text_in(area.get("description"), "description")
            if desc:
                area_descriptions.append(desc)
            for poly in area.get("polygons") or []:
                coords = _ring(poly.get("coordinates"))
                if len(coords) < 3:
                    continue
                polygons.append(coords)
                holes.append(tuple(
                    ring
                    for exclude in poly.get("excludes") or []
                    if len(ring := _ring((exclude or {}).get("coordinates"))) >= 3
                ))
            for circle in area.get("circles") or []:
                try:
                    center = circle["centerPosition"]
                    radius = float(circle["radius"])  # kilometres, as in CAP
                    circles.append((float(center[0]), float(center[1]), radius))
                except (KeyError, TypeError, ValueError, IndexError):
                    continue
            for region in area.get("regions") or []:
                code = str((region or {}).get("region") or "").strip().lower()
                if re.fullmatch(r"[a-z]{2}", code) and code not in cantons:
                    cantons.append(code)

        if not polygons and not circles and not item.get("nationWide") and any(
            area.get("polygons") or area.get("circles") for area in item.get("areas") or [] if isinstance(area, dict)
        ):
            raise ValueError("no area could be read")

        centroid = None
        vertices = [pt for poly in polygons for pt in poly] + [(c[0], c[1]) for c in circles]
        if vertices:
            centroid = (
                sum(p[0] for p in vertices) / len(vertices),
                sum(p[1] for p in vertices) / len(vertices),
            )

        instructions = tuple(
            text
            for entry in item.get("instructions") or []
            if (text := _text_in(entry, "text"))
        )

        publisher = _clean_text(item.get("publisherName"))
        links = tuple(
            (href, _clean_text(entry.get("text")) or href)
            for entry in item.get("links") or []
            if isinstance(entry, dict) and (href := _web_link(entry.get("href")))
        )
        # The canton as the feed names it for the area; the publisher's name
        # is the fallback for alerts without a region.
        canton_code: str | None
        if item.get("nationWide"):
            canton_code = "ch"
        elif len(cantons) == 1:
            canton_code = cantons[0]
        else:
            canton_code = detect_canton(publisher) or (cantons[0] if cantons else None)
        return Alert(
            identifier=identifier,
            title=_text_in(item.get("title"), "title") or identifier,
            description=_text_in(item.get("description"), "description"),
            event=_clean_text(item.get("event")),
            severity=item.get("severity") or SEVERITY_UNKNOWN,
            publisher=publisher,
            published=_parse_published(item.get("reference")),
            link=_web_link(item.get("link"))
            or (links[0][0] if links else None)
            or ALERT_URL_TEMPLATE.format(language=self.language, identifier=identifier),
            instructions=instructions,
            area_descriptions=tuple(area_descriptions),
            nation_wide=bool(item.get("nationWide")),
            all_clear=bool(item.get("allClear")),
            polygons=tuple(polygons),
            centroid=centroid,
            canton_code=canton_code,
            holes=tuple(holes),
            circles=tuple(circles),
            cantons=tuple(cantons),
            links=links,
            contact=_text_in(item.get("contact"), "contact"),
            machine_translated=bool(item.get("gtransOrigin")),
        )
