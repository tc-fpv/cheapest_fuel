"""Client for the UK government Fuel Finder API (no Home Assistant imports)."""
from __future__ import annotations

import asyncio
import time
from typing import Any

import aiohttp

from .const import API_BASE

BATCH_SIZE = 500
MAX_BATCHES = 100  # safety stop: far above the ~17 batches that exist today
TOKEN_EXPIRY_MARGIN = 60  # seconds


class FuelFinderError(Exception):
    """Base error for the Fuel Finder client."""


class AuthError(FuelFinderError):
    """Credentials were rejected."""


class ConnectionFailed(FuelFinderError):
    """The service could not be reached or returned an unusable answer."""


class FuelFinderClient:
    """Fetches stations and prices, handling the OAuth token."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        client_id: str,
        client_secret: str,
        base_url: str = API_BASE,
    ) -> None:
        self._session = session
        self._client_id = client_id
        self._client_secret = client_secret
        self._base = base_url.rstrip("/")
        self._token: str | None = None
        self._token_expiry = 0.0

    async def _get_token(self) -> str:
        if self._token and time.monotonic() < self._token_expiry:
            return self._token
        form = {
            "grant_type": "client_credentials",
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            "scope": "fuelfinder.read",
        }
        try:
            async with self._session.post(
                f"{self._base}/oauth/generate_access_token",
                data=form,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status in (400, 401, 403):
                    raise AuthError("Client ID or secret rejected")
                if resp.status != 200:
                    raise ConnectionFailed(f"Token request returned {resp.status}")
                body = await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise ConnectionFailed(str(err)) from err
        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, dict) or "access_token" not in data:
            raise AuthError("Token response had no access token")
        self._token = data["access_token"]
        lifetime = float(data.get("expires_in", 3600))
        self._token_expiry = time.monotonic() + max(lifetime - TOKEN_EXPIRY_MARGIN, 0)
        return self._token

    async def _get_batches(self, path: str) -> list[dict[str, Any]]:
        """Fetch every batch of a paged endpoint, sequentially (1 concurrent request allowed)."""
        results: list[dict[str, Any]] = []
        for batch in range(1, MAX_BATCHES + 1):
            token = await self._get_token()
            try:
                async with self._session.get(
                    f"{self._base}{path}",
                    params={"batch-number": batch},
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=aiohttp.ClientTimeout(total=60),
                ) as resp:
                    if resp.status == 401:
                        self._token = None
                        raise AuthError("Access token rejected")
                    if resp.status == 404:
                        break  # "Requested batch N is not available" - past the end
                    if resp.status != 200:
                        raise ConnectionFailed(f"{path} returned {resp.status}")
                    page = await resp.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                raise ConnectionFailed(str(err)) from err
            if not isinstance(page, list):
                raise ConnectionFailed(f"{path} returned an unexpected shape")
            results.extend(page)
            if len(page) < BATCH_SIZE:
                break
        return results

    async def async_validate(self) -> None:
        """Raise AuthError/ConnectionFailed if the credentials do not work."""
        await self._get_token()

    async def async_get_stations(self) -> list[dict[str, Any]]:
        return await self._get_batches("/pfs")

    async def async_get_prices(self) -> list[dict[str, Any]]:
        return await self._get_batches("/pfs/fuel-prices")
