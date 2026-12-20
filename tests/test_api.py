"""Tests for the DSM API client."""

from __future__ import annotations

from typing import Any

import aiohttp
from homeassistant.core import HomeAssistant
import pytest

from custom_components.syno_extended.api import (
    DOCKER_ACTION_TIMEOUT,
    DOCKER_PROJECT_STATES,
    REQUEST_TIMEOUT,
    SynoApiClient,
    SynoApiError,
    SynoCannotConnect,
    SynoContainer,
    SynoContainerError,
    SynoContainerResource,
    SynoDisk,
    SynoDownloadCreateError,
    SynoDownloadInfo,
    SynoDownloadStatistic,
    SynoDownloadTask,
    SynoDownloadTaskError,
    SynoDsmUpdate,
    SynoInvalidAuth,
    SynoNetworkInterface,
    SynoOtpRequired,
    SynoPermissionDenied,
    SynoProject,
    SynoResponseError,
    SynoStorage,
    SynoSystemInfo,
    SynoUtilization,
    SynoVmGuest,
    SynoVmHost,
    SynoVmmError,
    SynoVmStorage,
    SynoVolume,
    async_create_api_client,
)

from .conftest import CONNECTION, SERIAL

API_INFO = {
    "success": True,
    "data": {
        "SYNO.API.Auth": {"path": "entry.cgi", "minVersion": 1, "maxVersion": 7},
        "SYNO.DSM.Info": {"path": "entry.cgi", "minVersion": 1, "maxVersion": 2},
    },
}
LOGIN = {
    "success": True,
    "data": {
        "did": "device-1",
        "is_portal_port": False,
        "sid": "session-1",
        "synotoken": "token-1",
    },
}
DSM_INFO = {
    "success": True,
    "data": {
        "model": "DS920+",
        "ram": 8192,
        "serial": SERIAL,
        "temperature": 41,
        "temperature_warn": False,
        "uptime": 1234,
        "version_string": "DSM 7.2.2-72806 Update 4",
    },
}


def error(code: int) -> dict[str, Any]:
    return {"success": False, "error": {"code": code}}


class FakeResponse:
    """Response of the fake session."""

    def __init__(
        self, payload: Any, status: int = 200, error: Exception | None = None
    ) -> None:
        self.status = status
        self._payload = payload
        self._error = error

    async def json(self, content_type: str | None = None) -> Any:
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload

    async def __aenter__(self) -> FakeResponse:
        # Like aiohttp: a failed connection shows when the request is awaited.
        if self._error:
            raise self._error
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


class FakeSession:
    """Answers POST and GET requests from a queue and records them."""

    def __init__(self, *responses: Any) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, dict[str, Any], Any]] = []
        self.queries: list[dict[str, str] | None] = []
        self.methods: list[str] = []
        self.timeouts: list[Any] = []

    def post(
        self,
        url: Any,
        data: dict[str, Any],
        timeout: Any,
        ssl: Any,
        params: dict[str, str] | None = None,
    ) -> Any:
        # Body and URL parameters together; the URL parameters also separately.
        self.calls.append((str(url), {**data, **(params or {})}, ssl))
        self.queries.append(params)
        self.methods.append("POST")
        self.timeouts.append(timeout)
        return self._respond()

    def get(self, url: Any, params: dict[str, Any], timeout: Any, ssl: Any) -> Any:
        # Everything is in the URL; the session parameters also separately.
        self.calls.append((str(url), dict(params), ssl))
        session = {key: params[key] for key in ("_sid", "SynoToken") if key in params}
        self.queries.append(session or None)
        self.methods.append("GET")
        self.timeouts.append(timeout)
        return self._respond()

    def _respond(self) -> Any:
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            return FakeResponse(None, error=response)
        if isinstance(response, FakeResponse):
            return response
        return FakeResponse(response)


def make_client(
    *responses: Any, verify_ssl: bool = True, device_id: str | None = None
) -> SynoApiClient:
    return SynoApiClient(
        FakeSession(*responses), "nas.local", 5001, "user", "pw", verify_ssl, device_id
    )


def calls(client: SynoApiClient) -> list[tuple[str, dict[str, Any], Any]]:
    return client._session.calls  # type: ignore[attr-defined]


async def test_system_info_logs_in_first() -> None:
    """The first call discovers the APIs, logs in and sends the session ID."""
    client = make_client(API_INFO, LOGIN, DSM_INFO, DSM_INFO)

    info = await client.async_get_system_info()

    assert info == SynoSystemInfo(
        serial=SERIAL,
        model="DS920+",
        version_string="DSM 7.2.2-72806 Update 4",
        temperature=41,
        ram_mb=8192,
        uptime=1234,
        temperature_warn=False,
    )
    discover, login, getinfo = calls(client)
    assert discover[0] == "https://nas.local:5001/webapi/entry.cgi"
    assert discover[1] == {
        "api": "SYNO.API.Info",
        "version": 1,
        "method": "query",
        "query": (
            "SYNO.API.Auth,SYNO.DSM.Info,SYNO.Virtualization.API.Guest,"
            "SYNO.Virtualization.API.Guest.Action,SYNO.Virtualization.API.Host,"
            "SYNO.Virtualization.API.Storage,SYNO.DownloadStation.Info,"
            "SYNO.DownloadStation.Schedule,SYNO.DownloadStation.Statistic,"
            "SYNO.DownloadStation.Task,SYNO.Docker.Container,"
            "SYNO.Docker.Container.Resource,SYNO.Docker.Project,"
            "SYNO.Core.System.Utilization,SYNO.Storage.CGI.Storage,"
            "SYNO.Core.Upgrade.Server"
        ),
    }
    assert login[0] == "https://nas.local:5001/webapi/entry.cgi"
    assert login[1] == {
        "api": "SYNO.API.Auth",
        # The lower one of the client's version (6) and the NAS's maximum (7).
        "version": 6,
        "method": "login",
        "account": "user",
        "passwd": "pw",
        "format": "sid",
        "enable_syno_token": "yes",
    }
    assert getinfo[1] == {
        "api": "SYNO.DSM.Info",
        "version": 2,
        "method": "getinfo",
        "_sid": "session-1",
        "SynoToken": "token-1",
    }
    # Session ID and SynoToken go in the URL, everything else in the body;
    # the login itself has no session yet.
    queries = client._session.queries  # type: ignore[attr-defined]
    assert queries == [None, None, {"_sid": "session-1", "SynoToken": "token-1"}]
    # No 2-factor login: no device ID.
    assert client.device_id is None
    # Default certificate verification.
    assert getinfo[2] is None

    # The session is reused.
    await client.async_get_system_info()
    assert len(calls(client)) == 4


async def test_older_api_version_and_no_ssl_verification() -> None:
    """A NAS with a lower maximum version gets that version."""
    api_info = {
        "success": True,
        "data": {
            "SYNO.API.Auth": {"path": "auth.cgi", "maxVersion": 3},
            "SYNO.DSM.Info": {"path": "entry.cgi", "maxVersion": 2},
        },
    }
    client = make_client(api_info, LOGIN, verify_ssl=False)
    await client.async_login()
    _, login = calls(client)
    assert login[0] == "https://nas.local:5001/webapi/auth.cgi"
    # Version 3 knows neither SynoToken nor device token.
    assert login[1] == {
        "api": "SYNO.API.Auth",
        "version": 3,
        "method": "login",
        "account": "user",
        "passwd": "pw",
        "format": "sid",
    }
    assert login[2] is False

    client = make_client(api_info, LOGIN, device_id="device-0")
    await client.async_login("123456")
    assert calls(client)[1][1]["otp_code"] == "123456"
    assert "enable_device_token" not in calls(client)[1][1]
    assert client.device_id == "device-0"


async def test_login_with_otp_and_device_token() -> None:
    """A 2-factor login asks for a device token, later logins send the device ID."""
    client = make_client(API_INFO, LOGIN, LOGIN)
    await client.async_login("123456")
    assert calls(client)[1][1] == {
        "api": "SYNO.API.Auth",
        "version": 6,
        "method": "login",
        "account": "user",
        "passwd": "pw",
        "format": "sid",
        "enable_syno_token": "yes",
        "otp_code": "123456",
        "enable_device_token": "yes",
        "device_name": "Home Assistant",
    }
    assert client.device_id == "device-1"

    await client.async_login()
    assert calls(client)[2][1] == {
        "api": "SYNO.API.Auth",
        "version": 6,
        "method": "login",
        "account": "user",
        "passwd": "pw",
        "format": "sid",
        "enable_syno_token": "yes",
        "device_name": "Home Assistant",
        "device_id": "device-1",
    }


async def test_no_syno_token_and_json_parameters() -> None:
    """Without SynoToken only the session ID is sent; JSON APIs encode values."""
    api_info = {
        "success": True,
        "data": {
            "SYNO.API.Auth": {"path": "entry.cgi", "minVersion": 1, "maxVersion": 7},
            "SYNO.DSM.Info": {
                "path": "entry.cgi",
                "requestFormat": "JSON",
                "minVersion": 1,
                "maxVersion": 2,
            },
        },
    }
    login = {"success": True, "data": {"sid": "session-1"}}
    client = make_client(api_info, login, error(106), login, {"success": True})
    await client._async_call("SYNO.DSM.Info", "getinfo", names=["a"], limit=5)
    # Encoded once, also when the request is repeated after a new login.
    for call in (calls(client)[2], calls(client)[4]):
        assert call[1] == {
            "api": "SYNO.DSM.Info",
            "version": 2,
            "method": "getinfo",
            "names": '["a"]',
            "limit": "5",
            "_sid": "session-1",
        }


async def test_ipv6_host() -> None:
    """IPv6 addresses are put in brackets."""
    client = SynoApiClient(FakeSession(API_INFO, LOGIN), "fd00::1", 5001, "u", "p")
    await client.async_login()
    assert calls(client)[0][0] == "https://[fd00::1]:5001/webapi/entry.cgi"


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (400, "invalid_auth"),
        (401, "account_disabled"),
        (402, "permission_denied"),
        (404, "invalid_otp"),
        (406, "two_factor_enforced"),
        (407, "ip_blocked"),
        (408, "password_expired"),
        (409, "password_expired"),
        (410, "password_expired"),
    ],
)
async def test_login_errors(code: int, expected: str) -> None:
    """The error codes of SYNO.API.Auth become authentication errors."""
    client = make_client(API_INFO, error(code))
    with pytest.raises(SynoInvalidAuth) as err:
        await client.async_login()
    assert type(err.value) is SynoInvalidAuth
    assert err.value.reason == expected
    assert "pw" not in str(err.value)


async def test_login_otp_required() -> None:
    """Error 403 asks for a 2-factor code."""
    client = make_client(API_INFO, error(403))
    with pytest.raises(SynoOtpRequired):
        await client.async_login()


async def test_login_other_error_and_missing_sid() -> None:
    """Other error codes and a response without session ID are API errors."""
    client = make_client(API_INFO, error(100))
    with pytest.raises(SynoApiError, match="error code 100"):
        await client.async_login()

    client = make_client(API_INFO, {"success": True, "data": {}})
    with pytest.raises(SynoResponseError):
        await client.async_login()


@pytest.mark.parametrize(
    "api_info",
    [
        # SYNO.API.Auth is missing.
        {"success": True, "data": {}},
        {"success": True, "data": None},
        {"success": True, "data": {"SYNO.API.Auth": "entry.cgi"}},
        {"success": True, "data": {"SYNO.API.Auth": {"path": "entry.cgi"}}},
        # The NAS only offers versions newer than the client knows.
        {
            "success": True,
            "data": {
                "SYNO.API.Auth": {"path": "entry.cgi", "minVersion": 8, "maxVersion": 9}
            },
        },
    ],
)
async def test_discovery_errors(api_info: dict[str, Any]) -> None:
    """Missing or unreadable information about SYNO.API.Auth is reported."""
    client = make_client(api_info)
    with pytest.raises(SynoResponseError):
        await client.async_login()


async def test_missing_api_is_reported_when_called() -> None:
    """An API of a package that is not installed only fails when it is used."""
    client = make_client(API_INFO, LOGIN, DSM_INFO)
    await client.async_get_system_info()
    with pytest.raises(SynoResponseError, match="not available"):
        await client.async_get_vmm_guests()


VMM_API_INFO = {
    "success": True,
    "data": {
        **API_INFO["data"],
        **{
            f"SYNO.Virtualization.API.{name}": {"path": "entry.cgi", "maxVersion": 1}
            for name in ("Guest", "Guest.Action", "Host", "Storage")
        },
    },
}
# Examples of the Virtual Machine Manager API Guide.
GUEST = {
    "autorun": 0,
    "description": "",
    "guest_id": "49dee62c-8ea2-465b-9dff-815025f91bba",
    "guest_name": "syno",
    "status": "shutdown",
    "storage_id": "afb50893-8453-414c-b294-60e4cd2ffc93",
    "storage_name": "Synology - VM Storage 1",
    "vcpu_num": 1,
    "vdisks": [{"controller": 1, "unmap": False, "vdisk_id": "x", "vdisk_size": 10240}],
    # The second network card cannot be read and is skipped.
    "vnics": [
        {"mac": "02:11:32:21:f2:1b", "model": 1, "network_name": "Default VM Network"},
        "nonsense",
    ],
    "vram_size": 1024,
}
HOST = {
    "free_cpu_core": 32,
    "free_ram_size": 6656,
    "host_id": "08fdc48c-4b79-4647-bbb6-7b2f4c6f7aca",
    "host_name": "Synology",
    "status": "running",
    "total_cpu_core": 32,
    "total_ram_size": 8192,
}
STORAGE = {
    "host_id": "08fdc48c-4b79-4647-bbb6-7b2f4c6f7aca",
    "host_name": "Synology",
    "size": 302227,
    "status": "online",
    "storage_id": "afb50893-8453-414c-b294-60e4cd2ffc93",
    "storage_name": "Synology - VM Storage 1",
    "used": 32276,
    "volume_path": "/volume1",
}


def ok(**data: Any) -> dict[str, Any]:
    return {"success": True, "data": data}


async def test_vmm_lists() -> None:
    """Guests, hosts and storages are read as in the examples of the guide."""
    client = make_client(
        VMM_API_INFO,
        LOGIN,
        # Entries that cannot be read are skipped.
        ok(guests=[GUEST, {"guest_id": "no-name"}, "nonsense"]),
        ok(hosts=[HOST, {**HOST, "host_id": "offline", "free_ram_size": None}]),
        ok(storages=[STORAGE]),
    )
    assert await client.async_get_vmm_guests() == [
        SynoVmGuest(
            id="49dee62c-8ea2-465b-9dff-815025f91bba",
            name="syno",
            status="shutdown",
            autorun=0,
            vcpu_num=1,
            vram_mb=1024,
            storage_name="Synology - VM Storage 1",
            description="",
            vdisk_sizes_mb=(10240,),
            mac_addresses=("02:11:32:21:f2:1b",),
            network_names=("Default VM Network",),
        )
    ]
    hosts = await client.async_get_vmm_hosts()
    assert hosts[0] == SynoVmHost(
        id="08fdc48c-4b79-4647-bbb6-7b2f4c6f7aca",
        name="Synology",
        status="running",
        free_cpu_threads=32,
        total_cpu_threads=32,
        free_ram_mb=6656,
        total_ram_mb=8192,
    )
    assert hosts[1].free_ram_mb is None
    assert await client.async_get_vmm_storages() == [
        SynoVmStorage(
            id="afb50893-8453-414c-b294-60e4cd2ffc93",
            name="Synology - VM Storage 1",
            status="online",
            size_mb=302227,
            used_mb=32276,
            host_name="Synology",
            volume_path="/volume1",
        )
    ]
    assert [(call[1]["api"], call[1]["method"]) for call in calls(client)[2:]] == [
        ("SYNO.Virtualization.API.Guest", "list"),
        ("SYNO.Virtualization.API.Host", "list"),
        ("SYNO.Virtualization.API.Storage", "list"),
    ]


@pytest.mark.parametrize("data", [None, {}, {"guests": {}}])
async def test_vmm_list_invalid(data: Any) -> None:
    """A response without the list is an error."""
    client = make_client(VMM_API_INFO, LOGIN, {"success": True, "data": data})
    with pytest.raises(SynoResponseError):
        await client.async_get_vmm_guests()


async def test_vmm_guest_action() -> None:
    """Actions are sent with the guest ID; error codes get a reason."""
    client = make_client(VMM_API_INFO, LOGIN, {"success": True}, error(903), error(1))
    await client.async_vmm_guest_action("guest-1", "poweron")
    assert calls(client)[-1][1] == {
        "api": "SYNO.Virtualization.API.Guest.Action",
        "version": 1,
        "method": "poweron",
        "guest_id": "guest-1",
        "_sid": "session-1",
        "SynoToken": "token-1",
    }
    with pytest.raises(SynoVmmError) as err:
        await client.async_vmm_guest_action("guest-1", "poweron")
    assert (err.value.code, err.value.reason) == (903, "insufficient_memory")
    with pytest.raises(SynoVmmError) as err:
        await client.async_vmm_guest_action("guest-1", "shutdown")
    assert (err.value.code, err.value.reason) == (1, "unknown")
    with pytest.raises(ValueError):
        await client.async_vmm_guest_action("guest-1", "delete")

    # Already in the requested state: not an error.
    client = make_client(
        VMM_API_INFO, LOGIN, error(904), error(907), error(907), error(907)
    )
    await client.async_vmm_guest_action("guest-1", "poweron")
    await client.async_vmm_guest_action("guest-1", "shutdown")
    await client.async_vmm_guest_action("guest-1", "poweroff")
    # The code of the other direction stays an error.
    with pytest.raises(SynoVmmError) as err:
        await client.async_vmm_guest_action("guest-1", "poweron")
    assert (err.value.code, err.value.reason) == (907, "already_off")


async def test_vmm_set_autorun() -> None:
    """The autostart setting is changed with the method set."""
    client = make_client(VMM_API_INFO, LOGIN, {"success": True}, error(402))
    await client.async_vmm_set_autorun("guest-1", 2)
    assert calls(client)[-1][1] == {
        "api": "SYNO.Virtualization.API.Guest",
        "version": 1,
        "method": "set",
        "guest_id": "guest-1",
        "autorun": 2,
        "_sid": "session-1",
        "SynoToken": "token-1",
    }
    with pytest.raises(SynoVmmError) as err:
        await client.async_vmm_set_autorun("guest-1", 0)
    assert err.value.code == 402
    with pytest.raises(ValueError):
        await client.async_vmm_set_autorun("guest-1", 3)


# Paths as in the examples of the Download Station Web API guide.
DS_API_INFO = {
    "success": True,
    "data": {
        **API_INFO["data"],
        **{
            f"SYNO.DownloadStation.{name}": {
                "path": f"DownloadStation/{name.lower()}.cgi",
                "minVersion": 1,
                "maxVersion": 1,
            }
            for name in ("Info", "Schedule", "Statistic", "Task")
        },
    },
}
SESSION = {"_sid": "session-1", "SynoToken": "token-1"}


async def test_download_station_session() -> None:
    """Download Station gets a session of its own, named as the guide says."""
    ds_login = {"success": True, "data": {"sid": "session-ds"}}
    client = make_client(
        DS_API_INFO,
        LOGIN,
        DSM_INFO,
        ds_login,
        ok(),
        DSM_INFO,
        # The Download Station session expired: only that one is renewed.
        error(106),
        {"success": True, "data": {"sid": "session-ds-2"}},
        ok(),
        # Logout of both sessions; the first fails, the second is still tried.
        error(100),
        {"success": True},
    )
    await client.async_get_system_info()
    await client.async_get_download_info()
    await client.async_get_system_info()
    await client.async_get_download_info()

    requests = calls(client)
    # General login without session name, then the one for Download Station.
    assert "session" not in requests[1][1]
    assert requests[3][1]["method"] == "login"
    assert requests[3][1]["session"] == "DownloadStation"
    queries = client._session.queries  # type: ignore[attr-defined]
    general = {"_sid": "session-1", "SynoToken": "token-1"}
    assert queries == [
        None,
        None,
        general,
        None,
        {"_sid": "session-ds"},
        general,
        {"_sid": "session-ds"},
        None,
        {"_sid": "session-ds-2"},
    ]
    # Download Station has CGIs of its own: GET as in its guide. Everything
    # else, the login for its session included, stays a POST.
    methods = client._session.methods  # type: ignore[attr-defined]
    assert methods == [
        "POST",
        "POST",
        "POST",
        "POST",
        "GET",
        "POST",
        "GET",
        "POST",
        "GET",
    ]

    with pytest.raises(SynoApiError, match="error code 100"):
        await client.async_logout()
    logouts = requests[-2:]
    assert [call[1]["method"] for call in logouts] == ["logout", "logout"]
    assert "session" not in logouts[0][1]
    assert logouts[1][1]["session"] == "DownloadStation"
    assert queries[-2:] == [general, {"_sid": "session-ds-2"}]
    # Nothing left to close.
    await client.async_logout()
    assert len(requests) == 11


async def test_download_station_permission() -> None:
    """A denied login or request for the package is no failed authentication."""
    for response in (error(402), {"success": True, "data": {"sid": "x"}}):
        client = make_client(DS_API_INFO, response, error(105))
        with pytest.raises(SynoPermissionDenied) as denied:
            await client.async_get_download_info()
        assert "error code" in denied.value.detail
    # The general login keeps reporting it as a failed login.
    client = make_client(DS_API_INFO, error(402))
    with pytest.raises(SynoInvalidAuth) as err:
        await client.async_get_system_info()
    assert not isinstance(err.value, SynoPermissionDenied)


async def test_download_station_reads() -> None:
    """Version, speeds, tasks and schedule come from the documented methods."""
    client = make_client(
        DS_API_INFO,
        LOGIN,
        ok(is_manager=True, version=2269, version_string="3.2-2269"),
        ok(
            speed_download=1096013,
            speed_upload=321,
            emule_speed_download=81731,
            emule_speed_upload=464,
        ),
        ok(
            total=3,
            offset=0,
            tasks=[
                {"id": "dbid_001", "type": "bt", "title": "x", "status": "downloading"},
                {"id": "dbid_002", "type": "http", "title": "y", "status": "finished"},
                # Cannot be read and is skipped.
                {"id": "dbid_003"},
                "nonsense",
            ],
        ),
        ok(enabled=True, emule_enabled=False),
        ok(emule_enabled=False),
    )

    assert await client.async_get_download_info() == SynoDownloadInfo(
        version_string="3.2-2269", is_manager=True
    )
    assert await client.async_get_download_statistic() == SynoDownloadStatistic(
        speed_download=1096013, speed_upload=321
    )
    assert await client.async_get_download_tasks() == [
        SynoDownloadTask(id="dbid_001", status="downloading"),
        SynoDownloadTask(id="dbid_002", status="finished"),
    ]
    assert await client.async_get_download_schedule() is True
    # The response does not say.
    assert await client.async_get_download_schedule() is None

    assert [(call[0].rsplit("/webapi/")[1], call[1]) for call in calls(client)[2:]] == [
        (
            "DownloadStation/info.cgi",
            {
                "api": "SYNO.DownloadStation.Info",
                "version": 1,
                "method": "getinfo",
                **SESSION,
            },
        ),
        (
            "DownloadStation/statistic.cgi",
            {
                "api": "SYNO.DownloadStation.Statistic",
                "version": 1,
                "method": "getinfo",
                **SESSION,
            },
        ),
        (
            "DownloadStation/task.cgi",
            {
                "api": "SYNO.DownloadStation.Task",
                "version": 1,
                "method": "list",
                **SESSION,
            },
        ),
        *[
            (
                "DownloadStation/schedule.cgi",
                {
                    "api": "SYNO.DownloadStation.Schedule",
                    "version": 1,
                    "method": "getconfig",
                    **SESSION,
                },
            )
        ]
        * 2,
    ]


@pytest.mark.parametrize("data", [None, [], {"tasks": None}, {}])
async def test_download_tasks_invalid(data: Any) -> None:
    """A response without the list of tasks is an error."""
    client = make_client(DS_API_INFO, LOGIN, {"success": True, "data": data})
    with pytest.raises(SynoResponseError):
        await client.async_get_download_tasks()


async def test_download_info_defaults() -> None:
    """Missing fields are unknown; without ``is_manager`` no manager."""
    client = make_client(DS_API_INFO, LOGIN, ok(), ok())
    assert await client.async_get_download_info() == SynoDownloadInfo()
    assert await client.async_get_download_statistic() == SynoDownloadStatistic()


async def test_download_schedule_set() -> None:
    """The schedule is changed with ``setconfig``."""
    client = make_client(DS_API_INFO, LOGIN, {"success": True}, {"success": True})
    await client.async_set_download_schedule(True)
    await client.async_set_download_schedule(False)
    assert [call[1] for call in calls(client)[2:]] == [
        {
            "api": "SYNO.DownloadStation.Schedule",
            "version": 1,
            "method": "setconfig",
            "enabled": enabled,
            **SESSION,
        }
        for enabled in ("true", "false")
    ]


async def test_download_task_action() -> None:
    """Pause and resume send the IDs; only real errors are raised."""
    client = make_client(
        DS_API_INFO,
        LOGIN,
        # 405: the task cannot be paused in its state, no error.
        {
            "success": True,
            "data": [{"error": 405, "id": "dbid_001"}, {"error": 0, "id": "dbid_002"}],
        },
        {
            "success": True,
            "data": [
                {"error": 404, "id": "dbid_001"},
                {"error": 404, "id": "dbid_002"},
                {"error": 0, "id": "dbid_003"},
                "nonsense",
            ],
        },
        {"success": True, "data": None},
    )
    await client.async_download_task_action("pause", ["dbid_001", "dbid_002"])
    assert calls(client)[-1][1] == {
        "api": "SYNO.DownloadStation.Task",
        "version": 1,
        "method": "pause",
        "id": "dbid_001,dbid_002",
        **SESSION,
    }

    with pytest.raises(SynoDownloadTaskError) as err:
        await client.async_download_task_action("resume", ["dbid_001"])
    assert (err.value.codes, err.value.count) == ((404,), 2)
    assert "dbid" not in str(err.value)

    with pytest.raises(SynoResponseError):
        await client.async_download_task_action("resume", ["dbid_001"])

    # Nothing to do: no request.
    count = len(calls(client))
    await client.async_download_task_action("pause", [])
    assert len(calls(client)) == count
    with pytest.raises(ValueError):
        await client.async_download_task_action("delete", ["dbid_001"])


async def test_session_expired_logs_in_again() -> None:
    """An expired session is renewed once."""
    relogin = {"success": True, "data": {"sid": "session-2"}}
    client = make_client(API_INFO, LOGIN, error(106), relogin, DSM_INFO)
    await client.async_get_system_info()
    assert [call[1]["method"] for call in calls(client)] == [
        "query",
        "login",
        "getinfo",
        "login",
        "getinfo",
    ]
    assert calls(client)[-1][1]["_sid"] == "session-2"

    # Only once: a second session error is raised.
    client = make_client(API_INFO, LOGIN, error(119), LOGIN, error(150))
    with pytest.raises(SynoApiError, match="error code 150"):
        await client.async_get_system_info()


async def test_call_errors() -> None:
    """Missing permission is an authentication error, other codes API errors."""
    client = make_client(API_INFO, LOGIN, error(105))
    with pytest.raises(SynoInvalidAuth) as err:
        await client.async_get_system_info()
    assert err.value.reason == "permission_denied"

    # "The network connection is unstable or the system is busy."
    client = make_client(API_INFO, LOGIN, error(117))
    with pytest.raises(SynoCannotConnect, match="busy"):
        await client.async_get_system_info()

    client = make_client(API_INFO, LOGIN, {"success": False})
    with pytest.raises(SynoApiError, match="error code 0"):
        await client.async_get_system_info()


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (aiohttp.ClientConnectionError("192.168.1.10 refused"), SynoCannotConnect),
        (TimeoutError(), SynoCannotConnect),
        (FakeResponse(None, status=502), SynoApiError),
        (FakeResponse(ValueError("no json")), SynoResponseError),
        (["not", "an", "object"], SynoResponseError),
        ({"data": {}}, SynoResponseError),
    ],
)
async def test_transport_errors(response: Any, expected: type[Exception]) -> None:
    """Network errors and unreadable responses are told apart."""
    client = make_client(response)
    with pytest.raises(expected) as err:
        await client.async_login()
    assert type(err.value) is expected
    # Exception texts of aiohttp can contain the host; only the type is kept.
    assert "192.168.1.10" not in str(err.value)


@pytest.mark.parametrize(
    "data",
    [None, {"model": "DS920+"}, {"serial": SERIAL}, {"serial": 1, "model": "x"}],
)
async def test_system_info_invalid(data: Any) -> None:
    """Serial number and model are required."""
    client = make_client(API_INFO, LOGIN, {"success": True, "data": data})
    with pytest.raises(SynoResponseError) as err:
        await client.async_get_system_info()
    assert SERIAL not in str(err.value)


async def test_system_info_optional_fields() -> None:
    """Missing or unexpected optional fields are read as unknown."""
    data = {"serial": SERIAL, "model": "DS920+", "temperature": True, "ram": "8"}
    client = make_client(API_INFO, LOGIN, {"success": True, "data": data})
    assert await client.async_get_system_info() == SynoSystemInfo(SERIAL, "DS920+")


async def test_available_apis() -> None:
    """Only APIs in the response of SYNO.API.Info are available."""
    response = {
        "success": True,
        "data": {"SYNO.DownloadStation.Info": {"path": "DownloadStation/info.cgi"}},
    }
    client = make_client(response, {"success": True, "data": None})
    wanted = ["SYNO.Virtualization.API.Guest", "SYNO.DownloadStation.Info"]
    assert await client.async_get_available_apis(wanted) == {
        "SYNO.DownloadStation.Info"
    }
    assert calls(client)[0][1] == {
        "api": "SYNO.API.Info",
        "version": 1,
        "method": "query",
        "query": "SYNO.DownloadStation.Info,SYNO.Virtualization.API.Guest",
    }
    with pytest.raises(SynoResponseError):
        await client.async_get_available_apis(wanted)


async def test_logout() -> None:
    """Logout closes the session; without session nothing is sent."""
    client = make_client(API_INFO, LOGIN, {"success": True})
    await client.async_logout()
    assert calls(client) == []

    await client.async_login()
    await client.async_logout()
    assert calls(client)[-1][1] == {
        "api": "SYNO.API.Auth",
        "version": 6,
        "method": "logout",
        "_sid": "session-1",
        "SynoToken": "token-1",
    }
    await client.async_logout()
    assert len(calls(client)) == 3


async def test_create_api_client(hass: HomeAssistant) -> None:
    """The client is created from config entry data."""
    client = async_create_api_client(hass, CONNECTION)
    assert str(client._base_url) == "https://192.168.1.10:5001"
    assert client._verify_ssl is True
    assert client.device_id is None
    client = async_create_api_client(hass, {**CONNECTION, "device_id": "device-1"})
    assert client.device_id == "device-1"


async def test_download_create() -> None:
    """A task is created from an address, optionally with a destination."""
    info = {
        "success": True,
        "data": {
            **DS_API_INFO["data"],
            "SYNO.DownloadStation.Task": {
                "path": "DownloadStation/task.cgi",
                "minVersion": 1,
                "maxVersion": 3,
            },
        },
    }
    address = "https://example.com/file.iso"
    client = make_client(info, LOGIN, ok(), ok(), error(403), error(105))

    await client.async_create_download_task(address)
    await client.async_create_download_task(address, "downloads/iso")

    first, second = calls(client)[-2:]
    assert first[0].endswith("/webapi/DownloadStation/task.cgi")
    assert first[1]["api"] == "SYNO.DownloadStation.Task"
    assert first[1]["version"] == 3
    assert first[1]["method"] == "create"
    assert first[1]["uri"] == address
    assert "destination" not in first[1]
    assert second[1]["destination"] == "downloads/iso"

    # The error names the code of the guide, never the address.
    with pytest.raises(SynoDownloadCreateError) as err:
        await client.async_create_download_task(address)
    assert err.value.code == 403
    assert err.value.reason == "destination_missing"
    assert "example.com" not in str(err.value)
    assert SynoDownloadCreateError(499).reason == "unknown"
    with pytest.raises(SynoPermissionDenied):
        await client.async_create_download_task(address)


async def test_download_create_needs_version_3() -> None:
    """An older Download Station has no address parameter: nothing is sent."""
    client = make_client(DS_API_INFO)
    with pytest.raises(SynoResponseError, match="needs version 3"):
        await client.async_create_download_task("https://example.com/file.iso")
    assert len(calls(client)) == 1


DOCKER_API_INFO = {
    "success": True,
    "data": {
        **API_INFO["data"],
        **{
            name: {"path": "entry.cgi", "requestFormat": "JSON", "maxVersion": 1}
            for name in ("SYNO.Docker.Container", "SYNO.Docker.Container.Resource")
        },
    },
}
CONTAINER = {
    "name": "pihole",
    "id": "0123456789ab",
    "image": "pihole/pihole:latest",
    "status": "running",
    "is_package": False,
    "State": {"Status": "running", "Running": True},
    "Labels": {"secret": "label"},
}


async def test_container_lists() -> None:
    """Containers and their load are read; only harmless fields are kept."""
    client = make_client(
        DOCKER_API_INFO,
        LOGIN,
        ok(
            containers=[
                CONTAINER,
                # The fine state of Docker wins over the coarse one of DSM.
                {"name": "db", "status": "stopped", "State": {"Status": "exited"}},
                # A state Docker does not know: the one of DSM.
                {"name": "web", "status": "stopped", "State": {"Status": "odd"}},
                {"name": "old", "status": "stopped"},
                # Entries that cannot be read are skipped.
                {"name": "", "status": "running"},
                {"name": "no-status"},
                "nonsense",
            ]
        ),
        ok(
            resources=[
                {"name": "pihole", "cpu": 1.5, "memory": 52428800, "memoryPercent": 2},
                {"name": "bare"},
                {"cpu": 1},
                7,
            ]
        ),
    )
    assert await client.async_get_containers() == [
        SynoContainer(
            name="pihole",
            status="running",
            image="pihole/pihole:latest",
            is_package=False,
            id="0123456789ab",
        ),
        SynoContainer(name="db", status="exited"),
        SynoContainer(name="web", status="stopped"),
        SynoContainer(name="old", status="stopped"),
    ]
    # The API takes JSON encoded values.
    assert calls(client)[-1][1] == {
        "api": "SYNO.Docker.Container",
        "version": 1,
        "method": "list",
        "limit": "-1",
        "offset": "0",
        "type": '"all"',
        "_sid": "session-1",
        "SynoToken": "token-1",
    }
    assert await client.async_get_container_resources() == [
        SynoContainerResource(
            name="pihole", cpu=1.5, memory_bytes=52428800, memory_percent=2
        ),
        SynoContainerResource(name="bare"),
    ]
    assert calls(client)[-1][1]["api"] == "SYNO.Docker.Container.Resource"
    assert calls(client)[-1][1]["method"] == "get"


@pytest.mark.parametrize("data", [None, {}, {"containers": {}}, [CONTAINER]])
async def test_container_list_invalid(data: Any) -> None:
    """A response without a list of containers is an error."""
    client = make_client(DOCKER_API_INFO, LOGIN, {"success": True, "data": data})
    with pytest.raises(SynoResponseError):
        await client.async_get_containers()


async def test_container_action() -> None:
    """Actions name the container and wait longer than other requests."""
    client = make_client(DOCKER_API_INFO, LOGIN, {"success": True}, error(1301))
    await client.async_container_action("pihole", "restart")
    assert calls(client)[-1][1] == {
        "api": "SYNO.Docker.Container",
        "version": 1,
        "method": "restart",
        "name": '"pihole"',
        "_sid": "session-1",
        "SynoToken": "token-1",
    }
    timeouts = client._session.timeouts  # type: ignore[attr-defined]
    assert timeouts == [REQUEST_TIMEOUT, REQUEST_TIMEOUT, DOCKER_ACTION_TIMEOUT]
    with pytest.raises(SynoContainerError) as err:
        await client.async_container_action("pihole", "start")
    assert err.value.code == 1301
    assert "pihole" not in str(err.value)
    with pytest.raises(ValueError):
        await client.async_container_action("pihole", "delete")


PROJECT_API_INFO = {
    "success": True,
    "data": {
        **DOCKER_API_INFO["data"],
        "SYNO.Docker.Project": {
            "path": "entry.cgi",
            "requestFormat": "JSON",
            "maxVersion": 1,
        },
    },
}
PROJECT = {
    "id": "0f6c5d2e-1111-2222-3333-444444444444",
    "name": "dns",
    "status": "RUNNING",
    "state": "",
    "containerIds": ["aaaa1111", 5, "bbbb2222"],
    "path": "/volume1/docker/dns",
    "content": "services: secret",
}


async def test_projects() -> None:
    """Projects come as an object by ID; the Compose file is not kept."""
    client = make_client(
        PROJECT_API_INFO,
        LOGIN,
        ok(
            **{
                PROJECT["id"]: PROJECT,
                "stopped": {"id": "stopped", "name": "web", "status": "STOPPED"},
                # Entries that cannot be read are skipped.
                "no-status": {"id": "no-status", "name": "x"},
                "total": 3,
            }
        ),
        {"success": True, "data": []},
    )
    assert await client.async_get_projects() == [
        SynoProject(
            id=PROJECT["id"],
            name="dns",
            status="running",
            container_ids=("aaaa1111", "bbbb2222"),
        ),
        SynoProject(id="stopped", name="web", status="stopped"),
    ]
    assert calls(client)[-1][1] == {
        "api": "SYNO.Docker.Project",
        "version": 1,
        "method": "list",
        "_sid": "session-1",
        "SynoToken": "token-1",
    }
    with pytest.raises(SynoResponseError):
        await client.async_get_projects()


async def test_projects_without_api() -> None:
    """The older package Docker has no projects: nothing is requested."""
    client = make_client(DOCKER_API_INFO)
    assert await client.async_get_projects() is None
    assert len(calls(client)) == 1


async def test_project_action() -> None:
    """Actions name the project by ID and wait longer than other requests."""
    client = make_client(PROJECT_API_INFO, LOGIN, {"success": True}, error(2102))
    await client.async_project_action("project-1", "start")
    assert calls(client)[-1][1] == {
        "api": "SYNO.Docker.Project",
        "version": 1,
        "method": "start",
        "id": '"project-1"',
        "_sid": "session-1",
        "SynoToken": "token-1",
    }
    timeouts = client._session.timeouts  # type: ignore[attr-defined]
    assert timeouts[-1] == DOCKER_ACTION_TIMEOUT
    with pytest.raises(SynoContainerError) as err:
        await client.async_project_action("project-1", "stop")
    assert err.value.code == 2102
    with pytest.raises(ValueError):
        await client.async_project_action("project-1", "build")


DSM_API_INFO = {
    "success": True,
    "data": {
        **API_INFO["data"],
        **{
            name: {"path": "entry.cgi", "maxVersion": 3}
            for name in (
                "SYNO.Core.System.Utilization",
                "SYNO.Storage.CGI.Storage",
                "SYNO.Core.Upgrade.Server",
            )
        },
    },
}


async def test_utilization() -> None:
    """CPU, memory and the sum of all network interfaces are read."""
    client = make_client(
        DSM_API_INFO,
        LOGIN,
        ok(
            cpu={
                "user_load": 7,
                "system_load": 3,
                "other_load": 2,
                "1min_load": 55,
                "5min_load": 40,
                "15min_load": 125,
            },
            memory={
                "real_usage": 41,
                "swap_usage": 3,
                "avail_real": 2048,
                "cached": 1024,
                "total_real": 10000000,
            },
            network=[
                {"device": "eth0", "rx": 1, "tx": 2},
                "nonsense",
                {"device": "total", "rx": 3000, "tx": 400},
            ],
        ),
        ok(cpu={"user_load": "7"}, network={}),
        {"success": True, "data": []},
    )
    assert await client.async_get_utilization() == SynoUtilization(
        cpu_load=12,
        memory_usage=41,
        network_rx=3000,
        network_tx=400,
        load_1min=0.55,
        load_5min=0.4,
        load_15min=1.25,
        swap_usage=3,
        memory_available_bytes=2048 * 1024,
        memory_cached_bytes=1024 * 1024,
        interfaces={"eth0": SynoNetworkInterface("eth0", rx=1, tx=2)},
    )
    assert calls(client)[-1][1] == {
        "api": "SYNO.Core.System.Utilization",
        "version": 1,
        "method": "get",
        "_sid": "session-1",
        "SynoToken": "token-1",
    }
    # Fields the NAS does not report are unknown.
    assert await client.async_get_utilization() == SynoUtilization()
    with pytest.raises(SynoResponseError):
        await client.async_get_utilization()


async def test_storage() -> None:
    """Volumes and drives are read; sizes come as text."""
    client = make_client(
        DSM_API_INFO,
        LOGIN,
        ok(
            volumes=[
                {
                    "id": "volume_1",
                    "status": "normal",
                    "size": {"total": "4000", "used": "1000"},
                    "fs_type": "btrfs",
                    "device_type": "basic",
                    "raidType": "single",
                    "is_encrypted": False,
                    "is_writable": True,
                },
                {"id": "pool", "size": {"total": "many", "used": True}},
                {"status": "normal"},
                "nonsense",
            ],
            disks=[
                {
                    "id": "sda",
                    "name": "Drive 1",
                    "status": "normal",
                    "smart_status": "normal",
                    "temp": 35,
                    "serial": "secret",
                    "model": "WD100EFAX",
                    "diskType": "SATA",
                    "size_total": "10000831348736",
                    "exceed_bad_sector_thr": False,
                    "below_remain_life_thr": True,
                    "unc": 2,
                    "firm": "SC60",
                    "isSsd": False,
                    "compatibility": "support",
                },
                {"id": "sdb"},
                {"name": "Drive 3"},
            ],
        ),
        # Only one of the lists.
        ok(disks=[]),
        ok(other=1),
        {"success": True, "data": []},
    )
    storage = await client.async_get_storage()
    assert storage == SynoStorage(
        volumes={
            "volume_1": SynoVolume(
                id="volume_1",
                status="normal",
                size_bytes=4000,
                used_bytes=1000,
                fs_type="btrfs",
                device_type="basic",
                raid_type="single",
                is_encrypted=False,
                is_writable=True,
            ),
            "pool": SynoVolume(id="pool"),
        },
        disks={
            "sda": SynoDisk(
                id="sda",
                name="Drive 1",
                status="normal",
                smart_status="normal",
                temperature=35,
                model="WD100EFAX",
                disk_type="SATA",
                size_bytes=10000831348736,
                bad_sectors_exceeded=False,
                remaining_life_low=True,
                bad_sector_count=2,
                firmware="SC60",
                is_ssd=False,
                compatibility="support",
            ),
            "sdb": SynoDisk(id="sdb", name="sdb"),
        },
        field_types={
            "volumes": {
                "device_type": "str",
                "fs_type": "str",
                "id": "str",
                "is_encrypted": "bool",
                "is_writable": "bool",
                "raidType": "str",
                "size": "dict",
                "status": "str",
            },
            "disks": {
                "below_remain_life_thr": "bool",
                "compatibility": "str",
                "diskType": "str",
                "exceed_bad_sector_thr": "bool",
                "firm": "str",
                "id": "str",
                "isSsd": "bool",
                "model": "str",
                "name": "str",
                "serial": "str",
                "size_total": "str",
                "smart_status": "str",
                "status": "str",
                "temp": "int",
                "unc": "int",
            },
        },
    )
    # Names of fields and types, never a value.
    assert "secret" not in str(storage.field_types)
    assert storage.volumes["volume_1"].name == "1"
    assert storage.volumes["pool"].name == "pool"
    assert SynoVolume(id="volume_").name == "volume_"
    assert calls(client)[-1][1]["api"] == "SYNO.Storage.CGI.Storage"
    assert calls(client)[-1][1]["method"] == "load_info"
    assert await client.async_get_storage() == SynoStorage(
        volumes={}, disks={}, field_types={"volumes": {}, "disks": {}}
    )
    for _ in range(2):
        with pytest.raises(SynoResponseError):
            await client.async_get_storage()


def test_bad_sectors_of_ssd() -> None:
    """An SSD reports -1 bad sectors: taken as no value."""
    assert SynoDisk.from_api({"id": "sda", "unc": -1}).bad_sector_count is None
    assert SynoDisk.from_api({"id": "sda", "unc": 0}).bad_sector_count == 0
    assert SynoDisk.from_api({"id": "sda"}).bad_sector_count is None


def test_project_build_failed() -> None:
    """The state of a project whose build failed is known."""
    project = SynoProject.from_api({"id": "1", "name": "web", "status": "BUILD_FAILED"})
    assert project.status == "build_failed"
    assert project.status in DOCKER_PROJECT_STATES


async def test_dsm_update() -> None:
    """The result of the search for a DSM update is read in both layouts."""
    client = make_client(
        DSM_API_INFO,
        LOGIN,
        ok(update={"available": True, "version": "DSM 7.3-81180", "reboot": "now"}),
        ok(available=False),
        ok(update={"version": "DSM 7.3-81180"}),
        {"success": True, "data": None},
    )
    assert await client.async_get_dsm_update() == SynoDsmUpdate(
        available=True, version="DSM 7.3-81180", reboot="now"
    )
    assert calls(client)[-1][1]["api"] == "SYNO.Core.Upgrade.Server"
    assert calls(client)[-1][1]["method"] == "check"
    assert await client.async_get_dsm_update() == SynoDsmUpdate(available=False)
    for _ in range(2):
        with pytest.raises(SynoResponseError):
            await client.async_get_dsm_update()
