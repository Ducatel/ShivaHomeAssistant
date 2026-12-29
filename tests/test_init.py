"""Unit tests for the Shiva integration setup (with the HA test harness)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shiva.const import (
    CONF_REFRESH_TOKEN,
    CONF_TOKEN,
    DOMAIN,
)

pytestmark = pytest.mark.asyncio

DATA = {
    "home_info": {"activiteInfos": {"soldeClient": 22.55}},
    "balance": 22.55,
    "hours_current_month": 9,
}


def _make_entry(options: dict | None = None) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id="user@example.com",
        data={"email": "user@example.com", "password": "secret"},
        options=options or {},
    )


def _patch_client() -> tuple:
    """Patch ShivaClient so setup works without network."""
    client = AsyncMock()
    client.restore_tokens = MagicMock()
    client.async_get_data.return_value = dict(DATA)
    client.async_login = AsyncMock()
    client.async_close = AsyncMock()
    return (
        patch("custom_components.shiva.ShivaClient", return_value=client),
        client,
    )


async def test_setup_missing_credentials_fails(hass, enable_custom_integrations):
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)

    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is not ConfigEntryState.LOADED


async def test_setup_creates_sensors_and_unloads(hass, enable_custom_integrations):
    entry = _make_entry()
    entry.add_to_hass(hass)
    patcher, _client = _patch_client()

    with patcher:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    stored = hass.data[DOMAIN][entry.entry_id]
    assert "coordinator" in stored and "client" in stored

    sensor_ids = [
        s.entity_id
        for s in hass.states.async_all()
        if s.entity_id.startswith("sensor.") and "shiva" in s.entity_id
    ]
    button_ids = [
        s.entity_id
        for s in hass.states.async_all()
        if s.entity_id.startswith("button.") and "shiva" in s.entity_id
    ]
    # balance + hours (the fiscal_year sensor was removed), plus refresh button
    assert len(sensor_ids) == 2, sensor_ids
    assert len(button_ids) == 1, button_ids

    with patcher:
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.entry_id not in hass.data[DOMAIN]


async def test_setup_with_estimation_creates_all_sensors(hass, enable_custom_integrations):
    entry = _make_entry(
        options={
            "prix_horaire": 20.0,
            "frais_fixes": 15.0,
            "planning_hebdo": "jeudi=3",
        }
    )
    entry.add_to_hass(hass)
    patcher, _client = _patch_client()

    with patcher:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    sensor_ids = [
        s.entity_id
        for s in hass.states.async_all()
        if s.entity_id.startswith("sensor.") and "shiva" in s.entity_id
    ]
    # 2 base sensors + 2 estimated hours + 2 estimated costs
    assert len(sensor_ids) == 6, sensor_ids


async def test_setup_restores_persisted_tokens(hass, enable_custom_integrations):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user@example.com",
        data={
            "email": "user@example.com",
            "password": "secret",
            CONF_TOKEN: "ACCESS_SAVED",
            CONF_REFRESH_TOKEN: "REFRESH_SAVED",
        },
    )
    entry.add_to_hass(hass)
    patcher, client = _patch_client()

    with patcher:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert client.restore_tokens.called
    assert client.restore_tokens.call_args.args == ("ACCESS_SAVED", "REFRESH_SAVED")
    # No login needed: the API call used the restored token.
    client.async_get_data.assert_called()


async def test_tokens_are_persisted_on_update(hass, enable_custom_integrations):
    entry = _make_entry()
    entry.add_to_hass(hass)
    patcher, _client = _patch_client()

    with patcher as mock_client_cls:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        from homeassistant.helpers.aiohttp_client import async_get_clientsession

        assert (
            mock_client_cls.call_args.kwargs["session"]
            is not async_get_clientsession(hass)
        )
        # Invoke the persistence callback wired into the real client.
        callback = mock_client_cls.call_args.kwargs["on_tokens_updated"]
        with patch.object(hass.config_entries, "async_reload", new=AsyncMock()) as reload:
            callback("NEW_ACCESS", "NEW_REFRESH")
        reload.assert_not_called()

    assert entry.data[CONF_TOKEN] == "NEW_ACCESS"
    assert entry.data[CONF_REFRESH_TOKEN] == "NEW_REFRESH"
    assert not entry.update_listeners
