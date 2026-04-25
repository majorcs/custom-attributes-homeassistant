"""Tests for CAttrStore."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.cattr.storage import CAttrStore


@pytest.fixture
def store(hass: HomeAssistant) -> CAttrStore:
    return CAttrStore(hass)


async def test_load_empty(store: CAttrStore) -> None:
    """Loading from an empty store should result in no data."""
    with patch.object(store._store, "async_load", AsyncMock(return_value=None)):
        await store.async_load()
    assert store.entity_ids == set()


async def test_load_existing_data(store: CAttrStore) -> None:
    """Loading pre-existing data should populate the in-memory dict."""
    existing = {"light.kitchen": {"switch_on_at": "2024-01-01T10:00:00"}}
    with patch.object(store._store, "async_load", AsyncMock(return_value=existing)):
        await store.async_load()
    assert store.entity_ids == {"light.kitchen"}
    assert store.get("light.kitchen", "switch_on_at") == "2024-01-01T10:00:00"


async def test_set_and_get(store: CAttrStore) -> None:
    """set() should persist and get() should return the value."""
    with patch.object(store._store, "async_save", AsyncMock()):
        await store.async_set("light.kitchen", "color", "warm")
    assert store.get("light.kitchen", "color") == "warm"


async def test_set_updates_existing(store: CAttrStore) -> None:
    """set() on an existing key should overwrite the value."""
    with patch.object(store._store, "async_save", AsyncMock()):
        await store.async_set("light.kitchen", "color", "warm")
        await store.async_set("light.kitchen", "color", "cool")
    assert store.get("light.kitchen", "color") == "cool"


async def test_get_default(store: CAttrStore) -> None:
    """get() should return the default when the key is absent."""
    assert store.get("light.kitchen", "missing", "default_value") == "default_value"
    assert store.get("light.kitchen", "missing") is None


async def test_get_all(store: CAttrStore) -> None:
    """get_all() should return a copy of all pairs for the entity."""
    with patch.object(store._store, "async_save", AsyncMock()):
        await store.async_set("light.kitchen", "a", "1")
        await store.async_set("light.kitchen", "b", "2")
    result = store.get_all("light.kitchen")
    assert result == {"a": "1", "b": "2"}


async def test_get_all_returns_copy(store: CAttrStore) -> None:
    """Mutating the returned dict should not affect the store."""
    with patch.object(store._store, "async_save", AsyncMock()):
        await store.async_set("light.kitchen", "a", "1")
    result = store.get_all("light.kitchen")
    result["a"] = "mutated"
    assert store.get("light.kitchen", "a") == "1"


async def test_get_all_missing_entity(store: CAttrStore) -> None:
    """get_all() on an unknown entity should return an empty dict."""
    assert store.get_all("sensor.unknown") == {}


async def test_delete_key(store: CAttrStore) -> None:
    """delete() should remove a key; remaining keys stay."""
    with patch.object(store._store, "async_save", AsyncMock()):
        await store.async_set("light.kitchen", "a", "1")
        await store.async_set("light.kitchen", "b", "2")
        await store.async_delete("light.kitchen", "a")
    assert store.get("light.kitchen", "a") is None
    assert store.get("light.kitchen", "b") == "2"
    assert "light.kitchen" in store.entity_ids


async def test_delete_last_key_removes_entity(store: CAttrStore) -> None:
    """Deleting the last key should remove the entity_id from entity_ids."""
    with patch.object(store._store, "async_save", AsyncMock()):
        await store.async_set("light.kitchen", "a", "1")
        await store.async_delete("light.kitchen", "a")
    assert "light.kitchen" not in store.entity_ids


async def test_delete_missing_key_is_noop(store: CAttrStore) -> None:
    """Deleting a non-existent key should not raise."""
    with patch.object(store._store, "async_save", AsyncMock()) as mock_save:
        await store.async_delete("light.kitchen", "nonexistent")
    mock_save.assert_not_called()


async def test_delete_missing_entity_is_noop(store: CAttrStore) -> None:
    """Deleting from an unknown entity should not raise."""
    with patch.object(store._store, "async_save", AsyncMock()) as mock_save:
        await store.async_delete("sensor.unknown", "key")
    mock_save.assert_not_called()


async def test_clear_entity(store: CAttrStore) -> None:
    """clear_entity() should remove all keys and the entity_id."""
    with patch.object(store._store, "async_save", AsyncMock()):
        await store.async_set("light.kitchen", "a", "1")
        await store.async_set("light.kitchen", "b", "2")
        await store.async_clear_entity("light.kitchen")
    assert "light.kitchen" not in store.entity_ids
    assert store.get_all("light.kitchen") == {}


async def test_clear_entity_missing_is_noop(store: CAttrStore) -> None:
    """clear_entity() on an unknown entity should not raise."""
    with patch.object(store._store, "async_save", AsyncMock()):
        await store.async_clear_entity("sensor.unknown")


async def test_entity_ids_property(store: CAttrStore) -> None:
    """entity_ids should reflect all entities that have at least one key."""
    with patch.object(store._store, "async_save", AsyncMock()):
        await store.async_set("light.a", "k", "v")
        await store.async_set("light.b", "k", "v")
    assert store.entity_ids == {"light.a", "light.b"}


async def test_sensor_registration(store: CAttrStore) -> None:
    """register/get/unregister sensor back-references."""
    fake_sensor = MagicMock()
    store.register_sensor("light.kitchen", fake_sensor)
    assert store.get_sensor("light.kitchen") is fake_sensor
    store.unregister_sensor("light.kitchen")
    assert store.get_sensor("light.kitchen") is None


async def test_get_sensor_unknown(store: CAttrStore) -> None:
    """get_sensor for unknown entity should return None."""
    assert store.get_sensor("light.unknown") is None


async def test_persistence_round_trip(hass: HomeAssistant) -> None:
    """Data saved by one store instance should be loadable by a second."""
    store1 = CAttrStore(hass)
    saved: dict = {}

    async def fake_save(data):
        saved.clear()
        saved.update(data)

    async def fake_load():
        return dict(saved) if saved else None

    with patch.object(store1._store, "async_save", side_effect=fake_save), \
         patch.object(store1._store, "async_load", side_effect=fake_load):
        await store1.async_load()
        await store1.async_set("switch.fan", "speed", "high")

    store2 = CAttrStore(hass)
    with patch.object(store2._store, "async_load", AsyncMock(return_value=saved)):
        await store2.async_load()

    assert store2.get("switch.fan", "speed") == "high"
