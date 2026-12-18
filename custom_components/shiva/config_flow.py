"""Configuration flow for Shiva integration.

The flow validates credentials using the pure HTTP ``ShivaClient``.
"""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback

from .api import ShivaApiError, ShivaAuthenticationError, ShivaClient
from .const import (
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configuration flow handler for Shiva integration."""

    VERSION = 1

    def __init__(self) -> None:
        self._email: str | None = None
        self._password: str | None = None

    @callback
    def _schema(self, defaults: dict[str, Any] | None = None) -> vol.Schema:
        defaults = defaults or {}
        return vol.Schema(
            {
                vol.Required(CONF_EMAIL, default=defaults.get(CONF_EMAIL, "")): str,
                vol.Required(CONF_PASSWORD, default=defaults.get(CONF_PASSWORD, "")): str,
            }
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle the initial configuration step."""
        _LOGGER.debug("Starting Shiva configuration flow")
        errors: dict[str, str] = {}

        if user_input is not None:
            self._email = user_input[CONF_EMAIL]
            self._password = user_input[CONF_PASSWORD]

            try:
                await self._async_validate_input(user_input)
            except ShivaAuthenticationError:
                _LOGGER.error("Invalid credentials for Shiva")
                errors["base"] = "invalid_auth"
            except ShivaApiError:
                _LOGGER.error("Cannot connect to Shiva API")
                errors["base"] = "cannot_connect"
            except Exception as e:  # pragma: no cover – unexpected
                _LOGGER.error("Unexpected error: %s", e)
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(self._email)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=self._email or "", data=user_input)

        return self.async_show_form(step_id="user", data_schema=self._schema(user_input), errors=errors)

    async def _async_validate_input(self, user_input: dict[str, Any]) -> None:
        """Validate user input by testing API connection."""
        _LOGGER.debug("Validating Shiva credentials")
        client = ShivaClient(email=user_input[CONF_EMAIL], password=user_input[CONF_PASSWORD])
        try:
            # Attempt to fetch home info – any exception will be propagated
            await client.async_get_home_info()
        finally:
            await client.async_close()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> config_entries.OptionsFlow:
        """Get the options flow for this integration."""
        return ShivaOptionsFlow()


class ShivaOptionsFlow(config_entries.OptionsFlow):
    """Options flow for Shiva integration.

    ``config_entry`` is set automatically by Home Assistant.
    """

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        if user_input is not None:
            options = dict(self.config_entry.options)
            options.update(user_input)
            return self.async_create_entry(title="", data=options)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_SCAN_INTERVAL,
                        default=self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): vol.All(
                        vol.Coerce(int),
                        vol.Range(min=MIN_SCAN_INTERVAL, max=86400),
                    ),
                }
            ),
        )
