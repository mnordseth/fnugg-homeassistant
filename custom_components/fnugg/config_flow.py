"""Config flow for fnugg: search by name, or give the resort id directly."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)

from .api import FnuggClient, FnuggError, FnuggNotFound
from .const import CONF_RESORT, CONF_RESORT_ID, DOMAIN


class FnuggConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add one fnugg resort per config entry."""

    VERSION = 1

    def __init__(self) -> None:
        self._matches: dict[str, str] = {}

    def _client(self) -> FnuggClient:
        return FnuggClient(async_get_clientsession(self.hass))

    async def _create(self, resort_id: int) -> ConfigFlowResult:
        resort = await self._client().get_resort(resort_id)
        await self.async_set_unique_id(str(resort.id))
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=resort.name, data={CONF_RESORT_ID: resort.id}
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            query = user_input[CONF_RESORT].strip()
            try:
                if query.isdigit():
                    return await self._create(int(query))
                matches = await self._client().search(query)
                if len(matches) == 1:
                    return await self._create(matches[0].id)
            except FnuggNotFound:
                errors["base"] = "not_found"
            except FnuggError:
                errors["base"] = "cannot_connect"
            else:
                if not matches:
                    errors["base"] = "not_found"
                else:
                    self._matches = {str(m.id): m.name for m in matches}
                    return await self.async_step_pick()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_RESORT): str}),
            errors=errors,
        )

    async def async_step_pick(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Several resorts matched the search: let the user choose one."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                return await self._create(int(user_input[CONF_RESORT_ID]))
            except FnuggError:
                errors["base"] = "cannot_connect"

        options = [
            SelectOptionDict(value=rid, label=name)
            for rid, name in sorted(self._matches.items(), key=lambda kv: kv[1])
        ]
        return self.async_show_form(
            step_id="pick",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_RESORT_ID): SelectSelector(
                        SelectSelectorConfig(options=options)
                    )
                }
            ),
            errors=errors,
        )
