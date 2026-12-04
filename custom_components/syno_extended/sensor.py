"""Sensors for Syno Extended."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfInformation, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SynoExtendedConfigEntry
from .api import SynoSystemInfo
from .entity import SynoSystemEntity

# Data comes from the coordinators; entities make no requests of their own.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class SynoSystemSensorDescription(SensorEntityDescription):
    """Describes a sensor of the NAS."""

    value_fn: Callable[[SynoSystemInfo], int | str | None]


SYSTEM_SENSORS: tuple[SynoSystemSensorDescription, ...] = (
    SynoSystemSensorDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda info: info.temperature,
    ),
    SynoSystemSensorDescription(
        key="memory",
        translation_key="memory",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.MEBIBYTES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda info: info.ram_mb,
    ),
    SynoSystemSensorDescription(
        key="dsm_version",
        translation_key="dsm_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda info: info.version_string,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SynoExtendedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors of a config entry."""
    coordinator = entry.runtime_data.system_coordinator
    async_add_entities(
        SynoSystemSensor(coordinator, description) for description in SYSTEM_SENSORS
    )


class SynoSystemSensor(SynoSystemEntity, SensorEntity):
    """A sensor of the NAS."""

    entity_description: SynoSystemSensorDescription

    @property
    def native_value(self) -> int | str | None:
        """Return the value from the latest system information."""
        return self.entity_description.value_fn(self.coordinator.data)
