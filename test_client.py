import sys
import unittest
from unittest.mock import patch
import json

sys.path.insert(0, "custom_components/zhimi_airmonitor")
import client


class TestMonitor(unittest.TestCase):
    def setUp(self):
        self.monitor = client.Monitor("127.0.0.1", "ab" * 16)
        self.header = bytes.fromhex("21310020 00000000 00000001 00000042") + bytes(16)
        self.monitor.did = 1

    def test_timezone(self):
        with patch("client.socket.socket") as socket, patch("client.secrets.randbelow", return_value=2):
            sock = socket.return_value.__enter__.return_value
            sock.recv.side_effect = [self.header, self.monitor._pack(self.header, {"id": 3, "result": ["ok"]})]
            self.monitor.timezone("Europe/Moscow")
            request = sock.send.call_args.args[0]
            dec = self.monitor.cipher.decryptor()
            raw = dec.update(request[32:]) + dec.finalize()
            self.assertEqual(json.loads(raw[:-raw[-1]]), {
                "method": "miIO.config_tz", "params": {"tz": "Europe/Moscow"}, "id": 3})

    def test_error(self):
        packet = self.monitor._pack(self.header, {"id": 9, "error": {"code": -9999}})
        with self.assertRaisesRegex(client.MonitorError, "-9999"):
            self.monitor._unpack(packet, 9)
        with self.assertRaises(client.MonitorError):
            self.monitor._unpack(packet[:-1] + bytes([packet[-1] ^ 1]), 9)
        with self.assertRaises(client.MonitorError):
            self.monitor._unpack(packet, 8)

    def test_fallback(self):
        missing = client.MethodUnavailable("-32601")
        with patch.object(self.monitor, "call", side_effect=[missing, ["ok"]]) as rpc:
            self.monitor.timezone("Europe/Moscow")
            self.assertEqual(rpc.call_count, 2)
            rpc.assert_called_with("set_timezone", ["Europe/Moscow"])
        with patch.object(self.monitor, "call", side_effect=[missing, missing, {"fw_ver": "1.2"}]):
            with self.assertRaises(client.TimezoneUnavailable) as err:
                self.monitor.timezone("Europe/Moscow")
            self.assertEqual(err.exception.firmware, "1.2")
        with patch.object(self.monitor, "call", side_effect=TimeoutError) as rpc:
            with self.assertRaises(TimeoutError):
                self.monitor.timezone("Europe/Moscow")
            self.assertEqual(rpc.call_count, 1)

    def test_method_unavailable(self):
        packet = self.monitor._pack(self.header, {"id": 9, "error": {"code": -32601}})
        with self.assertRaises(client.MethodUnavailable):
            self.monitor._unpack(packet, 9)

    def test_props(self):
        with patch.object(self.monitor, "call", return_value=["on", 17, 100, "on", "off"]):
            self.assertEqual(self.monitor.status()["aqi"], 17)
        with patch.object(self.monitor, "call", return_value=None):
            with self.assertRaises(client.MonitorError):
                self.monitor.timezone("Europe/Moscow")
