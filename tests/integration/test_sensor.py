"""Sensor tests against a real Home Assistant instance."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import RELOAD_AFTER_UPDATE_DELAY
from homeassistant.const import (
    EVENT_STATE_CHANGED,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    EntityCategory,
)
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

if TYPE_CHECKING:
    from unittest.mock import AsyncMock, MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.common import MockConfigEntry


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _find_last_message_entity(
    hass: HomeAssistant, entry: MockConfigEntry
) -> er.RegistryEntry | None:
    registry = er.async_get(hass)
    return next(
        (
            ent
            for ent in er.async_entries_for_config_entry(registry, entry.entry_id)
            if ent.domain == "sensor" and ent.translation_key == "last_message"
        ),
        None,
    )


async def test_last_message_disabled_by_default_and_initial_state_when_enabled(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """last_message is a disabled-by-default diagnostic TIMESTAMP sensor with session_id."""
    initial_ts = dt.datetime(2026, 12, 13, 3, 0, 0, tzinfo=dt.UTC)
    mock_charger.last_message_at = initial_ts
    mock_charger.session_id = 7

    await _setup(hass, config_entry)

    reg_entry = _find_last_message_entity(hass, config_entry)
    assert reg_entry is not None
    assert reg_entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert reg_entry.translation_key == "last_message"
    assert reg_entry.original_name == "Last Message"
    assert reg_entry.original_device_class == SensorDeviceClass.TIMESTAMP
    assert reg_entry.entity_category == EntityCategory.DIAGNOSTIC
    assert hass.states.get(reg_entry.entity_id) is None

    # Enabling via the entity registry and reloading exposes the timestamp and session_id immediately.
    registry = er.async_get(hass)
    registry.async_update_entity(reg_entry.entity_id, disabled_by=None)
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(reg_entry.entity_id)
    assert state is not None
    parsed = dt_util.parse_datetime(state.state)
    assert parsed is not None
    assert parsed.tzinfo is not None
    assert parsed == initial_ts
    assert state.attributes["session_id"] == 7
    assert state.attributes["device_class"] == SensorDeviceClass.TIMESTAMP


async def _enable_last_message(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    t0: dt.datetime,
) -> str:
    """Set up entry, enable last_message via entity registry, and let HA reload it at t0."""
    freezer.move_to(t0 - dt.timedelta(seconds=RELOAD_AFTER_UPDATE_DELAY))
    await _setup(hass, entry)
    reg_entry = _find_last_message_entity(hass, entry)
    assert reg_entry is not None
    er.async_get(hass).async_update_entity(reg_entry.entity_id, disabled_by=None)
    freezer.move_to(t0)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    return reg_entry.entity_id


async def test_last_message_steady_state_writes_throttled_to_30_seconds(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Steady-state property pushes throttle last_message HA state writes to once per 30 seconds."""
    t0 = dt.datetime(2026, 12, 13, 3, 0, 0, tzinfo=dt.UTC)
    mock_charger.last_message_at = t0
    mock_charger.session_id = 1

    entity_id = await _enable_last_message(hass, config_entry, freezer, t0)
    on_property_change = mock_charger.on_property_change.call_args.args[0]

    initial_state = hass.states.get(entity_id)
    assert initial_state is not None
    assert dt_util.parse_datetime(initial_state.state) == t0

    written: list[str] = []
    unsub = hass.bus.async_listen(
        EVENT_STATE_CHANGED,
        lambda event: (
            written.append(event.data["new_state"].state)
            if event.data["entity_id"] == entity_id
            and event.data.get("new_state") is not None
            else None
        ),
    )
    try:
        # High-frequency ~1 Hz pushes within the 30-second window must not write state.
        for offset in (1, 10, 29):
            ts = t0 + dt.timedelta(seconds=offset)
            freezer.move_to(ts)
            mock_charger.last_message_at = ts
            nrg = list(mock_charger.all_properties["nrg"])
            nrg[11] = float(offset * 100)
            mock_charger.all_properties["nrg"] = nrg
            await on_property_change("nrg", nrg)
            await hass.async_block_till_done()

        assert written == []
        state = hass.states.get(entity_id)
        assert state is not None
        assert dt_util.parse_datetime(state.state) == t0

        # At 30 seconds elapsed, the next push writes the fresh timestamp.
        t30 = t0 + dt.timedelta(seconds=30)
        freezer.move_to(t30)
        mock_charger.last_message_at = t30
        await on_property_change("nrg", mock_charger.all_properties["nrg"])
        await hass.async_block_till_done()

        assert len(written) == 1
        state = hass.states.get(entity_id)
        assert state is not None
        assert dt_util.parse_datetime(state.state) == t30
        assert state.attributes["session_id"] == 1

        # Another push 15 seconds later is throttled again.
        t45 = t0 + dt.timedelta(seconds=45)
        freezer.move_to(t45)
        mock_charger.last_message_at = t45
        await on_property_change("nrg", mock_charger.all_properties["nrg"])
        await hass.async_block_till_done()

        assert len(written) == 1
        state = hass.states.get(entity_id)
        assert state is not None
        assert dt_util.parse_datetime(state.state) == t30

        # At 60 seconds (30 seconds after the t30 write), the next push writes again.
        t60 = t0 + dt.timedelta(seconds=60)
        freezer.move_to(t60)
        mock_charger.last_message_at = t60
        await on_property_change("nrg", mock_charger.all_properties["nrg"])
        await hass.async_block_till_done()

        assert len(written) == 2
        state = hass.states.get(entity_id)
        assert state is not None
        assert dt_util.parse_datetime(state.state) == t60
    finally:
        unsub()


async def test_last_message_disconnect_unavailable_and_reconnect_bypasses_throttle(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Disconnect flips last_message unavailable immediately; reconnect writes fresh state within 30s."""
    t0 = dt.datetime(2026, 12, 13, 3, 0, 0, tzinfo=dt.UTC)
    mock_charger.last_message_at = t0
    mock_charger.session_id = 1

    entity_id = await _enable_last_message(hass, config_entry, freezer, t0)
    on_connection_change = mock_charger.on_connection_change.call_args.args[0]
    on_property_change = mock_charger.on_property_change.call_args.args[0]
    saved_props = dict(mock_charger.all_properties)

    # Disconnect 5 seconds after initial write (inside the 30s throttle window).
    t5 = t0 + dt.timedelta(seconds=5)
    freezer.move_to(t5)
    mock_charger.connected = False
    mock_charger.properties_initialized = False
    mock_charger.all_properties = {}
    on_connection_change(False)

    # Must immediately become unavailable synchronously without waiting for another push.
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_UNAVAILABLE

    # Reconnect at t0 + 10s (still inside the original 30s window) with a new session_id.
    t10 = t0 + dt.timedelta(seconds=10)
    freezer.move_to(t10)
    transitions: list[str] = []
    unsub = hass.bus.async_listen(
        EVENT_STATE_CHANGED,
        lambda event: (
            transitions.append(event.data["new_state"].state)
            if event.data["entity_id"] == entity_id
            and event.data.get("new_state") is not None
            else None
        ),
    )
    try:
        mock_charger.connected = True
        mock_charger.properties_initialized = True
        mock_charger.all_properties = dict(saved_props)
        mock_charger.last_message_at = t10
        mock_charger.session_id = 2
        on_connection_change(True)
        await hass.async_block_till_done()
    finally:
        unsub()

    # Transitions directly unavailable -> t10 without flashing stale t0.
    assert transitions == [t10.isoformat()]
    state = hass.states.get(entity_id)
    assert state is not None
    assert dt_util.parse_datetime(state.state) == t10
    assert state.attributes["session_id"] == 2

    # Steady-state throttling resumes from the reconnect write at t10.
    t20 = t10 + dt.timedelta(seconds=10)
    freezer.move_to(t20)
    mock_charger.last_message_at = t20
    await on_property_change("nrg", mock_charger.all_properties["nrg"])
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state is not None
    assert dt_util.parse_datetime(state.state) == t10

    t40 = t10 + dt.timedelta(seconds=30)
    freezer.move_to(t40)
    mock_charger.last_message_at = t40
    await on_property_change("nrg", mock_charger.all_properties["nrg"])
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state is not None
    assert dt_util.parse_datetime(state.state) == t40
    assert state.attributes["session_id"] == 2


async def test_last_message_session_id_change_bypasses_throttle(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A new session_id bypasses the 30-second steady-state throttle and writes immediately."""
    t0 = dt.datetime(2026, 12, 13, 3, 0, 0, tzinfo=dt.UTC)
    mock_charger.last_message_at = t0
    mock_charger.session_id = 1

    entity_id = await _enable_last_message(hass, config_entry, freezer, t0)
    on_connection_change = mock_charger.on_connection_change.call_args.args[0]

    t5 = t0 + dt.timedelta(seconds=5)
    freezer.move_to(t5)
    mock_charger.last_message_at = t5
    mock_charger.session_id = 2
    on_connection_change(True)
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert dt_util.parse_datetime(state.state) == t5
    assert state.attributes["session_id"] == 2


async def test_last_message_none_initial_writes_unknown_then_first_timestamp_immediately(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """When last_message_at starts as None, state is unknown with session_id and writes the first timestamp immediately."""
    t0 = dt.datetime(2026, 12, 13, 3, 0, 0, tzinfo=dt.UTC)
    mock_charger.last_message_at = None
    mock_charger.session_id = 3

    entity_id = await _enable_last_message(hass, config_entry, freezer, t0)
    on_property_change = mock_charger.on_property_change.call_args.args[0]

    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_UNKNOWN
    assert state.attributes["session_id"] == 3

    t2 = t0 + dt.timedelta(seconds=2)
    freezer.move_to(t2)
    mock_charger.last_message_at = t2
    await on_property_change("nrg", mock_charger.all_properties["nrg"])
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert dt_util.parse_datetime(state.state) == t2
    assert state.attributes["session_id"] == 3


async def test_last_message_unchanged_timestamp_after_window_does_not_delay_next_change(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """An unchanged timestamp after 30s does not restart the throttle before the next real update."""
    t0 = dt.datetime(2026, 12, 13, 3, 0, 0, tzinfo=dt.UTC)
    mock_charger.last_message_at = t0
    mock_charger.session_id = 1

    entity_id = await _enable_last_message(hass, config_entry, freezer, t0)
    on_property_change = mock_charger.on_property_change.call_args.args[0]

    # At t0 + 30s, coordinator fires while last_message_at is still t0.
    t30 = t0 + dt.timedelta(seconds=30)
    freezer.move_to(t30)
    await on_property_change("nrg", mock_charger.all_properties["nrg"])
    await hass.async_block_till_done()

    # One second later a new timestamp arrives and must write immediately.
    t31 = t0 + dt.timedelta(seconds=31)
    freezer.move_to(t31)
    mock_charger.last_message_at = t31
    await on_property_change("nrg", mock_charger.all_properties["nrg"])
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert dt_util.parse_datetime(state.state) == t31


async def test_last_message_updates_on_non_property_websocket_frames(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Non-property WebSocket frames (on_message) update last_message once the 30s window elapses."""
    t0 = dt.datetime(2026, 12, 13, 3, 0, 0, tzinfo=dt.UTC)
    mock_charger.last_message_at = t0
    mock_charger.session_id = 1

    entity_id = await _enable_last_message(hass, config_entry, freezer, t0)
    on_message = mock_charger.on_message.call_args.args[0]

    # Inside the 30s window: raw non-property frame does not write immediately.
    t10 = t0 + dt.timedelta(seconds=10)
    freezer.move_to(t10)
    mock_charger.last_message_at = t10
    on_message({"type": "pong"})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert dt_util.parse_datetime(state.state) == t0

    # At 30s elapsed: a raw non-property frame updates last_message without any property change.
    t30 = t0 + dt.timedelta(seconds=30)
    freezer.move_to(t30)
    mock_charger.last_message_at = t30
    on_message({"type": "pong"})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert dt_util.parse_datetime(state.state) == t30
    assert state.attributes["session_id"] == 1


async def test_last_message_trailing_edge_flush_and_disconnect_cancels_timer(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A throttled message flushes at window expiry without another frame; disconnect cancels pending flush."""
    t0 = dt.datetime(2026, 12, 13, 3, 0, 0, tzinfo=dt.UTC)
    mock_charger.last_message_at = t0
    mock_charger.session_id = 1

    entity_id = await _enable_last_message(hass, config_entry, freezer, t0)
    on_message = mock_charger.on_message.call_args.args[0]
    on_connection_change = mock_charger.on_connection_change.call_args.args[0]

    # Burst ends at t0 + 25s inside the 30s window; no further frames arrive.
    t25 = t0 + dt.timedelta(seconds=25)
    freezer.move_to(t25)
    mock_charger.last_message_at = t25
    on_message({"type": "pong"})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert dt_util.parse_datetime(state.state) == t0

    # At t0 + 30s, the trailing-edge timer fires automatically and writes t25.
    t30 = t0 + dt.timedelta(seconds=30)
    freezer.move_to(t30)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert dt_util.parse_datetime(state.state) == t25

    # Next message arrives inside the new 30s window (t30..t60), scheduling a trailing timer at t60.
    t40 = t0 + dt.timedelta(seconds=40)
    freezer.move_to(t40)
    mock_charger.last_message_at = t40
    on_message({"type": "pong"})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state is not None
    assert dt_util.parse_datetime(state.state) == t25

    # Disconnect at t50 before the trailing timer fires: timer must cancel cleanly.
    t50 = t0 + dt.timedelta(seconds=50)
    freezer.move_to(t50)
    mock_charger.connected = False
    mock_charger.properties_initialized = False
    mock_charger.all_properties = {}
    on_connection_change(False)

    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_UNAVAILABLE

    events: list[str] = []
    unsub = hass.bus.async_listen(
        EVENT_STATE_CHANGED,
        lambda event: (
            events.append(event.data["new_state"].state)
            if event.data["entity_id"] == entity_id
            and event.data.get("new_state") is not None
            else None
        ),
    )
    try:
        t65 = t0 + dt.timedelta(seconds=65)
        freezer.move_to(t65)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    finally:
        unsub()

    assert events == []
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_UNAVAILABLE
