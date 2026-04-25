"""Tests for CAttrSensor."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cattr.const import CONF_SHOW_SENSORS, DOMAIN
from custom_components.cattr.sensor import CAttrSensor
from custom_components.cattr.storage import CAttrStore


@pytest.fixture
def store(hass: HomeAssistant) -> CAttrStore:
    return CAttrStore(hass)


def make_sensor(entity_id: str, store: CAttrStore, enabled_default: bool = False) -> CAttrSensor:
    return CAttrSensor(entity_id, store, enabled_default=enabled_default)


async def test_sensor_unique_id(store: CAttrStore) -> None:
    sensor = make_sensor("light.kitchen", store)
    assert sensor.unique_id == "cattr_light.kitchen"


async def test_sensor_name(store: CAttrStore) -> None:
    sensor = make_sensor("light.kitchen", store)
    assert sensor.name == "cattr light.kitchen"


async def test_sensor_icon(store: CAttrStore) -> None:
    sensor = make_sensor("light.kitchen", store)
    assert sensor.icon == "mdi:tag-multiple"


async def test_sensor_native_value_empty(store: CAttrStore) -> None:
    """State should be 0 when no attributes are stored."""
    sensor = make_sensor("light.kitchen", store)
    assert sensor.native_value == 0


async def test_sensor_native_value_counts_attrs(store: CAttrStore) -> None:
    """State should equal the number of stored attributes."""
    with patch.object(store._store, "async_save", AsyncMock()):
        await store.async_set("light.kitchen", "a", "1")
        await store.async_set("light.kitchen", "b", "2")
    sensor = make_sensor("light.kitchen", store)
    assert sensor.native_value == 2


async def test_sensor_extra_state_attributes(store: CAttrStore) -> None:
    """extra_state_attributes should expose kv pairs + tracked_entity_id."""
    with patch.object(store._store, "async_save", AsyncMock()):
        await store.async_set("light.kitchen", "switch_on_at", "2024-01-01T10:00:00")
    sensor = make_sensor("light.kitchen", store)
    attrs = sensor.extra_state_attributes
    assert attrs["switch_on_at"] == "2024-01-01T10:00:00"
    assert attrs["tracked_entity_id"] == "light.kitchen"


async def test_sensor_extra_state_attributes_no_mutation(store: CAttrStore) -> None:
    """Mutating extra_state_attributes should not affect the store."""
    with patch.object(store._store, "async_save", AsyncMock()):
        await store.async_set("light.kitchen", "a", "1")
    sensor = make_sensor("light.kitchen", store)
    attrs = sensor.extra_state_attributes
    attrs["a"] = "mutated"
    assert store.get("light.kitchen", "a") == "1"


async def test_sensor_registers_on_add(hass: HomeAssistant, store: CAttrStore) -> None:
    """async_added_to_hass should register the sensor in the store."""
    sensor = make_sensor("light.kitchen", store)
    sensor.hass = hass
    await sensor.async_added_to_hass()
    assert store.get_sensor("light.kitchen") is sensor


async def test_sensor_unregisters_on_remove(
    hass: HomeAssistant, store: CAttrStore
) -> None:
    """async_will_remove_from_hass should unregister the sensor."""
    sensor = make_sensor("light.kitchen", store)
    sensor.hass = hass
    await sensor.async_added_to_hass()
    await sensor.async_will_remove_from_hass()
    assert store.get_sensor("light.kitchen") is None


async def test_sensor_should_not_poll(store: CAttrStore) -> None:
    sensor = make_sensor("light.kitchen", store)
    assert sensor.should_poll is False


async def test_async_setup_entry_creates_existing_sensors(
    hass: HomeAssistant,
) -> None:
    """async_setup_entry should create sensors for pre-existing entity_ids."""
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)

    store = CAttrStore(hass)
    with patch.object(store._store, "async_load", AsyncMock(return_value={"light.a": {"k": "v"}})):
        await store.async_load()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN]["store"] = store

    added: list[CAttrSensor] = []

    async def fake_setup(hass, entry, async_add_entities):
        from custom_components.cattr.sensor import async_setup_entry as real_setup
        await real_setup(hass, entry, lambda entities, **kw: added.extend(entities))

    await fake_setup(hass, entry, None)

    assert len(added) == 1
    assert added[0].unique_id == "cattr_light.a"


async def test_sensor_disabled_by_default(store: CAttrStore) -> None:
    """Sensor should be disabled in the entity registry by default."""
    sensor = make_sensor("light.kitchen", store)
    assert sensor.entity_registry_enabled_default is False


async def test_sensor_enabled_when_option_set(store: CAttrStore) -> None:
    """Sensor should be enabled when enabled_default=True is passed."""
    sensor = make_sensor("light.kitchen", store, enabled_default=True)
    assert sensor.entity_registry_enabled_default is True


async def test_async_setup_entry_respects_show_sensors_false(hass: HomeAssistant) -> None:
    """Sensors created at startup should be disabled when show_sensors=False."""
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={CONF_SHOW_SENSORS: False})
    entry.add_to_hass(hass)

    store = CAttrStore(hass)
    with patch.object(store._store, "async_load", AsyncMock(return_value={"light.a": {"k": "v"}})):
        await store.async_load()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN]["store"] = store

    added: list[CAttrSensor] = []

    async def fake_setup(hass, entry, async_add_entities):
        from custom_components.cattr.sensor import async_setup_entry as real_setup
        await real_setup(hass, entry, lambda entities, **kw: added.extend(entities))

    await fake_setup(hass, entry, None)

    assert len(added) == 1
    assert added[0].entity_registry_enabled_default is False


async def test_async_setup_entry_respects_show_sensors_true(hass: HomeAssistant) -> None:
    """Sensors created at startup should be enabled when show_sensors=True."""
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={CONF_SHOW_SENSORS: True})
    entry.add_to_hass(hass)

    store = CAttrStore(hass)
    with patch.object(store._store, "async_load", AsyncMock(return_value={"light.a": {"k": "v"}})):
        await store.async_load()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN]["store"] = store

    added: list[CAttrSensor] = []

    async def fake_setup(hass, entry, async_add_entities):
        from custom_components.cattr.sensor import async_setup_entry as real_setup
        await real_setup(hass, entry, lambda entities, **kw: added.extend(entities))

    await fake_setup(hass, entry, None)

    assert len(added) == 1
    assert added[0].entity_registry_enabled_default is True
