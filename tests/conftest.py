"""Fixtures for Syno Extended tests."""

from collections.abc import Generator
from contextlib import ExitStack
from typing import Any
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
    SynoDisk,
    SynoDownloadInfo,
    SynoDownloadStatistic,
    SynoDownloadTask,
    SynoDsmUpdate,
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
from custom_components.syno_extended.const import (
    CONF_API_GROUPS,
    DOMAIN,
    GROUP_CONTAINER_MANAGER,
    GROUP_DOWNLOAD_STATION,
    GROUP_DSM_UPDATE,
    GROUP_STORAGE,
    GROUP_UTILIZATION,
    GROUP_VIRTUAL_MACHINE_MANAGER,
)

SERIAL = "2150ABC123456"

SYSTEM_INFO = SynoSystemInfo(
    serial=SERIAL,
    model="DS920+",
    version_string="DSM 7.2.2-72806 Update 4",
    temperature=41,
    ram_mb=8192,
    uptime=86400,
    temperature_warn=False,
)
UTILIZATION = SynoUtilization(
    cpu_load=12,
    memory_usage=41,
    network_rx=3000000,
    network_tx=400000,
    load_1min=0.55,
    load_5min=0.4,
    load_15min=1.25,
    swap_usage=3,
    memory_available_bytes=2048 * 1024**2,
    memory_cached_bytes=1024 * 1024**2,
    interfaces={"eth0": SynoNetworkInterface("eth0", rx=2000000, tx=300000)},
)
VOLUME = SynoVolume(
    id="volume_1",
    status="normal",
    size_bytes=4 * 1024**4,
    used_bytes=1024**4,
    fs_type="btrfs",
    device_type="basic",
    raid_type="single",
    is_encrypted=False,
    is_writable=True,
)
DISK = SynoDisk(
    id="sda",
    name="Drive 1",
    status="normal",
    smart_status="normal",
    temperature=35,
    model="WD100EFAX",
    disk_type="SATA",
    size_bytes=10 * 1000**4,
    bad_sectors_exceeded=False,
    remaining_life_low=True,
    bad_sector_count=2,
    firmware="SC60",
    is_ssd=False,
    compatibility="support",
)
STORAGE = SynoStorage(
    volumes={VOLUME.id: VOLUME},
    disks={DISK.id: DISK},
    field_types={"volumes": {"id": "str"}, "disks": {"id": "str", "temp": "int"}},
)
DSM_UPDATE = SynoDsmUpdate(available=True, version="DSM 7.3-81180", reboot="now")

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
    name="pihole",
    status="running",
    image="pihole/pihole:latest",
    is_package=False,
    id="aaaa1111bbbb",
)
CONTAINER_STOPPED = SynoContainer(
    name="db", status="exited", image="postgres:17", id="cccc2222dddd"
)
# The project names its container by the long ID.
PROJECT = SynoProject(
    id="project-1",
    name="dns",
    status="running",
    container_ids=("aaaa1111bbbb" + "0" * 52,),
)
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
def dsm_entry(hass) -> MockConfigEntry:
    """Return a config entry with the groups of DSM itself turned on."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="DS920+",
        unique_id=SERIAL,
        data={
            **CONNECTION,
            CONF_API_GROUPS: [GROUP_UTILIZATION, GROUP_STORAGE, GROUP_DSM_UPDATE],
        },
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def mock_api() -> Generator[dict[str, AsyncMock]]:
    """Patch the API client methods; no HTTP requests are made."""
    methods: dict[str, tuple[str, Any]] = {
        "login": ("async_login", None),
        "logout": ("async_logout", None),
        "system_info": ("async_get_system_info", SYSTEM_INFO),
        # A NAS without optional packages: no API group to choose from.
        "available_apis": ("async_get_available_apis", set()),
        "vmm_guests": ("async_get_vmm_guests", [VM_RUNNING, VM_OFF]),
        "vmm_hosts": ("async_get_vmm_hosts", [VMM_HOST]),
        "vmm_storages": ("async_get_vmm_storages", [VMM_STORAGE]),
        "vmm_guest_action": ("async_vmm_guest_action", None),
        "vmm_set_autorun": ("async_vmm_set_autorun", None),
        "download_info": ("async_get_download_info", DOWNLOAD_INFO),
        "download_statistic": ("async_get_download_statistic", DOWNLOAD_STATISTIC),
        "download_tasks": ("async_get_download_tasks", list(DOWNLOAD_TASKS)),
        "download_schedule": ("async_get_download_schedule", True),
        "set_download_schedule": ("async_set_download_schedule", None),
        "download_task_action": ("async_download_task_action", None),
        "create_download_task": ("async_create_download_task", None),
        "containers": ("async_get_containers", [CONTAINER_RUNNING, CONTAINER_STOPPED]),
        "container_resources": ("async_get_container_resources", [CONTAINER_RESOURCE]),
        "container_action": ("async_container_action", None),
        # A NAS without the project API.
        "projects": ("async_get_projects", None),
        "project_action": ("async_project_action", None),
        "utilization": ("async_get_utilization", UTILIZATION),
        "storage": ("async_get_storage", STORAGE),
        "dsm_update": ("async_get_dsm_update", DSM_UPDATE),
    }
    with ExitStack() as stack:
        yield {
            key: stack.enter_context(
                patch.object(SynoApiClient, method, AsyncMock(return_value=value))
            )
            for key, (method, value) in methods.items()
        }
