"""API client for Shiva Menage using pure HTTP (aiohttp).

Authentication replicates the login flow performed by the Shiva web portal:

1. Start an OAuth2 authorization-code request (with PKCE) against the
   IdentityServer at ``login.shiva.fr``.
2. Fill and submit the ASP.NET login form (CSRF token + credentials).
3. Follow the redirects until the callback to ``portail.shiva.fr`` which
   carries the authorization ``code``.
4. Exchange the code for tokens at the ``/token`` endpoint using the PKCE
   verifier. The ``offline_access`` scope provides a refresh token, so the
   full login is only needed once per session; subsequent updates reuse the
   access token and refresh it when it expires.
5. Call the Shiva API with ``Authorization: Bearer <access_token>``.
"""

from __future__ import annotations

import base64
import hashlib
import html
import logging
import re
import secrets
from collections.abc import Callable
from typing import Any
from urllib.parse import quote, urlencode

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import (
    API_HOME_INFO,
    LOGIN_MODE_PASSWORD,
    LOGIN_URL,
    OAUTH_AUTHORIZE_URL,
    OAUTH_CLIENT_ID,
    OAUTH_REDIRECT_URI,
    OAUTH_SCOPE,
    OAUTH_TOKEN_URL,
)

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = ClientTimeout(total=30)


class ShivaApiError(Exception):
    """Base exception for Shiva API errors."""


class ShivaAuthenticationError(ShivaApiError):
    """Exception for authentication errors."""


def _generate_pkce_pair() -> tuple[str, str]:
    """Return (code_verifier, code_challenge) for a PKCE S256 request."""
    code_verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return code_verifier, code_challenge


def _extract_hidden_input(html_text: str, name: str) -> str | None:
    """Extract the value of a hidden form input by name from the login page."""
    match = re.search(
        rf'<input[^>]*name="{re.escape(name)}"[^>]*value="([^"]*)"',
        html_text,
    ) or re.search(
        rf'<input[^>]*value="([^"]*)"[^>]*name="{re.escape(name)}"',
        html_text,
    )
    if match is None:
        return None
    # The HTML attribute escapes & as &amp; inside the ReturnUrl value
    return html.unescape(match.group(1))


class ShivaClient:
    """Client for the Shiva API using session-based HTTP authentication."""

    def __init__(
        self,
        email: str,
        password: str,
        session: ClientSession | None = None,
        on_tokens_updated: Callable[[str | None, str | None], None] | None = None,
    ) -> None:
        """Initialize the Shiva API client.

        Args:
            session: aiohttp ClientSession for making HTTP requests. When not
                provided, the client creates (and owns) its own session.
            email: User email address
            password: User password
            on_tokens_updated: Optional synchronous callback invoked with
                (access_token, refresh_token) whenever the tokens change, so
                they can be persisted across Home Assistant restarts.
        """
        self._session = session
        self._owns_session = session is None
        self._email = email
        self._password = password
        self._on_tokens_updated = on_tokens_updated
        self._access_token: str | None = None
        self._refresh_token: str | None = None
        self._code_verifier: str | None = None

    def restore_tokens(self, access_token: str | None, refresh_token: str | None) -> None:
        """Restore tokens previously persisted via ``on_tokens_updated``."""
        self._access_token = access_token
        self._refresh_token = refresh_token

    def _set_tokens(self, access_token: str | None, refresh_token: str | None) -> None:
        """Store tokens and notify the persistence callback, if any."""
        self._access_token = access_token
        if refresh_token:
            self._refresh_token = refresh_token
        if self._on_tokens_updated is not None:
            self._on_tokens_updated(self._access_token, self._refresh_token)

    async def async_close(self) -> None:
        """Close the owned session, if any."""
        if self._owns_session and self._session is not None:
            await self._session.close()
            self._session = None

    async def _async_get_session(self) -> ClientSession:
        if self._session is None or self._session.closed:
            self._session = ClientSession(timeout=REQUEST_TIMEOUT)
            self._owns_session = True
        return self._session

    async def async_login(self) -> None:
        """Authenticate with Shiva by simulating the web login flow."""
        _LOGGER.debug("Starting Shiva authentication process")

        session = await self._async_get_session()

        try:
            code_verifier, code_challenge = _generate_pkce_pair()
            self._code_verifier = code_verifier
            state = secrets.token_urlsafe(16)

            authorize_params = {
                "response_type": "code",
                "client_id": OAUTH_CLIENT_ID,
                "scope": OAUTH_SCOPE,
                "redirect_uri": OAUTH_REDIRECT_URI,
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }

            # Step 1: open the login page in password mode, with the
            # authorization request (PKCE) as ReturnUrl.
            authorize_url = f"{OAUTH_AUTHORIZE_URL}?{urlencode(authorize_params)}"
            login_page_url = (
                f"{LOGIN_URL}?ReturnUrl={quote(authorize_url, safe='')}"
                f"&clientId={OAUTH_CLIENT_ID}&LoginMode={LOGIN_MODE_PASSWORD}"
            )
            _LOGGER.debug("Fetching login page")
            async with session.get(login_page_url) as response:
                if response.status != 200:
                    raise ShivaApiError(f"Failed to load login page: HTTP {response.status}")
                login_html = await response.text()

            csrf_token = _extract_hidden_input(login_html, "__RequestVerificationToken")
            return_url = _extract_hidden_input(login_html, "ReturnUrl")
            if csrf_token is None or return_url is None:
                raise ShivaApiError("CSRF token or ReturnUrl not found in login page")

            # Step 2: submit the login form (same URL as the page, action="")
            login_data = {
                "ReturnUrl": return_url,
                "LoginMode": LOGIN_MODE_PASSWORD,
                "Identifiant": self._email,
                "Password": self._password,
                "__RequestVerificationToken": csrf_token,
            }
            _LOGGER.debug("Submitting login form")
            async with session.post(
                login_page_url,
                data=login_data,
                allow_redirects=True,
            ) as response:
                final_url = response.url
                if response.status != 200:
                    _LOGGER.debug("Login form returned HTTP %s", response.status)
                    raise ShivaAuthenticationError("Invalid credentials or login failed")

            # Step 3: the redirect chain must land on the portal callback
            # with the authorization code in the query string.
            if final_url.host != "portail.shiva.fr" or "code" not in final_url.query:
                # Log without the query string: it carries the one-time
                # authorization code, which must not end up in the logs.
                _LOGGER.debug(
                    "Unexpected final redirect URL: %s://%s%s",
                    final_url.scheme,
                    final_url.host,
                    final_url.path,
                )
                raise ShivaAuthenticationError("Login failed - unexpected redirect")
            if final_url.query.get("state") != state:
                raise ShivaAuthenticationError("Login failed - state mismatch")

            code = final_url.query["code"]

            # Step 4: exchange the code for tokens
            await self._async_exchange_code_for_tokens(code)

        except ClientError as e:
            _LOGGER.error("Network error during login: %s", e)
            raise ShivaApiError(f"Failed to authenticate due to network error: {e}") from e

    async def _async_exchange_code_for_tokens(self, code: str) -> None:
        """Exchange the authorization code for access and refresh tokens."""
        if self._code_verifier is None:
            raise ShivaApiError("No PKCE code verifier available")

        session = await self._async_get_session()
        token_data = {
            "grant_type": "authorization_code",
            "client_id": OAUTH_CLIENT_ID,
            "code": code,
            "redirect_uri": OAUTH_REDIRECT_URI,
            "code_verifier": self._code_verifier,
        }
        _LOGGER.debug("Exchanging authorization code for tokens")
        async with session.post(OAUTH_TOKEN_URL, data=token_data) as response:
            if response.status != 200:
                text = await response.text()
                _LOGGER.debug("Token exchange failed: HTTP %s, body: %s", response.status, text[:200])
                raise ShivaAuthenticationError(f"Token exchange failed: HTTP {response.status}")
            tokens = await response.json()

        access_token = tokens.get("access_token")
        if not access_token:
            raise ShivaAuthenticationError("No access token in token response")

        self._access_token = access_token
        self._refresh_token = tokens.get("refresh_token")
        self._set_tokens(access_token, self._refresh_token)
        _LOGGER.info("Successfully authenticated with Shiva")

    async def _async_refresh_tokens(self) -> bool:
        """Refresh the access token with the stored refresh token.

        Returns:
            True when the token was refreshed, False when no refresh token is
            available and a full login is required.
        """
        if not self._refresh_token:
            return False

        session = await self._async_get_session()
        token_data = {
            "grant_type": "refresh_token",
            "client_id": OAUTH_CLIENT_ID,
            "refresh_token": self._refresh_token,
        }
        try:
            async with session.post(OAUTH_TOKEN_URL, data=token_data) as response:
                if response.status != 200:
                    _LOGGER.debug("Token refresh failed: HTTP %s", response.status)
                    return False
                tokens = await response.json()
        except ClientError as e:
            _LOGGER.warning("Network error during token refresh: %s", e)
            raise ShivaApiError(f"Token refresh failed due to network error: {e}") from e

        access_token = tokens.get("access_token")
        if not access_token:
            return False

        self._access_token = access_token
        if tokens.get("refresh_token"):
            self._refresh_token = tokens["refresh_token"]
        self._set_tokens(access_token, self._refresh_token)
        _LOGGER.debug("Shiva access token refreshed")
        return True

    async def async_get_home_info(self) -> dict[str, Any]:
        """Get home page information including balance and hours.

        Returns:
            Dictionary containing home info data
        """
        if not self._access_token:
            await self.async_login()

        try:
            return await self._async_get_home_info_api()
        except ShivaAuthenticationError:
            # The access token may have been revoked: re-authenticate once
            if not await self._async_refresh_tokens():
                self._access_token = None
                await self.async_login()
            return await self._async_get_home_info_api()

    async def _async_get_home_info_api(self) -> dict[str, Any]:
        """Get home info from the direct API endpoint."""
        session = await self._async_get_session()
        headers = {"Authorization": f"Bearer {self._access_token}"}

        _LOGGER.debug("Calling Shiva API endpoint: %s", API_HOME_INFO)
        try:
            async with session.get(API_HOME_INFO, headers=headers) as response:
                if response.status == 200:
                    _LOGGER.debug("API call successful")
                    return await response.json()

                # Do not log the response body: it may contain personal data.
                if response.status == 401:
                    raise ShivaAuthenticationError("API rejected the access token")
                raise ShivaApiError(f"API call failed: HTTP {response.status}")
        except ClientError as e:
            _LOGGER.error("Network error calling Shiva API: %s", e)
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
