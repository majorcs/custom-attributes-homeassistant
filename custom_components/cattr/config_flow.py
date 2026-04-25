"""Config flow for Custom Attributes."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow

from .const import CONF_SHOW_SENSORS, DEFAULT_SHOW_SENSORS, DOMAIN


class CAttrConfigFlow(ConfigFlow, domain=DOMAIN):
    """Single-step, no-parameter config flow.

    The integration needs no user input; the config entry is simply a
    presence marker.  ``single_config_entry: true`` in manifest.json
    enforces the single-instance constraint at the HA level, but we
    also abort explicitly for safety.
    """

    VERSION = 1

    async def async_step_user(
        self, user_input: dict | None = None
    ) -> ConfigFlowResult:
        """Handle the user-initiated setup step."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        if user_input is not None:
            return self.async_create_entry(title="Custom Attributes", data={})

        return self.async_show_form(step_id="user")

    @staticmethod
    def async_get_options_flow(config_entry: ConfigEntry) -> CAttrOptionsFlow:
        """Return the options flow handler."""
        return CAttrOptionsFlow()


class CAttrOptionsFlow(OptionsFlow):
    """Options flow for Custom Attributes."""

    async def async_step_init(
        self, user_input: dict | None = None
    ) -> ConfigFlowResult:
        """Handle options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        current = self.config_entry.options.get(CONF_SHOW_SENSORS, DEFAULT_SHOW_SENSORS)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SHOW_SENSORS, default=current): bool,
                }
            ),
        )
