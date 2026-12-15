"""Blocking miIO client. Call through the HA executor."""
import hashlib
import hmac
import json
import secrets
import socket
import struct
from ipaddress import IPv4Address

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7

MODEL = "zhimi.airmonitor.v1"
PROPS = ["power", "aqi", "battery", "usb_state", "time_state"]
HELLO = bytes.fromhex("21310020" + "ff" * 28)


class MonitorError(Exception):
    pass


class MethodUnavailable(MonitorError):
    pass


class TimezoneUnavailable(MonitorError):
    def __init__(self, firmware):
        self.firmware = firmware
        super().__init__("Both time zone methods unavailable (-32601)")


def md5(data):
    return hashlib.md5(data, usedforsecurity=False).digest()


class Monitor:
    def __init__(self, host, token, did=None):
        self.host = str(IPv4Address(host))
        self.token = bytes.fromhex(token)
        if len(self.token) != 16 or len(token) != 32:
            raise ValueError("Invalid token format")
        key = md5(self.token)
        self.cipher = Cipher(algorithms.AES(key), modes.CBC(md5(key + self.token)))
        self.did = did

    def _pack(self, header, message):
        pad = PKCS7(128).padder()
        plain = pad.update(json.dumps(message, separators=(",", ":")).encode()) + pad.finalize()
        enc = self.cipher.encryptor()
        data = enc.update(plain) + enc.finalize()
        prefix = struct.pack(">HHI", 0x2131, len(data) + 32, 0) + header[8:16]
        return prefix + md5(prefix + self.token + data) + data

    def _unpack(self, packet, request_id):
        if (len(packet) < 48 or packet[:2] != HELLO[:2]
                or int.from_bytes(packet[2:4], "big") != len(packet)
                or int.from_bytes(packet[8:12], "big") != self.did
                or not hmac.compare_digest(packet[16:32], md5(packet[:16] + self.token + packet[32:]))):
            raise MonitorError("Invalid miIO response or token")
        dec = self.cipher.decryptor()
        pad = PKCS7(128).unpadder()
        try:
            raw = pad.update(dec.update(packet[32:]) + dec.finalize()) + pad.finalize()
            reply = json.loads(raw.rstrip(b"\0"))
        except ValueError as exc:
            raise MonitorError("Invalid encrypted reply") from exc
        if not isinstance(reply, dict) or reply.get("id") != request_id:
            raise MonitorError("Invalid response ID")
        if "error" in reply:
            error = reply["error"]
            code = error.get("code") if isinstance(error, dict) else "unknown"
            if str(code) == "-32601":
                raise MethodUnavailable("miIO method unavailable (-32601)")
            raise MonitorError(f"miIO error {code}")
        return reply.get("result")

    def call(self, method, params):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(2)
            sock.connect((self.host, 54321))
            for attempt in range(3):
                sock.send(HELLO)
                try:
                    header = sock.recv(1024)
                    break
                except TimeoutError:
                    if attempt == 2:
                        raise MonitorError("No miIO hello on UDP 54321") from None
            if len(header) != 32 or header[:4] != HELLO[:4]:
                raise MonitorError("Invalid hello")
            did = int.from_bytes(header[8:12], "big")
            if self.did is not None and self.did != did:
                raise MonitorError("Device ID changed")
            self.did = did
            rid = secrets.randbelow(999999) + 1
            sock.send(self._pack(header, {"id": rid, "method": method, "params": params}))
            try:
                return self._unpack(sock.recv(8192), rid)
            except TimeoutError:
                raise MonitorError(f"No reply to {method}, check token and firmware") from None

    def identify(self):
        info = self.call("miIO.info", [])
        if not isinstance(info, dict) or info.get("model") != MODEL:
            raise MonitorError("Unexpected device model")
        return str(self.did)

    def status(self):
        values = self.call("get_prop", PROPS)
        if not isinstance(values, list) or len(values) != len(PROPS) or all(v is None for v in values):
            raise MonitorError("Invalid properties")
        return dict(zip(PROPS, values))

    def set(self, method, params):
        result = self.call(method, params)
        if result not in (["ok"], "ok", {"code": 0}):
            raise MonitorError(f"{method} was not acknowledged")

    def timezone(self, zone):
        for method, params in (("miIO.config_tz", {"tz": zone}), ("set_timezone", [zone])):
            try:
                self.set(method, params)
                return
            except MethodUnavailable:
                continue
        # Only retrieve the firmware version for diagnostics. Never log miIO.info.
        firmware = "?"
        try:
            info = self.call("miIO.info", [])
            if isinstance(info, dict) and isinstance(info.get("fw_ver"), str):
                firmware = info["fw_ver"][:48]
        except (MonitorError, OSError):
            pass
        raise TimezoneUnavailable(firmware)
