"""Config flow for the Syno Extended integration."""

from __future__ import annotations

from collections.abc import Mapping
from ipaddress import ip_address
import logging
import re
from typing import Any

from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_USER,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import (
    CONF_DEVICE_ID,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util.network import is_host_valid, is_ipv6_address
import voluptuous as vol

from .api import (
    SynoApiError,
    SynoInvalidAuth,
    SynoOtpRequired,
    SynoSystemInfo,
    async_create_api_client,
)
from .const import DEFAULT_PORT, DEFAULT_SCAN_INTERVAL, DEFAULT_VERIFY_SSL, DOMAIN

_LOGGER = logging.getLogger(__name__)

PORT_SELECTOR = vol.All(
    NumberSelector(
        NumberSelectorConfig(min=1, max=65535, step=1, mode=NumberSelectorMode.BOX)
    ),
    vol.Coerce(int),
)
PASSWORD_SELECTOR = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off")
)
CONF_OTP_CODE = "otp_code"
OTP_SELECTOR = TextSelector(TextSelectorConfig(autocomplete="one-time-code"))
# Form of the step that asks for the 2-factor code.
STEP_OTP = "otp"


def _connection_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    """Return the schema for the connection settings (without password default)."""
    return vol.Schema(
        {
            vol.Required(
                CONF_HOST, default=defaults.get(CONF_HOST, vol.UNDEFINED)
            ): str,
            vol.Required(
                CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)
            ): PORT_SELECTOR,
            vol.Required(
                CONF_USERNAME, default=defaults.get(CONF_USERNAME, vol.UNDEFINED)
            ): str,
            # The password is never pre-filled in the UI.
            vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
            vol.Required(
                CONF_VERIFY_SSL,
                default=defaults.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
            ): bool,
        }
    )


def _strip_input(user_input: dict[str, Any]) -> None:
    """Remove surrounding whitespace from host and user name.

    The password is kept as entered: it may start or end with a space.
    """
    for key in (CONF_HOST, CONF_USERNAME):
        user_input[key] = user_input[key].strip()


_SCHEME = re.compile(r"^https?://", re.IGNORECASE)
_PORT = re.compile(r"^[0-9]{1,5}$")


def _parse_host(value: str) -> tuple[str, int | None] | None:
    """Split a host input into (host, port), or None if it is invalid.

    Accepts a hostname, an IPv4 or an IPv6 address. Tolerates what users often
    paste instead: an ``http(s)://`` scheme, a trailing slash or path, brackets
    around an IPv6 address and a port (``host:5001``, ``[fd00::1]:5001``).
    The returned host has no brackets; the API client adds them for the URL.
    """
    host = _SCHEME.sub("", value.strip())
    # Drop a path, query or fragment ("nas.local/", "1.2.3.4/manage").
    host = re.split(r"[/?#]", host, maxsplit=1)[0]
    port: str | None = None

    if host.startswith("["):
        # "[fd00::1]" or "[fd00::1]:5001"
        address, bracket, rest = host[1:].partition("]")
        if not bracket or (rest and not rest.startswith(":")):
            return None
        if not is_ipv6_address(address):
            return None  # Brackets are only used around IPv6 addresses.
        host, port = address, rest[1:] if rest else None
    elif host.count(":") == 1:
        # "host:5001"; more than one colon is a bare IPv6 address.
        host, port = host.split(":")

    if port is not None and not (_PORT.match(port) and 1 <= int(port) <= 65535):
        return None
    if not host or not is_host_valid(host):
        return None
    if ":" in host:
        # Store IPv6 addresses in their canonical, compressed form.
        host = str(ip_address(host))
    return host, int(port) if port is not None else None


def _normalize_host(user_input: dict[str, Any]) -> dict[str, str]:
    """Clean up the host in place; return form errors if it is invalid.

    A port given with the host takes precedence over the port field, because
    the user typed it explicitly while the port field is pre-filled with 5001.
    """
    parsed = _parse_host(user_input[CONF_HOST])
    if parsed is None:
        return {CONF_HOST: "invalid_host"}
    user_input[CONF_HOST], port = parsed
    if port is not None:
        user_input[CONF_PORT] = port
    return {}


async def _async_validate(
    hass: HomeAssistant, data: Mapping[str, Any], otp_code: str | None = None
) -> tuple[SynoSystemInfo | None, str | None, str | None]:
    """Log in with the connection data.

    Returns (system info, device ID, error). The device ID is set after a
    login with a 2-factor code and must be stored with the connection data.
    The error is a translation key; ``otp_required`` asks for the code.
    """
    client = async_create_api_client(hass, data)
    try:
        await client.async_login(otp_code)
        return await client.async_get_system_info(), client.device_id, None
    except SynoOtpRequired:
        return None, None, "otp_required"
    except SynoInvalidAuth as err:
        return None, None, err.reason
    except SynoApiError as err:
        # Unreachable host, or no DSM Web API at this address.
        _LOGGER.debug("Validation failed: %s", err)
        return None, None, "cannot_connect"
    except Exception:
        _LOGGER.exception("Unexpected exception while validating the connection")
        return None, None, "unknown"
    finally:
        # The session was only needed for the validation.
        try:
            await client.async_logout()
        except SynoApiError as err:
            _LOGGER.debug("Logout failed: %s", err)


class SynoExtendedConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Syno Extended.

    One config entry is created per NAS; the serial number is the unique ID.
    If DSM asks for a 2-factor code, the step ``otp`` follows the form with
    the connection details; the device ID DSM returns is stored in the entry.
    """

    VERSION = 1
    MINOR_VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return SynoExtendedOptionsFlow()

    def __init__(self) -> None:
        """Initialize the flow."""
        # Connection data waiting for the 2-factor code.
        self._pending: dict[str, Any] = {}

    async def _async_connect(
        self, data: dict[str, Any], otp_code: str | None = None
    ) -> ConfigFlowResult | str:
        """Validate the data and finish the flow, or return an error key.

        ``data`` is the complete connection data of the (new) entry.
        """
        info, device_id, error = await _async_validate(self.hass, data, otp_code)
        if info is None:
            return error or "unknown"
        if device_id:
            data = {**data, CONF_DEVICE_ID: device_id}
        await self.async_set_unique_id(info.serial)
        if self.source == SOURCE_USER:
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=info.model, data=data)
        entry = (
            self._get_reauth_entry()
            if self.source == SOURCE_REAUTH
            else self._get_reconfigure_entry()
        )
        self._abort_if_unique_id_mismatch(reason="wrong_device")
        return self.async_update_reload_and_abort(entry, data=data)

    async def _async_submit(
        self, data: dict[str, Any], errors: dict[str, str]
    ) -> ConfigFlowResult | None:
        """Try to connect; None means: show the form again with ``errors``."""
        result = await self._async_connect(data)
        if result == "otp_required":
            self._pending = data
            return await self.async_step_otp()
        if isinstance(result, str):
            errors["base"] = result
            return None
        return result

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the connection details."""
        errors: dict[str, str] = {}

        if user_input is not None:
            _strip_input(user_input)
            errors = _normalize_host(user_input)
            if not errors and (result := await self._async_submit(user_input, errors)):
                return result

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                _connection_schema({}),
                _without_password(user_input),
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow changing host, port, credentials and SSL option via the UI.

        The NAS itself cannot be changed; add a new entry for another NAS.
        """
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            _strip_input(user_input)
            errors = _normalize_host(user_input)
            # A stored device ID stays valid for the same account.
            data = {**user_input}
            if (
                CONF_DEVICE_ID in entry.data
                and user_input[CONF_USERNAME] == entry.data[CONF_USERNAME]
            ):
                data[CONF_DEVICE_ID] = entry.data[CONF_DEVICE_ID]
            if not errors and (result := await self._async_submit(data, errors)):
                return result

        return self.async_show_form(
            step_id="reconfigure",
            # Show the user's last input again so a typo can be corrected.
            data_schema=self.add_suggested_values_to_schema(
                _connection_schema(entry.data), _without_password(user_input)
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication when the stored credentials stop working."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the current password."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}

        if user_input is not None and (
            result := await self._async_submit({**entry.data, **user_input}, errors)
        ):
            return result

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR}),
            description_placeholders={
                CONF_HOST: entry.data[CONF_HOST],
                CONF_USERNAME: entry.data[CONF_USERNAME],
            },
            errors=errors,
        )

    async def async_step_otp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the 2-factor code of the account."""
        errors: dict[str, str] = {}

        if user_input is not None:
            # A device ID DSM no longer accepts is replaced by a new one.
            data = {k: v for k, v in self._pending.items() if k != CONF_DEVICE_ID}
            result = await self._async_connect(
                data, user_input[CONF_OTP_CODE].replace(" ", "")
            )
            if not isinstance(result, str):
                return result
            # DSM asks again if the code was not accepted.
            errors["base"] = "invalid_otp" if result == "otp_required" else result

        return self.async_show_form(
            step_id=STEP_OTP,
            data_schema=vol.Schema({vol.Required(CONF_OTP_CODE): OTP_SELECTOR}),
            description_placeholders={
                CONF_USERNAME: self._pending[CONF_USERNAME],
            },
            errors=errors,
        )


def _without_password(user_input: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return the input to show again in a form, without the password."""
    if user_input is None:
        return None
    return {key: value for key, value in user_input.items() if key != CONF_PASSWORD}


class SynoExtendedOptionsFlow(OptionsFlowWithReload):
    """Options: polling interval.

    Home Assistant reloads the entry once when the options changed, so a new
    interval takes effect right away.
    """

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): vol.All(
                        NumberSelector(
                            NumberSelectorConfig(
                                min=30,
                                max=3600,
                                step=1,
                                mode=NumberSelectorMode.BOX,
                                unit_of_measurement="s",
                            )
                        ),
                        vol.Coerce(int),
                    ),
                }
            ),
        )
