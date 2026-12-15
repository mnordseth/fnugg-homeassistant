"""Sensors for fnugg: snow, weather, and how many lifts and slopes are open."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import Resort, Run, Zone
from .coordinator import FnuggConfigEntry, FnuggCoordinator
from .entity import FnuggEntity, FnuggZoneEntity


@dataclass(frozen=True, kw_only=True)
class FnuggSensorDescription(SensorEntityDescription):
    """A sensor for the whole resort."""

    value_fn: Callable[[Resort], Any]
    attrs_fn: Callable[[Resort], dict[str, Any]] | None = None


@dataclass(frozen=True, kw_only=True)
class FnuggZoneSensorDescription(SensorEntityDescription):
    """A sensor for one weather zone (created once per zone the resort reports)."""

    value_fn: Callable[[Zone], Any]
    attrs_fn: Callable[[Zone], dict[str, Any]] | None = None


def _runs_attrs(runs: list[Run], total: int) -> dict[str, Any]:
    attrs: dict[str, Any] = {
        "total": total,
        "open": [r.name for r in runs if r.is_open],
        "closed": [r.name for r in runs if not r.is_open],
    }
    by_difficulty: dict[str, str] = {}
    for diff in ("green", "blue", "red", "black"):
        of_kind = [r for r in runs if r.difficulty == diff]
        if of_kind:
            by_difficulty[diff] = f"{sum(r.is_open for r in of_kind)}/{len(of_kind)}"
    if by_difficulty:
        attrs["open_by_difficulty"] = by_difficulty
    return attrs


def _as_date(value: datetime | None) -> date | None:
    return value.date() if value else None


ZONE_SENSORS: tuple[FnuggZoneSensorDescription, ...] = (
    FnuggZoneSensorDescription(
        key="snow_depth_slope",
        name="Snow depth in slopes",
        icon="mdi:snowflake",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda z: z.snow_depth_slope,
    ),
    FnuggZoneSensorDescription(
        key="snow_depth_terrain",
        name="Snow depth off-piste",
        icon="mdi:snowflake",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda z: z.snow_depth_terrain,
    ),
    FnuggZoneSensorDescription(
        key="snow_today",
        name="New snow today",
        icon="mdi:weather-snowy-heavy",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda z: z.snow_today,
    ),
    FnuggZoneSensorDescription(
        key="snowfall_last_week",
        name="Snowfall last 7 days",
        icon="mdi:weather-snowy-heavy",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda z: z.snowfall.last_week if z.snowfall else None,
    ),
    FnuggZoneSensorDescription(
        key="snowfall_last_five_months",
        name="Snowfall last 5 months",
        icon="mdi:weather-snowy-heavy",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda z: z.snowfall.last_five_months if z.snowfall else None,
    ),
    FnuggZoneSensorDescription(
        key="last_snowfall",
        name="Last snowfall",
        icon="mdi:snowflake-melt",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda z: z.snowfall.last_snowfall if z.snowfall else None,
        attrs_fn=lambda z: {
            "amount_cm": z.snowfall.last_snowfall_amount if z.snowfall else None
        },
    ),
    FnuggZoneSensorDescription(
        key="temperature",
        name="Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda z: z.temperature,
        attrs_fn=lambda z: {"min": z.temp_low, "max": z.temp_high},
    ),
    FnuggZoneSensorDescription(
        key="wind_speed",
        name="Wind speed",
        device_class=SensorDeviceClass.WIND_SPEED,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda z: z.wind_speed,
        attrs_fn=lambda z: {"description": z.wind_description},
    ),
    FnuggZoneSensorDescription(
        key="wind_bearing",
        name="Wind direction",
        icon="mdi:compass-outline",
        native_unit_of_measurement=DEGREE,
        entity_registry_enabled_default=False,
        value_fn=lambda z: z.wind_bearing,
    ),
    FnuggZoneSensorDescription(
        key="precipitation",
        name="Precipitation",
        device_class=SensorDeviceClass.PRECIPITATION,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=lambda z: z.precipitation,
    ),
    FnuggZoneSensorDescription(
        key="pressure",
        name="Pressure",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        native_unit_of_measurement=UnitOfPressure.HPA,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=lambda z: z.pressure,
    ),
    FnuggZoneSensorDescription(
        key="conditions",
        name="Conditions",
        icon="mdi:ski",
        value_fn=lambda z: z.condition_description,
        attrs_fn=lambda z: {"reporter": z.reporter},
    ),
    FnuggZoneSensorDescription(
        key="report_updated",
        name="Last report",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda z: z.report_updated,
    ),
)

RESORT_SENSORS: tuple[FnuggSensorDescription, ...] = (
    FnuggSensorDescription(
        key="lifts_open",
        name="Lifts open",
        icon="mdi:ski-lift",
        native_unit_of_measurement="lifts",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: r.lifts_open,
        attrs_fn=lambda r: _runs_attrs(r.lifts, r.lifts_count),
    ),
    FnuggSensorDescription(
        key="slopes_open",
        name="Slopes open",
        icon="mdi:ski",
        native_unit_of_measurement="slopes",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: r.slopes_open,
        attrs_fn=lambda r: _runs_attrs(r.slopes, r.slopes_count),
    ),
    FnuggSensorDescription(
        key="season_opens",
        name="Season opens",
        device_class=SensorDeviceClass.DATE,
        entity_registry_enabled_default=False,
        value_fn=lambda r: _as_date(r.opening_date),
    ),
    FnuggSensorDescription(
        key="season_closes",
        name="Season closes",
        device_class=SensorDeviceClass.DATE,
        entity_registry_enabled_default=False,
        value_fn=lambda r: _as_date(r.closing_date),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FnuggConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    resort = coordinator.data
    entities: list[SensorEntity] = [
        FnuggSensor(coordinator, d) for d in RESORT_SENSORS
    ]
    # The main zone first, then any other zone the resort reports (e.g. bottom).
    for zone in [resort.main_zone, *resort.other_zones]:
        entities.extend(FnuggZoneSensor(coordinator, d, zone) for d in ZONE_SENSORS)
    async_add_entities(entities)


class FnuggSensor(FnuggEntity, SensorEntity):
    entity_description: FnuggSensorDescription

    def __init__(
        self, coordinator: FnuggCoordinator, description: FnuggSensorDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs_fn
        return fn(self.coordinator.data) if fn else None


class FnuggZoneSensor(FnuggZoneEntity, SensorEntity):
    entity_description: FnuggZoneSensorDescription

    def __init__(
        self,
        coordinator: FnuggCoordinator,
        description: FnuggZoneSensorDescription,
        zone: str,
    ) -> None:
        super().__init__(coordinator, description.key, zone, str(description.name))
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        zone = self.zone_data
        return self.entity_description.value_fn(zone) if zone else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs_fn
        zone = self.zone_data
        return fn(zone) if fn and zone else None
