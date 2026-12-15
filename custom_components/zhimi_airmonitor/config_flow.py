"""Configure a local monitor."""
import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import DOMAIN
from .client import Monitor, MonitorError
from .ota import install, load_image, preflight


class ZhimiFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return FirmwareOptions()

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


class FirmwareOptions(OptionsFlow):
    async def async_step_init(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                self.label, self.image = await self.hass.async_add_executor_job(
                    load_image, self.hass, user_input["image"]
                )
            except (OSError, ValueError):
                errors["base"] = "image"
            else:
                self.coordinator = getattr(self.config_entry, "runtime_data", None)
                if self.coordinator is None:
                    return self.async_abort(reason="offline")
                async with self.coordinator.lock:
                    issue = await self.hass.async_add_executor_job(preflight, self.coordinator.device)
                if issue:
                    return self.async_abort(reason=issue)
                return await self.async_step_confirm()
        return self.async_show_form(
            step_id="init", errors=errors,
            data_schema=vol.Schema({vol.Required("image"): selector.FileSelector(
                selector.FileSelectorConfig(accept=".bin")
            )}),
        )

    async def async_step_confirm(self, user_input=None):
        co = self.coordinator
        if user_input is not None:
            if user_input.get("confirm") is not True:
                return self.async_abort(reason="cancelled")
            if co.ota_active or getattr(self.config_entry, "runtime_data", None) is not co:
                return self.async_abort(reason="busy")
            co.ota_active = True
            self.hass.async_create_background_task(
                install(self.hass, co, self.image), "Zhimi OTA"
            )
            return self.async_create_entry(title="", data=dict(self.config_entry.options))
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={"label": self.label, "host": co.device.host},
            data_schema=vol.Schema({vol.Required("confirm", default=False): bool}),
        )
