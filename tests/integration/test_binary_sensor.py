"""Binary sensor tests against a real Home Assistant instance."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er

from custom_components.wattpilot.const import DOMAIN

if TYPE_CHECKING:
    from unittest.mock import AsyncMock, MagicMock

    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.common import MockConfigEntry


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_allow_charging_entity_created_and_enabled_by_default(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """Chargers reporting alw expose an enabled-by-default allow_charging binary sensor."""
    mock_charger.all_properties["alw"] = True

    await _setup(hass, config_entry)

    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "binary_sensor", DOMAIN, f"{mock_charger.serial}-alw"
    )
    assert entity_id is not None

    reg_entry = registry.async_get(entity_id)
    assert reg_entry is not None
    assert reg_entry.disabled_by is None
    assert reg_entry.translation_key == "allow_charging"
    assert reg_entry.original_name == "Allow Charging"
    assert reg_entry.original_device_class is None
    assert reg_entry.entity_category is None

    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_ON
    assert state.attributes.get("device_class") is None


async def test_allow_charging_initial_false_push_updates_and_availability(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """allow_charging initializes from falsy alw, updates on push, and tracks availability."""
    mock_charger.all_properties["alw"] = False

    await _setup(hass, config_entry)

    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "binary_sensor", DOMAIN, f"{mock_charger.serial}-alw"
    )
    assert entity_id is not None

    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_OFF

    on_property_change = mock_charger.on_property_change.call_args.args[0]

    mock_charger.all_properties["alw"] = True
    await on_property_change("alw", True)
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_ON

    mock_charger.all_properties["alw"] = False
    await on_property_change("alw", False)
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_OFF

    # Availability reflects ChargerPlatformEntity when connection state changes.
    mock_charger.connected = False
    config_entry.runtime_data.coordinator.async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_UNAVAILABLE

    mock_charger.connected = True
    config_entry.runtime_data.coordinator.async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_OFF


async def test_allow_charging_omitted_when_alw_missing(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """Chargers not reporting alw omit allow_charging while creating other binary sensors."""
    mock_charger.all_properties.pop("alw", None)

    await _setup(hass, config_entry)

    registry = er.async_get(hass)
    assert (
        registry.async_get_entity_id(
            "binary_sensor", DOMAIN, f"{mock_charger.serial}-alw"
        )
        is None
    )
    assert (
        registry.async_get_entity_id(
            "binary_sensor", DOMAIN, f"{mock_charger.serial}-plug_connected"
        )
        is not None
    )
    assert (
        registry.async_get_entity_id(
            "binary_sensor", DOMAIN, f"{mock_charger.serial}-charging"
        )
        is not None
    )
    assert "alw" not in config_entry.runtime_data.push_entities
