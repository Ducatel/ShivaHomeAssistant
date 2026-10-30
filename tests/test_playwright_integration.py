#!/usr/bin/env python3
"""Pytest for Shiva API using Playwright.

This test reproduces the steps from `test_playwright.py` but is written as a
`pytest` async test. It logs in using credentials from the environment, waits
for the API call that returns the home information and asserts that the data
was captured and contains the expected keys.
"""

import asyncio
import os
import secrets
import hashlib
import base64
from urllib.parse import quote

import pytest
from playwright.async_api import async_playwright
from dotenv import load_dotenv
import logging
import sys
logging.basicConfig(level=logging.INFO, stream=sys.stdout, force=True)
logger = logging.getLogger(__name__)

load_dotenv()

EMAIL = os.getenv("LOGIN")
PASSWORD = os.getenv("PASSWORD")

CONNECT_BASE = "https://connect.shiva.fr"


def generate_code_verifier() -> str:
    """Generate a PKCE code verifier (high‑entropy random string)."""
    return secrets.token_urlsafe(64)


def generate_code_challenge(code_verifier: str) -> str:
    """Create a PKCE code challenge from the verifier (SHA‑256 + base64url)."""
    sha256 = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(sha256).decode("ascii").rstrip("=")


@pytest.mark.asyncio
async def test_shiva_api_playwright():
    """Authenticate with Shiva and capture the home‑info API response.

    The test asserts that the response is received (status 200) and that the
    JSON payload contains the ``activiteInfos`` object with the expected fields.
    """
    # Ensure credentials are provided
    assert EMAIL, "Environment variable LOGIN must be set"
    assert PASSWORD, "Environment variable PASSWORD must be set"
    logger.info("Credentials loaded from environment")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        logger.info("Browser launched (headless)")
        context = await browser.new_context()
        page = await context.new_page()

        api_response_data = None

        def handle_response(response):
            nonlocal api_response_data
            if "staext-api.domiagroup.io/clients/accueil/recuperer-infos" in response.url:
                if response.status == 200:
                    async def get_json():
                        nonlocal api_response_data
                        try:
                            api_response_data = await response.json()
                        except Exception:
                            pass
                    asyncio.create_task(get_json())

        page.on("response", handle_response)

        # PKCE parameters
        code_verifier = generate_code_verifier()
        code_challenge = generate_code_challenge(code_verifier)

        # Build the login URL (same as the original script)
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

        await page.goto(login_url)
        logger.info("Navigated to login page")
        # Fill credentials and submit
        await page.fill('input[name="Login"]', EMAIL)
        await page.fill('input[name="Password"]', PASSWORD)
        await page.click('#connexion')
        logger.info("Login form submitted")

        # Wait for the API call to be intercepted (15 s is generous for CI)
        await page.wait_for_timeout(15000)
        logger.info("Waited for API response (15 s)")

        await browser.close()
        logger.info("Browser closed")

        # Verify that we captured the API response
        assert api_response_data is not None, "API response was not captured"
        # Basic sanity checks on the payload structure
        activite_infos = api_response_data.get("activiteInfos", {})
        assert "soldeClient" in activite_infos, "Missing 'soldeClient' in response"
        assert "cumulHeuresFacture" in activite_infos, "Missing 'cumulHeuresFacture' in response"
        assert (
            "attestationFiscale" in activite_infos
            and isinstance(activite_infos["attestationFiscale"], dict)
        ), "Missing or malformed 'attestationFiscale' in response"
        logger.info(f"API response structure validated successfully (soldeClient={activite_infos.get('soldeClient')}, cumulHeuresFacture={activite_infos.get('cumulHeuresFacture')})")

