"""Sensors for Syno Extended."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    DOMAIN as SENSOR_DOMAIN,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfDataRate,
    UnitOfInformation,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SynoExtendedConfigEntry
from .api import (
    DOCKER_CONTAINER_STATES,
    DOCKER_PROJECT_STATES,
    DS_TASK_STATES,
    VMM_GUEST_STATES,
    VMM_HOST_STATES,
    VMM_STORAGE_STATES,
    SynoContainer,
    SynoContainerResource,
    SynoDisk,
    SynoNetworkInterface,
    SynoProject,
    SynoStorage,
    SynoSystemInfo,
    SynoUtilization,
    SynoVmGuest,
    SynoVmHost,
    SynoVmStorage,
    SynoVolume,
)
from .const import DOMAIN
from .coordinator import SynoDownloadData, SynoPollCoordinator, SynoVmmCoordinator
from .entity import (
    SynoContainerEntity,
    SynoDownloadEntity,
    SynoPollEntity,
    SynoProjectEntity,
    SynoStorageEntity,
    SynoSystemEntity,
    SynoVmEntity,
    SynoVmmObjectEntity,
    async_add_object_entities,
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


# Calculated from the uptime; the value is kept by the coordinator.
LAST_BOOT = SensorEntityDescription(
    key="last_boot",
    translation_key="last_boot",
    device_class=SensorDeviceClass.TIMESTAMP,
    entity_category=EntityCategory.DIAGNOSTIC,
)


@dataclass(frozen=True, kw_only=True)
class SynoUtilizationSensorDescription(SensorEntityDescription):
    """Describes a sensor of the load of the NAS."""

    value_fn: Callable[[SynoUtilization], float | None]


@dataclass(frozen=True, kw_only=True)
class SynoInterfaceSensorDescription(SensorEntityDescription):
    """Describes a sensor of a network interface."""

    value_fn: Callable[[SynoNetworkInterface], int | None]


RATE = {
    "device_class": SensorDeviceClass.DATA_RATE,
    "native_unit_of_measurement": UnitOfDataRate.BYTES_PER_SECOND,
    "suggested_unit_of_measurement": UnitOfDataRate.MEGABYTES_PER_SECOND,
    "suggested_display_precision": 2,
    "state_class": SensorStateClass.MEASUREMENT,
}


def _network_sensor(
    key: str, value_fn: Callable[[SynoUtilization], int | None]
) -> SynoUtilizationSensorDescription:
    return SynoUtilizationSensorDescription(
        key=key, translation_key=f"utilization_{key}", value_fn=value_fn, **RATE
    )


def _load_sensor(
    key: str, value_fn: Callable[[SynoUtilization], float | None]
) -> SynoUtilizationSensorDescription:
    return SynoUtilizationSensorDescription(
        key=key,
        translation_key=f"utilization_{key}",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=value_fn,
    )


def _memory_sensor(
    key: str, value_fn: Callable[[SynoUtilization], int | None]
) -> SynoUtilizationSensorDescription:
    return SynoUtilizationSensorDescription(
        key=key,
        translation_key=f"utilization_{key}",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.MEBIBYTES,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=value_fn,
    )


UTILIZATION_SENSORS: tuple[SynoUtilizationSensorDescription, ...] = (
    SynoUtilizationSensorDescription(
        key="cpu_load",
        translation_key="utilization_cpu_load",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.cpu_load,
    ),
    SynoUtilizationSensorDescription(
        key="memory_usage",
        translation_key="utilization_memory_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.memory_usage,
    ),
    _network_sensor("network_download", lambda data: data.network_rx),
    _network_sensor("network_upload", lambda data: data.network_tx),
    _load_sensor("load_1min", lambda data: data.load_1min),
    _load_sensor("load_5min", lambda data: data.load_5min),
    _load_sensor("load_15min", lambda data: data.load_15min),
    SynoUtilizationSensorDescription(
        key="swap_usage",
        translation_key="utilization_swap_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.swap_usage,
    ),
    _memory_sensor("memory_available", lambda data: data.memory_available_bytes),
    _memory_sensor("memory_cached", lambda data: data.memory_cached_bytes),
)

INTERFACE_SENSORS: tuple[SynoInterfaceSensorDescription, ...] = (
    SynoInterfaceSensorDescription(
        key="download",
        translation_key="interface_download",
        value_fn=lambda interface: interface.rx,
        **RATE,
    ),
    SynoInterfaceSensorDescription(
        key="upload",
        translation_key="interface_upload",
        value_fn=lambda interface: interface.tx,
        **RATE,
    ),
)


@dataclass(frozen=True, kw_only=True)
class SynoVolumeSensorDescription(SensorEntityDescription):
    """Describes a sensor of a volume."""

    value_fn: Callable[[SynoVolume], float | str | None]


@dataclass(frozen=True, kw_only=True)
class SynoDiskSensorDescription(SensorEntityDescription):
    """Describes a sensor of a drive."""

    value_fn: Callable[[SynoDisk], int | str | None]
    # Only created for a drive that reports the value.
    optional: bool = False


def _volume_size_sensor(
    key: str, value_fn: Callable[[SynoVolume], int | None], **kwargs: object
) -> SynoVolumeSensorDescription:
    return SynoVolumeSensorDescription(
        key=key,
        translation_key=f"volume_{key}",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIBIBYTES,
        suggested_display_precision=1,
        value_fn=value_fn,
        **kwargs,
    )


# The states of volumes and drives are not documented: shown as DSM reports
# them (e.g. "normal"), not as a fixed list.
VOLUME_SENSORS: tuple[SynoVolumeSensorDescription, ...] = (
    SynoVolumeSensorDescription(
        key="status",
        translation_key="volume_status",
        value_fn=lambda volume: _text((volume.status or "",)),
    ),
    _volume_size_sensor(
        "used",
        lambda volume: volume.used_bytes,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    _volume_size_sensor(
        "free",
        lambda volume: (
            None
            if volume.used_bytes is None or volume.size_bytes is None
            else max(volume.size_bytes - volume.used_bytes, 0)
        ),
        state_class=SensorStateClass.MEASUREMENT,
    ),
    _volume_size_sensor(
        "size",
        lambda volume: volume.size_bytes,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SynoVolumeSensorDescription(
        key="usage",
        translation_key="volume_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda volume: (
            None
            if volume.used_bytes is None or not volume.size_bytes
            else round(volume.used_bytes / volume.size_bytes * 100, 1)
        ),
    ),
    SynoVolumeSensorDescription(
        key="file_system",
        translation_key="volume_file_system",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda volume: _text((volume.fs_type or "",)),
    ),
    SynoVolumeSensorDescription(
        key="type",
        translation_key="volume_type",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda volume: _text((volume.device_type or "",)),
    ),
    SynoVolumeSensorDescription(
        key="raid_type",
        translation_key="volume_raid_type",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda volume: _text((volume.raid_type or "",)),
    ),
)

DISK_SENSORS: tuple[SynoDiskSensorDescription, ...] = (
    SynoDiskSensorDescription(
        key="status",
        translation_key="disk_status",
        value_fn=lambda disk: _text((disk.status or "",)),
    ),
    SynoDiskSensorDescription(
        key="smart_status",
        translation_key="disk_smart_status",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda disk: _text((disk.smart_status or "",)),
    ),
    SynoDiskSensorDescription(
        key="temperature",
        translation_key="disk_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda disk: disk.temperature,
    ),
    SynoDiskSensorDescription(
        key="bad_sectors",
        translation_key="disk_bad_sectors",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda disk: disk.bad_sector_count,
        optional=True,
    ),
    SynoDiskSensorDescription(
        key="firmware",
        translation_key="disk_firmware",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda disk: _text((disk.firmware or "",)),
    ),
    SynoDiskSensorDescription(
        key="compatibility",
        translation_key="disk_compatibility",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda disk: _text((disk.compatibility or "",)),
    ),
    SynoDiskSensorDescription(
        key="model",
        translation_key="disk_model",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda disk: _text((disk.model or "",)),
    ),
    SynoDiskSensorDescription(
        key="type",
        translation_key="disk_type",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda disk: _text((disk.disk_type or "",)),
    ),
    SynoDiskSensorDescription(
        key="size",
        translation_key="disk_size",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.TERABYTES,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda disk: disk.size_bytes,
    ),
)


def _percent_used(free: int | None, total: int | None) -> float | None:
    """Return the used share of a resource in percent."""
    if free is None or not total:
        return None
    return round((total - free) / total * 100, 1)


def _text(values: tuple[str, ...]) -> str | None:
    """Return several values as one state, None if there are none.

    A state is limited to 255 characters.
    """
    return ", ".join(dict.fromkeys(values))[:255] or None


@dataclass(frozen=True, kw_only=True)
class SynoVmSensorDescription(SensorEntityDescription):
    """Describes a sensor of a virtual machine."""

    value_fn: Callable[[SynoVmGuest], int | str | None]
    # Only created for a machine that reports the value.
    optional: bool = False


@dataclass(frozen=True, kw_only=True)
class SynoVmHostSensorDescription(SensorEntityDescription):
    """Describes a sensor of a Virtual Machine Manager host."""

    value_fn: Callable[[SynoVmHost], float | str | None]


@dataclass(frozen=True, kw_only=True)
class SynoVmStorageSensorDescription(SensorEntityDescription):
    """Describes a sensor of a Virtual Machine Manager storage."""

    value_fn: Callable[[SynoVmStorage], float | str | None]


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
        key="disk_size",
        translation_key="vm_disk_size",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.MEBIBYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIBIBYTES,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        # All virtual disks of the machine together.
        value_fn=lambda guest: (
            None if guest.vdisk_sizes_mb is None else sum(guest.vdisk_sizes_mb)
        ),
    ),
    SynoVmSensorDescription(
        key="storage",
        translation_key="vm_storage",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda guest: guest.storage_name,
    ),
    SynoVmSensorDescription(
        key="mac_address",
        translation_key="vm_mac_address",
        entity_category=EntityCategory.DIAGNOSTIC,
        # One per virtual network card.
        value_fn=lambda guest: _text(guest.mac_addresses),
    ),
    SynoVmSensorDescription(
        key="network",
        translation_key="vm_network",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda guest: _text(guest.network_names),
    ),
    SynoVmSensorDescription(
        key="description",
        translation_key="vm_description",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda guest: _text((guest.description or "",)),
        optional=True,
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
    SynoVmHostSensorDescription(
        key="memory_usage",
        translation_key="vmm_host_memory_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda host: _percent_used(host.free_ram_mb, host.total_ram_mb),
    ),
    SynoVmHostSensorDescription(
        key="cpu_threads_usage",
        translation_key="vmm_host_cpu_threads_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda host: _percent_used(
            host.free_cpu_threads, host.total_cpu_threads
        ),
    ),
    SynoVmHostSensorDescription(
        key="total_memory",
        translation_key="vmm_host_total_memory",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.MEBIBYTES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda host: host.total_ram_mb,
    ),
    SynoVmHostSensorDescription(
        key="total_cpu_threads",
        translation_key="vmm_host_total_cpu_threads",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda host: host.total_cpu_threads,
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
    SynoVmStorageSensorDescription(
        key="usage",
        translation_key="vmm_storage_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda storage: (
            None
            if storage.used_mb is None or not storage.size_mb
            else round(storage.used_mb / storage.size_mb * 100, 1)
        ),
    ),
    SynoVmStorageSensorDescription(
        key="host",
        translation_key="vmm_storage_host",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda storage: storage.host_name,
    ),
    SynoVmStorageSensorDescription(
        key="volume",
        translation_key="vmm_storage_volume",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda storage: storage.volume_path,
    ),
)


def _task_count(data: SynoDownloadData, *states: str) -> int:
    """Return the number of download tasks in one of the states."""
    return sum(task.status in states for task in data.tasks)


@dataclass(frozen=True, kw_only=True)
class SynoDownloadSensorDescription(SensorEntityDescription):
    """Describes a sensor of Download Station."""

    value_fn: Callable[[SynoDownloadData], int | str | None]


def _speed_sensor(
    key: str, value_fn: Callable[[SynoDownloadData], int | None]
) -> SynoDownloadSensorDescription:
    return SynoDownloadSensorDescription(
        key=key,
        translation_key=f"download_{key}",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.BYTES_PER_SECOND,
        suggested_unit_of_measurement=UnitOfDataRate.MEGABYTES_PER_SECOND,
        suggested_display_precision=2,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=value_fn,
    )


def _task_sensor(
    key: str, value_fn: Callable[[SynoDownloadData], int]
) -> SynoDownloadSensorDescription:
    return SynoDownloadSensorDescription(
        key=key,
        translation_key=f"download_{key}",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=value_fn,
    )


DOWNLOAD_SENSORS: tuple[SynoDownloadSensorDescription, ...] = (
    _speed_sensor("download_speed", lambda data: data.statistic.speed_download),
    _speed_sensor("upload_speed", lambda data: data.statistic.speed_upload),
    _task_sensor("tasks", lambda data: len(data.tasks)),
    # Tasks that are transferring or about to: everything between waiting
    # and finished, without seeding.
    _task_sensor(
        "tasks_active",
        lambda data: _task_count(
            data,
            "waiting",
            "downloading",
            "finishing",
            "hash_checking",
            "filehosting_waiting",
            "extracting",
        ),
    ),
    _task_sensor("tasks_paused", lambda data: _task_count(data, "paused")),
    _task_sensor("tasks_finished", lambda data: _task_count(data, "finished")),
    _task_sensor("tasks_seeding", lambda data: _task_count(data, "seeding")),
    # "error" and every state the guide lists as detail of an erroneous task.
    _task_sensor(
        "tasks_error",
        lambda data: (
            len(data.tasks) - _task_count(data, *(set(DS_TASK_STATES) - {"error"}))
        ),
    ),
    SynoDownloadSensorDescription(
        key="version",
        translation_key="download_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.info.version_string,
    ),
)


@dataclass(frozen=True, kw_only=True)
class SynoContainerSensorDescription(SensorEntityDescription):
    """Describes a sensor of a container.

    ``value_fn`` gets the container and its load; the load is None while the
    container does not run or the NAS did not report it.
    """

    value_fn: Callable[
        [SynoContainer, SynoContainerResource | None], float | str | None
    ]


CONTAINER_SENSORS: tuple[SynoContainerSensorDescription, ...] = (
    SynoContainerSensorDescription(
        key="status",
        translation_key="container_status",
        device_class=SensorDeviceClass.ENUM,
        options=list(DOCKER_CONTAINER_STATES),
        value_fn=lambda container, _: container.status,
    ),
    SynoContainerSensorDescription(
        key="image",
        translation_key="container_image",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda container, _: container.image,
    ),
    SynoContainerSensorDescription(
        key="cpu_usage",
        translation_key="container_cpu_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda _, resource: resource.cpu if resource else None,
    ),
    SynoContainerSensorDescription(
        key="memory_used",
        translation_key="container_memory_used",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.MEBIBYTES,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda _, resource: resource.memory_bytes if resource else None,
    ),
    SynoContainerSensorDescription(
        key="memory_usage",
        translation_key="container_memory_usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda _, resource: resource.memory_percent if resource else None,
    ),
)


@dataclass(frozen=True, kw_only=True)
class SynoProjectSensorDescription(SensorEntityDescription):
    """Describes a sensor of a Compose project."""

    value_fn: Callable[[SynoProject], int | str | None]


PROJECT_SENSORS: tuple[SynoProjectSensorDescription, ...] = (
    SynoProjectSensorDescription(
        key="status",
        translation_key="project_status",
        device_class=SensorDeviceClass.ENUM,
        options=list(DOCKER_PROJECT_STATES),
        value_fn=lambda project: project.status,
    ),
    SynoProjectSensorDescription(
        key="containers",
        translation_key="project_containers",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda project: len(project.container_ids),
    ),
)


def _enum_value[T: (float, str, None)](
    description: SensorEntityDescription, value: T
) -> T | None:
    """Return the value; a state the guide does not list is unknown."""
    if description.options is not None and value not in description.options:
        return None
    return value


def _reported[T: SensorEntity](
    hass: HomeAssistant, entities: Iterable[tuple[T, bool]]
) -> Iterable[T]:
    """Return the sensors without those whose value the NAS does not report.

    Each entity comes with whether it is to be created. One that is left out
    (bad sectors of an SSD, description of a machine without one) is removed
    from the registry if an earlier version or an earlier state created it.
    """
    registry = er.async_get(hass)
    for entity, wanted in entities:
        if wanted:
            yield entity
        elif entity.unique_id and (
            entity_id := registry.async_get_entity_id(
                SENSOR_DOMAIN, DOMAIN, entity.unique_id
            )
        ):
            registry.async_remove(entity_id)


def _disk_sensors(
    hass: HomeAssistant, storage: SynoPollCoordinator[SynoStorage], disk: SynoDisk
) -> Iterable[SynoStorageSensor]:
    """Return the sensors of a drive that reports their values."""
    return _reported(
        hass,
        (
            (
                SynoStorageSensor(storage, "disks", disk, description),
                not description.optional or description.value_fn(disk) is not None,
            )
            for description in DISK_SENSORS
        ),
    )


def _vm_sensors(
    hass: HomeAssistant, vmm: SynoVmmCoordinator, guest: SynoVmGuest
) -> Iterable[SynoVmSensor]:
    """Return the sensors of a virtual machine that reports their values."""
    return _reported(
        hass,
        (
            (
                SynoVmSensor(vmm, guest, description),
                not description.optional or description.value_fn(guest) is not None,
            )
            for description in VM_SENSORS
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
    async_add_entities([SynoLastBootSensor(coordinator, LAST_BOOT)])

    if (utilization := entry.runtime_data.utilization_coordinator) is not None:
        async_add_entities(
            SynoUtilizationSensor(utilization, description)
            for description in UTILIZATION_SENSORS
        )
        entry.async_on_unload(
            async_add_object_entities(
                utilization,
                async_add_entities,
                lambda data: data.interfaces,
                lambda name: (
                    SynoInterfaceSensor(utilization, name, description)
                    for description in INTERFACE_SENSORS
                ),
            )
        )

    if (storage := entry.runtime_data.storage_coordinator) is not None:
        entry.async_on_unload(
            async_add_object_entities(
                storage,
                async_add_entities,
                lambda data: data.volumes,
                lambda volume_id: (
                    SynoStorageSensor(
                        storage, "volumes", storage.data.volumes[volume_id], description
                    )
                    for description in VOLUME_SENSORS
                ),
            )
        )
        entry.async_on_unload(
            async_add_object_entities(
                storage,
                async_add_entities,
                lambda data: data.disks,
                lambda disk_id: _disk_sensors(
                    hass, storage, storage.data.disks[disk_id]
                ),
            )
        )

    if (download := entry.runtime_data.download_coordinator) is not None:
        async_add_entities(
            SynoDownloadSensor(download, description)
            for description in DOWNLOAD_SENSORS
        )

    if (containers := entry.runtime_data.container_coordinator) is not None:
        entry.async_on_unload(
            async_add_object_entities(
                containers,
                async_add_entities,
                lambda data: data.containers,
                lambda name: (
                    SynoContainerSensor(
                        containers, containers.data.containers[name], description
                    )
                    for description in CONTAINER_SENSORS
                ),
            )
        )
        entry.async_on_unload(
            async_add_object_entities(
                containers,
                async_add_entities,
                lambda data: data.projects,
                lambda project_id: (
                    SynoProjectSensor(
                        containers, containers.data.projects[project_id], description
                    )
                    for description in PROJECT_SENSORS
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
            lambda guest_id: _vm_sensors(hass, vmm, vmm.data.guests[guest_id]),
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


class SynoLastBootSensor(SynoSystemEntity, SensorEntity):
    """When the NAS was started."""

    @property
    def native_value(self) -> datetime | None:
        """Return the start calculated from the uptime."""
        return self.coordinator.last_boot


class SynoUtilizationSensor(SynoPollEntity[SynoUtilization], SensorEntity):
    """A sensor of the load of the NAS."""

    entity_description: SynoUtilizationSensorDescription

    @property
    def native_value(self) -> float | None:
        """Return the value from the latest update."""
        if (data := self.coordinator.data) is None:
            return None
        return self.entity_description.value_fn(data)


class SynoInterfaceSensor(SynoPollEntity[SynoUtilization], SensorEntity):
    """A sensor of a network interface."""

    entity_description: SynoInterfaceSensorDescription

    def __init__(
        self,
        coordinator: SynoPollCoordinator[SynoUtilization],
        name: str,
        description: SynoInterfaceSensorDescription,
    ) -> None:
        """Initialize the sensor of the interface with this name."""
        super().__init__(coordinator, description, f"interfaces_{name}", name)
        self._name = name

    @property
    def native_value(self) -> int | None:
        """Return the value from the latest update."""
        if (data := self.coordinator.data) is None or (
            interface := data.interfaces.get(self._name)
        ) is None:
            return None
        return self.entity_description.value_fn(interface)


class SynoStorageSensor(SynoStorageEntity, SensorEntity):
    """A sensor of a volume or drive."""

    entity_description: SynoVolumeSensorDescription | SynoDiskSensorDescription

    @property
    def native_value(self) -> float | str | None:
        """Return the value from the latest update."""
        if (item := self.item) is None:
            return None
        return self.entity_description.value_fn(item)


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
    def native_value(self) -> float | str | None:
        """Return the value from the latest update."""
        if (item := self.item) is None:
            return None
        description = self.entity_description
        return _enum_value(description, description.value_fn(item))


class SynoDownloadSensor(SynoDownloadEntity, SensorEntity):
    """A sensor of Download Station."""

    entity_description: SynoDownloadSensorDescription

    @property
    def native_value(self) -> int | str | None:
        """Return the value from the latest update."""
        if (data := self.coordinator.data) is None:
            return None
        return self.entity_description.value_fn(data)


class SynoContainerSensor(SynoContainerEntity, SensorEntity):
    """A sensor of a container."""

    entity_description: SynoContainerSensorDescription

    @property
    def native_value(self) -> float | str | None:
        """Return the value from the latest update."""
        if (container := self.container) is None:
            return None
        description = self.entity_description
        return _enum_value(
            description,
            description.value_fn(
                container, self.coordinator.data.resources.get(container.name)
            ),
        )


class SynoProjectSensor(SynoProjectEntity, SensorEntity):
    """A sensor of a Compose project."""

    entity_description: SynoProjectSensorDescription

    @property
    def native_value(self) -> int | str | None:
        """Return the value from the latest update."""
        if (project := self.project) is None:
            return None
        description = self.entity_description
        return _enum_value(description, description.value_fn(project))
