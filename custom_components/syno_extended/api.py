"""Client for the Synology DSM Web API.

All HTTP calls of the integration go through this module. Every client method
names the Web API (``api``, ``method``) it calls in its docstring.

The Web API is used as described in Synology's "DSM Login Web API Guide":
``SYNO.API.Info`` tells where an API lives and which versions it supports,
``SYNO.API.Auth`` opens a session, whose ID is sent with every further request.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import logging
from typing import Any

import aiohttp
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from yarl import URL

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=15)

API_INFO = "SYNO.API.Info"
API_AUTH = "SYNO.API.Auth"
API_DSM_INFO = "SYNO.DSM.Info"

# Path of SYNO.API.Info (DSM Login Web API Guide, "Retrieve API Information");
# fixed, all other paths are read from its response.
API_INFO_PATH = "entry.cgi"

# Highest API versions this client was written for. The version sent is the
# lower one of this and the maximum version the NAS reports.
API_VERSIONS = {API_AUTH: 6, API_DSM_INFO: 2}

# Error codes of SYNO.API.Auth (login).
_AUTH_ERRORS = {
    400: "Wrong username or password",
    401: "Account is disabled",
    402: "Permission denied",
    407: "IP address is blocked",
    408: "Password has expired",
    409: "Password has expired",
    410: "Password must be changed",
}
_TWO_FACTOR_ERRORS = {403, 404, 406}
# Common error codes that mean the session is no longer valid.
_SESSION_ERRORS = {106, 107, 119}
_ERROR_NO_PERMISSION = 105


class SynoApiError(Exception):
    """Base error for the DSM API client."""


class SynoCannotConnect(SynoApiError):
    """Raised when the NAS cannot be reached."""


class SynoInvalidAuth(SynoApiError):
    """Raised when the login fails or the account lacks permissions."""


class SynoTwoFactorRequired(SynoInvalidAuth):
    """Raised when the account needs a 2-factor code, which is not supported."""


class SynoResponseError(SynoApiError):
    """Raised when a response cannot be read (invalid JSON, unexpected content)."""


class _SynoErrorCode(SynoApiError):
    """A response with ``success: false``; carries the DSM error code."""

    def __init__(self, api: str, code: int) -> None:
        super().__init__(f"{api} failed with error code {code}")
        self.code = code


def _field(data: Mapping[str, Any], key: str, expected: type | tuple[type, ...]) -> Any:
    """Return an optional field, None if missing or of an unexpected type."""
    value = data.get(key)
    if isinstance(value, bool) and expected is not bool:
        return None
    return value if isinstance(value, expected) else None


@dataclass(frozen=True, slots=True)
class SynoSystemInfo:
    """General information about the NAS (``SYNO.DSM.Info``, ``getinfo``)."""

    serial: str
    model: str
    version_string: str | None = None
    temperature: int | None = None
    ram_mb: int | None = None

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> SynoSystemInfo:
        """Create from the ``data`` object of the response."""
        serial = _field(data, "serial", str)
        model = _field(data, "model", str)
        if not serial or not model:
            # The message names the field, never a value.
            raise SynoResponseError("field 'serial' or 'model' is missing")
        return cls(
            serial=serial,
            model=model,
            version_string=_field(data, "version_string", str),
            temperature=_field(data, "temperature", int),
            ram_mb=_field(data, "ram", int),
        )


class SynoApiClient:
    """Client for the DSM Web API of one NAS."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        port: int,
        username: str,
        password: str,
        verify_ssl: bool = True,
    ) -> None:
        """Initialize the client. No request is made here."""
        self._session = session
        self._base_url = URL.build(scheme="https", host=host, port=port)
        self._username = username
        self._password = password
        self._verify_ssl = verify_ssl
        self._sid: str | None = None
        # API name -> (path, version), filled by SYNO.API.Info.
        self._apis: dict[str, tuple[str, int]] = {}

    async def _async_post(self, path: str, params: Mapping[str, Any]) -> Any:
        """Send one request and return the ``data`` of a successful response.

        Parameters are sent in the request body, so that password and session
        ID are not part of the URL.
        """
        api = params["api"]
        try:
            async with self._session.post(
                self._base_url / "webapi" / path,
                data=params,
                timeout=REQUEST_TIMEOUT,
                # None = default verification, False = no verification.
                ssl=None if self._verify_ssl else False,
            ) as response:
                if response.status != 200:
                    raise SynoApiError(f"{api}: HTTP status {response.status}")
                payload = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise SynoCannotConnect(f"{api}: {type(err).__name__}") from err
        except ValueError as err:
            raise SynoResponseError(f"{api}: response is not JSON") from err

        if not isinstance(payload, Mapping) or "success" not in payload:
            raise SynoResponseError(f"{api}: unexpected response")
        if payload["success"] is not True:
            error = payload.get("error")
            code = error.get("code") if isinstance(error, Mapping) else None
            raise _SynoErrorCode(api, code if isinstance(code, int) else 0)
        return payload.get("data")

    async def _async_discover(self) -> None:
        """Read path and version of the used APIs.

        ``SYNO.API.Info``, method ``query``.
        """
        data = await self._async_post(
            API_INFO_PATH,
            {
                "api": API_INFO,
                "version": 1,
                "method": "query",
                "query": ",".join(API_VERSIONS),
            },
        )
        apis: dict[str, tuple[str, int]] = {}
        for api, version in API_VERSIONS.items():
            info = data.get(api) if isinstance(data, Mapping) else None
            if not isinstance(info, Mapping):
                raise SynoResponseError(f"{api} is not available on this NAS")
            path = _field(info, "path", str)
            max_version = _field(info, "maxVersion", int)
            if not path or not max_version:
                raise SynoResponseError(f"{api}: unexpected API information")
            apis[api] = (path, min(version, max_version))
        self._apis = apis

    async def async_login(self) -> None:
        """Open a session.

        ``SYNO.API.Auth``, method ``login``.
        """
        self._sid = None
        if not self._apis:
            await self._async_discover()
        path, version = self._apis[API_AUTH]
        try:
            data = await self._async_post(
                path,
                {
                    "api": API_AUTH,
                    "version": version,
                    "method": "login",
                    "account": self._username,
                    "passwd": self._password,
                    "format": "sid",
                },
            )
        except _SynoErrorCode as err:
            if err.code in _TWO_FACTOR_ERRORS:
                raise SynoTwoFactorRequired(
                    "2-factor authentication is not supported"
                ) from err
            if err.code in _AUTH_ERRORS:
                raise SynoInvalidAuth(_AUTH_ERRORS[err.code]) from err
            raise
        sid = _field(data, "sid", str) if isinstance(data, Mapping) else None
        if not sid:
            raise SynoResponseError(f"{API_AUTH}: no session ID in response")
        self._sid = sid

    async def async_logout(self) -> None:
        """Close the session, if there is one.

        ``SYNO.API.Auth``, method ``logout``.
        """
        if self._sid is None:
            return
        sid, self._sid = self._sid, None
        path, version = self._apis[API_AUTH]
        await self._async_post(
            path,
            {"api": API_AUTH, "version": version, "method": "logout", "_sid": sid},
        )

    async def _async_call(self, api: str, method: str, **params: Any) -> Any:
        """Call an API method in the session; log in (again) if needed."""
        for attempt in range(2):
            if self._sid is None:
                await self.async_login()
            path, version = self._apis[api]
            try:
                return await self._async_post(
                    path,
                    {
                        "api": api,
                        "version": version,
                        "method": method,
                        "_sid": self._sid,
                        **params,
                    },
                )
            except _SynoErrorCode as err:
                if err.code == _ERROR_NO_PERMISSION:
                    raise SynoInvalidAuth(
                        f"{api}: the account lacks the permission"
                    ) from err
                if err.code not in _SESSION_ERRORS or attempt:
                    raise
                # Session expired or was closed by DSM: log in once more.
                _LOGGER.debug("Session is no longer valid, logging in again")
                self._sid = None
        raise AssertionError("unreachable")  # pragma: no cover

    async def async_get_system_info(self) -> SynoSystemInfo:
        """Return model, serial number, DSM version and temperature.

        ``SYNO.DSM.Info``, method ``getinfo``. This API is not part of
        Synology's public API guides (see ``docs/synology/README.md``).
        """
        data = await self._async_call(API_DSM_INFO, "getinfo")
        if not isinstance(data, Mapping):
            raise SynoResponseError(f"{API_DSM_INFO}: unexpected response")
        return SynoSystemInfo.from_api(data)


def async_create_api_client(
    hass: HomeAssistant, data: Mapping[str, Any]
) -> SynoApiClient:
    """Create a client from config entry data."""
    return SynoApiClient(
        async_get_clientsession(hass),
        data[CONF_HOST],
        data[CONF_PORT],
        data[CONF_USERNAME],
        data[CONF_PASSWORD],
        data[CONF_VERIFY_SSL],
    )
