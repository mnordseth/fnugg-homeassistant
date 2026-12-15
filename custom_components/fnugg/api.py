"""Small async client for the public fnugg.no API (no Home Assistant imports)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import aiohttp

from .const import API_BASE, SITE_BASE

TIMEOUT = aiohttp.ClientTimeout(total=20)


class FnuggError(Exception):
    """The API could not be reached or returned something unexpected."""


class FnuggNotFound(FnuggError):
    """No resort with that id."""


def _parse_dt(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@dataclass(slots=True)
class Run:
    """A lift or a slope."""

    name: str
    is_open: bool
    difficulty: str | None


@dataclass(slots=True)
class Forecast:
    """One forecast period (fnugg gives one per day, at 12:00 UTC)."""

    time: datetime | None
    symbol: str | None
    temperature: float | None
    temp_low: float | None
    temp_high: float | None
    precipitation: float | None
    wind_speed: float | None
    wind_bearing: float | None


@dataclass(slots=True)
class Snowfall:
    """New-snow history for one zone, from the resort's daily weather reports."""

    last_week: float | None  # cm, same as "Siste uke" on fnugg.no
    last_five_months: float | None  # cm
    last_snowfall: datetime | None  # time of the latest report with new snow
    last_snowfall_amount: float | None  # cm reported then

    @classmethod
    def from_api(cls, data: dict[str, Any], zone: str) -> Snowfall:
        """Build from /search?type=weather_report for one resort and zone.

        If the reports carry a single zone under another name, use it; never
        borrow another zone's numbers when the resort reports several.
        """
        aggs = data.get("aggregations") or {}

        def total(key: str) -> float | None:
            buckets = ((aggs.get(key) or {}).get("zone") or {}).get("buckets") or []
            bucket = next((b for b in buckets if b.get("key") == zone), None)
            if bucket is None and len(buckets) == 1:
                bucket = buckets[0]
            return _num(((bucket or {}).get("sum") or {}).get("value"))

        reports = [
            h.get("_source") or {} for h in ((data.get("hits") or {}).get("hits") or [])
        ]
        zones = {r.get("zone") for r in reports}
        if zone in zones or len(zones) > 1:
            reports = [r for r in reports if r.get("zone") == zone]
        latest: tuple[datetime, float] | None = None
        for r in reports:
            amount = _num((r.get("snow") or {}).get("today"))
            when = _parse_dt(r.get("last_updated"))
            if amount and amount > 0 and when and (latest is None or when > latest[0]):
                latest = (when, amount)

        return cls(
            last_week=total("snowfall_last_week"),
            last_five_months=total("snowfall_last_five_months"),
            last_snowfall=latest[0] if latest else None,
            last_snowfall_amount=latest[1] if latest else None,
        )


@dataclass(slots=True)
class Zone:
    """Current conditions for one weather zone ("top" or "bottom").

    fnugg's "combined" report: the resort's own report merged with yr.no.
    """

    snow_depth_slope: float | None
    snow_depth_terrain: float | None
    snow_today: float | None
    temperature: float | None
    temp_low: float | None
    temp_high: float | None
    wind_speed: float | None
    wind_bearing: float | None
    wind_description: str | None
    precipitation: float | None
    pressure: float | None
    symbol: str | None
    condition_description: str | None
    powder_alarm: bool
    reporter: str | None
    report_updated: datetime | None
    snowfall: Snowfall | None = None  # filled in separately, see get_snowfall

    @classmethod
    def from_api(cls, now: dict[str, Any]) -> Zone:
        snow = now.get("snow") or {}
        temp = now.get("temperature") or {}
        wind = now.get("wind") or {}
        return cls(
            snow_depth_slope=_num(snow.get("depth_slope")),
            snow_depth_terrain=_num(snow.get("depth_terrain")),
            snow_today=_num(snow.get("today")),
            temperature=_num(temp.get("value")),
            temp_low=_num(temp.get("minTemperature")),
            temp_high=_num(temp.get("maxTemperature")),
            wind_speed=_num(wind.get("mps")),
            wind_bearing=_num(wind.get("degree")),
            wind_description=wind.get("speed") or None,
            precipitation=_num(now.get("precipitation")),
            pressure=_num(now.get("pressure")),
            symbol=(now.get("symbol") or {}).get("name") or None,
            condition_description=now.get("condition_description") or None,
            powder_alarm=bool(now.get("powder_alarm")),
            reporter=now.get("reporter") or None,
            report_updated=_parse_dt(now.get("last_updated")),
        )


EMPTY_ZONE = Zone.from_api({})


@dataclass(slots=True)
class Resort:
    """The parts of a fnugg resort record the integration uses."""

    id: int
    name: str
    url: str
    latitude: float | None
    longitude: float | None
    is_open: bool
    opening_date: datetime | None
    closing_date: datetime | None
    opening_hours: dict[str, Any]
    lifts: list[Run]
    slopes: list[Run]
    lifts_open: int
    lifts_count: int
    slopes_open: int
    slopes_count: int
    last_updated: datetime | None
    slope_map_url: str | None
    # Current conditions per weather zone. Most resorts have only "top";
    # 26 of them also report "bottom".
    zones: dict[str, Zone]
    main_zone: str  # the zone fnugg.no shows first (default_weather_zones)
    forecast: list[Forecast] = field(default_factory=list)  # whole resort

    @property
    def now(self) -> Zone:
        """Conditions in the main zone."""
        return self.zones.get(self.main_zone, EMPTY_ZONE)

    @property
    def other_zones(self) -> list[str]:
        return [z for z in self.zones if z != self.main_zone]

    @classmethod
    def from_api(cls, src: dict[str, Any]) -> Resort:
        """Build from the `_source` object of /get/resort/<id>."""

        def runs(block: dict[str, Any] | None) -> list[Run]:
            out = []
            for item in (block or {}).get("list") or []:
                diff = item.get("slope_difficulty")
                out.append(
                    Run(
                        name=str(item.get("name", "")).strip(),
                        # status comes as the string "1"/"0"
                        is_open=str(item.get("status")) == "1",
                        difficulty=None if diff in (None, "", "uknown", "unknown") else diff,
                    )
                )
            return out

        conditions = src.get("conditions") or {}
        combined = {
            name: Zone.from_api(data)
            for name, data in (conditions.get("combined") or {}).items()
            if name and isinstance(data, dict)
        }
        main = src.get("default_weather_zones") or "top"
        if main not in combined:
            main = next(iter(combined), "top")

        forecast = []
        for f in (conditions.get("forecast") or {}).get("long_term") or []:
            ft = f.get("temperature") or {}
            fw = f.get("wind") or {}
            forecast.append(
                Forecast(
                    time=_parse_dt((f.get("period") or {}).get("from")),
                    symbol=(f.get("symbol") or {}).get("name") or None,
                    temperature=_num(ft.get("value")),
                    temp_low=_num(ft.get("minTemperature")),
                    temp_high=_num(ft.get("maxTemperature")),
                    precipitation=_num(f.get("precipitation")),
                    wind_speed=_num(fw.get("mps")),
                    wind_bearing=_num(fw.get("degree")),
                )
            )

        lifts = src.get("lifts") or {}
        slopes = src.get("slopes") or {}
        location = src.get("location") or {}
        lift_list = runs(lifts)
        slope_list = runs(slopes)

        return cls(
            id=int(src["id"]),
            name=(src.get("name") or f"Resort {src['id']}").strip(),
            url=SITE_BASE + (src.get("site_path") or "/"),
            latitude=_num(location.get("lat")),
            longitude=_num(location.get("lon")),
            is_open=bool(src.get("resort_open")),
            opening_date=_parse_dt(src.get("resort_opening_date")),
            closing_date=_parse_dt(src.get("resort_closing_date")),
            opening_hours=src.get("opening_hours") or {},
            lifts=lift_list,
            slopes=slope_list,
            lifts_open=int(lifts.get("open", sum(r.is_open for r in lift_list))),
            lifts_count=int(lifts.get("count", len(lift_list))),
            slopes_open=int(slopes.get("open", sum(r.is_open for r in slope_list))),
            slopes_count=int(slopes.get("count", len(slope_list))),
            last_updated=_parse_dt(src.get("last_updated")),
            slope_map_url=(src.get("slope_map") or {}).get("image_full") or None,
            zones=combined,
            main_zone=main,
            forecast=forecast,
        )


@dataclass(slots=True)
class SearchHit:
    id: int
    name: str


class FnuggClient:
    """Talks to api.fnugg.no."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session

    async def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        try:
            async with self._session.get(
                f"{API_BASE}{path}", params=params, timeout=TIMEOUT
            ) as resp:
                if resp.status == 404:
                    raise FnuggNotFound(path)
                resp.raise_for_status()
                return await resp.json(content_type=None)
        except FnuggError:
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise FnuggError(f"Error fetching {path}: {err}") from err

    async def get_resort(self, resort_id: int) -> Resort:
        data = await self._get(f"/get/resort/{resort_id}")
        if not isinstance(data, dict) or not data.get("found") or "_source" not in data:
            raise FnuggNotFound(str(resort_id))
        try:
            return Resort.from_api(data["_source"])
        except (KeyError, TypeError, ValueError) as err:
            raise FnuggError(f"Unexpected data for resort {resort_id}: {err}") from err

    async def get_snowfall(
        self, resort_id: int, zones: list[str]
    ) -> dict[str, Snowfall]:
        """Per zone: snowfall last week / five months, and the latest snowfall."""
        data = await self._get(
            "/search",
            {
                "type": "weather_report",
                "facet": f"site:{resort_id}",
                "sort": "last_updated:desc",
                # Roughly two months of daily reports for one zone, one for two.
                "size": "120",
                "sourceFields": "zone,last_updated,snow.today",
            },
        )
        if not isinstance(data, dict):
            raise FnuggError(f"Unexpected snowfall data for resort {resort_id}")
        return {zone: Snowfall.from_api(data, zone) for zone in zones}

    async def search(self, query: str) -> list[SearchHit]:
        data = await self._get(
            "/search", {"q": query, "size": "50", "sourceFields": "id,name"}
        )
        hits = ((data or {}).get("hits") or {}).get("hits") or []
        return [
            SearchHit(id=int(h["_source"]["id"]), name=h["_source"]["name"])
            for h in hits
            if "_source" in h
        ]
