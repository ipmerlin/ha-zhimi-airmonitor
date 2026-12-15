"""Local one-shot OTA for two known images. Only invoked by the options flow."""
import asyncio
from contextlib import asynccontextmanager
import hashlib
from ipaddress import IPv4Address
import secrets
import socket

from aiohttp import web
from homeassistant.components import file_upload, persistent_notification

from .client import MODEL, MonitorError
from .diagnostics import _diagnose, _read

IMAGES = {
    "90ae5b80be64995a5e9e69e93daff5bfc65c9e00f2338f7cc988a4ac879e1575": "Xiaomi UTC+8",
    "4e6e3ca68dc30e0b5feacd9f4a3ad0d04b55cbfa2d2e47dc25b95243b0e5066a": "MSK UTC+3",
}


def load_image(hass, upload):
    with file_upload.process_uploaded_file(hass, upload) as path:
        if path.stat().st_size != 377372:
            raise ValueError
        data = path.read_bytes()
    name = IMAGES.get(hashlib.sha256(data).hexdigest())
    if not name:
        raise ValueError
    return name, data


def preflight(device):
    report = _diagnose(device)
    if (report.get("model"), report.get("hw_ver"), report.get("fw_ver")) != (
        MODEL, "MW300", "1.4.3_8103"
    ):
        return "wrong_device"
    if report.get("ota_state") not in ("idle", "installed"):
        return "busy"
    if report.get("usb_state") != "on" or report.get("battery", 0) < 50:
        return "power"
    return None


def source(host):
    if not IPv4Address(host).is_private:
        raise ValueError
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect((host, 54321))
        return sock.getsockname()[0]


@asynccontextmanager
async def serve(host, data):
    local = source(host)
    path = "/" + secrets.token_hex(12) + ".bin"
    sent = asyncio.Event()

    async def download(request):
        if request.remote != host:
            raise web.HTTPForbidden()
        response = web.StreamResponse(headers={
            "Content-Type": "application/octet-stream",
            "Content-Length": str(len(data)),
            "Cache-Control": "no-store",
        })
        response.force_close()
        await response.prepare(request)
        if request.method == "GET":
            await response.write_eof(data)
            sent.set()
        return response

    app = web.Application()
    app.router.add_get(path, download)
    runner = web.AppRunner(app, access_log=None, shutdown_timeout=5)
    await runner.setup()
    try:
        await web.TCPSite(runner, local, 0).start()
        yield f"http://{local}:{runner.addresses[0][1]}{path}", sent
    finally:
        await runner.cleanup()


async def install(hass, coordinator, data):
    device = coordinator.device
    label = IMAGES[hashlib.sha256(data).hexdigest()]

    def notify(text):
        persistent_notification.async_create(
            hass, text, title=f"Zhimi OTA · {label}",
            notification_id=f"zhimi_airmonitor_ota_{device.did}",
        )

    try:
        async with serve(device.host, data) as (url, sent):
            async with coordinator.lock:
                issue = await hass.async_add_executor_job(preflight, device)
                if issue:
                    notify(f"Проверка не пройдена ({issue}). Команда не отправлена.")
                    return
                params = {"mode": "normal", "install": "1", "app_url": url,
                          "file_md5": hashlib.md5(data, usedforsecurity=False).hexdigest(),
                          "proc": "dnld install"}
                try:
                    result = await hass.async_add_executor_job(device.call, "miIO.ota", params)
                    if result in (["busy"], "busy"):
                        notify("Монитор занят. Повторная команда не отправлена.")
                        return
                    ack = "Команда принята" if result in (["ok"], "ok", ["ready"], "ready") else "Ответ не распознан"
                except (OSError, MonitorError) as exc:
                    ack = f"Нет подтверждения ({exc})"
            last = None
            deadline = hass.loop.time() + 300
            while hass.loop.time() < deadline:
                async with coordinator.lock:
                    state = await hass.async_add_executor_job(_read, device, "miIO.get_ota_state")
                if state not in ("idle", "downloading", "downloaded", "installing",
                                 "installed", "failed", "unavailable"):
                    state = "unknown"
                if sent.is_set() and state == "installed":
                    notify("Монитор сообщил об установке. Дождитесь подключения и сверьте часы на экране.")
                    return
                if state == "failed":
                    notify("Монитор сообщил об ошибке OTA. Автоматического повтора нет.")
                    return
                if last != (state, sent.is_set()):
                    last = state, sent.is_set()
                    transfer = "Файл отправлен" if sent.is_set() else "Ожидание запроса файла"
                    notify(f"{ack}. {transfer}. Состояние {state}. Не отключайте питание.")
                await asyncio.sleep(4)
            transfer = "Файл отправлен" if sent.is_set() else "Передача файла не подтверждена"
            notify(f"{ack}. {transfer}. Установка не подтверждена. Проверьте дисплей и диагностику перед повтором.")
    except (OSError, ValueError):
        notify("Ошибка локального сервера. Проверьте статус OTA и питание.")
    finally:
        coordinator.ota_active = False
