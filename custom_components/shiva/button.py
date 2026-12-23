"""Button platform for Shiva integration."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import ShivaCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Shiva buttons from a config entry."""
    coordinator: ShivaCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    async_add_entities([ShivaRefreshButton(coordinator, entry)])


class ShivaRefreshButton(ButtonEntity):
    """Button that requests an immediate Shiva data refresh."""

    _attr_has_entity_name = True
    _attr_translation_key = "refresh"
    _attr_icon = "mdi:refresh"

    def __init__(
        self,
        coordinator: ShivaCoordinator,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the refresh button."""
        self.coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_refresh"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Shiva Menage",
            manufacturer="Shiva",
            model="Account",
        )

    async def async_press(self) -> None:
        """Refresh data without waiting for the next scheduled interval."""
        await self.coordinator.async_request_refresh()
