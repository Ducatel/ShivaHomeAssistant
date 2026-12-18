"""The Shiva Menage integration.

The integration creates a :class:`ShivaClient` backed by the shared Home
Assistant aiohttp session (pure HTTP, no external browser needed).
"""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ShivaClient
from .const import (
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    CONF_TOKEN,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MIN_SCAN_INTERVAL,
)
from .coordinator import ShivaCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Shiva from a config entry."""
    _LOGGER.debug("Setting up Shiva integration")

    hass.data.setdefault(DOMAIN, {})

    email = entry.data.get(CONF_EMAIL)
    password = entry.data.get(CONF_PASSWORD)

    if not email or not password:
        _LOGGER.error("Missing email or password in configuration")
        return False

    # Clamp defensively: options saved before validation existed may hold
    # values that DataUpdateCoordinator cannot handle (0 or negative).
    scan_interval = max(
        entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        MIN_SCAN_INTERVAL,
    )

    def _on_tokens_updated(access_token: str | None, refresh_token: str | None) -> None:
        """Persist OAuth tokens in the config entry so they survive restarts."""
        new_data = dict(entry.data)
        new_data[CONF_TOKEN] = access_token
        new_data[CONF_REFRESH_TOKEN] = refresh_token
        hass.config_entries.async_update_entry(entry, data=new_data)

    # Initialise the HTTP based client with the shared HA aiohttp session
    client = ShivaClient(
        email=email,
        password=password,
        session=async_get_clientsession(hass),
        on_tokens_updated=_on_tokens_updated,
    )
    client.restore_tokens(entry.data.get(CONF_TOKEN), entry.data.get(CONF_REFRESH_TOKEN))

    coordinator = ShivaCoordinator(
        hass=hass,
        client=client,
        update_interval=timedelta(seconds=scan_interval),
    )

    hass.data[DOMAIN][entry.entry_id] = {
        "coordinator": coordinator,
        "client": client,
    }

    await coordinator.async_config_entry_first_refresh()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    _LOGGER.debug("Unloading Shiva integration")

    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok
