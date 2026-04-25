"""Persistent storage layer for Custom Attributes."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import STORAGE_KEY, STORAGE_VERSION

if TYPE_CHECKING:
    from .sensor import CAttrSensor

_LOGGER = logging.getLogger(__name__)


class CAttrStore:
    """In-memory + on-disk store for custom entity attributes.

    Data shape on disk:
        { "entity_id": { "key": "value", ... }, ... }

    All values are stored as strings. Consumers parse as needed.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._store: Store[dict[str, dict[str, str]]] = Store(
            hass, STORAGE_VERSION, STORAGE_KEY
        )
        # entity_id -> { key: value }
        self._data: dict[str, dict[str, str]] = {}
        # entity_id -> live sensor instance for direct state push
        self._sensors: dict[str, CAttrSensor] = {}

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def async_load(self) -> None:
        """Load persisted data from disk into memory."""
        stored = await self._store.async_load()
        if stored:
            self._data = stored
            _LOGGER.debug("CAttrStore loaded %d entity record(s)", len(self._data))

    # ------------------------------------------------------------------
    # Reads (sync — always fast, data already in memory)
    # ------------------------------------------------------------------

    def get(self, entity_id: str, key: str, default: Any = None) -> Any:
        """Return a single stored value, or *default* if absent."""
        return self._data.get(entity_id, {}).get(key, default)

    def get_all(self, entity_id: str) -> dict[str, str]:
        """Return a copy of all key/value pairs for *entity_id*."""
        return dict(self._data.get(entity_id, {}))

    @property
    def entity_ids(self) -> set[str]:
        """Return the set of entity IDs that have stored attributes."""
        return set(self._data.keys())

    # ------------------------------------------------------------------
    # Writes (async — persist after every mutation)
    # ------------------------------------------------------------------

    async def async_set(self, entity_id: str, key: str, value: str) -> None:
        """Upsert *key*/*value* for *entity_id* and persist."""
        self._data.setdefault(entity_id, {})[key] = value
        await self._store.async_save(self._data)

    async def async_delete(self, entity_id: str, key: str) -> None:
        """Remove *key* from *entity_id*.  Removes the entity record if empty."""
        bucket = self._data.get(entity_id)
        if bucket is None:
            return
        bucket.pop(key, None)
        if not bucket:
            self._data.pop(entity_id, None)
        await self._store.async_save(self._data)

    async def async_clear_entity(self, entity_id: str) -> None:
        """Remove all keys for *entity_id* and persist."""
        self._data.pop(entity_id, None)
        await self._store.async_save(self._data)

    # ------------------------------------------------------------------
    # Sensor back-references
    # ------------------------------------------------------------------

    def register_sensor(self, entity_id: str, sensor: CAttrSensor) -> None:
        """Register a live sensor so mutations can push state updates."""
        self._sensors[entity_id] = sensor

    def unregister_sensor(self, entity_id: str) -> None:
        """Remove the sensor back-reference for *entity_id*."""
        self._sensors.pop(entity_id, None)

    def get_sensor(self, entity_id: str) -> CAttrSensor | None:
        """Return the registered sensor for *entity_id*, or None."""
        return self._sensors.get(entity_id)
