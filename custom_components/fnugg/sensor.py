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

from .api import Resort, Run
from .coordinator import FnuggConfigEntry, FnuggCoordinator
from .entity import FnuggEntity


@dataclass(frozen=True, kw_only=True)
class FnuggSensorDescription(SensorEntityDescription):
    value_fn: Callable[[Resort], Any]
    attrs_fn: Callable[[Resort], dict[str, Any]] | None = None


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


SENSORS: tuple[FnuggSensorDescription, ...] = (
    FnuggSensorDescription(
        key="snow_depth_slope",
        name="Snow depth in slopes",
        icon="mdi:snowflake",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: r.snow_depth_slope,
    ),
    FnuggSensorDescription(
        key="snow_depth_terrain",
        name="Snow depth off-piste",
        icon="mdi:snowflake",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: r.snow_depth_terrain,
    ),
    FnuggSensorDescription(
        key="snow_today",
        name="New snow today",
        icon="mdi:weather-snowy-heavy",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: r.snow_today,
    ),
    FnuggSensorDescription(
        key="snowfall_last_week",
        name="Snowfall last 7 days",
        icon="mdi:weather-snowy-heavy",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: r.snowfall.last_week if r.snowfall else None,
    ),
    FnuggSensorDescription(
        key="snowfall_last_five_months",
        name="Snowfall last 5 months",
        icon="mdi:weather-snowy-heavy",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: r.snowfall.last_five_months if r.snowfall else None,
    ),
    FnuggSensorDescription(
        key="last_snowfall",
        name="Last snowfall",
        icon="mdi:snowflake-melt",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda r: r.snowfall.last_snowfall if r.snowfall else None,
        attrs_fn=lambda r: {
            "amount_cm": r.snowfall.last_snowfall_amount if r.snowfall else None
        },
    ),
    FnuggSensorDescription(
        key="temperature",
        name="Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: r.temperature,
        attrs_fn=lambda r: {"min": r.temp_low, "max": r.temp_high},
    ),
    FnuggSensorDescription(
        key="wind_speed",
        name="Wind speed",
        device_class=SensorDeviceClass.WIND_SPEED,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: r.wind_speed,
        attrs_fn=lambda r: {"description": r.wind_description},
    ),
    FnuggSensorDescription(
        key="wind_bearing",
        name="Wind direction",
        icon="mdi:compass-outline",
        native_unit_of_measurement=DEGREE,
        entity_registry_enabled_default=False,
        value_fn=lambda r: r.wind_bearing,
    ),
    FnuggSensorDescription(
        key="precipitation",
        name="Precipitation",
        device_class=SensorDeviceClass.PRECIPITATION,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=lambda r: r.precipitation,
    ),
    FnuggSensorDescription(
        key="pressure",
        name="Pressure",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        native_unit_of_measurement=UnitOfPressure.HPA,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=lambda r: r.pressure,
    ),
    FnuggSensorDescription(
        key="conditions",
        name="Conditions",
        icon="mdi:ski",
        value_fn=lambda r: r.condition_description,
        attrs_fn=lambda r: {"reporter": r.reporter},
    ),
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
        key="report_updated",
        name="Last report",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda r: r.report_updated,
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
    async_add_entities(FnuggSensor(coordinator, d) for d in SENSORS)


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
