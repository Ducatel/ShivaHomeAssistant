"""Unit tests for the Shiva sensor entities (with the HA test harness)."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shiva.const import DOMAIN
from custom_components.shiva.coordinator import ShivaCoordinator
from custom_components.shiva.sensor import ShivaSensor

pytestmark = pytest.mark.asyncio

HOME_INFO = {
    "activiteInfos": {
        "soldeClient": 22.55,
        "cumulHeuresFacture": 9,
        "attestationFiscale": {"id": 42, "anneeFiscale": "2025"},
    },
    "agences": [{"id": 1}],
    "fichesPaie": [{"secret": True}],
}


def _make_coordinator(hass, options=None) -> ShivaCoordinator:
    client = AsyncMock()
    client.async_get_data.return_value = {
        "home_info": HOME_INFO,
        "balance": 22.55,
        "hours_current_month": 9,
    }
    return ShivaCoordinator(hass, client, update_interval=timedelta(hours=1), options=options)


async def _refresh(hass, coordinator):
    await coordinator.async_refresh()
    await hass.async_block_till_done()


def _sensor(hass, coordinator, sensor_type: str) -> ShivaSensor:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="entry-1", data={})
    return ShivaSensor(
        coordinator=coordinator,
        entry=entry,
        sensor_type=sensor_type,
        sensor_config={"name": "x", "unit": "€", "icon": "mdi:x"},
    )


async def test_sensor_state_class(hass):
    coordinator = _make_coordinator(hass)
    await _refresh(hass, coordinator)

    balance = _sensor(hass, coordinator, "balance")
    hours = _sensor(hass, coordinator, "hours_current_month")
    fiscal = _sensor(hass, coordinator, "fiscal_year")
    cost = _sensor(hass, coordinator, "cout_estime_mois_courant")

    assert balance.state_class is not None
    assert hours.state_class is not None
    assert fiscal.state_class is None
    assert cost.state_class is None


async def test_sensor_value_extraction(hass):
    coordinator = _make_coordinator(hass)
    await _refresh(hass, coordinator)

    assert _sensor(hass, coordinator, "balance").native_value == 22.55
    assert _sensor(hass, coordinator, "hours_current_month").native_value == 9


async def test_sensor_value_from_value_path(hass):
    coordinator = _make_coordinator(hass)
    await _refresh(hass, coordinator)

    sensor = ShivaSensor(
        coordinator=coordinator,
        entry=MockConfigEntry(domain=DOMAIN, unique_id="e", data={}),
        sensor_type="fiscal_year",
        sensor_config={
            "name": "Année fiscale",
            "unit": "",
            "value_path": "activiteInfos.attestationFiscale.anneeFiscale",
        },
    )
    assert sensor.native_value == "2025"


async def test_sensor_value_missing_returns_none(hass):
    coordinator = _make_coordinator(hass)
    sensor = _sensor(hass, coordinator, "balance")  # no data refreshed yet

    assert sensor.native_value is None
    assert not sensor.available


async def test_sensor_available_with_zero_value(hass):
    client = AsyncMock()
    client.async_get_data.return_value = {
        "home_info": {"activiteInfos": {"soldeClient": 0}},
        "balance": 0,
        "hours_current_month": 0,
    }
    coordinator = ShivaCoordinator(hass, client, update_interval=timedelta(hours=1))
    await _refresh(hass, coordinator)

    sensor = _sensor(hass, coordinator, "balance")
    assert sensor.native_value == 0
    assert sensor.available


async def test_attributes_allowlist_filters_sensitive_data(hass):
    coordinator = _make_coordinator(hass)
    await _refresh(hass, coordinator)

    sensor = _sensor(hass, coordinator, "balance")
    attrs = sensor.extra_state_attributes

    assert attrs["last_update"] is not None
    home_info = attrs["home_info"]
    assert "activiteInfos" in home_info
    # Sensitive top-level keys must be excluded
    assert "agences" not in home_info
    assert "fichesPaie" not in home_info
    assert "intervenants" not in home_info


async def test_cost_sensor_attributes(hass):
    coordinator = _make_coordinator(
        hass,
        options={
            "prix_horaire": 20.0,
            "frais_fixes": 15.0,
            "planning_hebdo": "jeudi=3",
            "credit_impot": True,
        },
    )
    await _refresh(hass, coordinator)

    current = _sensor(hass, coordinator, "cout_estime_mois_courant")
    next_month = _sensor(hass, coordinator, "cout_estime_mois_suivant")

    assert current.native_value is not None
    assert current.extra_state_attributes["heures_estimees"] is not None
    assert next_month.extra_state_attributes["cout_avant_deduction"] > next_month.native_value


async def test_hours_sensor_values(hass):
    coordinator = _make_coordinator(
        hass, options={"prix_horaire": 20.0, "planning_hebdo": "jeudi=3"}
    )
    await _refresh(hass, coordinator)

    from custom_components.shiva.const import SENSOR_TYPES

    sensor = ShivaSensor(
        coordinator=coordinator,
        entry=MockConfigEntry(domain=DOMAIN, unique_id="e", data={}),
        sensor_type="heures_estime_mois_courant",
        sensor_config=SENSOR_TYPES["heures_estime_mois_courant"],
    )
    assert sensor.native_value is not None
    assert sensor.native_unit_of_measurement == "h"
