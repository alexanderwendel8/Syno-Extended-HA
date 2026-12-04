"""Constants for the Syno Extended integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "syno_extended"

# DSM default port for HTTPS. Plain HTTP (5000) is not supported, because the
# password would be sent unencrypted.
DEFAULT_PORT: Final = 5001
DEFAULT_VERIFY_SSL: Final = True

# Polling interval in seconds. The DSM Web API offers no push mechanism.
DEFAULT_SCAN_INTERVAL: Final = 60
