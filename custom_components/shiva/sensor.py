"""Sensor platform for Shiva integration."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import ShivaCoordinator
from .const import (
    COST_BRUT_CURRENT_MONTH,
    COST_BRUT_NEXT_MONTH,
    DOMAIN,
    ESTIMATED_HOURS_CURRENT_MONTH,
    ESTIMATED_HOURS_NEXT_MONTH,
    SAFE_HOME_INFO_KEYS,
    SENSOR_TYPES,
)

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

    # Create sensors for each sensor type; estimation sensors are only
    # created when the estimation is configured (planning + hourly price).
    entities: list[ShivaSensor] = []

    for sensor_type, sensor_config in SENSOR_TYPES.items():
        if sensor_type.startswith(("cout_estime_", "heures_estime_")) and not coordinator.estimation_enabled:
            continue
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

        # Required for translation_key names to resolve (like Kelio):
        # the entity name comes from strings.json / translations/*.json,
        # prefixed by the device name.
        self._attr_has_entity_name = True
        self._attr_translation_key = sensor_type

        # Get the value path from config (e.g., "activiteInfos.soldeClient")
        self._value_path = sensor_config.get("value_path", "")
        
        # Set device info
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Shiva Menage",
            manufacturer="Shiva",
            model="Account",
        )
        
        # Set unique ID for this sensor
        self._attr_unique_id = f"{entry.entry_id}_{sensor_type}"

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

        Only allow-listed top-level keys of ``home_info`` are exposed: the
        rest of the API payload (agences, fichesPaie, intervenants, ...) may
        contain personal data that must not end up in the frontend or the
        recorder database.
        """
        attributes = {
            "last_update": self.coordinator.data.get("last_update"),
        }

        if self.coordinator.data and "home_info" in self.coordinator.data:
            home_info = self.coordinator.data["home_info"]
            if isinstance(home_info, dict):
                attributes["home_info"] = {
                    key: home_info[key]
                    for key in SAFE_HOME_INFO_KEYS
                    if isinstance(home_info.get(key), dict)
                }

        # Cost estimation sensors: expose the estimated hours and, when the
        # tax credit deduction is on, the cost before the 50% deduction.
        if self.coordinator.data:
            cost_attributes = {
                "cout_estime_mois_courant": (
                    ESTIMATED_HOURS_CURRENT_MONTH,
                    COST_BRUT_CURRENT_MONTH,
                ),
                "cout_estime_mois_suivant": (
                    ESTIMATED_HOURS_NEXT_MONTH,
                    COST_BRUT_NEXT_MONTH,
                ),
            }
            if self._sensor_type in cost_attributes:
                hours_key, brut_key = cost_attributes[self._sensor_type]
                data = self.coordinator.data
                if data.get(hours_key) is not None:
                    attributes["heures_estimees"] = data[hours_key]
                if data.get(brut_key) is not None:
                    attributes["cout_avant_deduction"] = data[brut_key]

        return attributes

    @property
    def available(self) -> bool:
        """Return if the sensor is available."""
        return self.coordinator.last_update_success and self.native_value is not None
