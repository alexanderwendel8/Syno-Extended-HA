"""Binary sensors for Syno Extended."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SynoExtendedConfigEntry
from .api import SynoDisk
from .entity import SynoStorageEntity, SynoSystemEntity, async_add_object_entities

# Data comes from the coordinators; entities make no requests of their own.
PARALLEL_UPDATES = 0

TEMPERATURE_WARNING = BinarySensorEntityDescription(
    key="temperature_warning",
    translation_key="temperature_warning",
    device_class=BinarySensorDeviceClass.PROBLEM,
)


@dataclass(frozen=True, kw_only=True)
class SynoDiskBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a binary sensor of a drive."""

    value_fn: Callable[[SynoDisk], bool | None]


DISK_BINARY_SENSORS: tuple[SynoDiskBinarySensorDescription, ...] = (
    SynoDiskBinarySensorDescription(
        key="bad_sectors",
        translation_key="disk_bad_sectors",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda disk: disk.bad_sectors_exceeded,
    ),
    SynoDiskBinarySensorDescription(
        key="remaining_life",
        translation_key="disk_remaining_life",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda disk: disk.remaining_life_low,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SynoExtendedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors of a config entry."""
    async_add_entities(
        [
            SynoTemperatureWarning(
                entry.runtime_data.system_coordinator, TEMPERATURE_WARNING
            )
        ]
    )
    if (storage := entry.runtime_data.storage_coordinator) is not None:
        entry.async_on_unload(
            async_add_object_entities(
                storage,
                async_add_entities,
                lambda data: data.disks,
                lambda disk_id: (
                    SynoDiskBinarySensor(
                        storage, "disks", storage.data.disks[disk_id], description
                    )
                    for description in DISK_BINARY_SENSORS
                ),
            )
        )


class SynoTemperatureWarning(SynoSystemEntity, BinarySensorEntity):
    """Tells whether DSM warns about the system temperature."""

    @property
    def is_on(self) -> bool | None:
        """Return the warning from the latest system information."""
        return self.coordinator.data.temperature_warn


class SynoDiskBinarySensor(SynoStorageEntity, BinarySensorEntity):
    """A warning of a drive."""

    entity_description: SynoDiskBinarySensorDescription

    @property
    def is_on(self) -> bool | None:
        """Return the value from the latest update."""
        if (disk := self.item) is None:
            return None
        return self.entity_description.value_fn(disk)
