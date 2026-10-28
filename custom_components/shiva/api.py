"""API client for Shiva Menage using session cookies."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp
from aiohttp import ClientSession

from .const import SHIVA_API_BASE, SHIVA_PORTAL_BASE

_LOGGER = logging.getLogger(__name__)


class ShivaApiError(Exception):
    """Base exception for Shiva API errors."""


class ShivaAuthenticationError(ShivaApiError):
    """Exception for authentication errors."""


class ShivaClient:
    """Client for the Shiva API using session cookies."""

    def __init__(self, session: ClientSession, email: str, password: str) -> None:
        """Initialize the Shiva API client.
        
        Args:
            session: aiohttp ClientSession for making HTTP requests
            email: User email address
            password: User password
        """
        self._session = session
        self._email = email
        self._password = password
        self._cookies: dict[str, str] = {}
        self._is_authenticated = False

    async def async_login(self) -> None:
        """Authenticate with Shiva by simulating the web login flow."""
        _LOGGER.debug("Attempting to login to Shiva portal")
        
        try:
            # Step 1: Get the login page to obtain CSRF tokens if needed
            # The login is at connect.shiva.fr
            login_url = "https://connect.shiva.fr/Account/Login"
            
            # First, navigate to the main portal to accept cookies
            await self._session.get("https://portail.shiva.fr/auth")
            
            # Accept cookies (simulate clicking the accept button)
            # This is simplified - in reality we need to handle the cookie consent
            
            # Now navigate to the login page
            async with self._session.get(login_url) as response:
                if response.status != 200:
                    raise ShivaApiError(f"Failed to load login page: {response.status}")
            
            # Step 2: Submit the login form
            # The form posts to /Account/Login with ReturnUrl parameter
            login_data = {
                "Email": self._email,
                "Password": self._password,
                "RememberMe": "false",
            }
            
            # The ReturnUrl from the snapshot we saw earlier
            return_url = "/connect/authorize/callback?client_id=portailShiva&redirect_uri=https%3A%2F%2Fportail.shiva.fr&response_type=code&scope=openid%20profile%20offline_access&state=test_state&code_challenge=test_challenge&code_challenge_method=S256"
            
            async with self._session.post(
                f"{login_url}?ReturnUrl={return_url}",
                data=login_data,
                allow_redirects=True,
            ) as response:
                if response.status != 200:
                    _LOGGER.error("Login failed with status %s", response.status)
                    raise ShivaAuthenticationError("Invalid credentials or login failed")
                
                # Check if we're logged in by looking at the URL or response
                if "clients" in response.url.path:
                    _LOGGER.debug("Successfully authenticated, redirected to clients page")
                    self._is_authenticated = True
                    return
                else:
                    _LOGGER.error("Login redirect did not go to clients page, URL: %s", response.url)
                    raise ShivaAuthenticationError("Login failed - unexpected redirect")
                    
        except aiohttp.ClientError as e:
            _LOGGER.error("Error during login: %s", e)
            raise ShivaAuthenticationError(f"Failed to authenticate: {e}") from e

    async def async_get_home_info(self) -> dict[str, Any]:
        """Get home page information including balance and hours.
        
        Returns:
            Dictionary containing home info data
        """
        if not self._is_authenticated:
            await self.async_login()
        
        try:
            url = "https://portail.shiva.fr/clients"
            async with self._session.get(url) as response:
                if response.status == 200:
                    # The page returns HTML, we need to parse it or use the API directly
                    # But we saw that the frontend makes API calls to staext-api.domiagroup.io
                    # Let's try to call the API directly
                    return await self._async_get_home_info_api()
                else:
                    _LOGGER.error("Failed to get clients page: status %s", response.status)
                    raise ShivaApiError(f"Failed to get clients page: HTTP {response.status}")
        except aiohttp.ClientError as e:
            _LOGGER.error("Error getting clients page: %s", e)
            raise ShivaApiError(f"Failed to get clients page: {e}") from e

    async def _async_get_home_info_api(self) -> dict[str, Any]:
        """Get home info from the direct API endpoint."""
        try:
            url = f"{SHIVA_API_BASE}/clients/accueil/recuperer-infos"
            async with self._session.get(url) as response:
                if response.status == 200:
                    return await response.json()
                else:
                    _LOGGER.error("API call failed with status %s", response.status)
                    text = await response.text()
                    _LOGGER.error("API response: %s", text)
                    raise ShivaApiError(f"API call failed: HTTP {response.status}")
        except aiohttp.ClientError as e:
            _LOGGER.error("Error calling API: %s", e)
            raise ShivaApiError(f"API call failed: {e}") from e

    async def async_get_data(self) -> dict[str, Any]:
        """Get all Shiva data.
        
        Returns:
            Dictionary containing all Shiva data
        """
        home_info = await self.async_get_home_info()
        
        return {
            "home_info": home_info,
            "balance": home_info.get("activiteInfos", {}).get("soldeClient"),
            "hours_current_month": home_info.get("activiteInfos", {}).get("cumulHeuresFacture"),
            "fiscal_year": home_info.get("activiteInfos", {}).get("attestationFiscale", {}).get("anneeFiscale"),
        }
