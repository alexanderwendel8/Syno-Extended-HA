"""Update entity for Syno Extended."""

from __future__ import annotations

from homeassistant.components.update import UpdateEntity, UpdateEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SynoExtendedConfigEntry
from .api import SynoDsmUpdate
from .coordinator import SynoPollCoordinator, SynoSystemCoordinator
from .entity import SynoPollEntity

# Data comes from the coordinators; entities make no requests of their own.
PARALLEL_UPDATES = 0

DSM_UPDATE = UpdateEntityDescription(key="dsm", translation_key="dsm_update")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SynoExtendedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the update entity if the group "dsm_update" is turned on."""
    if (coordinator := entry.runtime_data.update_coordinator) is not None:
        async_add_entities(
            [SynoDsmUpdateEntity(coordinator, entry.runtime_data.system_coordinator)]
        )


class SynoDsmUpdateEntity(SynoPollEntity[SynoDsmUpdate], UpdateEntity):
    """Tells whether DSM found an update for itself.

    The update is installed in DSM, not from Home Assistant.
    """

    def __init__(
        self,
        coordinator: SynoPollCoordinator[SynoDsmUpdate],
        system_coordinator: SynoSystemCoordinator,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator, DSM_UPDATE)
        self._system_coordinator = system_coordinator

    async def async_added_to_hass(self) -> None:
        """Follow the installed version, too."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._system_coordinator.async_add_listener(self.async_write_ha_state)
        )

    @property
    def extra_state_attributes(self) -> dict[str, str | None] | None:
        """Return what DSM says about the restart the update needs."""
        if (data := self.coordinator.data) is None or not data.available:
            return None
        return {"reboot": data.reboot}

    @property
    def installed_version(self) -> str | None:
        """Return the DSM version the NAS runs."""
        return self._system_coordinator.data.version_string

    @property
    def latest_version(self) -> str | None:
        """Return the version of the update, the installed one without update."""
        if (data := self.coordinator.data) is None:
            return None
        if not data.available:
            return self.installed_version
        return data.version
