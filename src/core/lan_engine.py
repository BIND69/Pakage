"""
World v3.2.1 — Локальное сетевое ядро (LAN Only, RFC1918)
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
import socket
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
    """Возвращает загрузку CPU и RAM на ПК (через psutil или стандартный Windows API)."""
    cpu_pct = 0
    ram_pct = 0
    try:
        import psutil  # type: ignore
        cpu_pct = int(psutil.cpu_percent(interval=None))
        ram_pct = int(psutil.virtual_memory().percent)
        return {"cpu": cpu_pct, "ram": ram_pct}
    except Exception:
        pass

    if os.name == "nt":
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            ram_pct = int(stat.dwMemoryLoad)
        except Exception:
            pass
    return {"cpu": cpu_pct, "ram": ram_pct}


def execute_windows_remote_action(action: str, data: dict) -> Tuple[bool, str]:
    """Выполняет команды пульта и тачпада на Windows через ctypes без сторонних пакетов."""
    if os.name != "nt":
        return False, "Доступно только на Windows"

    user32 = ctypes.windll.user32
    VK_MAP = {
        "vol_up": 0xAF,
        "vol_down": 0xAE,
        "vol_mute": 0xAD,
        "media_play": 0xB3,
        "media_next": 0xB0,
        "media_prev": 0xB1,
    }

    try:
        if action in VK_MAP:
            vk = VK_MAP[action]
            user32.keybd_event(vk, 0, 0, 0)
            user32.keybd_event(vk, 0, 2, 0)
            return True, f"Команда {action} выполнена"

        if action == "mouse_move":
            dx = int(float(data.get("dx", 0)) * 1.8)
            dy = int(float(data.get("dy", 0)) * 1.8)
            user32.mouse_event(0x0001, dx, dy, 0, 0)
            return True, ""

        if action == "mouse_click":
            btn = data.get("button", "left")
            if btn == "right":
                user32.mouse_event(0x0008, 0, 0, 0, 0)
                user32.mouse_event(0x0010, 0, 0, 0, 0)
            else:
                user32.mouse_event(0x0002, 0, 0, 0, 0)
                user32.mouse_event(0x0004, 0, 0, 0, 0)
            return True, ""

        if action == "type_text":
            text = str(data.get("text", ""))
            for ch in text:
                code = ord(ch)
                user32.keybd_event(0, code, 0x0004, 0)
                user32.keybd_event(0, code, 0x0004 | 0x0002, 0)
            if data.get("enter"):
                user32.keybd_event(0x0D, 0, 0, 0)
                user32.keybd_event(0x0D, 0, 2, 0)
            return True, "Текст введён"

        if action == "lock":
            user32.LockWorkStation()
            return True, "Экран ПК заблокирован"

        if action == "sleep":
            ctypes.windll.powrprof.SetSuspendState(0, 1, 0)
            return True, "ПК переводится в сон"

        if action == "shutdown":
            subprocess.Popen(["shutdown", "/s", "/t", "5"])
            return True, "Выключение ПК через 5 сек"

    except Exception as ex:
        return False, str(ex)

    return False, "Неизвестная команда"


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("Соединение разорвано до завершения передачи")
        buf.extend(chunk)
    return bytes(buf)


def _recv_line(sock: socket.socket, max_len: int = 16384) -> str:
    buf = bytearray()
    while len(buf) < max_len:
        ch = sock.recv(1)
        if not ch:
            break
        if ch == b"\n":
            return buf.decode("utf-8", errors="replace").strip()
        buf.extend(ch)
    return buf.decode("utf-8", errors="replace").strip()


class WorldLanNode:
    """Сетевой узел World v3.2.1: LAN Discovery, File/Text TCP, Remote Control, Web Drop и LAN Cloud."""

    def __init__(
        self,
        os_tag: str,
        download_dir: Path,
        on_event: Callable[[str, dict], None],
        device_name: Optional[str] = None,
    ):
        self.os_tag = os_tag
        self.download_dir = Path(download_dir)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.sync_dir = self.download_dir / "LAN_Cloud"
        self.sync_dir.mkdir(parents=True, exist_ok=True)

        self.on_event = on_event
        self.device_name = device_name or platform.node() or f"World-{os_tag}"
        self.local_ip = get_local_lan_ip()

        self._lock = threading.Lock()
        self.discovered_peers: Dict[str, dict] = {}
        self.manual_peers: Dict[str, dict] = {}
        self.known_macs: Dict[str, str] = {}

        self.auto_media_gallery = False
        self.lan_cloud_enabled = False
        self.web_drop_enabled = (os_tag == "WIN")
        self._cloud_seen: Dict[str, float] = {}

        self._running = False
        self._threads: List[threading.Thread] = []
        self._web_loop: Optional[asyncio.AbstractEventLoop] = None

    def emit(self, event_type: str, **payload):
        try:
            self.on_event(event_type, payload)
        except Exception:
            pass

    def start(self):
        if self._running:
            return
        self._running = True
        self.local_ip = get_local_lan_ip()

        workers = [
            threading.Thread(target=self._udp_listener_loop, daemon=True),
            threading.Thread(target=self._udp_broadcaster_loop, daemon=True),
            threading.Thread(target=self._tcp_server_loop, daemon=True),
            threading.Thread(target=self._web_drop_thread, daemon=True),
            threading.Thread(target=self._lan_cloud_loop, daemon=True),
        ]
        for t in workers:
            t.start()
            self._threads.append(t)

        self.emit("log", msg=f"Узел запущен: {self.device_name} ({self.local_ip})")

    def stop(self):
        self._running = False

    def refresh_local_ip(self) -> str:
        self.local_ip = get_local_lan_ip()
        return self.local_ip

    def scan_now(self):
        self.refresh_local_ip()
        threading.Thread(target=self._send_beacon, daemon=True).start()

    def set_known_mac(self, ip: str, mac: str):
        if ip and mac:
            with self._lock:
                self.known_macs[ip] = mac.upper()

    def get_mac_for_ip(self, ip: str) -> str:
        with self._lock:
            if ip in self.known_macs:
                return self.known_macs[ip]
            peer = self.discovered_peers.get(ip) or self.manual_peers.get(ip)
            if peer and peer.get("mac"):
                return peer["mac"]
        arp_mac = get_mac_from_arp(ip)
        if arp_mac:
            self.set_known_mac(ip, arp_mac)
        return arp_mac

    def add_manual_peer(self, ip_str: str, silent: bool = False) -> bool:
        ip_str = ip_str.strip()
        if not is_private_lan_ip(ip_str) or ip_str == self.local_ip:
            return False
        mac = get_mac_from_arp(ip_str)
        with self._lock:
            self.manual_peers[ip_str] = {
                "ip": ip_str,
                "name": f"Устройство ({ip_str})",
                "os": "LAN",
                "manual": True,
                "mac": mac,
                "last_seen": time.time(),
            }
        if not silent:
            self.emit("peers", peers=self.get_merged_peers())
            self.emit("log", msg=f"Добавлен ручной IP (LAN): {ip_str}")
        threading.Thread(target=self._send_beacon, kwargs={"unicast_ip": ip_str}, daemon=True).start()
        return True

    def remove_manual_peer(self, ip_str: str):
        with self._lock:
            self.manual_peers.pop(ip_str, None)
        self.emit("peers", peers=self.get_merged_peers())

    def get_merged_peers(self) -> Dict[str, dict]:
        now = time.time()
        with self._lock:
            stale = [ip for ip, info in self.discovered_peers.items() if now - info["last_seen"] > PEER_TTL_SEC]
            for ip in stale:
                del self.discovered_peers[ip]

            merged: Dict[str, dict] = {}
            for ip, info in self.manual_peers.items():
                merged[ip] = dict(info)
            for ip, info in self.discovered_peers.items():
                was_manual = ip in merged
                merged[ip] = dict(info)
                merged[ip]["manual"] = was_manual
            return merged

    def _send_beacon(self, unicast_ip: Optional[str] = None):
        all_ips = get_all_lan_ips()
        if all_ips and is_private_lan_ip(all_ips[0]) and self.local_ip not in all_ips:
            self.local_ip = all_ips[0]

        if unicast_ip:
            payload = json.dumps({
                "magic": "WORLD_DISCOVERY",
                "name": self.device_name,
                "os": self.os_tag,
                "ip": self.local_ip,
                "port": TRANSFER_PORT,
            }).encode("utf-8")
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.settimeout(1.0)
                sock.sendto(payload, (unicast_ip, DISCOVERY_PORT))
                sock.close()
            except Exception:
                pass
            return

        for iface_ip in all_ips:
            if not is_private_lan_ip(iface_ip):
                continue
            payload = json.dumps({
                "magic": "WORLD_DISCOVERY",
                "name": self.device_name,
                "os": self.os_tag,
                "ip": iface_ip,
                "port": TRANSFER_PORT,
            }).encode("utf-8")
            bcast = get_broadcast_address(iface_ip)
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.bind((iface_ip, 0))
                sock.settimeout(1.0)
                sock.sendto(payload, (bcast, DISCOVERY_PORT))
                sock.close()
            except Exception:
                pass

        with self._lock:
            manual_targets = list(self.manual_peers.keys())
        for mip
