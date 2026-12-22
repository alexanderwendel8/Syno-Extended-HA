"""Data update coordinators for Syno Extended.

The DSM Web API has no push mechanism, so data is polled.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import inspect
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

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
    SynoProject,
    SynoSystemInfo,
    SynoVmGuest,
    SynoVmHost,
    SynoVmStorage,
)
from .const import DOMAIN, MANUFACTURER

if TYPE_CHECKING:
    from . import SynoExtendedConfigEntry

_LOGGER = logging.getLogger(__name__)

# A virtual machine or download task needs a moment to change its state after
# a request: fetch the data once more after this many seconds instead of at
# the next interval.
FOLLOW_UP_SECONDS = 10

PROJECT_MODEL = "Project"

# The start of the NAS is calculated from its uptime at every update. A new
# value only counts if it differs by more than this from the last one, so that
# the timestamp does not change with the duration of a request.
LAST_BOOT_TOLERANCE = timedelta(minutes=2)
# Volumes and drives change slowly and DSM takes a moment to list them; a DSM
# update is searched for even less often. Seconds; a longer polling interval
# set in the options wins.
STORAGE_MIN_INTERVAL = 300
DSM_UPDATE_MIN_INTERVAL = 3600

# Home Assistant 2026.8+ links child devices by the parent's registry ID
# (`via_device_id`); `via_device` (parent identifier) is deprecated there and
# removed in 2027.8. Older versions only know `via_device`.
SUPPORTS_VIA_DEVICE_ID = (
    "via_device_id"
    in inspect.signature(dr.DeviceRegistry.async_get_or_create).parameters
)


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
        # When the NAS was started, None if it does not report its uptime.
        self.last_boot: datetime | None = None

    async def _async_update_data(self) -> SynoSystemInfo:
        """Fetch the system information."""
        try:
            info = await self.client.async_get_system_info()
        except SynoInvalidAuth as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except SynoApiError as err:
            raise UpdateFailed(str(err)) from err
        if info.uptime is None:
            self.last_boot = None
        else:
            boot = dt_util.utcnow().replace(microsecond=0) - timedelta(
                seconds=info.uptime
            )
            if (
                self.last_boot is None
                or abs(boot - self.last_boot) > LAST_BOOT_TOLERANCE
            ):
                self.last_boot = boot
        return info


def vm_device_identifier(serial: str, guest_id: str) -> tuple[str, str]:
    """Return the device identifier of a virtual machine of a NAS."""
    return (DOMAIN, f"{serial}_vm_{guest_id}")


def container_device_identifier(serial: str, name: str) -> tuple[str, str]:
    """Return the device identifier of a container of a NAS."""
    return (DOMAIN, f"{serial}_container_{name}")


def project_device_identifier(serial: str, project_id: str) -> tuple[str, str]:
    """Return the device identifier of a Compose project of a NAS."""
    return (DOMAIN, f"{serial}_project_{project_id}")


@callback
def _async_sync_child_devices(
    hass: HomeAssistant,
    entry_id: str,
    prefix: str,
    current: dict[tuple[str, str], str],
    parents: Mapping[tuple[str, str], str] | None = None,
) -> None:
    """Remove child devices that are gone, rename renamed ones.

    ``current`` maps the identifier of every object the NAS reports to its
    name; ``prefix`` is what the identifiers of this kind of device start
    with. Compares against the device registry, so objects deleted while Home
    Assistant was not running are found as well. Removing a device also
    removes its entities. A name set by the user (``name_by_user``) is kept.
    ``parents`` maps identifiers to the registry ID of the device they belong
    below; a device below another one is moved.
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
            continue
        if device.name != name:
            registry.async_update_device(device.id, name=name)
        if parents and device.via_device_id != parents[identifier]:
            registry.async_update_device(device.id, via_device_id=parents[identifier])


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


def download_permission_issue_id(entry: SynoExtendedConfigEntry) -> str:
    """Return the ID of the repair issue for a missing permission."""
    return f"download_station_permission_{entry.entry_id}"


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
        issue_id = download_permission_issue_id(self.config_entry)
        try:
            info = await self.client.async_get_download_info()
            data = SynoDownloadData(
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
            # No new login: the permission has to be granted in DSM. A repair
            # issue tells so, the entities stay unavailable until then.
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="download_station_permission",
                translation_placeholders={"name": self.config_entry.title},
            )
            raise UpdateFailed(
                f"The account lacks the permission for Download Station: {err.detail}"
            ) from err
        except SynoInvalidAuth as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except SynoApiError as err:
            raise UpdateFailed(str(err)) from err
        ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        return data


class SynoPollCoordinator[T](SynoGroupCoordinator[T]):
    """Polls an API group that consists of a single request.

    Used for the groups ``utilization``, ``storage`` and ``dsm_update``.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SynoExtendedConfigEntry,
        serial: str,
        interval: int,
        group: str,
        request: Callable[[], Awaitable[T]],
    ) -> None:
        """Initialize the coordinator; ``group`` is the key of the API group."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title} {group}",
            update_interval=timedelta(seconds=interval),
        )
        self.serial = serial
        self.group = group
        self._request = request

    async def _async_update_data(self) -> T:
        """Send the request of the group."""
        try:
            return await self._request()
        except SynoPermissionDenied as err:
            # No new login: the permission has to be granted in DSM.
            raise UpdateFailed(
                f"The account lacks the permission for {self.group}: {err.detail}"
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
    # Compose projects by ID; empty if the NAS has none or no such API.
    projects: dict[str, SynoProject] = field(default_factory=dict)
    # Name of a container -> ID of the project it belongs to.
    container_projects: dict[str, str] = field(default_factory=dict)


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
        # Registry IDs of the project devices, by project ID.
        self.project_device_ids: dict[str, str] = {}
        # Optional requests whose failure is already in the log.
        self._reported: set[str] = set()

    async def _async_optional[T](
        self, what: str, request: Awaitable[T], fallback: T
    ) -> T:
        """Await a request the containers work without.

        A refusal is logged once and answered with ``fallback``. A NAS that
        cannot be reached or a lost login fails the whole update.
        """
        try:
            result = await request
        except SynoCannotConnect:
            raise
        except SynoApiError as err:
            if isinstance(err, SynoInvalidAuth) and not isinstance(
                err, SynoPermissionDenied
            ):
                raise
            if what not in self._reported:
                self._reported.add(what)
                _LOGGER.warning("Container Manager: %s failed: %s", what, err)
            return fallback
        self._reported.discard(what)
        return result

    def parent_device_id(self, container_name: str) -> str:
        """Return the registry ID of the device a container belongs below."""
        project_id = self.data.container_projects.get(container_name)
        return self.project_device_ids.get(project_id or "", self.nas_device_id)

    def via_nas(self) -> dict[str, Any]:
        """Return the link of a device to the NAS device."""
        if SUPPORTS_VIA_DEVICE_ID:
            return {"via_device_id": self.nas_device_id}
        return {"via_device": (DOMAIN, self.serial)}

    async def _async_update_data(self) -> SynoContainerData:
        """Fetch the containers and, if the NAS offers them, load and projects.

        Without the load the containers still work: its sensors are then
        unknown. Without the projects the last known ones are kept, so that
        the devices do not disappear because of one refused request.
        """
        previous = self.data.projects if self.data else {}
        try:
            containers = await self.client.async_get_containers()
            resources = await self._async_optional(
                "load", self.client.async_get_container_resources(), []
            )
            projects = await self._async_optional(
                "projects", self.client.async_get_projects(), list(previous.values())
            )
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
            projects={project.id: project for project in projects or ()},
        )
        for project in data.projects.values():
            for container in containers:
                # Docker shortens IDs: one may be the beginning of the other.
                if container.id and any(
                    item.startswith(container.id) or container.id.startswith(item)
                    for item in project.container_ids
                    if item
                ):
                    data.container_projects[container.name] = project.id
        self._async_sync_devices(data)
        return data

    @callback
    def _async_sync_devices(self, data: SynoContainerData) -> None:
        """Bring the devices of projects and containers in line with the NAS.

        Projects are registered here, not by their entities: the containers
        refer to them as parent.
        """
        registry = dr.async_get(self.hass)
        entry_id = self.config_entry.entry_id
        self.project_device_ids = {
            project.id: registry.async_get_or_create(
                config_entry_id=entry_id,
                identifiers={project_device_identifier(self.serial, project.id)},
                name=project.name,
                manufacturer=MANUFACTURER,
                model=PROJECT_MODEL,
                **self.via_nas(),
            ).id
            for project in data.projects.values()
        }
        _async_sync_child_devices(
            self.hass,
            entry_id,
            project_device_identifier(self.serial, "")[1],
            {
                project_device_identifier(self.serial, project.id): project.name
                for project in data.projects.values()
            },
        )
        _async_sync_child_devices(
            self.hass,
            entry_id,
            container_device_identifier(self.serial, "")[1],
            {
                container_device_identifier(self.serial, name): name
                for name in data.containers
            },
            {
                container_device_identifier(self.serial, name): (
                    self.project_device_ids.get(
                        data.container_projects.get(name, ""), self.nas_device_id
                    )
                )
                for name in data.containers
            },
        )
