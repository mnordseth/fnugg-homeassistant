"""Binary sensors for fnugg: resort open, powder alarm, and one per lift and slope."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import slugify

from .api import Run
from .coordinator import FnuggConfigEntry, FnuggCoordinator
from .entity import FnuggEntity, FnuggZoneEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FnuggConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    resort = coordinator.data
    entities: list[BinarySensorEntity] = [ResortOpenSensor(coordinator)]
    entities.extend(
        PowderAlarmSensor(coordinator, zone)
        for zone in [resort.main_zone, *resort.other_zones]
    )
    # Lifts and slopes are taken from the first fetch; reload the entry to
    # pick up ones the resort adds later.
    seen: set[str] = set()
    for kind, runs in (("lift", resort.lifts), ("slope", resort.slopes)):
        for run in runs:
            key = f"{kind}_{slugify(run.name)}"
            if run.name and key not in seen:
                seen.add(key)
                entities.append(RunSensor(coordinator, kind, run.name, key))
    async_add_entities(entities)


class ResortOpenSensor(FnuggEntity, BinarySensorEntity):
    _attr_name = "Open"
    _attr_device_class = BinarySensorDeviceClass.OPENING
    _attr_icon = "mdi:gondola"

    def __init__(self, coordinator: FnuggCoordinator) -> None:
        super().__init__(coordinator, "resort_open")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.is_open

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        r = self.coordinator.data
        return {
            "opening_hours": r.opening_hours,
            "season_opens": r.opening_date.date().isoformat() if r.opening_date else None,
            "season_closes": r.closing_date.date().isoformat() if r.closing_date else None,
            "slope_map": r.slope_map_url,
            "url": r.url,
        }


class PowderAlarmSensor(FnuggZoneEntity, BinarySensorEntity):
    _attr_icon = "mdi:snowflake-alert"

    def __init__(self, coordinator: FnuggCoordinator, zone: str) -> None:
        super().__init__(coordinator, "powder_alarm", zone, "Powder alarm")

    @property
    def is_on(self) -> bool | None:
        zone = self.zone_data
        return zone.powder_alarm if zone else None


class RunSensor(FnuggEntity, BinarySensorEntity):
    """A single lift (shown as running) or slope (shown as open)."""

    def __init__(
        self, coordinator: FnuggCoordinator, kind: str, name: str, key: str
    ) -> None:
        super().__init__(coordinator, key)
        self._kind = kind
        self._run_name = name
        self._attr_name = name
        if kind == "lift":
            self._attr_device_class = BinarySensorDeviceClass.RUNNING
            self._attr_icon = "mdi:ski-lift"
        else:
            self._attr_device_class = BinarySensorDeviceClass.OPENING
            self._attr_icon = "mdi:ski"
        # A resort can have dozens of lifts and slopes, and the "Lifts open" and
        # "Slopes open" sensors already list them: opt in to the ones you want.
        self._attr_entity_registry_enabled_default = False

    def _run(self) -> Run | None:
        data = self.coordinator.data
        runs = data.lifts if self._kind == "lift" else data.slopes
        return next((r for r in runs if r.name == self._run_name), None)

    @property
    def available(self) -> bool:
        return super().available and self._run() is not None

    @property
    def is_on(self) -> bool | None:
        run = self._run()
        return run.is_open if run else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        run = self._run()
        if run and run.difficulty:
            return {"difficulty": run.difficulty}
        return None
