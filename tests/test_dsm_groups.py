"""Tests for the API groups of DSM itself: utilization, storage, DSM update."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock

from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.syno_extended.api import (
    SynoApiError,
    SynoDsmUpdate,
    SynoInvalidAuth,
    SynoPermissionDenied,
    SynoStorage,
    SynoUtilization,
)
from custom_components.syno_extended.const import DOMAIN
from custom_components.syno_extended.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import DISK, SERIAL, STORAGE, SYSTEM_INFO, VOLUME

CPU = "sensor.ds920_cpu_load"
UPDATE = "update.ds920_dsm_update"
VOLUME_STATUS = "sensor.ds920_volume_1_status"
DISK_TEMPERATURE = "sensor.ds920_drive_1_temperature"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _poll(hass: HomeAssistant, seconds: int = 61) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_groups_turned_off(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """Without the groups nothing is requested and no entity is created."""
    await _setup(hass, config_entry)
    for key in ("utilization", "storage", "dsm_update"):
        mock_api[key].assert_not_awaited()
    for entity_id in (CPU, UPDATE, VOLUME_STATUS):
        assert hass.states.get(entity_id) is None
    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)
    for key in ("utilization_coordinator", "storage_coordinator", "update_coordinator"):
        assert diagnostics[key] is None


async def test_utilization(
    hass: HomeAssistant, dsm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """The load of the NAS is shown as sensors of the NAS device."""
    await _setup(hass, dsm_entry)
    assert hass.states.get(CPU).state == "12"
    assert hass.states.get("sensor.ds920_memory_usage").state == "41"
    assert hass.states.get("sensor.ds920_network_download").state == "3.0"
    assert hass.states.get("sensor.ds920_network_upload").state == "0.4"
    assert hass.states.get("sensor.ds920_load_average_1_min").state == "0.55"
    assert hass.states.get("sensor.ds920_load_average_15_min").state == "1.25"
    assert hass.states.get("sensor.ds920_swap_usage").state == "3"
    assert hass.states.get("sensor.ds920_memory_available").state == "2048.0"
    assert hass.states.get("sensor.ds920_memory_cached").state == "1024.0"
    # Each network interface on its own.
    assert hass.states.get("sensor.ds920_network_eth0_download").state == "2.0"
    assert hass.states.get("sensor.ds920_network_eth0_upload").state == "0.3"
    assert (
        er.async_get(hass).async_get("sensor.ds920_network_eth0_upload").unique_id
        == f"{SERIAL}_utilization_interfaces_eth0_upload"
    )
    registry = er.async_get(hass)
    assert registry.async_get(CPU).unique_id == f"{SERIAL}_utilization_cpu_load"

    # An interface that is no longer reported loses its entities.
    mock_api["utilization"].return_value = SynoUtilization()
    await _poll(hass)
    assert hass.states.get(CPU).state == STATE_UNKNOWN
    assert hass.states.get("sensor.ds920_network_eth0_download") is None

    # A missing permission does not ask for a new login.
    mock_api["utilization"].side_effect = SynoPermissionDenied("denied")
    await _poll(hass)
    assert hass.states.get(CPU).state == STATE_UNAVAILABLE
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    mock_api["utilization"].side_effect = SynoApiError("broken")
    await _poll(hass)
    assert hass.states.get(CPU).state == STATE_UNAVAILABLE

    mock_api["utilization"].side_effect = SynoInvalidAuth("expired")
    await _poll(hass)
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_utilization_fails_at_setup(
    hass: HomeAssistant, dsm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """A group the NAS refuses does not block the setup."""
    mock_api["utilization"].side_effect = SynoPermissionDenied("denied")
    await _setup(hass, dsm_entry)
    assert hass.states.get(CPU).state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.ds920_temperature").state == "41"
    assert hass.states.get(VOLUME_STATUS).state == "normal"


async def test_storage(
    hass: HomeAssistant, dsm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """Volumes and drives are sensors of the NAS device named after them."""
    await _setup(hass, dsm_entry)
    assert hass.states.get(VOLUME_STATUS).state == "normal"
    assert hass.states.get("sensor.ds920_volume_1_used").state == "1024.0"
    assert hass.states.get("sensor.ds920_volume_1_free").state == "3072.0"
    assert hass.states.get("sensor.ds920_volume_1_size").state == "4096.0"
    assert hass.states.get("sensor.ds920_volume_1_usage").state == "25.0"
    assert hass.states.get("sensor.ds920_drive_1_status").state == "normal"
    assert hass.states.get("sensor.ds920_drive_1_smart_status").state == "normal"
    assert hass.states.get(DISK_TEMPERATURE).state == "35"
    assert hass.states.get("sensor.ds920_volume_1_file_system").state == "btrfs"
    assert hass.states.get("sensor.ds920_volume_1_type").state == "basic"
    assert hass.states.get("sensor.ds920_drive_1_model").state == "WD100EFAX"
    assert hass.states.get("sensor.ds920_drive_1_type").state == "SATA"
    assert hass.states.get("sensor.ds920_drive_1_size").state == "10.0"
    assert hass.states.get("sensor.ds920_volume_1_raid_type").state == "single"
    assert hass.states.get("sensor.ds920_drive_1_bad_sectors").state == "2"
    assert hass.states.get("sensor.ds920_drive_1_firmware").state == "SC60"
    assert hass.states.get("sensor.ds920_drive_1_compatibility").state == "support"
    assert hass.states.get("binary_sensor.ds920_volume_1_read_only").state == STATE_OFF
    assert hass.states.get("binary_sensor.ds920_volume_1_encrypted").state == STATE_OFF
    assert hass.states.get("binary_sensor.ds920_drive_1_ssd").state == STATE_OFF
    bad_sectors = "binary_sensor.ds920_drive_1_bad_sectors_above_threshold"
    assert hass.states.get(bad_sectors).state == STATE_OFF
    assert (
        hass.states.get(
            "binary_sensor.ds920_drive_1_remaining_life_below_threshold"
        ).state
        == STATE_ON
    )
    registry = er.async_get(hass)
    assert (
        registry.async_get(VOLUME_STATUS).unique_id
        == f"{SERIAL}_storage_volumes_volume_1_status"
    )
    assert (
        registry.async_get(DISK_TEMPERATURE).unique_id
        == f"{SERIAL}_storage_disks_sda_temperature"
    )

    # Polled every five minutes at most.
    await _poll(hass)
    assert mock_api["storage"].await_count == 1

    # Values the NAS does not report are unknown; a removed drive loses its
    # entities.
    mock_api["storage"].return_value = SynoStorage(
        volumes={VOLUME.id: replace(VOLUME, status=None, size_bytes=0)}, disks={}
    )
    await _poll(hass, 301)
    assert hass.states.get(VOLUME_STATUS).state == STATE_UNKNOWN
    assert hass.states.get("sensor.ds920_volume_1_usage").state == STATE_UNKNOWN
    assert hass.states.get("sensor.ds920_volume_1_free").state == "0.0"
    assert hass.states.get(DISK_TEMPERATURE) is None
    assert hass.states.get(bad_sectors) is None
    assert registry.async_get(DISK_TEMPERATURE) is None

    # Names of volumes and drives are not part of the diagnostics.
    mock_api["storage"].return_value = STORAGE
    await _poll(hass, 602)
    diagnostics = await async_get_config_entry_diagnostics(hass, dsm_entry)
    assert diagnostics["storage_coordinator"] == {
        "last_update_success": True,
        "volume_states": ["normal"],
        "disk_states": ["normal"],
        "field_types": {
            "volumes": {"id": "str"},
            "disks": {"id": "str", "temp": "int"},
        },
    }
    assert diagnostics["utilization_coordinator"] == {
        "last_update_success": True,
        "cpu_load": 12,
        "memory_usage": 41,
    }
    assert diagnostics["update_coordinator"] == {
        "last_update_success": True,
        "available": True,
    }
    assert DISK.name not in str(diagnostics)


async def test_storage_fails_at_setup(
    hass: HomeAssistant, dsm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """Without data there are no entities yet; they follow with the data."""
    mock_api["storage"].side_effect = SynoApiError("broken")
    mock_api["dsm_update"].side_effect = SynoApiError("broken")
    await _setup(hass, dsm_entry)
    assert hass.states.get(VOLUME_STATUS) is None
    assert hass.states.get(UPDATE).state == STATE_UNAVAILABLE
    diagnostics = await async_get_config_entry_diagnostics(hass, dsm_entry)
    assert diagnostics["storage_coordinator"] == {"last_update_success": False}
    assert diagnostics["update_coordinator"] == {
        "last_update_success": False,
        "available": None,
    }

    mock_api["storage"].side_effect = None
    await _poll(hass, 301)
    assert hass.states.get(VOLUME_STATUS).state == "normal"


async def test_dsm_update(
    hass: HomeAssistant, dsm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """The update entity compares the installed version with the one found."""
    await _setup(hass, dsm_entry)
    state = hass.states.get(UPDATE)
    assert state.state == STATE_ON
    assert state.attributes["installed_version"] == SYSTEM_INFO.version_string
    assert state.attributes["latest_version"] == "DSM 7.3-81180"
    # Installed in DSM, not from Home Assistant.
    assert state.attributes["supported_features"] == 0
    assert state.attributes["reboot"] == "now"
    assert er.async_get(hass).async_get(UPDATE).unique_id == f"{SERIAL}_dsm_update_dsm"

    # Searched for once an hour at most.
    await _poll(hass)
    assert mock_api["dsm_update"].await_count == 1

    # After the update DSM finds nothing and reports the new version.
    mock_api["dsm_update"].return_value = SynoDsmUpdate(available=False)
    mock_api["system_info"].return_value = replace(
        SYSTEM_INFO, version_string="DSM 7.3-81180"
    )
    await _poll(hass, 3601)
    state = hass.states.get(UPDATE)
    assert state.state == STATE_OFF
    assert state.attributes["installed_version"] == "DSM 7.3-81180"
    assert state.attributes["latest_version"] == "DSM 7.3-81180"
    assert "reboot" not in state.attributes


async def test_bad_sectors_of_ssd(
    hass: HomeAssistant, dsm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """A drive without the counter gets no sensor; an old one is removed."""
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{SERIAL}_storage_disks_sda_bad_sectors",
        config_entry=dsm_entry,
    )
    mock_api["storage"].return_value = replace(
        STORAGE, disks={DISK.id: replace(DISK, bad_sector_count=None)}
    )
    await _setup(hass, dsm_entry)
    assert registry.async_get(old.entity_id) is None
    assert hass.states.get(old.entity_id) is None
    assert hass.states.get("sensor.ds920_drive_1_bad_sectors") is None
    assert hass.states.get("sensor.ds920_drive_1_status").state == "normal"


async def test_binary_sensor_of_unreported_field(
    hass: HomeAssistant, dsm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """A field the NAS does not report gets no entity; an old one is removed."""
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "binary_sensor",
        DOMAIN,
        f"{SERIAL}_storage_disks_sda_bad_sectors",
        config_entry=dsm_entry,
    )
    mock_api["storage"].return_value = replace(
        STORAGE,
        volumes={VOLUME.id: replace(VOLUME, is_writable=False, is_encrypted=None)},
        disks={DISK.id: replace(DISK, bad_sectors_exceeded=None)},
    )
    await _setup(hass, dsm_entry)
    assert registry.async_get(old.entity_id) is None
    assert hass.states.get(old.entity_id) is None
    assert hass.states.get("binary_sensor.ds920_volume_1_encrypted") is None
    assert hass.states.get("binary_sensor.ds920_volume_1_read_only").state == STATE_ON
    assert (
        hass.states.get(
            "binary_sensor.ds920_drive_1_remaining_life_below_threshold"
        ).state
        == STATE_ON
    )
