"""Client for the Synology DSM Web API.

All HTTP calls of the integration go through this module. Every client method
names the Web API (``api``, ``method``) it calls in its docstring.

The connection follows Synology's "DSM Login Web API Guide" (locally:
``docs/synology/text/dsm-login-web-api.md``), chapter 2 "API Workflow":

1. ``SYNO.API.Info`` (always at ``/webapi/entry.cgi``) tells the path, the
   supported versions and the request format of every API used.
2. ``SYNO.API.Auth`` ``login`` opens a session. With ``format=sid`` the
   session ID is only returned in the response (no cookie) and sent as
   ``_sid`` with every request. With ``enable_syno_token=yes`` DSM also
   returns a CSRF token, sent as ``SynoToken`` with every request.
3. Requests to other APIs use path and version from step 1.
4. ``SYNO.API.Auth`` ``logout`` closes the session.

Accounts with 2-factor authentication log in once with a code (``otp_code``)
and ask for a device token (``enable_device_token``); later logins send the
returned device ID (``device_id``) instead of a code.

Deviation from the examples of the guide: the parameters of a request are sent
as POST body instead of in the URL (the guide allows GET and POST), so that
password and codes do not show up in URLs and logs. Session ID and SynoToken
are the exception: they go in the URL, as in the examples of the guide. A real
NAS answered requests with both in the body with error code 119.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
import json
import logging
from typing import Any

import aiohttp
from homeassistant.const import (
    CONF_DEVICE_ID,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from yarl import URL

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=15)

API_INFO = "SYNO.API.Info"
API_AUTH = "SYNO.API.Auth"
API_DSM_INFO = "SYNO.DSM.Info"
# "Virtual Machine Manager API Guide", chapter 4.
API_VMM_GUEST = "SYNO.Virtualization.API.Guest"
API_VMM_GUEST_ACTION = "SYNO.Virtualization.API.Guest.Action"
API_VMM_HOST = "SYNO.Virtualization.API.Host"
API_VMM_STORAGE = "SYNO.Virtualization.API.Storage"
# "Download Station Web API", chapter 4.
API_DS_INFO = "SYNO.DownloadStation.Info"
API_DS_SCHEDULE = "SYNO.DownloadStation.Schedule"
API_DS_STATISTIC = "SYNO.DownloadStation.Statistic"
API_DS_TASK = "SYNO.DownloadStation.Task"
# Container Manager (formerly Docker). Synology publishes no documentation for
# these APIs; see docs/synology/container-manager-api.md for what is known.
API_DOCKER_CONTAINER = "SYNO.Docker.Container"
API_DOCKER_RESOURCE = "SYNO.Docker.Container.Resource"
API_DOCKER_PROJECT = "SYNO.Docker.Project"
# Functions of DSM itself, without a package. None of them is part of Synology's
# public API guides; names, methods and fields as the web interface of DSM uses
# them.
API_UTILIZATION = "SYNO.Core.System.Utilization"
API_STORAGE = "SYNO.Storage.CGI.Storage"
API_UPGRADE = "SYNO.Core.Upgrade.Server"

# "The location of SYNO.API.Info is fixed" (guide, "Making API Requests").
API_INFO_PATH = "entry.cgi"
API_INFO_VERSION = 1

# Versions this client was written for. SYNO.API.Auth: 6 is the version the
# guide recommends (available: 3 - 7). The version sent is the lower one of
# this and the maximum version the NAS reports. APIs of packages (Virtual
# Machine Manager, Download Station) are missing on a NAS without the package;
# that is only an error when such an API is called.
API_VERSIONS = {
    API_AUTH: 6,
    API_DSM_INFO: 2,
    API_VMM_GUEST: 1,
    API_VMM_GUEST_ACTION: 1,
    API_VMM_HOST: 1,
    API_VMM_STORAGE: 1,
    API_DS_INFO: 1,
    API_DS_SCHEDULE: 1,
    API_DS_STATISTIC: 1,
    # "uri" of the method "create" exists since version 3.
    API_DS_TASK: 3,
    API_DOCKER_CONTAINER: 1,
    API_DOCKER_RESOURCE: 1,
    API_DOCKER_PROJECT: 1,
    API_UTILIZATION: 1,
    API_STORAGE: 1,
    API_UPGRADE: 1,
}
# "All Download Station APIs are required to log in with SYNO.API.Auth with
# session=DownloadStation" (Download Station Web API, chapter 4). A real NAS
# answered them in the general session with error code 105. APIs not listed
# here use the general session (no session name).
SESSION_DOWNLOAD_STATION = "DownloadStation"
API_SESSIONS = {
    API_DS_INFO: SESSION_DOWNLOAD_STATION,
    API_DS_SCHEDULE: SESSION_DOWNLOAD_STATION,
    API_DS_STATISTIC: SESSION_DOWNLOAD_STATION,
    API_DS_TASK: SESSION_DOWNLOAD_STATION,
}
# SynoToken and device token exist since version 6 of SYNO.API.Auth.
AUTH_VERSION_TOKENS = 6

# Name under which DSM lists Home Assistant as a trusted device (2FA).
DEVICE_NAME = "Home Assistant"

# "API Error Codes" of SYNO.API.Auth -> reason, also used as translation key.
AUTH_ERRORS = {
    400: "invalid_auth",  # No such account or incorrect password.
    401: "account_disabled",  # Disabled account.
    402: "permission_denied",  # Denied permission.
    403: "otp_required",  # 2-factor authentication code required.
    404: "invalid_otp",  # Failed to authenticate 2-factor authentication code.
    406: "two_factor_enforced",  # Enforce to authenticate with 2FA code.
    407: "ip_blocked",  # Blocked IP source.
    408: "password_expired",  # Expired password cannot change.
    409: "password_expired",  # Expired password.
    410: "password_expired",  # Password must be changed.
}
# "Common Error Codes" of all APIs.
ERROR_NO_PERMISSION = 105
# Session timeout, interrupted by duplicated login, invalid session, request
# source IP does not match the login IP: a new login is needed.
SESSION_ERRORS = {106, 107, 119, 150}
# "The network connection is unstable or the system is busy."
BUSY_ERRORS = {109, 110, 111, 117, 118}


# Virtual Machine Manager API Guide: states as documented, methods of
# SYNO.Virtualization.API.Guest.Action and the error codes an action can
# return -> reason, also used as translation key.
VMM_GUEST_STATES = (
    "running",
    "shutdown",
    "inaccessible",
    "booting",
    "shutting_down",
    "moving",
    "stor_migrating",
    "creating",
    "importing",
    "preparing",
    "ha_standby",
    "unknown",
    "crashed",
    "undefined",
)
VMM_HOST_STATES = ("running", "inaccessible", "network_warn", "control_unavail")
VMM_STORAGE_STATES = (
    "online",
    "missing",
    "unavailable",
    "degraded",
    "crashed",
    "full",
    "provision_warning",
)
VMM_GUEST_ACTIONS = ("poweron", "shutdown", "poweroff")
# <guest>.autorun -> name of the setting.
VMM_AUTORUN = {0: "off", 1: "last_state", 2: "on"}
VMM_ERRORS = {
    500: "cluster_unavailable",  # The cluster is frozen.
    600: "cluster_unavailable",  # The cluster is not ready.
    601: "cluster_unavailable",  # The host is offline.
    902: "insufficient_cpu",  # Insufficient CPU threads.
    903: "insufficient_memory",  # Insufficient memory.
    904: "already_on",  # The status of virtual machine is online.
    907: "already_off",  # The status of virtual machine is offline.
    908: "insufficient_cpu",  # Insufficient CPU threads for reservation.
}

# Error code that says the machine already is in the state an action asks for.
# Not a failure: powering on blocks for many seconds on a real NAS, so a
# caller that gave up and repeats the request gets this answer.
VMM_ALREADY_DONE = {"poweron": 904, "shutdown": 907, "poweroff": 907}

# Download Station Web API: task states ("Appendix A: Download Task Status").
# A task can also report a value of "Appendix B: Values for Details of
# Erroneous Task" as its status; every state not listed here is an error.
DS_TASK_STATES = (
    "waiting",
    "downloading",
    "paused",
    "finishing",
    "finished",
    "hash_checking",
    "seeding",
    "filehosting_waiting",
    "extracting",
    "error",
)
# Methods of SYNO.DownloadStation.Task that change the state of tasks.
DS_TASK_ACTIONS = ("pause", "resume")
# "API Error Code" of SYNO.DownloadStation.Task: a task that cannot be paused
# or resumed in its current state. Not a failure when acting on many tasks.
DS_ERROR_INVALID_ACTION = 405
# The parameter "uri" of the method "create" is available in "3 and later".
DS_CREATE_URI_VERSION = 3
# "API Error Code" of SYNO.DownloadStation.Task.
DS_TASK_ERRORS = {
    400: "file_upload_failed",
    401: "max_tasks_reached",
    402: "destination_denied",
    403: "destination_missing",
    404: "invalid_task_id",
    405: "invalid_task_action",
    406: "no_default_destination",
    407: "set_destination_failed",
    408: "file_missing",
}


# Container Manager: "State.Status" of a container as Docker reports it, plus
# "stopped", the coarse state of DSM, if Docker's state is missing.
DOCKER_CONTAINER_STATES = (
    "running",
    "exited",
    "restarting",
    "paused",
    "created",
    "dead",
    "stopped",
)
DOCKER_CONTAINER_ACTIONS = ("start", "stop", "restart")
# States of a project (``status`` of ``SYNO.Docker.Project``, in lower case).
# No official list: these were seen ("build_failed" on a DS1825+), others are
# likely.
DOCKER_PROJECT_STATES = ("running", "stopped", "error", "build_failed")
DOCKER_PROJECT_ACTIONS = ("start", "stop")
# Start, stop and restart only answer once the container has changed its
# state, which takes several seconds.
DOCKER_ACTION_TIMEOUT = aiohttp.ClientTimeout(total=120)
# The container could not be started (known from open-source clients only).
DOCKER_ERROR_START_FAILED = 1301


class SynoApiError(Exception):
    """Base error for the DSM API client."""


class SynoCannotConnect(SynoApiError):
    """Raised when the NAS cannot be reached or reports to be busy."""


class SynoInvalidAuth(SynoApiError):
    """Raised when the login fails or the account lacks permissions.

    ``reason`` is one of the values of ``AUTH_ERRORS``.
    """

    def __init__(self, reason: str = "invalid_auth") -> None:
        super().__init__(f"Login failed: {reason}")
        self.reason = reason


class SynoOtpRequired(SynoInvalidAuth):
    """Raised when DSM asks for a 2-factor code (or a new one)."""


class SynoPermissionDenied(SynoInvalidAuth):
    """The account may log in but lacks the permission for an API.

    Error code 105 of a request, or a login for the session of a package
    that DSM denies. A new password does not help: the permission has to be
    granted in DSM. ``detail`` names what DSM refused, with the error code.
    """

    def __init__(self, detail: str = "") -> None:
        super().__init__("permission_denied")
        self.detail = detail


class SynoResponseError(SynoApiError):
    """Raised when a response cannot be read (invalid JSON, unexpected content)."""


class SynoErrorCode(SynoApiError):
    """A response with ``success: false``; carries the DSM error code."""

    def __init__(self, api: str, code: int) -> None:
        super().__init__(f"{api} failed with error code {code}")
        self.code = code


class SynoVmmError(SynoApiError):
    """An action of Virtual Machine Manager failed.

    ``reason`` is a value of ``VMM_ERRORS`` or ``unknown``; ``code`` is the
    error code of the guide ("Error Codes").
    """

    def __init__(self, code: int) -> None:
        super().__init__(f"Virtual Machine Manager failed with error code {code}")
        self.code = code
        self.reason = VMM_ERRORS.get(code, "unknown")


class SynoDownloadTaskError(SynoApiError):
    """Download Station refused an action for some tasks.

    ``codes`` are the error codes of the guide ("API Error Code" of
    ``SYNO.DownloadStation.Task``), ``count`` the number of refused tasks.
    """

    def __init__(self, codes: Iterable[int], count: int) -> None:
        self.codes = tuple(sorted(set(codes)))
        self.count = count
        super().__init__(
            f"Download Station refused {count} task(s) with error code(s) "
            + ", ".join(str(code) for code in self.codes)
        )


class SynoContainerError(SynoApiError):
    """Container Manager refused an action for a container.

    ``code`` is the error code of DSM. There is no official list; only
    ``DOCKER_ERROR_START_FAILED`` is known.
    """

    def __init__(self, code: int) -> None:
        super().__init__(f"Container Manager failed with error code {code}")
        self.code = code


class SynoDownloadCreateError(SynoApiError):
    """Download Station did not create a task.

    ``code`` is the error code of the guide ("API Error Code" of
    ``SYNO.DownloadStation.Task``), ``reason`` a value of ``DS_TASK_ERRORS``
    or ``unknown``. The message never contains the address of the task.
    """

    def __init__(self, code: int) -> None:
        super().__init__(f"Download Station created no task (error code {code})")
        self.code = code
        self.reason = DS_TASK_ERRORS.get(code, "unknown")


@dataclass(frozen=True, slots=True)
class SynoApiInfo:
    """Where an API lives (``SYNO.API.Info``, ``query``)."""

    path: str
    version: int
    # True if ``requestFormat`` is "JSON": parameter values are JSON encoded.
    json_parameters: bool = False


def _field(data: Mapping[str, Any], key: str, expected: type | tuple[type, ...]) -> Any:
    """Return an optional field, None if missing or of an unexpected type."""
    value = data.get(key)
    if isinstance(value, bool) and expected is not bool:
        return None
    return value if isinstance(value, expected) else None


@dataclass(frozen=True, slots=True)
class SynoSystemInfo:
    """General information about the NAS (``SYNO.DSM.Info``, ``getinfo``)."""

    serial: str
    model: str
    version_string: str | None = None
    temperature: int | None = None
    ram_mb: int | None = None
    # Seconds since the NAS was started.
    uptime: int | None = None
    # Whether DSM warns about the system temperature.
    temperature_warn: bool | None = None

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> SynoSystemInfo:
        """Create from the ``data`` object of the response."""
        serial = _field(data, "serial", str)
        model = _field(data, "model", str)
        if not serial or not model:
            # The message names the field, never a value.
            raise SynoResponseError("field 'serial' or 'model' is missing")
        return cls(
            serial=serial,
            model=model,
            version_string=_field(data, "version_string", str),
            temperature=_field(data, "temperature", int),
            ram_mb=_field(data, "ram", int),
            uptime=_field(data, "uptime", int),
            temperature_warn=_field(data, "temperature_warn", bool),
        )


def _kib(data: Mapping[str, Any], key: str) -> int | None:
    """Return a size DSM reports in KiB, in bytes."""
    value = _field(data, key, int)
    return None if value is None else value * 1024


def _load_average(data: Mapping[str, Any], key: str) -> float | None:
    """Return a load average; DSM reports it multiplied by 100."""
    value = _field(data, key, int)
    return None if value is None else value / 100


@dataclass(frozen=True, slots=True)
class SynoNetworkInterface:
    """Throughput of a network interface, bytes per second."""

    name: str
    rx: int | None = None
    tx: int | None = None


@dataclass(frozen=True, slots=True)
class SynoUtilization:
    """Load of the NAS (``SYNO.Core.System.Utilization``, ``get``)."""

    # User, system and other load together, in percent.
    cpu_load: int | None = None
    memory_usage: int | None = None
    # All network interfaces together, bytes per second.
    network_rx: int | None = None
    network_tx: int | None = None
    # Load averages of the last 1, 5 and 15 minutes.
    load_1min: float | None = None
    load_5min: float | None = None
    load_15min: float | None = None
    swap_usage: int | None = None
    memory_available_bytes: int | None = None
    memory_cached_bytes: int | None = None
    # The single interfaces by name (e.g. "eth0"), without the sum.
    interfaces: dict[str, SynoNetworkInterface] = field(default_factory=dict)

    @classmethod
    def from_api(cls, data: Any) -> SynoUtilization:
        """Create from the ``data`` object of the response."""
        if not isinstance(data, Mapping):
            raise SynoResponseError(f"{API_UTILIZATION}: unexpected response")
        cpu = _field(data, "cpu", Mapping) or {}
        loads = [
            load
            for key in ("user_load", "system_load", "other_load")
            if (load := _field(cpu, key, int)) is not None
        ]
        memory = _field(data, "memory", Mapping) or {}
        devices = {
            name: SynoNetworkInterface(
                name, _field(entry, "rx", int), _field(entry, "tx", int)
            )
            for entry in _field(data, "network", list) or ()
            if isinstance(entry, Mapping) and (name := _field(entry, "device", str))
        }
        total = devices.pop("total", SynoNetworkInterface("total"))
        return cls(
            cpu_load=sum(loads) if loads else None,
            memory_usage=_field(memory, "real_usage", int),
            network_rx=total.rx,
            network_tx=total.tx,
            load_1min=_load_average(cpu, "1min_load"),
            load_5min=_load_average(cpu, "5min_load"),
            load_15min=_load_average(cpu, "15min_load"),
            swap_usage=_field(memory, "swap_usage", int),
            memory_available_bytes=_kib(memory, "avail_real"),
            memory_cached_bytes=_kib(memory, "cached"),
            interfaces=devices,
        )


def _size(data: Mapping[str, Any], key: str) -> int | None:
    """Return a size in bytes; DSM reports it as text."""
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None
    try:
        return int(value)
    except ValueError:
        return None


@dataclass(frozen=True, slots=True)
class SynoVolume:
    """A volume of the NAS (``SYNO.Storage.CGI.Storage``, ``load_info``)."""

    id: str
    status: str | None = None
    size_bytes: int | None = None
    used_bytes: int | None = None
    fs_type: str | None = None
    # Kind of the volume as DSM names it, e.g. "shr_without_disk_protect".
    device_type: str | None = None
    raid_type: str | None = None
    is_encrypted: bool | None = None
    is_writable: bool | None = None

    @property
    def name(self) -> str:
        """Return the number of the volume, the ID if it has none."""
        return self.id.removeprefix("volume_") or self.id

    @classmethod
    def from_api(cls, data: Any) -> SynoVolume:
        """Create from an entry of ``volumes``."""
        if not isinstance(data, Mapping) or not (volume_id := _field(data, "id", str)):
            raise SynoResponseError("field 'id' is missing")
        size = _field(data, "size", Mapping) or {}
        return cls(
            id=volume_id,
            status=_field(data, "status", str),
            size_bytes=_size(size, "total"),
            used_bytes=_size(size, "used"),
            fs_type=_field(data, "fs_type", str),
            device_type=_field(data, "device_type", str),
            raid_type=_field(data, "raidType", str),
            is_encrypted=_field(data, "is_encrypted", bool),
            is_writable=_field(data, "is_writable", bool),
        )


def _count(data: Mapping[str, Any], key: str) -> int | None:
    """Return a counter; a negative value means DSM has none."""
    value = _field(data, key, int)
    return None if value is None or value < 0 else value


@dataclass(frozen=True, slots=True)
class SynoDisk:
    """A drive of the NAS (``SYNO.Storage.CGI.Storage``, ``load_info``)."""

    id: str
    name: str
    status: str | None = None
    smart_status: str | None = None
    temperature: int | None = None
    model: str | None = None
    # Kind of the drive as DSM names it, e.g. "SATA".
    disk_type: str | None = None
    size_bytes: int | None = None
    # More bad sectors than the threshold set in DSM. DSM 7.4 on a DS718+ does
    # not report this field.
    bad_sectors_exceeded: bool | None = None
    # Field "unc"; presumably the number of bad sectors. SSDs report -1, which
    # is taken as "does not apply" (seen on a DS1825+ and a DS916+).
    bad_sector_count: int | None = None
    firmware: str | None = None
    is_ssd: bool | None = None
    # Whether Synology lists the drive as compatible, as DSM reports it.
    compatibility: str | None = None
    # Remaining life (SSD) below the threshold set in DSM.
    remaining_life_low: bool | None = None

    @classmethod
    def from_api(cls, data: Any) -> SynoDisk:
        """Create from an entry of ``disks``."""
        if not isinstance(data, Mapping) or not (disk_id := _field(data, "id", str)):
            raise SynoResponseError("field 'id' is missing")
        return cls(
            id=disk_id,
            name=_field(data, "name", str) or disk_id,
            status=_field(data, "status", str),
            smart_status=_field(data, "smart_status", str),
            temperature=_field(data, "temp", int),
            model=_field(data, "model", str),
            disk_type=_field(data, "diskType", str),
            size_bytes=_size(data, "size_total"),
            bad_sectors_exceeded=_field(data, "exceed_bad_sector_thr", bool),
            bad_sector_count=_count(data, "unc"),
            firmware=_field(data, "firm", str),
            is_ssd=_field(data, "isSsd", bool),
            compatibility=_field(data, "compatibility", str),
            remaining_life_low=_field(data, "below_remain_life_thr", bool),
        )


@dataclass(frozen=True, slots=True)
class SynoStorage:
    """Volumes and drives of the NAS, by ID."""

    volumes: dict[str, SynoVolume]
    disks: dict[str, SynoDisk]
    # For the diagnostics: names of the fields the NAS reports per volume and
    # drive with the type of their values, never a value. The API is not
    # documented, so this tells what a NAS really delivers.
    field_types: dict[str, dict[str, str]] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class SynoDsmUpdate:
    """Result of the search for a DSM update (``SYNO.Core.Upgrade.Server``)."""

    available: bool
    # Version of the update, None if there is none.
    version: str | None = None
    # What DSM says about the restart the update needs, as reported.
    reboot: str | None = None

    @classmethod
    def from_api(cls, data: Any) -> SynoDsmUpdate:
        """Create from the ``data`` object of the response."""
        if isinstance(data, Mapping) and isinstance(data.get("update"), Mapping):
            data = data["update"]
        if (
            not isinstance(data, Mapping)
            or (available := _field(data, "available", bool)) is None
        ):
            raise SynoResponseError(f"{API_UPGRADE}: field 'available' is missing")
        return cls(
            available=available,
            version=_field(data, "version", str),
            reboot=_field(data, "reboot", str),
        )


def _values[T](entries: list[Any] | None, key: str, expected: type[T]) -> tuple[T, ...]:
    """Return a field of every object of a list; unreadable ones are skipped."""
    return tuple(
        value
        for entry in entries or ()
        if isinstance(entry, Mapping)
        and (value := _field(entry, key, expected)) is not None
    )


def _vmm_object(data: Any, id_key: str, name_key: str) -> tuple[str, str, str]:
    """Return (id, name, status) of a Virtual Machine Manager object."""
    if not isinstance(data, Mapping):
        raise SynoResponseError("entry is not an object")
    for key in (id_key, name_key, "status"):
        if not _field(data, key, str):
            raise SynoResponseError(f"field '{key}' is missing")
    return data[id_key], data[name_key], data["status"]


@dataclass(frozen=True, slots=True)
class SynoVmGuest:
    """A virtual machine (``SYNO.Virtualization.API.Guest``, ``list``)."""

    id: str
    name: str
    # See VMM_GUEST_STATES.
    status: str
    # 0: off, 1: last state, 2: on.
    autorun: int | None = None
    vcpu_num: int | None = None
    vram_mb: int | None = None
    storage_name: str | None = None
    description: str | None = None
    # Sizes of the virtual disks in MB, None if the list is missing.
    vdisk_sizes_mb: tuple[int, ...] | None = None
    # MAC addresses and network groups of the virtual network cards.
    mac_addresses: tuple[str, ...] = ()
    network_names: tuple[str, ...] = ()

    @classmethod
    def from_api(cls, data: Any) -> SynoVmGuest:
        """Create from a ``<guest>`` object."""
        guest_id, name, status = _vmm_object(data, "guest_id", "guest_name")
        return cls(
            id=guest_id,
            name=name,
            status=status,
            autorun=_field(data, "autorun", int),
            vcpu_num=_field(data, "vcpu_num", int),
            vram_mb=_field(data, "vram_size", int),
            storage_name=_field(data, "storage_name", str),
            description=_field(data, "description", str),
            vdisk_sizes_mb=(
                None
                if (vdisks := _field(data, "vdisks", list)) is None
                else _values(vdisks, "vdisk_size", int)
            ),
            mac_addresses=_values(_field(data, "vnics", list), "mac", str),
            network_names=_values(_field(data, "vnics", list), "network_name", str),
        )


@dataclass(frozen=True, slots=True)
class SynoVmHost:
    """A host of the cluster (``SYNO.Virtualization.API.Host``, ``list``).

    CPU and memory are only available when the host is not missing.
    """

    id: str
    name: str
    # See VMM_HOST_STATES.
    status: str
    free_cpu_threads: int | None = None
    total_cpu_threads: int | None = None
    free_ram_mb: int | None = None
    total_ram_mb: int | None = None

    @classmethod
    def from_api(cls, data: Any) -> SynoVmHost:
        """Create from a ``<host>`` object."""
        host_id, name, status = _vmm_object(data, "host_id", "host_name")
        return cls(
            id=host_id,
            name=name,
            status=status,
            free_cpu_threads=_field(data, "free_cpu_core", int),
            total_cpu_threads=_field(data, "total_cpu_core", int),
            free_ram_mb=_field(data, "free_ram_size", int),
            total_ram_mb=_field(data, "total_ram_size", int),
        )


@dataclass(frozen=True, slots=True)
class SynoVmStorage:
    """A storage (``SYNO.Virtualization.API.Storage``, ``list``).

    Sizes are only available when the host is not missing.
    """

    id: str
    name: str
    # See VMM_STORAGE_STATES.
    status: str
    size_mb: int | None = None
    used_mb: int | None = None
    host_name: str | None = None
    volume_path: str | None = None

    @classmethod
    def from_api(cls, data: Any) -> SynoVmStorage:
        """Create from a ``<storage>`` object."""
        storage_id, name, status = _vmm_object(data, "storage_id", "storage_name")
        return cls(
            id=storage_id,
            name=name,
            status=status,
            size_mb=_field(data, "size", int),
            used_mb=_field(data, "used", int),
            host_name=_field(data, "host_name", str),
            volume_path=_field(data, "volume_path", str),
        )


@dataclass(frozen=True, slots=True)
class SynoDownloadInfo:
    """Download Station itself (``SYNO.DownloadStation.Info``, ``getinfo``)."""

    version_string: str | None = None
    # Whether the account may read and change the settings of Download Station
    # ("admin only" in the guide), e.g. the schedule.
    is_manager: bool = False

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> SynoDownloadInfo:
        """Create from the ``data`` object of the response."""
        return cls(
            version_string=_field(data, "version_string", str),
            is_manager=_field(data, "is_manager", bool) is True,
        )


@dataclass(frozen=True, slots=True)
class SynoDownloadStatistic:
    """Total speeds in bytes per second, without eMule.

    ``SYNO.DownloadStation.Statistic``, ``getinfo``.
    """

    speed_download: int | None = None
    speed_upload: int | None = None

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> SynoDownloadStatistic:
        """Create from the ``data`` object of the response."""
        return cls(
            speed_download=_field(data, "speed_download", int),
            speed_upload=_field(data, "speed_upload", int),
        )


@dataclass(frozen=True, slots=True)
class SynoDownloadTask:
    """A download task (``SYNO.DownloadStation.Task``, ``list``).

    Only ID and state are kept: title, address and owner of a task can be
    personal and are not needed.
    """

    id: str
    # See DS_TASK_STATES.
    status: str

    @classmethod
    def from_api(cls, data: Any) -> SynoDownloadTask:
        """Create from a ``<Task Object>``."""
        if not isinstance(data, Mapping):
            raise SynoResponseError("entry is not an object")
        for key in ("id", "status"):
            if not _field(data, key, str):
                raise SynoResponseError(f"field '{key}' is missing")
        return cls(id=data["id"], status=data["status"])


@dataclass(frozen=True, slots=True)
class SynoContainer:
    """A container (``SYNO.Docker.Container``, ``list``).

    Only what the entities need. Environment variables, command and labels
    of a container can hold secrets and are not kept.
    """

    # Actions take the name; it also identifies the container.
    name: str
    # See DOCKER_CONTAINER_STATES.
    status: str
    image: str | None = None
    # True if the container belongs to a Synology package.
    is_package: bool | None = None
    # ID of Docker; projects name their containers by it.
    id: str | None = None

    @classmethod
    def from_api(cls, data: Any) -> SynoContainer:
        """Create from an entry of ``containers``."""
        if not isinstance(data, Mapping):
            raise SynoResponseError("container is not an object")
        name = _field(data, "name", str)
        if not name:
            raise SynoResponseError("container without name")
        state = _field(data, "State", Mapping)
        status = _field(state, "Status", str) if state else None
        if status not in DOCKER_CONTAINER_STATES:
            # The coarse state of DSM: "running" or "stopped".
            status = _field(data, "status", str)
        if not status:
            raise SynoResponseError("container without status")
        return cls(
            name=name,
            status=status,
            image=_field(data, "image", str),
            is_package=_field(data, "is_package", bool),
            id=_field(data, "id", str),
        )


@dataclass(frozen=True, slots=True)
class SynoProject:
    """A Compose project (``SYNO.Docker.Project``, ``list``).

    Only what the entities need. The Compose file can hold passwords and is
    never requested.
    """

    # Actions take the ID.
    id: str
    name: str
    # See DOCKER_PROJECT_STATES.
    status: str
    # IDs of the containers of the project.
    container_ids: tuple[str, ...] = ()

    @classmethod
    def from_api(cls, data: Any) -> SynoProject:
        """Create from a value of the response of ``list``."""
        if not isinstance(data, Mapping):
            raise SynoResponseError("project is not an object")
        project_id = _field(data, "id", str)
        name = _field(data, "name", str)
        status = _field(data, "status", str)
        if not project_id or not name or not status:
            raise SynoResponseError("project without id, name or status")
        ids = _field(data, "containerIds", list) or []
        return cls(
            id=project_id,
            name=name,
            status=status.lower(),
            container_ids=tuple(item for item in ids if isinstance(item, str)),
        )


@dataclass(frozen=True, slots=True)
class SynoContainerResource:
    """Load of a container (``SYNO.Docker.Container.Resource``, ``get``)."""

    name: str
    # Presumably percent; the unit is not documented.
    cpu: float | None = None
    memory_bytes: int | None = None
    memory_percent: float | None = None

    @classmethod
    def from_api(cls, data: Any) -> SynoContainerResource:
        """Create from an entry of ``resources``."""
        if not isinstance(data, Mapping):
            raise SynoResponseError("resource is not an object")
        name = _field(data, "name", str)
        if not name:
            raise SynoResponseError("resource without name")
        return cls(
            name=name,
            cpu=_field(data, "cpu", (int, float)),
            memory_bytes=_field(data, "memory", int),
            memory_percent=_field(data, "memoryPercent", (int, float)),
        )


class SynoApiClient:
    """Client for the DSM Web API of one NAS."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        port: int,
        username: str,
        password: str,
        verify_ssl: bool = True,
        device_id: str | None = None,
    ) -> None:
        """Initialize the client. No request is made here."""
        self._session = session
        self._base_url = URL.build(scheme="https", host=host, port=port)
        self._username = username
        self._password = password
        self._verify_ssl = verify_ssl
        self._device_id = device_id
        # Session name (None: general session) -> session ID and SynoToken.
        self._sessions: dict[str | None, tuple[str, str | None]] = {}
        self._apis: dict[str, SynoApiInfo] = {}

    @property
    def device_id(self) -> str | None:
        """Device ID that replaces the 2-factor code, None without 2FA."""
        return self._device_id

    async def _async_request(
        self,
        path: str,
        params: Mapping[str, Any],
        session_params: Mapping[str, str] | None = None,
        timeout: aiohttp.ClientTimeout = REQUEST_TIMEOUT,
    ) -> Any:
        """Send one request and return the ``data`` of a successful response.

        ``params`` are sent as body, ``session_params`` (session ID and
        SynoToken) in the URL. Guide, "Making API Requests" and "Parsing API
        Response". APIs with a CGI of their own (not ``entry.cgi``, e.g.
        ``DownloadStation/info.cgi``) get everything in the URL of a GET
        request, the only form their guides show. The login never does: it
        carries the password.
        """
        api = params["api"]
        url = self._base_url / "webapi" / path
        # None = default verification, False = no verification.
        ssl = None if self._verify_ssl else False
        if api != API_AUTH and not path.endswith(API_INFO_PATH):
            request = self._session.get(
                url,
                params={**params, **(session_params or {})},
                timeout=timeout,
                ssl=ssl,
            )
        else:
            request = self._session.post(
                url,
                data=params,
                params=session_params,
                timeout=timeout,
                ssl=ssl,
            )
        try:
            async with request as response:
                if response.status != 200:
                    raise SynoApiError(f"{api}: HTTP status {response.status}")
                payload = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            # Only the type: the text of the error can contain the host.
            raise SynoCannotConnect(f"{api}: {type(err).__name__}") from err
        except ValueError as err:
            raise SynoResponseError(f"{api}: response is not JSON") from err

        if not isinstance(payload, Mapping) or "success" not in payload:
            raise SynoResponseError(f"{api}: unexpected response")
        if payload["success"] is not True:
            error = payload.get("error")
            code = error.get("code") if isinstance(error, Mapping) else None
            code = code if isinstance(code, int) else 0
            if code in BUSY_ERRORS:
                raise SynoCannotConnect(f"{api}: the NAS is busy (error code {code})")
            raise SynoErrorCode(api, code)
        return payload.get("data")

    async def _async_discover(self) -> None:
        """Read path, version and request format of the used APIs (step 1).

        ``SYNO.API.Info``, method ``query``.
        """
        data = await self._async_request(
            API_INFO_PATH,
            {
                "api": API_INFO,
                "version": API_INFO_VERSION,
                "method": "query",
                "query": ",".join(API_VERSIONS),
            },
        )
        apis: dict[str, SynoApiInfo] = {}
        for api, version in API_VERSIONS.items():
            info = data.get(api) if isinstance(data, Mapping) else None
            if info is None:
                # Not offered by this NAS, e.g. the package is not installed.
                continue
            if not isinstance(info, Mapping):
                raise SynoResponseError(f"{api}: unexpected API information")
            path = _field(info, "path", str)
            max_version = _field(info, "maxVersion", int)
            if not path or not max_version:
                raise SynoResponseError(f"{api}: unexpected API information")
            version = min(version, max_version)
            if version < (_field(info, "minVersion", int) or 1):
                raise SynoResponseError(f"{api}: no supported version on this NAS")
            apis[api] = SynoApiInfo(
                path, version, _field(info, "requestFormat", str) == "JSON"
            )
        self._apis = apis

    def _api(self, api: str) -> SynoApiInfo:
        """Return where an API lives; an error if the NAS does not offer it."""
        if (info := self._apis.get(api)) is None:
            raise SynoResponseError(f"{api} is not available on this NAS")
        return info

    async def async_get_available_apis(self, apis: Iterable[str]) -> set[str]:
        """Return which of the given APIs the NAS offers.

        ``SYNO.API.Info``, method ``query``. APIs of packages that are not
        installed are missing in the response. Needs no session.
        """
        apis = set(apis)
        data = await self._async_request(
            API_INFO_PATH,
            {
                "api": API_INFO,
                "version": API_INFO_VERSION,
                "method": "query",
                "query": ",".join(sorted(apis)),
            },
        )
        if not isinstance(data, Mapping):
            raise SynoResponseError(f"{API_INFO}: unexpected response")
        return {api for api in apis if isinstance(data.get(api), Mapping)}

    async def async_login(
        self, otp_code: str | None = None, session: str | None = None
    ) -> None:
        """Open a session (step 2).

        ``SYNO.API.Auth``, method ``login``. With ``otp_code`` DSM is asked for
        a device token; the device ID is then available as ``device_id`` and
        must be stored, it replaces the code at later logins. ``session`` is
        the "login session name for DSM applications" some packages require
        (see ``API_SESSIONS``); without it the general session is opened.
        """
        self._sessions.pop(session, None)
        if not self._apis:
            await self._async_discover()
        auth = self._api(API_AUTH)
        params: dict[str, Any] = {
            "api": API_AUTH,
            "version": auth.version,
            "method": "login",
            "account": self._username,
            "passwd": self._password,
            # Session ID in the response instead of a cookie.
            "format": "sid",
        }
        if session:
            params["session"] = session
        with_tokens = auth.version >= AUTH_VERSION_TOKENS
        if with_tokens:
            params["enable_syno_token"] = "yes"
        if otp_code:
            params["otp_code"] = otp_code
            if with_tokens:
                params["enable_device_token"] = "yes"
                params["device_name"] = DEVICE_NAME
        elif self._device_id and with_tokens:
            params["device_name"] = DEVICE_NAME
            params["device_id"] = self._device_id
        try:
            data = await self._async_request(auth.path, params)
        except SynoErrorCode as err:
            reason = AUTH_ERRORS.get(err.code)
            if reason is None:
                raise
            if reason == "otp_required":
                raise SynoOtpRequired(reason) from err
            if reason == "permission_denied" and session:
                # The account works, it only may not use this package.
                raise SynoPermissionDenied(
                    f"login for the session {session} refused (error code {err.code})"
                ) from err
            raise SynoInvalidAuth(reason) from err
        sid = _field(data, "sid", str) if isinstance(data, Mapping) else None
        if not sid:
            raise SynoResponseError(f"{API_AUTH}: no session ID in response")
        # The SynoToken is optional: only returned if DSM protects against CSRF.
        self._sessions[session] = (sid, _field(data, "synotoken", str) or None)
        if otp_code and with_tokens and (did := _field(data, "did", str)):
            self._device_id = did

    def _session_params(self, session: str | None = None) -> dict[str, str]:
        """Return session ID and, if DSM issued one, the SynoToken."""
        sid, syno_token = self._sessions[session]
        params: dict[str, str] = {"_sid": sid}
        if syno_token:
            params["SynoToken"] = syno_token
        return params

    async def async_logout(self) -> None:
        """Close all open sessions (step 4).

        ``SYNO.API.Auth``, method ``logout``. Every session is tried; the
        last error is raised afterwards.
        """
        error: SynoApiError | None = None
        for session in list(self._sessions):
            params: dict[str, Any] = {
                "api": API_AUTH,
                "version": self._apis[API_AUTH].version,
                "method": "logout",
            }
            if session:
                params["session"] = session
            session_params = self._session_params(session)
            del self._sessions[session]
            try:
                await self._async_request(
                    self._apis[API_AUTH].path, params, session_params
                )
            except SynoApiError as err:
                error = err
        if error:
            raise error

    async def _async_call(
        self,
        api: str,
        method: str,
        *,
        timeout: aiohttp.ClientTimeout = REQUEST_TIMEOUT,
        **params: Any,
    ) -> Any:
        """Call an API method in the session (step 3); log in (again) if needed."""
        session = API_SESSIONS.get(api)
        for attempt in range(2):
            if session not in self._sessions:
                await self.async_login(session=session)
            info = self._api(api)
            # "use the JSON encoder for all other parameter values"
            encoded = (
                {key: json.dumps(value) for key, value in params.items()}
                if info.json_parameters
                else params
            )
            try:
                return await self._async_request(
                    info.path,
                    {
                        "api": api,
                        "version": info.version,
                        "method": method,
                        **encoded,
                    },
                    self._session_params(session),
                    timeout,
                )
            except SynoErrorCode as err:
                if err.code == ERROR_NO_PERMISSION:
                    raise SynoPermissionDenied(
                        f"{api} {method} refused (error code {err.code})"
                    ) from err
                if err.code not in SESSION_ERRORS or attempt:
                    raise
                # Session expired or was closed by DSM: log in once more.
                _LOGGER.debug("Session is no longer valid, logging in again")
                del self._sessions[session]
        raise AssertionError("unreachable")  # pragma: no cover

    async def async_get_system_info(self) -> SynoSystemInfo:
        """Return model, serial number, DSM version and temperature.

        ``SYNO.DSM.Info``, method ``getinfo``. This API is not part of
        Synology's public API guides (see ``docs/synology/README.md``).
        """
        data = await self._async_call(API_DSM_INFO, "getinfo")
        if not isinstance(data, Mapping):
            raise SynoResponseError(f"{API_DSM_INFO}: unexpected response")
        return SynoSystemInfo.from_api(data)

    async def async_get_utilization(self) -> SynoUtilization:
        """Return the load of CPU, memory and network.

        ``SYNO.Core.System.Utilization``, method ``get``. This API is not part
        of Synology's public API guides (see ``docs/synology/README.md``).
        """
        return SynoUtilization.from_api(await self._async_call(API_UTILIZATION, "get"))

    async def async_get_storage(self) -> SynoStorage:
        """Return the volumes and drives of the NAS.

        ``SYNO.Storage.CGI.Storage``, method ``load_info``. This API is not
        part of Synology's public API guides (see ``docs/synology/README.md``).
        Entries that cannot be read are skipped; the log names the field,
        never a value.
        """
        data = await self._async_call(API_STORAGE, "load_info")
        lists = (
            [_field(data, key, list) for key in ("volumes", "disks")]
            if isinstance(data, Mapping)
            else [None, None]
        )
        if lists == [None, None]:
            raise SynoResponseError(f"{API_STORAGE}: unexpected response")

        def parse[T: (SynoVolume, SynoDisk)](
            entries: list[Any] | None, create: Callable[[Any], T]
        ) -> dict[str, T]:
            result: dict[str, T] = {}
            for entry in entries or ():
                try:
                    item = create(entry)
                except SynoResponseError as err:
                    _LOGGER.debug("%s: entry skipped: %s", API_STORAGE, err)
                    continue
                result[item.id] = item
            return result

        return SynoStorage(
            volumes=parse(lists[0], SynoVolume.from_api),
            disks=parse(lists[1], SynoDisk.from_api),
            field_types={
                kind: {
                    str(key): type(value).__name__
                    for entry in entries or ()
                    if isinstance(entry, Mapping)
                    for key, value in sorted(entry.items(), key=str)
                }
                for kind, entries in zip(("volumes", "disks"), lists, strict=True)
            },
        )

    async def async_get_dsm_update(self) -> SynoDsmUpdate:
        """Return whether DSM found an update for itself.

        ``SYNO.Core.Upgrade.Server``, method ``check``. This API is not part
        of Synology's public API guides (see ``docs/synology/README.md``).
        """
        return SynoDsmUpdate.from_api(await self._async_call(API_UPGRADE, "check"))

    async def _async_get_vmm_list[T](
        self, api: str, key: str, parse: Callable[[Mapping[str, Any]], T]
    ) -> list[T]:
        """Call the ``list`` method of a Virtual Machine Manager API.

        Entries that cannot be read are skipped; the log names the field,
        never a value.
        """
        data = await self._async_call(api, "list")
        entries = data.get(key) if isinstance(data, Mapping) else None
        if not isinstance(entries, list):
            raise SynoResponseError(f"{api}: unexpected response")
        result: list[T] = []
        for entry in entries:
            try:
                result.append(parse(entry))
            except SynoResponseError as err:
                _LOGGER.debug("%s: entry skipped: %s", api, err)
        return result

    async def async_get_vmm_guests(self) -> list[SynoVmGuest]:
        """Return all virtual machines.

        ``SYNO.Virtualization.API.Guest``, method ``list``.
        """
        return await self._async_get_vmm_list(
            API_VMM_GUEST, "guests", SynoVmGuest.from_api
        )

    async def async_get_vmm_hosts(self) -> list[SynoVmHost]:
        """Return all hosts of the Virtual Machine Manager cluster.

        ``SYNO.Virtualization.API.Host``, method ``list``.
        """
        return await self._async_get_vmm_list(
            API_VMM_HOST, "hosts", SynoVmHost.from_api
        )

    async def async_get_vmm_storages(self) -> list[SynoVmStorage]:
        """Return all storages of Virtual Machine Manager.

        ``SYNO.Virtualization.API.Storage``, method ``list``.
        """
        return await self._async_get_vmm_list(
            API_VMM_STORAGE, "storages", SynoVmStorage.from_api
        )

    async def async_vmm_guest_action(self, guest_id: str, action: str) -> None:
        """Power on, shut down or force power off a virtual machine.

        ``SYNO.Virtualization.API.Guest.Action``, methods ``poweron``,
        ``shutdown`` (turn off) and ``poweroff`` (force power off). Without a
        host the cluster setting decides where the machine is powered on.
        A machine that already is in the requested state is not an error.
        """
        if action not in VMM_GUEST_ACTIONS:
            raise ValueError(f"unknown action {action}")
        try:
            await self._async_call(API_VMM_GUEST_ACTION, action, guest_id=guest_id)
        except SynoErrorCode as err:
            if err.code == VMM_ALREADY_DONE[action]:
                _LOGGER.debug("%s: nothing to do (error code %s)", action, err.code)
                return
            raise SynoVmmError(err.code) from err

    async def async_vmm_set_autorun(self, guest_id: str, autorun: int) -> None:
        """Set whether a virtual machine starts with the host.

        ``SYNO.Virtualization.API.Guest``, method ``set``, parameter
        ``autorun`` (0: off, 1: last state, 2: on).
        """
        if autorun not in VMM_AUTORUN:
            raise ValueError(f"unknown autorun value {autorun}")
        try:
            await self._async_call(
                API_VMM_GUEST, "set", guest_id=guest_id, autorun=autorun
            )
        except SynoErrorCode as err:
            raise SynoVmmError(err.code) from err

    async def _async_get_ds_object(self, api: str, method: str) -> Mapping[str, Any]:
        """Call a method of a Download Station API that returns one object."""
        data = await self._async_call(api, method)
        if not isinstance(data, Mapping):
            raise SynoResponseError(f"{api}: unexpected response")
        return data

    async def async_get_download_info(self) -> SynoDownloadInfo:
        """Return version of Download Station and whether the account manages it.

        ``SYNO.DownloadStation.Info``, method ``getinfo``.
        """
        return SynoDownloadInfo.from_api(
            await self._async_get_ds_object(API_DS_INFO, "getinfo")
        )

    async def async_get_download_statistic(self) -> SynoDownloadStatistic:
        """Return the total download and upload speed.

        ``SYNO.DownloadStation.Statistic``, method ``getinfo``.
        """
        return SynoDownloadStatistic.from_api(
            await self._async_get_ds_object(API_DS_STATISTIC, "getinfo")
        )

    async def async_get_download_tasks(self) -> list[SynoDownloadTask]:
        """Return all download tasks the account can see.

        ``SYNO.DownloadStation.Task``, method ``list`` (without ``limit``:
        all tasks). Entries that cannot be read are skipped; the log names
        the field, never a value.
        """
        data = await self._async_get_ds_object(API_DS_TASK, "list")
        entries = data.get("tasks")
        if not isinstance(entries, list):
            raise SynoResponseError(f"{API_DS_TASK}: unexpected response")
        tasks: list[SynoDownloadTask] = []
        for entry in entries:
            try:
                tasks.append(SynoDownloadTask.from_api(entry))
            except SynoResponseError as err:
                _LOGGER.debug("%s: entry skipped: %s", API_DS_TASK, err)
        return tasks

    async def async_get_download_schedule(self) -> bool | None:
        """Return whether the download schedule is enabled.

        ``SYNO.DownloadStation.Schedule``, method ``getconfig`` ("admin
        only"). None if the response does not say.
        """
        data = await self._async_get_ds_object(API_DS_SCHEDULE, "getconfig")
        return _field(data, "enabled", bool)

    async def async_set_download_schedule(self, enabled: bool) -> None:
        """Enable or disable the download schedule.

        ``SYNO.DownloadStation.Schedule``, method ``setconfig``, parameter
        ``enabled`` ("admin only").
        """
        await self._async_call(
            API_DS_SCHEDULE, "setconfig", enabled="true" if enabled else "false"
        )

    async def async_download_task_action(
        self, action: str, task_ids: Iterable[str]
    ) -> None:
        """Pause or resume download tasks.

        ``SYNO.DownloadStation.Task``, methods ``pause`` and ``resume``,
        parameter ``id`` (task IDs separated by ","). The response lists an
        error code per task. A task that cannot be paused or resumed in its
        current state (405) is not an error; any other code is.
        """
        if action not in DS_TASK_ACTIONS:
            raise ValueError(f"unknown action {action}")
        if not (ids := list(task_ids)):
            return
        data = await self._async_call(API_DS_TASK, action, id=",".join(ids))
        if not isinstance(data, list):
            raise SynoResponseError(f"{API_DS_TASK}: unexpected response")
        codes = [
            code
            for entry in data
            if isinstance(entry, Mapping)
            and (code := _field(entry, "error", int))
            and code != DS_ERROR_INVALID_ACTION
        ]
        if codes:
            raise SynoDownloadTaskError(codes, len(codes))

    async def async_create_download_task(
        self, uri: str, destination: str | None = None
    ) -> None:
        """Add download tasks from one or more addresses.

        ``SYNO.DownloadStation.Task``, method ``create``, parameters ``uri``
        ("HTTP/FTP/magnet/ED2K links or the file path starting with a shared
        folder, separated by ','", version 3 and later) and ``destination``
        ("path starting with a shared folder"; without it the default folder
        of Download Station). The response is empty: the IDs of the new tasks
        are not returned. The guide shows this method as POST; it is sent
        like every other request to the CGI of Download Station, the form a
        real NAS accepted. The address is only passed on, never logged.
        """
        if not self._apis:
            await self._async_discover()
        if self._api(API_DS_TASK).version < DS_CREATE_URI_VERSION:
            raise SynoResponseError(
                f"{API_DS_TASK}: create with an address needs version "
                f"{DS_CREATE_URI_VERSION}"
            )
        params = {"uri": uri}
        if destination:
            params["destination"] = destination
        try:
            await self._async_call(API_DS_TASK, "create", **params)
        except SynoErrorCode as err:
            raise SynoDownloadCreateError(err.code) from err

    async def _async_get_docker_list[T](
        self, api: str, method: str, key: str, parse: Callable[[Any], T], **params: Any
    ) -> list[T]:
        """Call a method of a Container Manager API that returns a list.

        Entries that cannot be read are skipped; the log names the field,
        never a value.
        """
        data = await self._async_call(api, method, **params)
        entries = data.get(key) if isinstance(data, Mapping) else None
        if not isinstance(entries, list):
            raise SynoResponseError(f"{api}: unexpected response")
        result: list[T] = []
        for entry in entries:
            try:
                result.append(parse(entry))
            except SynoResponseError as err:
                _LOGGER.debug("%s: entry skipped: %s", api, err)
        return result

    async def async_get_containers(self) -> list[SynoContainer]:
        """Return all containers of Container Manager, running or not.

        ``SYNO.Docker.Container``, method ``list``, parameters ``limit``
        (-1: all), ``offset`` and ``type`` (``all``). This API is not part of
        Synology's public API guides (see
        ``docs/synology/container-manager-api.md``).
        """
        return await self._async_get_docker_list(
            API_DOCKER_CONTAINER,
            "list",
            "containers",
            SynoContainer.from_api,
            limit=-1,
            offset=0,
            type="all",
        )

    async def async_get_container_resources(self) -> list[SynoContainerResource]:
        """Return CPU and memory load of all containers.

        ``SYNO.Docker.Container.Resource``, method ``get``. This API is not
        part of Synology's public API guides (see
        ``docs/synology/container-manager-api.md``).
        """
        return await self._async_get_docker_list(
            API_DOCKER_RESOURCE, "get", "resources", SynoContainerResource.from_api
        )

    async def async_container_action(self, name: str, action: str) -> None:
        """Start, stop or restart a container.

        ``SYNO.Docker.Container``, methods ``start``, ``stop`` and
        ``restart``, parameter ``name``. DSM only answers once the container
        has changed its state, hence the long time limit. This API is not
        part of Synology's public API guides (see
        ``docs/synology/container-manager-api.md``).
        """
        if action not in DOCKER_CONTAINER_ACTIONS:
            raise ValueError(f"unknown action {action}")
        try:
            await self._async_call(
                API_DOCKER_CONTAINER, action, timeout=DOCKER_ACTION_TIMEOUT, name=name
            )
        except SynoErrorCode as err:
            raise SynoContainerError(err.code) from err

    async def async_get_projects(self) -> list[SynoProject] | None:
        """Return the Compose projects, None if the NAS has no projects.

        ``SYNO.Docker.Project``, method ``list``. The response is an object
        with the project ID as key, not a list. Only Container Manager has
        this API, the older package "Docker" does not. It is not part of
        Synology's public API guides (see
        ``docs/synology/container-manager-api.md``).
        """
        if not self._apis:
            await self._async_discover()
        if API_DOCKER_PROJECT not in self._apis:
            return None
        data = await self._async_call(API_DOCKER_PROJECT, "list")
        if not isinstance(data, Mapping):
            raise SynoResponseError(f"{API_DOCKER_PROJECT}: unexpected response")
        result: list[SynoProject] = []
        for entry in data.values():
            try:
                result.append(SynoProject.from_api(entry))
            except SynoResponseError as err:
                _LOGGER.debug("%s: entry skipped: %s", API_DOCKER_PROJECT, err)
        return result

    async def async_project_action(self, project_id: str, action: str) -> None:
        """Start or stop a Compose project.

        ``SYNO.Docker.Project``, methods ``start`` and ``stop``, parameter
        ``id``. Like the actions of a container they can take a while, hence
        the long time limit. This API is not part of Synology's public API
        guides (see ``docs/synology/container-manager-api.md``).
        """
        if action not in DOCKER_PROJECT_ACTIONS:
            raise ValueError(f"unknown action {action}")
        try:
            await self._async_call(
                API_DOCKER_PROJECT,
                action,
                timeout=DOCKER_ACTION_TIMEOUT,
                id=project_id,
            )
        except SynoErrorCode as err:
            raise SynoContainerError(err.code) from err


def async_create_api_client(
    hass: HomeAssistant, data: Mapping[str, Any]
) -> SynoApiClient:
    """Create a client from config entry data."""
    return SynoApiClient(
        async_get_clientsession(hass),
        data[CONF_HOST],
        data[CONF_PORT],
        data[CONF_USERNAME],
        data[CONF_PASSWORD],
        data[CONF_VERIFY_SSL],
        data.get(CONF_DEVICE_ID),
    )
