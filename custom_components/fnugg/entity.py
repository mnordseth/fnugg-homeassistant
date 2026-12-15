"""Base entity for fnugg."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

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
