"""The Syno Extended integration."""

from __future__ import annotations

from dataclasses import dataclass
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_SCAN_INTERVAL, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    issue_registry as ir,
)
from homeassistant.helpers.typing import ConfigType

from .api import (
    SynoApiClient,
    SynoApiError,
    SynoDsmUpdate,
    SynoInvalidAuth,
    SynoStorage,
    SynoUtilization,
    async_create_api_client,
)
from .const import (
    API_GROUPS,
    CONF_API_GROUPS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    GROUP_CONTAINER_MANAGER,
    GROUP_DOWNLOAD_STATION,
    GROUP_DSM_UPDATE,
    GROUP_STORAGE,
    GROUP_UTILIZATION,
    GROUP_VIRTUAL_MACHINE_MANAGER,
)
from .coordinator import (
    DSM_UPDATE_MIN_INTERVAL,
    STORAGE_MIN_INTERVAL,
    SynoContainerCoordinator,
    SynoDownloadCoordinator,
    SynoPollCoordinator,
    SynoSystemCoordinator,
    SynoVmmCoordinator,
    download_permission_issue_id,
)
from .entity import nas_device_attributes
from .services import async_setup_services

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.UPDATE,
]


@dataclass(slots=True)
class SynoRuntimeData:
    """Data kept in memory while the config entry is loaded."""

    client: SynoApiClient
    system_coordinator: SynoSystemCoordinator
    # API groups the user turned on (keys of const.API_GROUPS). Platforms only
    # create entities and coordinators only poll for groups in this set.
    api_groups: frozenset[str]
    # None if the group "virtual_machine_manager" is turned off.
    vmm_coordinator: SynoVmmCoordinator | None = None
    # None if the group "download_station" is turned off.
    download_coordinator: SynoDownloadCoordinator | None = None
    # None if the group "container_manager" is turned off.
    container_coordinator: SynoContainerCoordinator | None = None
    # None if the group "utilization" is turned off.
    utilization_coordinator: SynoPollCoordinator[SynoUtilization] | None = None
    # None if the group "storage" is turned off.
    storage_coordinator: SynoPollCoordinator[SynoStorage] | None = None
    # None if the group "dsm_update" is turned off.
    update_coordinator: SynoPollCoordinator[SynoDsmUpdate] | None = None


type SynoExtendedConfigEntry = ConfigEntry[SynoRuntimeData]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions; they exist independently of config entries."""
    async_setup_services(hass)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: SynoExtendedConfigEntry
) -> bool:
    """Set up Syno Extended from a config entry."""
    client = async_create_api_client(hass, entry.data)

    try:
        await client.async_login()
    except SynoInvalidAuth as err:
        # Triggers the reauth flow in the UI.
        raise ConfigEntryAuthFailed(str(err)) from err
    except SynoApiError as err:
        # Includes SynoCannotConnect. Home Assistant retries the setup automatically.
        raise ConfigEntryNotReady(
            f"Cannot connect to {entry.data[CONF_HOST]}: {err}"
        ) from err

    interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    system_coordinator = SynoSystemCoordinator(hass, entry, client, interval)
    try:
        await system_coordinator.async_config_entry_first_refresh()
    except BaseException:
        await _async_logout(client)
        raise

    # Register the NAS first, virtual machines reference it as parent.
    info = system_coordinator.data
    nas_device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, **nas_device_attributes(info, entry.title)
    )

    # Groups this version no longer knows are ignored.
    api_groups = frozenset(entry.data.get(CONF_API_GROUPS, ())) & set(API_GROUPS)
    vmm_coordinator: SynoVmmCoordinator | None = None
    if GROUP_VIRTUAL_MACHINE_MANAGER in api_groups:
        vmm_coordinator = SynoVmmCoordinator(
            hass, entry, client, info.serial, nas_device.id, interval
        )
        # Not required for the setup: a failure is logged and retried at the
        # next interval, the entities are added once the data has arrived.
        await vmm_coordinator.async_refresh()
    download_coordinator: SynoDownloadCoordinator | None = None
    if GROUP_DOWNLOAD_STATION in api_groups:
        download_coordinator = SynoDownloadCoordinator(
            hass, entry, client, info.serial, interval
        )
        # Not required for the setup either.
        await download_coordinator.async_refresh()
    container_coordinator: SynoContainerCoordinator | None = None
    if GROUP_CONTAINER_MANAGER in api_groups:
        container_coordinator = SynoContainerCoordinator(
            hass, entry, client, info.serial, nas_device.id, interval
        )
        # Not required for the setup either.
        await container_coordinator.async_refresh()
    # The groups of DSM itself; not required for the setup either.
    utilization_coordinator: SynoPollCoordinator[SynoUtilization] | None = None
    if GROUP_UTILIZATION in api_groups:
        utilization_coordinator = SynoPollCoordinator(
            hass,
            entry,
            info.serial,
            interval,
            GROUP_UTILIZATION,
            client.async_get_utilization,
        )
        await utilization_coordinator.async_refresh()
    storage_coordinator: SynoPollCoordinator[SynoStorage] | None = None
    if GROUP_STORAGE in api_groups:
        storage_coordinator = SynoPollCoordinator(
            hass,
            entry,
            info.serial,
            max(interval, STORAGE_MIN_INTERVAL),
            GROUP_STORAGE,
            client.async_get_storage,
        )
        await storage_coordinator.async_refresh()
    update_coordinator: SynoPollCoordinator[SynoDsmUpdate] | None = None
    if GROUP_DSM_UPDATE in api_groups:
        update_coordinator = SynoPollCoordinator(
            hass,
            entry,
            info.serial,
            max(interval, DSM_UPDATE_MIN_INTERVAL),
            GROUP_DSM_UPDATE,
            client.async_get_dsm_update,
        )
        await update_coordinator.async_refresh()

    entry.runtime_data = SynoRuntimeData(
        client=client,
        system_coordinator=system_coordinator,
        api_groups=api_groups,
        vmm_coordinator=vmm_coordinator,
        download_coordinator=download_coordinator,
        container_coordinator=container_coordinator,
        utilization_coordinator=utilization_coordinator,
        storage_coordinator=storage_coordinator,
        update_coordinator=update_coordinator,
    )

    # No update listener: the options flow (OptionsFlowWithReload) and the
    # reconfigure and reauth flows (async_update_reload_and_abort) reload the
    # entry themselves.
    # Home Assistant only applies device_info when an entity is added. Keep
    # the DSM version of the NAS up to date afterwards.
    entry.async_on_unload(
        system_coordinator.async_add_listener(
            lambda: _async_update_device_registry(hass, entry, system_coordinator)
        )
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _async_get_registry_device(
    registry: dr.DeviceRegistry, entry_id: str, identifier: tuple[str, str]
) -> dr.DeviceEntry | None:
    """Look up a device of the config entry by identifier.

    Home Assistant 2026.11 deprecated async_get_device (identifiers are no longer
    unique across config entries) in favor of async_get_device_by_identifier.
    """
    if hasattr(registry, "async_get_device_by_identifier"):
        return registry.async_get_device_by_identifier(identifier, entry_id)
    return registry.async_get_device(identifiers={identifier})


@callback
def _async_update_device_registry(
    hass: HomeAssistant,
    entry: SynoExtendedConfigEntry,
    coordinator: SynoSystemCoordinator,
) -> None:
    """Write a changed DSM version of the NAS to the device registry."""
    registry = dr.async_get(hass)
    info = coordinator.data
    device_entry = _async_get_registry_device(
        registry, entry.entry_id, (DOMAIN, info.serial)
    )
    if device_entry is None or not info.version_string:
        return
    if device_entry.sw_version != info.version_string:
        registry.async_update_device(device_entry.id, sw_version=info.version_string)


async def _async_logout(client: SynoApiClient) -> None:
    """Close the DSM session; a failure only leaves it to expire."""
    try:
        await client.async_logout()
    except SynoApiError as err:
        _LOGGER.debug("Logout failed: %s", err)


async def async_unload_entry(
    hass: HomeAssistant, entry: SynoExtendedConfigEntry
) -> bool:
    """Unload a config entry and close the DSM session."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        # Raised again at the next setup if the permission is still missing.
        ir.async_delete_issue(hass, DOMAIN, download_permission_issue_id(entry))
        await _async_logout(entry.runtime_data.client)
    return unloaded
