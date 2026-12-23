"""Tests for the Shiva refresh button."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shiva.button import ShivaRefreshButton
from custom_components.shiva.const import DOMAIN
from custom_components.shiva.coordinator import ShivaCoordinator

pytestmark = pytest.mark.asyncio


async def test_refresh_button_requests_coordinator_refresh():
    """Pressing the button must request a coordinator refresh."""
    coordinator = MagicMock(spec=ShivaCoordinator)
    coordinator.async_request_refresh = AsyncMock()
    entry = MockConfigEntry(domain=DOMAIN, data={})

    button = ShivaRefreshButton(coordinator, entry)
    await button.async_press()

    coordinator.async_request_refresh.assert_awaited_once_with()
    assert button.unique_id == f"{entry.entry_id}_refresh"
    assert button.device_info["identifiers"] == {(DOMAIN, entry.entry_id)}
