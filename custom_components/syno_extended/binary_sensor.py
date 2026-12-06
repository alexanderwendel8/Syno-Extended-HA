"""Binary sensors for Syno Extended."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    DOMAIN as BINARY_SENSOR_DOMAIN,
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SynoExtendedConfigEntry
from .api import SynoDisk, SynoStorage, SynoVolume
from .const import DOMAIN
from .coordinator import SynoPollCoordinator
from .entity import SynoStorageEntity, SynoSystemEntity, async_add_object_entities

# Data comes from the coordinators; entities make no requests of their own.
PARALLEL_UPDATES = 0

TEMPERATURE_WARNING = BinarySensorEntityDescription(
    key="temperature_warning",
    translation_key="temperature_warning",
    device_class=BinarySensorDeviceClass.PROBLEM,
)


@dataclass(frozen=True, kw_only=True)
class SynoStorageBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a binary sensor of a volume or drive.

    Which fields a NAS reports depends on its DSM version: the entity only
    exists if ``value_fn`` returns a value when the object first shows up.
    """

    value_fn: Callable[[Any], bool | None]


def _not(value: bool | None) -> bool | None:
    return None if value is None else not value


VOLUME_BINARY_SENSORS: tuple[SynoStorageBinarySensorDescription, ...] = (
    SynoStorageBinarySensorDescription(
        key="read_only",
        translation_key="volume_read_only",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda volume: _not(volume.is_writable),
    ),
    SynoStorageBinarySensorDescription(
        key="encrypted",
        translation_key="volume_encrypted",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda volume: volume.is_encrypted,
    ),
)

DISK_BINARY_SENSORS: tuple[SynoStorageBinarySensorDescription, ...] = (
    SynoStorageBinarySensorDescription(
        key="bad_sectors",
        translation_key="disk_bad_sectors",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda disk: disk.bad_sectors_exceeded,
    ),
    SynoStorageBinarySensorDescription(
        key="remaining_life",
        translation_key="disk_remaining_life",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda disk: disk.remaining_life_low,
    ),
    SynoStorageBinarySensorDescription(
        key="ssd",
        translation_key="disk_ssd",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda disk: disk.is_ssd,
    ),
)


def _reported(
    hass: HomeAssistant,
    coordinator: SynoPollCoordinator[SynoStorage],
    kind: str,
    item: SynoVolume | SynoDisk,
    descriptions: Iterable[SynoStorageBinarySensorDescription],
) -> Iterable[SynoStorageBinarySensor]:
    """Return the binary sensors of an object whose field the NAS reports.

    An entity an earlier version created for a field the NAS does not report
    is removed from the registry.
    """
    registry = er.async_get(hass)
    for description in descriptions:
        entity = SynoStorageBinarySensor(coordinator, kind, item, description)
        if description.value_fn(item) is not None:
            yield entity
        elif entity_id := registry.async_get_entity_id(
            BINARY_SENSOR_DOMAIN, DOMAIN, entity.unique_id
        ):
            registry.async_remove(entity_id)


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
    if (storage := entry.runtime_data.storage_coordinator) is None:
        return
    for kind, descriptions in (
        ("volumes", VOLUME_BINARY_SENSORS),
        ("disks", DISK_BINARY_SENSORS),
    ):
        entry.async_on_unload(
            async_add_object_entities(
                storage,
                async_add_entities,
                lambda data, kind=kind: getattr(data, kind),
                lambda item_id, kind=kind, descriptions=descriptions: _reported(
                    hass,
                    storage,
                    kind,
                    getattr(storage.data, kind)[item_id],
                    descriptions,
                ),
            )
        )


class SynoTemperatureWarning(SynoSystemEntity, BinarySensorEntity):
    """Tells whether DSM warns about the system temperature."""

    @property
    def is_on(self) -> bool | None:
        """Return the warning from the latest system information."""
        return self.coordinator.data.temperature_warn


class SynoStorageBinarySensor(SynoStorageEntity, BinarySensorEntity):
    """A binary sensor of a volume or drive."""

    entity_description: SynoStorageBinarySensorDescription

    @property
    def is_on(self) -> bool | None:
        """Return the value from the latest update."""
        if (item := self.item) is None:
            return None
        return self.entity_description.value_fn(item)
