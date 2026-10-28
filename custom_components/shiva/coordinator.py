"""Data update coordinator for Shiva integration."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ShivaApiError, ShivaClient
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
        """Fetch latest data from Shiva API.
        
        Returns:
            Dictionary containing the latest Shiva data
        """
        _LOGGER.debug("Updating Shiva data")
        self._last_update = datetime.now()

        try:
            # Get all data
            data = await self._client.async_get_data()
            data["last_update"] = self._last_update.isoformat()
            
            _LOGGER.debug("Shiva data updated: balance=%s, hours=%s", 
                         data.get("balance"), data.get("hours_current_month"))
            return data

        except ShivaApiError as e:
            _LOGGER.error("Error fetching Shiva data: %s", e)
            raise UpdateFailed(f"Failed to update Shiva data: {e}") from e
        except Exception as e:
            _LOGGER.error("Unexpected error updating Shiva data: %s", e)
            raise UpdateFailed(f"Unexpected error: {e}") from e
