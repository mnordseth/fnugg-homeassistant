"""Data update coordinator for fnugg."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import FnuggClient, FnuggError, Resort
from .const import CONF_RESORT_ID, DOMAIN, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)

type FnuggConfigEntry = ConfigEntry[FnuggCoordinator]


class FnuggCoordinator(DataUpdateCoordinator[Resort]):
    """Fetches one resort from fnugg every UPDATE_INTERVAL."""

    config_entry: FnuggConfigEntry

    def __init__(self, hass: HomeAssistant, entry: FnuggConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.data[CONF_RESORT_ID]}",
            update_interval=UPDATE_INTERVAL,
        )
        self.resort_id: int = entry.data[CONF_RESORT_ID]
        self.client = FnuggClient(async_get_clientsession(hass))

    async def _async_update_data(self) -> Resort:
        try:
            resort = await self.client.get_resort(self.resort_id)
        except FnuggError as err:
            raise UpdateFailed(str(err)) from err
        # Snowfall history is a second request; if only it fails, keep the
        # rest of the data and leave the snowfall sensors unknown.
        try:
            snowfall = await self.client.get_snowfall(
                self.resort_id, list(resort.zones) or [resort.main_zone]
            )
        except FnuggError as err:
            _LOGGER.debug("Snowfall history for %s unavailable: %s", self.resort_id, err)
        else:
            for name, zone in resort.zones.items():
                zone.snowfall = snowfall.get(name)
        return resort
