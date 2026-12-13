"""Tests for the WattpilotCoordinator."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.wattpilot.coordinator import WattpilotCoordinator

from .fixtures import get_charger_properties

if TYPE_CHECKING:
    from collections.abc import Generator


class TestWattpilotCoordinator:
    """Test suite for WattpilotCoordinator."""

    @pytest.fixture
    def mock_hass(self) -> MagicMock:
        """Create a mock Home Assistant instance."""
        hass = MagicMock()
        hass.loop = MagicMock()
        hass.data = {}
        hass.async_create_task = MagicMock()
        return hass

    @pytest.fixture
    def mock_entry(self) -> MagicMock:
        """Create a mock config entry."""
        entry = MagicMock()
        entry.entry_id = "test_entry_id"
        entry.data = {"friendly_name": "Test Wattpilot"}
        return entry

    @pytest.fixture
    def mock_charger(self) -> MagicMock:
        """Create a mock charger."""
        charger = MagicMock()
        charger.serial = "12345678"
        charger.name = "Test Wattpilot"
        charger.firmware = "40.7"
        charger.connected = True
        charger.properties_initialized = True
        charger.all_properties = get_charger_properties()
        return charger

    @pytest.fixture
    def coordinator(
        self, mock_hass: MagicMock, mock_entry: MagicMock, mock_charger: MagicMock
    ) -> Generator[Any]:
        """Create a coordinator instance with mocked dependencies."""
        with patch(
            "custom_components.wattpilot.coordinator.DataUpdateCoordinator.__init__",
            return_value=None,
        ):
            from custom_components.wattpilot.coordinator import WattpilotCoordinator

            coord = WattpilotCoordinator(mock_hass, mock_charger, mock_entry)
            # Manually set attributes that would be set by parent __init__
            coord.hass = mock_hass
            coord.data = mock_charger.all_properties
            coord.last_update_success = True
            coord._listeners = {}  # Required for async_update_listeners
            coord.async_update_listeners = MagicMock()  # Mock the listener update

            def _set_updated_data(data):
                coord.data = data
                coord.async_update_listeners()

            coord.async_set_updated_data = MagicMock(side_effect=_set_updated_data)
            yield coord

    def test_coordinator_init(
        self, mock_hass: MagicMock, mock_entry: MagicMock, mock_charger: MagicMock
    ) -> None:
        """Test coordinator initialization."""
        with patch(
            "custom_components.wattpilot.coordinator.DataUpdateCoordinator.__init__",
            return_value=None,
        ):
            from custom_components.wattpilot.coordinator import WattpilotCoordinator

            coord = WattpilotCoordinator(mock_hass, mock_charger, mock_entry)
            assert coord.charger == mock_charger
            assert coord.charger_serial == mock_charger.serial

    def test_charger_property(self, coordinator: Any) -> None:
        """Test charger property accessor."""
        assert coordinator.charger is not None

    def test_available_when_connected(
        self, coordinator: Any, mock_charger: MagicMock
    ) -> None:
        """Test availability when charger is connected and initialized."""
        mock_charger.connected = True
        mock_charger.properties_initialized = True
        assert coordinator.available is True

    def test_unavailable_when_disconnected(
        self, coordinator: Any, mock_charger: MagicMock
    ) -> None:
        """Test unavailability when charger is disconnected."""
        mock_charger.connected = False
        assert coordinator.available is False

    def test_unavailable_when_not_initialized(
        self, coordinator: Any, mock_charger: MagicMock
    ) -> None:
        """Test unavailability when properties not initialized."""
        mock_charger.connected = True
        mock_charger.properties_initialized = False
        assert coordinator.available is False

    def test_handle_property_update(
        self, coordinator: Any, mock_charger: MagicMock
    ) -> None:
        """Test handling property updates."""
        # Store original data reference
        coordinator.data = dict(mock_charger.all_properties)

        coordinator.async_handle_property_update("amp", 10)

        # Verify data was updated
        assert coordinator.data["amp"] == 10

        # Verify async_update_listeners was called
        coordinator.async_update_listeners.assert_called_once()

    def test_handle_property_update_with_new_key(
        self, coordinator: Any, mock_charger: MagicMock
    ) -> None:
        """Test handling property updates with a new key."""
        # Store original data reference
        coordinator.data = dict(mock_charger.all_properties)

        coordinator.async_handle_property_update("new_prop", "new_value")

        assert coordinator.data["new_prop"] == "new_value"
        coordinator.async_update_listeners.assert_called_once()

    def test_handle_connection_change_disconnect_and_reconnect(
        self, coordinator: Any, mock_charger: MagicMock
    ) -> None:
        """Connection transitions clear data on disconnect and reload snapshot on reconnect."""
        coordinator.async_handle_connection_change(False)

        assert coordinator.data == {}
        assert coordinator.last_update_success is False
        coordinator.async_update_listeners.assert_called_once()

        coordinator.async_update_listeners.reset_mock()
        mock_charger.all_properties = {"amp": 12, "alw": False}
        coordinator.async_handle_connection_change(True)

        assert coordinator.data == {"amp": 12, "alw": False}
        coordinator.async_set_updated_data.assert_called_once_with(
            {"amp": 12, "alw": False}
        )

        # Non-mapping all_properties falls back to empty dict cleanly.
        coordinator.async_set_updated_data.reset_mock()
        mock_charger.all_properties = None
        coordinator.async_handle_connection_change(True)
        coordinator.async_set_updated_data.assert_called_once_with({})

    def test_handle_property_update_ignored_when_disconnected(
        self, coordinator: Any, mock_charger: MagicMock
    ) -> None:
        """Late property pushes after disconnect must not mutate data or flip success."""
        mock_charger.connected = False
        coordinator.async_handle_connection_change(False)
        coordinator.async_set_updated_data.reset_mock()
        coordinator.async_update_listeners.reset_mock()

        coordinator.async_handle_property_update("amp", 16)

        assert coordinator.data == {}
        assert coordinator.last_update_success is False
        coordinator.async_set_updated_data.assert_not_called()
        coordinator.async_update_listeners.assert_not_called()

    def test_handle_property_update_ignored_during_partial_fullstatus(
        self, coordinator: Any, mock_charger: MagicMock
    ) -> None:
        """Partial fullStatus pushes before properties_initialized stay ignored."""
        mock_charger.connected = True
        mock_charger.properties_initialized = False
        coordinator.data = {}
        coordinator.last_update_success = False
        coordinator.async_set_updated_data.reset_mock()
        coordinator.async_update_listeners.reset_mock()

        coordinator.async_handle_property_update("amp", 16)

        assert coordinator.data == {}
        assert coordinator.last_update_success is False
        coordinator.async_set_updated_data.assert_not_called()
        coordinator.async_update_listeners.assert_not_called()

    def test_connection_change_logs_warning_once_and_info_on_recovery(
        self,
        coordinator: Any,
        mock_charger: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Disconnect logs WARNING once and reconnect logs INFO once on recovery."""
        caplog.set_level(logging.INFO, logger="custom_components.wattpilot.coordinator")

        # Initial connected notification without prior disconnect does not log INFO.
        coordinator.async_handle_connection_change(True)
        assert not caplog.records

        # Repeated disconnects log WARNING only once.
        coordinator.async_handle_connection_change(False)
        coordinator.async_handle_connection_change(False)
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warnings) == 1
        assert "disconnected" in warnings[0].getMessage()

        # Recovery logs INFO once; subsequent connected notifications do not repeat it.
        coordinator.async_handle_connection_change(True)
        coordinator.async_handle_connection_change(True)
        infos = [r for r in caplog.records if r.levelno == logging.INFO]
        assert len(infos) == 1
        assert "reconnected" in infos[0].getMessage()

    def test_message_listeners_notify_when_available_and_unsubscribe(
        self, coordinator: Any, mock_charger: MagicMock
    ) -> None:
        """Message liveness listeners run only while available and unsubscribe cleanly."""
        listener = MagicMock()
        unsub = coordinator.async_add_message_listener(listener)

        coordinator.async_handle_message({"type": "pong"})
        assert listener.call_count == 1

        mock_charger.connected = False
        coordinator.async_handle_message({"type": "pong"})
        assert listener.call_count == 1

        mock_charger.connected = True
        unsub()
        unsub()  # Idempotent
        coordinator.async_handle_message({"type": "pong"})
        assert listener.call_count == 1


class TestCoordinatorDataFlow:
    """Test data flow through the coordinator."""

    @pytest.fixture
    def mock_hass(self) -> MagicMock:
        """Create a mock Home Assistant instance."""
        hass = MagicMock()
        hass.loop = MagicMock()
        return hass

    @pytest.fixture
    def mock_charger(self) -> MagicMock:
        """Create a mock charger with all_properties."""
        charger = MagicMock()
        charger.connected = True
        charger.properties_initialized = True
        charger.all_properties = get_charger_properties()
        return charger

    @pytest.fixture
    def mock_entry(self) -> MagicMock:
        """Create a mock config entry."""
        entry = MagicMock()
        entry.entry_id = "test_entry_id"
        entry.data = {}
        return entry

    def test_data_contains_charger_properties(
        self, mock_hass: HomeAssistant, mock_charger: MagicMock, mock_entry: MagicMock
    ) -> None:
        """Test that coordinator data contains charger properties."""
        coordinator = WattpilotCoordinator(mock_hass, mock_charger, mock_entry)
        coordinator.data = mock_charger.all_properties

        assert "amp" in coordinator.data
        assert "eto" in coordinator.data
        assert "car" in coordinator.data
        assert "nrg" in coordinator.data

    def test_energy_values_in_data(
        self, mock_hass: HomeAssistant, mock_charger: MagicMock, mock_entry: MagicMock
    ) -> None:
        """Test that energy values are present in data."""
        coordinator = WattpilotCoordinator(mock_hass, mock_charger, mock_entry)
        coordinator.data = mock_charger.all_properties

        assert coordinator.data["eto"] == 12345000  # Total energy in Wh
        assert coordinator.data["wh"] == 1000  # Session energy in Wh

    def test_current_settings_in_data(
        self, mock_hass: HomeAssistant, mock_charger: MagicMock, mock_entry: MagicMock
    ) -> None:
        """Test that current settings are present in data."""
        coordinator = WattpilotCoordinator(mock_hass, mock_charger, mock_entry)
        coordinator.data = mock_charger.all_properties

        assert coordinator.data["amp"] == 6  # Requested current
        assert coordinator.data["ama"] == 16  # Max current limit


class TestCoordinatorAsync:
    """Test async methods of the coordinator."""

    @pytest.fixture
    def mock_hass(self) -> MagicMock:
        """Create a mock Home Assistant instance."""
        hass = MagicMock()
        hass.loop = MagicMock()
        return hass

    @pytest.fixture
    def mock_entry(self) -> MagicMock:
        """Create a mock config entry."""
        entry = MagicMock()
        entry.entry_id = "test_entry_id"
        entry.data = {"friendly_name": "Test Wattpilot"}
        return entry

    @pytest.fixture
    def mock_charger(self) -> MagicMock:
        """Create a mock charger."""
        charger = MagicMock()
        charger.serial = "12345678"
        charger.name = "Test Wattpilot"
        charger.connected = True
        charger.properties_initialized = True
        charger.all_properties = get_charger_properties()
        return charger

    @pytest.mark.asyncio
    async def test_async_refresh_returns_data(
        self, mock_hass: MagicMock, mock_entry: MagicMock, mock_charger: MagicMock
    ) -> None:
        """Test that _async_update_data returns charger properties."""
        with patch(
            "custom_components.wattpilot.coordinator.DataUpdateCoordinator.__init__",
            return_value=None,
        ):
            from custom_components.wattpilot.coordinator import WattpilotCoordinator

            coord = WattpilotCoordinator(mock_hass, mock_charger, mock_entry)

            data = await coord._async_update_data()
            assert data == mock_charger.all_properties

    @pytest.mark.asyncio
    async def test_async_refresh_raises_on_disconnect(
        self, mock_hass: MagicMock, mock_entry: MagicMock, mock_charger: MagicMock
    ) -> None:
        """Test that _async_update_data raises when disconnected."""
        from homeassistant.helpers.update_coordinator import UpdateFailed

        with patch(
            "custom_components.wattpilot.coordinator.DataUpdateCoordinator.__init__",
            return_value=None,
        ):
            from custom_components.wattpilot.coordinator import WattpilotCoordinator

            mock_charger.connected = False
            coord = WattpilotCoordinator(mock_hass, mock_charger, mock_entry)

            with pytest.raises(UpdateFailed):
                await coord._async_update_data()


async def test_failed_update_count_is_exposed(hass: HomeAssistant) -> None:
    """Diagnostics read the consecutive failure count through a public property."""
    from homeassistant.helpers.update_coordinator import UpdateFailed

    charger = MagicMock(connected=False, properties_initialized=False)
    coordinator = WattpilotCoordinator(hass, charger, MagicMock())

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator.failed_update_count == 1
