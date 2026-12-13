"""Base entities for the Fronius Wattpilot integration."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Final, cast

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from packaging.version import InvalidVersion, Version

from .const import (
    ATTR_ONLY_WRITE_INTERVAL,
    CONF_CONNECTION,
    DOMAIN,
)
from .descriptions import (
    SOURCE_ATTRIBUTE,
    SOURCE_NAMESPACELIST,
    SOURCE_NONE,
    SOURCE_PROPERTY,
    WattpilotDescriptionMixin,
)
from .utils import (
    SCHEDULE_CHARGER_KEYS,
    GetChargerProp,
    async_GetChargerProp,
    format_schedule_attributes,
    has_charger_prop,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable

    # Only referenced as a string in the CoordinatorEntity base class.
    from .coordinator import WattpilotCoordinator  # noqa: F401
    from .types import WattpilotConfigEntry

_LOGGER: Final = logging.getLogger(__name__)
_UNSET: Final = object()


@callback
def async_delegate_entity_id_changed(parent: Any, old_entity_id: str) -> None:
    """
    Run the parent's ``async_entity_id_changed``, when Home Assistant has one.

    Home Assistant 2026.11 changes an entity's ID in place, but re-adds an
    entity of a custom integration whose class overrides an add or remove hook
    unless that class also defines ``async_entity_id_changed``; Home Assistant
    2027.11 drops the re-add. Each such class defines the hook and passes
    ``super()`` from it, so the MRO reaches Home Assistant's own bookkeeping.
    Before 2026.11 the parent has no hook to call.
    """
    if (hook := getattr(parent, "async_entity_id_changed", None)) is not None:
        hook(old_entity_id)


def check_firmware_supported(
    charger: Any,
    firmware_constraint: str | None,
    charger_id: str,
    identifier: str,
) -> bool:
    """Return whether the current charger firmware satisfies the constraint."""
    if firmware_constraint is None:
        return True
    fw = getattr(charger, "firmware", None)
    if fw is None:
        fw = GetChargerProp(charger, "fwv", None)
    if fw is None:
        _LOGGER.error(
            "%s - %s: check_firmware_supported: Cannot identify charger firmware",
            charger_id,
            identifier,
        )
        return False
    try:
        if firmware_constraint[:2] == ">=":
            version_str = firmware_constraint[2:]
            if not version_str:
                msg = "Empty version string"
                raise InvalidVersion(msg)
            result = Version(fw) >= Version(version_str)
        elif firmware_constraint[:2] == "<=":
            version_str = firmware_constraint[2:]
            if not version_str:
                msg = "Empty version string"
                raise InvalidVersion(msg)
            result = Version(fw) <= Version(version_str)
        elif firmware_constraint[:2] == "==":
            version_str = firmware_constraint[2:]
            if not version_str:
                msg = "Empty version string"
                raise InvalidVersion(msg)
            result = Version(fw) == Version(version_str)
        elif firmware_constraint[:1] == ">":
            version_str = firmware_constraint[1:]
            if not version_str:
                msg = "Empty version string"
                raise InvalidVersion(msg)
            result = Version(fw) > Version(version_str)
        elif firmware_constraint[:1] == "<":
            version_str = firmware_constraint[1:]
            if not version_str:
                msg = "Empty version string"
                raise InvalidVersion(msg)
            result = Version(fw) < Version(version_str)
        else:
            _LOGGER.error(
                "%s - %s: check_firmware_supported: Invalid firmware constraint: %s",
                charger_id,
                identifier,
                firmware_constraint,
            )
            return False
    except InvalidVersion:
        _LOGGER.error(
            "%s - %s: check_firmware_supported: Invalid version in constraint: %s",
            charger_id,
            identifier,
            firmware_constraint,
        )
        return False
    _LOGGER.debug(
        "%s - %s: check_firmware_supported (%s%s -> %s)",
        charger_id,
        identifier,
        fw,
        firmware_constraint,
        result,
    )
    return result


def check_variant_supported(
    charger: Any,
    variant_filter: str | None,
    charger_id: str,
    identifier: str,
) -> bool:
    """Return whether the current charger variant matches the filter."""
    if variant_filter is None:
        return True
    variant = getattr(charger, "variant", None)
    if variant is None:
        variant = GetChargerProp(charger, "var", 11)
    result = str(variant).upper() == str(variant_filter).upper()
    _LOGGER.debug(
        "%s - %s: check_variant_supported (%s=%s -> %s)",
        charger_id,
        identifier,
        variant,
        variant_filter,
        result,
    )
    return result


def check_connection_supported(
    entry: WattpilotConfigEntry,
    connection_filter: str | None,
    charger_id: str,
    identifier: str,
) -> bool:
    """Return whether the current connection type matches the filter."""
    if connection_filter is None:
        return True
    runtime_data = getattr(entry, "runtime_data", None)
    if runtime_data is None:
        return True
    config_params = runtime_data.params or {}
    connection = config_params.get(CONF_CONNECTION, STATE_UNKNOWN)
    result = str(connection).upper() == str(connection_filter).upper()
    _LOGGER.debug(
        "%s - %s: check_connection_supported (%s=%s -> %s)",
        charger_id,
        identifier,
        connection,
        connection_filter,
        result,
    )
    return result


def filter_descriptions[T: WattpilotDescriptionMixin](
    descriptions: list[T],
    charger: Any,
    entry: WattpilotConfigEntry,
    charger_id: str,
) -> list[T]:
    """Filter entity descriptions by firmware, variant and connection constraints."""
    result: list[T] = []
    for desc in descriptions:
        identifier = desc.charger_key
        if not check_firmware_supported(charger, desc.firmware, charger_id, identifier):
            _LOGGER.debug(
                "%s - %s: Skipped (firmware constraint: %s)",
                charger_id,
                identifier,
                desc.firmware,
            )
            continue
        if not check_variant_supported(charger, desc.variant, charger_id, identifier):
            _LOGGER.debug(
                "%s - %s: Skipped (variant filter: %s)",
                charger_id,
                identifier,
                desc.variant,
            )
            continue
        if not check_connection_supported(
            entry, desc.connection, charger_id, identifier
        ):
            _LOGGER.debug(
                "%s - %s: Skipped (connection filter: %s)",
                charger_id,
                identifier,
                desc.connection,
            )
            continue
        # Skip entities whose charger property doesn't exist on this device
        if desc.source == SOURCE_PROPERTY and not has_charger_prop(charger, identifier):
            _LOGGER.debug(
                "%s - %s: Skipped (property not available on charger)",
                charger_id,
                identifier,
            )
            continue
        result.append(desc)
    return result


class ChargerPlatformEntity(CoordinatorEntity["WattpilotCoordinator"]):
    """Base class for Fronius Wattpilot integration."""

    _attr_has_entity_name = True
    _state_attr = "state"
    _unknown_state: Any = None
    _write_throttle_seconds: float | None = None
    _last_unavailable_reason: str | None = None
    _last_write: float | None = None
    _last_written_state: Any = _UNSET
    _last_written_extra_attrs: dict[str, Any] | None = None
    _sync_pending: bool = False
    _sync_generation: int = 0
    _removed: bool = False
    _trailing_write_unsub: CALLBACK_TYPE | None = None

    def __init__(
        self,
        hass: HomeAssistant,
        entry: WattpilotConfigEntry,
        description: WattpilotDescriptionMixin,
        charger: Any,
    ) -> None:
        """Initialize the object."""
        coordinator = entry.runtime_data.coordinator
        super().__init__(coordinator)

        # Set _init_failed early so it's available even if exceptions occur
        self._init_failed = True

        try:
            self._charger_id = str(getattr(charger, "serial", entry.entry_id))
            self._identifier = description.charger_key
            _LOGGER.debug("%s - %s: __init__", self._charger_id, self._identifier)

            self._charger = charger
            self._source = description.source
            self._namespace_id = description.namespace_id
            self._default_state = description.default_state
            self._set_type = description.set_type
            self._write_throttle_seconds = description.write_throttle_seconds
            self.entity_description = description  # type: ignore[assignment]

            self._entry = entry
            self.hass = hass

            # Validate the charger actually has the property/attribute
            if self._source == SOURCE_ATTRIBUTE and not hasattr(
                self._charger, self._identifier
            ):
                _LOGGER.error(
                    "%s - %s: __init__: Charger does not have attribute: %s (maybe a property?)",
                    self._charger_id,
                    self._identifier,
                    self._identifier,
                )
                return
            if self._source == SOURCE_PROPERTY:
                # Use sentinel to detect missing properties (None might be a valid value)
                sentinel = object()
                prop_value = GetChargerProp(self._charger, self._identifier, sentinel)
                if prop_value is sentinel and not has_charger_prop(
                    self._charger, self._identifier
                ):
                    _LOGGER.debug(
                        "%s - %s: __init__: Charger does not have property: %s (maybe an attribute?)",
                        self._charger_id,
                        self._identifier,
                        self._identifier,
                    )
                    return
            if self._source == SOURCE_NAMESPACELIST:
                ns_val = GetChargerProp(
                    self._charger, self._identifier, self._default_state
                )
                try:
                    ns_idx = int(self._namespace_id)
                except (TypeError, ValueError):
                    _LOGGER.error(
                        "%s - %s: __init__: Invalid namespacelist index: %s[%s]",
                        self._charger_id,
                        self._identifier,
                        self._identifier,
                        self._namespace_id,
                    )
                    return
                if (
                    not isinstance(ns_val, (list, tuple))
                    or ns_idx < 0
                    or ns_idx >= len(ns_val)
                    or ns_val[ns_idx] is None
                ):
                    _LOGGER.debug(
                        "%s - %s: __init__: namespacelist slot %s[%s] is empty or absent, skipping entity",
                        self._charger_id,
                        self._identifier,
                        self._identifier,
                        self._namespace_id,
                    )
                    return

            self._init_failed = False

            self._attributes: dict[str, Any] = {}
            self._attributes["description"] = description.description_text
            # Stateless entities (e.g. buttons) manage their own state via the
            # platform base class - writing to it would shadow that state.
            if self._source != SOURCE_NONE:
                setattr(
                    self,
                    self._state_attr,
                    description.default_state,
                )

            self._init_platform_specific()

            uid = description.uid or description.charger_key
            self._attr_unique_id = f"{self._charger_id}-{uid}"
            if self._init_failed:
                return
        except Exception as e:
            _LOGGER.error(
                "%s - %s: __init__ failed: %s (%s.%s)",
                getattr(self, "_charger_id", "unknown"),
                getattr(self, "_identifier", "unknown"),
                str(e),
                e.__class__.__module__,
                type(e).__name__,
            )
            return

    async def _async_write(self, action: Awaitable[Any]) -> None:
        """Await a charger write and surface failures to the user."""
        try:
            await action
        except Exception as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={
                    "entity": self.entity_id or self._identifier,
                    "error": str(err) or type(err).__name__,
                },
            ) from err

    def _init_platform_specific(self) -> None:
        """Platform specific init actions."""

    @callback
    def _cancel_trailing_write(self) -> None:
        """Cancel any scheduled trailing-edge throttle flush."""
        if self._trailing_write_unsub is not None:
            self._trailing_write_unsub()
            self._trailing_write_unsub = None

    @callback
    def _schedule_trailing_write(self, remaining_seconds: float) -> None:
        """Schedule a single trailing-edge sync when the throttle window expires."""
        if self._removed or self._trailing_write_unsub is not None:
            return
        delay = max(0.0, remaining_seconds)
        self._trailing_write_unsub = async_call_later(
            self.hass,
            delay,
            self._handle_trailing_write_timer,
        )

    @callback
    def _handle_trailing_write_timer(self, _now: Any) -> None:
        """Flush the latest value once the write throttle window has elapsed."""
        self._trailing_write_unsub = None
        if self._removed or not self.available:
            return
        self._schedule_sync_from_coordinator()

    @callback
    def _handle_message_update(self) -> None:
        """Handle a lightweight raw-message liveness notification from the coordinator."""
        if self._removed or not self.available:
            return
        state = self.hass.states.get(self.entity_id) if self.entity_id else None
        shown_available = state is not None and state.state != STATE_UNAVAILABLE
        remaining = self._write_throttle_remaining(time.monotonic())
        if shown_available and remaining is not None:
            self._schedule_trailing_write(remaining)
            return
        self._cancel_trailing_write()
        self._schedule_sync_from_coordinator()

    @callback
    def _schedule_sync_from_coordinator(self) -> None:
        """Schedule one coalesced async sync from the latest coordinator snapshot."""
        if self._removed or self._sync_pending:
            return
        self._sync_generation += 1
        gen = self._sync_generation
        self._sync_pending = True
        coro = self._async_sync_from_coordinator(gen)
        try:
            self.hass.async_create_task(coro)
        except Exception:
            coro.close()
            if gen == self._sync_generation:
                self._sync_pending = False
            raise

    async def _async_get_fresh_property(self) -> Any:
        """Return the latest raw property value from coordinator data or the charger."""
        data = self.coordinator.data
        if isinstance(data, Mapping) and self._identifier in data:
            value = data[self._identifier]
            if value is None and self._default_state is not None:
                return self._default_state
            return value
        return await async_GetChargerProp(
            self._charger, self._identifier, self._default_state
        )

    async def _async_sync_from_coordinator(self, generation: int | None = None) -> None:
        """Synchronize entity state from the latest session snapshot before writing."""
        gen = self._sync_generation if generation is None else generation
        try:
            if (
                self._removed
                or gen != self._sync_generation
                or not self.enabled
                or not self.available
            ):
                return
            if self._source == SOURCE_NONE:
                return
            if self._source == SOURCE_ATTRIBUTE:
                state = getattr(self._charger, self._identifier, self._default_state)
            elif self._source == SOURCE_NAMESPACELIST:
                raw_list = await self._async_get_fresh_property()
                if self._removed or gen != self._sync_generation or not self.available:
                    return
                ns_idx = int(self._namespace_id)
                if not isinstance(raw_list, (list, tuple)) or not (
                    0 <= ns_idx < len(raw_list)
                ):
                    _LOGGER.error(
                        "%s - %s: _async_sync_from_coordinator namespacelist index out of range: %s",
                        self._charger_id,
                        self._identifier,
                        self._namespace_id,
                    )
                    return
                state = await self._async_update_validate_property(raw_list[ns_idx])
            elif self._source == SOURCE_PROPERTY:
                raw_value = await self._async_get_fresh_property()
                if self._removed or gen != self._sync_generation or not self.available:
                    return
                state = await self._async_update_validate_property(raw_value)
            else:
                return

            if self._removed or gen != self._sync_generation or not self.available:
                return

            state = await self._async_update_validate_platform_state(state)
            if self._removed or gen != self._sync_generation or not self.available:
                return
            if state is not None:
                self._write_state(state)
            else:
                self._write_state(self._unknown_state)
        except Exception as e:
            _LOGGER.error(
                "%s - %s: _async_sync_from_coordinator failed: %s (%s.%s)",
                self._charger_id,
                self._identifier,
                str(e),
                e.__class__.__module__,
                type(e).__name__,
            )
        finally:
            if gen == self._sync_generation:
                self._sync_pending = False

    @callback
    def _handle_coordinator_update(self) -> None:
        """
        Handle updated data from the coordinator.

        Every pushed property notifies every entity. Property-backed entities get
        their own values through async_local_push, so here they only write state
        when their availability differs from what Home Assistant shows (#187).

        On disconnect, every entity immediately writes unavailable and resets its
        write-throttle cache. On recovery from unavailable, stateful entities
        synchronize from the fresh session snapshot before writing state so
        pre-disconnect values never flash (#277).
        """
        if self._removed:
            return
        available = self.available
        state = self.hass.states.get(self.entity_id) if self.entity_id else None
        shown_available = state is not None and state.state != STATE_UNAVAILABLE

        if not available:
            self._cancel_trailing_write()
            self._sync_generation += 1
            self._sync_pending = False
            self._last_written_state = _UNSET
            self._last_written_extra_attrs = None
            self._last_write = None
            if state is not None and not shown_available:
                return
            super()._handle_coordinator_update()
            return

        if self._source == SOURCE_ATTRIBUTE:
            remaining = self._write_throttle_remaining(time.monotonic())
            if shown_available and remaining is not None:
                self._schedule_trailing_write(remaining)
                return
            self._cancel_trailing_write()
            self._schedule_sync_from_coordinator()
            return

        if state is not None and shown_available:
            return

        if (
            self._source in (SOURCE_PROPERTY, SOURCE_NAMESPACELIST)
            and state is not None
        ):
            self._schedule_sync_from_coordinator()
            return

        super()._handle_coordinator_update()

    async def async_added_to_hass(self) -> None:
        """
        Load initial state from coordinator data when entity is added to HA.

        Without this, entities for rarely-changing properties (e.g. err, cus)
        stay "Unknown" until the charger pushes a property change event.
        """
        await super().async_added_to_hass()
        self._removed = False

        @callback
        def _mark_removed() -> None:
            self._removed = True
            self._sync_generation += 1
            self._sync_pending = False
            self._cancel_trailing_write()

        self.async_on_remove(_mark_removed)

        if self._init_failed or self._source == SOURCE_NONE:
            return

        if self._source == SOURCE_ATTRIBUTE:
            if self._write_throttle_seconds is not None and callable(
                getattr(self.coordinator, "async_add_message_listener", None)
            ):
                self.async_on_remove(
                    self.coordinator.async_add_message_listener(
                        self._handle_message_update
                    )
                )
            value = getattr(self._charger, self._identifier, None)
            if value is not None:
                _LOGGER.debug(
                    "%s - %s: async_added_to_hass: loading initial state from attribute",
                    self._charger_id,
                    self._identifier,
                )
                await self.async_local_push(value)
            return

        if self.coordinator.data is None:
            return
        if self._identifier in self.coordinator.data:
            value = self.coordinator.data.get(self._identifier)
            if value is not None or (
                hasattr(self, "_state_enum") and self._default_state is not None
            ):
                _LOGGER.debug(
                    "%s - %s: async_added_to_hass: loading initial state",
                    self._charger_id,
                    self._identifier,
                )
                await self.async_local_push(value)

    @property
    def description(self) -> str | None:
        """Return the description of the entity."""
        return self._attributes.get("description", None)

    def _current_extra_charger_attributes(self) -> dict[str, Any]:
        """Return current values of extra charger attributes declared on the description."""
        desc = cast("WattpilotDescriptionMixin", self.entity_description)
        if not desc.extra_charger_attributes:
            return {}
        return {
            attr_name: getattr(self._charger, attr_name, None)
            for attr_name in desc.extra_charger_attributes
        }

    def _write_throttle_remaining(self, now: float) -> float | None:
        """Return remaining seconds inside a steady-state write throttle window, or None."""
        write_throttle = self._write_throttle_seconds
        if write_throttle is None:
            return None
        if self._last_write is None or self._last_written_state in (_UNSET, None):
            return None
        if self._current_extra_charger_attributes() != self._last_written_extra_attrs:
            return None
        elapsed = now - self._last_write
        if elapsed < write_throttle:
            return write_throttle - elapsed
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the state attributes of the entity."""
        extra_attrs = self._current_extra_charger_attributes()
        if not extra_attrs:
            return self._attributes
        return {**self._attributes, **extra_attrs}

    @property
    def available(self) -> bool:
        """Return if device is available."""
        reason = self._unavailable_reason()
        if reason != self._last_unavailable_reason:
            # Log transitions only: availability is evaluated on every state write.
            self._last_unavailable_reason = reason
            if reason is None:
                _LOGGER.debug(
                    "%s - %s: available again",
                    getattr(self, "_charger_id", "unknown"),
                    getattr(self, "_identifier", "unknown"),
                )
            else:
                _LOGGER.debug(
                    "%s - %s: unavailable because %s",
                    getattr(self, "_charger_id", "unknown"),
                    getattr(self, "_identifier", "unknown"),
                    reason,
                )
        return reason is None

    def _unavailable_reason(self) -> str | None:
        """Return why the entity is unavailable, or None when it is available."""
        if not super().available:
            return "coordinator unavailable"
        if getattr(self, "_init_failed", True):
            return "entity init not complete"
        if not getattr(self._charger, "connected", True):
            return "charger disconnected"
        if not getattr(self._charger, "properties_initialized", True):
            return "not all properties initialized"
        if self._source == SOURCE_ATTRIBUTE and not hasattr(
            self._charger, self._identifier
        ):
            return "unknown attribute"
        if self._source == SOURCE_PROPERTY:
            if not has_charger_prop(self._charger, self._identifier):
                return "unknown property"
            if (
                GetChargerProp(self._charger, self._identifier, self._default_state)
                is None
                and getattr(self, "_state_enum", None) is None
            ):
                return "unknown property"
        if self._source == SOURCE_NAMESPACELIST:
            ns_val = GetChargerProp(
                self._charger, self._identifier, self._default_state
            )
            # Treat non-list/tuple as unavailable
            if not isinstance(ns_val, (list, tuple)):
                return f"namespacelist is not a list/tuple ({type(ns_val).__name__})"
            try:
                ns_idx = int(self._namespace_id)
            except (TypeError, ValueError):
                ns_idx = -1
            if ns_idx < 0 or ns_idx >= len(ns_val) or ns_val[ns_idx] is None:
                return f"unknown namespacelist item {self._namespace_id}"
        return None

    @property
    def should_poll(self) -> bool:
        """Return True if polling is needed."""
        if self._source == SOURCE_NONE:
            return False
        if self._write_throttle_seconds is not None:
            return False
        if self._source == SOURCE_ATTRIBUTE:
            return True
        if self._source == SOURCE_NAMESPACELIST:
            return True
        return getattr(self, self._state_attr, STATE_UNKNOWN) == (
            self._default_state if self._default_state is not None else STATE_UNKNOWN
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return a device description for device registry."""
        serial = getattr(self._charger, "serial", None)
        model = getattr(self._charger, "model", None)
        variant = getattr(self._charger, "variant", None)
        # Use entry_id as fallback if serial is missing to avoid collisions
        device_id = serial or self._entry.entry_id
        return DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            manufacturer=getattr(self._charger, "manufacturer", None),
            model=model,
            name=getattr(
                self._charger,
                "name",
                getattr(self._charger, "hostname", None),
            ),
            sw_version=getattr(self._charger, "firmware", None),
            hw_version=f"{variant} KW" if variant else None,
        )

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Keep the entity on an entity ID change; nothing here is keyed on it."""
        async_delegate_entity_id_changed(super(), old_entity_id)

    async def async_update(self) -> None:
        """Async: Get latest data and states for the entity."""
        try:
            if not self.enabled:
                return
            if not self.available:
                return
            if self.should_poll:
                _LOGGER.debug(
                    "%s - %s: async_update via poll",
                    self._charger_id,
                    self._identifier,
                )
                await self.async_local_poll()
            else:
                _LOGGER.debug(
                    "%s - %s: async_update via push - waiting",
                    self._charger_id,
                    self._identifier,
                )
        except Exception as e:
            _LOGGER.error(
                "%s - %s: async_update failed: %s (%s.%s)",
                self._charger_id,
                self._identifier,
                str(e),
                e.__class__.__module__,
                type(e).__name__,
            )

    async def _async_update_validate_property(self, state: Any = None) -> Any | None:
        """Async: Validate the given state, set attributes if necessary and return new state."""
        desc = cast("WattpilotDescriptionMixin", self.entity_description)
        try:
            if str(state).startswith("namespace") or isinstance(state, dict):
                _LOGGER.debug(
                    "%s - %s: _async_update_validate_property: process namespace value",
                    self._charger_id,
                    self._identifier,
                )
                namespace = state
                if desc.value_id is None:
                    _LOGGER.error(
                        "%s - %s: _async_update_validate_property failed: "
                        "please specify 'value_id' for state value",
                        self._charger_id,
                        self._identifier,
                    )
                    return None
                if (
                    self._identifier in SCHEDULE_CHARGER_KEYS
                    and desc.value_id == "control"
                ):
                    self._attributes.update(format_schedule_attributes(namespace))
                if isinstance(namespace, dict):
                    state = namespace.get(str(desc.value_id), STATE_UNKNOWN)
                    for attr_id in desc.attribute_ids or []:
                        self._attributes[attr_id] = namespace.get(
                            attr_id, STATE_UNKNOWN
                        )
                else:
                    state = getattr(namespace, str(desc.value_id), STATE_UNKNOWN)
                    for attr_id in desc.attribute_ids or []:
                        self._attributes[attr_id] = getattr(
                            namespace, attr_id, STATE_UNKNOWN
                        )
            elif isinstance(state, list):
                state_list = state
                if desc.value_id is None:
                    non_none = [v for v in state_list if v is not None]
                    state = non_none[0] if non_none else None
                    for i, attr_state in enumerate(state_list[1:], start=1):
                        self._attributes[f"state{i}"] = attr_state
                else:
                    state = state_list[int(desc.value_id)]
                    for attr_entry in desc.attribute_ids or []:
                        attr_id = attr_entry.split(":")[0]
                        attr_index = attr_entry.split(":")[1]
                        self._attributes[attr_id] = state_list[int(attr_index)]
            return state
        except Exception as e:
            _LOGGER.error(
                "%s - %s: _async_update_validate_property failed: %s (%s.%s)",
                self._charger_id,
                self._identifier,
                str(e),
                e.__class__.__module__,
                type(e).__name__,
            )
            return None

    async def _async_update_validate_platform_state(
        self, state: Any = None
    ) -> Any | None:
        """Async: Validate the given state for platform specific requirements."""
        return state

    def _write_state(self, state: Any) -> None:
        """
        Set the new state and write it, throttling writes where only attributes changed.

        The charger pushes properties such as nrg (Charging Power) about once per
        second, also while idle at 0 W, because the per-phase voltages in the
        attributes keep changing. Each write bumps last_updated, so the recorder
        stored a states row every second for an unchanged value. A write whose value
        equals the last written one is skipped unless the last write is at least
        ATTR_ONLY_WRITE_INTERVAL seconds old; value changes are written immediately.

        The comparison uses the last written value, not the state attribute: sensor
        validation already stores the new value in _attr_native_value before this
        method runs.
        """
        if self._removed:
            self._cancel_trailing_write()
            return
        if not self.available:
            self._cancel_trailing_write()
            self._last_written_state = _UNSET
            self._last_written_extra_attrs = None
            self._last_write = None
            ha_state = self.hass.states.get(self.entity_id) if self.entity_id else None
            if ha_state is None or ha_state.state != STATE_UNAVAILABLE:
                self.async_write_ha_state()
            return
        now = time.monotonic()
        extra_attrs = self._current_extra_charger_attributes()
        extra_attrs_changed = (
            self._last_written_extra_attrs is not None
            and extra_attrs != self._last_written_extra_attrs
        )
        write_throttle = self._write_throttle_seconds
        if self._last_write is not None and not extra_attrs_changed:
            if write_throttle is not None:
                if state == self._last_written_state:
                    return
                if (
                    self._last_written_state is not None
                    and now - self._last_write < write_throttle
                ):
                    self._schedule_trailing_write(
                        write_throttle - (now - self._last_write)
                    )
                    return
            elif (
                state == self._last_written_state
                and now - self._last_write < ATTR_ONLY_WRITE_INTERVAL
            ):
                return
        self._cancel_trailing_write()
        setattr(self, self._state_attr, state)
        self._last_written_state = state
        self._last_written_extra_attrs = extra_attrs
        self._last_write = now
        self.async_write_ha_state()

    async def async_local_poll(self) -> None:
        """Async: Poll the latest data and states from the entity."""
        try:
            _LOGGER.debug(
                "%s - %s: async_local_poll", self._charger_id, self._identifier
            )
            if self._source == SOURCE_NONE:
                return
            if self._source == SOURCE_ATTRIBUTE:
                state = getattr(self._charger, self._identifier, self._default_state)
            elif self._source == SOURCE_NAMESPACELIST:
                state = await async_GetChargerProp(
                    self._charger, self._identifier, self._default_state
                )
                try:
                    ns_idx = int(self._namespace_id)
                except (TypeError, ValueError):
                    _LOGGER.error(
                        "%s - %s: async_local_poll invalid namespacelist index: %s",
                        self._charger_id,
                        self._identifier,
                        self._namespace_id,
                    )
                    return
                if not isinstance(state, (list, tuple)) or ns_idx >= len(state):
                    _LOGGER.error(
                        "%s - %s: async_local_poll namespacelist index out of range: %s",
                        self._charger_id,
                        self._identifier,
                        self._namespace_id,
                    )
                    return

                state = state[ns_idx]
                _LOGGER.debug(
                    "%s - %s: async_local_poll namespace pre validate state of %s: %s",
                    self._charger_id,
                    self._identifier,
                    self._attr_unique_id,
                    state,
                )
                state = await self._async_update_validate_property(state)
                _LOGGER.debug(
                    "%s - %s: async_local_poll namespace post validate state of %s: %s",
                    self._charger_id,
                    self._identifier,
                    self._attr_unique_id,
                    state,
                )
            elif self._source == SOURCE_PROPERTY:
                state = await async_GetChargerProp(
                    self._charger, self._identifier, self._default_state
                )
                state = await self._async_update_validate_property(state)

            state = await self._async_update_validate_platform_state(state)
            if state is not None:
                self._write_state(state)
        except Exception as e:
            _LOGGER.error(
                "%s - %s: async_local_poll failed: %s (%s.%s)",
                self._charger_id,
                self._identifier,
                str(e),
                e.__class__.__module__,
                type(e).__name__,
            )

    async def async_local_push(self, state: Any = None, initwait: bool = False) -> None:
        """Async: Get the latest status from the entity after an update was pushed."""
        try:
            if not self.enabled:
                return
            _LOGGER.debug(
                "%s - %s: async_local_push", self._charger_id, self._identifier
            )
            if self._source == SOURCE_NONE:
                return
            if self._source == SOURCE_ATTRIBUTE:
                pass
            elif self._source == SOURCE_NAMESPACELIST:
                try:
                    ns_idx = int(self._namespace_id)
                except (TypeError, ValueError):
                    _LOGGER.error(
                        "%s - %s: async_local_push invalid namespacelist index: %s",
                        self._charger_id,
                        self._identifier,
                        self._namespace_id,
                    )
                    state = None
                else:
                    if isinstance(state, (list, tuple)) and ns_idx < len(state):
                        state = state[ns_idx]
                    else:
                        state = None
                state = await self._async_update_validate_property(state)
            elif self._source == SOURCE_PROPERTY:
                state = await self._async_update_validate_property(state)

            state = await self._async_update_validate_platform_state(state)
            if state is not None:
                self._write_state(state)
            else:
                await self.async_local_poll()
        except Exception as e:
            if type(e).__name__ == "NoEntitySpecifiedError" and not initwait:
                _LOGGER.debug(
                    "%s - %s: async_local_push: wait and retry once for setup init delay",
                    self._charger_id,
                    self._identifier,
                )
                await asyncio.sleep(5)
                await self.async_local_push(state, True)
            else:
                _LOGGER.error(
                    "%s - %s: async_local_push failed: %s (%s.%s)",
                    self._charger_id,
                    self._identifier,
                    str(e),
                    e.__class__.__module__,
                    type(e).__name__,
                )
