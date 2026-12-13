"""Tests for the sensor platform."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant

from custom_components.wattpilot.const import DOMAIN, LAST_MESSAGE_WRITE_INTERVAL
from custom_components.wattpilot.descriptions import WattpilotSensorEntityDescription
from custom_components.wattpilot.sensor import async_setup_entry
from custom_components.wattpilot.types import WattpilotRuntimeData


def get_sensor_desc_by_key(charger_key: str) -> WattpilotSensorEntityDescription | None:
    """Get a sensor description by its charger_key."""
    from custom_components.wattpilot.descriptions import SENSOR_DESCRIPTIONS

    return next(
        (d for d in SENSOR_DESCRIPTIONS if d.charger_key == charger_key),
        None,
    )


class TestSensorDescriptions:
    """Test sensor entity descriptions."""

    def test_eto_sensor_has_correct_device_class(self) -> None:
        """Test eto sensor has energy device class for Energy Dashboard."""
        eto = get_sensor_desc_by_key("eto")

        assert eto is not None
        assert eto.device_class == SensorDeviceClass.ENERGY
        assert eto.state_class == SensorStateClass.TOTAL_INCREASING
        assert eto.native_unit_of_measurement == "Wh"

    def test_nrg_sensor_has_correct_device_class(self) -> None:
        """Test nrg sensor has power device class for Energy Dashboard."""
        nrg = get_sensor_desc_by_key("nrg")

        assert nrg is not None
        assert nrg.device_class == SensorDeviceClass.POWER
        assert nrg.state_class == SensorStateClass.MEASUREMENT
        assert nrg.native_unit_of_measurement == "W"

    def test_wh_sensor_has_correct_device_class(self) -> None:
        """Test wh (session energy) sensor has correct config for Energy Dashboard."""
        wh = get_sensor_desc_by_key("wh")

        assert wh is not None
        assert wh.device_class == SensorDeviceClass.ENERGY
        assert wh.state_class == SensorStateClass.TOTAL_INCREASING
        assert wh.native_unit_of_measurement == "Wh"

    def test_all_descriptions_have_charger_key(self) -> None:
        """Test all sensor descriptions have charger_key."""
        from custom_components.wattpilot.descriptions import SENSOR_DESCRIPTIONS

        for desc in SENSOR_DESCRIPTIONS:
            assert desc.charger_key, f"Sensor {desc.key} missing charger_key"

    def test_energy_sensors_have_state_class(self) -> None:
        """Test all energy sensors have state_class for statistics."""
        from custom_components.wattpilot.descriptions import SENSOR_DESCRIPTIONS

        energy_sensors = [
            d for d in SENSOR_DESCRIPTIONS if d.device_class == SensorDeviceClass.ENERGY
        ]

        for desc in energy_sensors:
            assert desc.state_class in (
                SensorStateClass.TOTAL,
                SensorStateClass.TOTAL_INCREASING,
            ), f"Energy sensor '{desc.charger_key}' missing or invalid state_class"

    def test_power_sensors_have_state_class(self) -> None:
        """Test all power sensors have state_class for statistics."""
        from custom_components.wattpilot.descriptions import SENSOR_DESCRIPTIONS

        power_sensors = [
            d for d in SENSOR_DESCRIPTIONS if d.device_class == SensorDeviceClass.POWER
        ]

        for desc in power_sensors:
            assert desc.state_class == SensorStateClass.MEASUREMENT, (
                f"Power sensor '{desc.charger_key}' should have state_class=MEASUREMENT"
            )

    def test_phases_in_use_sensor_exists(self) -> None:
        """Test phases_in_use sensor is defined."""
        phases = get_sensor_desc_by_key("phases_in_use")
        assert phases is not None
        assert phases.source == "attribute"
        assert phases.icon == "mdi:sine-wave"

    def test_last_message_sensor_description(self) -> None:
        """Test last_message diagnostic timestamp sensor description."""
        last_message = get_sensor_desc_by_key("last_message_at")
        assert last_message is not None
        assert last_message.key == "last_message"
        assert last_message.translation_key == "last_message"
        assert last_message.source == "attribute"
        assert last_message.device_class == SensorDeviceClass.TIMESTAMP
        assert last_message.entity_category == EntityCategory.DIAGNOSTIC
        assert last_message.entity_registry_enabled_default is False
        assert last_message.write_throttle_seconds == LAST_MESSAGE_WRITE_INTERVAL
        assert last_message.extra_charger_attributes == ("session_id",)


class TestSensorEntity:
    """Test sensor entity functionality."""

    @pytest.fixture
    def mock_charger(self) -> MagicMock:
        """Create a mock charger instance."""
        charger = MagicMock()
        charger.serial = "12345678"
        charger.name = "Test Wattpilot"
        charger.firmware = "40.7"
        charger.connected = True
        charger.properties_initialized = True
        charger.all_properties = {
            "car": 1,
            "amp": 6,
            "eto": 12345,
            "wh": 1000,
            "nrg": [
                230.0,
                231.0,
                229.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                0.0,
                1500.0,
                0.0,
                0.0,
                0.0,
                0.0,
            ],
            "onv": "40.7",
        }
        charger.access_state = "open"
        charger.car_connected = "no car"
        return charger

    def test_sensor_descriptions_exist(self) -> None:
        """Test that sensor descriptions are defined."""
        from custom_components.wattpilot.descriptions import SENSOR_DESCRIPTIONS

        assert len(SENSOR_DESCRIPTIONS) > 0

    def test_sensor_ids_are_unique(self) -> None:
        """Test that all sensor IDs (uid or charger_key) are unique."""
        from custom_components.wattpilot.descriptions import SENSOR_DESCRIPTIONS

        keys = [d.uid or d.charger_key for d in SENSOR_DESCRIPTIONS]
        seen: set[str] = set()
        duplicates = []
        for key in keys:
            if key in seen:
                duplicates.append(key)
            seen.add(key)

        assert not duplicates, f"Duplicate sensor UIDs found: {duplicates}"


class TestEnergyDashboardCompatibility:
    """Test Energy Dashboard compatibility for EV charger sensors."""

    def test_total_energy_sensor_compatible(self) -> None:
        """Test total energy sensor is compatible with Energy Dashboard device consumption."""
        eto = get_sensor_desc_by_key("eto")

        valid_energy_units = [
            "cal",
            "Gcal",
            "GJ",
            "GWh",
            "J",
            "kcal",
            "kJ",
            "kWh",
            "Mcal",
            "MJ",
            "MWh",
            "mWh",
            "TWh",
            "Wh",
        ]

        assert eto is not None
        assert eto.device_class == SensorDeviceClass.ENERGY
        assert eto.state_class in (
            SensorStateClass.TOTAL,
            SensorStateClass.TOTAL_INCREASING,
        )
        assert eto.native_unit_of_measurement in valid_energy_units

    def test_power_sensor_compatible(self) -> None:
        """Test power sensor is compatible with Energy Dashboard device power."""
        nrg = get_sensor_desc_by_key("nrg")

        valid_power_units = ["GW", "kW", "MW", "mW", "TW", "W"]

        assert nrg is not None
        assert nrg.device_class == SensorDeviceClass.POWER
        assert nrg.state_class == SensorStateClass.MEASUREMENT
        assert nrg.native_unit_of_measurement in valid_power_units

    def test_session_energy_sensor_available(self) -> None:
        """Test session energy sensor is available for per-session tracking."""
        wh = get_sensor_desc_by_key("wh")

        assert wh is not None
        assert wh.device_class == SensorDeviceClass.ENERGY
        assert wh.state_class == SensorStateClass.TOTAL_INCREASING

    def test_energy_dashboard_documentation_in_description(self) -> None:
        """Test that Energy Dashboard sensors mention their purpose in description."""
        eto = get_sensor_desc_by_key("eto")
        nrg = get_sensor_desc_by_key("nrg")

        assert eto is not None
        assert nrg is not None

        eto_desc = (eto.description_text or "").lower()
        nrg_desc = (nrg.description_text or "").lower()

        assert "energy dashboard" in eto_desc, (
            "eto sensor description should mention Energy Dashboard"
        )
        assert "energy dashboard" in nrg_desc, (
            "nrg sensor description should mention Energy Dashboard"
        )


class TestSensorPlatformSetup:
    """Test sensor platform setup."""

    @pytest.mark.asyncio
    async def test_async_setup_entry_success(
        self,
        hass: HomeAssistant,
        mock_charger: MagicMock,
        mock_config_entry_data: dict,
        mock_coordinator: MagicMock,
    ) -> None:
        """Test successful sensor platform setup."""
        from homeassistant.config_entries import ConfigEntry

        from custom_components.wattpilot.const import DOMAIN
        from custom_components.wattpilot.sensor import async_setup_entry
        from custom_components.wattpilot.types import WattpilotRuntimeData

        entry = ConfigEntry(
            version=1,
            minor_version=0,
            domain=DOMAIN,
            title="Test Wattpilot",
            data=mock_config_entry_data,
            source="user",
            unique_id="12345678",
            discovery_keys={},
            options={},
            subentries_data={},
        )

        runtime_data = WattpilotRuntimeData(
            charger=mock_charger,
            coordinator=mock_coordinator,
            push_entities={},
            params=mock_config_entry_data,
        )
        entry.runtime_data = runtime_data

        async_add_entities = MagicMock()

        with patch(
            "custom_components.wattpilot.entities.GetChargerProp",
            return_value=100.0,
        ):
            await async_setup_entry(hass, entry, async_add_entities)
            assert async_add_entities.called

    @pytest.mark.asyncio
    async def test_async_setup_entry_preserves_existing_push_entities(
        self,
        hass: HomeAssistant,
        mock_charger: MagicMock,
        mock_coordinator: MagicMock,
        mock_config_entry_data: dict,
    ) -> None:
        """Test sensor setup preserves existing push entities (e.g. from binary_sensor)."""
        entry = ConfigEntry(
            version=1,
            minor_version=0,
            domain=DOMAIN,
            title="Test Wattpilot",
            data=mock_config_entry_data,
            source="user",
            unique_id="12345678",
            discovery_keys={},
            options={},
            subentries_data={},
        )

        existing_binary_sensor = MagicMock()
        push_entities: dict[str, Any] = {"car": [existing_binary_sensor]}
        runtime_data = WattpilotRuntimeData(
            charger=mock_charger,
            coordinator=mock_coordinator,
            push_entities=push_entities,
            params=mock_config_entry_data,
        )
        entry.runtime_data = runtime_data

        async_add_entities = MagicMock()

        with patch(
            "custom_components.wattpilot.entities.GetChargerProp",
            return_value=2,
        ):
            await async_setup_entry(hass, entry, async_add_entities)
            assert async_add_entities.called
            # Ensure "car" still contains the existing binary sensor and now has the sensor appended
            assert "car" in push_entities
            assert isinstance(push_entities["car"], list)
            assert existing_binary_sensor in push_entities["car"]
            assert len(push_entities["car"]) >= 2


class TestChargerSensor:
    """Test ChargerSensor entity class."""

    def _make_sensor_description(
        self, **overrides: Any
    ) -> WattpilotSensorEntityDescription:
        """Create a WattpilotSensorEntityDescription for testing."""
        from custom_components.wattpilot.descriptions import (
            SOURCE_PROPERTY,
            WattpilotSensorEntityDescription,
        )

        defaults = {
            "key": "test_sensor",
            "charger_key": "test_prop",
            "source": SOURCE_PROPERTY,
        }
        defaults.update(overrides)
        return WattpilotSensorEntityDescription(**defaults)

    def _make_entry(
        self,
        mock_config_entry_data: dict[str, Any],
        mock_charger: MagicMock,
        mock_coordinator: MagicMock,
    ) -> ConfigEntry:
        """Create a ConfigEntry with runtime data."""
        from homeassistant.config_entries import ConfigEntry

        from custom_components.wattpilot.const import DOMAIN
        from custom_components.wattpilot.types import WattpilotRuntimeData

        entry = ConfigEntry(
            version=1,
            minor_version=0,
            domain=DOMAIN,
            title="Test Wattpilot",
            data=mock_config_entry_data,
            source="user",
            unique_id="12345678",
            discovery_keys={},
            options={},
            subentries_data={},
        )

        runtime_data = WattpilotRuntimeData(
            charger=mock_charger,
            coordinator=mock_coordinator,
            push_entities={},
            params=mock_config_entry_data,
        )
        entry.runtime_data = runtime_data
        return entry

    @pytest.mark.asyncio
    async def test_sensor_device_class_conversion(
        self,
        hass: HomeAssistant,
        mock_charger: MagicMock,
        mock_config_entry_data: dict,
        mock_coordinator: MagicMock,
    ) -> None:
        """Test sensor device_class is set from description."""
        from homeassistant.components.sensor import SensorDeviceClass

        from custom_components.wattpilot.sensor import ChargerSensor

        entry = self._make_entry(mock_config_entry_data, mock_charger, mock_coordinator)
        desc = self._make_sensor_description(
            key="test_power",
            charger_key="test_power_sensor_id",
            device_class=SensorDeviceClass.POWER,
            native_unit_of_measurement="W",
            state_class=SensorStateClass.MEASUREMENT,
        )

        with patch(
            "custom_components.wattpilot.entities.GetChargerProp",
            return_value=1000.0,
        ):
            sensor = ChargerSensor(hass, entry, desc, mock_charger)
            assert sensor.device_class == SensorDeviceClass.POWER

    @pytest.mark.asyncio
    async def test_sensor_state_validation_with_enum(
        self,
        hass: HomeAssistant,
        mock_charger: MagicMock,
        mock_config_entry_data: dict,
        mock_coordinator: MagicMock,
    ) -> None:
        """Test sensor state validation with enum mapping."""
        from custom_components.wattpilot.sensor import ChargerSensor

        entry = self._make_entry(mock_config_entry_data, mock_charger, mock_coordinator)
        desc = self._make_sensor_description(
            key="test_enum",
            charger_key="test_enum_sensor_id",
            default_state="idle",
            enum={0: "idle", 1: "charging", 2: "complete"},
        )

        with patch(
            "custom_components.wattpilot.entities.GetChargerProp",
            return_value=1,
        ):
            sensor = ChargerSensor(hass, entry, desc, mock_charger)
            validated_state = await sensor._async_update_validate_platform_state(1)
            assert validated_state == "charging"

    @pytest.mark.asyncio
    async def test_sensor_state_validation_html_unescape(
        self,
        hass: HomeAssistant,
        mock_charger: MagicMock,
        mock_config_entry_data: dict,
        mock_coordinator: MagicMock,
    ) -> None:
        """Test sensor state validation with HTML unescaping."""
        from custom_components.wattpilot.sensor import ChargerSensor

        entry = self._make_entry(mock_config_entry_data, mock_charger, mock_coordinator)
        desc = self._make_sensor_description(
            key="test_html",
            charger_key="test_html_sensor_id",
            default_state="",
            html_unescape=True,
        )

        with patch(
            "custom_components.wattpilot.entities.GetChargerProp",
            return_value="&lt;test&gt;",
        ):
            sensor = ChargerSensor(hass, entry, desc, mock_charger)
            validated_state = await sensor._async_update_validate_platform_state(
                "&lt;test&gt;"
            )
            assert validated_state == "<test>"

    @pytest.mark.asyncio
    async def test_sensor_state_validation_none_returns_unknown(
        self,
        hass: HomeAssistant,
        mock_charger: MagicMock,
        mock_config_entry_data: dict,
        mock_coordinator: MagicMock,
    ) -> None:
        """Test sensor state validation returns UNKNOWN for None."""
        from homeassistant.const import STATE_UNKNOWN

        from custom_components.wattpilot.sensor import ChargerSensor

        entry = self._make_entry(mock_config_entry_data, mock_charger, mock_coordinator)
        desc = self._make_sensor_description(
            key="test_none",
            charger_key="test_sensor_id",
            default_state=None,
        )

        with patch(
            "custom_components.wattpilot.entities.GetChargerProp",
            return_value=None,
        ):
            sensor = ChargerSensor(hass, entry, desc, mock_charger)
            sensor._attr_native_unit_of_measurement = None
            validated_state = await sensor._async_update_validate_platform_state(None)
            assert validated_state == STATE_UNKNOWN

    @pytest.mark.asyncio
    async def test_total_increasing_sensor_validation_and_reset(
        self,
        hass: HomeAssistant,
        mock_charger: MagicMock,
        mock_config_entry_data: dict,
        mock_coordinator: MagicMock,
    ) -> None:
        """Test TOTAL_INCREASING sensor clamping, rounding, monotonicity, and reset handling."""
        from homeassistant.components.sensor import SensorStateClass

        from custom_components.wattpilot.sensor import ChargerSensor

        entry = self._make_entry(mock_config_entry_data, mock_charger, mock_coordinator)
        desc = self._make_sensor_description(
            key="wh",
            charger_key="wh",
            default_state=0.0,
            state_class=SensorStateClass.TOTAL_INCREASING,
            suggested_display_precision=2,
            native_unit_of_measurement="kWh",
        )

        with patch(
            "custom_components.wattpilot.entities.GetChargerProp",
            return_value=0.0,
        ):
            sensor = ChargerSensor(hass, entry, desc, mock_charger)
            # 1. Negative value clamped to 0
            val = await sensor._async_update_validate_platform_state(-0.005)
            assert val == 0.0

            # 2. Normal value with rounding
            val = await sensor._async_update_validate_platform_state(12.3456)
            assert val == 12.35
            assert sensor._attr_native_value == 12.35

            # 3. Small drop (< 1.0) due to noise maintains previous value
            val = await sensor._async_update_validate_platform_state(12.34)
            assert val == 12.35
            assert sensor._attr_native_value == 12.35

            # 4. Large drop (>= 1.0) resets value for new session (PR #118)
            val = await sensor._async_update_validate_platform_state(0.0)
            assert val == 0.0
            assert sensor._attr_native_value == 0.0

    @pytest.mark.asyncio
    async def test_id_chip_current_enum_validation(
        self,
        hass: HomeAssistant,
        mock_charger: MagicMock,
        mock_config_entry_data: dict,
        mock_coordinator: MagicMock,
    ) -> None:
        """Test id_chip_current sensor maps enum values 0, 1, 10, 999 and None."""
        from custom_components.wattpilot.descriptions import SENSOR_DESCRIPTIONS
        from custom_components.wattpilot.sensor import ChargerSensor

        entry = self._make_entry(mock_config_entry_data, mock_charger, mock_coordinator)
        desc = next(d for d in SENSOR_DESCRIPTIONS if d.key == "id_chip_current")

        mock_charger.all_properties["trx"] = None
        sensor = ChargerSensor(hass, entry, desc, mock_charger)

        assert await sensor._async_update_validate_platform_state(0) == "No Chip"
        assert await sensor._async_update_validate_platform_state(1) == "ID Chip 0"
        assert await sensor._async_update_validate_platform_state(10) == "ID Chip 9"
        assert (
            await sensor._async_update_validate_platform_state(999) == "No Transaction"
        )
        assert (
            await sensor._async_update_validate_platform_state(None) == "No Transaction"
        )
        assert (
            await sensor._async_update_validate_platform_state("None")
            == "No Transaction"
        )
        assert (
            await sensor._async_update_validate_platform_state("No Transaction")
            == "No Transaction"
        )

    @pytest.mark.asyncio
    async def test_setup_trx_null_and_partial_cards(
        self,
        hass: HomeAssistant,
        mock_charger: MagicMock,
        mock_config_entry_data: dict,
        mock_coordinator: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test setup creates current-chip sensor and only populated card sensors without error logs."""
        import logging
        from types import SimpleNamespace

        from homeassistant.config_entries import ConfigEntry

        from custom_components.wattpilot.const import DOMAIN
        from custom_components.wattpilot.sensor import async_setup_entry
        from custom_components.wattpilot.types import WattpilotRuntimeData
        from custom_components.wattpilot.utils import async_property_update_handler

        entry = ConfigEntry(
            version=1,
            minor_version=0,
            domain=DOMAIN,
            title="Test Wattpilot",
            data=mock_config_entry_data,
            source="user",
            unique_id="12345678",
            discovery_keys={},
            options={},
            subentries_data={},
        )

        # Set trx=None and 5 cards directly on mock_charger.all_properties
        mock_charger.all_properties["trx"] = None
        mock_charger.all_properties["cards"] = [
            SimpleNamespace(energy=100.0 * i, name=f"Card {i}", cardId=f"ID{i}")
            for i in range(5)
        ]
        mock_coordinator.data = mock_charger.all_properties

        push_entities: dict[str, Any] = {}
        runtime_data = WattpilotRuntimeData(
            charger=mock_charger,
            coordinator=mock_coordinator,
            push_entities=push_entities,
            params=mock_config_entry_data,
        )
        entry.runtime_data = runtime_data

        added_entities: list[Any] = []

        def mock_add_entities(entities: list[Any]) -> None:
            added_entities.extend(entities)

        caplog.set_level(logging.ERROR)

        await async_setup_entry(hass, entry, mock_add_entities)

        # 1. Assert current-chip sensor is created
        current_chip_sensors = [
            e
            for e in added_entities
            if getattr(e, "entity_description", None)
            and e.entity_description.key == "id_chip_current"
        ]
        assert len(current_chip_sensors) == 1
        current_chip_sensor = current_chip_sensors[0]
        assert current_chip_sensor.native_value == "No Transaction"

        # Verify async_added_to_hass lifecycle properly dispatches present trx=None coordinator data
        with patch(
            "custom_components.wattpilot.entities.CoordinatorEntity.async_added_to_hass",
            new_callable=AsyncMock,
        ):
            await current_chip_sensor.async_added_to_hass()
        assert current_chip_sensor.native_value == "No Transaction"

        # 2. Assert only card sensors 0-4 are created
        card_sensor_keys = [
            e.entity_description.key
            for e in added_entities
            if getattr(e, "entity_description", None)
            and e.entity_description.key.startswith("id_chip_")
            and e.entity_description.key != "id_chip_current"
        ]
        expected_card_keys = [f"id_chip_{i}" for i in range(5)]
        assert sorted(card_sensor_keys) == sorted(expected_card_keys)

        # 3. Assert slots 5-9 produce no error-level log
        error_logs = [
            r.message
            for r in caplog.records
            if r.levelno >= logging.ERROR
            and ("namespacelist" in r.message or "cards" in r.message)
        ]
        assert not error_logs

        # 4. Simulate a trx push through the callback registered with on_property_change
        import asyncio

        tasks: list[asyncio.Task] = []

        def capture_task(coro: Any) -> asyncio.Task:
            task = asyncio.create_task(coro)
            tasks.append(task)
            return task

        hass.async_create_task.side_effect = capture_task

        async def _on_property_change(identifier: str, value: Any) -> None:
            await async_property_update_handler(hass, entry, identifier, value)

        mock_charger.on_property_change(_on_property_change)

        # Verify pushing trx=1 updates the sensor to "ID Chip 0"
        await _on_property_change("trx", 1)
        await asyncio.gather(*tasks)
        tasks.clear()
        assert current_chip_sensor.native_value == "ID Chip 0"

        # Verify pushing trx=None resets to "No Transaction"
        await _on_property_change("trx", None)
        await asyncio.gather(*tasks)
        tasks.clear()
        assert current_chip_sensor.native_value == "No Transaction"

    @pytest.mark.asyncio
    async def test_last_message_sensor_should_poll_false_and_timestamp_validation(
        self,
        hass: HomeAssistant,
        mock_charger: MagicMock,
        mock_config_entry_data: dict,
        mock_coordinator: MagicMock,
    ) -> None:
        """last_message does not poll, returns aware datetimes, and exposes session_id."""
        import datetime as dt

        from custom_components.wattpilot.sensor import ChargerSensor

        entry = self._make_entry(mock_config_entry_data, mock_charger, mock_coordinator)
        desc = get_sensor_desc_by_key("last_message_at")
        assert desc is not None
        mock_charger.session_id = 4

        sensor = ChargerSensor(hass, entry, desc, mock_charger)
        assert sensor.should_poll is False
        assert sensor.extra_state_attributes["session_id"] == 4

        utc_ts = dt.datetime(2026, 12, 13, 3, 0, 0, tzinfo=dt.UTC)
        validated = await sensor._async_update_validate_platform_state(utc_ts)
        assert isinstance(validated, dt.datetime)
        assert validated.tzinfo is not None
        assert validated == utc_ts

        naive_ts = utc_ts.replace(tzinfo=None)
        validated_naive = await sensor._async_update_validate_platform_state(naive_ts)
        assert isinstance(validated_naive, dt.datetime)
        assert validated_naive.tzinfo is not None

        assert await sensor._async_update_validate_platform_state(None) is None
