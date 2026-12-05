"""Buttons for Syno Extended."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SynoExtendedConfigEntry
from .entity import (
    SynoContainerEntity,
    SynoDownloadEntity,
    SynoVmEntity,
    async_add_object_entities,
    async_add_vmm_entities,
)

# Actions go to the NAS one at a time.
PARALLEL_UPDATES = 1

VM_FORCE_POWER_OFF = ButtonEntityDescription(
    key="force_power_off",
    translation_key="vm_force_power_off",
)
CONTAINER_RESTART = ButtonEntityDescription(
    key="restart",
    translation_key="container_restart",
    device_class=ButtonDeviceClass.RESTART,
)


@dataclass(frozen=True, kw_only=True)
class SynoDownloadButtonDescription(ButtonEntityDescription):
    """Describes a button that acts on download tasks."""

    # Method of SYNO.DownloadStation.Task.
    action: str
    # Whether a task in this state is sent with the action.
    applies_fn: Callable[[str], bool]


DOWNLOAD_BUTTONS: tuple[SynoDownloadButtonDescription, ...] = (
    SynoDownloadButtonDescription(
        key="pause_all",
        translation_key="download_pause_all",
        action="pause",
        # Finished tasks and tasks with an error have nothing to pause.
        applies_fn=lambda status: (
            status
            in {
                "waiting",
                "downloading",
                "finishing",
                "hash_checking",
                "seeding",
                "filehosting_waiting",
            }
        ),
    ),
    SynoDownloadButtonDescription(
        key="resume_all",
        translation_key="download_resume_all",
        action="resume",
        applies_fn=lambda status: status == "paused",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SynoExtendedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the buttons of a config entry."""
    if (download := entry.runtime_data.download_coordinator) is not None:
        async_add_entities(
            SynoDownloadTasksButton(download, description)
            for description in DOWNLOAD_BUTTONS
        )

    if (containers := entry.runtime_data.container_coordinator) is not None:
        entry.async_on_unload(
            async_add_object_entities(
                containers,
                async_add_entities,
                lambda data: data.containers,
                lambda name: (
                    SynoContainerRestartButton(
                        containers, containers.data.containers[name], CONTAINER_RESTART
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
                SynoVmForcePowerOffButton(
                    vmm, vmm.data.guests[guest_id], VM_FORCE_POWER_OFF
                ),
            ),
        )
    )


class SynoVmForcePowerOffButton(SynoVmEntity, ButtonEntity):
    """Forces a virtual machine off, like pulling the plug."""

    async def async_press(self) -> None:
        """Force power off the machine."""
        await self._async_guest_action("poweroff")


class SynoContainerRestartButton(SynoContainerEntity, ButtonEntity):
    """Restarts a container."""

    async def async_press(self) -> None:
        """Restart the container."""
        await self._async_container_action("restart")


class SynoDownloadTasksButton(SynoDownloadEntity, ButtonEntity):
    """Pauses or resumes all download tasks the action applies to."""

    entity_description: SynoDownloadButtonDescription

    async def async_press(self) -> None:
        """Send the action for the tasks of the latest update."""
        description = self.entity_description
        await self._async_change(
            self.coordinator.client.async_download_task_action(
                description.action,
                [
                    task.id
                    for task in self.coordinator.data.tasks
                    if description.applies_fn(task.status)
                ],
            )
        )
