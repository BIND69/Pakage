"""
World v3.2 — Локальное сетевое ядро (LAN Only, RFC1918)
Включает:
- Автообнаружение устройств по UDP 45454 и передачу файлов/текста по TCP 45455
- Локальный Web Drop сервер (HTTP :45456) для обмена с браузерами без установки ПО
- Удалённый пульт управления Windows (громкость, медиа, сон/выключение, тачпад, клавиатура)
- Wake-on-LAN (Magic Packet) и автосбор MAC-адресов в локальной сети
- LAN Cloud (фоновая синхронизация общей папки) и удалённый проводник по папке ПК
"""

import asyncio
import ctypes
import hashlib
import html
import ipaddress
import json
import os
import platform
import re
import shutil
import socket
import struct
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

DISCOVERY_PORT = 45454
TRANSFER_PORT = 45455
WEB_DROP_PORT = 45456
BUFFER_SIZE = 65536
PEER_TTL_SEC = 18.0


def is_private_lan_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str.strip())
        return ip.version == 4 and ip.is_private and not ip.is_loopback and not ip.is_link_local
    except ValueError:
        return False


def get_all_lan_ips() -> List[str]:
    candidates: List[str] = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if is_private_lan_ip(ip) and ip not in candidates:
                candidates.append(ip)
    except Exception:
        pass

    for probe in ("192.168.1.255", "192.168.0.255", "10.255.255.255", "172.16.0.1"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect((probe, 9))
            ip = s.getsockname()[0]
            s.close()
            if is_private_lan_ip(ip) and ip not in candidates:
                candidates.append(ip)
        except Exception:
            pass

    if not candidates:
        return ["127.0.0.1"]

    def _priority(ip: str) -> int:
        if ip.startswith("192.168.56.") or ip.startswith("172."):
            return 3
        if ip.startswith("192.168."):
            return 0
        if ip.startswith("10."):
            return 1
        return 2

    candidates.sort(key=_priority)
    return candidates


def get_local_lan_ip() -> str:
    return get_all_lan_ips()[0]


def get_broadcast_address(ip_str: str) -> str:
    parts = ip_str.split(".")
    if len(parts) == 4:
        return f"{parts[0]}.{parts[1]}.{parts[2]}.255"
    return "255.255.255.255"


def format_bytes(num_bytes: int) -> str:
    val = float(num_bytes)
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if val < 1024.0:
            return f"{val:.1f} {unit}" if unit != "Б" else f"{int(val)} Б"
        val /= 1024.0
    return f"{val:.1f} ТБ"


def resolve_download_dir(is_android: bool = False) -> Path:
    if is_android:
        for candidate in (
            Path("/storage/emulated/0/Download/World"),
            Path("/sdcard/Download/World"),
        ):
            try:
                candidate.mkdir(parents=True, exist_ok=True)
                probe = candidate / ".world_write_test"
                probe.write_text("ok", encoding="utf-8")
                probe.unlink(missing_ok=True)
                return candidate
            except Exception:
                continue
        fallback = Path.home() / "World_Downloads"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback

    win_dl = Path.home() / "Downloads" / "World"
    win_dl.mkdir(parents=True, exist_ok=True)
    return win_dl


def get_mac_from_arp(ip_str: str) -> str:
    """Пытается определить MAC-адрес устройства по локальной ARP-таблице для Wake-on-LAN."""
    try:
        if os.name == "nt":
            out = subprocess.check_output(["arp", "-a", ip_str], text=True, stderr=subprocess.DEVNULL, timeout=1.5)
        else:
            arp_file = Path("/proc/net/arp")
            out = arp_file.read_text(encoding="utf-8", errors="ignore") if arp_file.exists() else ""
        match = re.search(r"([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}", out)
        if match:
            mac = match.group(0).replace("-", ":").upper()
            if mac != "FF:FF:FF:FF:FF:FF" and mac != "00:00:00:00:00:00":
                return mac
    except Exception:
        pass
    return ""


def send_wake_on_lan(mac_address: str, broadcast_ip: str = "255.255.255.255") -> bool:
    """Отправляет стандартный Magic Packet (6x FF + 16x MAC) по UDP 9."""
    clean = re.sub(r"[^0-9a-fA-F]", "", mac_address or "")
    if len(clean) != 12:
        return False
    try:
        mac_bytes = bytes.fromhex(clean)
        packet = b"\xff" * 6 + mac_bytes * 16
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(packet, (broadcast_ip, 9))
        sock.sendto(packet, ("255.255.255.255", 9))
        sock.close()
        return True
    except Exception:
        return False


def get_pc_telemetry() -> dict:
