"""
World v3.5.0 — Локальное сетевое ядро (LAN Only, RFC1918)
Включает:
- Автообнаружение устройств по UDP 45454 и передачу файлов/текста по TCP 45455
- Быстрый UDP-канал (WORLD_INPUT) для мультитач-тачпада, скролла, зума и жестов Windows
- Детальный мониторинг системы (CPU по ядрам, RAM, диск, сеть, процессы) и остановку процессов
- Локальный Web Drop сервер (HTTP :45456) для обмена с браузерами без установки ПО
- Удалённый пульт управления Windows (громкость, медиа, сон/выключение, клавиатура)
- Wake-on-LAN (Magic Packet), LAN Cloud и удалённый проводник по папке ПК
"""

import asyncio
import csv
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

_MOUSE_REM = {"x": 0.0, "y": 0.0}
_EXTENDED_VKS = {0x5B, 0x25, 0x27, 0xA6, 0xA7}
_NET_STATE = {"ts": 0.0, "rx": 0, "tx": 0}
_PROTECTED_PROCS = {
    "system",
    "system idle process",
    "registry",
    "memory compression",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "svchost.exe",
    "winlogon.exe",
    "dwm.exe",
    "world.exe",
}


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
    val = float(max(0, num_bytes))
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
    """Возвращает базовую загрузку CPU и RAM на ПК (через psutil или Windows API)."""
    cpu_pct = 0
    ram_pct = 0
    try:
        import psutil  # type: ignore
        cpu_pct = int(round(psutil.cpu_percent(interval=None)))
        ram_pct = int(round(psutil.virtual_memory().percent))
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


def get_pc_telemetry_detailed(sort_by: str = "cpu", search: str = "", limit: int = 40) -> dict:
    """Возвращает подробную нагрузку системы (CPU по ядрам, RAM, диск, сеть, процессы)."""
    result = {
        "cpu": 0.0,
        "cpu_cores": [],
        "cpu_freq_mhz": 0,
        "ram": 0.0,
        "ram_used_gb": 0.0,
        "ram_total_gb": 0.0,
        "disk_pct": 0.0,
        "disk_free_gb": 0.0,
        "net_rx_bps": 0,
        "net_tx_bps": 0,
        "uptime_sec": 0,
        "proc_count": 0,
        "processes": [],
    }
    search_low = (search or "").strip().lower()
    limit = max(5, min(int(limit or 40), 80))

    try:
        import psutil  # type: ignore

        cores = [round(float(v), 1) for v in psutil.cpu_percent(interval=None, percpu=True)]
        result["cpu_cores"] = cores
        result["cpu"] = round(sum(cores) / len(cores), 1) if cores else round(float(psutil.cpu_percent(interval=None)), 1)

        try:
            freq = psutil.cpu_freq()
            if freq and freq.current:
                result["cpu_freq_mhz"] = int(freq.current)
        except Exception:
            pass

        vm = psutil.virtual_memory()
        result["ram"] = round(float(vm.percent), 1)
        result["ram_used_gb"] = round((vm.total - vm.available) / (1024 ** 3), 2)
        result["ram_total_gb"] = round(vm.total / (1024 ** 3), 1)

        try:
            root_path = "C:\\" if os.name == "nt" else "/"
            du = psutil.disk_usage(root_path)
            result["disk_pct"] = round(float(du.percent), 1)
            result["disk_free_gb"] = round(du.free / (1024 ** 3), 1)
        except Exception:
            pass

        try:
            net = psutil.net_io_counters()
            now = time.monotonic()
            if net:
                prev_ts = _NET_STATE["ts"]
                if prev_ts > 0.0 and now > prev_ts:
                    dt = now - prev_ts
                    result["net_rx_bps"] = max(0, int((net.bytes_recv - _NET_STATE["rx"]) / dt))
                    result["net_tx_bps"] = max(0, int((net.bytes_sent - _NET_STATE["tx"]) / dt))
                _NET_STATE["ts"] = now
                _NET_STATE["rx"] = net.bytes_recv
                _NET_STATE["tx"] = net.bytes_sent
        except Exception:
            pass

        try:
            result["uptime_sec"] = max(0, int(time.time() - psutil.boot_time()))
        except Exception:
            pass

        logical_cpus = max(1, psutil.cpu_count(logical=True) or 1)
        procs: List[dict] = []
        total_count = 0

        for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info", "status"]):
            try:
                info = p.info
                pid = int(info.get("pid") or 0)
                if pid <= 0:
                    continue
                total_count += 1
                name = str(info.get("name") or f"PID {pid}")
                if search_low and search_low not in name.lower() and search_low not in str(pid):
                    continue
                raw_cpu = float(info.get("cpu_percent") or 0.0)
                norm_cpu = round(min(100.0, raw_cpu / logical_cpus), 1)
                mem = info.get("memory_info")
                ram_mb = round((mem.rss / (1024 * 1024)), 1) if mem else 0.0
                protected = (pid <= 4) or (pid == os.getpid()) or (name.lower() in _PROTECTED_PROCS)
                procs.append({
                    "pid": pid,
                    "name": name,
                    "cpu": norm_cpu,
                    "ram_mb": ram_mb,
                    "protected": protected,
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
            except Exception:
                continue

        if sort_by == "ram":
            procs.sort(key=lambda x: (x["ram_mb"], x["cpu"]), reverse=True)
        elif sort_by == "name":
            procs.sort(key=lambda x: x["name"].lower())
        else:
            procs.sort(key=lambda x: (x["cpu"], x["ram_mb"]), reverse=True)

        result["proc_count"] = total_count
        result["processes"] = procs[:limit]
        return result
    except Exception:
        pass

    # Резервный режим без psutil (только Windows)
    basic = get_pc_telemetry()
    result["cpu"] = float(basic["cpu"])
    result["ram"] = float(basic["ram"])
    if os.name == "nt":
        try:
            out = subprocess.check_output(
                ["tasklist", "/FO", "CSV", "/NH"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=2.0,
            )
            procs = []
            for row in csv.reader(out.splitlines()):
                if len(row) < 5:
                    continue
                name = row[0]
                try:
                    pid = int(row[1])
                except ValueError:
                    continue
                mem_digits = re.sub(r"[^\d]", "", row[4])
                ram_mb = round(int(mem_digits) / 1024.0, 1) if mem_digits else 0.0
                if search_low and search_low not in name.lower() and search_low not in str(pid):
                    continue
                protected = (pid <= 4) or (pid == os.getpid()) or (name.lower() in _PROTECTED_PROCS)
                procs.append({"pid": pid, "name": name, "cpu": 0.0, "ram_mb": ram_mb, "protected": protected})
            procs.sort(key=lambda x: x["ram_mb"], reverse=True)
            result["proc_count"] = len(procs)
            result["processes"] = procs[:limit]
        except Exception:
            pass
    return result


def kill_windows_process(pid: int, force: bool = True) -> Tuple[bool, str]:
    """Безопасно останавливает процесс по PID (с защитой системных процессов Windows и World)."""
    if os.name != "nt":
        return False, "Доступно только на Windows"
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False, "Некорректный PID"

    if pid <= 4 or pid == os.getpid():
        return False, "Системный или текущий процесс защищён"

    try:
        import psutil  # type: ignore

        proc = psutil.Process(pid)
        pname = proc.name()
        if pname.lower() in _PROTECTED_PROCS:
            return False, f"Системный процесс {pname} защищён"
        if force:
            proc.kill()
        else:
            proc.terminate()
            try:
                proc.wait(timeout=0.6)
            except psutil.TimeoutExpired:
                proc.kill()
        return True, f"Остановлен: {pname} (PID {pid})"
    except ImportError:
        pass
    except Exception as ex:
        err_name = type(ex).__name__
        if err_name == "NoSuchProcess":
            return True, f"Процесс PID {pid} уже завершён"
        if err_name == "AccessDenied":
            return False, "Нет прав (запустите World.exe от имени администратора)"
        return False, f"Ошибка остановки: {ex}"

    try:
        cmd = ["taskkill", "/PID", str(pid)] + (["/F"] if force else [])
        cp = subprocess.run(cmd, capture_output=True, text=True, timeout=3.0)
        if cp.returncode == 0:
            return True, f"Процесс PID {pid} остановлен"
        return False, "Не удалось остановить (возможно, нужны права администратора)"
    except Exception as ex:
        return False, str(ex)


def _press_combo(user32, keys: List[int]):
    """Нажимает и отпускает комбинацию клавиш Windows (для жестов 3 и 4 пальцами)."""
    for vk in keys:
        flags = 0x0001 if vk in _EXTENDED_VKS else 0
        user32.keybd_event(vk, 0, flags, 0)
        time.sleep(0.01)
    time.sleep(0.02)
    for vk in reversed(keys):
        flags = (0x0001 if vk in _EXTENDED_VKS else 0) | 0x0002
        user32.keybd_event(vk, 0, flags, 0)
        time.sleep(0.01)


def execute_windows_remote_action(action: str, data: dict) -> Tuple[bool, str]:
    """Выполняет команды пульта, тачпада и мультитач-жестов на Windows через ctypes."""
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
    GESTURE_COMBOS = {
        "gesture_task_view": [0x5B, 0x09],            # Win + Tab
        "gesture_desktop": [0x5B, 0x44],              # Win + D
        "gesture_alt_tab": [0x12, 0x09],              # Alt + Tab
        "gesture_alt_shift_tab": [0x12, 0x10, 0x09],  # Alt + Shift + Tab
        "gesture_desk_prev": [0x5B, 0x11, 0x25],      # Win + Ctrl + Left
        "gesture_desk_next": [0x5B, 0x11, 0x27],      # Win + Ctrl + Right
        "gesture_notifications": [0x5B, 0x4E],        # Win + N
        "gesture_back": [0xA6],                       # Browser Back
        "gesture_forward": [0xA7],                    # Browser Forward
    }

    try:
        if action in VK_MAP:
            vk = VK_MAP[action]
            user32.keybd_event(vk, 0, 0, 0)
            user32.keybd_event(vk, 0, 2, 0)
            return True, f"Команда {action} выполнена"

        if action in GESTURE_COMBOS:
            _press_combo(user32, GESTURE_COMBOS[action])
            return True, ""

        if action == "mouse_move":
            raw_x = float(data.get("dx", 0.0))
            raw_y = float(data.get("dy", 0.0))
            sens = float(data.get("sens", 2.2))
            speed = (raw_x * raw_x + raw_y * raw_y) ** 0.5
            accel = 1.0 + min(speed / 18.0, 1.8)
            fx = raw_x * sens * accel + _MOUSE_REM["x"]
            fy = raw_y * sens * accel + _MOUSE_REM["y"]
            ix = int(fx)
            iy = int(fy)
            _MOUSE_REM["x"] = fx - ix
            _MOUSE_REM["y"] = fy - iy
            if ix != 0 or iy != 0:
                user32.mouse_event(
                    ctypes.c_ulong(0x0001),
                    ctypes.c_long(ix),
                    ctypes.c_long(iy),
                    ctypes.c_long(0),
                    ctypes.c_size_t(0),
                )
            return True, ""

        if action == "mouse_scroll":
            dy = float(data.get("dy", 0.0))
            wheel = int(dy * 5.0)
            if wheel != 0:
                user32.mouse_event(
                    ctypes.c_ulong(0x0800),
                    ctypes.c_long(0),
                    ctypes.c_long(0),
                    ctypes.c_long(wheel),
                    ctypes.c_size_t(0),
                )
            return True, ""

        if action == "mouse_hscroll":
            dx = float(data.get("dx", 0.0))
            hwheel = int(-dx * 5.0)
            if hwheel != 0:
                user32.mouse_event(
                    ctypes.c_ulong(0x01000),
                    ctypes.c_long(0),
                    ctypes.c_long(0),
                    ctypes.c_long(hwheel),
                    ctypes.c_size_t(0),
                )
            return True, ""

        if action == "mouse_zoom":
            delta = int(data.get("delta", 1))
            wheel = 120 if delta > 0 else -120
            user32.keybd_event(0x11, 0, 0, 0)
            try:
                user32.mouse_event(
                    ctypes.c_ulong(0x0800),
                    ctypes.c_long(0),
                    ctypes.c_long(0),
                    ctypes.c_long(wheel),
                    ctypes.c_size_t(0),
                )
            finally:
                user32.keybd_event(0x11, 0, 0x0002, 0)
            return True, ""

        if action == "mouse_down":
            btn = data.get("button", "left")
            flag = 0x0008 if btn == "right" else (0x0020 if btn == "middle" else 0x0002)
            user32.mouse_event(ctypes.c_ulong(flag), ctypes.c_long(0), ctypes.c_long(0), ctypes.c_long(0), ctypes.c_size_t(0))
            return True, ""

        if action == "mouse_up":
            btn = data.get("button", "left")
            flag = 0x0010 if btn == "right" else (0x0040 if btn == "middle" else 0x0004)
            user32.mouse_event(ctypes.c_ulong(flag), ctypes.c_long(0), ctypes.c_long(0), ctypes.c_long(0), ctypes.c_size_t(0))
            return True, ""

        if action == "mouse_click":
            btn = data.get("button", "left")
            count = int(data.get("count", 1))
            if btn == "right":
                down_f, up_f = 0x0008, 0x0010
            elif btn == "middle":
                down_f, up_f = 0x0020, 0x0040
            else:
                down_f, up_f = 0x0002, 0x0004
            for _ in range(max(1, min(count, 2))):
                user32.mouse_event(ctypes.c_ulong(down_f), ctypes.c_long(0), ctypes.c_long(0), ctypes.c_long(0), ctypes.c_size_t(0))
                user32.mouse_event(ctypes.c_ulong(up_f), ctypes.c_long(0), ctypes.c_long(0), ctypes.c_long(0), ctypes.c_size_t(0))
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


def _recv_json_fast(sock: socket.socket, max_len: int = 262144) -> str:
    """Быстрое чтение JSON-ответа команды чанками (для частых опросов списка процессов)."""
    buf = bytearray()
    while len(buf) < max_len:
        chunk = sock.recv(16384)
        if not chunk:
            break
        nl = chunk.find(b"\n")
        if nl != -1:
            buf.extend(chunk[:nl])
            break
        buf.extend(chunk)
    return buf.decode("utf-8", errors="replace").strip()


class WorldLanNode:
    """Сетевой узел World v3.5.0: LAN Discovery, Fast UDP Input, System Monitor, File/Text TCP, Web Drop и LAN Cloud."""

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
        all_ips = get_all_lan_ips()
        self._local_ips = set(all_ips)
        self.local_ip = all_ips[0]

        self._udp_input_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._udp_input_sock.setblocking(False)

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
        self.refresh_local_ip()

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
        all_ips = get_all_lan_ips()
        self._local_ips = set(all_ips)
        self.local_ip = all_ips[0]
        return self.local_ip

    def scan_now(self):
        self.refresh_local_ip()
        threading.Thread(target=self._send_beacon, daemon=True).start()

    def send_fast_input(self, target_ip: str, action: str, **kwargs):
        """Отправляет координаты тачпада, прокрутки, зума и жестов мгновенным UDP-пакетом."""
        if not is_private_lan_ip(target_ip):
            return
        payload = json.dumps({
            "magic": "WORLD_INPUT",
            "action": action,
            **kwargs,
        }).encode("utf-8")
        try:
            self._udp_input_sock.sendto(payload, (target_ip, DISCOVERY_PORT))
        except Exception:
            pass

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
        self._local_ips = set(all_ips)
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
                if not is_private_lan_ip(sender_ip) or sender_ip in self._local_ips:
                    continue
                msg = json.loads(data.decode("utf-8", errors="ignore"))
                magic = msg.get("magic")
                if magic == "WORLD_INPUT":
                    execute_windows_remote_action(str(msg.get("action") or ""), msg)
                    continue
                if magic != "WORLD_DISCOVERY":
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
                elif action == "sys_monitor":
                    res = {
                        "ok": True,
                        **get_pc_telemetry_detailed(
                            sort_by=str(meta.get("sort_by") or "cpu"),
                            search=str(meta.get("search") or ""),
                            limit=int(meta.get("limit") or 40),
                        ),
                    }
                    conn.sendall((json.dumps(res) + "\n").encode("utf-8"))
                elif action == "kill_process":
                    ok, info = kill_windows_process(
                        pid=int(meta.get("pid") or 0),
                        force=bool(meta.get("force", True)),
                    )
                    conn.sendall((json.dumps({"ok": ok, "msg": info}) + "\n").encode("utf-8"))
                    self.emit("log", msg=f"Диспетчер ({sender_name}): {info}")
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
            sock.settimeout(2.5)
            sock.connect((target_ip, TRANSFER_PORT))
            sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            resp = _recv_json_fast(sock)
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
                pass
