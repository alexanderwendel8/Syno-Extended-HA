"""Base entities for Syno Extended."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import SynoSystemInfo
from .const import DOMAIN
from .coordinator import SynoSystemCoordinator

MANUFACTURER = "Synology"


def nas_device_info(info: SynoSystemInfo, name: str) -> DeviceInfo:
    """Return the device info of the NAS; the serial number identifies it."""
    return DeviceInfo(
        identifiers={(DOMAIN, info.serial)},
        name=name,
        manufacturer=MANUFACTURER,
        model=info.model,
        serial_number=info.serial,
        sw_version=info.version_string,
    )


class SynoSystemEntity(CoordinatorEntity[SynoSystemCoordinator]):
    """Entity belonging to the NAS device."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SynoSystemCoordinator, description: EntityDescription
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        info = coordinator.data
        self._attr_unique_id = f"{info.serial}_{description.key}"
        self._attr_device_info = nas_device_info(info, coordinator.config_entry.title)
