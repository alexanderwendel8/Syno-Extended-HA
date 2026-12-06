"""Diagnostics support for Syno Extended."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import (
    CONF_DEVICE_ID,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_USERNAME,
)
from homeassistant.core import HomeAssistant

from . import SynoExtendedConfigEntry

# Never expose credentials, the device ID (replaces the 2-factor code), the
# host or the serial number (unique ID of the entry) in downloaded diagnostics.
TO_REDACT = {
    CONF_DEVICE_ID,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_USERNAME,
    "unique_id",
    "title",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SynoExtendedConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data.system_coordinator
    info = coordinator.data
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "api_groups": sorted(entry.runtime_data.api_groups),
        # Only counts and states: names of virtual machines can be personal.
        "vmm_coordinator": (
            None
            if (vmm := entry.runtime_data.vmm_coordinator) is None
            else {
                "last_update_success": vmm.last_update_success,
                "guest_states": sorted(
                    guest.status for guest in vmm.data.guests.values()
                )
                if vmm.data
                else None,
                "host_count": len(vmm.data.hosts) if vmm.data else None,
                "storage_count": len(vmm.data.storages) if vmm.data else None,
                # API name and error code of the lists the NAS refused.
                "failed": vmm.data.failed if vmm.data else None,
            }
        ),
        # Only counts and states: titles of download tasks can be personal.
        "download_coordinator": (
            None
            if (download := entry.runtime_data.download_coordinator) is None
            else {
                "last_update_success": download.last_update_success,
                **(
                    {}
                    if download.data is None
                    else {
                        "version_string": download.data.info.version_string,
                        "is_manager": download.data.info.is_manager,
                        "schedule_enabled": download.data.schedule_enabled,
                        "task_states": sorted(
                            task.status for task in download.data.tasks
                        ),
                    }
                ),
            }
        ),
        # Only states: names and images of containers can be personal.
        "container_coordinator": (
            None
            if (containers := entry.runtime_data.container_coordinator) is None
            else {
                "last_update_success": containers.last_update_success,
                **(
                    {}
                    if containers.data is None
                    else {
                        "container_states": sorted(
                            container.status
                            for container in containers.data.containers.values()
                        ),
                        "resource_count": len(containers.data.resources),
                        "project_states": sorted(
                            project.status
                            for project in containers.data.projects.values()
                        ),
                        "containers_in_projects": len(
                            containers.data.container_projects
                        ),
                    }
                ),
            }
        ),
        "utilization_coordinator": (
            None
            if (utilization := entry.runtime_data.utilization_coordinator) is None
            else {
                "last_update_success": utilization.last_update_success,
                "cpu_load": utilization.data.cpu_load if utilization.data else None,
                "memory_usage": (
                    utilization.data.memory_usage if utilization.data else None
                ),
            }
        ),
        # Only states: no names of volumes and drives.
        "storage_coordinator": (
            None
            if (storage := entry.runtime_data.storage_coordinator) is None
            else {
                "last_update_success": storage.last_update_success,
                **(
                    {}
                    if storage.data is None
                    else {
                        "volume_states": sorted(
                            str(volume.status)
                            for volume in storage.data.volumes.values()
                        ),
                        "disk_states": sorted(
                            str(disk.status) for disk in storage.data.disks.values()
                        ),
                        # Names and value types of the reported fields.
                        "field_types": storage.data.field_types,
                    }
                ),
            }
        ),
        "update_coordinator": (
            None
            if (update := entry.runtime_data.update_coordinator) is None
            else {
                "last_update_success": update.last_update_success,
                "available": update.data.available if update.data else None,
            }
        ),
        "system_coordinator": {
            "last_update_success": coordinator.last_update_success,
            "model": info.model,
            "version_string": info.version_string,
            "temperature": info.temperature,
            "ram_mb": info.ram_mb,
            "uptime": info.uptime,
            "temperature_warn": info.temperature_warn,
        },
    }
