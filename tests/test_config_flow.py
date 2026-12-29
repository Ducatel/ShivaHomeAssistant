"""Unit tests for the Shiva config flow (with the HA test harness)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_validation as cv

from custom_components.shiva.const import CONF_SCAN_INTERVAL, DOMAIN

pytestmark = pytest.mark.asyncio

SAMPLE_HOME_INFO = {"activiteInfos": {"soldeClient": 22.55}}


def _patch_client(result=None, exc=None):
    """Patch ShivaClient in the config flow module."""
    client = AsyncMock()
    if exc is not None:
        client.async_get_home_info.side_effect = exc
    else:
        client.async_get_home_info.return_value = result or SAMPLE_HOME_INFO
    return patch("custom_components.shiva.config_flow.ShivaClient", return_value=client)


def _serialize_schema(schema):
    """Serialize with the API provided by the installed HA version."""
    try:
        import probatio
    except ImportError:
        import voluptuous_serialize

        return voluptuous_serialize.convert(
            schema, custom_serializer=cv.custom_serializer
        )
    return probatio.to_field_list(schema, custom_serializer=cv.custom_serializer)


async def test_user_form_shown(hass, enable_custom_integrations):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}


async def test_user_flow_success(hass, enable_custom_integrations):
    with _patch_client():
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"email": "user@example.com", "password": "secret"},
        )
        await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "user@example.com"
    assert result["data"]["email"] == "user@example.com"


async def test_user_flow_invalid_auth(hass, enable_custom_integrations):
    from custom_components.shiva.api import ShivaAuthenticationError

    with _patch_client(exc=ShivaAuthenticationError("nope")):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"email": "user@example.com", "password": "wrong"},
        )
        await hass.async_block_till_done()

    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


async def test_user_flow_cannot_connect(hass, enable_custom_integrations):
    from custom_components.shiva.api import ShivaApiError

    with _patch_client(exc=ShivaApiError("down")):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"email": "user@example.com", "password": "secret"},
        )
        await hass.async_block_till_done()

    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_unexpected_error(hass, enable_custom_integrations):
    with _patch_client(exc=RuntimeError("boom")):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"email": "user@example.com", "password": "secret"},
        )
        await hass.async_block_till_done()

    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "unknown"}


async def test_user_flow_duplicate_entry(hass, enable_custom_integrations):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="user@example.com", data={"email": "user@example.com", "password": "x"}
    )
    entry.add_to_hass(hass)

    with _patch_client():
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"email": "user@example.com", "password": "secret"},
        )
        await hass.async_block_till_done()

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_form_shown(hass, enable_custom_integrations):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="user@example.com", data={"email": "user@example.com", "password": "x"}
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "init"
    # The HTTP layer serializes the schema before returning it to the UI.
    _serialize_schema(result["data_schema"])


async def test_options_save_valid_planning_drops_legacy_seconds(
    hass, enable_custom_integrations
):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user@example.com",
        data={"email": "user@example.com", "password": "x"},
        options={CONF_SCAN_INTERVAL: 7200, "prix_horaire": 20.0},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "scan_interval_hours": 2,
            "prix_horaire": 21.5,
            "frais_fixes": 10.0,
            "planning_hebdo": "jeudi=3, samedi=1.5",
            "credit_impot": True,
        },
    )
    await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"]["scan_interval_hours"] == 2
    assert result["data"]["prix_horaire"] == 21.5
    assert result["data"]["credit_impot"] is True
    # The legacy seconds key must be dropped when new options are saved.
    assert CONF_SCAN_INTERVAL not in result["data"]


async def test_options_invalid_planning_shows_error(hass, enable_custom_integrations):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="user@example.com", data={"email": "user@example.com", "password": "x"}
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "scan_interval_hours": 1,
            "prix_horaire": 20.0,
            "frais_fixes": 0,
            "planning_hebdo": "jeudi trois",
            "credit_impot": False,
        },
    )
    await hass.async_block_till_done()

    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"planning_hebdo": "invalid_planning"}


async def test_user_flow_uses_dedicated_session(hass, enable_custom_integrations):
    with (
        patch("custom_components.shiva.config_flow.async_create_clientsession") as create_session,
        _patch_client() as client_cls,
    ):
        create_session.return_value = MagicMock()
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"email": "user@example.com", "password": "secret"},
        )
        await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    create_session.assert_called_once_with(hass)
    assert client_cls.call_args.kwargs["session"] is create_session.return_value
    create_session.return_value.detach.assert_called_once_with()


async def test_options_without_price_can_be_saved(hass, enable_custom_integrations):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user@example.com",
        data={"email": "user@example.com", "password": "x"},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"scan_interval_hours": 2}
    )
    await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"]["scan_interval_hours"] == 2
    assert "prix_horaire" not in result["data"]


async def test_options_clearing_estimation_removes_saved_values(
    hass, enable_custom_integrations
):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user@example.com",
        data={"email": "user@example.com", "password": "x"},
        options={
            "prix_horaire": 20.0,
            "planning_hebdo": "jeudi=3",
            "frais_fixes": 0,
            "credit_impot": False,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"scan_interval_hours": 1, "frais_fixes": 0, "credit_impot": False},
    )
    await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert "prix_horaire" not in result["data"]
    assert "planning_hebdo" not in result["data"]


async def test_reauth_flow_updates_password(hass, enable_custom_integrations):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user@example.com",
        data={"email": "user@example.com", "password": "old-secret"},
    )
    entry.add_to_hass(hass)

    with _patch_client() as client_cls:
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_REAUTH,
                "entry_id": entry.entry_id,
                "unique_id": entry.unique_id,
            },
            data=entry.data,
        )
        assert result["type"] == FlowResultType.FORM
        assert result["step_id"] == "reauth_confirm"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"password": "new-secret"}
        )
        await hass.async_block_till_done()

    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data["password"] == "new-secret"
    assert client_cls.call_args.kwargs["email"] == "user@example.com"
    assert client_cls.call_args.kwargs["password"] == "new-secret"


async def test_reauth_invalid_auth_keeps_form(hass, enable_custom_integrations):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.shiva.api import ShivaAuthenticationError

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user@example.com",
        data={"email": "user@example.com", "password": "old-secret"},
    )
    entry.add_to_hass(hass)

    with _patch_client(exc=ShivaAuthenticationError("wrong")):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_REAUTH,
                "entry_id": entry.entry_id,
                "unique_id": entry.unique_id,
            },
            data=entry.data,
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"password": "wrong"}
        )
        await hass.async_block_till_done()

    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}
    assert entry.data["password"] == "old-secret"
