"""Shiva API client using Playwright.

The original aiohttp based implementation has been removed. This module now
provides a thin wrapper around :pymod:`playwright_client` that matches the
public interface expected by the rest of the integration.
"""

from __future__ import annotations

import logging
from typing import Any, Dict

from .playwright_client import fetch_home_info

_LOGGER = logging.getLogger(__name__)


class ShivaApiError(Exception):
    """Base exception for Shiva API errors."""


class ShivaAuthenticationError(ShivaApiError):
    """Exception for authentication errors."""


class ShivaClient:
    """Client for the Shiva API using Playwright.

    The client stores the credentials and provides ``async_get_home_info`` and
    ``async_get_data`` methods that the coordinator and config flow rely on.
    """

    def __init__(self, email: str, password: str) -> None:
        self._email = email
        self._password = password

    async def async_get_home_info(self) -> Dict[str, Any]:
        """Retrieve the home‑info payload via Playwright.

        Raises:
            ShivaAuthenticationError: If Playwright fails to capture the API
                response (treated as an authentication problem).
            ShivaApiError: For any other unexpected error.
        """
        try:
            data = await fetch_home_info(self._email, self._password)
            return data
        except TimeoutError as exc:
            _LOGGER.error("Failed to capture home‑info API response: %s", exc)
            raise ShivaAuthenticationError(str(exc)) from exc
        except Exception as exc:  # pragma: no cover – defensive
            _LOGGER.error("Unexpected error fetching home info: %s", exc)
            raise ShivaApiError(str(exc)) from exc

    async def async_get_data(self) -> Dict[str, Any]:
        """Return a dictionary compatible with the previous implementation.

        The structure mirrors the original ``async_get_data`` output, providing
        ``home_info`` and the three convenience keys used by the sensors.
        """
        home_info = await self.async_get_home_info()
        return {
            "home_info": home_info,
            "balance": home_info.get("activiteInfos", {}).get("soldeClient"),
            "hours_current_month": home_info.get("activiteInfos", {}).get("cumulHeuresFacture"),
            "fiscal_year": home_info.get("activiteInfos", {}).get("attestationFiscale", {}).get("anneeFiscale"),
        }
