"""Switches for Syno Extended."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import (
    SwitchDeviceClass,
    SwitchEntity,
    SwitchEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SynoExtendedConfigEntry
from .entity import SynoVmEntity, async_add_vmm_entities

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


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SynoExtendedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches of a config entry."""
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
