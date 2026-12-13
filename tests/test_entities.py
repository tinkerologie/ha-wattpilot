"""Tests for base entity class."""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo

from custom_components.wattpilot.const import CONF_CONNECTION, CONF_LOCAL, DOMAIN
from custom_components.wattpilot.descriptions import (
    SOURCE_ATTRIBUTE,
    SOURCE_NAMESPACELIST,
    SOURCE_NONE,
    SOURCE_PROPERTY,
    WattpilotSensorEntityDescription,
)
from custom_components.wattpilot.entities import (
    ChargerPlatformEntity,
    check_connection_supported,
    check_firmware_supported,
    check_variant_supported,
    filter_descriptions,
)


class TestFilterHelpers:
    """Test filter helper functions."""

    def test_check_firmware_supported_no_constraint(
        self, mock_charger: MagicMock
    ) -> None:
        """Test firmware check with no constraint."""
        result = check_firmware_supported(
            mock_charger, None, "test_charger", "test_prop"
        )
        assert result is True

    def test_check_firmware_supported_greater_equal(
        self, mock_charger: MagicMock
    ) -> None:
        """Test firmware check with >= constraint."""
        mock_charger.firmware = "40.7"

        # Test passing case
        result = check_firmware_supported(
            mock_charger, ">=40.0", "test_charger", "test_prop"
        )
        assert result is True

        # Test failing case
        result = check_firmware_supported(
            mock_charger, ">=41.0", "test_charger", "test_prop"
        )
        assert result is False

    def test_check_firmware_supported_less_equal(self, mock_charger: MagicMock) -> None:
        """Test firmware check with <= constraint."""
        mock_charger.firmware = "40.7"

        # Test passing case
        result = check_firmware_supported(
            mock_charger, "<=41.0", "test_charger", "test_prop"
        )
        assert result is True

        # Test failing case
        result = check_firmware_supported(
            mock_charger, "<=40.0", "test_charger", "test_prop"
        )
        assert result is False

    def test_check_firmware_supported_equal(self, mock_charger: MagicMock) -> None:
        """Test firmware check with == constraint."""
        mock_charger.firmware = "40.7"

        # Test passing case
        result = check_firmware_supported(
            mock_charger, "==40.7", "test_charger", "test_prop"
        )
        assert result is True

        # Test failing case
        result = check_firmware_supported(
            mock_charger, "==41.0", "test_charger", "test_prop"
        )
        assert result is False

    def test_check_firmware_supported_greater(self, mock_charger: MagicMock) -> None:
        """Test firmware check with > constraint."""
        mock_charger.firmware = "40.7"

        # Test passing case
        result = check_firmware_supported(
            mock_charger, ">40.0", "test_charger", "test_prop"
        )
        assert result is True

        # Test failing case
        result = check_firmware_supported(
            mock_charger, ">41.0", "test_charger", "test_prop"
        )
        assert result is False

    def test_check_firmware_supported_less(self, mock_charger: MagicMock) -> None:
        """Test firmware check with < constraint."""
        mock_charger.firmware = "40.7"

        # Test passing case
        result = check_firmware_supported(
            mock_charger, "<41.0", "test_charger", "test_prop"
        )
        assert result is True

        # Test failing case
        result = check_firmware_supported(
            mock_charger, "<40.0", "test_charger", "test_prop"
        )
        assert result is False

    def test_check_firmware_supported_invalid_constraint(
        self, mock_charger: MagicMock
    ) -> None:
        """Test firmware check with invalid constraint."""
        mock_charger.firmware = "40.7"

        result = check_firmware_supported(
            mock_charger, "invalid40.0", "test_charger", "test_prop"
        )
        assert result is False

    def test_check_firmware_supported_missing_firmware(self) -> None:
        """Test firmware check with missing firmware."""
        charger = MagicMock()
        charger.firmware = None
        charger.all_properties = {}

        result = check_firmware_supported(
            charger, ">=40.0", "test_charger", "test_prop"
        )
        assert result is False

    def test_check_firmware_supported_from_property(
        self, mock_charger: MagicMock
    ) -> None:
        """Test firmware check reads from property when attribute missing."""
        charger = MagicMock(spec=[])  # Empty spec so firmware doesn't exist
        charger.all_properties = {"fwv": "40.7"}

        with patch("custom_components.wattpilot.entities.GetChargerProp") as mock_get:
            mock_get.return_value = "40.7"
            result = check_firmware_supported(
                charger, ">=40.0", "test_charger", "test_prop"
            )
            assert result is True
            mock_get.assert_called_once_with(charger, "fwv", None)

    def test_check_variant_supported_no_filter(self, mock_charger: MagicMock) -> None:
        """Test variant check with no filter."""
        result = check_variant_supported(
            mock_charger, None, "test_charger", "test_prop"
        )
        assert result is True

    def test_check_variant_supported_match(self, mock_charger: MagicMock) -> None:
        """Test variant check with matching variant."""
        mock_charger.variant = "11"

        result = check_variant_supported(
            mock_charger, "11", "test_charger", "test_prop"
        )
        assert result is True

    def test_check_variant_supported_no_match(self, mock_charger: MagicMock) -> None:
        """Test variant check with non-matching variant."""
        mock_charger.variant = "11"

        result = check_variant_supported(
            mock_charger, "22", "test_charger", "test_prop"
        )
        assert result is False

    def test_check_variant_supported_case_insensitive(
        self, mock_charger: MagicMock
    ) -> None:
        """Test variant check is case insensitive."""
        mock_charger.variant = "AbC"

        result = check_variant_supported(
            mock_charger, "aBc", "test_charger", "test_prop"
        )
        assert result is True

    def test_check_variant_supported_from_property(self) -> None:
        """Test variant check reads from property when attribute missing."""
        charger = MagicMock(spec=[])  # Empty spec so variant doesn't exist
        charger.all_properties = {"var": "11"}

        with patch("custom_components.wattpilot.entities.GetChargerProp") as mock_get:
            mock_get.return_value = "11"
            result = check_variant_supported(charger, "11", "test_charger", "test_prop")
            assert result is True
            mock_get.assert_called_once_with(charger, "var", 11)

    def test_check_connection_supported_no_filter(self, mock_config_entry: Any) -> None:
        """Test connection check with no filter."""
        result = check_connection_supported(
            mock_config_entry, None, "test_charger", "test_prop"
        )
        assert result is True

    def test_check_connection_supported_match(self, mock_config_entry: Any) -> None:
        """Test connection check with matching connection."""
        # Already set via fixture, just update
        mock_config_entry.runtime_data.params[CONF_CONNECTION] = CONF_LOCAL

        result = check_connection_supported(
            mock_config_entry, CONF_LOCAL, "test_charger", "test_prop"
        )
        assert result is True

    def test_check_connection_supported_no_match(self, mock_config_entry: Any) -> None:
        """Test connection check with non-matching connection."""
        # Already set via fixture
        mock_config_entry.runtime_data.params[CONF_CONNECTION] = CONF_LOCAL

        result = check_connection_supported(
            mock_config_entry, "cloud", "test_charger", "test_prop"
        )
        assert result is False

    def test_check_connection_supported_case_insensitive(
        self, mock_config_entry: Any
    ) -> None:
        """Test connection check is case insensitive."""
        # Already set via fixture
        mock_config_entry.runtime_data.params[CONF_CONNECTION] = "local"

        result = check_connection_supported(
            mock_config_entry, "LOCAL", "test_charger", "test_prop"
        )
        assert result is True

    def test_check_connection_supported_missing_runtime_data(self) -> None:
        """Test connection check with missing runtime data."""
        entry = MagicMock()
        entry.runtime_data = None

        result = check_connection_supported(entry, "local", "test_charger", "test_prop")
        assert result is True

    def test_check_connection_supported_missing_params(
        self, mock_config_entry: Any
    ) -> None:
        """Test connection check with missing params."""
        # Set params to None to test missing case
        mock_config_entry.runtime_data.params = None

        result = check_connection_supported(
            mock_config_entry, "local", "test_charger", "test_prop"
        )
        # Should default to STATE_UNKNOWN and still check
        assert result is False


class TestFilterDescriptions:
    """Test filter_descriptions function."""

    def test_filter_descriptions_no_constraints(
        self, mock_charger: MagicMock, mock_config_entry: Any
    ) -> None:
        """Test filtering with no constraints."""
        mock_charger.all_properties["prop1"] = "val1"
        mock_charger.all_properties["prop2"] = "val2"
        desc1 = WattpilotSensorEntityDescription(
            key="test1",
            charger_key="prop1",
            name="Test 1",
            source=SOURCE_PROPERTY,
        )
        desc2 = WattpilotSensorEntityDescription(
            key="test2",
            charger_key="prop2",
            name="Test 2",
            source=SOURCE_PROPERTY,
        )
        descriptions = [desc1, desc2]

        result = filter_descriptions(
            descriptions, mock_charger, mock_config_entry, "test_charger"
        )
        assert len(result) == 2

    def test_filter_descriptions_firmware_constraint(
        self, mock_charger: MagicMock, mock_config_entry: Any
    ) -> None:
        """Test filtering with firmware constraint."""
        mock_charger.firmware = "40.7"
        mock_charger.all_properties["prop1"] = "val1"
        mock_charger.all_properties["prop2"] = "val2"

        desc_pass = WattpilotSensorEntityDescription(
            key="test1",
            charger_key="prop1",
            name="Test 1",
            source=SOURCE_PROPERTY,
            firmware=">=40.0",
        )
        desc_fail = WattpilotSensorEntityDescription(
            key="test2",
            charger_key="prop2",
            name="Test 2",
            source=SOURCE_PROPERTY,
            firmware=">=41.0",
        )
        descriptions = [desc_pass, desc_fail]

        result = filter_descriptions(
            descriptions, mock_charger, mock_config_entry, "test_charger"
        )
        assert len(result) == 1
        assert result[0].key == "test1"

    def test_filter_descriptions_variant_constraint(
        self, mock_charger: MagicMock, mock_config_entry: Any
    ) -> None:
        """Test filtering with variant constraint."""
        mock_charger.variant = "11"
        mock_charger.all_properties["prop1"] = "val1"
        mock_charger.all_properties["prop2"] = "val2"

        desc_pass = WattpilotSensorEntityDescription(
            key="test1",
            charger_key="prop1",
            name="Test 1",
            source=SOURCE_PROPERTY,
            variant="11",
        )
        desc_fail = WattpilotSensorEntityDescription(
            key="test2",
            charger_key="prop2",
            name="Test 2",
            source=SOURCE_PROPERTY,
            variant="22",
        )
        descriptions = [desc_pass, desc_fail]

        result = filter_descriptions(
            descriptions, mock_charger, mock_config_entry, "test_charger"
        )
        assert len(result) == 1
        assert result[0].key == "test1"

    def test_filter_descriptions_connection_constraint(
        self, mock_charger: MagicMock, mock_config_entry: Any
    ) -> None:
        """Test filtering with connection constraint."""
        mock_charger.all_properties["prop1"] = "val1"
        mock_charger.all_properties["prop2"] = "val2"
        # Already set via fixture
        mock_config_entry.runtime_data.params[CONF_CONNECTION] = CONF_LOCAL

        desc_pass = WattpilotSensorEntityDescription(
            key="test1",
            charger_key="prop1",
            name="Test 1",
            source=SOURCE_PROPERTY,
            connection=CONF_LOCAL,
        )
        desc_fail = WattpilotSensorEntityDescription(
            key="test2",
            charger_key="prop2",
            name="Test 2",
            source=SOURCE_PROPERTY,
            connection="cloud",
        )
        descriptions = [desc_pass, desc_fail]

        result = filter_descriptions(
            descriptions, mock_charger, mock_config_entry, "test_charger"
        )
        assert len(result) == 1
        assert result[0].key == "test1"

    def test_filter_descriptions_multiple_constraints(
        self, mock_charger: MagicMock, mock_config_entry: Any
    ) -> None:
        """Test filtering with multiple constraints."""
        mock_charger.firmware = "40.7"
        mock_charger.variant = "11"
        mock_charger.all_properties["prop1"] = "val1"
        mock_charger.all_properties["prop2"] = "val2"
        mock_charger.all_properties["prop3"] = "val3"
        # Already set via fixture
        mock_config_entry.runtime_data.params[CONF_CONNECTION] = CONF_LOCAL

        desc_pass = WattpilotSensorEntityDescription(
            key="test1",
            charger_key="prop1",
            name="Test 1",
            source=SOURCE_PROPERTY,
            firmware=">=40.0",
            variant="11",
            connection=CONF_LOCAL,
        )
        desc_fail_firmware = WattpilotSensorEntityDescription(
            key="test2",
            charger_key="prop2",
            name="Test 2",
            source=SOURCE_PROPERTY,
            firmware=">=41.0",
            variant="11",
            connection=CONF_LOCAL,
        )
        desc_fail_variant = WattpilotSensorEntityDescription(
            key="test3",
            charger_key="prop3",
            name="Test 3",
            source=SOURCE_PROPERTY,
            firmware=">=40.0",
            variant="22",
            connection=CONF_LOCAL,
        )
        descriptions = [desc_pass, desc_fail_firmware, desc_fail_variant]

        result = filter_descriptions(
            descriptions, mock_charger, mock_config_entry, "test_charger"
        )
        assert len(result) == 1
        assert result[0].key == "test1"

    def test_filter_descriptions_missing_property(
        self, mock_charger: MagicMock, mock_config_entry: Any
    ) -> None:
        """Test filtering skips entities whose charger property is missing."""
        mock_charger.all_properties["prop_exists"] = "value"
        # "prop_missing" is NOT in all_properties

        desc_pass = WattpilotSensorEntityDescription(
            key="test1",
            charger_key="prop_exists",
            name="Test 1",
            source=SOURCE_PROPERTY,
        )
        desc_fail = WattpilotSensorEntityDescription(
            key="test2",
            charger_key="prop_missing",
            name="Test 2",
            source=SOURCE_PROPERTY,
        )
        desc_none_source = WattpilotSensorEntityDescription(
            key="test3",
            charger_key="prop_also_missing",
            name="Test 3",
            source=SOURCE_NONE,
        )
        descriptions = [desc_pass, desc_fail, desc_none_source]

        result = filter_descriptions(
            descriptions, mock_charger, mock_config_entry, "test_charger"
        )
        # desc_pass: property exists -> included
        # desc_fail: SOURCE_PROPERTY but property missing -> excluded
        # desc_none_source: SOURCE_NONE so property check skipped -> included
        assert len(result) == 2
        assert result[0].key == "test1"
        assert result[1].key == "test3"

    def test_filter_descriptions_trx_null_retains_id_chip_current(
        self, mock_charger: MagicMock, mock_config_entry: Any
    ) -> None:
        """Test that present-null trx keeps id_chip_current."""
        mock_charger.all_properties["trx"] = None

        desc = WattpilotSensorEntityDescription(
            key="id_chip_current",
            charger_key="trx",
            name="ID Chip Current",
            source=SOURCE_PROPERTY,
        )

        result = filter_descriptions(
            [desc], mock_charger, mock_config_entry, "test_charger"
        )
        assert len(result) == 1
        assert result[0].key == "id_chip_current"

    def test_filter_descriptions_trx_absent_drops_id_chip_current(
        self, mock_charger: MagicMock, mock_config_entry: Any
    ) -> None:
        """Test that absent trx drops id_chip_current for chargers without NFC."""
        mock_charger.all_properties.pop("trx", None)

        desc = WattpilotSensorEntityDescription(
            key="id_chip_current",
            charger_key="trx",
            name="ID Chip Current",
            source=SOURCE_PROPERTY,
        )

        result = filter_descriptions(
            [desc], mock_charger, mock_config_entry, "test_charger"
        )
        assert len(result) == 0

    def test_filter_descriptions_all_properties_none_drops_property_descriptions(
        self, mock_charger: MagicMock, mock_config_entry: Any
    ) -> None:
        """Test that all_properties=None drops property descriptions."""
        mock_charger.all_properties = None

        desc_prop = WattpilotSensorEntityDescription(
            key="id_chip_current",
            charger_key="trx",
            name="ID Chip Current",
            source=SOURCE_PROPERTY,
        )
        desc_none = WattpilotSensorEntityDescription(
            key="test_none_source",
            charger_key="trx",
            name="None Source",
            source=SOURCE_NONE,
        )

        result = filter_descriptions(
            [desc_prop, desc_none], mock_charger, mock_config_entry, "test_charger"
        )
        assert len(result) == 1
        assert result[0].key == "test_none_source"

    def test_filter_descriptions_all_properties_not_mapping_drops_property_descriptions(
        self, mock_charger: MagicMock, mock_config_entry: Any
    ) -> None:
        """Test that all_properties not being a mapping drops property descriptions."""
        mock_charger.all_properties = "not_a_mapping"

        desc_prop = WattpilotSensorEntityDescription(
            key="id_chip_current",
            charger_key="trx",
            name="ID Chip Current",
            source=SOURCE_PROPERTY,
        )

        result = filter_descriptions(
            [desc_prop], mock_charger, mock_config_entry, "test_charger"
        )
        assert len(result) == 0


class TestChargerPlatformEntity:
    """Test ChargerPlatformEntity class."""

    @pytest.mark.asyncio
    async def test_entity_init_property_source(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test entity initialization with property source."""
        mock_charger.all_properties = {"test_prop": "test_value"}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        assert entity._init_failed is False
        assert entity._identifier == "test_prop"
        assert entity._source == SOURCE_PROPERTY

    @pytest.mark.asyncio
    async def test_entity_init_attribute_source(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test entity initialization with attribute source."""
        mock_charger.test_attr = "test_value"

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_attr",
            name="Test",
            source=SOURCE_ATTRIBUTE,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        assert entity._init_failed is False
        assert entity._source == SOURCE_ATTRIBUTE

    @pytest.mark.asyncio
    async def test_entity_init_namespacelist_source(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test entity initialization with namespacelist source."""
        mock_charger.all_properties = {"test_list": ["value1", "value2", "value3"]}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_list",
            name="Test",
            source=SOURCE_NAMESPACELIST,
            namespace_id="1",
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        assert entity._init_failed is False
        assert entity._namespace_id == "1"

    @pytest.mark.asyncio
    async def test_entity_init_missing_property(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test entity initialization with missing property."""
        mock_charger.all_properties = {}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="missing_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        # No need to patch - GetChargerProp will return the sentinel when property missing
        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        assert entity._init_failed is True

    @pytest.mark.asyncio
    async def test_entity_init_missing_attribute(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test entity initialization with missing attribute."""
        # Create an object without the attribute
        charger = MagicMock(spec=[])  # Empty spec = no attributes

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="missing_attr",
            name="Test",
            source=SOURCE_ATTRIBUTE,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, charger)

        assert entity._init_failed is True

    @pytest.mark.asyncio
    async def test_entity_init_exception(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test entity initialization handles exceptions."""
        desc = MagicMock()
        # Use PropertyMock to raise exception on attribute access
        type(desc).charger_key = PropertyMock(side_effect=Exception("test"))

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        # Should handle exception gracefully
        assert entity._init_failed is True
        # Entity should not crash when accessing safe properties
        _ = entity.available

    def test_entity_description_property(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test entity description property."""
        mock_charger.all_properties = {"test_prop": "test_value"}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
            description_text="Test description",
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        assert entity.description == "Test description"

    def test_entity_extra_state_attributes(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test entity extra state attributes."""
        mock_charger.all_properties = {"test_prop": "test_value"}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
            description_text="Test description",
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        attrs = entity.extra_state_attributes
        assert "description" in attrs
        assert attrs["description"] == "Test description"

    def test_entity_available_success(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test entity available when all conditions met."""
        mock_charger.all_properties = {"test_prop": "test_value"}
        mock_charger.connected = True
        mock_charger.properties_initialized = True

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        # Should be available
        assert entity.available is True

    def test_entity_available_property_none_value(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test entity available when property is present but has None value."""
        mock_charger.all_properties = {"trx": None}
        mock_charger.connected = True
        mock_charger.properties_initialized = True

        desc = WattpilotSensorEntityDescription(
            key="id_chip_current",
            charger_key="trx",
            name="Current Card ID",
            source=SOURCE_PROPERTY,
            default_state=999,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        assert entity.available is True

    def test_entity_available_init_failed(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test entity unavailable when init failed."""
        mock_charger.all_properties = {}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="missing_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        # No need to patch - GetChargerProp will return the sentinel when property missing
        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        # Entity init failed, should be unavailable
        assert entity._init_failed is True

    def test_entity_available_disconnected(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test entity unavailable when charger disconnected."""
        mock_charger.all_properties = {"test_prop": "test_value"}
        mock_charger.connected = False

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        # Charger disconnected, availability depends on coordinator
        assert entity._init_failed is False

    def test_entity_should_poll_attribute_source(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test should_poll returns True for attribute source."""
        mock_charger.test_attr = "test_value"

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_attr",
            name="Test",
            source=SOURCE_ATTRIBUTE,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        assert entity.should_poll is True

    def test_entity_should_poll_namespacelist_source(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test should_poll returns True for namespacelist source."""
        mock_charger.all_properties = {"test_list": ["value1"]}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_list",
            name="Test",
            source=SOURCE_NAMESPACELIST,
            namespace_id="0",
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        assert entity.should_poll is True

    def test_entity_device_info(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test entity device_info."""
        mock_charger.all_properties = {"test_prop": "test_value"}
        mock_charger.serial = "12345678"
        mock_charger.manufacturer = "Fronius"
        mock_charger.model = "Wattpilot"
        mock_charger.variant = "11"
        mock_charger.name = "Test Wattpilot"
        mock_charger.firmware = "40.7"

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        assert entity.device_info == DeviceInfo(
            identifiers={(DOMAIN, "12345678")},
            manufacturer="Fronius",
            model="Wattpilot",
            name="Test Wattpilot",
            sw_version="40.7",
            hw_version="11 KW",
        )

    @pytest.mark.asyncio
    async def test_entity_async_update_poll(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test async_update with polling."""
        mock_charger.test_attr = "test_value"

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_attr",
            name="Test",
            source=SOURCE_ATTRIBUTE,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.async_local_poll = AsyncMock()

        with (
            patch(
                "custom_components.wattpilot.entities.CoordinatorEntity.enabled",
                new_callable=PropertyMock,
                return_value=True,
            ),
            patch.object(
                type(entity), "available", new_callable=PropertyMock, return_value=True
            ),
            patch.object(
                type(entity),
                "should_poll",
                new_callable=PropertyMock,
                return_value=True,
            ),
        ):
            await entity.async_update()
            entity.async_local_poll.assert_called_once()

    @pytest.mark.asyncio
    async def test_entity_async_update_not_enabled(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test async_update when entity not enabled."""
        mock_charger.all_properties = {"test_prop": "test_value"}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.async_local_poll = AsyncMock()

        with patch(
            "custom_components.wattpilot.entities.CoordinatorEntity.enabled",
            new_callable=PropertyMock,
            return_value=False,
        ):
            await entity.async_update()
        # Should return early without updating
        entity.async_local_poll.assert_not_called()

    @pytest.mark.asyncio
    async def test_entity_async_local_poll_property(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test async_local_poll with property source."""
        mock_charger.all_properties = {"test_prop": "new_value"}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity._state_attr = "state"
        entity.async_write_ha_state = MagicMock()

        with patch(
            "custom_components.wattpilot.entities.async_GetChargerProp"
        ) as mock_get:
            mock_get.return_value = "new_value"
            await entity.async_local_poll()
            entity.async_write_ha_state.assert_called_once()

    @pytest.mark.asyncio
    async def test_entity_async_local_push_property(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test async_local_push with property source."""
        mock_charger.all_properties = {"test_prop": "pushed_value"}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity._state_attr = "state"
        entity.async_write_ha_state = MagicMock()

        with patch(
            "custom_components.wattpilot.entities.CoordinatorEntity.enabled",
            new_callable=PropertyMock,
            return_value=True,
        ):
            await entity.async_local_push("pushed_value")
            entity.async_write_ha_state.assert_called_once()

    @pytest.mark.asyncio
    async def test_entity_async_local_push_not_enabled(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test async_local_push when entity not enabled."""
        mock_charger.all_properties = {"test_prop": "value"}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.async_write_ha_state = MagicMock()

        with patch(
            "custom_components.wattpilot.entities.CoordinatorEntity.enabled",
            new_callable=PropertyMock,
            return_value=False,
        ):
            await entity.async_local_push("pushed_value")
            entity.async_write_ha_state.assert_not_called()

    @pytest.mark.asyncio
    async def test_async_added_to_hass_loads_initial_state(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test that async_added_to_hass loads initial state from coordinator data."""
        mock_charger.all_properties = {"test_prop": "initial_value"}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.coordinator.data = {"test_prop": "initial_value"}
        entity.async_on_remove = MagicMock()
        entity.async_local_push = AsyncMock()

        with patch(
            "custom_components.wattpilot.entities.CoordinatorEntity.async_added_to_hass",
            new_callable=AsyncMock,
        ):
            await entity.async_added_to_hass()
            entity.async_local_push.assert_called_once_with("initial_value")

    @pytest.mark.asyncio
    async def test_async_added_to_hass_skips_when_init_failed(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test that async_added_to_hass skips loading when init failed."""
        mock_charger.all_properties = {}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="missing_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.async_on_remove = MagicMock()
        entity.async_local_push = AsyncMock()
        assert entity._init_failed is True

        with patch(
            "custom_components.wattpilot.entities.CoordinatorEntity.async_added_to_hass",
            new_callable=AsyncMock,
        ):
            await entity.async_added_to_hass()
            entity.async_local_push.assert_not_called()

    @pytest.mark.asyncio
    async def test_async_added_to_hass_skips_when_no_coordinator_data(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test that async_added_to_hass skips when coordinator data is None."""
        mock_charger.all_properties = {"test_prop": "value"}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.async_on_remove = MagicMock()
        entity.async_local_push = AsyncMock()
        entity.coordinator.data = None

        with patch(
            "custom_components.wattpilot.entities.CoordinatorEntity.async_added_to_hass",
            new_callable=AsyncMock,
        ):
            await entity.async_added_to_hass()
            entity.async_local_push.assert_not_called()

    @pytest.mark.asyncio
    async def test_async_added_to_hass_skips_when_property_not_in_data(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test that async_added_to_hass skips when property is not in coordinator data."""
        mock_charger.all_properties = {"other_prop": "value"}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="other_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.async_on_remove = MagicMock()
        entity.async_local_push = AsyncMock()
        # Set coordinator data to not include this entity's property
        entity.coordinator.data = {"different_prop": "something"}

        with patch(
            "custom_components.wattpilot.entities.CoordinatorEntity.async_added_to_hass",
            new_callable=AsyncMock,
        ):
            await entity.async_added_to_hass()
            entity.async_local_push.assert_not_called()

    @pytest.mark.asyncio
    async def test_async_added_to_hass_loads_initial_state_for_attribute(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test that async_added_to_hass loads initial state from charger attribute."""
        mock_charger.phases_in_use = 3

        desc = WattpilotSensorEntityDescription(
            key="phases_in_use",
            charger_key="phases_in_use",
            name="Phases in use",
            source=SOURCE_ATTRIBUTE,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.async_on_remove = MagicMock()
        entity.async_local_push = AsyncMock()

        with patch(
            "custom_components.wattpilot.entities.CoordinatorEntity.async_added_to_hass",
            new_callable=AsyncMock,
        ):
            await entity.async_added_to_hass()
            entity.async_local_push.assert_called_once_with(3)

    def test_handle_coordinator_update_attribute(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test that _handle_coordinator_update schedules async_local_poll for SOURCE_ATTRIBUTE."""
        mock_charger.phases_in_use = 3

        desc = WattpilotSensorEntityDescription(
            key="phases_in_use",
            charger_key="phases_in_use",
            name="Phases in use",
            source=SOURCE_ATTRIBUTE,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.async_local_poll = AsyncMock()
        entity._handle_coordinator_update()
        mock_hass.async_create_task.assert_called_once()

    def test_handle_coordinator_update_property(
        self, mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
    ) -> None:
        """Test that _handle_coordinator_update delegates to CoordinatorEntity for SOURCE_PROPERTY."""
        mock_charger.all_properties = {"test_prop": "val"}

        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )

        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        with patch(
            "custom_components.wattpilot.entities.CoordinatorEntity._handle_coordinator_update"
        ) as mock_super_update:
            entity._handle_coordinator_update()
            mock_super_update.assert_called_once()

    @pytest.mark.parametrize(
        "case",
        [
            ("val", True, False, False),
            ("unavailable", False, False, False),
            ("val", False, True, False),
            ("unavailable", True, False, True),
        ],
    )
    def test_handle_coordinator_update_writes_only_availability_changes(
        self,
        mock_hass: HomeAssistant,
        mock_config_entry: Any,
        mock_charger: MagicMock,
        case: tuple[str, bool, bool, bool],
    ) -> None:
        """Property entities write unavailable immediately and sync fresh state on recovery (#187, #277)."""
        shown_state, available, writes_sync, schedules_sync = case
        mock_charger.all_properties = {"test_prop": "val"}
        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )
        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.entity_id = "sensor.test"
        mock_hass.states.get = MagicMock(return_value=MagicMock(state=shown_state))
        with (
            patch.object(
                ChargerPlatformEntity,
                "available",
                new_callable=PropertyMock,
                return_value=available,
            ),
            patch(
                "custom_components.wattpilot.entities.CoordinatorEntity._handle_coordinator_update"
            ) as mock_super_update,
        ):
            entity._handle_coordinator_update()

        assert mock_super_update.called is writes_sync
        assert mock_hass.async_create_task.called is schedules_sync
        mock_hass.states.get.assert_called_once_with("sensor.test")

    def test_handle_coordinator_update_attribute_disconnect_writes_unavailable(
        self,
        mock_hass: HomeAssistant,
        mock_config_entry: Any,
        mock_charger: MagicMock,
    ) -> None:
        """Attribute entities immediately write unavailable on disconnect instead of polling."""
        mock_charger.phases_in_use = 3
        desc = WattpilotSensorEntityDescription(
            key="phases_in_use",
            charger_key="phases_in_use",
            name="Phases in use",
            source=SOURCE_ATTRIBUTE,
        )
        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.entity_id = "sensor.phases"
        mock_hass.states.get = MagicMock(return_value=MagicMock(state="3"))
        mock_charger.connected = False

        with patch(
            "custom_components.wattpilot.entities.CoordinatorEntity._handle_coordinator_update"
        ) as mock_super_update:
            entity._handle_coordinator_update()

        mock_super_update.assert_called_once()
        mock_hass.async_create_task.assert_not_called()

    def test_schedule_sync_coalesces_and_recovers_from_error(
        self,
        mock_hass: HomeAssistant,
        mock_config_entry: Any,
        mock_charger: MagicMock,
    ) -> None:
        """Duplicate reconnect sync triggers coalesce into one task and reset on error."""
        mock_charger.all_properties = {"test_prop": "val"}
        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )
        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity._schedule_sync_from_coordinator()
        entity._schedule_sync_from_coordinator()
        assert mock_hass.async_create_task.call_count == 1

        entity._sync_pending = False
        mock_hass.async_create_task = MagicMock(side_effect=RuntimeError("loop closed"))
        with pytest.raises(RuntimeError, match="loop closed"):
            entity._schedule_sync_from_coordinator()
        assert entity._sync_pending is False

    @pytest.mark.asyncio
    async def test_async_sync_from_coordinator_edge_cases(
        self,
        mock_hass: HomeAssistant,
        mock_config_entry: Any,
        mock_charger: MagicMock,
    ) -> None:
        """Reconnect sync handles disconnects, fallback reads, namespacelists, and errors."""
        # 1. Aborts cleanly if disconnected before sync runs.
        mock_charger.all_properties = {"test_prop": "new"}
        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
            default_state="fallback",
        )
        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.async_write_ha_state = MagicMock()
        mock_charger.connected = False
        await entity._async_sync_from_coordinator()
        entity.async_write_ha_state.assert_not_called()

        # 2. Reads default_state when coordinator value is None, and falls back when key missing.
        mock_charger.connected = True
        entity.coordinator.data = {"test_prop": None}
        assert await entity._async_get_fresh_property() == "fallback"
        entity.coordinator.data = {}
        assert await entity._async_get_fresh_property() == "new"

        # 3. Namespacelist out-of-range in coordinator data does not write state.
        mock_charger.all_properties = {"cards": [{"energy": 100}]}
        ns_desc = WattpilotSensorEntityDescription(
            key="card_0",
            charger_key="cards",
            name="Card 0",
            source=SOURCE_NAMESPACELIST,
            namespace_id="0",
            value_id="energy",
        )
        ns_entity = ChargerPlatformEntity(
            mock_hass, mock_config_entry, ns_desc, mock_charger
        )
        ns_entity.async_write_ha_state = MagicMock()
        ns_entity.coordinator.data = {"cards": []}
        await ns_entity._async_sync_from_coordinator()
        ns_entity.async_write_ha_state.assert_not_called()

        # 4. SOURCE_NONE and unknown source are no-ops.
        none_desc = WattpilotSensorEntityDescription(
            key="btn", charger_key="frc", name="Btn", source=SOURCE_NONE
        )
        none_entity = ChargerPlatformEntity(
            mock_hass, mock_config_entry, none_desc, mock_charger
        )
        none_entity.async_write_ha_state = MagicMock()
        await none_entity._async_sync_from_coordinator()
        none_entity._source = "other"
        await none_entity._async_sync_from_coordinator()
        none_entity.async_write_ha_state.assert_not_called()

        # 5. Validated None writes unknown state (clears stale prior value).
        mock_charger.all_properties = {"test_prop": "new"}
        entity.coordinator.data = {"test_prop": "new"}
        entity.state = "stale"
        with patch.object(
            entity,
            "_async_update_validate_platform_state",
            new_callable=AsyncMock,
            return_value=None,
        ):
            await entity._async_sync_from_coordinator()
        assert entity.state is None
        entity.async_write_ha_state.assert_called_once()
        entity.async_write_ha_state.reset_mock()

        # 6. Disconnect during validation skips write; exceptions are logged.
        async def _disconnect_mid_validate(val: Any) -> Any:
            mock_charger.connected = False
            return val

        with patch.object(
            entity,
            "_async_update_validate_platform_state",
            side_effect=_disconnect_mid_validate,
        ):
            await entity._async_sync_from_coordinator()
        entity.async_write_ha_state.assert_not_called()

        mock_charger.connected = True
        with patch.object(
            entity,
            "_async_update_validate_platform_state",
            side_effect=RuntimeError("boom"),
        ):
            await entity._async_sync_from_coordinator()
        entity.async_write_ha_state.assert_not_called()

    def test_schedule_sync_closes_coro_on_error_and_skips_when_removed(
        self,
        mock_hass: HomeAssistant,
        mock_config_entry: Any,
        mock_charger: MagicMock,
    ) -> None:
        """Failed task scheduling closes the coroutine cleanly; removed entities skip sync."""
        mock_charger.all_properties = {"test_prop": "val"}
        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )
        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)

        captured: list[Any] = []

        def _fail_create_task(coro: Any) -> None:
            captured.append(coro)
            raise RuntimeError("loop closed")

        mock_hass.async_create_task = MagicMock(side_effect=_fail_create_task)
        with pytest.raises(RuntimeError, match="loop closed"):
            entity._schedule_sync_from_coordinator()
        assert len(captured) == 1
        assert captured[0].cr_frame is None
        assert entity._sync_pending is False

        entity._removed = True
        mock_hass.async_create_task = MagicMock()
        entity._schedule_sync_from_coordinator()
        mock_hass.async_create_task.assert_not_called()

    @pytest.mark.asyncio
    async def test_async_sync_generation_and_removal_guards(
        self,
        mock_hass: HomeAssistant,
        mock_config_entry: Any,
        mock_charger: MagicMock,
    ) -> None:
        """Stale generations and removed entities bail out without clobbering newer syncs."""
        mock_charger.all_properties = {"test_prop": "fresh"}
        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )
        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.coordinator.data = {"test_prop": "fresh"}
        entity.async_write_ha_state = MagicMock()

        # Stale generation passed directly bails out and keeps newer _sync_pending intact.
        entity._sync_generation = 2
        entity._sync_pending = True
        await entity._async_sync_from_coordinator(1)
        entity.async_write_ha_state.assert_not_called()
        assert entity._sync_pending is True

        # Generation bump mid-await (simulating disconnect + rapid reconnect) aborts write
        # and does not clear the newer generation's _sync_pending.
        async def _bump_gen_during_fetch() -> Any:
            entity._sync_generation += 1
            entity._sync_pending = True
            return "stale"

        with patch.object(
            entity,
            "_async_get_fresh_property",
            side_effect=_bump_gen_during_fetch,
        ):
            await entity._async_sync_from_coordinator(entity._sync_generation)
        entity.async_write_ha_state.assert_not_called()
        assert entity._sync_pending is True

        # Removal mid-await aborts write cleanly.
        entity._sync_pending = True

        async def _remove_during_validate(val: Any) -> Any:
            entity._removed = True
            return val

        with patch.object(
            entity,
            "_async_update_validate_property",
            side_effect=_remove_during_validate,
        ):
            await entity._async_sync_from_coordinator(entity._sync_generation)
        entity.async_write_ha_state.assert_not_called()
        assert entity._sync_pending is False

    @pytest.mark.asyncio
    async def test_unknown_state_polymorphism_for_switch(
        self,
        mock_hass: HomeAssistant,
        mock_config_entry: Any,
        mock_charger: MagicMock,
    ) -> None:
        """ChargerSwitch overrides _unknown_state to STATE_UNKNOWN while base uses None."""
        from homeassistant.const import STATE_UNKNOWN

        from custom_components.wattpilot.descriptions import (
            WattpilotSwitchEntityDescription,
        )
        from custom_components.wattpilot.switch import ChargerSwitch

        assert ChargerPlatformEntity._unknown_state is None
        assert ChargerSwitch._unknown_state == STATE_UNKNOWN

        mock_charger.all_properties = {"fre": True}
        desc = WattpilotSwitchEntityDescription(
            key="remain_in_eco_mode",
            charger_key="fre",
            name="Remain in Eco Mode",
            source=SOURCE_PROPERTY,
        )
        switch = ChargerSwitch(mock_hass, mock_config_entry, desc, mock_charger)
        switch.coordinator.data = {"fre": True}
        switch.async_write_ha_state = MagicMock()
        with patch.object(
            switch,
            "_async_update_validate_platform_state",
            new_callable=AsyncMock,
            return_value=None,
        ):
            await switch._async_sync_from_coordinator()
        assert switch._internal_state == STATE_UNKNOWN
        assert switch.is_on is None
        switch.async_write_ha_state.assert_called_once()

    @pytest.mark.asyncio
    async def test_async_added_to_hass_removal_cleans_up_timer_and_listener(
        self,
        mock_hass: HomeAssistant,
        mock_config_entry: Any,
        mock_charger: MagicMock,
    ) -> None:
        """Removing a throttled attribute entity cancels timers, marks removed, and unsubscribes."""
        mock_charger.last_message_at = None
        desc = WattpilotSensorEntityDescription(
            key="last_message",
            charger_key="last_message_at",
            name="Last Message",
            source=SOURCE_ATTRIBUTE,
            write_throttle_seconds=30,
        )
        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        remove_callbacks: list[Any] = []
        entity.async_on_remove = MagicMock(side_effect=remove_callbacks.append)
        unsub_listener = MagicMock()
        entity.coordinator.async_add_message_listener = MagicMock(
            return_value=unsub_listener
        )

        with patch(
            "custom_components.wattpilot.entities.CoordinatorEntity.async_added_to_hass",
            new_callable=AsyncMock,
        ):
            await entity.async_added_to_hass()

        entity.coordinator.async_add_message_listener.assert_called_once_with(
            entity._handle_message_update
        )
        timer_cancel = MagicMock()
        entity._trailing_write_unsub = timer_cancel
        gen_before = entity._sync_generation

        for cb in remove_callbacks:
            cb()

        assert entity._removed is True
        assert entity._sync_generation == gen_before + 1
        assert entity._trailing_write_unsub is None
        timer_cancel.assert_called_once()
        unsub_listener.assert_called_once()

        # Once removed, timer/message/coordinator callbacks and _write_state are all no-ops.
        entity.async_write_ha_state = MagicMock()
        mock_hass.async_create_task.reset_mock()
        entity._handle_trailing_write_timer(None)
        entity._handle_message_update()
        entity._handle_coordinator_update()
        entity._write_state("ignored")
        mock_hass.async_create_task.assert_not_called()
        entity.async_write_ha_state.assert_not_called()

    @pytest.mark.asyncio
    async def test_async_sync_namespacelist_aborts_on_generation_change_mid_fetch(
        self,
        mock_hass: HomeAssistant,
        mock_config_entry: Any,
        mock_charger: MagicMock,
    ) -> None:
        """Namespacelist sync aborts cleanly if invalidated while awaiting fresh data."""
        mock_charger.all_properties = {"cards": [{"energy": 100}]}
        ns_desc = WattpilotSensorEntityDescription(
            key="card_0",
            charger_key="cards",
            name="Card 0",
            source=SOURCE_NAMESPACELIST,
            namespace_id="0",
            value_id="energy",
        )
        ns_entity = ChargerPlatformEntity(
            mock_hass, mock_config_entry, ns_desc, mock_charger
        )
        ns_entity.async_write_ha_state = MagicMock()

        async def _invalidate_during_fetch() -> Any:
            ns_entity._sync_generation += 1
            return [{"energy": 200}]

        with patch.object(
            ns_entity,
            "_async_get_fresh_property",
            side_effect=_invalidate_during_fetch,
        ):
            await ns_entity._async_sync_from_coordinator(ns_entity._sync_generation)
        ns_entity.async_write_ha_state.assert_not_called()

    def test_available_logs_transitions_only(
        self,
        mock_hass: HomeAssistant,
        mock_config_entry: Any,
        mock_charger: MagicMock,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Availability is logged once per change, not on every evaluation."""
        mock_charger.all_properties = {"test_prop": "val"}
        desc = WattpilotSensorEntityDescription(
            key="test",
            charger_key="test_prop",
            name="Test",
            source=SOURCE_PROPERTY,
        )
        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, mock_charger)
        entity.coordinator.last_update_success = True
        caplog.set_level(logging.DEBUG, logger="custom_components.wattpilot.entities")

        mock_charger.connected = False
        for _ in range(3):
            assert entity.available is False
        mock_charger.connected = True
        for _ in range(3):
            assert entity.available is True

        messages = [r.getMessage() for r in caplog.records]
        assert (
            sum("unavailable because charger disconnected" in m for m in messages) == 1
        )
        assert sum("available again" in m for m in messages) == 1

    @pytest.mark.parametrize(
        "case",
        [
            (SOURCE_PROPERTY, {"p": 1}, "coordinator_down", "coordinator unavailable"),
            (SOURCE_PROPERTY, {"p": 1}, "init_failed", "entity init not complete"),
            (
                SOURCE_PROPERTY,
                {"p": 1},
                "not_initialized",
                "not all properties initialized",
            ),
            (SOURCE_PROPERTY, {"other": 1}, None, "unknown property"),
            (SOURCE_PROPERTY, {"p": None}, None, "unknown property"),
            (SOURCE_ATTRIBUTE, {}, "no_attribute", "unknown attribute"),
            (
                SOURCE_NAMESPACELIST,
                {"p": "x"},
                None,
                "namespacelist is not a list/tuple (str)",
            ),
            (SOURCE_NAMESPACELIST, {"p": [None]}, None, "unknown namespacelist item 0"),
            (SOURCE_PROPERTY, {"p": 1}, None, None),
        ],
    )
    def test_unavailable_reason(
        self,
        mock_hass: HomeAssistant,
        mock_config_entry: Any,
        case: tuple[str, dict[str, Any], str | None, str | None],
    ) -> None:
        """Each availability gate reports its own reason."""
        source, props, setup, reason = case
        charger = MagicMock(connected=True, properties_initialized=True)
        charger.all_properties = {"p": [1], "p0": 1}
        charger.p = 1
        desc_kwargs: dict[str, Any] = {
            "key": "p",
            "charger_key": "p",
            "name": "P",
            "source": source,
        }
        if source == SOURCE_NAMESPACELIST:
            desc_kwargs["namespace_id"] = 0
        desc = WattpilotSensorEntityDescription(**desc_kwargs)
        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, charger)
        entity.coordinator.last_update_success = True
        charger.all_properties = props
        if setup == "coordinator_down":
            entity.coordinator.last_update_success = False
        elif setup == "init_failed":
            entity._init_failed = True
        elif setup == "not_initialized":
            charger.properties_initialized = False
        elif setup == "no_attribute":
            del charger.p

        assert entity._unavailable_reason() == reason
        assert entity.available is (reason is None)

    def test_available_reads_all_properties_twice(
        self, mock_hass: HomeAssistant, mock_config_entry: Any
    ) -> None:
        """One availability check copies the charger's property dict only twice."""
        charger = MagicMock(connected=True, properties_initialized=True)
        reads = PropertyMock(return_value={"car": 1})
        type(charger).all_properties = reads
        desc = WattpilotSensorEntityDescription(
            key="car", charger_key="car", name="Car", source=SOURCE_PROPERTY
        )
        entity = ChargerPlatformEntity(mock_hass, mock_config_entry, desc, charger)
        entity.coordinator.last_update_success = True
        reads.reset_mock()

        assert entity.available is True
        assert reads.call_count == 2
