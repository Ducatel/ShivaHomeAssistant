import os
import time

import pytest
import requests
from dotenv import load_dotenv

def _get_long_lived_token(base_url: str, email: str, password: str) -> str:
    """Create a Home Assistant long‑lived token via the /auth/token endpoint."""
    payload = {

        "grant_type": "password",
        "username": email,
        "password": password,
    }
    r = requests.post(f"{base_url}/auth/token", json=payload, timeout=10)
    r.raise_for_status()
    return r.json()["access_token"]

@pytest.mark.asyncio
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

    # Obtain a long‑lived token for API calls
    token = _get_long_lived_token(ha_container, email, password)
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    # Poll the states endpoint until the Shiva sensors are present (max 2 min)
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
