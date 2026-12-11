"""One refresh: fetch prices and compare. Shared by the integration and the test server."""
from __future__ import annotations

import logging

from .api import AuthError, FuelFinderClient, FuelFinderError
from .const import FUEL_TYPE
from .logic import Result, compute_cheapest, station_locations

_LOGGER = logging.getLogger(__name__)


async def _async_fill_locations(
    client: FuelFinderClient, watched_ids: list[str], locations: dict
) -> None:
    """Look up coordinates of watched stations not yet known (one station-list fetch)."""
    if all(i in locations for i in watched_ids):
        return
    try:
        stations = await client.async_get_stations()
    except FuelFinderError as err:
        _LOGGER.warning("Could not look up station locations: %s", err)
        return
    locations.update(station_locations(stations, set(watched_ids)))


async def async_refresh(
    client: FuelFinderClient,
    watched_ids: list[str],
    locations: dict[str, tuple[float, float]] | None = None,
) -> Result:
    """Never raises: any failure becomes an error Result (shown as "Error").

    `locations` is a cache owned by the caller; it is filled in place so the
    (large) station list is fetched only once per station.
    """
    if locations is None:
        locations = {}
    try:
        prices = await client.async_get_prices()
    except AuthError as err:
        _LOGGER.error("Fuel Finder rejected the credentials: %s", err)
        return Result(ok=False, reason="auth_failed")
    except FuelFinderError as err:
        _LOGGER.error("Fuel Finder unreachable: %s", err)
        return Result(ok=False, reason="api_unreachable")
    await _async_fill_locations(client, watched_ids, locations)
    result = compute_cheapest(prices, watched_ids, FUEL_TYPE, locations)
    if not result.ok:
        _LOGGER.error("None of the watched stations has an %s price", FUEL_TYPE)
    elif result.incomplete:
        _LOGGER.warning("No %s price for: %s", FUEL_TYPE, ", ".join(result.missing))
    return result
