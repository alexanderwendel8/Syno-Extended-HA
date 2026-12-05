"""Actions of the Syno Extended integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
import voluptuous as vol

from .api import SynoApiError, SynoDownloadCreateError
from .const import DOMAIN

if TYPE_CHECKING:
    from . import SynoExtendedConfigEntry

SERVICE_ADD_DOWNLOAD = "add_download"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_URL = "url"
ATTR_DESTINATION = "destination"

_NOT_EMPTY = vol.All(cv.string, vol.Strip, vol.Length(min=1))
ADD_DOWNLOAD_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Required(ATTR_URL): _NOT_EMPTY,
        vol.Optional(ATTR_DESTINATION): _NOT_EMPTY,
    }
)


def _download_entry(
    hass: HomeAssistant, entry_id: str | None
) -> SynoExtendedConfigEntry:
    """Return the loaded config entry with Download Station the action means."""
    entries: list[SynoExtendedConfigEntry] = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
        and entry.runtime_data.download_coordinator is not None
        and entry_id in (None, entry.entry_id)
    ]
    if len(entries) == 1:
        return entries[0]
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=(
            "download_entry_ambiguous" if entries else "download_entry_not_found"
        ),
    )


async def _async_add_download(call: ServiceCall) -> None:
    """Add download tasks to Download Station.

    The address is passed on to the NAS only: it is neither stored nor logged.
    """
    entry = _download_entry(call.hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
    coordinator = entry.runtime_data.download_coordinator
    assert coordinator is not None
    try:
        await entry.runtime_data.client.async_create_download_task(
            call.data[ATTR_URL], call.data.get(ATTR_DESTINATION)
        )
    except SynoDownloadCreateError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="download_create_failed",
            translation_placeholders={"code": str(err.code)},
        ) from err
    except SynoApiError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="download_request_failed",
        ) from err
    await coordinator.async_refresh_after_change()


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions of the integration."""
    hass.services.async_register(
        DOMAIN, SERVICE_ADD_DOWNLOAD, _async_add_download, schema=ADD_DOWNLOAD_SCHEMA
    )
