"""Tests for diagnostics."""

from unittest.mock import AsyncMock

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.syno_extended.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import SERIAL


async def test_diagnostics_redacts_secrets(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """Credentials, host and serial number are not part of the diagnostics."""
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, "device_id": "device-token"}
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)

    for key in ("host", "username", "password", "device_id"):
        assert diagnostics["entry"]["data"][key] == "**REDACTED**"
    assert diagnostics["system_coordinator"] == {
        "last_update_success": True,
        "model": "DS920+",
        "version_string": "DSM 7.2.2-72806 Update 4",
        "temperature": 41,
        "ram_mb": 8192,
        "uptime": 86400,
        "temperature_warn": False,
    }
    text = str(diagnostics)
    for secret in (
        "secret-password",
        "192.168.1.10",
        "homeassistant",
        "device-token",
        SERIAL,
    ):
        assert secret not in text
