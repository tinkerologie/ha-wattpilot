"""DataUpdateCoordinator for the Fronius Wattpilot integration."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from datetime import timedelta
from typing import TYPE_CHECKING, Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_LOGGER: Final = logging.getLogger(__name__)

# Default intervals - None for push-based updates
DEFAULT_UPDATE_INTERVAL: Final = None  # Push-based, no polling needed
ERROR_UPDATE_INTERVAL: Final = timedelta(minutes=5)


class WattpilotCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """
    Coordinator for Wattpilot charger data.

    This coordinator wraps the WebSocket push-based updates from the Wattpilot
    charger. It provides:
    - Centralized availability handling
    - Coordinated entity updates
    - Error state management
    - Logging when device becomes unavailable
    """

    def __init__(
        self,
        hass: HomeAssistant,
        charger: Any,
        config_entry: ConfigEntry,
    ) -> None:
        """Initialize the coordinator."""
        self.charger = charger
        self._failed_update_count = 0
        self._max_failed_updates = 3
        self._unavailable_logged = False
        self._message_listeners: set[Callable[[], None]] = set()

        # Get charger identifiers for logging
        self.charger_name = getattr(charger, "name", "Unknown")
        self.charger_serial = getattr(charger, "serial", "Unknown")

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.charger_serial}",
            config_entry=config_entry,
            update_interval=DEFAULT_UPDATE_INTERVAL,  # Push-based, no polling
        )

        _LOGGER.debug(
            "WattpilotCoordinator initialized for %s (%s)",
            self.charger_name,
            self.charger_serial,
        )

    @property
    def failed_update_count(self) -> int:
        """Return how many refreshes failed in a row."""
        return self._failed_update_count

    @property
    def available(self) -> bool:
        """Return if the charger is available."""
        return bool(
            getattr(self.charger, "connected", False)
            and getattr(self.charger, "properties_initialized", False)
        )

    @callback
    def async_set_updated_data(self, data: dict[str, Any]) -> None:
        """
        Manually update data and notify listeners.

        Called from property update handler when WebSocket pushes new data.
        """
        self._failed_update_count = 0
        super().async_set_updated_data(data)

    @callback
    def async_add_message_listener(
        self, listener: Callable[[], None]
    ) -> Callable[[], None]:
        """Register a lightweight listener invoked on any incoming WebSocket message."""
        self._message_listeners.add(listener)

        @callback
        def _remove() -> None:
            self._message_listeners.discard(listener)

        return _remove

    @callback
    def async_handle_message(self, _message: Mapping[str, Any] | None = None) -> None:
        """Notify lightweight liveness listeners when any WebSocket frame arrives."""
        if not self.available or not self._message_listeners:
            return
        for listener in tuple(self._message_listeners):
            listener()

    @callback
    def async_handle_property_update(self, identifier: str, value: Any) -> None:
        """
        Handle a property update from the charger.

        This is called when the WebSocket receives a property update.
        """
        if not self.available:
            _LOGGER.debug(
                "Ignoring property update %s for %s (%s) while unavailable",
                identifier,
                self.charger_name,
                self.charger_serial,
            )
            return

        current_data: dict[str, Any] = self.data or {}
        updated_data = dict(current_data)
        updated_data[identifier] = value

        # Mark update success and notify listeners via coordinator helper
        self.async_set_updated_data(updated_data)

    @callback
    def async_handle_connection_change(self, connected: bool) -> None:
        """Handle WebSocket connection-state transitions from the charger."""
        if not connected:
            if not self._unavailable_logged:
                _LOGGER.warning(
                    "Charger %s (%s) disconnected",
                    self.charger_name,
                    self.charger_serial,
                )
                self._unavailable_logged = True
            else:
                _LOGGER.debug(
                    "Charger %s (%s) disconnected; invalidating coordinator data",
                    self.charger_name,
                    self.charger_serial,
                )
            self.data = {}
            self.last_update_success = False
            self.async_update_listeners()
            return

        if self._unavailable_logged:
            _LOGGER.info(
                "Charger %s (%s) reconnected",
                self.charger_name,
                self.charger_serial,
            )
            self._unavailable_logged = False
        else:
            _LOGGER.debug(
                "Charger %s (%s) connected; refreshing coordinator data from session snapshot",
                self.charger_name,
                self.charger_serial,
            )
        all_props = getattr(self.charger, "all_properties", None)
        fresh_data = dict(all_props) if isinstance(all_props, Mapping) else {}
        self.async_set_updated_data(fresh_data)

    async def _async_update_data(self) -> dict[str, Any]:
        """
        Fetch data from the charger.

        For push-based updates, this primarily validates connection state.
        This method is called during initial refresh or manual refresh requests.
        """
        if not self.available:
            self._failed_update_count += 1
            if self._failed_update_count >= self._max_failed_updates:
                _LOGGER.warning(
                    "Charger %s (%s) is unavailable after %d attempts",
                    self.charger_name,
                    self.charger_serial,
                    self._failed_update_count,
                )
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="charger_unavailable",
                translation_placeholders={
                    "name": self.charger_name,
                    "serial": self.charger_serial,
                },
            )

        # Return current properties from charger
        try:
            all_props = getattr(self.charger, "all_properties", {})
            if all_props is None:
                all_props = {}
            # Reset failure counter on successful fetch
            self._failed_update_count = 0
            return dict(all_props)
        except Exception as err:
            self._failed_update_count += 1
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err
