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
from .api import (
    VMM_GUEST_STATES,
    VMM_HOST_STATES,
    VMM_STORAGE_STATES,
    SynoSystemInfo,
    SynoVmGuest,
    SynoVmHost,
    SynoVmStorage,
)
from .entity import (
    SynoSystemEntity,
    SynoVmEntity,
    SynoVmmObjectEntity,
    async_add_vmm_entities,
)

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


# Values of <guest>.autorun (Virtual Machine Manager API Guide).
VM_AUTOSTART = {0: "off", 1: "last_state", 2: "on"}


@dataclass(frozen=True, kw_only=True)
class SynoVmSensorDescription(SensorEntityDescription):
    """Describes a sensor of a virtual machine."""

    value_fn: Callable[[SynoVmGuest], int | str | None]


@dataclass(frozen=True, kw_only=True)
class SynoVmHostSensorDescription(SensorEntityDescription):
    """Describes a sensor of a Virtual Machine Manager host."""

    value_fn: Callable[[SynoVmHost], int | str | None]


@dataclass(frozen=True, kw_only=True)
class SynoVmStorageSensorDescription(SensorEntityDescription):
    """Describes a sensor of a Virtual Machine Manager storage."""

    value_fn: Callable[[SynoVmStorage], int | str | None]


VM_SENSORS: tuple[SynoVmSensorDescription, ...] = (
    SynoVmSensorDescription(
        key="status",
        translation_key="vm_status",
        device_class=SensorDeviceClass.ENUM,
        options=list(VMM_GUEST_STATES),
        value_fn=lambda guest: guest.status,
    ),
    SynoVmSensorDescription(
        key="vcpus",
        translation_key="vm_vcpus",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda guest: guest.vcpu_num,
    ),
    SynoVmSensorDescription(
        key="memory",
        translation_key="vm_memory",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.MEBIBYTES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda guest: guest.vram_mb,
    ),
    SynoVmSensorDescription(
        key="autostart",
        translation_key="vm_autostart",
        device_class=SensorDeviceClass.ENUM,
        options=list(VM_AUTOSTART.values()),
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda guest: VM_AUTOSTART.get(guest.autorun),
    ),
)

VMM_HOST_SENSORS: tuple[SynoVmHostSensorDescription, ...] = (
    SynoVmHostSensorDescription(
        key="status",
        translation_key="vmm_host_status",
        device_class=SensorDeviceClass.ENUM,
        options=list(VMM_HOST_STATES),
        value_fn=lambda host: host.status,
    ),
    SynoVmHostSensorDescription(
        key="free_memory",
        translation_key="vmm_host_free_memory",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.MEBIBYTES,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda host: host.free_ram_mb,
    ),
    SynoVmHostSensorDescription(
        key="free_cpu_threads",
        translation_key="vmm_host_free_cpu_threads",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda host: host.free_cpu_threads,
    ),
)

VMM_STORAGE_SENSORS: tuple[SynoVmStorageSensorDescription, ...] = (
    SynoVmStorageSensorDescription(
        key="status",
        translation_key="vmm_storage_status",
        device_class=SensorDeviceClass.ENUM,
        options=list(VMM_STORAGE_STATES),
        value_fn=lambda storage: storage.status,
    ),
    SynoVmStorageSensorDescription(
        key="used",
        translation_key="vmm_storage_used",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.MEBIBYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIBIBYTES,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda storage: storage.used_mb,
    ),
    SynoVmStorageSensorDescription(
        key="size",
        translation_key="vmm_storage_size",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.MEBIBYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIBIBYTES,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda storage: storage.size_mb,
    ),
)


def _enum_value(description: SensorEntityDescription, value: int | str | None):
    """Return the value; a state the guide does not list is unknown."""
    if description.options is not None and value not in description.options:
        return None
    return value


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

    if (vmm := entry.runtime_data.vmm_coordinator) is None:
        return
    entry.async_on_unload(
        async_add_vmm_entities(
            vmm,
            async_add_entities,
            lambda data: data.guests,
            lambda guest_id: (
                SynoVmSensor(vmm, vmm.data.guests[guest_id], description)
                for description in VM_SENSORS
            ),
        )
    )
    entry.async_on_unload(
        async_add_vmm_entities(
            vmm,
            async_add_entities,
            lambda data: data.hosts,
            lambda host_id: (
                SynoVmmObjectSensor(vmm, "hosts", vmm.data.hosts[host_id], description)
                for description in VMM_HOST_SENSORS
            ),
        )
    )
    entry.async_on_unload(
        async_add_vmm_entities(
            vmm,
            async_add_entities,
            lambda data: data.storages,
            lambda storage_id: (
                SynoVmmObjectSensor(
                    vmm, "storages", vmm.data.storages[storage_id], description
                )
                for description in VMM_STORAGE_SENSORS
            ),
        )
    )


class SynoSystemSensor(SynoSystemEntity, SensorEntity):
    """A sensor of the NAS."""

    entity_description: SynoSystemSensorDescription

    @property
    def native_value(self) -> int | str | None:
        """Return the value from the latest system information."""
        return self.entity_description.value_fn(self.coordinator.data)


class SynoVmSensor(SynoVmEntity, SensorEntity):
    """A sensor of a virtual machine."""

    entity_description: SynoVmSensorDescription

    @property
    def native_value(self) -> int | str | None:
        """Return the value from the latest update."""
        if (guest := self.guest) is None:
            return None
        description = self.entity_description
        return _enum_value(description, description.value_fn(guest))


class SynoVmmObjectSensor(SynoVmmObjectEntity, SensorEntity):
    """A sensor of a host or storage of Virtual Machine Manager."""

    entity_description: SynoVmHostSensorDescription | SynoVmStorageSensorDescription

    @property
    def native_value(self) -> int | str | None:
        """Return the value from the latest update."""
        if (item := self.item) is None:
            return None
        description = self.entity_description
        return _enum_value(description, description.value_fn(item))
