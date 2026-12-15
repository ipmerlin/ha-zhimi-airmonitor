"""Single-device experimental miIO clock endpoint. No cloud or HA credentials."""
from ipaddress import IPv4Address, IPv4Network
import json
from pathlib import Path
import socket
import time

HEADER = bytes.fromhex("21310020") + b"\xff" * 8
LAN = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def settings(config):
    addr = IPv4Address(config["monitor_ip"])
    if not any(addr in network for network in LAN):
        raise ValueError("A private monitor IPv4 address is required")
    minutes = config["offset_minutes"]
    if type(minutes) is not int or not -720 <= minutes <= 720:
        raise ValueError("Invalid minute offset")
    return str(addr), minutes * 60


def answer(packet, peer, monitor, seconds, now):
    if peer != (monitor, 54321) or len(packet) != 32 or not packet.startswith(HEADER):
        return None
    return packet[:12] + (int(now) + seconds).to_bytes(4, "big") + packet[16:]


def serve(sock, monitor, seconds):
    last = float("-inf")
    count = 0
    while True:
        packet, peer = sock.recvfrom(65535)
        now = time.time()
        reply = answer(packet, peer, monitor, seconds, now)
        if reply is None or time.monotonic() - last < 0.25:
            continue
        sock.sendto(reply, peer)
        last = time.monotonic()
        count += 1
        delta = int.from_bytes(packet[12:16], "big") - int(now)
        print(f"Ответ {count}. Смещение запроса от UTC {delta:+d} с, ответа {seconds:+d} с.")


if __name__ == "__main__":
    monitor, seconds = settings(json.loads(Path("/data/options.json").read_text()))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("0.0.0.0", 18053))
        print(f"Ожидание запросов miIO на UDP 18053. Смещение {seconds:+d} с.")
        serve(sock, monitor, seconds)
