"""Configuration flow for Shiva integration.

The flow validates credentials using the pure HTTP ``ShivaClient``.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import ShivaApiError, ShivaAuthenticationError, ShivaClient
from .const import (
    CONF_CREDIT_IMPOT,
    CONF_EMAIL,
    CONF_FRAIS_FIXES,
    CONF_PASSWORD,
    CONF_PLANNING_HEBDO,
    CONF_PRIX_HORAIRE,
    CONF_SCAN_INTERVAL,
    CONF_SCAN_INTERVAL_HOURS,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    MAX_SCAN_INTERVAL_HOURS,
    MIN_SCAN_INTERVAL_HOURS,
)
from .estimation import parse_weekly_planning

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
                vol.Required(CONF_PASSWORD, default=defaults.get(CONF_PASSWORD, "")): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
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
            except Exception as e:  # noqa: BLE001 – last-resort guard for the UI
                _LOGGER.error("Unexpected error: %s", e)
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(self._email)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=self._email or "", data=user_input)

        return self.async_show_form(step_id="user", data_schema=self._schema(user_input), errors=errors)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> config_entries.ConfigFlowResult:
        """Handle a reauthentication request."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Confirm reauthentication with a new password."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()
        email = reauth_entry.data[CONF_EMAIL]

        if user_input is not None:
            credentials = {
                CONF_EMAIL: email,
                CONF_PASSWORD: user_input[CONF_PASSWORD],
            }
            self._email = email
            self._password = credentials[CONF_PASSWORD]
            try:
                await self._async_validate_input(credentials)
            except ShivaAuthenticationError:
                _LOGGER.error("Invalid credentials for Shiva")
                errors["base"] = "invalid_auth"
            except ShivaApiError:
                _LOGGER.error("Cannot connect to Shiva API")
                errors["base"] = "cannot_connect"
            except Exception as e:  # noqa: BLE001 – last-resort guard for the UI
                _LOGGER.error("Unexpected error: %s", e)
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={CONF_PASSWORD: credentials[CONF_PASSWORD]},
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PASSWORD): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    ),
                }
            ),
            errors=errors,
            description_placeholders={"email": email},
        )

    async def _async_validate_input(self, user_input: dict[str, Any]) -> None:
        """Validate user input by testing API connection."""
        _LOGGER.debug("Validating Shiva credentials")
        # A separate session keeps the login cookies out of other integrations
        # and out of any other Shiva config entry.
        session = async_create_clientsession(self.hass)
        client = ShivaClient(
            email=user_input[CONF_EMAIL],
            password=user_input[CONF_PASSWORD],
            session=session,
        )
        try:
            # Attempt to fetch home info – any exception will be propagated
            await client.async_get_home_info()
        finally:
            await client.async_close()
            session.detach()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> config_entries.OptionsFlow:
        """Get the options flow for this integration."""
        return ShivaOptionsFlow()


class ShivaOptionsFlow(config_entries.OptionsFlowWithReload):
    """Options flow for Shiva integration.

    ``config_entry`` is set automatically by Home Assistant.
    """

    def _default_scan_interval_hours(self) -> int:
        """Current scan interval in hours, migrating legacy seconds if any."""
        hours = self.config_entry.options.get(CONF_SCAN_INTERVAL_HOURS)
        if hours is not None:
            return int(hours)
        legacy_seconds = self.config_entry.options.get(CONF_SCAN_INTERVAL)
        if legacy_seconds:
            return max(int(legacy_seconds) // 3600, MIN_SCAN_INTERVAL_HOURS)
        return DEFAULT_SCAN_INTERVAL_HOURS

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                planning = user_input.get(CONF_PLANNING_HEBDO)
                if planning:
                    parse_weekly_planning(str(planning))
            except ValueError:
                errors[CONF_PLANNING_HEBDO] = "invalid_planning"
            else:
                options = dict(self.config_entry.options)
                # Drop the legacy seconds key: hours is now the only unit.
                options.pop(CONF_SCAN_INTERVAL, None)
                options.update(
                    {
                        key: value
                        for key, value in user_input.items()
                        if key not in (CONF_PRIX_HORAIRE, CONF_PLANNING_HEBDO)
                    }
                )
                # These fields use suggested_value instead of default. The
                # frontend omits a cleared optional field, so remove the saved
                # value as well instead of silently restoring the estimation.
                for key in (CONF_PRIX_HORAIRE, CONF_PLANNING_HEBDO):
                    value = user_input.get(key)
                    if value in (None, ""):
                        options.pop(key, None)
                    else:
                        options[key] = value
                return self.async_create_entry(title="", data=options)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_SCAN_INTERVAL_HOURS,
                        default=self._default_scan_interval_hours(),
                    ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL_HOURS, max=MAX_SCAN_INTERVAL_HOURS)),
                    vol.Optional(
                        CONF_PRIX_HORAIRE,
                        description={"suggested_value": self.config_entry.options.get(CONF_PRIX_HORAIRE)},
                    ): vol.All(vol.Coerce(float), vol.Range(min=0)),
                    vol.Optional(
                        CONF_FRAIS_FIXES,
                        default=self.config_entry.options.get(CONF_FRAIS_FIXES, 0),
                    ): vol.All(vol.Coerce(float), vol.Range(min=0)),
                    vol.Optional(
                        CONF_PLANNING_HEBDO,
                        description={"suggested_value": self.config_entry.options.get(CONF_PLANNING_HEBDO)},
                    ): str,
                    vol.Optional(
                        CONF_CREDIT_IMPOT,
                        default=self.config_entry.options.get(CONF_CREDIT_IMPOT, False),
                    ): bool,
                }
            ),
            errors=errors,
        )
