"""Container integration test.

Spins up Home Assistant via docker-compose, logs in through the documented
auth API (login flow, then token exchange) and verifies that the Shiva
sensors appear.

Requires a ``.env`` file at the repository root with HA credentials:

    LOGIN=<Home Assistant username>
    PASSWORD=<Home Assistant password>
"""

import os
import time

import pytest
import requests
from dotenv import load_dotenv


def _get_long_lived_token(base_url: str, username: str, password: str) -> str:
    """Authenticate against Home Assistant and return an access token.

    Uses the documented auth API:
    1. POST /auth/login_flow to start a login flow for the "homeassistant"
       (local) auth provider.
    2. POST /auth/login_flow/<flow_id> with the credentials; a successful
       login returns a ``create_entry`` whose ``result`` is an auth code.
    3. POST /auth/token with ``grant_type=authorization_code`` exchanges the
       code for an access token.

    Note: ``/auth/token`` only accepts form-encoded bodies, and the
    ``client_id`` must be identical in steps 1 and 3.
    """
    client_id = f"{base_url}/"

    flow = requests.post(
        f"{base_url}/auth/login_flow",
        json={
            "client_id": client_id,
            "handler": ["homeassistant", None],
            "redirect_uri": client_id,
        },
        timeout=10,
    )
    flow.raise_for_status()
    flow_id = flow.json()["flow_id"]

    login = requests.post(
        f"{base_url}/auth/login_flow/{flow_id}",
        json={"username": username, "password": password, "client_id": client_id},
        timeout=10,
    )
    login.raise_for_status()
    login_result = login.json()
    if login_result.get("type") != "create_entry":
        raise RuntimeError(
            f"Home Assistant login failed: {login_result.get('errors', login_result)}"
        )
    code = login_result["result"]

    token = requests.post(
        f"{base_url}/auth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "client_id": client_id,
        },
        timeout=10,
    )
    token.raise_for_status()
    return token.json()["access_token"]


def test_shiva_integration_exposes_sensors(ha_container):
    """Spin up Home Assistant, log in, and verify that the Shiva sensors appear.

    The .env file provides the credentials via the variables ``LOGIN`` and ``PASSWORD``.
    """
    # Load credentials from .env (already loaded by the fixture, but we reload for safety)
    load_dotenv()
    email = os.getenv("LOGIN")
    password = os.getenv("PASSWORD")
    assert email, "LOGIN must be set in .env"
    assert password, "PASSWORD must be set in .env"

    # Obtain an access token for API calls
    token = _get_long_lived_token(ha_container, email, password)
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    # Poll the states endpoint until the Shiva sensors are present (max 2 min)
    deadline = time.time() + 120
    shiva_entities = []
    while time.time() < deadline:
        r = requests.get(f"{ha_container}/api/states", headers=headers, timeout=10)
        r.raise_for_status()
        states = r.json()
        shiva_entities = [e for e in states if e["entity_id"].startswith("sensor.shiva_")]
        if len(shiva_entities) >= 3:
            break
        time.sleep(5)

    assert shiva_entities, "No Shiva sensors were created"
    assert len(shiva_entities) >= 3, (
        f"Expected at least 3 Shiva sensors, found {len(shiva_entities)}"
    )
    for entity in shiva_entities:
        state = entity["state"]
        assert state not in ("unknown", "unavailable", ""), (
            f"Sensor {entity['entity_id']} has invalid state '{state}'"
        )
