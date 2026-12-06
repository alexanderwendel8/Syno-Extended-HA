"""Tests for the config and options flow."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import (
    CONF_DEVICE_ID,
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
    SynoApiClient,
    SynoApiError,
    SynoCannotConnect,
    SynoInvalidAuth,
    SynoOtpRequired,
)
from custom_components.syno_extended.config_flow import _parse_host
from custom_components.syno_extended.const import (
    CONF_API_GROUPS,
    DOMAIN,
    GROUP_DOWNLOAD_STATION,
    GROUP_VIRTUAL_MACHINE_MANAGER,
)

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
        CONF_API_GROUPS: [],
    }
    assert result["result"].unique_id == SERIAL
    # The session of the validation is closed again.
    assert mock_api["logout"].await_count >= 1


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [
        (SynoInvalidAuth, "invalid_auth"),
        (SynoInvalidAuth("ip_blocked"), "ip_blocked"),
        (SynoInvalidAuth("two_factor_enforced"), "two_factor_enforced"),
        (SynoCannotConnect, "cannot_connect"),
        (RuntimeError, "unknown"),
    ],
)
async def test_user_flow_errors(
    hass: HomeAssistant,
    mock_api: dict[str, AsyncMock],
    side_effect: type[Exception] | Exception,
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


def _otp_login(codes: dict[str | None, Exception | None]) -> AsyncMock:
    """Return a login mock: maps the 2-factor code to the result."""

    async def login(otp_code: str | None = None) -> None:
        if (error := codes[otp_code]) is not None:
            raise error

    return AsyncMock(side_effect=login)


async def test_user_flow_with_otp(
    hass: HomeAssistant, mock_api: dict[str, AsyncMock]
) -> None:
    """An account with 2-factor authentication is asked for the code once."""
    mock_api["login"].side_effect = _otp_login(
        {
            None: SynoOtpRequired("otp_required"),
            "000000": SynoInvalidAuth("invalid_otp"),
            "111111": SynoOtpRequired("otp_required"),
            "123456": None,
        }
    ).side_effect
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=dict(CONNECTION)
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "otp"
    assert result["description_placeholders"] == {"username": "homeassistant"}

    for code in ("000000", "111111"):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"otp_code": code}
        )
        assert result["step_id"] == "otp"
        assert result["errors"] == {"base": "invalid_otp"}

    with patch.object(SynoApiClient, "device_id", "device-1"):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"otp_code": "123 456"}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        **CONNECTION,
        CONF_DEVICE_ID: "device-1",
        CONF_API_GROUPS: [],
    }


async def test_reauth_with_new_device_id(
    hass: HomeAssistant, mock_api: dict[str, AsyncMock]
) -> None:
    """A device ID DSM no longer accepts is replaced after a new code."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="DS920+",
        unique_id=SERIAL,
        data={**CONNECTION, CONF_DEVICE_ID: "device-old"},
    )
    entry.add_to_hass(hass)
    mock_api["login"].side_effect = _otp_login(
        {None: SynoOtpRequired("otp_required"), "123456": None}
    ).side_effect

    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new"}
    )
    assert result["step_id"] == "otp"
    with patch.object(SynoApiClient, "device_id", "device-new"):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"otp_code": "123456"}
        )
        await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert entry.data == {
        **CONNECTION,
        CONF_PASSWORD: "new",
        CONF_DEVICE_ID: "device-new",
    }


@pytest.mark.parametrize(
    ("username", "device_id"), [("homeassistant", "device-1"), ("other", None)]
)
async def test_reconfigure_keeps_device_id_of_the_account(
    hass: HomeAssistant,
    mock_api: dict[str, AsyncMock],
    username: str,
    device_id: str | None,
) -> None:
    """The device ID is kept for the same account and dropped for another."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="DS920+",
        unique_id=SERIAL,
        data={**CONNECTION, CONF_DEVICE_ID: "device-1"},
    )
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    with patch.object(SynoApiClient, "device_id", None):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**CONNECTION, CONF_USERNAME: username}
        )
        await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.data.get(CONF_DEVICE_ID) == device_id
    assert entry.data[CONF_USERNAME] == username


DOWNLOAD_STATION_API = "SYNO.DownloadStation.Info"
VMM_API = "SYNO.Virtualization.API.Guest"


async def test_user_flow_api_groups(
    hass: HomeAssistant, mock_api: dict[str, AsyncMock]
) -> None:
    """After the connection the groups the NAS offers can be turned on or off."""
    mock_api["available_apis"].return_value = {DOWNLOAD_STATION_API, VMM_API}
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=dict(CONNECTION)
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "api_groups"
    (key,) = result["data_schema"].schema
    selector = result["data_schema"].schema[key]
    assert selector.config["options"] == [
        GROUP_DOWNLOAD_STATION,
        GROUP_VIRTUAL_MACHINE_MANAGER,
    ]
    # Everything available is preselected.
    assert key.default() == [GROUP_DOWNLOAD_STATION, GROUP_VIRTUAL_MACHINE_MANAGER]
    assert set(mock_api["available_apis"].await_args.args[0]) == {
        DOWNLOAD_STATION_API,
        VMM_API,
        "SYNO.Docker.Container",
        "SYNO.Core.System.Utilization",
        "SYNO.Storage.CGI.Storage",
        "SYNO.Core.Upgrade.Server",
    }

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_GROUPS: [GROUP_VIRTUAL_MACHINE_MANAGER]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        **CONNECTION,
        CONF_API_GROUPS: [GROUP_VIRTUAL_MACHINE_MANAGER],
    }
    await hass.async_block_till_done()
    assert result["result"].runtime_data.api_groups == {GROUP_VIRTUAL_MACHINE_MANAGER}


async def test_user_flow_only_available_groups(
    hass: HomeAssistant, mock_api: dict[str, AsyncMock]
) -> None:
    """Groups of packages that are not installed are not offered."""
    mock_api["available_apis"].return_value = {DOWNLOAD_STATION_API}
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=dict(CONNECTION)
    )
    (key,) = result["data_schema"].schema
    assert result["data_schema"].schema[key].config["options"] == [
        GROUP_DOWNLOAD_STATION
    ]

    # All groups can be turned off.
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_GROUPS: []}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_API_GROUPS] == []


async def test_user_flow_without_groups_skips_the_dialog(
    hass: HomeAssistant, mock_api: dict[str, AsyncMock]
) -> None:
    """A NAS that offers no group gets no dialog."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=dict(CONNECTION)
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {**CONNECTION, CONF_API_GROUPS: []}


async def test_reconfigure_api_groups(
    hass: HomeAssistant, mock_api: dict[str, AsyncMock]
) -> None:
    """Reconfiguring shows the dialog with the previous choice."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="DS920+",
        unique_id=SERIAL,
        # The second group is unknown to this version or no longer offered.
        data={**CONNECTION, CONF_API_GROUPS: [GROUP_DOWNLOAD_STATION, "removed"]},
    )
    entry.add_to_hass(hass)
    mock_api["available_apis"].return_value = {DOWNLOAD_STATION_API, VMM_API}

    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], dict(CONNECTION)
    )
    assert result["step_id"] == "api_groups"
    (key,) = result["data_schema"].schema
    assert key.default() == [GROUP_DOWNLOAD_STATION]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_API_GROUPS: [GROUP_VIRTUAL_MACHINE_MANAGER, GROUP_DOWNLOAD_STATION]},
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    # Stored in the order of the groups, not of the input.
    assert entry.data[CONF_API_GROUPS] == [
        GROUP_DOWNLOAD_STATION,
        GROUP_VIRTUAL_MACHINE_MANAGER,
    ]


async def test_reauth_keeps_api_groups(
    hass: HomeAssistant, mock_api: dict[str, AsyncMock]
) -> None:
    """Re-authentication shows no dialog and keeps the groups."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="DS920+",
        unique_id=SERIAL,
        data={**CONNECTION, CONF_API_GROUPS: [GROUP_DOWNLOAD_STATION]},
    )
    entry.add_to_hass(hass)
    mock_api["available_apis"].return_value = {DOWNLOAD_STATION_API, VMM_API}
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new"}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_API_GROUPS] == [GROUP_DOWNLOAD_STATION]
