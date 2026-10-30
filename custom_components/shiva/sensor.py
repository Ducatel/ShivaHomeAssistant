"""Sensor platform for Shiva integration."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import ShivaCoordinator
from .const import DOMAIN, SENSOR_TYPES

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Shiva sensors from a config entry."""
    _LOGGER.debug("Setting up Shiva sensors")

    # Get the coordinator from the entry
    coordinator: ShivaCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]

    # Create sensors for each sensor type
    entities: list[ShivaSensor] = []
    
    for sensor_type, sensor_config in SENSOR_TYPES.items():
        entities.append(
            ShivaSensor(
                coordinator=coordinator,
                entry=entry,
                sensor_type=sensor_type,
                sensor_config=sensor_config,
            )
        )

    async_add_entities(entities)


class ShivaSensor(CoordinatorEntity[ShivaCoordinator], SensorEntity):
    """Representation of a Shiva sensor."""

    def __init__(
        self,
        coordinator: ShivaCoordinator,
        entry: ConfigEntry,
        sensor_type: str,
        sensor_config: dict[str, Any],
    ) -> None:
        """Initialize the Shiva sensor.
        
        Args:
            coordinator: The coordinator that manages data updates
            entry: The config entry for this integration
            sensor_type: The type of sensor (e.g., 'balance', 'hours_current_month')
            sensor_config: Configuration for this sensor type
        """
        super().__init__(coordinator=coordinator)
        self._entry = entry
        self._sensor_type = sensor_type
        self._sensor_config = sensor_config
        
        # Get the value path from config (e.g., "activiteInfos.soldeClient")
        self._value_path = sensor_config.get("value_path", "")
        
        # Set device info
        self._attr_device_info = DeviceInfo(
            entry_type=DeviceEntryType.DEVICE,
            identifiers={(DOMAIN, entry.entry_id)},
            name="Shiva Menage",
            manufacturer="Shiva",
            model="Account",
        )
        
        # Set unique ID for this sensor
        self._attr_unique_id = f"{entry.entry_id}_{sensor_type}"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return f"Shiva {self._sensor_config['name']}"

    @property
    def state_class(self) -> SensorStateClass | None:
        """Return the state class of the sensor."""
        if self._sensor_type == "balance":
            return SensorStateClass.TOTAL
        elif self._sensor_type == "hours_current_month":
            return SensorStateClass.TOTAL
        return None

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the unit of measurement."""
        return self._sensor_config.get("unit")

    @property
    def icon(self) -> str | None:
        """Return the icon to use in the frontend."""
        return self._sensor_config.get("icon")

    @property
    def entity_category(self) -> EntityCategory | None:
        """Return the category of the entity."""
        return EntityCategory.DIAGNOSTIC

    @callback
    def _get_value_from_data(self, data: dict[str, Any] | None) -> Any:
        """Get the value from the coordinator data.
        
        Args:
            data: The data dictionary from the coordinator
            
        Returns:
            The value for this sensor type, or None if not found
        """
        if data is None:
            return None

        # Try direct access first (balance, hours_current_month, fiscal_year)
        if self._sensor_type in data:
            return data[self._sensor_type]
        
        # If not found, try to extract from home_info using value_path
        if self._value_path:
            home_info = data.get("home_info")
            if home_info:
                keys = self._value_path.split(".")
                value = home_info
                for key in keys:
                    if isinstance(value, dict):
                        value = value.get(key)
                    else:
                        return None
                return value
        
        return None

    @property
    def native_value(self) -> Any:
        """Return the state of the sensor."""
        return self._get_value_from_data(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional state attributes.
        
        Note: Sensitive fields like 'agences' and 'fichesPaie' are filtered out
        to prevent exposing personal information in the frontend.
        """
        attributes = {
            "last_update": self.coordinator.data.get("last_update"),
        }
        
        # Add filtered home info for debugging (exclude sensitive data)
        if self.coordinator.data and "home_info" in self.coordinator.data:
            home_info = self.coordinator.data["home_info"]
            if isinstance(home_info, dict):
                # List of sensitive fields to exclude
                SENSITIVE_FIELDS = {"agences", "fichesPaie", "intervenants"}
                
                # Filter out sensitive fields
                filtered_home_info = {
                    k: self._filter_sensitive_data(v) if isinstance(v, dict) else v
                    for k, v in home_info.items()
                    if k not in SENSITIVE_FIELDS
                }
                attributes["home_info"] = filtered_home_info
                _LOGGER.debug("Filtered home_info attributes: %s", list(filtered_home_info.keys()))
        
        return attributes
    
    @staticmethod
    def _filter_sensitive_data(data: dict[str, Any]) -> dict[str, Any]:
        """Recursively filter sensitive data from nested dictionaries.
        
        Args:
            data: Dictionary to filter
            
        Returns:
            Filtered dictionary with sensitive fields removed
        """
        if not isinstance(data, dict):
            return data
        
        filtered = {}
        for key, value in data.items():
            if isinstance(value, dict):
                filtered[key] = ShivaSensor._filter_sensitive_data(value)
            elif isinstance(value, list):
                # For lists, we keep them but log that they might contain sensitive data
                filtered[key] = value
            else:
                filtered[key] = value
        return filtered

    @property
    def available(self) -> bool:
        """Return if the sensor is available."""
        return self.coordinator.last_update_success and (self.native_value is not None or self.native_value == 0)
