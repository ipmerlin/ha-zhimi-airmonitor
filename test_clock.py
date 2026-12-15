import unittest
from zhimi_clock.server import HEADER, answer, settings


class ClockTest(unittest.TestCase):
    def test_clock(self):
        monitor, offset = settings({"monitor_ip": "10.0.0.2", "offset_minutes": -300})
        packet = HEADER + bytes(4) + bytes(range(16))
        peer = (monitor, 54321)
        now = 1800000000
        result = answer(packet, peer, monitor, offset, now)
        self.assertEqual(result, HEADER + (now - 18000).to_bytes(4, "big") + packet[16:])
        self.assertEqual(answer(packet, peer, monitor, 0, now)[12:16], now.to_bytes(4, "big"))
        for bad in [packet[:-1], packet + bytes(32), packet[:4] + bytes(28)]:
            self.assertIsNone(answer(bad, peer, monitor, offset, now))
        for bad in [("10.0.0.3", 54321), (monitor, 8053)]:
            self.assertIsNone(answer(packet, bad, monitor, offset, now))

    def test_config(self):
        for addr, minutes in [("", 0), ("8.8.8.8", 0), ("10.0.0.2", -721)]:
            with self.assertRaises(ValueError):
                settings({"monitor_ip": addr, "offset_minutes": minutes})
