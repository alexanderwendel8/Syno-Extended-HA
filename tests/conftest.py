"""Fixtures for Syno Extended tests."""

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.syno_extended.api import SynoApiClient, SynoSystemInfo
from custom_components.syno_extended.const import DOMAIN

SERIAL = "2150ABC123456"

SYSTEM_INFO = SynoSystemInfo(
    serial=SERIAL,
    model="DS920+",
    version_string="DSM 7.2.2-72806 Update 4",
    temperature=41,
    ram_mb=8192,
)

CONNECTION = {
    CONF_HOST: "192.168.1.10",
    CONF_PORT: 5001,
    CONF_USERNAME: "homeassistant",
    CONF_PASSWORD: "secret-password",
    CONF_VERIFY_SSL: True,
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading of the custom integration in all tests."""


@pytest.fixture
def config_entry(hass) -> MockConfigEntry:
    """Return a config entry added to Home Assistant."""
    entry = MockConfigEntry(
        domain=DOMAIN, title="DS920+", unique_id=SERIAL, data=dict(CONNECTION)
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def mock_api() -> Generator[dict[str, AsyncMock]]:
    """Patch the API client methods; no HTTP requests are made."""
    with (
        patch.object(SynoApiClient, "async_login", AsyncMock()) as login,
        patch.object(SynoApiClient, "async_logout", AsyncMock()) as logout,
        patch.object(
            SynoApiClient,
            "async_get_system_info",
            AsyncMock(return_value=SYSTEM_INFO),
        ) as system_info,
        # A NAS without optional packages: no API group to choose from.
        patch.object(
            SynoApiClient, "async_get_available_apis", AsyncMock(return_value=set())
        ) as available_apis,
    ):
        yield {
            "login": login,
            "logout": logout,
            "system_info": system_info,
            "available_apis": available_apis,
        }
