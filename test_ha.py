from unittest.mock import patch

from homeassistant.config_entries import SOURCE_RECONFIGURE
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


async def test_reconfigure(hass, enable_custom_integrations):
    original = {"host": "127.0.0.1", "token": "ab" * 16}
    entry = MockConfigEntry(domain=DOMAIN, unique_id="1", title="Monitor", data=original)
    entry.add_to_hass(hass)
    flow = hass.config_entries.flow
    context = {"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    updated = {"host": original["host"], "token": "cd" * 16}
    # Start with an unavailable entry, as after a Wi-Fi reset.
    form = await flow.async_init(DOMAIN, context=context.copy())
    assert form["step_id"] == "reconfigure"
    assert form["data_schema"]({}) == {"host": original["host"]}
    with patch.object(Monitor, "identify", side_effect=TimeoutError):
        error = await flow.async_configure(form["flow_id"], updated)
        assert error["errors"] == {"base": "cannot_connect"}
        assert entry.data == original
    with patch.object(Monitor, "status", return_value={
        "power": "on", "aqi": 12, "battery": 94, "usb_state": "on", "time_state": "off"
    }), patch.object(Monitor, "identify", return_value="2") as identify:
        rejected = await flow.async_configure(form["flow_id"], updated)
        assert rejected["reason"] == "wrong_device"
        assert entry.data == original
        identify.return_value = "1"
        form = await flow.async_init(DOMAIN, context=context.copy())
        result = await flow.async_configure(form["flow_id"], updated)
        assert result["reason"] == "reconfigure_successful"
        await hass.async_block_till_done()
        assert entry.data == updated
        assert entry.runtime_data.device.token == bytes.fromhex(updated["token"])
        ids = {s.entity_id for s in hass.states.async_all()}
        assert len(ids) >= 6
        form = await flow.async_init(DOMAIN, context=context.copy())
        result = await flow.async_configure(form["flow_id"], {"host": "127.0.0.2"})
        await hass.async_block_till_done()
        assert entry.data == {**updated, "host": "127.0.0.2"}
        assert entry.unique_id == "1"
        assert ids == {s.entity_id for s in hass.states.async_all()}
        entry.runtime_data.ota_active = True
        busy = await flow.async_init(DOMAIN, context=context.copy())
        assert busy["reason"] == "ota_busy"
        entry.runtime_data.ota_active = False
        assert await hass.config_entries.async_unload(entry.entry_id)
