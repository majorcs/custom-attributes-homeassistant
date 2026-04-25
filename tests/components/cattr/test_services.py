"""Tests for cattr service handlers and integration setup."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cattr.const import DOMAIN, EVENT_CHANGED, CONF_SHOW_SENSORS


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, data={})
    entry.add_to_hass(hass)
    return entry


def _make_entry_with_show_sensors(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=DOMAIN, data={}, options={CONF_SHOW_SENSORS: True}
    )
    entry.add_to_hass(hass)
    return entry


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    """Create a config entry and fully set up the integration."""
    entry = _make_entry(hass)
    with patch(
        "homeassistant.helpers.storage.Store.async_load",
        AsyncMock(return_value=None),
    ), patch(
        "homeassistant.helpers.storage.Store.async_save",
        AsyncMock(),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def _setup_with_show_sensors(hass: HomeAssistant) -> MockConfigEntry:
    """Create a config entry with show_sensors=True and fully set up the integration."""
    entry = _make_entry_with_show_sensors(hass)
    with patch(
        "homeassistant.helpers.storage.Store.async_load",
        AsyncMock(return_value=None),
    ), patch(
        "homeassistant.helpers.storage.Store.async_save",
        AsyncMock(),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


# ---------------------------------------------------------------------------
# Setup / unload
# ---------------------------------------------------------------------------

async def test_setup_entry_registers_services(hass: HomeAssistant) -> None:
    await _setup(hass)
    for service in ("set", "get", "delete", "clear_entity"):
        assert hass.services.has_service(DOMAIN, service)


async def test_unload_entry_removes_services(hass: HomeAssistant) -> None:
    entry = await _setup(hass)
    with patch(
        "homeassistant.helpers.storage.Store.async_save",
        AsyncMock(),
    ):
        await hass.config_entries.async_unload(entry.entry_id)
    for service in ("set", "get", "delete", "clear_entity"):
        assert not hass.services.has_service(DOMAIN, service)


# ---------------------------------------------------------------------------
# cattr.set
# ---------------------------------------------------------------------------

async def test_set_creates_sensor_for_new_entity(hass: HomeAssistant) -> None:
    """First set() for an entity_id should create a virtual sensor."""
    await _setup_with_show_sensors(hass)
    with patch(
        "homeassistant.helpers.storage.Store.async_save",
        AsyncMock(),
    ):
        await hass.services.async_call(
            DOMAIN,
            "set",
            {"entity_id": "light.kitchen", "key": "color", "value": "warm"},
            blocking=True,
        )
    await hass.async_block_till_done()
    state = hass.states.get("sensor.cattr_light_kitchen")
    assert state is not None
    assert state.attributes["color"] == "warm"
    assert state.attributes["tracked_entity_id"] == "light.kitchen"


async def test_set_updates_existing_sensor(hass: HomeAssistant) -> None:
    """Subsequent set() calls update the sensor state."""
    await _setup_with_show_sensors(hass)
    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "color", "value": "warm"},
            blocking=True,
        )
        await hass.async_block_till_done()
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "color", "value": "cool"},
            blocking=True,
        )
        await hass.async_block_till_done()
    state = hass.states.get("sensor.cattr_light_kitchen")
    assert state.attributes["color"] == "cool"


async def test_set_fires_event(hass: HomeAssistant) -> None:
    """set() should fire EVENT_CHANGED with action=set."""
    await _setup(hass)
    events = []
    hass.bus.async_listen(EVENT_CHANGED, lambda e: events.append(e))

    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "k", "value": "v"},
            blocking=True,
        )
    await hass.async_block_till_done()

    assert len(events) == 1
    assert events[0].data["action"] == "set"
    assert events[0].data["entity_id"] == "light.kitchen"
    assert events[0].data["key"] == "k"


# ---------------------------------------------------------------------------
# cattr.get
# ---------------------------------------------------------------------------

async def test_get_single_key(hass: HomeAssistant) -> None:
    """get() with a key should return {"value": ...}."""
    await _setup(hass)
    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "ts", "value": "2024-01-01"},
            blocking=True,
        )
        await hass.async_block_till_done()
        result = await hass.services.async_call(
            DOMAIN, "get",
            {"entity_id": "light.kitchen", "key": "ts"},
            blocking=True,
            return_response=True,
        )
    assert result == {"value": "2024-01-01"}


async def test_get_missing_key_returns_none(hass: HomeAssistant) -> None:
    """get() for an absent key should return {"value": None}."""
    await _setup(hass)
    result = await hass.services.async_call(
        DOMAIN, "get",
        {"entity_id": "light.kitchen", "key": "missing"},
        blocking=True,
        return_response=True,
    )
    assert result == {"value": None}


async def test_get_all_attributes(hass: HomeAssistant) -> None:
    """get() without key should return {"attributes": {...}}."""
    await _setup(hass)
    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "a", "value": "1"},
            blocking=True,
        )
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "b", "value": "2"},
            blocking=True,
        )
        await hass.async_block_till_done()
        result = await hass.services.async_call(
            DOMAIN, "get",
            {"entity_id": "light.kitchen"},
            blocking=True,
            return_response=True,
        )
    assert result == {"attributes": {"a": "1", "b": "2"}}


# ---------------------------------------------------------------------------
# cattr.delete
# ---------------------------------------------------------------------------

async def test_delete_key_updates_sensor(hass: HomeAssistant) -> None:
    """delete() should remove the key and update the sensor."""
    await _setup_with_show_sensors(hass)
    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "a", "value": "1"},
            blocking=True,
        )
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "b", "value": "2"},
            blocking=True,
        )
        await hass.async_block_till_done()
        await hass.services.async_call(
            DOMAIN, "delete",
            {"entity_id": "light.kitchen", "key": "a"},
            blocking=True,
        )
        await hass.async_block_till_done()
    state = hass.states.get("sensor.cattr_light_kitchen")
    assert "a" not in state.attributes
    assert state.attributes["b"] == "2"


async def test_delete_last_key_removes_sensor(hass: HomeAssistant) -> None:
    """Deleting the last key should remove the virtual sensor."""
    await _setup_with_show_sensors(hass)
    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "only", "value": "x"},
            blocking=True,
        )
        await hass.async_block_till_done()
        await hass.services.async_call(
            DOMAIN, "delete",
            {"entity_id": "light.kitchen", "key": "only"},
            blocking=True,
        )
        await hass.async_block_till_done()
    state = hass.states.get("sensor.cattr_light_kitchen")
    assert state is None


async def test_delete_fires_event(hass: HomeAssistant) -> None:
    """delete() should fire EVENT_CHANGED with action=delete."""
    await _setup(hass)
    events = []
    hass.bus.async_listen(EVENT_CHANGED, lambda e: events.append(e))

    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "k", "value": "v"},
            blocking=True,
        )
        await hass.async_block_till_done()
        events.clear()
        await hass.services.async_call(
            DOMAIN, "delete",
            {"entity_id": "light.kitchen", "key": "k"},
            blocking=True,
        )
    await hass.async_block_till_done()
    assert any(e.data["action"] == "delete" for e in events)


# ---------------------------------------------------------------------------
# cattr.clear_entity
# ---------------------------------------------------------------------------

async def test_clear_entity_removes_sensor(hass: HomeAssistant) -> None:
    """clear_entity() should remove the virtual sensor."""
    await _setup_with_show_sensors(hass)
    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "a", "value": "1"},
            blocking=True,
        )
        await hass.async_block_till_done()
        await hass.services.async_call(
            DOMAIN, "clear_entity",
            {"entity_id": "light.kitchen"},
            blocking=True,
        )
        await hass.async_block_till_done()
    state = hass.states.get("sensor.cattr_light_kitchen")
    assert state is None


async def test_clear_entity_fires_event(hass: HomeAssistant) -> None:
    """clear_entity() should fire EVENT_CHANGED with action=clear."""
    await _setup(hass)
    events = []
    hass.bus.async_listen(EVENT_CHANGED, lambda e: events.append(e))

    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "a", "value": "1"},
            blocking=True,
        )
        await hass.async_block_till_done()
        events.clear()
        await hass.services.async_call(
            DOMAIN, "clear_entity",
            {"entity_id": "light.kitchen"},
            blocking=True,
        )
    await hass.async_block_till_done()
    assert any(e.data["action"] == "clear" for e in events)


async def test_set_without_async_add_entities_logs_warning(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """If async_add_entities is missing, a warning should be logged."""
    await _setup(hass)
    # Remove the callback to simulate a timing edge-case
    hass.data[DOMAIN].pop("async_add_entities", None)

    import logging
    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()), \
         caplog.at_level(logging.WARNING, logger="custom_components.cattr"):
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.edge_case", "key": "k", "value": "v"},
            blocking=True,
        )
    assert "async_add_entities not available" in caplog.text


async def test_clear_entity_clears_data(hass: HomeAssistant) -> None:
    """After clear_entity, get() should return no attributes."""
    await _setup(hass)
    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "a", "value": "1"},
            blocking=True,
        )
        await hass.async_block_till_done()
        await hass.services.async_call(
            DOMAIN, "clear_entity",
            {"entity_id": "light.kitchen"},
            blocking=True,
        )
        await hass.async_block_till_done()
        result = await hass.services.async_call(
            DOMAIN, "get",
            {"entity_id": "light.kitchen"},
            blocking=True,
            return_response=True,
        )
    assert result == {"attributes": {}}


# ---------------------------------------------------------------------------
# Template function: cattr_get
# ---------------------------------------------------------------------------

async def test_cattr_get_template_function_single_key(hass: HomeAssistant) -> None:
    """cattr_get('entity', 'key') should be callable from templates."""
    await _setup(hass)
    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "color", "value": "warm"},
            blocking=True,
        )
    from homeassistant.helpers.template import Template
    tpl = Template("{{ cattr_get('light.kitchen', 'color') }}", hass)
    assert tpl.async_render() == "warm"


async def test_cattr_get_template_function_all_attrs(hass: HomeAssistant) -> None:
    """cattr_get('entity') without key should return a dict of all attrs."""
    await _setup(hass)
    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "a", "value": "1"},
            blocking=True,
        )
        await hass.services.async_call(
            DOMAIN, "set",
            {"entity_id": "light.kitchen", "key": "b", "value": "2"},
            blocking=True,
        )
    from homeassistant.helpers.template import Template
    tpl = Template("{{ cattr_get('light.kitchen') }}", hass)
    result = tpl.async_render()
    assert "a" in result
    assert "b" in result


async def test_cattr_get_template_function_missing_key(hass: HomeAssistant) -> None:
    """cattr_get for a missing key should return None."""
    await _setup(hass)
    from homeassistant.helpers.template import Template
    tpl = Template("{{ cattr_get('light.kitchen', 'no_such_key') }}", hass)
    assert tpl.async_render() is None


async def test_cattr_get_unregistered_after_unload(hass: HomeAssistant) -> None:
    """cattr_get should be present in new TemplateEnvironments while loaded,
    and absent from new instances after unload (class-level patch removed)."""
    entry = await _setup(hass)
    from homeassistant.helpers import template as th

    # With the class patch active, every new TemplateEnvironment gets cattr_get.
    env_while_loaded = th.TemplateEnvironment(hass)
    assert "cattr_get" in env_while_loaded.globals

    with patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.config_entries.async_unload(entry.entry_id)

    # After unload the class patch is restored; new instances no longer get it.
    env_after_unload = th.TemplateEnvironment(hass)
    assert "cattr_get" not in env_after_unload.globals
