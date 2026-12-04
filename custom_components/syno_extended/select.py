"""Selects for Syno Extended."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SynoExtendedConfigEntry
from .api import VMM_AUTORUN
from .entity import SynoVmEntity, async_add_vmm_entities

# Changes go to the NAS one at a time.
PARALLEL_UPDATES = 1

VM_AUTOSTART = SelectEntityDescription(
    key="autostart",
    translation_key="vm_autostart",
    options=list(VMM_AUTORUN.values()),
    entity_category=EntityCategory.CONFIG,
)
_AUTORUN_BY_OPTION = {option: value for value, option in VMM_AUTORUN.items()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SynoExtendedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the selects of a config entry."""
    if (vmm := entry.runtime_data.vmm_coordinator) is None:
        return
    entry.async_on_unload(
        async_add_vmm_entities(
            vmm,
            async_add_entities,
            lambda data: data.guests,
            lambda guest_id: (
                SynoVmAutostartSelect(vmm, vmm.data.guests[guest_id], VM_AUTOSTART),
            ),
        )
    )


class SynoVmAutostartSelect(SynoVmEntity, SelectEntity):
    """Whether a virtual machine starts when its host starts."""

    @property
    def current_option(self) -> str | None:
        """Return the setting; unknown if the NAS reports another value."""
        if (guest := self.guest) is None:
            return None
        return VMM_AUTORUN.get(guest.autorun)

    async def async_select_option(self, option: str) -> None:
        """Change the setting of the machine."""
        await self._async_change(
            self.coordinator.client.async_vmm_set_autorun(
                self._guest_id, _AUTORUN_BY_OPTION[option]
            )
        )
