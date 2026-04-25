"""The Custom Attributes (cattr) integration."""

from __future__ import annotations

import logging

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import template as template_helper

from .const import (
    ACTION_CLEAR,
    ACTION_DELETE,
    ACTION_SET,
    CONF_SHOW_SENSORS,
    DEFAULT_SHOW_SENSORS,
    DOMAIN,
    EVENT_CHANGED,
    FIELD_ENTITY_ID,
    FIELD_KEY,
    FIELD_VALUE,
    PLATFORMS,
    SERVICE_CLEAR_ENTITY,
    SERVICE_DELETE,
    SERVICE_GET,
    SERVICE_SET,
)
from .sensor import CAttrSensor
from .storage import CAttrStore

_LOGGER = logging.getLogger(__name__)

_SCHEMA_SET = vol.Schema(
    {
        vol.Required(FIELD_ENTITY_ID): str,
        vol.Required(FIELD_KEY): str,
        vol.Required(FIELD_VALUE): str,
    }
)

_SCHEMA_GET = vol.Schema(
    {
        vol.Required(FIELD_ENTITY_ID): str,
        vol.Optional(FIELD_KEY): str,
    }
)

_SCHEMA_DELETE = vol.Schema(
    {
        vol.Required(FIELD_ENTITY_ID): str,
        vol.Required(FIELD_KEY): str,
    }
)

_SCHEMA_CLEAR = vol.Schema(
    {
        vol.Required(FIELD_ENTITY_ID): str,
    }
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Custom Attributes from a config entry."""
    store = CAttrStore(hass)
    await store.async_load()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN]["store"] = store

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    entry.async_on_unload(_register_template_function(hass, store))

    # ------------------------------------------------------------------
    # Service: cattr.set
    # ------------------------------------------------------------------
    async def handle_set(call: ServiceCall) -> None:
        entity_id: str = call.data[FIELD_ENTITY_ID]
        key: str = call.data[FIELD_KEY]
        value: str = call.data[FIELD_VALUE]

        is_new = entity_id not in store.entity_ids

        await store.async_set(entity_id, key, value)

        if is_new:
            _add_sensor(hass, store, entity_id, entry)
        else:
            sensor = store.get_sensor(entity_id)
            if sensor is not None:
                sensor.async_write_ha_state()

        hass.bus.async_fire(
            EVENT_CHANGED,
            {FIELD_ENTITY_ID: entity_id, FIELD_KEY: key, "action": ACTION_SET},
        )
        _LOGGER.debug("cattr.set %s[%s] = %r", entity_id, key, value)

    # ------------------------------------------------------------------
    # Service: cattr.get  (returns response data)
    # ------------------------------------------------------------------
    async def handle_get(call: ServiceCall) -> dict:
        entity_id: str = call.data[FIELD_ENTITY_ID]
        key: str | None = call.data.get(FIELD_KEY)

        if key is not None:
            return {"value": store.get(entity_id, key)}
        return {"attributes": store.get_all(entity_id)}

    # ------------------------------------------------------------------
    # Service: cattr.delete
    # ------------------------------------------------------------------
    async def handle_delete(call: ServiceCall) -> None:
        entity_id: str = call.data[FIELD_ENTITY_ID]
        key: str = call.data[FIELD_KEY]

        await store.async_delete(entity_id, key)

        if entity_id in store.entity_ids:
            sensor = store.get_sensor(entity_id)
            if sensor is not None:
                sensor.async_write_ha_state()
        else:
            await _remove_sensor(hass, store, entity_id)

        hass.bus.async_fire(
            EVENT_CHANGED,
            {FIELD_ENTITY_ID: entity_id, FIELD_KEY: key, "action": ACTION_DELETE},
        )
        _LOGGER.debug("cattr.delete %s[%s]", entity_id, key)

    # ------------------------------------------------------------------
    # Service: cattr.clear_entity
    # ------------------------------------------------------------------
    async def handle_clear_entity(call: ServiceCall) -> None:
        entity_id: str = call.data[FIELD_ENTITY_ID]

        await store.async_clear_entity(entity_id)
        await _remove_sensor(hass, store, entity_id)

        hass.bus.async_fire(
            EVENT_CHANGED,
            {FIELD_ENTITY_ID: entity_id, FIELD_KEY: None, "action": ACTION_CLEAR},
        )
        _LOGGER.debug("cattr.clear_entity %s", entity_id)

    hass.services.async_register(DOMAIN, SERVICE_SET, handle_set, schema=_SCHEMA_SET)
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET,
        handle_get,
        schema=_SCHEMA_GET,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_DELETE, handle_delete, schema=_SCHEMA_DELETE
    )
    hass.services.async_register(
        DOMAIN, SERVICE_CLEAR_ENTITY, handle_clear_entity, schema=_SCHEMA_CLEAR
    )

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the config entry and clean up services."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].clear()
        for service in (SERVICE_SET, SERVICE_GET, SERVICE_DELETE, SERVICE_CLEAR_ENTITY):
            hass.services.async_remove(DOMAIN, service)
    return unloaded


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Apply show_sensors option change to all existing cattr sensors."""
    show = entry.options.get(CONF_SHOW_SENSORS, DEFAULT_SHOW_SENSORS)
    store: CAttrStore = hass.data[DOMAIN]["store"]
    ent_reg = er.async_get(hass)
    disabled_by = None if show else er.RegistryEntryDisabler.INTEGRATION
    for entity_id in store.entity_ids:
        unique_id = f"cattr_{entity_id}"
        reg_entry_id = ent_reg.async_get_entity_id("sensor", DOMAIN, unique_id)
        if reg_entry_id:
            ent_reg.async_update_entity(reg_entry_id, disabled_by=disabled_by)


def _register_template_function(hass: HomeAssistant, store: CAttrStore):
    """Register cattr_get() as a Jinja2 template global.

    Returns an unregister callable suitable for entry.async_on_unload().

    HA's TemplateEnvironment._env bypasses the hass.data cache and creates a
    fresh TemplateEnvironment whenever a log_fn is set (e.g. the Developer
    Tools template editor always sets report_errors=True).  To cover that path
    we patch TemplateEnvironment.__init__ at the class level so every new
    instance — cached or not — inherits cattr_get.  The cached environments
    in hass.data are also updated for templates already in flight.
    """

    def cattr_get(entity_id: str, key: str | None = None):
        """Read a cattr attribute from a template.

        Usage:
            {{ cattr_get('light.kitchen', 'color') }}
            {{ cattr_get('light.kitchen') }}   {# returns all attrs as dict #}
        """
        if key is not None:
            return store.get(entity_id, key)
        return store.get_all(entity_id)

    # --- class-level patch ------------------------------------------------
    TemplateEnvironment = template_helper.TemplateEnvironment
    _original_init = TemplateEnvironment.__init__

    def _patched_init(self, *args, **kwargs):
        _original_init(self, *args, **kwargs)
        self.globals["cattr_get"] = cattr_get

    TemplateEnvironment.__init__ = _patched_init

    # --- also update any already-cached environments in hass.data ----------
    _env_keys = (
        template_helper._ENVIRONMENT,
        template_helper._ENVIRONMENT_LIMITED,
        template_helper._ENVIRONMENT_STRICT,
    )
    for env_key in _env_keys:
        if (env := hass.data.get(env_key)) is not None:
            env.globals["cattr_get"] = cattr_get

    _LOGGER.debug("cattr_get registered via TemplateEnvironment class patch")

    def _unregister():
        TemplateEnvironment.__init__ = _original_init
        for env_key in _env_keys:
            if (env := hass.data.get(env_key)) is not None:
                env.globals.pop("cattr_get", None)

    return _unregister


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _add_sensor(hass: HomeAssistant, store: CAttrStore, entity_id: str, entry: ConfigEntry) -> None:
    """Dynamically add a new CAttrSensor for a previously unseen entity_id."""
    async_add_entities = hass.data[DOMAIN].get("async_add_entities")
    if async_add_entities is None:
        _LOGGER.warning("async_add_entities not available yet; sensor not created for %s", entity_id)
        return
    enabled_default = entry.options.get(CONF_SHOW_SENSORS, DEFAULT_SHOW_SENSORS)
    async_add_entities([CAttrSensor(entity_id, store, enabled_default=enabled_default)])


async def _remove_sensor(
    hass: HomeAssistant, store: CAttrStore, entity_id: str
) -> None:
    """Remove the virtual sensor for *entity_id* from the entity registry."""
    unique_id = f"cattr_{entity_id}"
    ent_reg = er.async_get(hass)
    entry = ent_reg.async_get_entity_id("sensor", DOMAIN, unique_id)
    if entry:
        ent_reg.async_remove(entry)
    store.unregister_sensor(entity_id)
