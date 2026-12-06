"""Tests for the sensors."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from .conftest import SERIAL, SYSTEM_INFO


async def test_sensors(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """The system information is shown as sensors of the NAS."""
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    temperature = hass.states.get("sensor.ds920_temperature")
    assert temperature.state == "41"
    assert temperature.attributes["unit_of_measurement"] == "°C"
    assert hass.states.get("sensor.ds920_installed_memory").state == "8192"
    version = hass.states.get("sensor.ds920_dsm_version")
    assert version.state == "DSM 7.2.2-72806 Update 4"

    registry = er.async_get(hass)
    assert {
        entry.unique_id
        for entry in er.async_entries_for_config_entry(registry, config_entry.entry_id)
    } == {
        f"{SERIAL}_temperature",
        f"{SERIAL}_memory",
        f"{SERIAL}_dsm_version",
        f"{SERIAL}_last_boot",
        f"{SERIAL}_temperature_warning",
    }
    assert hass.states.get("binary_sensor.ds920_temperature_warning").state == "off"

    # Values the NAS does not report are unknown.
    mock_api["system_info"].return_value = replace(SYSTEM_INFO, temperature=None)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.ds920_temperature").state == STATE_UNKNOWN

    mock_api["system_info"].return_value = replace(SYSTEM_INFO, temperature_warn=True)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=122))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("binary_sensor.ds920_temperature_warning").state == "on"


async def test_last_boot(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
    freezer: FrozenDateTimeFactory,
) -> None:
    """The start of the NAS is calculated from its uptime and kept stable."""
    freezer.move_to("2026-12-06 12:00:00+00:00")
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    entity_id = "sensor.ds920_last_boot"
    assert hass.states.get(entity_id).state == "2026-12-05T12:00:00+00:00"

    async def poll(uptime: int | None) -> str:
        mock_api["system_info"].return_value = replace(SYSTEM_INFO, uptime=uptime)
        freezer.tick(timedelta(seconds=61))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
        return hass.states.get(entity_id).state

    # A slightly different result (duration of the request) changes nothing.
    assert await poll(86400 + 70) == "2026-12-05T12:00:00+00:00"
    # The NAS was restarted.
    assert await poll(30) == "2026-12-06T12:01:32+00:00"
    assert await poll(None) == STATE_UNKNOWN
