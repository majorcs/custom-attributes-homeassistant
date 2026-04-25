# Custom Attributes (cattr)

A Home Assistant custom integration that adds **persistent, dynamic key/value metadata to any entity**. Values survive restarts, are exposed via automatically-created virtual sensor entities, and are managed through HA services.

## Why?

Home Assistant doesn't support storing arbitrary, user-defined metadata on entities. `cattr` fills that gap. You can attach any named field to any entity — timestamps, counters, free-form notes, scene names — and read them back in automations, templates, and dashboards.

**Example:** When a light turns on, store the timestamp. A separate automation can check that timestamp every minute and turn the light off after 30 minutes — even if Home Assistant was restarted in between.

---

## How does it work?

`cattr` **does not modify your existing entities**. Your lights, switches, sensors, and other devices stay exactly as they are.

Instead, for every entity that has at least one stored attribute, `cattr` automatically creates a **companion virtual sensor** named `sensor.cattr_<entity_name>`. This sensor holds all key/value pairs as its HA attributes and persists them to disk using the HA Storage API.

For example, if you store a `switch_on_at` timestamp on `light.kitchen`, cattr creates:

```
sensor.cattr_light_kitchen
  state: 1                         ← number of stored attributes
  attributes:
    switch_on_at: "2024-01-15T10:30:00+00:00"
    tracked_entity_id: light.kitchen
```

The original `light.kitchen` entity is completely untouched.

You can read the stored values in two ways:
- **`cattr_get('light.kitchen', 'switch_on_at')`** — a Jinja2 template function that works everywhere (recommended; no need to know the companion sensor name).
- **`state_attr('sensor.cattr_light_kitchen', 'switch_on_at')`** — the standard HA approach via the companion sensor.

The companion sensors are **hidden by default** to reduce UI clutter, but can be made visible in the integration's configuration options.

---

## Features

- Attach any key/value pairs to any HA entity
- Data persists across restarts (HA Storage API)
- A virtual sensor is automatically created for every tracked entity, exposing all attributes
- 4 services: `cattr.set`, `cattr.get`, `cattr.delete`, `cattr.clear_entity`
- `cattr.get` supports **service response data** — usable in scripts with `response_variable`
- **`cattr_get()` Jinja2 template function** — read attributes directly in any template, condition, or dashboard
- `cattr_changed` event fired on every mutation — usable as automation trigger
- Zero configuration — one click to add the integration

---

## Installation

### Via HACS

1. Open HACS in your Home Assistant.
2. Add this repository as a custom repository.
3. Install **Custom Attributes**.
4. Restart Home Assistant if prompted.

### Manual

1. Copy the `custom_components/cattr` directory into your Home Assistant `custom_components/` folder.
2. Restart Home Assistant.

---

## Setup

1. Go to **Settings → Devices & Services**.
2. Click **Add Integration**.
3. Search for **Custom Attributes**.
4. Confirm the single-step dialog — no credentials or options required.

---

## Virtual Sensors

Every entity that has at least one stored attribute gets a virtual sensor created automatically:

| Property | Value |
|---|---|
| `entity_id` | `sensor.cattr_<entity_name>` |
| State | Number of stored attributes |
| Attributes | All key/value pairs + `tracked_entity_id` |

For example, `light.kitchen` → `sensor.cattr_light_kitchen`.

When all attributes are deleted (via `cattr.delete` or `cattr.clear_entity`), the virtual sensor is automatically removed.

---

## Services

### `cattr.set` — Store an attribute

Stores a key/value pair for an entity. All values are stored as strings.
Creates the virtual sensor if this is the first attribute for that entity.

```yaml
action: cattr.set
data:
  entity_id: light.kitchen
  key: switch_on_at
  value: "{{ now().isoformat() }}"
```

---

### `cattr.get` — Read attribute(s)

Returns the value of a single key, or all attributes for an entity.
Omit `key` to retrieve everything.

```yaml
action: cattr.get
data:
  entity_id: light.kitchen
  key: switch_on_at          # omit to get all attributes
response_variable: result
```

Response shape:
```yaml
# with key:
result:
  value: "2024-01-15T10:30:00+00:00"

# without key:
result:
  attributes:
    switch_on_at: "2024-01-15T10:30:00+00:00"
    scene: warm
```

If the key doesn't exist, `value` is `null`.

---

### `cattr.delete` — Remove a single attribute

Removes one key. If this was the last attribute, the virtual sensor is also removed.

```yaml
action: cattr.delete
data:
  entity_id: light.kitchen
  key: switch_on_at
```

---

### `cattr.clear_entity` — Remove all attributes

Removes all stored attributes for an entity and deletes the virtual sensor.

```yaml
action: cattr.clear_entity
data:
  entity_id: light.kitchen
```

---

## Reading Attributes in Templates

There are two ways to read cattr values from a template.

### Option A — `cattr_get()` function (recommended)

`cattr_get()` is a built-in Jinja2 global registered by the integration. It works in **any template context**: automation conditions, value templates, template sensors, Markdown dashboard cards, and the Developer Tools template editor.

```jinja2
{# Read a single key — returns the string value, or none if not found #}
{{ cattr_get('light.kitchen', 'switch_on_at') }}

{# Returns none when the key doesn't exist #}
{{ cattr_get('light.kitchen', 'no_such_key') }}

{# Omit the key to get all attributes as a dict #}
{{ cattr_get('light.kitchen') }}
{# → {'switch_on_at': '2024-01-15T10:30:00+00:00', 'scene': 'warm'} #}
```

Common patterns:

```jinja2
{# Parse as datetime and compute elapsed time #}
{% set t = cattr_get('light.kitchen', 'switch_on_at') %}
{% if t %}
  {{ (now() - t | as_datetime).total_seconds() | int }} seconds since switch-on
{% endif %}

{# Safely convert to a number with a default #}
{{ cattr_get('switch.fan', 'run_minutes') | int(0) }}

{# Check whether a key exists #}
{{ cattr_get('light.kitchen', 'switch_on_at') is not none }}

{# Iterate over all stored attributes #}
{% for key, value in cattr_get('light.kitchen').items() %}
  {{ key }}: {{ value }}
{% endfor %}
```

### Option B — `state_attr` on the virtual sensor

Each tracked entity also gets a `sensor.cattr_<entity_name>` companion entity whose attributes contain all stored key/value pairs.

```jinja2
{# Read a single value #}
{{ state_attr('sensor.cattr_light_kitchen', 'switch_on_at') }}

{# Check whether a key exists #}
{{ state_attr('sensor.cattr_light_kitchen', 'switch_on_at') is not none }}

{# Convert to a number #}
{{ state_attr('sensor.cattr_switch_fan', 'run_minutes') | int(0) }}
```

The `cattr_get()` function is generally more convenient — you don't need to construct the `sensor.cattr_*` entity ID, and it works even when the virtual sensor is hidden (sensors are hidden by default; see [Configuration Options](#configuration-options)).

---

## Automation Examples

### 1. Store a timestamp when a light turns on

```yaml
automation:
  alias: "Kitchen light — record switch-on time"
  trigger:
    - platform: state
      entity_id: light.kitchen
      to: "on"
  action:
    - action: cattr.set
      data:
        entity_id: light.kitchen
        key: switch_on_at
        value: "{{ now().isoformat() }}"
```

### 2. Auto-off after 30 minutes (restart-safe)

No helper timer needed. The timestamp is stored persistently, so this works even after a restart.

```yaml
automation:
  alias: "Kitchen light — auto-off after 30 min"
  trigger:
    - platform: time_pattern
      minutes: "/1"
  condition:
    - condition: state
      entity_id: light.kitchen
      state: "on"
    - condition: template
      value_template: >
        {% set t = cattr_get('light.kitchen', 'switch_on_at') %}
        {{ t is not none and (now() - t | as_datetime).total_seconds() > 1800 }}
  action:
    - action: light.turn_off
      target:
        entity_id: light.kitchen
    - action: cattr.delete
      data:
        entity_id: light.kitchen
        key: switch_on_at
```

### 3. Track who last activated a switch

```yaml
automation:
  alias: "Fan — record last user"
  trigger:
    - platform: state
      entity_id: switch.living_room_fan
      to: "on"
  action:
    - action: cattr.set
      data:
        entity_id: switch.living_room_fan
        key: last_activated_by
        value: "{{ trigger.to_state.context.user_id }}"
    - action: cattr.set
      data:
        entity_id: switch.living_room_fan
        key: last_activated_at
        value: "{{ now().isoformat() }}"
```

Then display it in a dashboard card:
```yaml
type: markdown
content: >
  Fan last turned on by **{{ cattr_get('switch.living_room_fan', 'last_activated_by') }}**
  at {{ cattr_get('switch.living_room_fan', 'last_activated_at') | as_datetime | as_local }}.
```

### 4. Count how many times a door was opened today

```yaml
automation:
  alias: "Front door — increment open counter"
  trigger:
    - platform: state
      entity_id: binary_sensor.front_door
      to: "on"
  action:
    - action: cattr.set
      data:
        entity_id: binary_sensor.front_door
        key: opens_today
        value: >
          {% set current = cattr_get('binary_sensor.front_door', 'opens_today') | int(0) %}
          {{ current + 1 }}

automation:
  alias: "Front door — reset counter at midnight"
  trigger:
    - platform: time
      at: "00:00:00"
  action:
    - action: cattr.delete
      data:
        entity_id: binary_sensor.front_door
        key: opens_today
```

### 5. Use `cattr.get` in a script with response data

```yaml
script:
  check_lamp_runtime:
    alias: "Check how long the kitchen light has been on"
    sequence:
      - action: cattr.get
        data:
          entity_id: light.kitchen
          key: switch_on_at
        response_variable: result
      - condition: template
        value_template: "{{ result.value is not none }}"
      - variables:
          seconds_on: "{{ (now() - result.value | as_datetime).total_seconds() | int }}"
      - action: notify.mobile_app
        data:
          message: "Kitchen light has been on for {{ (seconds_on / 60) | int }} minutes."
```

### 6. Template sensor displaying runtime

Create a template sensor that shows how long the kitchen light has been on:

```yaml
template:
  - sensor:
      - name: "Kitchen light runtime"
        unit_of_measurement: "min"
        state: >
          {% set t = cattr_get('light.kitchen', 'switch_on_at') %}
          {% if t and is_state('light.kitchen', 'on') %}
            {{ ((now() - t | as_datetime).total_seconds() / 60) | round(1) }}
          {% else %}
            0
          {% endif %}
```

### 7. Dashboard card showing all stored metadata

```yaml
type: markdown
content: |
  ## Kitchen light metadata
  {% for key, value in cattr_get('light.kitchen').items() %}
  - **{{ key }}**: {{ value }}
  {% endfor %}
```

### 8. React to any attribute change with `cattr_changed`

```yaml
automation:
  alias: "Log every cattr change"
  trigger:
    - platform: event
      event_type: cattr_changed
  action:
    - action: notify.persistent_notification
      data:
        title: "cattr change"
        message: >
          {{ trigger.event.data.action | upper }}
          {{ trigger.event.data.entity_id }}
          {% if trigger.event.data.key %}[{{ trigger.event.data.key }}]{% endif %}
```

Filter to a specific entity and action:

```yaml
trigger:
  - platform: event
    event_type: cattr_changed
    event_data:
      entity_id: light.kitchen
      action: set
```

---

## `cattr_changed` Event Payload

| Field | Type | Description |
|---|---|---|
| `entity_id` | string | The tracked entity |
| `key` | string \| null | The affected key (`null` for `clear_entity`) |
| `action` | string | `"set"`, `"delete"`, or `"clear"` |

---

## Configuration Options

After installation, go to **Settings → Devices & Services → Custom Attributes → Configure** to adjust:

| Option | Default | Description |
|---|---|---|
| Show sensors | Off | Make the virtual `sensor.cattr_*` entities visible in the entity list. Hidden by default to reduce UI clutter — `cattr_get()` works regardless of this setting. |

---

## Notes

- All values are stored as **strings**. Use HA template filters to convert: `| int`, `| float`, `| as_datetime`, etc.
- The integration uses HA's built-in Storage API — data is saved to `.storage/cattr` inside your HA config directory, alongside other HA state.
- Only a **single instance** of the integration is allowed per HA installation.
- Requires **Home Assistant 2023.9** or newer (for `cattr.get` service response data support).
