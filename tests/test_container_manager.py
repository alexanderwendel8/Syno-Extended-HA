"""Tests for the API group Container Manager."""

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
    SynoContainerError,
    SynoInvalidAuth,
    SynoPermissionDenied,
)
from custom_components.syno_extended.const import DOMAIN
from custom_components.syno_extended.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import CONTAINER_RUNNING, CONTAINER_STOPPED, PROJECT, SERIAL

STATUS = "sensor.ds920_pihole_status"
RUNNING = "switch.ds920_pihole_running"
RESTART = "button.ds920_pihole_restart"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done(wait_background_tasks=True)


def _container_devices(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, str]:
    """Return name -> identifier of the container devices."""
    return {
        device.name: next(iter(device.identifiers))[1]
        for device in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
        if device.model == "Container"
    }


async def test_group_turned_off(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """Without the group nothing is requested and no entity is created."""
    await _setup(hass, config_entry)
    assert config_entry.runtime_data.container_coordinator is None
    mock_api["containers"].assert_not_awaited()
    assert hass.states.get(STATUS) is None
    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diagnostics["container_coordinator"] is None


async def test_containers(
    hass: HomeAssistant,
    container_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """Each container is a device below the NAS with sensors, switch and button."""
    await _setup(hass, container_entry)

    assert _container_devices(hass, container_entry) == {
        "pihole": f"{SERIAL}_container_pihole",
        "db": f"{SERIAL}_container_db",
    }
    registry = dr.async_get(hass)
    nas, device = (
        next(
            device
            for device in dr.async_entries_for_config_entry(
                registry, container_entry.entry_id
            )
            if device.model == model
        )
        for model in ("DS920+", "Container")
    )
    assert device.via_device_id == nas.id
    assert device.manufacturer == "Synology"

    assert hass.states.get(STATUS).state == "running"
    assert hass.states.get("sensor.ds920_pihole_image").state == "pihole/pihole:latest"
    assert hass.states.get("sensor.ds920_pihole_cpu_usage").state == "1.5"
    assert hass.states.get("sensor.ds920_pihole_memory_usage").state == "2.5"
    # Bytes from the NAS, shown as MiB.
    memory = hass.states.get("sensor.ds920_pihole_memory_used")
    assert float(memory.state) == 50
    assert memory.attributes["unit_of_measurement"] == "MiB"
    assert hass.states.get(RUNNING).state == STATE_ON
    assert hass.states.get(RESTART) is not None

    # A stopped container has no load.
    assert hass.states.get("sensor.ds920_db_status").state == "exited"
    assert hass.states.get("sensor.ds920_db_cpu_usage").state == STATE_UNKNOWN
    assert hass.states.get("switch.ds920_db_running").state == STATE_OFF

    entities = er.async_get(hass)
    assert entities.async_get(STATUS).unique_id == f"{SERIAL}_container_pihole_status"

    # Diagnostics hold states and counts, no names or images.
    diagnostics = await async_get_config_entry_diagnostics(hass, container_entry)
    assert diagnostics["container_coordinator"] == {
        "last_update_success": True,
        "container_states": ["exited", "running"],
        "resource_count": 1,
        "project_states": [],
        "containers_in_projects": 0,
    }
    assert "pihole" not in str(diagnostics["container_coordinator"])


async def test_switch_and_button(
    hass: HomeAssistant,
    container_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """The switch starts and stops, the button restarts; the state is re-read."""
    await _setup(hass, container_entry)
    requests = mock_api["containers"].await_count

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.ds920_db_running"}, blocking=True
    )
    mock_api["container_action"].assert_awaited_with("db", "start")
    assert mock_api["containers"].await_count == requests + 1

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": RUNNING}, blocking=True
    )
    mock_api["container_action"].assert_awaited_with("pihole", "stop")

    await hass.services.async_call(
        "button", "press", {"entity_id": RESTART}, blocking=True
    )
    mock_api["container_action"].assert_awaited_with("pihole", "restart")


@pytest.mark.parametrize(
    ("error", "key", "placeholders"),
    [
        (
            SynoContainerError(1301),
            "container_start_failed",
            {"name": "db", "code": "1301"},
        ),
        (SynoContainerError(117), "container_refused", {"name": "db", "code": "117"}),
        (SynoApiError("offline"), "container_request_failed", {"name": "db"}),
    ],
)
async def test_action_errors(
    hass: HomeAssistant,
    container_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
    error: Exception,
    key: str,
    placeholders: dict[str, str],
) -> None:
    """A failed action is reported with a translated message."""
    await _setup(hass, container_entry)
    mock_api["container_action"].side_effect = error
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": "switch.ds920_db_running"}, blocking=True
        )
    assert err.value.translation_domain == DOMAIN
    assert err.value.translation_key == key
    assert err.value.translation_placeholders == placeholders


async def test_containers_come_and_go(
    hass: HomeAssistant,
    container_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """New containers get entities, deleted ones lose their device."""
    await _setup(hass, container_entry)

    mock_api["containers"].return_value = [
        replace(CONTAINER_RUNNING, status="paused"),
        replace(CONTAINER_STOPPED, name="grafana", status="odd"),
    ]
    await _poll(hass)
    assert _container_devices(hass, container_entry) == {
        "pihole": f"{SERIAL}_container_pihole",
        "grafana": f"{SERIAL}_container_grafana",
    }
    assert hass.states.get(STATUS).state == "paused"
    assert hass.states.get(RUNNING).state == STATE_ON
    assert hass.states.get("sensor.ds920_db_status") is None
    # A state the integration does not know is unknown.
    assert hass.states.get("sensor.ds920_grafana_status").state == STATE_UNKNOWN
    assert hass.states.get("switch.ds920_grafana_running").state == STATE_OFF

    # A deleted container that comes back gets its entities again.
    mock_api["containers"].return_value = [CONTAINER_RUNNING, CONTAINER_STOPPED]
    await _poll(hass)
    assert hass.states.get("sensor.ds920_db_status").state == "exited"


async def test_update_errors(
    hass: HomeAssistant,
    container_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Without the load the containers stay; without the list they do not."""
    await _setup(hass, container_entry)

    mock_api["container_resources"].side_effect = SynoPermissionDenied()
    await _poll(hass)
    assert hass.states.get(STATUS).state == "running"
    assert hass.states.get("sensor.ds920_pihole_cpu_usage").state == STATE_UNKNOWN
    assert caplog.text.count("Container Manager: load failed") == 1
    # Logged once, not at every update.
    await _poll(hass)
    assert caplog.text.count("Container Manager: load failed") == 1
    mock_api["container_resources"].side_effect = None
    await _poll(hass)
    assert hass.states.get("sensor.ds920_pihole_cpu_usage").state == "1.5"

    mock_api["containers"].side_effect = SynoApiError("busy")
    await _poll(hass)
    assert hass.states.get(STATUS).state == STATE_UNAVAILABLE
    assert hass.states.get(RUNNING).state == STATE_UNAVAILABLE
    assert len(_container_devices(hass, container_entry)) == 2
    # The NAS itself is not affected.
    assert hass.states.get("sensor.ds920_temperature").state == "41"

    # The NAS cannot be reached while the load is read.
    mock_api["containers"].side_effect = None
    mock_api["container_resources"].side_effect = SynoCannotConnect("offline")
    await _poll(hass)
    assert hass.states.get(STATUS).state == STATE_UNAVAILABLE
    mock_api["container_resources"].side_effect = None

    # Missing permission (no administrator): a failure, no new login.
    mock_api["containers"].side_effect = SynoPermissionDenied()
    await _poll(hass)
    assert hass.states.get(STATUS).state == STATE_UNAVAILABLE
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)

    mock_api["containers"].side_effect = None
    mock_api["container_resources"].side_effect = SynoInvalidAuth("invalid_auth")
    await _poll(hass)
    assert any(
        flow["context"]["source"] == SOURCE_REAUTH
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    )


async def test_setup_without_container_data(
    hass: HomeAssistant,
    container_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """The setup works if the first request fails; entities follow later."""
    mock_api["containers"].side_effect = SynoCannotConnect("offline")
    await _setup(hass, container_entry)
    assert hass.states.get("sensor.ds920_temperature").state == "41"
    assert hass.states.get(STATUS) is None
    diagnostics = await async_get_config_entry_diagnostics(hass, container_entry)
    assert diagnostics["container_coordinator"] == {"last_update_success": False}

    mock_api["containers"].side_effect = None
    await _poll(hass)
    assert hass.states.get(STATUS).state == "running"


def _devices(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, dr.DeviceEntry]:
    """Return the devices of the entry by name."""
    return {
        device.name: device
        for device in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
    }


async def test_projects(
    hass: HomeAssistant,
    container_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """A project is a device below the NAS; its containers hang below it."""
    mock_api["projects"].return_value = [PROJECT]
    await _setup(hass, container_entry)

    devices = _devices(hass, container_entry)
    project = devices["dns"]
    assert project.model == "Project"
    assert project.manufacturer == "Synology"
    assert next(iter(project.identifiers))[1] == f"{SERIAL}_project_project-1"
    assert project.via_device_id == devices["DS920+"].id
    assert devices["pihole"].via_device_id == project.id
    assert devices["db"].via_device_id == devices["DS920+"].id

    assert hass.states.get("sensor.ds920_dns_project_status").state == "running"
    assert hass.states.get("sensor.ds920_dns_project_containers").state == "1"
    assert hass.states.get("switch.ds920_dns_project_running").state == STATE_ON

    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": "switch.ds920_dns_project_running"},
        blocking=True,
    )
    mock_api["project_action"].assert_awaited_with("project-1", "stop")
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": "switch.ds920_dns_project_running"},
        blocking=True,
    )
    mock_api["project_action"].assert_awaited_with("project-1", "start")

    # Diagnostics hold states and counts, no names.
    diagnostics = await async_get_config_entry_diagnostics(hass, container_entry)
    assert diagnostics["container_coordinator"]["project_states"] == ["running"]
    assert diagnostics["container_coordinator"]["containers_in_projects"] == 1
    assert "dns" not in str(diagnostics["container_coordinator"])


@pytest.mark.parametrize(
    ("error", "key", "placeholders"),
    [
        # The start code of containers has no meaning for projects.
        (SynoContainerError(1301), "project_refused", {"name": "dns", "code": "1301"}),
        (SynoApiError("offline"), "project_request_failed", {"name": "dns"}),
    ],
)
async def test_project_action_errors(
    hass: HomeAssistant,
    container_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
    error: Exception,
    key: str,
    placeholders: dict[str, str],
) -> None:
    """A failed action of a project is reported with a translated message."""
    mock_api["projects"].return_value = [PROJECT]
    await _setup(hass, container_entry)
    mock_api["project_action"].side_effect = error
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "switch",
            "turn_on",
            {"entity_id": "switch.ds920_dns_project_running"},
            blocking=True,
        )
    assert err.value.translation_key == key
    assert err.value.translation_placeholders == placeholders


async def test_projects_come_and_go(
    hass: HomeAssistant,
    container_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Projects appear, change, survive a refused request and disappear."""
    await _setup(hass, container_entry)
    assert "dns" not in _devices(hass, container_entry)

    # A project appears: the container that was below the NAS moves below it.
    mock_api["projects"].return_value = [replace(PROJECT, status="error")]
    await _poll(hass)
    devices = _devices(hass, container_entry)
    assert devices["pihole"].via_device_id == devices["dns"].id
    assert hass.states.get("sensor.ds920_dns_project_status").state == "error"
    assert hass.states.get("switch.ds920_dns_project_running").state == STATE_OFF

    # Renamed, with a state the integration does not know and a short ID.
    mock_api["projects"].return_value = [
        replace(PROJECT, name="resolver", status="building", container_ids=("aaaa",))
    ]
    await _poll(hass)
    devices = _devices(hass, container_entry)
    assert "dns" not in devices
    assert devices["pihole"].via_device_id == devices["resolver"].id
    assert hass.states.get("sensor.ds920_dns_project_status").state == STATE_UNKNOWN

    # A refused request keeps the last known projects; logged once.
    mock_api["projects"].side_effect = SynoApiError("busy")
    await _poll(hass)
    await _poll(hass)
    assert "resolver" in _devices(hass, container_entry)
    assert hass.states.get("sensor.ds920_dns_project_status").state == STATE_UNKNOWN
    assert caplog.text.count("Container Manager: projects failed") == 1

    # The project is deleted: its device goes, the container returns to the NAS.
    mock_api["projects"].side_effect = None
    mock_api["projects"].return_value = []
    await _poll(hass)
    devices = _devices(hass, container_entry)
    assert "resolver" not in devices
    assert devices["pihole"].via_device_id == devices["DS920+"].id
    assert hass.states.get("sensor.ds920_dns_project_status") is None
