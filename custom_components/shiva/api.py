"""API client for Shiva Menage using session cookies."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from aiohttp import ClientResponse, ClientSession, ClientError

from .const import (
    SHIVA_API_BASE,
    SHIVA_PORTAL_BASE,
    LOGIN_URL,
    COOKIE_CONSENT_URL,
    CLIENTS_URL,
    OAUTH_RETURN_URL,
)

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
        _LOGGER.debug("Starting Shiva authentication process for email: %s", self._email)
        
        try:
            # Step 1: Navigate to the main portal to trigger cookie consent
            _LOGGER.debug("Handling cookie consent")
            await self._async_handle_cookie_consent()
            
            # Step 2: Get the login page to obtain CSRF tokens
            _LOGGER.debug("Fetching login page to extract CSRF token")
            async with self._session.get(LOGIN_URL) as response:
                if response.status != 200:
                    _LOGGER.error("Failed to load login page, status: %s", response.status)
                    raise ShivaApiError(f"Failed to load login page: HTTP {response.status}")
                
                # Parse CSRF token from login page (if present)
                csrf_token = await self._async_extract_csrf_token(response)
                if csrf_token:
                    _LOGGER.debug("CSRF token extracted successfully")
                else:
                    _LOGGER.debug("No CSRF token found in login page")
            
            # Step 3: Submit the login form
            login_data = {
                "Email": self._email,
                "Password": "[REDACTED]",  # Never log the actual password
                "RememberMe": "false",
            }
            
            # Add CSRF token if found
            if csrf_token:
                login_data["__RequestVerificationToken"] = csrf_token
            
            _LOGGER.debug("Submitting login form to %s", LOGIN_URL)
            async with self._session.post(
                f"{LOGIN_URL}?ReturnUrl={OAUTH_RETURN_URL}",
                data=login_data,
                allow_redirects=True,
            ) as response:
                _LOGGER.debug("Login form submitted, response status: %s, URL: %s", response.status, response.url)
                
                if response.status != 200:
                    _LOGGER.error("Login failed with HTTP status %s", response.status)
                    raise ShivaAuthenticationError("Invalid credentials or login failed")
                
                # Check if we're logged in by verifying we can access the clients page
                if CLIENTS_URL in str(response.url):
                    _LOGGER.info("Successfully authenticated with Shiva")
                    self._is_authenticated = True
                    return
                else:
                    _LOGGER.error("Login failed: unexpected redirect URL: %s", response.url)
                    raise ShivaAuthenticationError("Login failed - unexpected redirect")
                
        except ClientError as e:
            _LOGGER.error("Network error during login: %s", str(e))
            raise ShivaAuthenticationError(f"Failed to authenticate due to network error: {e}") from e
    
    async def _async_handle_cookie_consent(self) -> None:
        """Handle cookie consent by navigating to portal and accepting cookies."""
        try:
            _LOGGER.debug("Navigating to portal auth for cookie consent")
            # Navigate to portal auth to trigger cookie consent
            async with self._session.get(f"{SHIVA_PORTAL_BASE}/auth") as response:
                if response.status != 200:
                    _LOGGER.warning("Failed to load portal auth page for cookie consent, status: %s", response.status)
                    return
                _LOGGER.debug("Portal auth page loaded successfully")
                
            # Try to post cookie consent (common pattern in French sites)
            _LOGGER.debug("Submitting cookie consent")
            consent_data = {"accept": "true"}
            async with self._session.post(COOKIE_CONSENT_URL, data=consent_data) as response:
                if response.status in (200, 204):
                    _LOGGER.debug("Cookie consent submitted successfully")
                else:
                    _LOGGER.debug("Cookie consent submission returned status %s", response.status)
        except ClientError as e:
            _LOGGER.warning("Network error during cookie consent: %s", str(e))
    
    async def _async_extract_csrf_token(self, response: ClientResponse) -> str | None:
        """Extract CSRF token from the login page HTML."""
        try:
            html = await response.text()
            # Look for __RequestVerificationToken in input fields
            # Common patterns: <input name="__RequestVerificationToken" type="hidden" value="..." />
            match = re.search(r'<input[^>]*name="__RequestVerificationToken"[^>]*value="([^"]*)"', html)
            if match:
                token = match.group(1)
                _LOGGER.debug("CSRF token found in login page")
                return token
            _LOGGER.debug("No CSRF token found in login page HTML")
            return None
        except Exception as e:
            _LOGGER.warning("Error extracting CSRF token: %s", str(e))
            return None

    async def async_get_home_info(self) -> dict[str, Any]:
        """Get home page information including balance and hours.
        
        Returns:
            Dictionary containing home info data
        """
        if not self._is_authenticated:
            await self.async_login()
        
        # Directly call the API endpoint instead of scraping the HTML page
        return await self._async_get_home_info_api()

    async def _async_get_home_info_api(self) -> dict[str, Any]:
        """Get home info from the direct API endpoint."""
        url = f"{SHIVA_API_BASE}/clients/accueil/recuperer-infos"
        _LOGGER.debug("Calling Shiva API endpoint: %s", url)
        
        try:
            async with self._session.get(url) as response:
                if response.status == 200:
                    _LOGGER.debug("API call successful")
                    return await response.json()
                else:
                    _LOGGER.error("API call failed with HTTP status %s", response.status)
                    text = await response.text()
                    # Truncate long responses for logging
                    truncated_text = text[:200] + "..." if len(text) > 200 else text
                    _LOGGER.error("API response body: %s", truncated_text)
                    raise ShivaApiError(f"API call failed: HTTP {response.status}")
        except ClientError as e:
            _LOGGER.error("Network error calling Shiva API: %s", str(e))
            raise ShivaApiError(f"API call failed due to network error: {e}") from e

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
