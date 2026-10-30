'''Playwright based client for Shiva Menage.

This module implements the same public interface as the previous aiohttp based
client but uses Playwright to perform a real browser login flow, capture the
home‑info API response and return the parsed JSON.
'''  

import asyncio
import base64
import hashlib
import logging
import secrets
from urllib.parse import quote

from playwright.async_api import async_playwright, Page, Response

_LOGGER = logging.getLogger(__name__)

CONNECT_BASE = "https://connect.shiva.fr"
API_HOME_INFO = "https://staext-api.domiagroup.io/clients/accueil/recuperer-infos"


def generate_code_verifier() -> str:
    """Generate a PKCE code verifier (high‑entropy random string)."""
    return secrets.token_urlsafe(64)


def generate_code_challenge(code_verifier: str) -> str:
    """Create a PKCE code challenge from the verifier (SHA‑256 + base64url)."""
    sha256 = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(sha256).decode("ascii").rstrip("=")


async def _intercept_home_info(page: Page, timeout: int = 30) -> dict | None:
    """Intercept the home‑info API call and return its JSON payload.

    The function registers a ``response`` handler that stores the JSON when the
    request URL matches ``API_HOME_INFO`` and the status is 200. It then waits
    up to ``timeout`` seconds for the data to be captured.
    """
    data: dict | None = None

    async def _handle_response(response: Response) -> None:
        nonlocal data
        if API_HOME_INFO in response.url and response.status == 200:
            try:
                data = await response.json()
            except Exception as exc:  # pragma: no cover – defensive
                _LOGGER.debug("Failed to parse JSON from home‑info response: %s", exc)

    page.on("response", _handle_response)

    elapsed = 0.0
    interval = 0.5
    while elapsed < timeout and data is None:
        await asyncio.sleep(interval)
        elapsed += interval
    return data  # may be None


async def fetch_home_info(email: str, password: str, timeout: int = 30) -> dict:
    """Authenticate with Shiva via Playwright and return the home‑info JSON.

    The flow mirrors the steps performed in ``tests/test_playwright_integration``:
    1. Generate PKCE parameters.
    2. Build the login URL.
    3. Open a headless Chromium browser.
    4. Fill the login form and submit.
    5. Intercept the API call that returns the home information.
    """
    code_verifier = generate_code_verifier()
    code_challenge = generate_code_challenge(code_verifier)

    return_url = (
        "/connect/authorize/callback"
        f"?response_type=code"
        f"&client_id=portailShiva"
        f"&scope=openid%20profile%20offline_access"
        f"&redirect_uri=https%3A%2F%2Fportail.shiva.fr"
        f"&state=test"
        f"&code_challenge={quote(code_challenge)}"
        f"&code_challenge_method=S256"
    )
    login_url = f"{CONNECT_BASE}/Account/Login?ReturnUrl={quote(return_url)}"

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page: Page = await context.new_page()

        await page.goto(login_url)
        await page.fill('input[name="Login"]', email)
        await page.fill('input[name="Password"]', password)
        await page.click('#connexion')

        result = await _intercept_home_info(page, timeout=timeout)
        await browser.close()

    if result is None:
        raise TimeoutError("Home‑info API response not captured within timeout")
    return result
