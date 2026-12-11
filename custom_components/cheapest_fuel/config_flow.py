"""Config and options flow."""
from __future__ import annotations

from typing import Any

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AuthError, FuelFinderClient, FuelFinderError
from .const import (
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_STATIONS,
    DOMAIN,
    SEARCH_RADIUS_MILES,
)
from .logic import candidate_stations


async def _candidates(hass, client_id: str, client_secret: str) -> list[dict[str, Any]]:
    client = FuelFinderClient(async_get_clientsession(hass), client_id, client_secret)
    stations = await client.async_get_stations()
    return candidate_stations(
        stations, hass.config.latitude, hass.config.longitude, SEARCH_RADIUS_MILES
    )


def _station_schema(cands: list[dict[str, Any]], default: list[str]) -> vol.Schema:
    options = {c["id"]: f'{c["label"]} - {c["distance_miles"]} mi' for c in cands}
    return vol.Schema(
        {vol.Required(CONF_STATIONS, default=default): vol.All(
            cv.multi_select(options), vol.Length(min=1)
        )}
    )


class CheapestFuelConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._creds: dict[str, str] = {}
        self._cands: list[dict[str, Any]] = []

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors: dict[str, str] = {}
        if user_input is not None:
            client = FuelFinderClient(
                async_get_clientsession(self.hass),
                user_input[CONF_CLIENT_ID],
                user_input[CONF_CLIENT_SECRET],
            )
            try:
                await client.async_validate()
                self._cands = await _candidates(
                    self.hass, user_input[CONF_CLIENT_ID], user_input[CONF_CLIENT_SECRET]
                )
            except AuthError:
                errors["base"] = "invalid_auth"
            except FuelFinderError:
                errors["base"] = "cannot_connect"
            else:
                if not self._cands:
                    errors["base"] = "no_stations"
                else:
                    self._creds = dict(user_input)
                    return await self.async_step_stations()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {vol.Required(CONF_CLIENT_ID): str, vol.Required(CONF_CLIENT_SECRET): str}
            ),
            errors=errors,
        )

    async def async_step_stations(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            names = {c["id"]: c["label"] for c in self._cands}
            stations = [{"id": i, "name": names[i]} for i in user_input[CONF_STATIONS]]
            return self.async_create_entry(
                title="Cheapest Fuel", data={**self._creds, CONF_STATIONS: stations}
            )
        return self.async_show_form(
            step_id="stations", data_schema=_station_schema(self._cands, [])
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return CheapestFuelOptionsFlow()


class CheapestFuelOptionsFlow(OptionsFlow):
    def __init__(self) -> None:
        self._cands: list[dict[str, Any]] = []

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self.config_entry
        current = entry.options.get(CONF_STATIONS, entry.data.get(CONF_STATIONS, []))
        errors: dict[str, str] = {}
        if not self._cands:
            try:
                self._cands = await _candidates(
                    self.hass, entry.data[CONF_CLIENT_ID], entry.data[CONF_CLIENT_SECRET]
                )
            except FuelFinderError:
                return self.async_abort(reason="cannot_connect")
            known = {c["id"] for c in self._cands}
            # keep currently watched stations selectable even if outside the 5-mile list
            for s in current:
                if s["id"] not in known:
                    self._cands.append({"id": s["id"], "label": s["name"], "distance_miles": "?"})
        if user_input is not None:
            names = {c["id"]: c["label"] for c in self._cands}
            stations = [{"id": i, "name": names[i]} for i in user_input[CONF_STATIONS]]
            return self.async_create_entry(title="", data={CONF_STATIONS: stations})
        return self.async_show_form(
            step_id="init",
            data_schema=_station_schema(self._cands, [s["id"] for s in current]),
            errors=errors,
        )
