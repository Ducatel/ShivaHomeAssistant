"""Data update coordinator for Shiva integration."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import ShivaApiError, ShivaAuthenticationError, ShivaClient
from .const import (
    CONF_CREDIT_IMPOT,
    CONF_FRAIS_FIXES,
    CONF_PLANNING_HEBDO,
    CONF_PRIX_HORAIRE,
    COST_BRUT_CURRENT_MONTH,
    COST_BRUT_NEXT_MONTH,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    ESTIMATED_HOURS_CURRENT_MONTH,
    ESTIMATED_HOURS_NEXT_MONTH,
)
from .estimation import compute_estimates, parse_weekly_planning

_LOGGER = logging.getLogger(__name__)


class ShivaCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator to manage fetching Shiva data."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: ShivaClient,
        update_interval: timedelta | None = None,
        options: Mapping[str, Any] | None = None,
        config_entry: ConfigEntry | None = None,
    ) -> None:
        """Initialize the coordinator.

        Args:
            hass: Home Assistant instance
            client: Shiva API client
            update_interval: Interval for updating data, defaults to 1 hour
            options: Config entry options, used for the cost estimation
                (prix_horaire, frais_fixes, planning_hebdo)
            config_entry: The config entry owning this coordinator
                (HA no longer relies on the entry ContextVar).
        """
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=update_interval or timedelta(hours=DEFAULT_SCAN_INTERVAL_HOURS),
            config_entry=config_entry,
        )
        self._client = client
        self._last_update: datetime | None = None

        # Cost estimation configuration: enabled only when both a weekly
        # planning and an hourly price are configured and valid.
        options = options or {}
        self._prix_horaire: float | None = None
        self._frais_fixes = float(options.get(CONF_FRAIS_FIXES, 0) or 0)
        self._credit_impot = bool(options.get(CONF_CREDIT_IMPOT, False))
        self._planning: dict[int, float] | None = None
        planning_text = options.get(CONF_PLANNING_HEBDO)
        prix = options.get(CONF_PRIX_HORAIRE)
        if planning_text and prix is not None:
            try:
                self._planning = parse_weekly_planning(str(planning_text))
                self._prix_horaire = float(prix)
            except ValueError as err:
                _LOGGER.warning("Cost estimation disabled: %s", err)

    @property
    def estimation_enabled(self) -> bool:
        """Whether the cost estimation sensors should be created."""
        return self._planning is not None and self._prix_horaire is not None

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

            self._add_cost_estimates(data)

            _LOGGER.debug("Shiva data updated: balance=%s, hours=%s",
                         data.get("balance", "N/A"), data.get("hours_current_month", "N/A"))
            return data

        except ShivaAuthenticationError as e:
            _LOGGER.error("Authentication failed while fetching Shiva data: %s", e)
            raise ConfigEntryAuthFailed from e
        except ShivaApiError as e:
            _LOGGER.error("Error fetching Shiva data: %s", e)
            raise UpdateFailed(f"Failed to update Shiva data: {e}") from e
        except Exception as e:
            _LOGGER.error("Unexpected error updating Shiva data: %s", e)
            raise UpdateFailed(f"Unexpected error: {e}") from e

    def _add_cost_estimates(self, data: dict[str, Any]) -> None:
        """Add estimated cost for the current and next month to the data.

        Current month: the hours already invoiced (cumulHeuresFacture) plus
        the remaining planned slots until the end of the month. The planned
        hours start tomorrow: today's session is assumed to be covered by the
        invoiced hours.

        Next month: every planned slot of the month is counted.

        When the credit_impot option is enabled, the displayed cost is half
        of the raw cost (50% tax credit); the raw cost is kept as an
        attribute key.
        """
        if not self.estimation_enabled:
            return
        assert self._planning is not None and self._prix_horaire is not None

        today = dt_util.now().date()
        cumul_hours = data.get("hours_current_month") or 0

        estimates = compute_estimates(
            planning=self._planning,
            today=today,
            cumul_hours=cumul_hours,
            prix_horaire=self._prix_horaire,
            frais_fixes=self._frais_fixes,
            credit_impot=self._credit_impot,
        )

        data[ESTIMATED_HOURS_CURRENT_MONTH] = estimates["hours_current"]
        data[ESTIMATED_HOURS_NEXT_MONTH] = estimates["hours_next"]
        data["cout_estime_mois_courant"] = estimates["cost_current_net"]
        data["cout_estime_mois_suivant"] = estimates["cost_next_net"]
        if self._credit_impot:
            data[COST_BRUT_CURRENT_MONTH] = estimates["cost_current_brut"]
            data[COST_BRUT_NEXT_MONTH] = estimates["cost_next_brut"]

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
