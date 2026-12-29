"""Unit tests for the pure HTTP Shiva API client.

The aiohttp session is replaced by a scripted fake so the OIDC login flow
(authorization code + PKCE), the token exchange, the refresh token flow and
the API calls can be tested without any network access.
"""

from __future__ import annotations

import re
from typing import Any, Self
from urllib.parse import parse_qs, urlsplit

import pytest
from aiohttp import ClientError
from yarl import URL

from custom_components.shiva.api import (
    ShivaApiError,
    ShivaAuthenticationError,
    ShivaClient,
)

LOGIN_PAGE_HTML = """
<html><body>
<form action="" method="post">
<input type="hidden" id="ReturnUrl" name="ReturnUrl"
       value="__RETURN_URL__" />
<input type="hidden" name="LoginMode" value="Password" />
<input name="__RequestVerificationToken" type="hidden"
       value="CSRF_TOKEN_123" />
<input type="text" name="Identifiant" value="">
<input type="password" name="Password">
</form></body></html>
"""

HOME_INFO = {
    "activiteInfos": {
        "soldeClient": 22.55,
        "cumulHeuresFacture": 9,
        "attestationFiscale": {"anneeFiscale": "2025"},
    }
}

TOKENS = {
    "access_token": "ACCESS_1",
    "refresh_token": "REFRESH_1",
    "token_type": "Bearer",
    "expires_in": 3600,
}


class FakeResponse:
    def __init__(self, status: int, url: str, json_data: Any = None, text: str = "") -> None:
        self.status = status
        self.url = URL(url)
        self._json_data = json_data
        self._text = text

    async def json(self) -> Any:
        if isinstance(self._json_data, Exception):
            raise self._json_data
        return self._json_data

    async def text(self) -> str:
        if self._text:
            return self._text
        return re.sub(r"<[^>]+>", " ", LOGIN_PAGE_HTML) if self.status == 200 else ""

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None


class FakeSession:
    """Scripted aiohttp session: each call pops the next canned response."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self._responses: list[FakeResponse] = []

    def queue(self, response: FakeResponse) -> None:
        self._responses.append(response)

    def _record(self, method: str, url: Any, **kwargs: Any) -> FakeResponse:
        self.calls.append((method, str(url), kwargs))
        if not self._responses:
            raise AssertionError(f"Unexpected call {method} {url}")
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        if callable(item):
            return item(method, url, kwargs)
        return item

    def get(self, url: Any, **kwargs: Any) -> FakeResponse:
        return self._record("GET", url, **kwargs)

    def post(self, url: Any, **kwargs: Any) -> FakeResponse:
        return self._record("POST", url, **kwargs)

    @property
    def closed(self) -> bool:
        return False


def _login_page(method: str, url: Any, kwargs: dict[str, Any]) -> FakeResponse:
    """Build the login page echoing the ReturnUrl, as the real server does."""
    return_url = parse_qs(urlsplit(str(url)).query)["ReturnUrl"][0]
    html_text = LOGIN_PAGE_HTML.replace("__RETURN_URL__", return_url.replace("&", "&amp;"))
    return FakeResponse(200, str(url), text=html_text)


def _portal_callback(method: str, url: Any, kwargs: dict[str, Any]) -> FakeResponse:
    """Build the portal callback response echoing the state sent by the client."""
    form = kwargs["data"]
    return_url = form["ReturnUrl"]
    state = parse_qs(urlsplit(return_url).query)["state"][0]
    return FakeResponse(200, f"https://portail.shiva.fr/?code=AUTH_CODE&state={state}")


def _queue_successful_login(session: FakeSession) -> None:
    session.queue(_login_page)
    session.queue(_portal_callback)
    session.queue(FakeResponse(200, "https://login.shiva.fr/token", json_data=dict(TOKENS)))


def _get_form_data(session: FakeSession, index: int) -> dict[str, str]:
    _, _, kwargs = session.calls[index]
    return kwargs["data"]


@pytest.mark.asyncio
async def test_login_and_get_home_info_success():
    session = FakeSession()
    _queue_successful_login(session)
    session.queue(FakeResponse(200, "https://staext-api.domiagroup.io/clients/accueil/recuperer-infos", json_data=HOME_INFO))

    client = ShivaClient("user@example.com", "secret", session=session)
    data = await client.async_get_data()

    assert data["balance"] == 22.55
    assert data["hours_current_month"] == 9
    assert data["fiscal_year"] == "2025"

    # The login form is submitted with the expected fields
    form = _get_form_data(session, 1)
    assert form["Identifiant"] == "user@example.com"
    assert form["Password"] == "secret"
    assert form["LoginMode"] == "Password"
    assert form["__RequestVerificationToken"] == "CSRF_TOKEN_123"
    assert form["ReturnUrl"].startswith("https://login.shiva.fr/authorize?")
    assert "code_challenge_method=S256" in form["ReturnUrl"]
    assert "code_challenge=" in form["ReturnUrl"]

    # The authorization code is exchanged with the PKCE verifier
    token_req = _get_form_data(session, 2)
    assert token_req["grant_type"] == "authorization_code"
    assert token_req["code"] == "AUTH_CODE"
    assert token_req["client_id"] == "portailShiva"
    assert token_req["redirect_uri"] == "https://portail.shiva.fr"
    assert token_req["code_verifier"]

    # The API is called with the bearer access token
    _, _, api_kwargs = session.calls[3]
    assert api_kwargs["headers"]["Authorization"] == "Bearer ACCESS_1"


@pytest.mark.asyncio
async def test_login_reuses_returnurl_from_hidden_input():
    """The ReturnUrl posted must be the unescaped one from the hidden input."""
    session = FakeSession()
    _queue_successful_login(session)
    session.queue(FakeResponse(200, "https://staext-api.domiagroup.io/clients/accueil/recuperer-infos", json_data=HOME_INFO))

    client = ShivaClient("user@example.com", "secret", session=session)
    await client.async_get_home_info()

    form = _get_form_data(session, 1)
    assert "&amp;" not in form["ReturnUrl"]
    assert form["ReturnUrl"].startswith("https://login.shiva.fr/authorize?")


@pytest.mark.asyncio
async def test_login_bad_credentials_raises_authentication_error():
    session = FakeSession()
    # The login form is re-rendered on the same URL when credentials fail
    session.queue(_login_page)
    session.queue(FakeResponse(200, "https://login.shiva.fr/login", text=LOGIN_PAGE_HTML))

    client = ShivaClient("user@example.com", "wrong", session=session)
    with pytest.raises(ShivaAuthenticationError):
        await client.async_get_home_info()


@pytest.mark.asyncio
async def test_token_exchange_failure_raises_authentication_error():
    session = FakeSession()
    session.queue(_login_page)
    session.queue(_portal_callback)
    session.queue(FakeResponse(400, "https://login.shiva.fr/token", json_data={"error": "invalid_grant"}))

    client = ShivaClient("user@example.com", "secret", session=session)
    with pytest.raises(ShivaAuthenticationError):
        await client.async_get_home_info()


@pytest.mark.asyncio
async def test_expired_token_is_refreshed_without_full_login():
    session = FakeSession()
    client = ShivaClient("user@example.com", "secret", session=session)
    client._access_token = "EXPIRED"
    client._refresh_token = "REFRESH_1"

    # First API call fails with the expired token, then refresh, then retry
    session.queue(FakeResponse(401, "https://staext-api.domiagroup.io/clients/accueil/recuperer-infos", text="expired"))
    session.queue(FakeResponse(200, "https://login.shiva.fr/token", json_data={"access_token": "ACCESS_2", "refresh_token": "REFRESH_2"}))
    session.queue(FakeResponse(200, "https://staext-api.domiagroup.io/clients/accueil/recuperer-infos", json_data=HOME_INFO))

    data = await client.async_get_home_info()

    assert data["activiteInfos"]["soldeClient"] == 22.55
    assert client._access_token == "ACCESS_2"
    assert client._refresh_token == "REFRESH_2"

    assert session.calls[1][0] == "POST"
    token_req = _get_form_data(session, 1)
    assert token_req["grant_type"] == "refresh_token"
    assert token_req["refresh_token"] == "REFRESH_1"

    _, _, api_kwargs = session.calls[2]
    assert api_kwargs["headers"]["Authorization"] == "Bearer ACCESS_2"


@pytest.mark.asyncio
async def test_failed_refresh_falls_back_to_full_login():
    session = FakeSession()
    client = ShivaClient("user@example.com", "secret", session=session)
    client._access_token = "EXPIRED"
    client._refresh_token = "REFRESH_1"

    # Refresh is rejected -> full login -> API succeeds
    session.queue(FakeResponse(401, "https://staext-api.domiagroup.io/clients/accueil/recuperer-infos", text="expired"))
    session.queue(FakeResponse(400, "https://login.shiva.fr/token", json_data={"error": "invalid_grant"}))
    _queue_successful_login(session)
    session.queue(FakeResponse(200, "https://staext-api.domiagroup.io/clients/accueil/recuperer-infos", json_data=HOME_INFO))

    data = await client.async_get_home_info()
    assert data["activiteInfos"]["soldeClient"] == 22.55
    assert client._access_token == "ACCESS_1"


@pytest.mark.asyncio
async def test_api_error_status_raises_api_error():
    session = FakeSession()
    client = ShivaClient("user@example.com", "secret", session=session)
    client._access_token = "ACCESS_1"

    session.queue(FakeResponse(500, "https://staext-api.domiagroup.io/clients/accueil/recuperer-infos", text="boom"))

    with pytest.raises(ShivaApiError):
        await client.async_get_home_info()


@pytest.mark.asyncio
async def test_state_mismatch_raises_authentication_error():
    session = FakeSession()
    session.queue(_login_page)
    session.queue(FakeResponse(200, "https://portail.shiva.fr/?code=AUTH_CODE&state=tampered", text="<html/>"))

    client = ShivaClient("user@example.com", "secret", session=session)
    with pytest.raises(ShivaAuthenticationError, match="state mismatch"):
        await client.async_get_home_info()


@pytest.mark.asyncio
async def test_login_network_error_raises_api_error_not_authentication_error():
    session = FakeSession()
    session.queue(ClientError("offline"))
    client = ShivaClient("user@example.com", "secret", session=session)

    with pytest.raises(ShivaApiError) as exc_info:
        await client.async_get_home_info()

    assert not isinstance(exc_info.value, ShivaAuthenticationError)


@pytest.mark.asyncio
async def test_refresh_network_error_raises_api_error_not_authentication_error():
    session = FakeSession()
    client = ShivaClient("user@example.com", "secret", session=session)
    client._access_token = "EXPIRED"
    client._refresh_token = "REFRESH_1"
    session.queue(FakeResponse(401, "https://staext-api.domiagroup.io/clients/accueil/recuperer-infos"))
    session.queue(ClientError("offline"))

    with pytest.raises(ShivaApiError) as exc_info:
        await client.async_get_home_info()

    assert not isinstance(exc_info.value, ShivaAuthenticationError)
