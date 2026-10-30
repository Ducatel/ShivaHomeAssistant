#!/usr/bin/env python3
"""Test script using Playwright to authenticate and fetch Shiva API data."""

import asyncio
from playwright.async_api import async_playwright
import json
import os
import secrets
import hashlib
import base64
from urllib.parse import quote
from dotenv import load_dotenv

load_dotenv()

EMAIL = os.getenv("LOGIN")
PASSWORD = os.getenv("PASSWORD")

CONNECT_BASE = "https://connect.shiva.fr"


def generate_code_verifier() -> str:
    return secrets.token_urlsafe(64)


def generate_code_challenge(code_verifier: str) -> str:
    sha256 = hashlib.sha256(code_verifier.encode('ascii')).digest()
    return base64.urlsafe_b64encode(sha256).decode('ascii').rstrip('=')


async def test_with_playwright():
    """Test authentication and API call using Playwright."""
    print("Testing Shiva API with Playwright...")
    print(f"Using email: {EMAIL}")
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()
        
        # Variable to store captured API data
        api_response_data = None
        
        # Set up response interception
        def handle_response(response):
            nonlocal api_response_data
            if "staext-api.domiagroup.io/clients/accueil/recuperer-infos" in response.url:
                print(f"  Intercepted API response: status={response.status}")
                if response.status == 200:
                    nonlocal api_response_data
                    async def get_json():
                        nonlocal api_response_data
                        try:
                            api_response_data = await response.json()
                            print(f"  API data captured!")
                        except:
                            pass
                    asyncio.create_task(get_json())
        
        page.on("response", handle_response)
        
        try:
            # Generate PKCE parameters
            code_verifier = generate_code_verifier()
            code_challenge = generate_code_challenge(code_verifier)
            
            # Step 1: Navigate to login page
            print("\n[1/4] Loading login page...")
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
            print(f"  Page loaded")
            
            # Step 2: Submit login form
            print("\n[2/4] Submitting login form...")
            await page.fill('input[name="Login"]', EMAIL)
            await page.fill('input[name="Password"]', PASSWORD)
            await page.click('#connexion')
            
            # Wait for navigation and API calls
            print("\n[3/4] Waiting for API data...")
            await page.wait_for_timeout(15000)
            print(f"  Current URL: {page.url}")
            
            # Step 3: Check captured data
            if api_response_data:
                print(f"\n[4/4] Success! API data captured.\n{api_response_data}")
                activite_infos = api_response_data.get("activiteInfos", {})
                balance = activite_infos.get("soldeClient")
                hours = activite_infos.get("cumulHeuresFacture")
                fiscal_year = activite_infos.get("attestationFiscale", {}).get("anneeFiscale")
                
                print("\n" + "="*50)
                print("Shiva Account Data:")
                print("="*50)
                print(f"  Balance: {balance} EUR")
                print(f"  Hours (current month): {hours} h")
                print(f"  Fiscal year: {fiscal_year}")
                print("="*50)
                return api_response_data
            else:
                print("  ERROR: No API data captured")
                return None
                
        except Exception as e:
            print(f"\nError: {e}")
            import traceback
            traceback.print_exc()
            return None
        finally:
            await browser.close()


async def main():
    """Main test function."""
    print("=" * 50)
    print("Shiva API Test Script - Playwright Version")
    print("=" * 50)
    
    result = await test_with_playwright()
    
    if not result:
        print("\n" + "=" * 50)
        print("AUTHENTICATION FAILED")
        print("=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
