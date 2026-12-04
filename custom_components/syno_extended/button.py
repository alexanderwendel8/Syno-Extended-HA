"""Buttons for Syno Extended."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SynoExtendedConfigEntry
from .entity import SynoVmEntity, async_add_vmm_entities

# Actions go to the NAS one at a time.
PARALLEL_UPDATES = 1

VM_FORCE_POWER_OFF = ButtonEntityDescription(
    key="force_power_off",
    translation_key="vm_force_power_off",
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SynoExtendedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the buttons of a config entry."""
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
