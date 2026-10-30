"""Configuration flow for Shiva integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ShivaApiError, ShivaAuthenticationError, ShivaClient
from .const import CONF_EMAIL, CONF_PASSWORD, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


class ConfigFlow(config_entries.ConfigFlow):
    """Configuration flow handler for Shiva integration."""

    VERSION = 1
    CONNECTION_CLASS = config_entries.CONN_CLASS_CLOUD_POLL

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._email: str | None = None
        self._password: str | None = None

    @callback
    def _schema(self, defaults: dict[str, Any] | None = None) -> vol.Schema:
        """Create configuration schema."""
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
            except Exception as e:
                _LOGGER.error("Unexpected error: %s", e)
                errors["base"] = "unknown"
            else:
                # Set unique ID based on email
                await self.async_set_unique_id(self._email)
                self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title=self._email,
                    data=user_input,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self._schema(user_input),
            errors=errors,
        )

    async def _async_validate_input(self, user_input: dict[str, Any]) -> None:
        """Validate user input by testing API connection."""
        _LOGGER.debug("Validating Shiva credentials")

        session = async_get_clientsession(self.hass)
        client = ShivaClient(
            session=session,
            email=user_input[CONF_EMAIL],
            password=user_input[CONF_PASSWORD],
        )

        try:
            # Try to get home info to validate credentials
            await client.async_get_home_info()
            _LOGGER.debug("Successfully validated Shiva credentials")
        except ShivaAuthenticationError as e:
            _LOGGER.debug("Authentication failed: %s", e)
            raise
        except ShivaApiError as e:
            _LOGGER.debug("API error: %s", e)
            raise
        finally:
            # Clean up - the session will be closed by the context manager
            pass

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> config_entries.OptionsFlow:
        """Get the options flow for this integration."""
        return ShivaOptionsFlow(config_entry)


class ShivaOptionsFlow(config_entries.OptionsFlow):
    """Options flow for Shiva integration."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize options flow."""
        self.config_entry = config_entry
        self.options = dict(config_entry.options)

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle the initial options step."""
        if user_input is not None:
            self.options.update(user_input)
            return self.async_create_entry(title="", data=self.options)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Optional(
                    CONF_SCAN_INTERVAL,
                    default=self.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
                ): int,
            }),
        )
