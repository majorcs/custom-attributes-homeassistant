"""Constants for the Custom Attributes (cattr) integration."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "cattr"

STORAGE_KEY = DOMAIN
STORAGE_VERSION = 1

PLATFORMS: list[Platform] = [Platform.SENSOR]

# Service names
SERVICE_SET = "set"
SERVICE_GET = "get"
SERVICE_DELETE = "delete"
SERVICE_CLEAR_ENTITY = "clear_entity"

# Service field names
FIELD_ENTITY_ID = "entity_id"
FIELD_KEY = "key"
FIELD_VALUE = "value"

# Event fired on every mutation
EVENT_CHANGED = f"{DOMAIN}_changed"

# Action values used in the event payload
ACTION_SET = "set"
ACTION_DELETE = "delete"
ACTION_CLEAR = "clear"

# Options
CONF_SHOW_SENSORS = "show_sensors"
DEFAULT_SHOW_SENSORS = False
