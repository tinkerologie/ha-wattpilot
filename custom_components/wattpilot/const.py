"""Constants for Fronius Wattpilot."""

from __future__ import annotations

from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "wattpilot"
SUPPORTED_PLATFORMS: Final[list[Platform]] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TIME,
    Platform.UPDATE,
]

DEFAULT_NAME: Final = "Wattpilot"
CONF_CLOUD_API: Final = "cloud_api"
CONF_CLOUD: Final = "cloud"
CONF_CONNECTION: Final = "connection"
CONF_LOCAL: Final = "local"
CONF_SERIAL: Final = "serial"

DEFAULT_TIMEOUT: Final = 15
# Seconds between two state writes whose value did not change (attribute-only updates)
ATTR_ONLY_WRITE_INTERVAL: Final = 60
# Seconds between steady-state writes for the last_message diagnostic sensor
LAST_MESSAGE_WRITE_INTERVAL: Final = 30

EVENT_PROPS_ID: Final = DOMAIN + "_property_message"
EVENT_PROPS: Final = ["ftt", "cak"]

CLOUD_API_URL_PREFIX: Final = "https://"
CLOUD_API_URL_POSTFIX: Final = ".api.v3.go-e.io/api/"
