"""Weather entity for fnugg: current conditions plus the 5-day yr.no forecast."""

from __future__ import annotations

from homeassistant.components.weather import (
    ATTR_CONDITION_CLEAR_NIGHT,
    ATTR_CONDITION_CLOUDY,
    ATTR_CONDITION_FOG,
    ATTR_CONDITION_LIGHTNING_RAINY,
    ATTR_CONDITION_PARTLYCLOUDY,
    ATTR_CONDITION_POURING,
    ATTR_CONDITION_RAINY,
    ATTR_CONDITION_SNOWY,
    ATTR_CONDITION_SNOWY_RAINY,
    ATTR_CONDITION_SUNNY,
    Forecast,
    WeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.const import (
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import FnuggConfigEntry, FnuggCoordinator
from .entity import FnuggZoneEntity


def to_condition(symbol: str | None) -> str | None:
    """Map a fnugg/yr symbol name (e.g. "PartlyCloud", "LightSnow") to HA."""
    if not symbol:
        return None
    s = symbol.lower()
    if "thunder" in s:
        return ATTR_CONDITION_LIGHTNING_RAINY
    if "sleet" in s:
        return ATTR_CONDITION_SNOWY_RAINY
    if "snow" in s:
        return ATTR_CONDITION_SNOWY
    if "heavyrain" in s:
        return ATTR_CONDITION_POURING
    if "rain" in s or "drizzle" in s:
        return ATTR_CONDITION_RAINY
    if "fog" in s:
        return ATTR_CONDITION_FOG
    if "partly" in s or "fair" in s or "lightcloud" in s:
        return ATTR_CONDITION_PARTLYCLOUDY
    if "cloud" in s:
        return ATTR_CONDITION_CLOUDY
    if "night" in s or "clear" in s:
        return ATTR_CONDITION_CLEAR_NIGHT if "night" in s else ATTR_CONDITION_SUNNY
    if "sun" in s:
        return ATTR_CONDITION_SUNNY
    return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FnuggConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    resort = coordinator.data
    async_add_entities(
        FnuggWeather(coordinator, zone)
        for zone in [resort.main_zone, *resort.other_zones]
    )


class FnuggWeather(FnuggZoneEntity, WeatherEntity):
    """Current conditions per zone; the main zone also has the daily forecast."""

    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_wind_speed_unit = UnitOfSpeed.METERS_PER_SECOND
    # Norwegian forecasts use m/s; HA's metric default would be km/h.
    _attr_wind_speed_unit = UnitOfSpeed.METERS_PER_SECOND
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS

    def __init__(self, coordinator: FnuggCoordinator, zone: str) -> None:
        # Main zone: named after the device (resort). Others: "<Resort> Bottom".
        super().__init__(coordinator, "weather", zone, None)
        self._is_main = zone == coordinator.data.main_zone
        if self._is_main:
            # fnugg's forecast is for the whole resort, so only one entity has it.
            self._attr_supported_features = WeatherEntityFeature.FORECAST_DAILY

    @property
    def condition(self) -> str | None:
        zone = self.zone_data
        return to_condition(zone.symbol) if zone else None

    @property
    def native_temperature(self) -> float | None:
        zone = self.zone_data
        return zone.temperature if zone else None

    @property
    def native_wind_speed(self) -> float | None:
        zone = self.zone_data
        return zone.wind_speed if zone else None

    @property
    def wind_bearing(self) -> float | None:
        zone = self.zone_data
        return zone.wind_bearing if zone else None

    @property
    def native_pressure(self) -> float | None:
        zone = self.zone_data
        return zone.pressure if zone else None

    async def async_forecast_daily(self) -> list[Forecast] | None:
        out: list[Forecast] = []
        for f in self.coordinator.data.forecast:
            if f.time is None:
                continue
            out.append(
                Forecast(
                    datetime=f.time.isoformat(),
                    condition=to_condition(f.symbol),
                    native_temperature=f.temp_high if f.temp_high is not None else f.temperature,
                    native_templow=f.temp_low,
                    native_precipitation=f.precipitation,
                    native_wind_speed=f.wind_speed,
                    wind_bearing=f.wind_bearing,
                )
            )
        return out

    @callback
    def _handle_coordinator_update(self) -> None:
        super()._handle_coordinator_update()
        if self._is_main:
            self.hass.async_create_task(self.async_update_listeners(("daily",)))
