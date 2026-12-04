"""Tests for the DSM API client."""

from __future__ import annotations

from typing import Any

import aiohttp
from homeassistant.core import HomeAssistant
import pytest

from custom_components.syno_extended.api import (
    SynoApiClient,
    SynoApiError,
    SynoCannotConnect,
    SynoInvalidAuth,
    SynoResponseError,
    SynoSystemInfo,
    SynoTwoFactorRequired,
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
LOGIN = {"success": True, "data": {"sid": "session-1", "did": "device"}}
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

    def __init__(self, payload: Any, status: int = 200) -> None:
        self.status = status
        self._payload = payload

    async def json(self, content_type: str | None = None) -> Any:
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload

    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


class FakeSession:
    """Answers POST requests from a queue and records them."""

    def __init__(self, *responses: Any) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, dict[str, Any], Any]] = []

    def post(self, url: Any, data: dict[str, Any], timeout: Any, ssl: Any) -> Any:
        self.calls.append((str(url), dict(data), ssl))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        if isinstance(response, FakeResponse):
            return response
        return FakeResponse(response)


def make_client(*responses: Any, verify_ssl: bool = True) -> SynoApiClient:
    return SynoApiClient(
        FakeSession(*responses), "nas.local", 5001, "user", "pw", verify_ssl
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
    )
    discover, login, getinfo = calls(client)
    assert discover[0] == "https://nas.local:5001/webapi/entry.cgi"
    assert discover[1] == {
        "api": "SYNO.API.Info",
        "version": 1,
        "method": "query",
        "query": "SYNO.API.Auth,SYNO.DSM.Info",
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
    }
    assert getinfo[1] == {
        "api": "SYNO.DSM.Info",
        "version": 2,
        "method": "getinfo",
        "_sid": "session-1",
    }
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
    assert login[1]["version"] == 3
    assert login[2] is False


async def test_ipv6_host() -> None:
    """IPv6 addresses are put in brackets."""
    client = SynoApiClient(FakeSession(API_INFO, LOGIN), "fd00::1", 5001, "u", "p")
    await client.async_login()
    assert calls(client)[0][0] == "https://[fd00::1]:5001/webapi/entry.cgi"


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (400, SynoInvalidAuth),
        (401, SynoInvalidAuth),
        (407, SynoInvalidAuth),
        (403, SynoTwoFactorRequired),
        (406, SynoTwoFactorRequired),
    ],
)
async def test_login_errors(code: int, expected: type[Exception]) -> None:
    """Login error codes become authentication errors."""
    client = make_client(API_INFO, error(code))
    with pytest.raises(expected) as err:
        await client.async_login()
    assert type(err.value) is expected
    assert "pw" not in str(err.value)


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
        {"success": True, "data": {}},
        {"success": True, "data": None},
        {
            "success": True,
            "data": {
                "SYNO.API.Auth": {"path": "entry.cgi"},
                "SYNO.DSM.Info": {"path": "entry.cgi", "maxVersion": 2},
            },
        },
    ],
)
async def test_discovery_errors(api_info: dict[str, Any]) -> None:
    """Missing APIs or API information are reported."""
    client = make_client(api_info)
    with pytest.raises(SynoResponseError):
        await client.async_login()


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
    client = make_client(API_INFO, LOGIN, error(119), LOGIN, error(119))
    with pytest.raises(SynoApiError, match="error code 119"):
        await client.async_get_system_info()


async def test_call_errors() -> None:
    """Missing permission is an authentication error, other codes API errors."""
    client = make_client(API_INFO, LOGIN, error(105))
    with pytest.raises(SynoInvalidAuth):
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
    }
    await client.async_logout()
    assert len(calls(client)) == 3


async def test_create_api_client(hass: HomeAssistant) -> None:
    """The client is created from config entry data."""
    client = async_create_api_client(hass, CONNECTION)
    assert str(client._base_url) == "https://192.168.1.10:5001"
    assert client._verify_ssl is True
