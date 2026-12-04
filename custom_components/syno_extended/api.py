"""Client for the Synology DSM Web API.

All HTTP calls of the integration go through this module. Every client method
names the Web API (``api``, ``method``) it calls in its docstring.

The connection follows Synology's "DSM Login Web API Guide" (locally:
``docs/synology/text/dsm-login-web-api.md``), chapter 2 "API Workflow":

1. ``SYNO.API.Info`` (always at ``/webapi/entry.cgi``) tells the path, the
   supported versions and the request format of every API used.
2. ``SYNO.API.Auth`` ``login`` opens a session. With ``format=sid`` the
   session ID is only returned in the response (no cookie) and sent as
   ``_sid`` with every request. With ``enable_syno_token=yes`` DSM also
   returns a CSRF token, sent as ``SynoToken`` with every request.
3. Requests to other APIs use path and version from step 1.
4. ``SYNO.API.Auth`` ``logout`` closes the session.

Accounts with 2-factor authentication log in once with a code (``otp_code``)
and ask for a device token (``enable_device_token``); later logins send the
returned device ID (``device_id``) instead of a code.

Deviation from the examples of the guide: parameters are sent as POST body
instead of in the URL (the guide allows GET and POST), so that password,
session ID and codes do not show up in URLs and logs.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import json
import logging
from typing import Any

import aiohttp
from homeassistant.const import (
    CONF_DEVICE_ID,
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

# "The location of SYNO.API.Info is fixed" (guide, "Making API Requests").
API_INFO_PATH = "entry.cgi"
API_INFO_VERSION = 1

# Versions this client was written for. SYNO.API.Auth: 6 is the version the
# guide recommends (available: 3 - 7). The version sent is the lower one of
# this and the maximum version the NAS reports.
API_VERSIONS = {API_AUTH: 6, API_DSM_INFO: 2}
# SynoToken and device token exist since version 6 of SYNO.API.Auth.
AUTH_VERSION_TOKENS = 6

# Name under which DSM lists Home Assistant as a trusted device (2FA).
DEVICE_NAME = "Home Assistant"

# "API Error Codes" of SYNO.API.Auth -> reason, also used as translation key.
AUTH_ERRORS = {
    400: "invalid_auth",  # No such account or incorrect password.
    401: "account_disabled",  # Disabled account.
    402: "permission_denied",  # Denied permission.
    403: "otp_required",  # 2-factor authentication code required.
    404: "invalid_otp",  # Failed to authenticate 2-factor authentication code.
    406: "two_factor_enforced",  # Enforce to authenticate with 2FA code.
    407: "ip_blocked",  # Blocked IP source.
    408: "password_expired",  # Expired password cannot change.
    409: "password_expired",  # Expired password.
    410: "password_expired",  # Password must be changed.
}
# "Common Error Codes" of all APIs.
ERROR_NO_PERMISSION = 105
# Session timeout, interrupted by duplicated login, invalid session, request
# source IP does not match the login IP: a new login is needed.
SESSION_ERRORS = {106, 107, 119, 150}
# "The network connection is unstable or the system is busy."
BUSY_ERRORS = {109, 110, 111, 117, 118}


class SynoApiError(Exception):
    """Base error for the DSM API client."""


class SynoCannotConnect(SynoApiError):
    """Raised when the NAS cannot be reached or reports to be busy."""


class SynoInvalidAuth(SynoApiError):
    """Raised when the login fails or the account lacks permissions.

    ``reason`` is one of the values of ``AUTH_ERRORS``.
    """

    def __init__(self, reason: str = "invalid_auth") -> None:
        super().__init__(f"Login failed: {reason}")
        self.reason = reason


class SynoOtpRequired(SynoInvalidAuth):
    """Raised when DSM asks for a 2-factor code (or a new one)."""


class SynoResponseError(SynoApiError):
    """Raised when a response cannot be read (invalid JSON, unexpected content)."""


class SynoErrorCode(SynoApiError):
    """A response with ``success: false``; carries the DSM error code."""

    def __init__(self, api: str, code: int) -> None:
        super().__init__(f"{api} failed with error code {code}")
        self.code = code


@dataclass(frozen=True, slots=True)
class SynoApiInfo:
    """Where an API lives (``SYNO.API.Info``, ``query``)."""

    path: str
    version: int
    # True if ``requestFormat`` is "JSON": parameter values are JSON encoded.
    json_parameters: bool = False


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
        device_id: str | None = None,
    ) -> None:
        """Initialize the client. No request is made here."""
        self._session = session
        self._base_url = URL.build(scheme="https", host=host, port=port)
        self._username = username
        self._password = password
        self._verify_ssl = verify_ssl
        self._device_id = device_id
        self._sid: str | None = None
        self._syno_token: str | None = None
        self._apis: dict[str, SynoApiInfo] = {}

    @property
    def device_id(self) -> str | None:
        """Device ID that replaces the 2-factor code, None without 2FA."""
        return self._device_id

    async def _async_request(self, path: str, params: Mapping[str, Any]) -> Any:
        """Send one request and return the ``data`` of a successful response.

        Guide, "Making API Requests" and "Parsing API Response".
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
            # Only the type: the text of the error can contain the host.
            raise SynoCannotConnect(f"{api}: {type(err).__name__}") from err
        except ValueError as err:
            raise SynoResponseError(f"{api}: response is not JSON") from err

        if not isinstance(payload, Mapping) or "success" not in payload:
            raise SynoResponseError(f"{api}: unexpected response")
        if payload["success"] is not True:
            error = payload.get("error")
            code = error.get("code") if isinstance(error, Mapping) else None
            code = code if isinstance(code, int) else 0
            if code in BUSY_ERRORS:
                raise SynoCannotConnect(f"{api}: the NAS is busy (error code {code})")
            raise SynoErrorCode(api, code)
        return payload.get("data")

    async def _async_discover(self) -> None:
        """Read path, version and request format of the used APIs (step 1).

        ``SYNO.API.Info``, method ``query``.
        """
        data = await self._async_request(
            API_INFO_PATH,
            {
                "api": API_INFO,
                "version": API_INFO_VERSION,
                "method": "query",
                "query": ",".join(API_VERSIONS),
            },
        )
        apis: dict[str, SynoApiInfo] = {}
        for api, version in API_VERSIONS.items():
            info = data.get(api) if isinstance(data, Mapping) else None
            if not isinstance(info, Mapping):
                raise SynoResponseError(f"{api} is not available on this NAS")
            path = _field(info, "path", str)
            max_version = _field(info, "maxVersion", int)
            if not path or not max_version:
                raise SynoResponseError(f"{api}: unexpected API information")
            version = min(version, max_version)
            if version < (_field(info, "minVersion", int) or 1):
                raise SynoResponseError(f"{api}: no supported version on this NAS")
            apis[api] = SynoApiInfo(
                path, version, _field(info, "requestFormat", str) == "JSON"
            )
        self._apis = apis

    async def async_get_available_apis(self, apis: Iterable[str]) -> set[str]:
        """Return which of the given APIs the NAS offers.

        ``SYNO.API.Info``, method ``query``. APIs of packages that are not
        installed are missing in the response. Needs no session.
        """
        apis = set(apis)
        data = await self._async_request(
            API_INFO_PATH,
            {
                "api": API_INFO,
                "version": API_INFO_VERSION,
                "method": "query",
                "query": ",".join(sorted(apis)),
            },
        )
        if not isinstance(data, Mapping):
            raise SynoResponseError(f"{API_INFO}: unexpected response")
        return {api for api in apis if isinstance(data.get(api), Mapping)}

    async def async_login(self, otp_code: str | None = None) -> None:
        """Open a session (step 2).

        ``SYNO.API.Auth``, method ``login``. With ``otp_code`` DSM is asked for
        a device token; the device ID is then available as ``device_id`` and
        must be stored, it replaces the code at later logins.
        """
        self._sid = self._syno_token = None
        if not self._apis:
            await self._async_discover()
        auth = self._apis[API_AUTH]
        params: dict[str, Any] = {
            "api": API_AUTH,
            "version": auth.version,
            "method": "login",
            "account": self._username,
            "passwd": self._password,
            # Session ID in the response instead of a cookie.
            "format": "sid",
        }
        with_tokens = auth.version >= AUTH_VERSION_TOKENS
        if with_tokens:
            params["enable_syno_token"] = "yes"
        if otp_code:
            params["otp_code"] = otp_code
            if with_tokens:
                params["enable_device_token"] = "yes"
                params["device_name"] = DEVICE_NAME
        elif self._device_id and with_tokens:
            params["device_name"] = DEVICE_NAME
            params["device_id"] = self._device_id
        try:
            data = await self._async_request(auth.path, params)
        except SynoErrorCode as err:
            reason = AUTH_ERRORS.get(err.code)
            if reason is None:
                raise
            if reason == "otp_required":
                raise SynoOtpRequired(reason) from err
            raise SynoInvalidAuth(reason) from err
        sid = _field(data, "sid", str) if isinstance(data, Mapping) else None
        if not sid:
            raise SynoResponseError(f"{API_AUTH}: no session ID in response")
        self._sid = sid
        # Optional: only returned if DSM protects against CSRF.
        self._syno_token = _field(data, "synotoken", str) or None
        if otp_code and with_tokens and (did := _field(data, "did", str)):
            self._device_id = did

    def _session_params(self) -> dict[str, Any]:
        """Return session ID and, if DSM issued one, the SynoToken."""
        params: dict[str, Any] = {"_sid": self._sid}
        if self._syno_token:
            params["SynoToken"] = self._syno_token
        return params

    async def async_logout(self) -> None:
        """Close the session, if there is one (step 4).

        ``SYNO.API.Auth``, method ``logout``.
        """
        if self._sid is None:
            return
        auth = self._apis[API_AUTH]
        params = {
            "api": API_AUTH,
            "version": auth.version,
            "method": "logout",
            **self._session_params(),
        }
        self._sid = self._syno_token = None
        await self._async_request(auth.path, params)

    async def _async_call(self, api: str, method: str, **params: Any) -> Any:
        """Call an API method in the session (step 3); log in (again) if needed."""
        for attempt in range(2):
            if self._sid is None:
                await self.async_login()
            info = self._apis[api]
            # "use the JSON encoder for all other parameter values"
            encoded = (
                {key: json.dumps(value) for key, value in params.items()}
                if info.json_parameters
                else params
            )
            try:
                return await self._async_request(
                    info.path,
                    {
                        "api": api,
                        "version": info.version,
                        "method": method,
                        **encoded,
                        **self._session_params(),
                    },
                )
            except SynoErrorCode as err:
                if err.code == ERROR_NO_PERMISSION:
                    raise SynoInvalidAuth("permission_denied") from err
                if err.code not in SESSION_ERRORS or attempt:
                    raise
                # Session expired or was closed by DSM: log in once more.
                _LOGGER.debug("Session is no longer valid, logging in again")
                self._sid = self._syno_token = None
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
        data.get(CONF_DEVICE_ID),
    )
