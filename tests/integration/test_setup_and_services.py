"""Setup, unload and service tests against a real Home Assistant instance."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import EVENT_STATE_CHANGED, STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry
from wattpilot_api import AuthenticationError, WattpilotError

from custom_components.wattpilot.const import DOMAIN

from .conftest import ENTRY_DATA

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _device_id(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert devices
    return devices[0].id


async def test_setup_and_unload(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """The entry loads, creates entities and disconnects on unload."""
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.LOADED
    connect_charger.assert_awaited_once()
    assert connect_charger.await_args.args[1] == config_entry.data
    assert hass.states.async_entity_ids("sensor")
    mock_charger.on_property_change.assert_called_once()
    mock_charger.on_connection_change.assert_called_once()
    mock_charger.on_message.assert_called_once()
    for service in (
        "set_next_trip",
        "set_charging_schedule",
        "set_goe_cloud",
        "disconnect_charger",
        "reconnect_charger",
    ):
        assert hass.services.has_service(DOMAIN, service)

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED
    mock_charger.disconnect.assert_awaited()
    mock_charger.on_property_change.return_value.assert_called_once()
    mock_charger.on_connection_change.return_value.assert_called_once()
    mock_charger.on_message.return_value.assert_called_once()
    # Services are integration-wide and stay registered (action-setup rule).
    assert hass.services.has_service(DOMAIN, "set_next_trip")


async def test_setup_auth_failure_starts_reauth(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """A rejected password puts the entry in error and starts reauth."""
    with patch(
        "custom_components.wattpilot.async_connect_new_charger",
        AsyncMock(side_effect=AuthenticationError("bad password")),
    ):
        await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


@pytest.mark.parametrize("error", [WattpilotError("timeout"), OSError("refused")])
async def test_setup_connection_failure_retries(
    hass: HomeAssistant, config_entry: MockConfigEntry, error: Exception
) -> None:
    """Connection problems are retried later."""
    with patch(
        "custom_components.wattpilot.async_connect_new_charger",
        AsyncMock(side_effect=error),
    ):
        await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_first_refresh_failure_disconnects(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """A charger that is not initialised is retried and its socket closed."""
    mock_charger.properties_initialized = False

    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    mock_charger.disconnect.assert_awaited_once()


async def test_platform_setup_failure_disconnects(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """If forwarding to platforms fails the charger connection is closed."""
    with patch.object(
        hass.config_entries,
        "async_forward_entry_setups",
        AsyncMock(side_effect=RuntimeError("boom")),
    ):
        await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    mock_charger.disconnect.assert_awaited_once()


async def test_set_next_trip(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """set_next_trip passes a parsed time to the charger."""
    mock_charger.set_next_trip = AsyncMock()
    await _setup(hass, config_entry)

    await hass.services.async_call(
        DOMAIN,
        "set_next_trip",
        {"device_id": _device_id(hass, config_entry), "trigger_time": "06:30:00"},
        blocking=True,
    )

    mock_charger.set_next_trip.assert_awaited_once_with(dt.time(6, 30))


async def test_service_charger_error_raises(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """Library failures surface as translated HomeAssistantError."""
    mock_charger.set_next_trip = AsyncMock(side_effect=WattpilotError("nope"))
    await _setup(hass, config_entry)

    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            DOMAIN,
            "set_next_trip",
            {"device_id": _device_id(hass, config_entry), "trigger_time": "06:30"},
            blocking=True,
        )
    assert err.value.translation_key == "service_failed"


async def test_service_unknown_device(
    hass: HomeAssistant, config_entry: MockConfigEntry, connect_charger: AsyncMock
) -> None:
    """An unknown device id is a validation error."""
    await _setup(hass, config_entry)

    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN, "disconnect_charger", {"device_id": "missing"}, blocking=True
        )
    assert err.value.translation_key == "device_not_found"


async def test_service_foreign_device(
    hass: HomeAssistant, config_entry: MockConfigEntry, connect_charger: AsyncMock
) -> None:
    """A device of another integration is rejected."""
    await _setup(hass, config_entry)
    other = MockConfigEntry(domain="other")
    other.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=other.entry_id, identifiers={("other", "x")}, name="Lamp"
    )

    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN, "disconnect_charger", {"device_id": device.id}, blocking=True
        )
    assert err.value.translation_key == "device_not_wattpilot"


async def test_service_entry_not_loaded(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
) -> None:
    """Calling a service for an unloaded charger is a validation error."""
    await _setup(hass, config_entry)
    device_id = _device_id(hass, config_entry)
    await hass.config_entries.async_unload(config_entry.entry_id)

    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN, "disconnect_charger", {"device_id": device_id}, blocking=True
        )
    assert err.value.translation_key == "entry_not_loaded"


async def test_set_goe_cloud(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """Enabling returns the cloud credentials; disabling reports the new state."""
    mock_charger.enable_cloud_api = AsyncMock(
        return_value=MagicMock(api_key="key", url="https://cloud")
    )
    mock_charger.disable_cloud_api = AsyncMock()
    await _setup(hass, config_entry)
    device_id = _device_id(hass, config_entry)

    enabled = await hass.services.async_call(
        DOMAIN,
        "set_goe_cloud",
        {"device_id": device_id, "cloud_api": True},
        blocking=True,
        return_response=True,
    )
    disabled = await hass.services.async_call(
        DOMAIN,
        "set_goe_cloud",
        {"device_id": device_id, "cloud_api": False},
        blocking=True,
        return_response=True,
    )

    assert enabled == {"enabled": True, "api_key": "key", "url": "https://cloud"}
    assert disabled == {"enabled": False}

    mock_charger.enable_cloud_api.side_effect = WattpilotError("offline")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN,
            "set_goe_cloud",
            {"device_id": device_id, "cloud_api": True},
            blocking=True,
        )


async def test_disconnect_and_reconnect(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """disconnect/reconnect drive the charger connection."""
    await _setup(hass, config_entry)
    device_id = _device_id(hass, config_entry)
    mock_charger.disconnect.reset_mock()

    await hass.services.async_call(
        DOMAIN, "disconnect_charger", {"device_id": device_id}, blocking=True
    )
    mock_charger.disconnect.assert_awaited_once()

    with patch("custom_components.wattpilot.services.asyncio.sleep", AsyncMock()):
        await hass.services.async_call(
            DOMAIN, "reconnect_charger", {"device_id": device_id}, blocking=True
        )
    mock_charger.connect.assert_awaited()

    mock_charger.disconnect.side_effect = WattpilotError("socket")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, "disconnect_charger", {"device_id": device_id}, blocking=True
        )
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, "reconnect_charger", {"device_id": device_id}, blocking=True
        )

    mock_charger.disconnect.side_effect = None
    mock_charger.connect.side_effect = WattpilotError("refused")
    with (
        patch("custom_components.wattpilot.services.asyncio.sleep", AsyncMock()),
        pytest.raises(HomeAssistantError) as err,
    ):
        await hass.services.async_call(
            DOMAIN, "reconnect_charger", {"device_id": device_id}, blocking=True
        )
    assert err.value.translation_key == "reconnect_failed"


async def test_property_push_updates_coordinator(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """Websocket pushes reach the coordinator through the registered callback."""
    await _setup(hass, config_entry)
    on_change = mock_charger.on_property_change.call_args.args[0]

    await on_change("amp", 12)

    assert config_entry.runtime_data.coordinator.data["amp"] == 12


async def test_setup_migrates_legacy_unique_id(
    hass: HomeAssistant, connect_charger: AsyncMock
) -> None:
    """Entries keyed by IP address are re-keyed by the charger serial on setup."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Garage",
        unique_id="192.168.1.100",
        data=dict(ENTRY_DATA),
    )
    other = MockConfigEntry(
        domain=DOMAIN, title="Other", unique_id="192.168.1.200", data={}
    )
    await _setup(hass, entry)
    assert entry.unique_id == "12345678"

    # A second legacy entry for the same charger keeps its id and logs a warning.
    other.add_to_hass(hass)
    from custom_components.wattpilot import _async_migrate_unique_id

    _async_migrate_unique_id(hass, other, "12345678")
    assert other.unique_id == "192.168.1.200"


async def test_set_charging_schedule_service(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """set_charging_schedule updates targeted day groups and validates inputs."""
    mock_charger.set_property = AsyncMock()
    await _setup(hass, config_entry)
    device_id = _device_id(hass, config_entry)

    await hass.services.async_call(
        DOMAIN,
        "set_charging_schedule",
        {
            "device_id": device_id,
            "schedule": "all",
            "control": "Allow Charging + PV Surplus",
            "start_time_1": "23:00:00",
            "end_time_1": "15:00:00",
            "start_time_2": "06:00:00",
            "end_time_2": "08:00:00",
        },
        blocking=True,
    )
    assert mock_charger.set_property.await_count == 3
    assert mock_charger.all_properties["sch_week"]["control"] == 3
    assert mock_charger.all_properties["sch_satur"]["ranges"][0]["begin"] == {
        "hour": 23,
        "minute": 0,
        "second": 0,
    }
    assert mock_charger.all_properties["sch_sund"]["ranges"][1]["end"] == {
        "hour": 8,
        "minute": 0,
        "second": 0,
    }

    # Numeric control option
    await hass.services.async_call(
        DOMAIN,
        "set_charging_schedule",
        {"device_id": device_id, "schedule": "weekday", "control": 0},
        blocking=True,
    )
    assert mock_charger.all_properties["sch_week"]["control"] == 0

    # Validation errors: invalid control, bool control, empty update, charger failure
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "set_charging_schedule",
            {"device_id": device_id, "schedule": "weekday", "control": "invalid"},
            blocking=True,
        )
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "set_charging_schedule",
            {"device_id": device_id, "schedule": "weekday", "control": 99},
            blocking=True,
        )
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "set_charging_schedule",
            {"device_id": device_id, "schedule": "weekday", "control": True},
            blocking=True,
        )
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "set_charging_schedule",
            {"device_id": device_id, "schedule": "weekday"},
            blocking=True,
        )

    mock_charger.set_property.side_effect = WattpilotError("timeout")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN,
            "set_charging_schedule",
            {"device_id": device_id, "schedule": "weekday", "control": 1},
            blocking=True,
        )


def _entry_entity_ids(hass: HomeAssistant, entry: MockConfigEntry) -> list[str]:
    """Return all enabled entity IDs registered for the config entry."""
    registry = er.async_get(hass)
    return [
        ent.entity_id
        for ent in er.async_entries_for_config_entry(registry, entry.entry_id)
        if ent.disabled_by is None
    ]


async def test_unexpected_disconnect_marks_all_entities_unavailable(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """An unexpected WebSocket drop immediately marks every Wattpilot entity unavailable."""
    # Ensure a switch entity (fre) and clean attribute values are active too.
    mock_charger.all_properties["fre"] = True
    mock_charger.phases_in_use = 3

    await _setup(hass, config_entry)

    entity_ids = _entry_entity_ids(hass, config_entry)
    assert entity_ids
    domains = {eid.split(".")[0] for eid in entity_ids}
    assert {
        "sensor",
        "binary_sensor",
        "switch",
        "number",
        "select",
        "time",
        "button",
        "update",
    } <= domains

    for entity_id in entity_ids:
        state = hass.states.get(entity_id)
        assert state is not None, f"missing state for {entity_id}"
        assert state.state != STATE_UNAVAILABLE, f"{entity_id} started unavailable"

    # Simulate wattpilot-api>=1.7.0 unexpected disconnect invalidation + callback.
    on_connection_change = mock_charger.on_connection_change.call_args.args[0]
    mock_charger.connected = False
    mock_charger.properties_initialized = False
    mock_charger.all_properties = {}
    mock_charger.access_state = None
    mock_charger.car_connected = None
    mock_charger.phases_in_use = None

    on_connection_change(False)

    coordinator = config_entry.runtime_data.coordinator
    assert coordinator.data == {}
    assert coordinator.last_update_success is False

    # Every entity must flip to unavailable immediately (no extra poll/push).
    for entity_id in entity_ids:
        state = hass.states.get(entity_id)
        assert state is not None, f"missing state for {entity_id}"
        assert state.state == STATE_UNAVAILABLE, (
            f"{entity_id} stayed {state.state!r} after disconnect"
        )

    await hass.async_block_till_done()
    for entity_id in entity_ids:
        state = hass.states.get(entity_id)
        assert state is not None
        assert state.state == STATE_UNAVAILABLE, (
            f"{entity_id} changed to {state.state!r} after disconnect drained"
        )


async def test_disconnect_and_reconnect_services_no_stale_flash(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """disconnect_charger flips all entities unavailable; reconnect_charger restores fresh values without stale flash."""
    # Start in an active charging session with known pre-disconnect values.
    mock_charger.all_properties["alw"] = True
    mock_charger.all_properties["car"] = 2
    mock_charger.all_properties["fre"] = True
    mock_charger.all_properties["amp"] = 6
    mock_charger.all_properties["nrg"][11] = 3450.0
    mock_charger.access_state = "open"
    mock_charger.car_connected = "charging"
    mock_charger.phases_in_use = 3

    await _setup(hass, config_entry)

    device_id = _device_id(hass, config_entry)
    entity_ids = _entry_entity_ids(hass, config_entry)
    on_connection_change = mock_charger.on_connection_change.call_args.args[0]

    assert hass.states.get("sensor.test_wattpilot_charging_power").state == "3450.0"
    assert hass.states.get("binary_sensor.test_wattpilot_allow_charging").state == "on"
    assert hass.states.get("binary_sensor.test_wattpilot_charging").state == "on"
    assert hass.states.get("binary_sensor.test_wattpilot_plug_connected").state == "on"
    assert hass.states.get("switch.test_wattpilot_remain_in_eco_mode").state == "on"
    assert hass.states.get("number.test_wattpilot_max_charging_current").state == "6.0"
    assert hass.states.get("sensor.test_wattpilot_access_state").state == "open"

    # Build fresh post-reconnect snapshot where several values changed while offline,
    # while amp remains unchanged (6) to verify ATTR_ONLY_WRITE_INTERVAL does not block recovery.
    reconnected_props = dict(mock_charger.all_properties)
    reconnected_props["alw"] = False
    reconnected_props["car"] = 1
    reconnected_props["fre"] = False
    reconnected_props["amp"] = 6
    reconnected_nrg = list(mock_charger.all_properties["nrg"])
    reconnected_nrg[11] = 0.0
    reconnected_props["nrg"] = reconnected_nrg

    async def _simulate_disconnect() -> None:
        mock_charger.connected = False
        mock_charger.properties_initialized = False
        mock_charger.all_properties = {}
        mock_charger.access_state = None
        mock_charger.car_connected = None
        mock_charger.phases_in_use = None
        on_connection_change(False)

    async def _simulate_connect() -> None:
        mock_charger.connected = True
        mock_charger.properties_initialized = True
        mock_charger.all_properties = dict(reconnected_props)
        mock_charger.access_state = "locked"
        mock_charger.car_connected = "no car"
        mock_charger.phases_in_use = 1
        on_connection_change(True)

    mock_charger.disconnect = AsyncMock(side_effect=_simulate_disconnect)
    mock_charger.connect = AsyncMock(side_effect=_simulate_connect)

    # 1. disconnect_charger immediately flips every entity to unavailable.
    await hass.services.async_call(
        DOMAIN, "disconnect_charger", {"device_id": device_id}, blocking=True
    )
    for entity_id in entity_ids:
        state = hass.states.get(entity_id)
        assert state is not None
        assert state.state == STATE_UNAVAILABLE, (
            f"{entity_id} stayed {state.state!r} after disconnect_charger"
        )

    # Record every single state_changed event during reconnect to detect any transient flash.
    transitions: dict[str, list[str]] = {}
    unsub = hass.bus.async_listen(
        EVENT_STATE_CHANGED,
        lambda event: (
            transitions.setdefault(event.data["entity_id"], []).append(
                event.data["new_state"].state
            )
            if event.data.get("new_state") is not None
            else None
        ),
    )
    try:
        with patch("custom_components.wattpilot.services.asyncio.sleep", AsyncMock()):
            await hass.services.async_call(
                DOMAIN, "reconnect_charger", {"device_id": device_id}, blocking=True
            )
        await hass.async_block_till_done()
    finally:
        unsub()

    # 2. Every entity is available again with fresh session values.
    for entity_id in entity_ids:
        state = hass.states.get(entity_id)
        assert state is not None
        assert state.state != STATE_UNAVAILABLE, (
            f"{entity_id} remained unavailable after reconnect_charger"
        )

    assert hass.states.get("sensor.test_wattpilot_charging_power").state == "0.0"
    assert hass.states.get("binary_sensor.test_wattpilot_allow_charging").state == "off"
    assert hass.states.get("binary_sensor.test_wattpilot_charging").state == "off"
    assert hass.states.get("binary_sensor.test_wattpilot_plug_connected").state == "off"
    assert hass.states.get("switch.test_wattpilot_remain_in_eco_mode").state == "off"
    assert hass.states.get("number.test_wattpilot_max_charging_current").state == "6.0"
    assert hass.states.get("sensor.test_wattpilot_access_state").state == "locked"

    # 3. Stale pre-disconnect values must NEVER appear even transiently.
    assert transitions["sensor.test_wattpilot_charging_power"] == ["0.0"]
    assert transitions["binary_sensor.test_wattpilot_allow_charging"] == ["off"]
    assert transitions["binary_sensor.test_wattpilot_charging"] == ["off"]
    assert transitions["binary_sensor.test_wattpilot_plug_connected"] == ["off"]
    assert transitions["switch.test_wattpilot_remain_in_eco_mode"] == ["off"]
    assert transitions["sensor.test_wattpilot_access_state"] == ["locked"]
    assert transitions["number.test_wattpilot_max_charging_current"] == ["6.0"]


async def test_auto_reconnect_with_concurrent_property_pushes_no_stale_flash(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """Auto-reconnect (on_connection_change(True)) with queued property pushes never flashes stale state."""
    mock_charger.all_properties["car"] = 2
    mock_charger.all_properties["nrg"][11] = 7400.0
    mock_charger.all_properties["cards"] = [
        {"name": "Card 1", "energy": 500, "cardId": True}
    ]
    mock_charger.phases_in_use = 3

    await _setup(hass, config_entry)

    # Enable the disabled-by-default namespacelist entity (id_chip_0) so it's tested too.
    registry = er.async_get(hass)
    chip_entity = next(
        ent
        for ent in er.async_entries_for_config_entry(registry, config_entry.entry_id)
        if ent.unique_id.endswith("-cards_0")
    )
    registry.async_update_entity(chip_entity.entity_id, disabled_by=None)
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.test_wattpilot_charging_power").state == "7400.0"
    assert hass.states.get(chip_entity.entity_id).state == "500"

    on_connection_change = mock_charger.on_connection_change.call_args.args[0]
    on_property_change = mock_charger.on_property_change.call_args.args[0]

    # Disconnect
    reconnected_props = dict(mock_charger.all_properties)
    reconnected_props["alw"] = False
    reconnected_props["car"] = 1
    reconnected_nrg = list(mock_charger.all_properties["nrg"])
    reconnected_nrg[11] = 1100.0
    reconnected_props["nrg"] = reconnected_nrg
    reconnected_props["cards"] = [{"name": "Card 1", "energy": 950, "cardId": True}]

    mock_charger.connected = False
    mock_charger.properties_initialized = False
    mock_charger.all_properties = {}
    mock_charger.phases_in_use = None
    on_connection_change(False)

    assert (
        hass.states.get("sensor.test_wattpilot_charging_power").state
        == STATE_UNAVAILABLE
    )
    assert hass.states.get(chip_entity.entity_id).state == STATE_UNAVAILABLE

    transitions: dict[str, list[str]] = {}
    unsub = hass.bus.async_listen(
        EVENT_STATE_CHANGED,
        lambda event: (
            transitions.setdefault(event.data["entity_id"], []).append(
                event.data["new_state"].state
            )
            if event.data.get("new_state") is not None
            else None
        ),
    )
    try:
        # Simulate real fullStatus: properties populate, property push tasks are queued,
        # and on_connection_change(True) fires synchronously before those tasks finish.
        mock_charger.connected = True
        mock_charger.properties_initialized = True
        mock_charger.all_properties = dict(reconnected_props)
        mock_charger.phases_in_use = 1

        push_task = hass.async_create_task(on_property_change("nrg", reconnected_nrg))
        on_connection_change(True)

        # Even synchronously right after on_connection_change(True), stale 7400.0 must NOT be shown.
        assert hass.states.get("sensor.test_wattpilot_charging_power").state in (
            STATE_UNAVAILABLE,
            "1100.0",
        )
        assert hass.states.get(chip_entity.entity_id).state in (
            STATE_UNAVAILABLE,
            "950",
        )

        await push_task
        await hass.async_block_till_done()
    finally:
        unsub()

    assert hass.states.get("sensor.test_wattpilot_charging_power").state == "1100.0"
    assert hass.states.get(chip_entity.entity_id).state == "950"
    assert hass.states.get("binary_sensor.test_wattpilot_allow_charging").state == "off"
    assert hass.states.get("binary_sensor.test_wattpilot_charging").state == "off"
    assert transitions["sensor.test_wattpilot_charging_power"] == ["1100.0"]
    assert transitions[chip_entity.entity_id] == ["950"]
    assert transitions["binary_sensor.test_wattpilot_allow_charging"] == ["off"]
    assert transitions["binary_sensor.test_wattpilot_charging"] == ["off"]


async def test_reconnect_attribute_none_writes_unknown_without_stale_flash(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """An attribute sensor whose new-session value is None transitions unavailable -> unknown."""
    mock_charger.access_state = "open"
    await _setup(hass, config_entry)
    assert hass.states.get("sensor.test_wattpilot_access_state").state == "open"

    on_connection_change = mock_charger.on_connection_change.call_args.args[0]
    saved_props = dict(mock_charger.all_properties)

    mock_charger.connected = False
    mock_charger.properties_initialized = False
    mock_charger.all_properties = {}
    mock_charger.access_state = None
    on_connection_change(False)
    assert (
        hass.states.get("sensor.test_wattpilot_access_state").state == STATE_UNAVAILABLE
    )

    transitions: list[str] = []
    unsub = hass.bus.async_listen(
        EVENT_STATE_CHANGED,
        lambda event: (
            transitions.append(event.data["new_state"].state)
            if event.data["entity_id"] == "sensor.test_wattpilot_access_state"
            and event.data.get("new_state") is not None
            else None
        ),
    )
    try:
        mock_charger.connected = True
        mock_charger.properties_initialized = True
        mock_charger.all_properties = dict(saved_props)
        mock_charger.access_state = None
        on_connection_change(True)
        await hass.async_block_till_done()
    finally:
        unsub()

    assert hass.states.get("sensor.test_wattpilot_access_state").state == "unknown"
    assert transitions == ["unknown"]


async def test_late_property_push_while_disconnected_keeps_unavailable(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    connect_charger: AsyncMock,
    mock_charger: MagicMock,
) -> None:
    """A late property push after disconnect neither mutates coordinator data nor writes extra states."""
    await _setup(hass, config_entry)
    on_connection_change = mock_charger.on_connection_change.call_args.args[0]
    on_property_change = mock_charger.on_property_change.call_args.args[0]

    mock_charger.connected = False
    mock_charger.properties_initialized = False
    mock_charger.all_properties = {}
    on_connection_change(False)

    coordinator = config_entry.runtime_data.coordinator
    assert coordinator.data == {}
    assert coordinator.last_update_success is False
    assert (
        hass.states.get("number.test_wattpilot_max_charging_current").state
        == STATE_UNAVAILABLE
    )

    events: list[str] = []
    unsub = hass.bus.async_listen(
        EVENT_STATE_CHANGED,
        lambda event: events.append(event.data["entity_id"]),
    )
    try:
        await on_property_change("amp", 16)
        await hass.async_block_till_done()
    finally:
        unsub()

    assert coordinator.data == {}
    assert coordinator.last_update_success is False
    assert (
        hass.states.get("number.test_wattpilot_max_charging_current").state
        == STATE_UNAVAILABLE
    )
    assert events == []
