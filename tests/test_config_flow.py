"""Tests for the config and options flow."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import AsyncMock

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.syno_extended.api import (
    SynoApiError,
    SynoCannotConnect,
    SynoInvalidAuth,
    SynoTwoFactorRequired,
)
from custom_components.syno_extended.config_flow import _parse_host
from custom_components.syno_extended.const import DOMAIN

from .conftest import CONNECTION, SERIAL, SYSTEM_INFO


async def test_user_flow(hass: HomeAssistant, mock_api: dict[str, AsyncMock]) -> None:
    """A valid login creates an entry named after the model."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {**CONNECTION, CONF_HOST: " https://nas.local:5443/ ", CONF_USERNAME: " ha "},
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "DS920+"
    assert result["data"] == {
        **CONNECTION,
        CONF_HOST: "nas.local",
        CONF_PORT: 5443,
        CONF_USERNAME: "ha",
    }
    assert result["result"].unique_id == SERIAL
    # The session of the validation is closed again.
    assert mock_api["logout"].await_count >= 1


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [
        (SynoInvalidAuth, "invalid_auth"),
        (SynoTwoFactorRequired, "two_factor_required"),
        (SynoCannotConnect, "cannot_connect"),
        (RuntimeError, "unknown"),
    ],
)
async def test_user_flow_errors(
    hass: HomeAssistant,
    mock_api: dict[str, AsyncMock],
    side_effect: type[Exception],
    error: str,
) -> None:
    """Errors are shown in the form; the flow can be completed afterwards."""
    mock_api["system_info"].side_effect = side_effect
    # A failing logout does not change the result.
    mock_api["logout"].side_effect = SynoApiError
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=dict(CONNECTION)
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    mock_api["system_info"].side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], dict(CONNECTION)
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_invalid_host(
    hass: HomeAssistant, mock_api: dict[str, AsyncMock]
) -> None:
    """An invalid host is rejected without a request."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
        data={**CONNECTION, CONF_HOST: "not a host"},
    )
    assert result["errors"] == {CONF_HOST: "invalid_host"}
    mock_api["system_info"].assert_not_awaited()


async def test_user_flow_already_configured(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """The same NAS cannot be added twice."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=dict(CONNECTION)
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("nas.local", ("nas.local", None)),
        ("192.168.1.10:5001", ("192.168.1.10", 5001)),
        ("HTTPS://nas.local/webman/index.cgi", ("nas.local", None)),
        ("fd00:0::1", ("fd00::1", None)),
        ("[fd00::1]", ("fd00::1", None)),
        ("[fd00::1]:5001", ("fd00::1", 5001)),
        ("[fd00::1", None),
        ("[fd00::1]x", None),
        ("[nas.local]", None),
        ("nas.local:0", None),
        ("nas.local:port", None),
        ("", None),
        ("nas local", None),
    ],
)
def test_parse_host(value: str, expected: tuple[str, int | None] | None) -> None:
    """Hosts are cleaned up, invalid ones rejected."""
    assert _parse_host(value) == expected


async def test_reconfigure(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """Connection details can be changed for the same NAS."""
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"

    mock_api["system_info"].side_effect = SynoCannotConnect
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**CONNECTION, CONF_HOST: "nas.local"}
    )
    assert result["errors"] == {"base": "cannot_connect"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**CONNECTION, CONF_HOST: "nas local"}
    )
    assert result["errors"] == {CONF_HOST: "invalid_host"}

    mock_api["system_info"].side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**CONNECTION, CONF_HOST: "nas.local"}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_HOST] == "nas.local"


async def test_reconfigure_other_nas(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """Connection details of another NAS are rejected."""
    mock_api["system_info"].return_value = replace(SYSTEM_INFO, serial="OTHER")
    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**CONNECTION, CONF_HOST: "other.local"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"
    assert config_entry.data[CONF_HOST] == CONNECTION[CONF_HOST]


async def test_reauth(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """A new password is validated and stored."""
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    assert result["description_placeholders"] == {
        "host": "192.168.1.10",
        "username": "homeassistant",
        "name": "DS920+",
    }

    mock_api["system_info"].side_effect = SynoInvalidAuth
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    mock_api["system_info"].side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: " new password "}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    # Passwords are stored as entered.
    assert config_entry.data[CONF_PASSWORD] == " new password "


async def test_options_flow(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """A changed interval reloads the entry and is used by the coordinator."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 120}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {CONF_SCAN_INTERVAL: 120}
    coordinator = config_entry.runtime_data.system_coordinator
    assert coordinator.update_interval.total_seconds() == 120
