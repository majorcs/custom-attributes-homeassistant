"""Tests for the cattr config flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cattr.const import CONF_SHOW_SENSORS, DEFAULT_SHOW_SENSORS, DOMAIN


async def test_user_flow_creates_entry(hass: HomeAssistant) -> None:
    """Confirming the form should create a config entry."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={}
    )
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Custom Attributes"
    assert result2["data"] == {}


async def test_duplicate_entry_aborts(hass: HomeAssistant) -> None:
    """A second setup attempt should be aborted."""
    existing = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, data={})
    existing.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] in ("already_configured", "single_instance_allowed")


async def test_options_flow_default_show_sensors_is_false(hass: HomeAssistant) -> None:
    """Options flow should present show_sensors defaulting to False."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, data={})
    entry.add_to_hass(hass)
    with patch("homeassistant.helpers.storage.Store.async_load", AsyncMock(return_value=None)), \
         patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    schema_keys = {str(k): k for k in result["data_schema"].schema}
    assert CONF_SHOW_SENSORS in schema_keys
    assert schema_keys[CONF_SHOW_SENSORS].default() is DEFAULT_SHOW_SENSORS


async def test_options_flow_saves_show_sensors_true(hass: HomeAssistant) -> None:
    """Submitting options with show_sensors=True should persist the value."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, data={})
    entry.add_to_hass(hass)
    with patch("homeassistant.helpers.storage.Store.async_load", AsyncMock(return_value=None)), \
         patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result2 = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_SHOW_SENSORS: True}
    )
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_SHOW_SENSORS] is True


async def test_options_flow_saves_show_sensors_false(hass: HomeAssistant) -> None:
    """Submitting options with show_sensors=False should persist the value."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=DOMAIN, data={}, options={CONF_SHOW_SENSORS: True}
    )
    entry.add_to_hass(hass)
    with patch("homeassistant.helpers.storage.Store.async_load", AsyncMock(return_value=None)), \
         patch("homeassistant.helpers.storage.Store.async_save", AsyncMock()):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result2 = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={CONF_SHOW_SENSORS: False}
    )
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_SHOW_SENSORS] is False
