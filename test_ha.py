from unittest.mock import patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.zhimi_airmonitor import DOMAIN
from custom_components.zhimi_airmonitor.client import Monitor
from custom_components.zhimi_airmonitor.diagnostics import async_get_config_entry_diagnostics


async def test_form(hass, enable_custom_integrations):
    form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert form["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"host": "127.0.0.1", "token": "short"}
    )
    assert result["errors"] == {"base": "invalid_input"}


async def test_setup(hass, enable_custom_integrations):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="1", title="Monitor",
                            data={"host": "127.0.0.1", "token": "ab" * 16})
    entry.add_to_hass(hass)
    with patch.object(Monitor, "status", return_value={
        "power": "on", "aqi": 12, "battery": 94, "usb_state": "on", "time_state": "off"
    }), patch.object(Monitor, "timezone") as timezone:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert len(hass.states.async_all()) >= 6
        flow = hass.config_entries.options
        form = await flow.async_init(entry.entry_id)
        assert form["step_id"] == "init"
        with patch("custom_components.zhimi_airmonitor.config_flow.load_image", return_value=("TEST", b"test")), patch("custom_components.zhimi_airmonitor.config_flow.preflight", return_value=None):
            form = await flow.async_configure(form["flow_id"], {"image": "a" * 32})
            assert form["step_id"] == "confirm"
            cancelled = await flow.async_configure(form["flow_id"], {"confirm": False})
            assert cancelled["reason"] == "cancelled"
        button = next(s.entity_id for s in hass.states.async_all("button") if "zhimi" in s.entity_id)
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
        timezone.assert_called_once_with(hass.config.time_zone)
        with patch.object(Monitor, "call", side_effect=[
            {"model": "zhimi.airmonitor.v1", "fw_ver": "1.4.3_8103", "token": "private"},
            ["idle"],
        ]) as rpc:
            data = await async_get_config_entry_diagnostics(hass, entry)
            assert data == {"model": "zhimi.airmonitor.v1", "fw_ver": "1.4.3_8103",
                            "ota_state": "idle", "usb_state": "on", "battery": 94}
            assert [c.args[0] for c in rpc.call_args_list] == ["miIO.info", "miIO.get_ota_state"]
        assert await hass.config_entries.async_unload(entry.entry_id)
