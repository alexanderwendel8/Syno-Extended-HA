"""Constants for the Syno Extended integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "syno_extended"
MANUFACTURER: Final = "Synology"

# DSM default port for HTTPS. Plain HTTP (5000) is not supported, because the
# password would be sent unencrypted.
DEFAULT_PORT: Final = 5001
DEFAULT_VERIFY_SSL: Final = True

# API groups the user can turn on or off after the connection was set up. The
# general information about the NAS (SYNO.DSM.Info) is always used and no group.
CONF_API_GROUPS: Final = "api_groups"
GROUP_CONTAINER_MANAGER: Final = "container_manager"
GROUP_DOWNLOAD_STATION: Final = "download_station"
GROUP_DSM_UPDATE: Final = "dsm_update"
GROUP_STORAGE: Final = "storage"
GROUP_UTILIZATION: Final = "utilization"
GROUP_VIRTUAL_MACHINE_MANAGER: Final = "virtual_machine_manager"
# Group -> API that tells whether the NAS offers the group (SYNO.API.Info), i.e.
# whether the package is installed. Names from the official guides
# ("Download Station Web API", "Virtual Machine Manager API Guide"). Container
# Manager has no official guide; see docs/synology/container-manager-api.md.
API_GROUPS: Final[dict[str, str]] = {
    GROUP_CONTAINER_MANAGER: "SYNO.Docker.Container",
    GROUP_DOWNLOAD_STATION: "SYNO.DownloadStation.Info",
    GROUP_VIRTUAL_MACHINE_MANAGER: "SYNO.Virtualization.API.Guest",
    # Functions of DSM itself, not of a package. They are groups because their
    # APIs are undocumented and presumably need an administrator account.
    GROUP_UTILIZATION: "SYNO.Core.System.Utilization",
    GROUP_STORAGE: "SYNO.Storage.CGI.Storage",
    GROUP_DSM_UPDATE: "SYNO.Core.Upgrade.Server",
}

# Polling interval in seconds. The DSM Web API offers no push mechanism.
DEFAULT_SCAN_INTERVAL: Final = 60
