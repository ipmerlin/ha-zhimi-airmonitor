"""Configure a local monitor."""
import voluptuous as vol
from homeassistant.config_entries import ConfigFlow
from homeassistant.helpers import selector

from . import DOMAIN
from .client import Monitor, MonitorError


class ZhimiFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            data = {k: v.strip() for k, v in user_input.items()}
            try:
                monitor = Monitor(**data)
                did = await self.hass.async_add_executor_job(monitor.identify)
                await self.hass.async_add_executor_job(monitor.status)
            except ValueError:
                errors["base"] = "invalid_input"
            except (OSError, MonitorError):
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(did)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Zhimi Air Monitor", data=data)
        return self.async_show_form(
            step_id="user", errors=errors,
            data_schema=vol.Schema({
                vol.Required("host"): str,
                vol.Required("token"): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
            }),
        )
