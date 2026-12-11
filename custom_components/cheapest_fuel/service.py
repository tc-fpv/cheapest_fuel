"""One refresh: fetch prices and compare. Shared by the integration and the test server."""
from __future__ import annotations

import logging

from .api import AuthError, FuelFinderClient, FuelFinderError
from .const import FUEL_TYPE
from .logic import Result, compute_cheapest

_LOGGER = logging.getLogger(__name__)


async def async_refresh(client: FuelFinderClient, watched_ids: list[str]) -> Result:
    """Never raises: any failure becomes an error Result (shown as "Error")."""
    try:
        prices = await client.async_get_prices()
    except AuthError as err:
        _LOGGER.error("Fuel Finder rejected the credentials: %s", err)
        return Result(ok=False, reason="auth_failed")
    except FuelFinderError as err:
        _LOGGER.error("Fuel Finder unreachable: %s", err)
        return Result(ok=False, reason="api_unreachable")
    result = compute_cheapest(prices, watched_ids, FUEL_TYPE)
    if not result.ok:
        _LOGGER.error("None of the watched stations has an %s price", FUEL_TYPE)
    elif result.incomplete:
        _LOGGER.warning("No %s price for: %s", FUEL_TYPE, ", ".join(result.missing))
    return result
