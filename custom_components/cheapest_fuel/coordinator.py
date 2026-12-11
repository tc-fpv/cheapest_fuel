"""Data update coordinator."""
from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .api import FuelFinderClient
from .const import CONF_STATIONS, DOMAIN, UPDATE_INTERVAL_MINUTES
from .logic import Result
from .service import async_refresh

_LOGGER = logging.getLogger(__name__)


def watched_ids(entry: ConfigEntry) -> list[str]:
    stations = entry.options.get(CONF_STATIONS, entry.data.get(CONF_STATIONS, []))
    return [s["id"] for s in stations]


class CheapestFuelCoordinator(DataUpdateCoordinator[Result]):
    """Fetches prices and works out the cheapest watched station.

    Failures never raise: they become an error Result so the sensor shows "Error".
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: FuelFinderClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(minutes=UPDATE_INTERVAL_MINUTES),
        )
        self._client = client
        self._entry = entry
        self._locations: dict[str, tuple[float, float]] = {}

    async def _async_update_data(self) -> Result:
        return await async_refresh(
            self._client, watched_ids(self._entry), self._locations
        )
