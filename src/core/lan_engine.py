"""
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
