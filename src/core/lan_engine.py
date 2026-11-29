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
            user32.mouse_event(0x0001, dx, dy, 0, 0)  # MOUSEEVENTF_MOVE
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
                user32.keybd_event(0, code, 0x0004, 0)  # KEYEVENTF_UNICODE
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
    """Сетевой узел World v3.2: LAN Discovery, File/Text TCP, Remote Control, Web Drop и LAN Cloud."""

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

    # ── UDP DISCOVERY (RFC1918 ONLY) ─────────────────────────────────────────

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
        for mip in manual_targets:
            self._send_beacon(unicast_ip=mip)

    def _udp_broadcaster_loop(self):
        while self._running:
            self._send_beacon()
            self.emit("peers", peers=self.get_merged_peers())
            for _ in range(40):
                if not self._running:
                    break
                time.sleep(0.1)

    def _udp_listener_loop(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", DISCOVERY_PORT))
        except Exception as ex:
            self.emit("log", msg=f"UDP {DISCOVERY_PORT} недоступен: {ex}")
            return
        sock.settimeout(1.0)

        while self._running:
            try:
                data, addr = sock.recvfrom(4096)
                sender_ip = addr[0]
                if not is_private_lan_ip(sender_ip) or sender_ip in get_all_lan_ips():
                    continue
                msg = json.loads(data.decode("utf-8", errors="ignore"))
                if msg.get("magic") != "WORLD_DISCOVERY":
                    continue

                mac = self.get_mac_for_ip(sender_ip)
                with self._lock:
                    is_new = sender_ip not in self.discovered_peers
                    self.discovered_peers[sender_ip] = {
                        "ip": sender_ip,
                        "name": str(msg.get("name") or sender_ip),
                        "os": str(msg.get("os") or "LAN"),
                        "mac": mac,
                        "last_seen": time.time(),
                    }
                    if sender_ip in self.manual_peers:
                        self.manual_peers[sender_ip]["name"] = str(msg.get("name") or sender_ip)
                        self.manual_peers[sender_ip]["os"] = str(msg.get("os") or "LAN")
                        if mac:
                            self.manual_peers[sender_ip]["mac"] = mac

                if is_new:
                    self.emit("log", msg=f"Обнаружено устройство: {msg.get('name')} ({sender_ip})")
                    threading.Thread(target=self._send_beacon, kwargs={"unicast_ip": sender_ip}, daemon=True).start()
                self.emit("peers", peers=self.get_merged_peers())
            except socket.timeout:
                continue
            except Exception:
                continue
        sock.close()

    # ── TCP TRANSFER & REMOTE CONTROL SERVER (PORT 45455) ────────────────────

    def _tcp_server_loop(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            srv.bind(("0.0.0.0", TRANSFER_PORT))
            srv.listen(16)
        except Exception as ex:
            self.emit("log", msg=f"TCP {TRANSFER_PORT} недоступен: {ex}")
            return
        srv.settimeout(1.0)

        while self._running:
            try:
                conn, addr = srv.accept()
                threading.Thread(target=self._handle_client, args=(conn, addr[0]), daemon=True).start()
            except socket.timeout:
                continue
            except Exception:
                continue
        srv.close()

    def _resolve_target_folder(self, filename: str, is_cloud: bool = False) -> Path:
        if is_cloud:
            self.sync_dir.mkdir(parents=True, exist_ok=True)
            return self.sync_dir

        ext = Path(filename).suffix.lower()
        if self.os_tag == "ANDROID" and self.auto_media_gallery and ext in {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov"}:
            gal = Path("/storage/emulated/0/Pictures/World")
            try:
                gal.mkdir(parents=True, exist_ok=True)
                return gal
            except Exception:
                pass

        self.download_dir.mkdir(parents=True, exist_ok=True)
        return self.download_dir

    def _safe_save_path(self, folder: Path, filename: str, overwrite: bool = False) -> Path:
        clean_name = Path(filename).name or "received_file"
        target = folder / clean_name
        if overwrite or not target.exists():
            return target
        stem = target.stem
        suffix = target.suffix
        counter = 1
        while True:
            candidate = folder / f"{stem}_{counter}{suffix}"
            if not candidate.exists():
                return candidate
            counter += 1

    def _handle_client(self, conn: socket.socket, sender_ip: str):
        try:
            if not is_private_lan_ip(sender_ip):
                conn.close()
                return

            conn.settimeout(15.0)
            header_line = _recv_line(conn)
            if not header_line:
                return
            meta = json.loads(header_line)
            if meta.get("proto") != "WORLD_LAN_V1":
                return

            msg_type = meta.get("type")
            sender_name = str(meta.get("sender") or sender_ip)

            if msg_type == "TEXT":
                size = int(meta.get("size", 0))
                if size < 0 or size > 2 * 1024 * 1024:
                    return
                body = _recv_exact(conn, size).decode("utf-8", errors="replace")
                conn.sendall(b"OK\n")
                self.emit("text_received", sender=sender_name, ip=sender_ip, text=body)
                self.emit("log", msg=f"Текст от {sender_name} ({len(body)} симв.)")

            elif msg_type == "FILE":
                filename = str(meta.get("filename") or "file.bin")
                size = int(meta.get("size", 0))
                is_cloud = bool(meta.get("is_cloud", False))
                if size < 0:
                    return

                target_folder = self._resolve_target_folder(filename, is_cloud=is_cloud)
                save_path = self._safe_save_path(target_folder, filename, overwrite=is_cloud)

                hasher = hashlib.sha256()
                received = 0
                last_emit = 0.0

                with open(save_path, "wb") as f:
                    while received < size:
                        to_read = min(BUFFER_SIZE, size - received)
                        chunk = conn.recv(to_read)
                        if not chunk:
                            raise ConnectionError("Файл передан не полностью")
                        f.write(chunk)
                        hasher.update(chunk)
                        received += len(chunk)
                        now = time.time()
                        if not is_cloud and (now - last_emit > 0.12 or received == size):
                            pct = int((received / size) * 100) if size > 0 else 100
                            self.emit("progress", direction="recv", filename=save_path.name, pct=pct, ratio=(received / size) if size else 1.0)
                            last_emit = now

                digest = hasher.hexdigest()[:12]
                conn.sendall(b"OK\n")
                if is_cloud:
                    self._cloud_seen[save_path.name] = save_path.stat().st_mtime
                    self.emit("log", msg=f"LAN Cloud: синхронизирован {save_path.name}")
                else:
                    self.emit("file_received", sender=sender_name, ip=sender_ip, filename=save_path.name, path=str(save_path), size=size, sha=digest)
                    self.emit("log", msg=f"Получен файл: {save_path.name} ({format_bytes(size)})")

            elif msg_type == "CMD":
                action = str(meta.get("action") or "")
                if action == "telemetry":
                    res = {"ok": True, **get_pc_telemetry()}
                    conn.sendall((json.dumps(res) + "\n").encode("utf-8"))
                elif action == "list_files":
                    self.download_dir.mkdir(parents=True, exist_ok=True)
                    items = []
                    for p in sorted(self.download_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
                        if p.is_file() and not p.name.startswith("."):
                            items.append({"name": p.name, "size": p.stat().st_size})
                    conn.sendall((json.dumps({"ok": True, "files": items[:40]}) + "\n").encode("utf-8"))
                elif action == "pull_file":
                    req_name = Path(str(meta.get("filename") or "")).name
                    fp = self.download_dir / req_name
                    if not fp.is_file():
                        conn.sendall((json.dumps({"ok": False, "error": "Файл не найден"}) + "\n").encode("utf-8"))
                        return
                    fsize = fp.stat().st_size
                    conn.sendall((json.dumps({"ok": True, "filename": fp.name, "size": fsize}) + "\n").encode("utf-8"))
                    with open(fp, "rb") as f:
                        while True:
                            chunk = f.read(BUFFER_SIZE)
                            if not chunk:
                                break
                            conn.sendall(chunk)
                else:
                    ok, info = execute_windows_remote_action(action, meta)
                    conn.sendall((json.dumps({"ok": ok, "msg": info}) + "\n").encode("utf-8"))
                    if info:
                        self.emit("log", msg=f"Пульт ({sender_name}): {info}")
        except Exception as ex:
            self.emit("log", msg=f"Ошибка входящего соединения от {sender_ip}: {ex}")
        finally:
            try:
                conn.close()
            except Exception:
                pass

    # ── ИСХОДЯЩИЕ ЗАПРОСЫ (ФАЙЛЫ, ТЕКСТ, ПУЛЬТ, ПРОВОДНИК ПК) ─────────────────

    def send_text(self, target_ip: str, text: str) -> bool:
        if not is_private_lan_ip(target_ip):
            return False
        raw = text.encode("utf-8")
        header = json.dumps({
            "proto": "WORLD_LAN_V1",
            "type": "TEXT",
            "sender": self.device_name,
            "size": len(raw),
        }).encode("utf-8") + b"\n"
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(8.0)
            sock.connect((target_ip, TRANSFER_PORT))
            sock.sendall(header)
            sock.sendall(raw)
            ack = _recv_line(sock)
            sock.close()
            if ack == "OK":
                self.emit("log", msg=f"Текст отправлен на {target_ip}")
                return True
        except Exception as ex:
            self.emit("log", msg=f"Сбой отправки текста на {target_ip}: {ex}")
        return False

    def send_file(self, target_ip: str, file_path: str, is_cloud: bool = False) -> bool:
        if not is_private_lan_ip(target_ip):
            return False
        path = Path(file_path)
        if not path.is_file():
            return False

        size = path.stat().st_size
        header = json.dumps({
            "proto": "WORLD_LAN_V1",
            "type": "FILE",
            "sender": self.device_name,
            "filename": path.name,
            "size": size,
            "is_cloud": is_cloud,
        }).encode("utf-8") + b"\n"

        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(20.0)
            sock.connect((target_ip, TRANSFER_PORT))
            sock.sendall(header)

            sent = 0
            last_emit = 0.0
            with open(path, "rb") as f:
                while True:
                    chunk = f.read(BUFFER_SIZE)
                    if not chunk:
                        break
                    sock.sendall(chunk)
                    sent += len(chunk)
                    now = time.time()
                    if not is_cloud and (now - last_emit > 0.12 or sent == size):
                        pct = int((sent / size) * 100) if size > 0 else 100
                        self.emit("progress", direction="send", filename=path.name, pct=pct, ratio=(sent / size) if size else 1.0)
                        last_emit = now

            ack = _recv_line(sock)
            sock.close()
            if ack == "OK":
                if not is_cloud:
                    self.emit("log", msg=f"Отправлен файл: {path.name} ({format_bytes(size)}) -> {target_ip}")
                return True
        except Exception as ex:
            if not is_cloud:
                self.emit("log", msg=f"Сбой отправки {path.name}: {ex}")
        return False

    def send_command(self, target_ip: str, action: str, **kwargs) -> dict:
        if not is_private_lan_ip(target_ip):
            return {"ok": False, "error": "Некорректный IP"}
        payload = {"proto": "WORLD_LAN_V1", "type": "CMD", "sender": self.device_name, "action": action, **kwargs}
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(3.0)
            sock.connect((target_ip, TRANSFER_PORT))
            sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            resp = _recv_line(sock)
            sock.close()
            return json.loads(resp) if resp else {"ok": False}
        except Exception as ex:
            return {"ok": False, "error": str(ex)}

    def pull_remote_file(self, target_ip: str, filename: str) -> Optional[Path]:
        if not is_private_lan_ip(target_ip):
            return None
        payload = {"proto": "WORLD_LAN_V1", "type": "CMD", "sender": self.device_name, "action": "pull_file", "filename": filename}
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(20.0)
            sock.connect((target_ip, TRANSFER_PORT))
            sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            resp_line = _recv_line(sock)
            meta = json.loads(resp_line)
            if not meta.get("ok"):
                sock.close()
                return None
            size = int(meta.get("size", 0))
            save_path = self._safe_save_path(self.download_dir, filename)
            received = 0
            last_emit = 0.0
            with open(save_path, "wb") as f:
                while received < size:
                    chunk = sock.recv(min(BUFFER_SIZE, size - received))
                    if not chunk:
                        raise ConnectionError("Обрыв при скачивании с ПК")
                    f.write(chunk)
                    received += len(chunk)
                    now = time.time()
                    if now - last_emit > 0.12 or received == size:
                        pct = int((received / size) * 100) if size > 0 else 100
                        self.emit("progress", direction="recv", filename=save_path.name, pct=pct, ratio=(received / size) if size else 1.0)
                        last_emit = now
            sock.close()
            self.emit("log", msg=f"Скачан с ПК: {save_path.name} ({format_bytes(size)})")
            return save_path
        except Exception as ex:
            self.emit("log", msg=f"Ошибка скачивания {filename}: {ex}")
            return None

    # ── LAN CLOUD (АВТОСИНХРОНИЗАЦИЯ ПАПКИ В ФОНЕ) ────────────────────────────

    def _lan_cloud_loop(self):
        while self._running:
            time.sleep(3.0)
            if not self.lan_cloud_enabled:
                continue
            peers = self.get_merged_peers()
            if not peers:
                continue
            self.sync_dir.mkdir(parents=True, exist_ok=True)
            for fp in self.sync_dir.iterdir():
                if not fp.is_file() or fp.name.startswith("."):
                    continue
                mtime = fp.stat().st_mtime
                if self._cloud_seen.get(fp.name) == mtime:
                    continue
                self._cloud_seen[fp.name] = mtime
                for pip in peers.keys():
                    self.send_file(pip, str(fp), is_cloud=True)

    # ── ЛОКАЛЬНЫЙ WEB DROP СЕРВЕР (HTTP :45456 ДЛЯ ГОСТЕЙ БЕЗ ПРИЛОЖЕНИЯ) ─────

    def _web_drop_thread(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._web_loop = loop
        try:
            loop.run_until_complete(self._run_web_drop_server())
        except Exception:
            pass

    async def _run_web_drop_server(self):
        server = await asyncio.start_server(self._handle_http_client, "0.0.0.0", WEB_DROP_PORT)
        async with server:
            while self._running:
                await asyncio.sleep(0.5)

    async def _handle_http_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        try:
            peer = writer.get_extra_info("peername")
            client_ip = peer[0] if peer else ""
            if not is_private_lan_ip(client_ip) or not self.web_drop_enabled:
                writer.close()
                return

            request_line = await asyncio.wait_for(reader.readline(), timeout=5.0)
            if not request_line:
                writer.close()
                return
            parts = request_line.decode("utf-8", errors="ignore").split()
            if len(parts) < 2:
                writer.close()
                return
            method, raw_path = parts[0], parts[1]

            headers: Dict[str, str] = {}
            while True:
                line = await reader.readline()
                if not line or line in (b"\r\n", b"\n"):
                    break
                if b":" in line:
                    k, v = line.decode("utf-8", errors="ignore").split(":", 1)
                    headers[k.strip().lower()] = v.strip()

            if method == "GET" and raw_path.startswith("/dl/"):
                fname = urllib.parse.unquote(raw_path[4:])
                fp = self.download_dir / Path(fname).name
                if fp.is_file():
                    size = fp.stat().st_size
                    resp_head = (
                        f"HTTP/1.1 200 OK\r\n"
                        f"Content-Type: application/octet-stream\r\n"
                        f"Content-Disposition: attachment; filename=\"{urllib.parse.quote(fp.name)}\"\r\n"
                        f"Content-Length: {size}\r\nConnection: close\r\n\r\n"
                    ).encode("utf-8")
                    writer.write(resp_head)
                    await writer.drain()
                    with open(fp, "rb") as f:
                        while True:
                            chunk = f.read(BUFFER_SIZE)
                            if not chunk:
                                break
                            writer.write(chunk)
                            await writer.drain()
                else:
                    writer.write(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
                writer.close()
                return

            if method == "POST" and raw_path == "/upload":
                content_len = int(headers.get("content-length", "0"))
                ctype = headers.get("content-type", "")
                if "boundary=" in ctype and 0 < content_len <= 500 * 1024 * 1024:
                    boundary = ctype.split("boundary=", 1)[1].strip().encode("utf-8")
                    body = await reader.readexactly(content_len)
                    marker = b"--" + boundary
                    for part in body.split(marker):
                        if b"filename=\"" in part and b"\r\n\r\n" in part:
                            p_head, p_data = part.split(b"\r\n\r\n", 1)
                            if p_data.endswith(b"\r\n"):
                                p_data = p_data[:-2]
                            m = re.search(rb'filename="([^"]+)"', p_head)
                            if m:
                                up_name = Path(m.group(1).decode("utf-8", errors="replace")).name
                                if up_name:
                                    save_p = self._safe_save_path(self.download_dir, up_name)
                                    save_p.write_bytes(p_data)
                                    self.emit("file_received", sender=f"WebDrop ({client_ip})", ip=client_ip, filename=save_p.name, path=str(save_p), size=len(p_data), sha="WEBDROP")
                                    self.emit("log", msg=f"Web Drop: получен {save_p.name} от {client_ip}")
                writer.write(b"HTTP/1.1 303 See Other\r\nLocation: /\r\nContent-Length: 0\r\n\r\n")
                await writer.drain()
                writer.close()
                return

            # Главная страница Web Drop в стиле World
            files_html = ""
            for p in sorted(self.download_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
                if p.is_file() and not p.name.startswith("."):
                    safe_n = html.escape(p.name)
                    url_n = urllib.parse.quote(p.name)
                    files_html += f'<li><a href="/dl/{url_n}">{safe_n}</a> <span>({format_bytes(p.stat().st_size)})</span></li>'

            page_html = f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>World Web Drop — {html.escape(self.device_name)}</title>
<style>
body{{background:#11141B;color:#F1F5F9;font-family:system-ui,sans-serif;max-width:560px;margin:24px auto;padding:0 16px}}
.card{{background:#1A1F2B;border:1px solid #283042;border-radius:16px;padding:18px;margin-bottom:16px}}
h2{{margin:0 0 8px;color:#7DD3FC}} p{{color:#94A3B8;font-size:14px}}
input[type=file]{{width:100%;margin:12px 0;color:#F1F5F9}}
button{{background:#6EE7B7;color:#0F172A;border:none;border-radius:12px;padding:12px 18px;font-weight:700;width:100%;font-size:15px;cursor:pointer}}
ul{{list-style:none;padding:0;margin:0}} li{{padding:10px 0;border-bottom:1px solid #283042;display:flex;justify-content:space-between}}
a{{color:#7DD3FC;text-decoration:none;word-break:break-all}} span{{color:#94A3B8;font-size:12px;margin-left:8px;white-space:nowrap}}
</style></head><body>
<div class="card"><h2>World Web Drop</h2><p>Устройство: {html.escape(self.device_name)} ({self.local_ip}) • Только LAN</p>
<form method="post" action="/upload" enctype="multipart/form-data">
<input type="file" name="file" multiple required><button type="submit">Отправить файлы на {html.escape(self.device_name)}</button>
</form></div>
<div class="card"><h2>Доступные файлы</h2><ul>{files_html or '<li><span style="color:#94A3B8">Папка пока пуста</span></li>'}</ul></div>
</body></html>""".encode("utf-8")

            resp = (
                f"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\n"
                f"Content-Length: {len(page_html)}\r\nConnection: close\r\n\r\n"
            ).encode("utf-8") + page_html
            writer.write(resp)
            await writer.drain()
            writer.close()
        except Exception:
            try:
                writer.close()
            except Exception:
                pass"""
World — Единое сетевое ядро (Strict RFC1918 LAN Only)
Работает одинаково на Windows и Android без внешних зависимостей.
Протокол: UDP 45454 (обнаружение), TCP 45455 (передача файлов и текста, SHA-256).
"""

import hashlib
import ipaddress
import json
import os
import platform
import socket
import struct
import threading
import time
from pathlib import Path
from typing import Callable, Dict, Optional

DISCOVERY_PORT = 45454
TRANSFER_PORT = 45455
BUFFER_SIZE = 65536
MAGIC_HEADER = b"WORLD_LAN_V1"


def is_private_lan_ip(ip_str: str) -> bool:
    """Строгая проверка RFC1918: разрешены только частные локальные IPv4-адреса."""
    try:
        ip = ipaddress.ip_address(ip_str.strip())
        if ip.version != 4:
            return False
        if ip.is_loopback or ip.is_unspecified or ip.is_multicast or ip.is_link_local:
            return False
        return ip.is_private
    except ValueError:
        return False


def get_local_lan_ip() -> str:
    """Определяет основной локальный IP интерфейса без выхода в интернет."""
    candidates = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if is_private_lan_ip(ip) and ip not in candidates:
                candidates.append(ip)
    except Exception:
        pass

    for probe in ("192.168.1.255", "10.255.255.255", "172.16.0.1"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect((probe, 9))
            ip = s.getsockname()[0]
            s.close()
            if is_private_lan_ip(ip) and ip not in candidates:
                candidates.insert(0, ip)
                break
        except Exception:
            pass

    if not candidates:
        return "127.0.0.1"

    def _priority(ip: str) -> int:
        if ip.startswith("192.168.56.") or ip.startswith("172."):
            return 2
        if ip.startswith("192.168.") or ip.startswith("10."):
            return 0
        return 1

    candidates.sort(key=_priority)
    return candidates[0]


def get_broadcast_address(local_ip: str) -> str:
    if not is_private_lan_ip(local_ip):
        return "255.255.255.255"
    parts = local_ip.split(".")
    return f"{parts[0]}.{parts[1]}.{parts[2]}.255"


def resolve_download_dir(is_android: bool = False) -> Path:
    """Подбирает доступную для записи папку входящих файлов на Windows и Android."""
    candidates = []
    if is_android:
        candidates.append(Path("/storage/emulated/0/Download/World"))
        app_storage = os.environ.get("FLET_APP_STORAGE_DATA")
        if app_storage:
            candidates.append(Path(app_storage) / "WorldDownloads")
    candidates.append(Path.home() / "Downloads" / "World")
    candidates.append(Path.cwd() / "WorldDownloads")

    for path in candidates:
        try:
            path.mkdir(parents=True, exist_ok=True)
            test_file = path / ".write_test"
            test_file.write_text("ok", encoding="utf-8")
            test_file.unlink(missing_ok=True)
            return path
        except Exception:
            continue
    return Path.cwd()


def format_bytes(size: int) -> str:
    value = float(size)
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if value < 1024.0:
            return f"{int(value)} {unit}" if unit == "Б" else f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} ТБ"


class WorldLanNode:
    def __init__(
        self,
        device_name: Optional[str] = None,
        os_tag: str = "WIN",
        download_dir: Optional[Path] = None,
        on_event: Optional[Callable[[str, dict], None]] = None,
    ):
        self.device_name = device_name or platform.node() or "World-Node"
        self.os_tag = os_tag
        self.local_ip = get_local_lan_ip()
        self.download_dir = download_dir or resolve_download_dir(is_android=(os_tag == "ANDROID"))
        self.on_event = on_event

        self.peers: Dict[str, dict] = {}
        self.manual_peers: Dict[str, dict] = {}
        self._running = False
        self._lock = threading.Lock()
        self._udp_sock: Optional[socket.socket] = None
        self._tcp_srv: Optional[socket.socket] = None

    def _emit(self, event_type: str, payload: dict):
        if self.on_event:
            self.on_event(event_type, payload)

    def log(self, msg: str):
        self._emit("log", {"msg": msg})

    def start(self):
        if self._running:
            return
        self._running = True
        self.local_ip = get_local_lan_ip()
        threading.Thread(target=self._udp_listener, daemon=True).start()
        threading.Thread(target=self._udp_broadcaster, daemon=True).start()
        threading.Thread(target=self._tcp_server, daemon=True).start()
        self.log(f"[NET] Узел запущен: {self.device_name} ({self.local_ip}) • Только LAN")

    def stop(self):
        self._running = False
        for sock in (self._udp_sock, self._tcp_srv):
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass

    def scan_now(self):
        self.local_ip = get_local_lan_ip()
        threading.Thread(target=self._send_beacon, daemon=True).start()

    def get_merged_peers(self) -> Dict[str, dict]:
        with self._lock:
            return self._get_merged_peers_locked()

    def _get_merged_peers_locked(self) -> Dict[str, dict]:
        merged = dict(self.manual_peers)
        for ip, info in self.peers.items():
            entry = dict(info)
            entry["manual"] = ip in self.manual_peers
            merged[ip] = entry
        return merged

    def add_manual_peer(self, ip: str, label: str = "Устройство (вручную)", silent: bool = False) -> bool:
        ip = ip.strip()
        if not is_private_lan_ip(ip):
            if not silent:
                self.log(f"[BLOCK] Отклонён внешний или неверный IP: {ip}")
            return False
        if ip == self.local_ip:
            if not silent:
                self.log("[INFO] Нельзя добавить собственный IP-адрес")
            return False
        with self._lock:
            self.manual_peers[ip] = {
                "name": label,
                "os": "MANUAL",
                "ip": ip,
                "port": TRANSFER_PORT,
                "last_seen": time.time(),
                "manual": True,
            }
            merged = self._get_merged_peers_locked()
        if not silent:
            self.log(f"[LAN] Добавлен узел вручную: {ip}")
        threading.Thread(target=self._send_beacon, args=(ip,), daemon=True).start()
        self._emit("peers", {"peers": merged})
        return True

    def remove_manual_peer(self, ip: str):
        with self._lock:
            self.manual_peers.pop(ip, None)
            merged = self._get_merged_peers_locked()
        self.log(f"[LAN] Удалён ручной узел: {ip}")
        self._emit("peers", {"peers": merged})

    def _send_beacon(self, unicast_ip: Optional[str] = None):
        if not is_private_lan_ip(self.local_ip):
            return
        payload = json.dumps({
            "magic": "WORLD_DISCOVERY",
            "name": self.device_name,
            "os": self.os_tag,
            "ip": self.local_ip,
            "port": TRANSFER_PORT,
        }).encode("utf-8")

        targets = [unicast_ip] if unicast_ip else [get_broadcast_address(self.local_ip)]
        if not unicast_ip:
            with self._lock:
                for mip in self.manual_peers:
                    if mip not in targets:
                        targets.append(mip)

        for target in targets:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.settimeout(1.0)
                sock.sendto(payload, (target, DISCOVERY_PORT))
                sock.close()
            except Exception:
                pass

    def _udp_broadcaster(self):
        while self._running:
            self._send_beacon()
            now = time.time()
            changed = False
            with self._lock:
                stale = [ip for ip, info in self.peers.items() if now - info["last_seen"] > 8.0]
                for ip in stale:
                    del self.peers[ip]
                    changed = True
                merged = self._get_merged_peers_locked() if changed else None
            if changed and merged is not None:
                self._emit("peers", {"peers": merged})
            time.sleep(2.0)

    def _udp_listener(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", DISCOVERY_PORT))
        except Exception as e:
            self.log(f"[ERR] Ошибка UDP порта {DISCOVERY_PORT}: {e}")
            return
        sock.settimeout(1.0)
        self._udp_sock = sock

        while self._running:
            try:
                data, addr = sock.recvfrom(4096)
                sender_ip = addr[0]
                if not is_private_lan_ip(sender_ip) or sender_ip == self.local_ip:
                    continue
                msg = json.loads(data.decode("utf-8"))
                if msg.get("magic") != "WORLD_DISCOVERY":
                    continue
                with self._lock:
                    is_new = sender_ip not in self.peers
                    self.peers[sender_ip] = {
                        "name": msg.get("name", "Device"),
                        "os": msg.get("os", "LAN"),
                        "ip": sender_ip,
                        "port": int(msg.get("port", TRANSFER_PORT)),
                        "last_seen": time.time(),
                        "manual": sender_ip in self.manual_peers,
                    }
                    merged = self._get_merged_peers_locked()
                if is_new:
                    self.log(f"[LAN] Обнаружено устройство: {msg.get('name')} ({sender_ip})")
                self._emit("peers", {"peers": merged})
            except socket.timeout:
                continue
            except Exception:
                continue
        try:
            sock.close()
        except Exception:
            pass

    def _tcp_server(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            srv.bind(("0.0.0.0", TRANSFER_PORT))
            srv.listen(8)
        except Exception as e:
            self.log(f"[ERR] Ошибка TCP сервера {TRANSFER_PORT}: {e}")
            return
        srv.settimeout(1.0)
        self._tcp_srv = srv

        while self._running:
            try:
                conn, addr = srv.accept()
                client_ip = addr[0]
                if not is_private_lan_ip(client_ip):
                    self.log(f"[BLOCK] Отклонено внешнее подключение: {client_ip}")
                    conn.close()
                    continue
                threading.Thread(target=self._handle_client, args=(conn, client_ip), daemon=True).start()
            except socket.timeout:
                continue
            except Exception:
                continue
        try:
            srv.close()
        except Exception:
            pass

    def _recv_exact(self, conn: socket.socket, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = conn.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("Соединение разорвано")
            buf.extend(chunk)
        return bytes(buf)

    def _handle_client(self, conn: socket.socket, client_ip: str):
        try:
            conn.settimeout(20.0)
            magic = self._recv_exact(conn, len(MAGIC_HEADER))
            if magic != MAGIC_HEADER:
                return
            meta_len = struct.unpack("!I", self._recv_exact(conn, 4))[0]
            if meta_len <= 0 or meta_len > 1024 * 1024:
                return
            meta = json.loads(self._recv_exact(conn, meta_len).decode("utf-8"))
            msg_type = meta.get("type")
            sender_name = meta.get("sender", client_ip)

            if msg_type == "TEXT":
                text_bytes = self._recv_exact(conn, int(meta["size"]))
                text = text_bytes.decode("utf-8")
                conn.sendall(b"OK")
                self.log(f"[CLIPBOARD] Текст от {sender_name}")
                self._emit("text_received", {"sender": sender_name, "text": text})

            elif msg_type == "FILE":
                filename = os.path.basename(meta["filename"])
                total_size = int(meta["size"])
                expected_sha = meta.get("sha256", "")

                self.download_dir.mkdir(parents=True, exist_ok=True)
                save_path = self.download_dir / filename
                counter = 1
                while save_path.exists():
                    stem = Path(filename).stem
                    suffix = Path(filename).suffix
                    save_path = self.download_dir / f"{stem}_{counter}{suffix}"
                    counter += 1

                hasher = hashlib.sha256()
                received = 0
                last_pct = -1
                with open(save_path, "wb") as f:
                    while received < total_size:
                        to_read = min(BUFFER_SIZE, total_size - received)
                        chunk = conn.recv(to_read)
                        if not chunk:
                            break
                        f.write(chunk)
                        hasher.update(chunk)
                        received += len(chunk)
                        if total_size > 0:
                            pct = int((received * 100) / total_size)
                            if pct != last_pct:
                                last_pct = pct
                                self._emit("progress", {"filename": filename, "ratio": received / total_size, "pct": pct})

                actual_sha = hasher.hexdigest()
                if expected_sha and actual_sha != expected_sha:
                    conn.sendall(b"HASH_ERR")
                    self.log(f"[ERR] Ошибка контрольной суммы: {filename}")
                else:
                    conn.sendall(b"OK")
                    self.log(f"[FILE] Получен: {save_path.name} ({format_bytes(total_size)}) от {sender_name}")
                    self._emit("file_received", {
                        "sender": sender_name,
                        "path": str(save_path),
                        "filename": save_path.name,
                        "size": total_size,
                        "sha": actual_sha[:12],
                    })
        except Exception as e:
            self.log(f"[ERR] Ошибка приёма данных: {e}")
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def send_text(self, target_ip: str, text: str) -> bool:
        if not is_private_lan_ip(target_ip):
            self.log(f"[BLOCK] Заблокирована отправка в интернет: {target_ip}")
            return False
        data = text.encode("utf-8")
        meta = json.dumps({
            "type": "TEXT",
            "sender": self.device_name,
            "size": len(data),
        }).encode("utf-8")

        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(6.0)
            sock.connect((target_ip, TRANSFER_PORT))
            sock.sendall(MAGIC_HEADER + struct.pack("!I", len(meta)) + meta + data)
            ack = sock.recv(16)
            sock.close()
            if ack == b"OK":
                self.log(f"[CLIPBOARD] Текст отправлен на {target_ip}")
                return True
        except Exception as e:
            self.log(f"[ERR] Не удалось отправить текст ({target_ip}): {e}")
        return False

    def send_file(self, target_ip: str, file_path: str) -> bool:
        if not is_private_lan_ip(target_ip):
            self.log(f"[BLOCK] Заблокирована отправка файла в интернет: {target_ip}")
            return False
        path = Path(file_path)
        if not path.is_file():
            self.log(f"[ERR] Файл недоступен: {file_path}")
            return False

        total_size = path.stat().st_size
        hasher = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(BUFFER_SIZE):
                hasher.update(chunk)
        sha256_hex = hasher.hexdigest()

        meta = json.dumps({
            "type": "FILE",
            "sender": self.device_name,
            "filename": path.name,
            "size": total_size,
            "sha256": sha256_hex,
        }).encode("utf-8")

        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(12.0)
            sock.connect((target_ip, TRANSFER_PORT))
            sock.sendall(MAGIC_HEADER + struct.pack("!I", len(meta)) + meta)

            sent = 0
            last_pct = -1
            with open(path, "rb") as f:
                while chunk := f.read(BUFFER_SIZE):
                    sock.sendall(chunk)
                    sent += len(chunk)
                    if total_size > 0:
                        pct = int((sent * 100) / total_size)
                        if pct != last_pct:
                            last_pct = pct
                            self._emit("progress", {"filename": path.name, "ratio": sent / total_size, "pct": pct})

            ack = sock.recv(16)
            sock.close()
            if ack == b"OK":
                self.log(f"[FILE] Файл {path.name} ({format_bytes(total_size)}) доставлен на {target_ip}")
                return True
            self.log(f"[ERR] Ошибка подтверждения {path.name}: {ack!r}")
        except Exception as e:
            self.log(f"[ERR] Ошибка передачи файла ({target_ip}): {e}")
        return False
