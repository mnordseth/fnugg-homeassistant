"""Base entity for fnugg."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import Zone
from .const import ATTRIBUTION, DOMAIN
from .coordinator import FnuggCoordinator


class FnuggEntity(CoordinatorEntity[FnuggCoordinator]):
    """One device per resort; every entity carries fnugg's required attribution."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True

    def __init__(self, coordinator: FnuggCoordinator, key: str) -> None:
        super().__init__(coordinator)
        resort = coordinator.data
        self._attr_unique_id = f"{coordinator.resort_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(coordinator.resort_id))},
            name=resort.name,
            manufacturer="fnugg.no",
            model="Ski resort",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=resort.url,
        )


def zone_label(zone: str) -> str:
    """'bottom' -> 'Bottom'."""
    return zone.replace("_", " ").strip().capitalize() or zone


class FnuggZoneEntity(FnuggEntity):
    """An entity for one weather zone.

    The main zone keeps the plain name and unique id (as before zones were
    supported); other zones get the zone as a prefix, e.g. "Bottom temperature".
    """

    def __init__(
        self, coordinator: FnuggCoordinator, key: str, zone: str, name: str | None
    ) -> None:
        self.zone = zone
        is_main = zone == coordinator.data.main_zone
        super().__init__(coordinator, key if is_main else f"{zone}_{key}")
        if is_main:
            self._attr_name = name
        elif name is None:
            self._attr_name = zone_label(zone)
        else:
            self._attr_name = f"{zone_label(zone)} {name[0].lower()}{name[1:]}"

    @property
    def zone_data(self) -> Zone | None:
        return self.coordinator.data.zones.get(self.zone)

    @property
    def available(self) -> bool:
        return super().available and self.zone_data is not None
