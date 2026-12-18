"""Data update coordinator for Shiva integration."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import ShivaApiError, ShivaAuthenticationError, ShivaClient
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


class ShivaCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator to manage fetching Shiva data."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: ShivaClient,
        update_interval: timedelta | None = None,
    ) -> None:
        """Initialize the coordinator.
        
        Args:
            hass: Home Assistant instance
            client: Shiva API client
            update_interval: Interval for updating data, defaults to DEFAULT_SCAN_INTERVAL
        """
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=update_interval or timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self._client = client
        self._last_update: datetime | None = None

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch latest data from Shiva API with retry logic.
        
        Returns:
            Dictionary containing the latest Shiva data
        """
        _LOGGER.debug("Updating Shiva data")
        self._last_update = dt_util.now()

        try:
            # Get all data with retry logic
            data = await self._async_fetch_data_with_retry()
            data["last_update"] = self._last_update.isoformat()
            
            _LOGGER.debug("Shiva data updated: balance=%s, hours=%s", 
                         data.get("balance", "N/A"), data.get("hours_current_month", "N/A"))
            return data

        except ShivaApiError as e:
            _LOGGER.error("Error fetching Shiva data: %s", e)
            raise UpdateFailed(f"Failed to update Shiva data: {e}") from e
        except Exception as e:
            _LOGGER.error("Unexpected error updating Shiva data: %s", e)
            raise UpdateFailed(f"Unexpected error: {e}") from e
    
    async def _async_fetch_data_with_retry(self, max_retries: int = 3) -> dict[str, Any]:
        """Fetch data with exponential backoff retry logic.
        
        Args:
            max_retries: Maximum number of retry attempts
            
        Returns:
            Dictionary containing Shiva data
            
        Raises:
            ShivaApiError: If all retries fail
        """
        last_exception: ShivaApiError | None = None

        for attempt in range(max_retries):
            try:
                return await self._client.async_get_data()
            except ShivaAuthenticationError:
                # Invalid credentials or a revoked session will not fix
                # themselves: retrying would only hammer the login endpoint
                # and risk locking the account out.
                _LOGGER.error("Authentication failed, not retrying")
                raise
            except ShivaApiError as e:
                last_exception = e
                if attempt < max_retries - 1:
                    # Exponential backoff: 2^attempt seconds (1s, 2s, 4s, ...)
                    delay = 2 ** attempt
                    _LOGGER.warning(
                        "Attempt %s/%s failed, retrying in %s seconds: %s",
                        attempt + 1, max_retries, delay, e
                    )
                    await asyncio.sleep(delay)
                else:
                    _LOGGER.error("All %s attempts failed", max_retries)
        
        if last_exception:
            raise last_exception
        
        raise ShivaApiError("Failed to fetch data after retries")
