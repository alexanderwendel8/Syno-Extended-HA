"""Switches for Syno Extended."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.components.switch import (
    SwitchDeviceClass,
    SwitchEntity,
    SwitchEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SynoExtendedConfigEntry
from .coordinator import SynoDownloadCoordinator
from .entity import (
    SynoContainerEntity,
    SynoDownloadEntity,
    SynoProjectEntity,
    SynoVmEntity,
    async_add_object_entities,
    async_add_vmm_entities,
)

# Actions go to the NAS one at a time.
PARALLEL_UPDATES = 1

VM_POWER = SwitchEntityDescription(
    key="power",
    translation_key="vm_power",
    device_class=SwitchDeviceClass.SWITCH,
)
# States in which the virtual machine is (still) switched on. A real NAS
# reports "preparing" between the power-on request and "running".
VM_ON_STATES = frozenset({"running", "booting", "preparing", "shutting_down"})

CONTAINER_RUNNING = SwitchEntityDescription(
    key="running",
    translation_key="container_running",
    device_class=SwitchDeviceClass.SWITCH,
)
# States in which the container is started; "exited", "created", "dead" and
# the coarse "stopped" of DSM are off.
CONTAINER_ON_STATES = frozenset({"running", "restarting", "paused"})

PROJECT_RUNNING = SwitchEntityDescription(
    key="running",
    translation_key="project_running",
    device_class=SwitchDeviceClass.SWITCH,
)

DOWNLOAD_SCHEDULE = SwitchEntityDescription(
    key="schedule",
    translation_key="download_schedule",
    device_class=SwitchDeviceClass.SWITCH,
    entity_category=EntityCategory.CONFIG,
)


@callback
def _async_add_download_switch(
    entry: SynoExtendedConfigEntry,
    download: SynoDownloadCoordinator,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the schedule switch once the NAS reported the schedule.

    Only an account that manages Download Station can read and change it;
    with another account there is no switch.
    """
    remove_listener: Callable[[], None] | None = None

    @callback
    def _async_add() -> None:
        nonlocal remove_listener
        if download.data is None or download.data.schedule_enabled is None:
            return
        if remove_listener:
            remove_listener()
            remove_listener = None
        async_add_entities([SynoDownloadScheduleSwitch(download, DOWNLOAD_SCHEDULE)])

    _async_add()
    if download.data is None or download.data.schedule_enabled is None:
        remove_listener = download.async_add_listener(_async_add)
        entry.async_on_unload(lambda: remove_listener and remove_listener())


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SynoExtendedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches of a config entry."""
    if (download := entry.runtime_data.download_coordinator) is not None:
        _async_add_download_switch(entry, download, async_add_entities)

    if (containers := entry.runtime_data.container_coordinator) is not None:
        entry.async_on_unload(
            async_add_object_entities(
                containers,
                async_add_entities,
                lambda data: data.containers,
                lambda name: (
                    SynoContainerSwitch(
                        containers, containers.data.containers[name], CONTAINER_RUNNING
                    ),
                ),
            )
        )
        entry.async_on_unload(
            async_add_object_entities(
                containers,
                async_add_entities,
                lambda data: data.projects,
                lambda project_id: (
                    SynoProjectSwitch(
                        containers,
                        containers.data.projects[project_id],
                        PROJECT_RUNNING,
                    ),
                ),
            )
        )

    if (vmm := entry.runtime_data.vmm_coordinator) is None:
        return
    entry.async_on_unload(
        async_add_vmm_entities(
            vmm,
            async_add_entities,
            lambda data: data.guests,
            lambda guest_id: (
                SynoVmPowerSwitch(vmm, vmm.data.guests[guest_id], VM_POWER),
            ),
        )
    )


class SynoVmPowerSwitch(SynoVmEntity, SwitchEntity):
    """Powers a virtual machine on and shuts it down."""

    @property
    def is_on(self) -> bool | None:
        """Return whether the machine is switched on."""
        if (guest := self.guest) is None:
            return None
        return guest.status in VM_ON_STATES

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Power on the machine."""
        await self._async_guest_action("poweron")

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Shut down the machine (not forced: the guest system shuts down)."""
        await self._async_guest_action("shutdown")


class SynoContainerSwitch(SynoContainerEntity, SwitchEntity):
    """Starts and stops a container."""

    @property
    def is_on(self) -> bool | None:
        """Return whether the container is started."""
        if (container := self.container) is None:
            return None
        return container.status in CONTAINER_ON_STATES

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start the container."""
        await self._async_container_action("start")

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the container."""
        await self._async_container_action("stop")


class SynoProjectSwitch(SynoProjectEntity, SwitchEntity):
    """Starts and stops a Compose project."""

    @property
    def is_on(self) -> bool | None:
        """Return whether the project runs; a project with an error is off."""
        if (project := self.project) is None:
            return None
        return project.status == "running"

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start the project."""
        await self._async_project_action("start")

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the project."""
        await self._async_project_action("stop")


class SynoDownloadScheduleSwitch(SynoDownloadEntity, SwitchEntity):
    """Enables and disables the download schedule of Download Station."""

    @property
    def available(self) -> bool:
        """Return whether the last update reported the schedule."""
        return super().available and self.coordinator.data.schedule_enabled is not None

    @property
    def is_on(self) -> bool | None:
        """Return whether the schedule is enabled."""
        return self.coordinator.data.schedule_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable the schedule."""
        await self._async_change(
            self.coordinator.client.async_set_download_schedule(True)
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable the schedule."""
        await self._async_change(
            self.coordinator.client.async_set_download_schedule(False)
        )
