"""Fixtures for Syno Extended tests."""

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.syno_extended.api import (
    SynoApiClient,
    SynoContainer,
    SynoContainerResource,
    SynoDownloadInfo,
    SynoDownloadStatistic,
    SynoDownloadTask,
    SynoSystemInfo,
    SynoVmGuest,
    SynoVmHost,
    SynoVmStorage,
)
from custom_components.syno_extended.const import (
    CONF_API_GROUPS,
    DOMAIN,
    GROUP_CONTAINER_MANAGER,
    GROUP_DOWNLOAD_STATION,
    GROUP_VIRTUAL_MACHINE_MANAGER,
)

SERIAL = "2150ABC123456"

SYSTEM_INFO = SynoSystemInfo(
    serial=SERIAL,
    model="DS920+",
    version_string="DSM 7.2.2-72806 Update 4",
    temperature=41,
    ram_mb=8192,
)

CONNECTION = {
    CONF_HOST: "192.168.1.10",
    CONF_PORT: 5001,
    CONF_USERNAME: "homeassistant",
    CONF_PASSWORD: "secret-password",
    CONF_VERIFY_SSL: True,
}


VM_RUNNING = SynoVmGuest(
    id="guest-1",
    name="Windows 11",
    status="running",
    autorun=1,
    vcpu_num=4,
    vram_mb=8192,
    storage_name="VM Storage 1",
    description="Office PC",
    vdisk_sizes_mb=(102400, 51200),
    mac_addresses=("02:11:32:2c:2f:7b", "02:11:32:2c:2f:7c"),
    network_names=("Default VM Network", "Default VM Network"),
)
VM_OFF = SynoVmGuest(id="guest-2", name="Debian", status="shutdown", autorun=0)
VMM_HOST = SynoVmHost(
    id="host-1",
    name="NAS",
    status="running",
    free_cpu_threads=6,
    total_cpu_threads=8,
    free_ram_mb=6656,
    total_ram_mb=16384,
)
VMM_STORAGE = SynoVmStorage(
    id="storage-1",
    name="VM Storage 1",
    status="online",
    size_mb=302227,
    used_mb=32276,
    host_name="NAS",
    volume_path="/volume1",
)

DOWNLOAD_INFO = SynoDownloadInfo(version_string="4.0.3-4720", is_manager=True)
DOWNLOAD_STATISTIC = SynoDownloadStatistic(speed_download=2500000, speed_upload=125000)
DOWNLOAD_TASKS = [
    SynoDownloadTask(id="dbid_1", status="downloading"),
    SynoDownloadTask(id="dbid_2", status="waiting"),
    SynoDownloadTask(id="dbid_3", status="paused"),
    SynoDownloadTask(id="dbid_4", status="finished"),
    SynoDownloadTask(id="dbid_5", status="finished"),
    SynoDownloadTask(id="dbid_6", status="seeding"),
    SynoDownloadTask(id="dbid_7", status="error"),
    # A detail of an erroneous task reported as status.
    SynoDownloadTask(id="dbid_8", status="broken_link"),
]

CONTAINER_RUNNING = SynoContainer(
    name="pihole", status="running", image="pihole/pihole:latest", is_package=False
)
CONTAINER_STOPPED = SynoContainer(name="db", status="exited", image="postgres:17")
CONTAINER_RESOURCE = SynoContainerResource(
    name="pihole", cpu=1.5, memory_bytes=52428800, memory_percent=2.5
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading of the custom integration in all tests."""


@pytest.fixture
def config_entry(hass) -> MockConfigEntry:
    """Return a config entry added to Home Assistant."""
    entry = MockConfigEntry(
        domain=DOMAIN, title="DS920+", unique_id=SERIAL, data=dict(CONNECTION)
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def vmm_entry(hass) -> MockConfigEntry:
    """Return a config entry with the group Virtual Machine Manager turned on."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="DS920+",
        unique_id=SERIAL,
        data={**CONNECTION, CONF_API_GROUPS: [GROUP_VIRTUAL_MACHINE_MANAGER]},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def download_entry(hass) -> MockConfigEntry:
    """Return a config entry with the group Download Station turned on."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="DS920+",
        unique_id=SERIAL,
        data={**CONNECTION, CONF_API_GROUPS: [GROUP_DOWNLOAD_STATION]},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def container_entry(hass) -> MockConfigEntry:
    """Return a config entry with the group Container Manager turned on."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="DS920+",
        unique_id=SERIAL,
        data={**CONNECTION, CONF_API_GROUPS: [GROUP_CONTAINER_MANAGER]},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def mock_api() -> Generator[dict[str, AsyncMock]]:
    """Patch the API client methods; no HTTP requests are made."""
    with (
        patch.object(SynoApiClient, "async_login", AsyncMock()) as login,
        patch.object(SynoApiClient, "async_logout", AsyncMock()) as logout,
        patch.object(
            SynoApiClient,
            "async_get_system_info",
            AsyncMock(return_value=SYSTEM_INFO),
        ) as system_info,
        # A NAS without optional packages: no API group to choose from.
        patch.object(
            SynoApiClient, "async_get_available_apis", AsyncMock(return_value=set())
        ) as available_apis,
        patch.object(
            SynoApiClient,
            "async_get_vmm_guests",
            AsyncMock(return_value=[VM_RUNNING, VM_OFF]),
        ) as vmm_guests,
        patch.object(
            SynoApiClient, "async_get_vmm_hosts", AsyncMock(return_value=[VMM_HOST])
        ) as vmm_hosts,
        patch.object(
            SynoApiClient,
            "async_get_vmm_storages",
            AsyncMock(return_value=[VMM_STORAGE]),
        ) as vmm_storages,
        patch.object(
            SynoApiClient, "async_vmm_guest_action", AsyncMock()
        ) as vmm_guest_action,
        patch.object(
            SynoApiClient, "async_vmm_set_autorun", AsyncMock()
        ) as vmm_set_autorun,
        patch.object(
            SynoApiClient,
            "async_get_download_info",
            AsyncMock(return_value=DOWNLOAD_INFO),
        ) as download_info,
        patch.object(
            SynoApiClient,
            "async_get_download_statistic",
            AsyncMock(return_value=DOWNLOAD_STATISTIC),
        ) as download_statistic,
        patch.object(
            SynoApiClient,
            "async_get_download_tasks",
            AsyncMock(return_value=list(DOWNLOAD_TASKS)),
        ) as download_tasks,
        patch.object(
            SynoApiClient,
            "async_get_download_schedule",
            AsyncMock(return_value=True),
        ) as download_schedule,
        patch.object(
            SynoApiClient, "async_set_download_schedule", AsyncMock()
        ) as set_download_schedule,
        patch.object(
            SynoApiClient, "async_download_task_action", AsyncMock()
        ) as download_task_action,
        patch.object(
            SynoApiClient, "async_create_download_task", AsyncMock()
        ) as create_download_task,
        patch.object(
            SynoApiClient,
            "async_get_containers",
            AsyncMock(return_value=[CONTAINER_RUNNING, CONTAINER_STOPPED]),
        ) as containers,
        patch.object(
            SynoApiClient,
            "async_get_container_resources",
            AsyncMock(return_value=[CONTAINER_RESOURCE]),
        ) as container_resources,
        patch.object(
            SynoApiClient, "async_container_action", AsyncMock()
        ) as container_action,
    ):
        yield {
            "login": login,
            "logout": logout,
            "system_info": system_info,
            "available_apis": available_apis,
            "vmm_guests": vmm_guests,
            "vmm_hosts": vmm_hosts,
            "vmm_storages": vmm_storages,
            "vmm_guest_action": vmm_guest_action,
            "vmm_set_autorun": vmm_set_autorun,
            "download_info": download_info,
            "download_statistic": download_statistic,
            "download_tasks": download_tasks,
            "download_schedule": download_schedule,
            "set_download_schedule": set_download_schedule,
            "download_task_action": download_task_action,
            "create_download_task": create_download_task,
            "containers": containers,
            "container_resources": container_resources,
            "container_action": container_action,
        }
