from contextlib import nullcontext
from unittest.mock import Mock, patch

import aiohttp
import pytest
from custom_components.zhimi_airmonitor import ota


def test_preflight():
    device = Mock()
    device.status.return_value = {"usb_state": "on", "battery": 100}
    info = {"model": ota.MODEL, "fw_ver": "1.4.3_8103", "hw_ver": "MW300"}
    device.call.side_effect = [info, ["idle"], info, ["idle"], info, ["busy"], {}]
    assert ota.preflight(device) is None
    device.status.return_value["usb_state"] = "off"
    assert ota.preflight(device) == "power"
    assert ota.preflight(device) == "busy"
    assert ota.preflight(device) == "wrong_device"


def test_reject_image(tmp_path):
    path = tmp_path / "test.bin"
    path.write_bytes(bytes(377372))
    with patch.object(ota.file_upload, "process_uploaded_file", return_value=nullcontext(path)):
        with pytest.raises(ValueError):
            ota.load_image(None, "test")


async def check_delivery():
    data = bytes(377372)
    async with ota.serve("127.0.0.1", data) as (url, sent):
        async with aiohttp.ClientSession() as session:
            async with session.get(url + "bad") as res:
                assert res.status == 404 and not sent.is_set()
            async with session.get(url) as res:
                assert await res.read() == data
                assert sent.is_set()


if __name__ == "__main__":
    import asyncio
    asyncio.run(check_delivery())
