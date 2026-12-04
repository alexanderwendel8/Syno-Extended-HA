"""Data update coordinators for Syno Extended.

The DSM Web API has no push mechanism, so data is polled.
"""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SynoApiClient, SynoApiError, SynoInvalidAuth, SynoSystemInfo
from .const import DOMAIN

if TYPE_CHECKING:
    from . import SynoExtendedConfigEntry

_LOGGER = logging.getLogger(__name__)


class SynoSystemCoordinator(DataUpdateCoordinator[SynoSystemInfo]):
    """Polls the general information about the NAS."""

    config_entry: SynoExtendedConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SynoExtendedConfigEntry,
        client: SynoApiClient,
        interval: int,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(seconds=interval),
        )
        self.client = client

    async def _async_update_data(self) -> SynoSystemInfo:
        """Fetch the system information."""
        try:
            return await self.client.async_get_system_info()
        except SynoInvalidAuth as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except SynoApiError as err:
            raise UpdateFailed(str(err)) from err
