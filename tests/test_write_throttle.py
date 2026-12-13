"""State writes of unchanged values are throttled; value changes are written at once."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, PropertyMock, patch

import pytest
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.core import HomeAssistant

from custom_components.wattpilot.const import (
    ATTR_ONLY_WRITE_INTERVAL,
    LAST_MESSAGE_WRITE_INTERVAL,
)
from custom_components.wattpilot.descriptions import (
    SOURCE_ATTRIBUTE,
    SOURCE_PROPERTY,
    WattpilotSensorEntityDescription,
)
from custom_components.wattpilot.entities import ChargerPlatformEntity
from custom_components.wattpilot.sensor import ChargerSensor

MONOTONIC = "custom_components.wattpilot.entities.time.monotonic"
ENABLED = "custom_components.wattpilot.entities.CoordinatorEntity.enabled"


def _entity(
    hass: HomeAssistant, entry: Any, charger: MagicMock
) -> ChargerPlatformEntity:
    charger.all_properties = {"test_prop": "a"}
    desc = WattpilotSensorEntityDescription(
        key="test", charger_key="test_prop", name="Test", source=SOURCE_PROPERTY
    )
    entity = ChargerPlatformEntity(hass, entry, desc, charger)
    entity._state_attr = "state"
    entity.async_write_ha_state = MagicMock()  # type: ignore[method-assign]
    return entity


async def _push(entity: ChargerPlatformEntity, value: Any, now: float) -> None:
    with (
        patch(ENABLED, new_callable=PropertyMock, return_value=True),
        patch(MONOTONIC, return_value=now),
    ):
        await entity.async_local_push(value)


@pytest.mark.asyncio
async def test_unchanged_value_written_once_per_interval(
    mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
) -> None:
    """A repeated value is skipped until ATTR_ONLY_WRITE_INTERVAL has passed."""
    entity = _entity(mock_hass, mock_config_entry, mock_charger)

    await _push(entity, "a", 1000.0)
    await _push(entity, "a", 1001.0)
    await _push(entity, "a", 1000.0 + ATTR_ONLY_WRITE_INTERVAL - 0.1)
    assert entity.async_write_ha_state.call_count == 1

    await _push(entity, "a", 1000.0 + ATTR_ONLY_WRITE_INTERVAL)
    assert entity.async_write_ha_state.call_count == 2


@pytest.mark.asyncio
async def test_changed_value_written_immediately(
    mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
) -> None:
    """A new value is written at once, however short the time since the last write."""
    entity = _entity(mock_hass, mock_config_entry, mock_charger)

    await _push(entity, "a", 1000.0)
    await _push(entity, "b", 1000.5)
    await _push(entity, "a", 1000.6)
    assert entity.async_write_ha_state.call_count == 3
    assert entity.state == "a"


@pytest.mark.asyncio
async def test_sensor_value_change_not_throttled(
    mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
) -> None:
    """
    Sensor validation stores the new value in _attr_native_value before the write.

    The throttle must compare with the last written value, or a power sensor would
    treat every new reading as unchanged and write only once a minute.
    """
    mock_charger.all_properties = {"test_power": 0.0}
    desc = WattpilotSensorEntityDescription(
        key="test_power",
        charger_key="test_power",
        source=SOURCE_PROPERTY,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="W",
    )
    sensor = ChargerSensor(mock_hass, mock_config_entry, desc, mock_charger)
    sensor.async_write_ha_state = MagicMock()  # type: ignore[method-assign]

    await _push(sensor, 0.0, 1000.0)
    await _push(sensor, 1500.0, 1001.0)
    await _push(sensor, 1500.0, 1002.0)
    await _push(sensor, 1600.0, 1003.0)
    assert sensor.async_write_ha_state.call_count == 3
    assert sensor.native_value == 1600.0


@pytest.mark.asyncio
async def test_disconnect_resets_throttle_for_reconnect_with_same_value(
    mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
) -> None:
    """After becoming unavailable, an unchanged value writes immediately on reconnect."""
    entity = _entity(mock_hass, mock_config_entry, mock_charger)
    entity.entity_id = "sensor.test"
    mock_hass.states.get = MagicMock(return_value=MagicMock(state="a"))

    await _push(entity, "a", 1000.0)
    assert entity.async_write_ha_state.call_count == 1

    # Simulate disconnect -> coordinator update writes unavailable and clears throttle cache.
    mock_charger.connected = False
    entity._handle_coordinator_update()
    assert entity.async_write_ha_state.call_count == 2

    # A late push arriving while disconnected must not re-populate the throttle cache.
    await _push(entity, "a", 1002.0)
    assert entity.async_write_ha_state.call_count == 3

    # Reconnect within ATTR_ONLY_WRITE_INTERVAL with the exact same value "a".
    mock_charger.connected = True
    await _push(entity, "a", 1005.0)
    assert entity.async_write_ha_state.call_count == 4


@pytest.mark.asyncio
async def test_write_throttle_seconds_skips_coordinator_sync_tasks_within_window(
    mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
) -> None:
    """Throttled attribute entities skip spawning sync tasks during the steady-state window."""
    import datetime as dt

    t0 = dt.datetime(2026, 12, 13, 3, 0, 0, tzinfo=dt.UTC)
    mock_charger.last_message_at = t0
    mock_charger.session_id = 1
    desc = WattpilotSensorEntityDescription(
        key="last_message",
        charger_key="last_message_at",
        source=SOURCE_ATTRIBUTE,
        device_class=SensorDeviceClass.TIMESTAMP,
        write_throttle_seconds=LAST_MESSAGE_WRITE_INTERVAL,
        extra_charger_attributes=("session_id",),
    )
    sensor = ChargerSensor(mock_hass, mock_config_entry, desc, mock_charger)
    sensor.entity_id = "sensor.test_last_message"
    sensor.async_write_ha_state = MagicMock()  # type: ignore[method-assign]
    mock_hass.states.get = MagicMock(return_value=MagicMock(state=t0.isoformat()))

    await _push(sensor, t0, 1000.0)
    assert sensor.async_write_ha_state.call_count == 1
    mock_hass.async_create_task.reset_mock()

    # Inside the 30-second window with unchanged session_id -> no async sync task created.
    with patch(MONOTONIC, return_value=1010.0):
        sensor._handle_coordinator_update()
    mock_hass.async_create_task.assert_not_called()

    # Session ID change inside the window -> sync task is scheduled immediately.
    mock_charger.session_id = 2
    with patch(MONOTONIC, return_value=1015.0):
        sensor._handle_coordinator_update()
    mock_hass.async_create_task.assert_called_once()

    # Once the 30-second window expires -> sync task is scheduled.
    mock_charger.session_id = 1
    sensor._sync_pending = False
    mock_hass.async_create_task.reset_mock()
    with patch(MONOTONIC, return_value=1000.0 + LAST_MESSAGE_WRITE_INTERVAL):
        sensor._handle_coordinator_update()
    mock_hass.async_create_task.assert_called_once()


@pytest.mark.asyncio
async def test_write_state_unavailable_skips_redundant_write_and_cancels_timer(
    mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
) -> None:
    """Late pushes while HA already shows unavailable skip redundant writes and cancel timers."""
    from homeassistant.const import STATE_UNAVAILABLE

    entity = _entity(mock_hass, mock_config_entry, mock_charger)
    entity.entity_id = "sensor.test"
    mock_hass.states.get = MagicMock(return_value=MagicMock(state=STATE_UNAVAILABLE))

    timer_cancel = MagicMock()
    entity._trailing_write_unsub = timer_cancel
    entity._last_write = 1000.0
    entity._last_written_state = "a"

    mock_charger.connected = False
    await _push(entity, "b", 1002.0)

    entity.async_write_ha_state.assert_not_called()
    timer_cancel.assert_called_once()
    assert entity._trailing_write_unsub is None
    assert entity._last_write is None
    assert entity.state != "b"


@pytest.mark.asyncio
async def test_write_throttle_seconds_does_not_mutate_state_when_throttled(
    mock_hass: HomeAssistant, mock_config_entry: Any, mock_charger: MagicMock
) -> None:
    """Throttled writes leave the entity's in-memory state matching the written HA state."""
    import datetime as dt

    t0 = dt.datetime(2026, 12, 13, 3, 0, 0, tzinfo=dt.UTC)
    t10 = t0 + dt.timedelta(seconds=10)
    mock_charger.last_message_at = t0
    mock_charger.session_id = 1
    desc = WattpilotSensorEntityDescription(
        key="last_message",
        charger_key="last_message_at",
        source=SOURCE_ATTRIBUTE,
        device_class=SensorDeviceClass.TIMESTAMP,
        write_throttle_seconds=LAST_MESSAGE_WRITE_INTERVAL,
        extra_charger_attributes=("session_id",),
    )
    sensor = ChargerSensor(mock_hass, mock_config_entry, desc, mock_charger)
    sensor.entity_id = "sensor.test_last_message"
    sensor.async_write_ha_state = MagicMock()  # type: ignore[method-assign]

    await _push(sensor, t0, 1000.0)
    assert sensor.native_value == t0
    assert sensor.async_write_ha_state.call_count == 1

    # Push t10 inside the 30-second window -> throttled, native_value stays t0, trailing timer scheduled.
    await _push(sensor, t10, 1010.0)
    assert sensor.native_value == t0
    assert sensor.async_write_ha_state.call_count == 1
    assert sensor._trailing_write_unsub is not None
