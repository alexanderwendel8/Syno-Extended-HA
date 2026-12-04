"""Tests for setup, unload and the coordinator."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.syno_extended.api import (
    SynoApiError,
    SynoCannotConnect,
    SynoInvalidAuth,
)
from custom_components.syno_extended.const import DOMAIN

from .conftest import SERIAL, SYSTEM_INFO

TEMPERATURE = "sensor.ds920_temperature"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _device(hass: HomeAssistant, entry: MockConfigEntry) -> dr.DeviceEntry:
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return device


async def _poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done(wait_background_tasks=True)


def _has_reauth_flow(hass: HomeAssistant) -> bool:
    return any(
        flow["context"]["source"] == SOURCE_REAUTH
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    )


async def test_setup_and_unload(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """The NAS becomes a device; unloading closes the session."""
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED

    device = _device(hass, config_entry)
    assert device.identifiers == {(DOMAIN, SERIAL)}
    assert device.name == "DS920+"
    assert device.manufacturer == "Synology"
    assert device.model == "DS920+"
    assert device.serial_number == SERIAL
    assert device.sw_version == "DSM 7.2.2-72806 Update 4"

    mock_api["logout"].side_effect = SynoApiError("ignored")
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED
    mock_api["logout"].assert_awaited_once()


@pytest.mark.parametrize(
    ("side_effect", "state", "reauth"),
    [
        (SynoInvalidAuth("wrong"), ConfigEntryState.SETUP_ERROR, True),
        (SynoCannotConnect("offline"), ConfigEntryState.SETUP_RETRY, False),
    ],
)
async def test_setup_login_fails(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
    side_effect: Exception,
    state: ConfigEntryState,
    reauth: bool,
) -> None:
    """A failed login starts reauth or is retried."""
    mock_api["login"].side_effect = side_effect
    await _setup(hass, config_entry)
    assert config_entry.state is state
    assert _has_reauth_flow(hass) is reauth


async def test_setup_first_refresh_fails(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """The session is closed if the first update fails."""
    mock_api["system_info"].side_effect = SynoApiError("no data")
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    mock_api["logout"].assert_awaited_once()


async def test_update_errors(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """Failed updates make entities unavailable; invalid auth starts reauth."""
    await _setup(hass, config_entry)
    assert hass.states.get(TEMPERATURE).state == "41"

    mock_api["system_info"].side_effect = SynoCannotConnect("offline")
    await _poll(hass)
    assert hass.states.get(TEMPERATURE).state == STATE_UNAVAILABLE
    assert not _has_reauth_flow(hass)

    mock_api["system_info"].side_effect = SynoInvalidAuth("password changed")
    await _poll(hass)
    assert _has_reauth_flow(hass)


async def test_dsm_version_updates_device(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """A DSM update changes the software version of the device."""
    await _setup(hass, config_entry)
    registry = dr.async_get(hass)

    mock_api["system_info"].return_value = replace(
        SYSTEM_INFO, version_string="DSM 7.3-81180"
    )
    await _poll(hass)
    device = _device(hass, config_entry)
    assert device.sw_version == "DSM 7.3-81180"

    # An unknown version keeps the stored one.
    mock_api["system_info"].return_value = replace(SYSTEM_INFO, version_string=None)
    await _poll(hass)
    assert _device(hass, config_entry).sw_version == "DSM 7.3-81180"

    # A device removed from the registry is not created again by an update.
    registry.async_remove_device(device.id)
    mock_api["system_info"].return_value = SYSTEM_INFO
    await _poll(hass)
    assert not dr.async_entries_for_config_entry(registry, config_entry.entry_id)
