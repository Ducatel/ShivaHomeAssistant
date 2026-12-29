"""Unit tests for the Shiva coordinator (with the HA test harness)."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock, patch

from custom_components.shiva.const import (
    ESTIMATED_HOURS_CURRENT_MONTH,
    ESTIMATED_HOURS_NEXT_MONTH,
)
from custom_components.shiva.coordinator import ShivaCoordinator

BASE_DATA = {
    "home_info": {"activiteInfos": {"soldeClient": 22.55}},
    "balance": 22.55,
    "hours_current_month": 9,
}


def _make_coordinator(hass, client=None, options=None) -> ShivaCoordinator:
    client = client or AsyncMock()
    return ShivaCoordinator(
        hass,
        client,
        update_interval=timedelta(hours=1),
        options=options,
    )


async def test_update_success_adds_last_update(hass):
    client = AsyncMock()
    client.async_get_data.return_value = dict(BASE_DATA)
    coordinator = _make_coordinator(hass, client)

    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert "last_update" in coordinator.data


async def test_update_with_estimation_adds_costs(hass):
    client = AsyncMock()
    client.async_get_data.return_value = dict(BASE_DATA)
    coordinator = _make_coordinator(
        hass,
        client,
        options={
            "prix_horaire": 20.0,
            "frais_fixes": 15.0,
            "planning_hebdo": "jeudi=3",
        },
    )
    await coordinator.async_refresh()

    data = coordinator.data
    assert ESTIMATED_HOURS_CURRENT_MONTH in data
    assert ESTIMATED_HOURS_NEXT_MONTH in data
    assert data["cout_estime_mois_courant"] > 0
    assert data["cout_estime_mois_suivant"] > 0


async def test_update_invalid_planning_disables_estimation(hass):
    client = AsyncMock()
    client.async_get_data.return_value = dict(BASE_DATA)
    coordinator = _make_coordinator(
        hass, client, options={"prix_horaire": 20.0, "planning_hebdo": "n'importe quoi"}
    )
    await coordinator.async_refresh()

    assert not coordinator.estimation_enabled
    assert ESTIMATED_HOURS_CURRENT_MONTH not in coordinator.data


async def test_api_error_retries_then_succeeds(hass):
    client = AsyncMock()
    from custom_components.shiva.api import ShivaApiError

    client.async_get_data.side_effect = [ShivaApiError("boom"), dict(BASE_DATA)]
    coordinator = _make_coordinator(hass, client)

    with patch(
        "custom_components.shiva.coordinator.asyncio.sleep", new=AsyncMock()
    ):
        await coordinator.async_refresh()

    assert coordinator.last_update_success
    assert client.async_get_data.call_count == 2


async def test_api_error_all_retries_exhausted_raises_update_failed(hass):
    from custom_components.shiva.api import ShivaApiError

    client = AsyncMock()
    client.async_get_data.side_effect = ShivaApiError("boom")
    coordinator = _make_coordinator(hass, client)

    with patch(
        "custom_components.shiva.coordinator.asyncio.sleep", new=AsyncMock()
    ):
        await coordinator.async_refresh()

    assert not coordinator.last_update_success
    assert client.async_get_data.call_count == 3


async def test_authentication_error_is_not_retried(hass):
    from homeassistant.exceptions import ConfigEntryAuthFailed

    from custom_components.shiva.api import ShivaAuthenticationError

    client = AsyncMock()
    client.async_get_data.side_effect = ShivaAuthenticationError("bad creds")
    coordinator = _make_coordinator(hass, client)

    await coordinator.async_refresh()

    assert not coordinator.last_update_success
    assert isinstance(coordinator.last_exception, ConfigEntryAuthFailed)
    # Auth errors must not be retried: a single attempt only.
    assert client.async_get_data.call_count == 1


async def test_unexpected_error_raises_update_failed(hass):
    client = AsyncMock()
    client.async_get_data.side_effect = RuntimeError("unexpected")
    coordinator = _make_coordinator(hass, client)

    await coordinator.async_refresh()
    assert not coordinator.last_update_success
