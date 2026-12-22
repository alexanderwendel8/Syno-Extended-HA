"""Tests for the API group Download Station."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock

from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
import voluptuous as vol

from custom_components.syno_extended.api import (
    SynoApiError,
    SynoDownloadCreateError,
    SynoDownloadStatistic,
    SynoDownloadTaskError,
    SynoInvalidAuth,
    SynoPermissionDenied,
)
from custom_components.syno_extended.const import DOMAIN
from custom_components.syno_extended.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import DOWNLOAD_INFO, SERIAL

PREFIX = "sensor.ds920_download_station_"
SCHEDULE = "switch.ds920_download_station_schedule"
PAUSE_ALL = "button.ds920_download_station_pause_all"
RESUME_ALL = "button.ds920_download_station_resume_all"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _poll(hass: HomeAssistant, seconds: int = 61) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_group_turned_off(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """Without the group nothing is requested and no entity is created."""
    await _setup(hass, config_entry)
    assert config_entry.runtime_data.download_coordinator is None
    mock_api["download_info"].assert_not_awaited()
    assert hass.states.get(f"{PREFIX}tasks") is None
    assert hass.states.get(SCHEDULE) is None
    assert not hass.states.async_entity_ids("button")
    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diagnostics["download_coordinator"] is None


async def test_entities(
    hass: HomeAssistant,
    download_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """Speeds, task counts, version, schedule and buttons belong to the NAS."""
    await _setup(hass, download_entry)

    states = {
        key: hass.states.get(f"{PREFIX}{key}").state
        for key in (
            "download_speed",
            "upload_speed",
            "tasks",
            "active_tasks",
            "paused_tasks",
            "finished_tasks",
            "seeding_tasks",
            "tasks_with_error",
            "version",
        )
    }
    assert states == {
        # Bytes per second, shown in MB/s.
        "download_speed": "2.5",
        "upload_speed": "0.125",
        "tasks": "8",
        # Downloading and waiting.
        "active_tasks": "2",
        "paused_tasks": "1",
        "finished_tasks": "2",
        "seeding_tasks": "1",
        # "error" and a state the guide lists as detail of an error.
        "tasks_with_error": "2",
        "version": "4.0.3-4720",
    }
    assert hass.states.get(SCHEDULE).state == STATE_ON
    assert hass.states.get(PAUSE_ALL) is not None
    assert hass.states.get(RESUME_ALL) is not None

    # No device of its own: everything hangs on the NAS.
    devices = dr.async_entries_for_config_entry(
        dr.async_get(hass), download_entry.entry_id
    )
    assert [device.model for device in devices] == ["DS920+"]
    registry = er.async_get(hass)
    entry = registry.async_get(f"{PREFIX}tasks")
    assert entry.unique_id == f"{SERIAL}_download_station_tasks"
    assert entry.device_id == devices[0].id

    diagnostics = await async_get_config_entry_diagnostics(hass, download_entry)
    assert diagnostics["download_coordinator"] == {
        "last_update_success": True,
        "version_string": "4.0.3-4720",
        "is_manager": True,
        "schedule_enabled": True,
        "task_states": [
            "broken_link",
            "downloading",
            "error",
            "finished",
            "finished",
            "paused",
            "seeding",
            "waiting",
        ],
    }
    assert "dbid" not in str(diagnostics)


async def test_missing_values(
    hass: HomeAssistant,
    download_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """Values the NAS does not report are unknown; no tasks is zero."""
    mock_api["download_statistic"].return_value = SynoDownloadStatistic()
    mock_api["download_tasks"].return_value = []
    mock_api["download_info"].return_value = replace(DOWNLOAD_INFO, version_string=None)
    await _setup(hass, download_entry)
    assert hass.states.get(f"{PREFIX}download_speed").state == STATE_UNKNOWN
    assert hass.states.get(f"{PREFIX}version").state == STATE_UNKNOWN
    assert hass.states.get(f"{PREFIX}tasks").state == "0"
    assert hass.states.get(f"{PREFIX}tasks_with_error").state == "0"


async def test_not_a_manager(
    hass: HomeAssistant,
    download_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """Without managing Download Station the schedule is not asked for."""
    mock_api["download_info"].return_value = replace(DOWNLOAD_INFO, is_manager=False)
    await _setup(hass, download_entry)
    mock_api["download_schedule"].assert_not_awaited()
    assert hass.states.get(SCHEDULE) is None
    assert hass.states.get(f"{PREFIX}tasks").state == "8"

    # The account became a manager: the switch shows up with the next update.
    mock_api["download_info"].return_value = DOWNLOAD_INFO
    mock_api["download_schedule"].return_value = False
    await _poll(hass)
    assert hass.states.get(SCHEDULE).state == STATE_OFF
    # And is added only once.
    await _poll(hass)
    assert len(hass.states.async_entity_ids("switch")) == 1

    # No longer a manager: the switch stays but is unavailable.
    mock_api["download_info"].return_value = replace(DOWNLOAD_INFO, is_manager=False)
    await _poll(hass)
    assert hass.states.get(SCHEDULE).state == STATE_UNAVAILABLE


async def test_schedule_switch(
    hass: HomeAssistant,
    download_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """The switch changes the schedule and fetches the new state."""
    await _setup(hass, download_entry)

    mock_api["download_schedule"].return_value = False
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": SCHEDULE}, blocking=True
    )
    mock_api["set_download_schedule"].assert_awaited_once_with(False)
    await _poll(hass, 11)
    assert hass.states.get(SCHEDULE).state == STATE_OFF

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": SCHEDULE}, blocking=True
    )
    mock_api["set_download_schedule"].assert_awaited_with(True)

    mock_api["set_download_schedule"].side_effect = SynoApiError("boom")
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": SCHEDULE}, blocking=True
        )
    assert err.value.translation_key == "download_request_failed"


async def test_buttons(
    hass: HomeAssistant,
    download_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """The buttons only send the tasks the action applies to."""
    await _setup(hass, download_entry)

    await hass.services.async_call(
        "button", "press", {"entity_id": PAUSE_ALL}, blocking=True
    )
    # Downloading, waiting and seeding; not paused, finished or erroneous.
    mock_api["download_task_action"].assert_awaited_once_with(
        "pause", ["dbid_1", "dbid_2", "dbid_6"]
    )
    await hass.services.async_call(
        "button", "press", {"entity_id": RESUME_ALL}, blocking=True
    )
    mock_api["download_task_action"].assert_awaited_with("resume", ["dbid_3"])

    # The follow-up fetch shows the new state without waiting for the interval.
    count = mock_api["download_tasks"].await_count
    await _poll(hass, 11)
    assert mock_api["download_tasks"].await_count > count

    mock_api["download_task_action"].side_effect = SynoDownloadTaskError([404, 404], 2)
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "button", "press", {"entity_id": PAUSE_ALL}, blocking=True
        )
    assert err.value.translation_key == "download_tasks_refused"
    assert err.value.translation_placeholders == {"count": "2", "codes": "404"}


async def test_update_fails(
    hass: HomeAssistant,
    download_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """A failed first update does not block the setup; data arrives later."""
    mock_api["download_statistic"].side_effect = SynoApiError("boom")
    await _setup(hass, download_entry)
    assert download_entry.state.name == "LOADED"
    assert hass.states.get(f"{PREFIX}tasks").state == STATE_UNAVAILABLE
    assert hass.states.get(PAUSE_ALL).state == STATE_UNAVAILABLE
    assert hass.states.get(SCHEDULE) is None
    diagnostics = await async_get_config_entry_diagnostics(hass, download_entry)
    assert diagnostics["download_coordinator"] == {"last_update_success": False}

    mock_api["download_statistic"].side_effect = None
    await _poll(hass)
    assert hass.states.get(f"{PREFIX}tasks").state == "8"
    assert hass.states.get(SCHEDULE).state == STATE_ON

    mock_api["download_tasks"].side_effect = SynoApiError("boom")
    await _poll(hass)
    assert hass.states.get(f"{PREFIX}tasks").state == STATE_UNAVAILABLE
    assert hass.states.get(SCHEDULE).state == STATE_UNAVAILABLE


async def test_permission_lost_starts_reauth(
    hass: HomeAssistant,
    download_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Only a rejected login asks for a new one, a missing permission does not."""
    await _setup(hass, download_entry)
    mock_api["download_info"].side_effect = SynoPermissionDenied(
        "SYNO.DownloadStation.Info getinfo refused (error code 105)"
    )
    await _poll(hass)
    assert not hass.config_entries.flow.async_progress()
    assert hass.states.get(f"{PREFIX}tasks").state == STATE_UNAVAILABLE
    assert "lacks the permission for Download Station" in caplog.text
    assert "getinfo refused (error code 105)" in caplog.text
    # A repair issue names the NAS; it goes once the permission is back.
    issues = ir.async_get(hass)
    issue_id = f"download_station_permission_{download_entry.entry_id}"
    issue = issues.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_key == "download_station_permission"
    assert issue.translation_placeholders == {"name": download_entry.title}
    mock_api["download_info"].side_effect = None
    await _poll(hass)
    assert issues.async_get_issue(DOMAIN, issue_id) is None
    assert hass.states.get(f"{PREFIX}tasks").state != STATE_UNAVAILABLE

    mock_api["download_info"].side_effect = SynoInvalidAuth("invalid_auth")
    await _poll(hass)
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_permission_issue_removed_on_unload(
    hass: HomeAssistant, download_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """The repair issue of a missing permission does not outlive the entry."""
    mock_api["download_info"].side_effect = SynoPermissionDenied("refused")
    await _setup(hass, download_entry)
    issues = ir.async_get(hass)
    issue_id = f"download_station_permission_{download_entry.entry_id}"
    assert issues.async_get_issue(DOMAIN, issue_id) is not None
    assert await hass.config_entries.async_unload(download_entry.entry_id)
    assert issues.async_get_issue(DOMAIN, issue_id) is None


async def test_unload_cancels_follow_up(
    hass: HomeAssistant,
    download_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """Unloading right after a change leaves no pending fetch behind."""
    await _setup(hass, download_entry)
    await hass.services.async_call(
        "button", "press", {"entity_id": RESUME_ALL}, blocking=True
    )
    assert await hass.config_entries.async_unload(download_entry.entry_id)
    count = mock_api["download_tasks"].await_count
    await _poll(hass, 11)
    assert mock_api["download_tasks"].await_count == count


ADDRESS = "https://example.com/file.iso"


async def test_add_download(
    hass: HomeAssistant,
    download_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The action passes address and destination on and fetches the tasks again."""
    await _setup(hass, download_entry)
    polls = mock_api["download_tasks"].await_count

    await hass.services.async_call(
        DOMAIN, "add_download", {"url": f" {ADDRESS} "}, blocking=True
    )
    mock_api["create_download_task"].assert_awaited_once_with(ADDRESS, None)
    assert mock_api["download_tasks"].await_count == polls + 1

    await hass.services.async_call(
        DOMAIN,
        "add_download",
        {
            "config_entry_id": download_entry.entry_id,
            "url": ADDRESS,
            "destination": "downloads/iso",
        },
        blocking=True,
    )
    mock_api["create_download_task"].assert_awaited_with(ADDRESS, "downloads/iso")
    # The address is passed on only.
    assert "example.com" not in caplog.text


async def test_add_download_errors(
    hass: HomeAssistant,
    download_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """Refusals of Download Station and failed requests are reported."""
    await _setup(hass, download_entry)

    mock_api["create_download_task"].side_effect = SynoDownloadCreateError(403)
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            DOMAIN, "add_download", {"url": ADDRESS}, blocking=True
        )
    assert err.value.translation_key == "download_create_failed"
    assert err.value.translation_placeholders == {"code": "403"}

    mock_api["create_download_task"].side_effect = SynoApiError("boom")
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            DOMAIN, "add_download", {"url": ADDRESS}, blocking=True
        )
    assert err.value.translation_key == "download_request_failed"

    with pytest.raises(vol.Invalid):
        await hass.services.async_call(
            DOMAIN, "add_download", {"url": "  "}, blocking=True
        )


async def test_add_download_without_group(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_api: dict[str, AsyncMock]
) -> None:
    """A NAS without the group Download Station is not a target."""
    await _setup(hass, config_entry)
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN, "add_download", {"url": ADDRESS}, blocking=True
        )
    assert err.value.translation_key == "download_entry_not_found"
    mock_api["create_download_task"].assert_not_awaited()


async def test_add_download_needs_one_nas(
    hass: HomeAssistant,
    download_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """An unknown NAS, or two without a choice: nothing is sent."""
    await _setup(hass, download_entry)
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN,
            "add_download",
            {"config_entry_id": "unknown", "url": ADDRESS},
            blocking=True,
        )
    assert err.value.translation_key == "download_entry_not_found"

    second = MockConfigEntry(
        domain=DOMAIN,
        title="DS220+",
        unique_id="SECOND",
        data=dict(download_entry.data),
    )
    second.add_to_hass(hass)
    mock_api["system_info"].return_value = replace(
        mock_api["system_info"].return_value, serial="SECOND"
    )
    await _setup(hass, second)
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN, "add_download", {"url": ADDRESS}, blocking=True
        )
    assert err.value.translation_key == "download_entry_ambiguous"
    mock_api["create_download_task"].assert_not_awaited()

    await hass.services.async_call(
        DOMAIN,
        "add_download",
        {"config_entry_id": second.entry_id, "url": ADDRESS},
        blocking=True,
    )
    mock_api["create_download_task"].assert_awaited_once()
