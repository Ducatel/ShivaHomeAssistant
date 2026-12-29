"""The Shiva Menage integration.

Each config entry uses its own Home Assistant aiohttp session so the
cookie-based login flow cannot leak cookies between Shiva accounts.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .api import ShivaClient
from .const import (
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    CONF_SCAN_INTERVAL_HOURS,
    CONF_TOKEN,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    MIN_SCAN_INTERVAL_HOURS,
)
from .coordinator import ShivaCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BUTTON]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Shiva from a config entry."""
    _LOGGER.debug("Setting up Shiva integration")

    hass.data.setdefault(DOMAIN, {})

    email = entry.data.get(CONF_EMAIL)
    password = entry.data.get(CONF_PASSWORD)

    if not email or not password:
        _LOGGER.error("Missing email or password in configuration")
        return False

    # Scan interval is expressed in hours. Options saved before 0.3.0 stored
    # seconds in the legacy "scan_interval" key: convert them.
    scan_interval_hours = entry.options.get(CONF_SCAN_INTERVAL_HOURS)
    if scan_interval_hours is None:
        legacy_seconds = entry.options.get(CONF_SCAN_INTERVAL)
        scan_interval_hours = (
            max(int(legacy_seconds) // 3600, MIN_SCAN_INTERVAL_HOURS)
            if legacy_seconds
            else DEFAULT_SCAN_INTERVAL_HOURS
        )
    scan_interval_hours = max(int(scan_interval_hours), MIN_SCAN_INTERVAL_HOURS)

    def _on_tokens_updated(access_token: str | None, refresh_token: str | None) -> None:
        """Persist OAuth tokens in the config entry so they survive restarts."""
        new_data = dict(entry.data)
        new_data[CONF_TOKEN] = access_token
        new_data[CONF_REFRESH_TOKEN] = refresh_token
        hass.config_entries.async_update_entry(entry, data=new_data)

    # Use a dedicated session: its cookie jar belongs only to this config entry.
    # Home Assistant detaches it automatically when the entry is unloaded.
    client = ShivaClient(
        email=email,
        password=password,
        session=async_create_clientsession(hass),
        on_tokens_updated=_on_tokens_updated,
    )
    client.restore_tokens(entry.data.get(CONF_TOKEN), entry.data.get(CONF_REFRESH_TOKEN))

    coordinator = ShivaCoordinator(
        hass=hass,
        client=client,
        update_interval=timedelta(hours=scan_interval_hours),
        options=entry.options,
        config_entry=entry,
    )

    hass.data[DOMAIN][entry.entry_id] = {
        "coordinator": coordinator,
        "client": client,
    }

    # OptionsFlowWithReload reloads the entry only when options change. Token
    # persistence updates entry.data and must not reload entities mid-refresh.
    await coordinator.async_config_entry_first_refresh()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    _LOGGER.debug("Unloading Shiva integration")

    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok
