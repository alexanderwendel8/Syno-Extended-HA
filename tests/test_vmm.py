"""Tests for the API group Virtual Machine Manager."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock

from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.syno_extended.api import (
    SynoApiError,
    SynoCannotConnect,
    SynoInvalidAuth,
    SynoPermissionDenied,
    SynoVmmError,
)
from custom_components.syno_extended.const import DOMAIN
from custom_components.syno_extended.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import SERIAL, VM_OFF, VM_RUNNING, VMM_HOST, VMM_STORAGE

STATUS = "sensor.ds920_windows_11_status"
POWER = "switch.ds920_windows_11_power"
FORCE_OFF = "button.ds920_windows_11_force_power_off"
AUTOSTART = "select.ds920_windows_11_autostart"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done(wait_background_tasks=True)


def _vm_devices(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, str]:
    """Return name -> identifier of the virtual machine devices."""
    return {
        device.name: next(iter(device.identifiers))[1]
        for device in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
        if device.model == "Virtual machine"
    }


async def test_group_turned_off(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """Without the group nothing is requested and no entity is created."""
    await _setup(hass, config_entry)
    assert config_entry.runtime_data.vmm_coordinator is None
    mock_api["vmm_guests"].assert_not_awaited()
    assert hass.states.get(STATUS) is None
    assert not hass.states.async_entity_ids("switch")
    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diagnostics["vmm_coordinator"] is None


async def test_virtual_machines(
    hass: HomeAssistant, vmm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """Every virtual machine is a device below the NAS with its entities."""
    await _setup(hass, vmm_entry)

    assert _vm_devices(hass, vmm_entry) == {
        "Windows 11": f"{SERIAL}_vm_guest-1",
        "Debian": f"{SERIAL}_vm_guest-2",
    }
    registry = dr.async_get(hass)
    nas, vm = (
        next(
            device
            for device in dr.async_entries_for_config_entry(
                registry, vmm_entry.entry_id
            )
            if device.model == model
        )
        for model in ("DS920+", "Virtual machine")
    )
    assert vm.via_device_id == nas.id
    assert vm.manufacturer == "Synology"

    assert hass.states.get(STATUS).state == "running"
    assert hass.states.get("sensor.ds920_windows_11_virtual_cpus").state == "4"
    assert hass.states.get("sensor.ds920_windows_11_memory").state == "8192"
    assert hass.states.get(AUTOSTART).state == "last_state"
    # Both virtual disks together, shown in GiB.
    assert hass.states.get("sensor.ds920_windows_11_disk_size").state == "150.0"
    assert hass.states.get("sensor.ds920_windows_11_storage").state == "VM Storage 1"
    assert (
        hass.states.get("sensor.ds920_windows_11_mac_address").state
        == "02:11:32:2c:2f:7b, 02:11:32:2c:2f:7c"
    )
    # Both network cards are in the same network.
    assert (
        hass.states.get("sensor.ds920_windows_11_network").state == "Default VM Network"
    )
    assert hass.states.get("sensor.ds920_windows_11_description").state == "Office PC"
    assert hass.states.get(POWER).state == STATE_ON
    assert hass.states.get(FORCE_OFF) is not None

    assert hass.states.get("sensor.ds920_debian_status").state == "shutdown"
    assert hass.states.get("select.ds920_debian_autostart").state == "off"
    for key in ("disk_size", "storage", "mac_address", "network"):
        assert hass.states.get(f"sensor.ds920_debian_{key}").state == STATE_UNKNOWN
    # A machine without a description gets no sensor for it.
    assert hass.states.get("sensor.ds920_debian_description") is None
    assert hass.states.get("switch.ds920_debian_power").state == STATE_OFF
    # Values the NAS does not report are unknown.
    assert hass.states.get("sensor.ds920_debian_memory").state == STATE_UNKNOWN


async def test_registered_entities(
    hass: HomeAssistant, vmm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """A registered entity keeps its ID; a sensor without a value is removed."""
    registry = er.async_get(hass)
    old_status = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{SERIAL}_vm_{VM_RUNNING.id}_status",
        config_entry=vmm_entry,
        suggested_object_id="windows_11_status",
    )
    old_description = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{SERIAL}_vm_{VM_OFF.id}_description",
        config_entry=vmm_entry,
        suggested_object_id="debian_description",
    )
    await _setup(hass, vmm_entry)
    # Registered before the IDs started with the name of the NAS.
    assert old_status.entity_id == "sensor.windows_11_status"
    assert hass.states.get(old_status.entity_id).state == "running"
    assert hass.states.get(STATUS) is None
    assert registry.async_get(old_description.entity_id) is None
    assert hass.states.get(old_description.entity_id) is None


async def test_hosts_and_storages(
    hass: HomeAssistant, vmm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """Hosts and storages are sensors of the NAS, named after the object."""
    await _setup(hass, vmm_entry)
    assert hass.states.get("sensor.ds920_vmm_host_nas_status").state == "running"
    assert hass.states.get("sensor.ds920_vmm_host_nas_free_memory").state == "6656"
    assert hass.states.get("sensor.ds920_vmm_host_nas_free_cpu_threads").state == "6"
    states = {
        key: hass.states.get(f"sensor.ds920_vmm_{key}").state
        for key in (
            "host_nas_memory_usage",
            "host_nas_cpu_threads_usage",
            "host_nas_total_memory",
            "host_nas_total_cpu_threads",
            "storage_vm_storage_1_usage",
            "storage_vm_storage_1_host",
            "storage_vm_storage_1_volume",
        )
    }
    assert states == {
        "host_nas_memory_usage": "59.4",
        "host_nas_cpu_threads_usage": "25.0",
        "host_nas_total_memory": "16384",
        "host_nas_total_cpu_threads": "8",
        "storage_vm_storage_1_usage": "10.7",
        "storage_vm_storage_1_host": "NAS",
        "storage_vm_storage_1_volume": "/volume1",
    }
    status = hass.states.get("sensor.ds920_vmm_storage_vm_storage_1_status")
    assert status.state == "online"
    used = hass.states.get("sensor.ds920_vmm_storage_vm_storage_1_used")
    # Shown in GiB.
    assert round(float(used.state), 1) == round(32276 / 1024, 1)
    assert used.attributes["unit_of_measurement"] == "GiB"

    registry = er.async_get(hass)
    unique_ids = {
        entry.unique_id
        for entry in er.async_entries_for_config_entry(registry, vmm_entry.entry_id)
    }
    assert f"{SERIAL}_vmm_hosts_host-1_status" in unique_ids
    assert f"{SERIAL}_vmm_storages_storage-1_size" in unique_ids

    # A state the guide does not list is shown as unknown, not as an error.
    # A missing host reports neither CPU nor memory: no usage.
    mock_api["vmm_hosts"].return_value = [
        replace(VMM_HOST, status="new_state", free_ram_mb=None, total_cpu_threads=None)
    ]
    # A storage that is gone loses its entities.
    mock_api["vmm_storages"].return_value = []
    await _poll(hass)
    assert hass.states.get("sensor.ds920_vmm_host_nas_status").state == STATE_UNKNOWN
    for key in ("memory_usage", "cpu_threads_usage"):
        state = hass.states.get(f"sensor.ds920_vmm_host_nas_{key}").state
        assert state == STATE_UNKNOWN
    assert hass.states.get("sensor.ds920_vmm_storage_vm_storage_1_status") is None
    assert registry.async_get("sensor.ds920_vmm_storage_vm_storage_1_status") is None

    mock_api["vmm_storages"].return_value = [VMM_STORAGE]
    await _poll(hass)
    assert hass.states.get("sensor.ds920_vmm_storage_vm_storage_1_status") is not None


async def test_power_switch_and_button(
    hass: HomeAssistant, vmm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """The switch powers on and shuts down, the button forces the machine off."""
    await _setup(hass, vmm_entry)

    mock_api["vmm_guests"].return_value = [
        replace(VM_RUNNING, status="shutting_down"),
        VM_OFF,
    ]
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": POWER}, blocking=True
    )
    await hass.async_block_till_done()
    mock_api["vmm_guest_action"].assert_awaited_once_with("guest-1", "shutdown")
    # The new state is fetched right away; shutting down still counts as on.
    assert hass.states.get(STATUS).state == "shutting_down"
    assert hass.states.get(POWER).state == STATE_ON

    # The state is fetched once more a few seconds later, not only at the
    # next interval: the machine has shut down by then.
    mock_api["vmm_guests"].return_value = [
        replace(VM_RUNNING, status="shutdown"),
        VM_OFF,
    ]
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(POWER).state == STATE_OFF

    mock_api["vmm_guests"].return_value = [
        replace(VM_RUNNING, status="shutdown"),
        replace(VM_OFF, status="preparing"),
    ]
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.ds920_debian_power"}, blocking=True
    )
    mock_api["vmm_guest_action"].assert_awaited_with("guest-2", "poweron")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
    await hass.async_block_till_done(wait_background_tasks=True)
    # A machine that is being prepared for its start counts as on.
    assert hass.states.get("switch.ds920_debian_power").state == STATE_ON

    await hass.services.async_call(
        "button", "press", {"entity_id": FORCE_OFF}, blocking=True
    )
    mock_api["vmm_guest_action"].assert_awaited_with("guest-1", "poweroff")


async def test_autostart_select(
    hass: HomeAssistant, vmm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """The autostart setting can be changed."""
    await _setup(hass, vmm_entry)
    state = hass.states.get(AUTOSTART)
    assert state.attributes["options"] == ["off", "last_state", "on"]

    mock_api["vmm_guests"].return_value = [replace(VM_RUNNING, autorun=2), VM_OFF]
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": AUTOSTART, "option": "on"},
        blocking=True,
    )
    await hass.async_block_till_done()
    mock_api["vmm_set_autorun"].assert_awaited_once_with("guest-1", 2)
    assert hass.states.get(AUTOSTART).state == "on"

    mock_api["vmm_set_autorun"].side_effect = SynoVmmError(402)
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": AUTOSTART, "option": "off"},
            blocking=True,
        )
    assert err.value.translation_key == "vmm_unknown"

    # A value the guide does not list is shown as unknown.
    mock_api["vmm_guests"].return_value = [replace(VM_RUNNING, autorun=7), VM_OFF]
    await _poll(hass)
    assert hass.states.get(AUTOSTART).state == STATE_UNKNOWN


@pytest.mark.parametrize(
    ("error", "key", "placeholders"),
    [
        (
            SynoVmmError(903),
            "vmm_insufficient_memory",
            {"name": "Debian", "code": "903"},
        ),
        (SynoVmmError(402), "vmm_unknown", {"name": "Debian", "code": "402"}),
        (SynoCannotConnect("offline"), "vmm_request_failed", {"name": "Debian"}),
    ],
)
async def test_action_errors(
    hass: HomeAssistant,
    vmm_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
    error: Exception,
    key: str,
    placeholders: dict[str, str],
) -> None:
    """A failed action is reported with a translated message."""
    await _setup(hass, vmm_entry)
    mock_api["vmm_guest_action"].side_effect = error
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "switch",
            "turn_on",
            {"entity_id": "switch.ds920_debian_power"},
            blocking=True,
        )
    assert err.value.translation_domain == DOMAIN
    assert err.value.translation_key == key
    assert err.value.translation_placeholders == placeholders


async def test_machines_come_and_go(
    hass: HomeAssistant, vmm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """New machines get entities, deleted ones lose their device, names follow."""
    await _setup(hass, vmm_entry)

    new_vm = replace(VM_OFF, id="guest-3", name="Home Assistant OS")
    mock_api["vmm_guests"].return_value = [
        replace(VM_RUNNING, name="Windows 12"),
        new_vm,
    ]
    await _poll(hass)

    assert _vm_devices(hass, vmm_entry) == {
        "Windows 12": f"{SERIAL}_vm_guest-1",
        "Home Assistant OS": f"{SERIAL}_vm_guest-3",
    }
    assert hass.states.get("sensor.ds920_home_assistant_os_status").state == "shutdown"
    assert hass.states.get("sensor.ds920_debian_status") is None
    # The entity ID of a renamed machine stays.
    assert hass.states.get(STATUS).state == "running"

    # A deleted machine that comes back gets its entities again.
    mock_api["vmm_guests"].return_value = [VM_RUNNING, VM_OFF]
    await _poll(hass)
    assert hass.states.get("sensor.ds920_debian_status").state == "shutdown"


async def test_update_errors(
    hass: HomeAssistant,
    vmm_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Failed updates make the entities unavailable; devices are kept."""
    await _setup(hass, vmm_entry)
    mock_api["vmm_guests"].side_effect = SynoApiError("busy")
    await _poll(hass)
    assert hass.states.get(STATUS).state == STATE_UNAVAILABLE
    assert hass.states.get(POWER).state == STATE_UNAVAILABLE
    assert len(_vm_devices(hass, vmm_entry)) == 2
    # The NAS itself is not affected.
    assert hass.states.get("sensor.ds920_temperature").state == "41"

    # Only the refused list is affected: hosts and storages are still read.
    host_entities = [
        state for state in hass.states.async_all("sensor") if "host" in state.entity_id
    ]
    assert host_entities
    assert all(state.state != STATE_UNAVAILABLE for state in host_entities)
    diagnostics = await async_get_config_entry_diagnostics(hass, vmm_entry)
    assert diagnostics["vmm_coordinator"]["last_update_success"] is True
    assert diagnostics["vmm_coordinator"]["failed"] == {"guests": "busy"}
    assert "list of guests failed: busy" in caplog.text
    # Logged once, not at every update.
    caplog.clear()
    await _poll(hass)
    assert "list of guests failed" not in caplog.text

    # The list works again.
    mock_api["vmm_guests"].side_effect = None
    await _poll(hass)
    assert hass.states.get(STATUS).state == "running"

    # All three lists refused: the update fails.
    for key in ("vmm_guests", "vmm_hosts", "vmm_storages"):
        mock_api[key].side_effect = SynoApiError("failed")
    caplog.clear()
    await _poll(hass)
    assert hass.states.get(STATUS).state == STATE_UNAVAILABLE
    diagnostics = await async_get_config_entry_diagnostics(hass, vmm_entry)
    assert diagnostics["vmm_coordinator"]["last_update_success"] is False
    assert caplog.text.count("list of hosts failed") == 1
    # Also logged once if every update fails completely.
    caplog.clear()
    await _poll(hass)
    assert "list of" not in caplog.text
    for key in ("vmm_hosts", "vmm_storages"):
        mock_api[key].side_effect = None

    # Missing permission for the package: a failure, no new login.
    mock_api["vmm_guests"].side_effect = SynoPermissionDenied()
    await _poll(hass)
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert vmm_entry.runtime_data.vmm_coordinator.data.failed.keys() == {"guests"}

    mock_api["vmm_guests"].side_effect = SynoInvalidAuth("invalid_auth")
    await _poll(hass)
    assert any(
        flow["context"]["source"] == SOURCE_REAUTH
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    )


async def test_setup_without_vmm_data(
    hass: HomeAssistant, vmm_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """The setup works if the first request fails; entities follow later."""
    mock_api["vmm_guests"].side_effect = SynoCannotConnect("offline")
    await _setup(hass, vmm_entry)
    assert hass.states.get("sensor.ds920_temperature").state == "41"
    assert hass.states.get(STATUS) is None
    diagnostics = await async_get_config_entry_diagnostics(hass, vmm_entry)
    assert diagnostics["vmm_coordinator"] == {
        "last_update_success": False,
        "guest_states": None,
        "host_count": None,
        "storage_count": None,
        "failed": None,
    }

    mock_api["vmm_guests"].side_effect = None
    await _poll(hass)
    assert hass.states.get(STATUS).state == "running"
    diagnostics = await async_get_config_entry_diagnostics(hass, vmm_entry)
    assert diagnostics["vmm_coordinator"] == {
        "last_update_success": True,
        "guest_states": ["running", "shutdown"],
        "host_count": 1,
        "storage_count": 1,
        "failed": {},
    }
    # Names of virtual machines are not part of the diagnostics.
    assert "Windows" not in str(diagnostics)
