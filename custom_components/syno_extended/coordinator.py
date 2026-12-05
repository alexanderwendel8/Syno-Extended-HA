"""Data update coordinators for Syno Extended.

The DSM Web API has no push mechanism, so data is polled.
"""

from __future__ import annotations

from collections.abc import Awaitable
from dataclasses import dataclass, field
from datetime import timedelta
import logging
from typing import TYPE_CHECKING

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    SynoApiClient,
    SynoApiError,
    SynoCannotConnect,
    SynoContainer,
    SynoContainerResource,
    SynoDownloadInfo,
    SynoDownloadStatistic,
    SynoDownloadTask,
    SynoInvalidAuth,
    SynoPermissionDenied,
    SynoSystemInfo,
    SynoVmGuest,
    SynoVmHost,
    SynoVmStorage,
)
from .const import DOMAIN

if TYPE_CHECKING:
    from . import SynoExtendedConfigEntry

_LOGGER = logging.getLogger(__name__)

# A virtual machine or download task needs a moment to change its state after
# a request: fetch the data once more after this many seconds instead of at
# the next interval.
FOLLOW_UP_SECONDS = 10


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


def vm_device_identifier(serial: str, guest_id: str) -> tuple[str, str]:
    """Return the device identifier of a virtual machine of a NAS."""
    return (DOMAIN, f"{serial}_vm_{guest_id}")


def container_device_identifier(serial: str, name: str) -> tuple[str, str]:
    """Return the device identifier of a container of a NAS."""
    return (DOMAIN, f"{serial}_container_{name}")


@callback
def _async_sync_child_devices(
    hass: HomeAssistant,
    entry_id: str,
    prefix: str,
    current: dict[tuple[str, str], str],
) -> None:
    """Remove child devices that are gone, rename renamed ones.

    ``current`` maps the identifier of every object the NAS reports to its
    name; ``prefix`` is what the identifiers of this kind of device start
    with. Compares against the device registry, so objects deleted while Home
    Assistant was not running are found as well. Removing a device also
    removes its entities. A name set by the user (``name_by_user``) is kept.
    """
    registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(registry, entry_id):
        identifier = next(
            (
                identifier
                for identifier in device.identifiers
                if identifier[0] == DOMAIN and identifier[1].startswith(prefix)
            ),
            None,
        )
        if identifier is None:
            continue  # The NAS itself or a device of another group.
        if (name := current.get(identifier)) is None:
            registry.async_remove_device(device.id)
        elif device.name != name:
            registry.async_update_device(device.id, name=name)


@dataclass(frozen=True, slots=True)
class SynoVmmData:
    """Virtual machines, hosts and storages of Virtual Machine Manager, by ID."""

    guests: dict[str, SynoVmGuest]
    hosts: dict[str, SynoVmHost]
    storages: dict[str, SynoVmStorage]
    # Lists the NAS refused at the last update (``guests``, ``hosts``,
    # ``storages``) with the error; they still hold the previous objects.
    failed: dict[str, str] = field(default_factory=dict)


class SynoGroupCoordinator[T](DataUpdateCoordinator[T]):
    """Base of the coordinators of API groups whose entities change the NAS."""

    config_entry: SynoExtendedConfigEntry
    _cancel_follow_up: CALLBACK_TYPE | None = None

    async def async_refresh_after_change(self) -> None:
        """Fetch the data now and once more shortly after a change request.

        Right after the request the NAS often still reports the old state.
        """
        await self.async_request_refresh()
        if self._cancel_follow_up:
            self._cancel_follow_up()

        async def _refresh(_now: object) -> None:
            self._cancel_follow_up = None
            await self.async_request_refresh()

        self._cancel_follow_up = async_call_later(
            self.hass, FOLLOW_UP_SECONDS, _refresh
        )

    async def async_shutdown(self) -> None:
        """Cancel a pending follow-up when the entry is unloaded."""
        if self._cancel_follow_up:
            self._cancel_follow_up()
            self._cancel_follow_up = None
        await super().async_shutdown()


class SynoVmmCoordinator(SynoGroupCoordinator[SynoVmmData]):
    """Polls Virtual Machine Manager (API group ``virtual_machine_manager``)."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SynoExtendedConfigEntry,
        client: SynoApiClient,
        serial: str,
        nas_device_id: str,
        interval: int,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title} Virtual Machine Manager",
            update_interval=timedelta(seconds=interval),
        )
        self.client = client
        self.serial = serial
        # Registry ID of the NAS device, parent of the virtual machines.
        self.nas_device_id = nas_device_id
        # Lists whose failure is already in the log, so that it is logged once
        # and not at every update.
        self._reported: set[str] = set()

    async def _async_update_data(self) -> SynoVmmData:
        """Fetch virtual machines, hosts and storages, one after the other.

        A list the NAS refuses does not block the others: it keeps its previous
        objects and is named in ``failed``. The update only fails if the NAS
        cannot be reached or refuses all three lists.
        """
        previous = self.data
        failed: dict[str, str] = {}

        async def fetch[T: (SynoVmGuest, SynoVmHost, SynoVmStorage)](
            kind: str, request: Awaitable[list[T]]
        ) -> dict[str, T]:
            try:
                items = {item.id: item for item in await request}
            except SynoCannotConnect as err:
                raise UpdateFailed(str(err)) from err
            except SynoApiError as err:
                # A new login does not help if the account lacks the permission
                # for Virtual Machine Manager: that is a failure like any other.
                if isinstance(err, SynoInvalidAuth) and not isinstance(
                    err, SynoPermissionDenied
                ):
                    raise ConfigEntryAuthFailed(str(err)) from err
                failed[kind] = str(err)
                if kind not in self._reported:
                    self._reported.add(kind)
                    _LOGGER.warning(
                        "Virtual Machine Manager: list of %s failed: %s", kind, err
                    )
                return getattr(previous, kind) if previous else {}
            self._reported.discard(kind)
            return items

        data = SynoVmmData(
            guests=await fetch("guests", self.client.async_get_vmm_guests()),
            hosts=await fetch("hosts", self.client.async_get_vmm_hosts()),
            storages=await fetch("storages", self.client.async_get_vmm_storages()),
            failed=failed,
        )
        if len(failed) == 3:
            raise UpdateFailed(failed["guests"])
        if "guests" not in failed:
            self._async_sync_vm_devices(data.guests)
        return data

    def _async_sync_vm_devices(self, guests: dict[str, SynoVmGuest]) -> None:
        """Remove devices of deleted virtual machines, rename renamed ones."""
        _async_sync_child_devices(
            self.hass,
            self.config_entry.entry_id,
            vm_device_identifier(self.serial, "")[1],
            {
                vm_device_identifier(self.serial, guest.id): guest.name
                for guest in guests.values()
            },
        )


@dataclass(frozen=True, slots=True)
class SynoDownloadData:
    """State of Download Station."""

    info: SynoDownloadInfo
    statistic: SynoDownloadStatistic
    tasks: tuple[SynoDownloadTask, ...]
    # None if the account does not manage Download Station or the NAS does
    # not report it.
    schedule_enabled: bool | None = None


class SynoDownloadCoordinator(SynoGroupCoordinator[SynoDownloadData]):
    """Polls Download Station (API group ``download_station``)."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SynoExtendedConfigEntry,
        client: SynoApiClient,
        serial: str,
        interval: int,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title} Download Station",
            update_interval=timedelta(seconds=interval),
        )
        self.client = client
        self.serial = serial

    async def _async_update_data(self) -> SynoDownloadData:
        """Fetch version, speeds, tasks and, for a manager, the schedule."""
        try:
            info = await self.client.async_get_download_info()
            return SynoDownloadData(
                info=info,
                statistic=await self.client.async_get_download_statistic(),
                tasks=tuple(await self.client.async_get_download_tasks()),
                # "admin only": not asked for with another account.
                schedule_enabled=(
                    await self.client.async_get_download_schedule()
                    if info.is_manager
                    else None
                ),
            )
        except SynoPermissionDenied as err:
            # No new login: the permission has to be granted in DSM.
            raise UpdateFailed(
                f"The account lacks the permission for Download Station: {err.detail}"
            ) from err
        except SynoInvalidAuth as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except SynoApiError as err:
            raise UpdateFailed(str(err)) from err


@dataclass(frozen=True, slots=True)
class SynoContainerData:
    """Containers of Container Manager and their load, by name."""

    containers: dict[str, SynoContainer]
    # Empty if the NAS refused the load at the last update.
    resources: dict[str, SynoContainerResource] = field(default_factory=dict)


class SynoContainerCoordinator(SynoGroupCoordinator[SynoContainerData]):
    """Polls Container Manager (API group ``container_manager``)."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SynoExtendedConfigEntry,
        client: SynoApiClient,
        serial: str,
        nas_device_id: str,
        interval: int,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title} Container Manager",
            update_interval=timedelta(seconds=interval),
        )
        self.client = client
        self.serial = serial
        # Registry ID of the NAS device, parent of the containers.
        self.nas_device_id = nas_device_id
        # Whether the failure of the load is already in the log.
        self._resources_reported = False

    async def _async_update_data(self) -> SynoContainerData:
        """Fetch the containers and, if the NAS offers it, their load.

        Without the load the containers still work: its sensors are then
        unknown, and the failure is logged once.
        """
        try:
            containers = await self.client.async_get_containers()
            try:
                resources = await self.client.async_get_container_resources()
            except SynoCannotConnect:
                raise
            except SynoApiError as err:
                if isinstance(err, SynoInvalidAuth) and not isinstance(
                    err, SynoPermissionDenied
                ):
                    raise
                resources = []
                if not self._resources_reported:
                    self._resources_reported = True
                    _LOGGER.warning("Container Manager: load failed: %s", err)
            else:
                self._resources_reported = False
        except SynoPermissionDenied as err:
            # No new login: the permission has to be granted in DSM.
            raise UpdateFailed(
                f"The account lacks the permission for Container Manager: {err.detail}"
            ) from err
        except SynoInvalidAuth as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except SynoApiError as err:
            raise UpdateFailed(str(err)) from err
        data = SynoContainerData(
            containers={container.name: container for container in containers},
            resources={resource.name: resource for resource in resources},
        )
        _async_sync_child_devices(
            self.hass,
            self.config_entry.entry_id,
            container_device_identifier(self.serial, "")[1],
            {
                container_device_identifier(self.serial, name): name
                for name in data.containers
            },
        )
        return data
