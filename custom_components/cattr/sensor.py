"""Sensor platform for Custom Attributes."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_SHOW_SENSORS, DEFAULT_SHOW_SENSORS, DOMAIN
from .storage import CAttrStore

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up cattr sensor platform.

    Creates one sensor for each entity_id that already has stored attributes,
    and stores the *async_add_entities* callback so __init__.py can dynamically
    add new sensors when new entity_ids are first seen.
    """
    store: CAttrStore = hass.data[DOMAIN]["store"]
    hass.data[DOMAIN]["async_add_entities"] = async_add_entities

    enabled_default: bool = entry.options.get(CONF_SHOW_SENSORS, DEFAULT_SHOW_SENSORS)
    existing = [
        CAttrSensor(entity_id, store, enabled_default=enabled_default)
        for entity_id in store.entity_ids
    ]
    if existing:
        async_add_entities(existing)


class CAttrSensor(SensorEntity):
    """Virtual sensor that exposes all custom attributes for one tracked entity."""

    _attr_has_entity_name = False
    _attr_icon = "mdi:tag-multiple"
    _attr_should_poll = False

    def __init__(self, tracked_entity_id: str, store: CAttrStore, enabled_default: bool = False) -> None:
        self._tracked_entity_id = tracked_entity_id
        self._store = store
        # unique_id uses the raw entity_id (dots are fine in unique_ids)
        self._attr_unique_id = f"cattr_{tracked_entity_id}"
        # Name slugifies to sensor.cattr_<entity> (dots → underscores via HA slugify)
        self._attr_name = f"cattr {tracked_entity_id}"
        self._attr_entity_registry_enabled_default = enabled_default

    # ------------------------------------------------------------------
    # Entity lifecycle
    # ------------------------------------------------------------------

    async def async_added_to_hass(self) -> None:
        """Register this sensor so mutations can push state updates."""
        self._store.register_sensor(self._tracked_entity_id, self)

    async def async_will_remove_from_hass(self) -> None:
        """Unregister on removal."""
        self._store.unregister_sensor(self._tracked_entity_id)

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    @property
    def native_value(self) -> int:
        """Return the number of custom attributes stored."""
        return len(self._store.get_all(self._tracked_entity_id))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return all key/value pairs plus the tracked entity_id."""
        attrs = self._store.get_all(self._tracked_entity_id)
        attrs["tracked_entity_id"] = self._tracked_entity_id
        return attrs
