"""
World v3.3.0 — Единое кроссплатформенное приложение на Python (Flet 1.x)
Автор и издатель: Tural
Один исходный код для Windows (.exe) и Android (.apk).
"""

import asyncio
import datetime
import json
import os
import re
import sys
import time
from pathlib import Path

import flet as ft

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from core.lan_engine import (
    WEB_DROP_PORT,
    WorldLanNode,
    format_bytes,
    get_broadcast_address,
    get_pc_telemetry,
    is_private_lan_ip,
    resolve_download_dir,
    send_wake_on_lan,
)

AUTHOR_NAME = "Tural"
APP_VERSION = "3.3.0"
PREFS_MANUAL_KEY = "world_manual_ips_v3"
PREFS_MACS_KEY = "world_saved_macs_v3"

BG_MAIN = "#11141B"
BG_CARD = "#1A1F2B"
BG_ELEVATED = "#222836"
BG_PEER_ACTIVE = "#1D3549"
BG_LAN_PILL = "#142925"
BORDER_LAN_PILL = "#1E463B"
BORDER_SUBTLE = "#283042"

TEXT_MAIN = "#F1F5F9"
TEXT_MUTED = "#94A3B8"
TEXT_DARK = "#0F172A"

ACCENT_BLUE = "#7DD3FC"
ACCENT_MINT = "#6EE7B7"
ACCENT_CORAL = "#FDA4AF"
ACCENT_AMBER = "#FCD34D"


def soft_card(content: ft.Control, padding: int = 14) -> ft.Container:
    return ft.Container(
        content=content,
        bgcolor=BG_CARD,
        border=ft.Border.all(1, BORDER_SUBTLE),
        border_radius=16,
        padding=ft.Padding.all(padding),
    )


def build_qr_matrix(text: str) -> list[list[bool]]:
    size = 21
    grid = [[False] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def place_finder(r0: int, c0: int):
        for r in range(-1, 8):
            for c in range(-1, 8):
                rr, cc = r0 + r, c0 + c
                if 0 <= rr < size and 0 <= cc < size:
                    reserved[rr][cc] = True
                    in_outer = 0 <= r <= 6 and 0 <= c <= 6 and (r in (0, 6) or c in (0, 6))
                    in_inner = 2 <= r <= 4 and 2 <= c <= 4
                    grid[rr][cc] = in_outer or in_inner

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    for i in range(8, size - 8):
        reserved[6][i] = reserved[i][6] = True
        grid[6][i] = grid[i][6] = (i % 2 == 0)

    bits = []
    for b in text.encode("utf-8"):
        for shift in range(7, -1, -1):
            bits.append(bool((b >> shift) & 1))
    if not bits:
        bits = [True, False]

    idx = 0
    for r in range(size):
        for c in range(size):
            if not reserved[r][c]:
                grid[r][c] = bits[idx % len(bits)] ^ ((r + c) % 3 == 0)
                idx += 1
    return grid


def make_qr_widget(url: str) -> ft.Container:
    matrix = build_qr_matrix(url)
    rows = []
    for row in matrix:
        cells = [
            ft.Container(width=5, height=5, bgcolor="#0F172A" if cell else "#F8FAFC")
            for cell in row
        ]
        rows.append(ft.Row(spacing=0, controls=cells))
    return ft.Container(
        content=ft.Column(spacing=0, controls=rows),
        bgcolor="#F8FAFC",
        padding=ft.Padding.all(8),
        border_radius=12,
    )


async def main(page: ft.Page):
    is_android = page.platform == ft.PagePlatform.ANDROID
    os_tag = "ANDROID" if is_android else "WIN"

    page.title = f"World v{APP_VERSION} — Локальный обмен данными"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = BG_MAIN
    page.padding = ft.Padding.all(0)
    page.scroll = ft.ScrollMode.AUTO

    if not is_android:
        page.window.width = 1220
        page.window.height = 760
        page.window.min_width = 900
        page.window.min_height = 620

    loop = asyncio.get_running_loop()
    event_queue: asyncio.Queue = asyncio.Queue()

    def enqueue_event(event_type: str, payload: dict):
        loop.call_soon_threadsafe(event_queue.put_nowait, (event_type, payload))

    download_dir = resolve_download_dir(is_android=is_android)
    node = WorldLanNode(
        os_tag=os_tag,
        download_dir=download_dir,
        on_event=enqueue_event,
    )

    state = {
        "peers": {},
        "selected_ip": "",
        "logs": [],
        "feed": [],
        "mobile_tab": "feed",
    }

    # ── СТАТУС-БАННЕР ────────────────────────────────────────────────────────

    status_text = ft.Text("", size=12, weight=ft.FontWeight.W_600, color=ACCENT_MINT)
    status_bar = ft.Container(
        content=status_text,
        bgcolor=BG_CARD,
        border=ft.Border.all(1, BORDER_SUBTLE),
        border_radius=12,
        padding=ft.Padding.symmetric(horizontal=14, vertical=8),
        visible=False,
    )
    banner_task_ref = {"task": None}

    async def show_status(msg: str, color: str = ACCENT_MINT, duration: float = 3.2):
        status_text.value = msg
        status_text.color = color
        status_bar.visible = True
        page.update()
        prev = banner_task_ref["task"]
        if prev and not prev.done():
            prev.cancel()

        async def _hide():
            try:
                await asyncio.sleep(duration)
                status_bar.visible = False
                page.update()
            except asyncio.CancelledError:
                pass

        banner_task_ref["task"] = asyncio.create_task(_hide())

    # ── ШАПКА ПРИЛОЖЕНИЯ ─────────────────────────────────────────────────────

    ip_badge_text = ft.Text(f"IP: {node.local_ip}", size=12, font_family="Consolas", color=TEXT_MAIN)

    async def on_copy_own_ip(_e):
        await ft.Clipboard().set(node.local_ip)
        await show_status(f"Ваш IP {node.local_ip} скопирован в буфер", ACCENT_BLUE)

    ip_badge = ft.Container(
        content=ip_badge_text,
        bgcolor=BG_ELEVATED,
        border=ft.Border.all(1, BORDER_SUBTLE),
        border_radius=10,
        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
        ink=True,
        on_click=on_copy_own_ip,
    )

    async def on_scan_click(_e):
        node.scan_now()
        ip_badge_text.value = f"IP: {node.local_ip}"
        web_drop_url_text.value = f"http://{node.local_ip}:{WEB_DROP_PORT}"
        await show_status("Поиск устройств в локальной сети...", ACCENT_BLUE)

    scan_btn = ft.Button(
        content="Поиск",
        icon=ft.Icons.REFRESH_ROUNDED,
        bgcolor=BG_ELEVATED,
        color=TEXT_MAIN,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
        on_click=on_scan_click,
    )

    async def on_toggle_cloud(e):
        node.lan_cloud_enabled = bool(e.control.value)
        await show_status(
            f"LAN Cloud ({node.sync_dir.name}): {'включён' if node.lan_cloud_enabled else 'выключен'}",
            ACCENT_MINT if node.lan_cloud_enabled else TEXT_MUTED,
        )

    cloud_switch = ft.Switch(
        label="Cloud",
        value=False,
        active_color=ACCENT_MINT,
        on_change=on_toggle_cloud,
    )

    lan_pill = ft.Container(
        content=ft.Text("● LAN", size=12, weight=ft.FontWeight.W_600, color=ACCENT_MINT),
        bgcolor=BG_LAN_PILL,
        border=ft.Border.all(1, BORDER_LAN_PILL),
        border_radius=10,
        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
    )

    header_card = soft_card(
        ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=True,
            controls=[
                ft.Row(
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(f"World v{APP_VERSION[:3]}", size=20, weight=ft.FontWeight.BOLD, color=ACCENT_BLUE),
                        ip_badge,
                        lan_pill,
                    ],
                ),
                ft.Row(
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[cloud_switch, scan_btn],
                ),
            ],
        ),
        padding=12,
    )

    # ── ЛЕВАЯ КОЛОНКА: УСТРОЙСТВА, WOL И WEB DROP ────────────────────────────

    peers_count_text = ft.Text("0", size=12, weight=ft.FontWeight.BOLD, color=ACCENT_BLUE)
    peers_list_col = ft.Column(spacing=8)
    pad_target_label = ft.Text("ПК не выбран — выберите во вкладке Лента", size=11, color=ACCENT_CORAL)

    def update_pad_target_label():
        sel = state["selected_ip"]
        info = state["peers"].get(sel)
        if sel and info:
            pad_target_label.value = f"ПК: {info.get('name', sel)} ({sel})"
            pad_target_label.color = ACCENT_MINT
        else:
            pad_target_label.value = "ПК не выбран — выберите во вкладке Лента"
            pad_target_label.color = ACCENT_CORAL

    async def save_prefs():
        try:
            await ft.SharedPreferences().set(PREFS_MANUAL_KEY, json.dumps(list(node.manual_peers.keys())))
            await ft.SharedPreferences().set(PREFS_MACS_KEY, json.dumps(node.known_macs))
        except Exception:
            pass

    async def on_wol_click(target_ip: str):
        mac = node.get_mac_for_ip(target_ip)
        if not mac:
            await show_status("MAC-адрес ПК ещё не сохранён (подключитесь при включённом ПК)", ACCENT_CORAL)
            return
        ok = send_wake_on_lan(mac, get_broadcast_address(target_ip))
        if ok:
            await save_prefs()
            await show_status(f"Magic Packet (WOL) отправлен на {mac}", ACCENT_AMBER)
        else:
            await show_status("Не удалось отправить пакет WOL", ACCENT_CORAL)

    def render_peers():
        peers = state["peers"]
        peers_count_text.value = str(len(peers))
        peers_list_col.controls.clear()

        if not peers:
            state["selected_ip"] = ""
            update_pad_target_label()
            peers_list_col.controls.append(
                ft.Container(
                    content=ft.Text(
                        "Поиск по UDP 45454...\nЗапустите World на втором устройстве или добавьте IP ниже.",
                        size=12,
                        color=TEXT_MUTED,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    bgcolor=BG_ELEVATED,
                    border_radius=12,
                    padding=ft.Padding.all(14),
                    alignment=ft.Alignment(0, 0),
                )
            )
            page.update()
            return

        if state["selected_ip"] not in peers:
            state["selected_ip"] = next(iter(peers.keys()))

        update_pad_target_label()

        for ip, info in peers.items():
            is_selected = ip == state["selected_ip"]
            tag = info.get("os", "LAN")
            badge_bg = "#1E3A5F" if tag == "WIN" else ("#163D34" if tag == "ANDROID" else "#2B3347")
            badge_fg = ACCENT_BLUE if tag == "WIN" else (ACCENT_MINT if tag == "ANDROID" else TEXT_MAIN)

            async def _on_select(_e, target=ip, name=info.get("name", ip)):
                state["selected_ip"] = target
                render_peers()
                await show_status(f"Выбрано: {name} ({target})", ACCENT_BLUE)

            sub_row = [
                ft.Text(ip, size=11, font_family="Consolas", color=ACCENT_BLUE if is_selected else TEXT_MUTED),
            ]
            if tag == "WIN" or info.get("mac"):
                sub_row.append(
                    ft.TextButton(
                        content="⚡ WOL",
                        style=ft.ButtonStyle(color=ACCENT_AMBER, padding=ft.Padding.symmetric(horizontal=6, vertical=0)),
                        on_click=lambda _e, target=ip: page.run_task(on_wol_click, target),
                    )
                )

            row_controls = [
                ft.Container(
                    content=ft.Text(tag, size=10, weight=ft.FontWeight.BOLD, color=badge_fg),
                    bgcolor=badge_bg,
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                    width=60,
                    alignment=ft.Alignment(0, 0),
                ),
                ft.Column(
                    spacing=2,
                    expand=True,
                    controls=[
                        ft.Text(info.get("name", "Device"), size=13, weight=ft.FontWeight.W_600, color=TEXT_MAIN),
                        ft.Row(spacing=6, controls=sub_row),
                    ],
                ),
            ]

            if info.get("manual"):
                async def _on_remove(_e, target=ip):
                    node.remove_manual_peer(target)
                    await save_prefs()

                row_controls.append(
                    ft.IconButton(
                        icon=ft.Icons.CLOSE_ROUNDED,
                        icon_size=16,
                        icon_color=TEXT_MUTED,
                        on_click=_on_remove,
                    )
                )

            peers_list_col.controls.append(
                ft.Container(
                    content=ft.Row(spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER, controls=row_controls),
                    bgcolor=BG_PEER_ACTIVE if is_selected else BG_ELEVATED,
                    border=ft.Border.all(1, ACCENT_BLUE if is_selected else BORDER_SUBTLE),
                    border_radius=12,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                    ink=True,
                    on_click=_on_select,
                )
            )
        page.update()

    manual_ip_field = ft.TextField(
        hint_text="192.168.1.42",
        text_size=13,
        bgcolor=BG_CARD,
        border_color=BORDER_SUBTLE,
        focused_border_color=ACCENT_BLUE,
        border_radius=10,
        content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
        expand=True,
    )

    async def on_add_manual_ip(_e):
        ip = (manual_ip_field.value or "").strip()
        if node.add_manual_peer(ip):
            manual_ip_field.value = ""
            state["selected_ip"] = ip
            await save_prefs()
            await show_status(f"Добавлен IP: {ip}", ACCENT_MINT)
        else:
            await show_status("Введите локальный IP (192.168.x.x / 10.x.x.x)", ACCENT_CORAL)

    manual_ip_field.on_submit = on_add_manual_ip

    peers_card = soft_card(
        ft.Column(
            spacing=10,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("Устройства в сети", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                        ft.Container(
                            content=peers_count_text,
                            bgcolor=BG_ELEVATED,
                            border_radius=8,
                            padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                        ),
                    ],
                ),
                peers_list_col,
                ft.Row(
                    spacing=8,
                    controls=[
                        manual_ip_field,
                        ft.Button(
                            content="+",
                            bgcolor=ACCENT_BLUE,
                            color=TEXT_DARK,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                            on_click=on_add_manual_ip,
                        ),
                    ],
                ),
            ],
        )
    )

    web_drop_url = f"http://{node.local_ip}:{WEB_DROP_PORT}"
    web_drop_url_text = ft.Text(web_drop_url, size=12, font_family="Consolas", color=ACCENT_BLUE)

    async def on_copy_webdrop(_e):
        await ft.Clipboard().set(web_drop_url_text.value)
        await show_status("Ссылка Web Drop скопирована", ACCENT_BLUE)

    web_drop_card = soft_card(
        ft.Column(
            spacing=8,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("Локальный Web Drop", size=14, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                        ft.Switch(
                            value=node.web_drop_enabled,
                            active_color=ACCENT_MINT,
                            on_change=lambda e: setattr(node, "web_drop_enabled", bool(e.control.value)),
                        ),
                    ],
                ),
                make_qr_widget(web_drop_url),
                ft.Container(content=web_drop_url_text, ink=True, on_click=on_copy_webdrop),
                ft.Text("Откройте в браузере любого устройства в Wi-Fi", size=11, color=TEXT_MUTED, text_align=ft.TextAlign.CENTER),
            ],
        )
    )

    # ── ЦЕНТРАЛЬНАЯ КОЛОНКА: ИСТОРИЯ И ЛЕНТА СЕССИИ ──────────────────────────

    feed_list_col = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, height=310 if not is_android else 220)
    progress_bar = ft.ProgressBar(value=0, color=ACCENT_BLUE, bgcolor=BG_ELEVATED, height=6, border_radius=4)
    progress_label = ft.Text("Готов к обмену по LAN (TCP 45455)", size=11, color=TEXT_MUTED)
    download_dir_text = ft.Text(f"Папка: {node.download_dir}", size=11, color=TEXT_MUTED)

    def add_feed_item(kind: str, title: str, subtitle: str, payload_text: str = "", file_path: str = ""):
        ts = datetime.datetime.now().strftime("%H:%M")
        state["feed"].insert(0, {
            "kind": kind,
            "title": title,
            "subtitle": subtitle,
            "text": payload_text,
            "path": file_path,
            "ts": ts,
        })
        state["feed"] = state["feed"][:25]
        render_feed()

    def render_feed():
        feed_list_col.controls.clear()
        if not state["feed"]:
            feed_list_col.controls.append(
                ft.Container(
                    content=ft.Text(
                        "Лента сессии пуста.\nОтправьте файл, ссылку, код или сообщение ниже.",
                        size=12,
                        color=TEXT_MUTED,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    bgcolor=BG_ELEVATED,
                    border_radius=12,
                    padding=ft.Padding.all(20),
                    alignment=ft.Alignment(0, 0),
                )
            )
            page.update()
            return

        for item in state["feed"]:
            kind = item["kind"]
            action_btn = None

            if kind == "link":
                async def _open_url(_e, url=item["text"]):
                    await ft.UrlLauncher().launch_url(url)

                action_btn = ft.Button(
                    content="Открыть ссылку",
                    icon=ft.Icons.OPEN_IN_NEW_ROUNDED,
                    bgcolor="#1E3A5F",
                    color=ACCENT_BLUE,
                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8)),
                    on_click=_open_url,
                )
            elif kind in ("text", "code"):
                async def _copy_txt(_e, txt=item["text"]):
                    await ft.Clipboard().set(txt)
                    await show_status("Скопировано в буфер обмена", ACCENT_MINT)

                action_btn = ft.Button(
                    content="Копировать",
                    icon=ft.Icons.CONTENT_COPY_ROUNDED,
                    bgcolor=BG_CARD,
                    color=ACCENT_MINT,
                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8)),
                    on_click=_copy_txt,
                )
            elif kind == "file" and os.name == "nt" and item["path"]:
                action_btn = ft.Button(
                    content="Открыть",
                    icon=ft.Icons.FILE_OPEN_ROUNDED,
                    bgcolor=BG_CARD,
                    color=ACCENT_BLUE,
                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8)),
                    on_click=lambda _e, fp=item["path"]: os.startfile(fp),
                )

            card_controls = [
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text(item["title"], size=13, weight=ft.FontWeight.W_600, color=TEXT_MAIN, expand=True),
                        ft.Text(item["ts"], size=11, color=TEXT_MUTED),
                    ],
                ),
                ft.Text(
                    item["subtitle"],
                    size=12,
                    font_family="Consolas" if kind in ("code", "link") else None,
                    color=ACCENT_BLUE if kind == "link" else TEXT_MUTED,
                    selectable=True,
                ),
            ]
            if action_btn:
                card_controls.append(ft.Row(controls=[action_btn]))

            feed_list_col.controls.append(
                ft.Container(
                    content=ft.Column(spacing=6, controls=card_controls),
                    bgcolor=BG_ELEVATED,
                    border=ft.Border.all(1, BORDER_SUBTLE),
                    border_radius=12,
                    padding=ft.Padding.all(10),
                )
            )
        page.update()

    async def on_open_downloads(_e):
        if is_android:
            node.download_dir = resolve_download_dir(is_android=True)
            download_dir_text.value = f"Папка: {node.download_dir}"
            page.update()

        node.download_dir.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(node.download_dir))
            return

        for uri in (
            "content://com.android.externalstorage.documents/document/primary%3ADownload%2FWorld",
            "content://com.android.externalstorage.documents/document/primary%3ADownload",
            "content://com.android.externalstorage.documents/root/downloads",
        ):
            try:
                await ft.UrlLauncher().launch_url(uri)
                await show_status(f"Открыта папка: {node.download_dir}", ACCENT_BLUE)
                return
            except Exception:
                continue

        try:
            await ft.FilePicker().pick_files(dialog_title="Входящие файлы (Загрузки / World)", allow_multiple=False)
        except Exception:
            await show_status(f"Откройте в проводнике: {node.download_dir}", ACCENT_BLUE)

    async def on_pick_and_send_files(_e):
        target_ip = state["selected_ip"]
        if not target_ip:
            await show_status("Сначала выберите устройство в списке", ACCENT_CORAL)
            return

        files = await ft.FilePicker().pick_files(dialog_title="Выберите файлы для отправки", allow_multiple=True)
        if not files:
            return
        paths = [f.path for f in files if getattr(f, "path", None)]
        if not paths:
            return

        await show_status(f"Отправка ({len(paths)}) на {target_ip}...", ACCENT_BLUE)

        def _send_batch() -> int:
            return sum(1 for fp in paths if node.send_file(target_ip, fp))

        ok_count = await asyncio.to_thread(_send_batch)
        if ok_count == len(paths):
            progress_bar.value = 1.0
            progress_label.value = f"Отправлено файлов: {ok_count}"
            progress_label.color = ACCENT_MINT
            for fp in paths:
                p = Path(fp)
                add_feed_item("file", f"Отправлен: {p.name}", f"{format_bytes(p.stat().st_size)} -> {target_ip}", file_path=fp)
            await show_status("Файлы успешно доставлены", ACCENT_MINT)
        else:
            progress_label.color = ACCENT_CORAL
            await show_status(f"Доставлено {ok_count} из {len(paths)}", ACCENT_CORAL)
        page.update()

    msg_input = ft.TextField(
        hint_text="Текст, код подтверждения или ссылка...",
        text_size=13,
        bgcolor=BG_ELEVATED,
        border_color=BORDER_SUBTLE,
        focused_border_color=ACCENT_MINT,
        border_radius=12,
        expand=True,
    )

    def classify_text(txt: str) -> str:
        if re.match(r"^https?://\S+$", txt.strip()):
            return "link"
        if "\n" in txt or "{" in txt or "def " in txt or "import " in txt:
            return "code"
        return "text"

    async def on_send_text(_e):
        target_ip = state["selected_ip"]
        txt = (msg_input.value or "").strip()
        if not target_ip or not txt:
            await show_status("Выберите получателя и введите текст", ACCENT_CORAL)
            return
        ok = await asyncio.to_thread(node.send_text, target_ip, txt)
        if ok:
            msg_input.value = ""
            add_feed_item(classify_text(txt), f"Отправлено -> {target_ip}", txt, payload_text=txt)
            await show_status("Сообщение отправлено", ACCENT_MINT)
        else:
            await show_status("Не удалось отправить сообщение", ACCENT_CORAL)

    msg_input.on_submit = on_send_text

    gallery_switch = ft.Switch(
        label="В Галерею",
        value=False,
        active_color=ACCENT_MINT,
        visible=is_android,
        on_change=lambda e: setattr(node, "auto_media_gallery", bool(e.control.value)),
    )

    feed_card = soft_card(
        ft.Column(
            spacing=10,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("Лента сессии", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                        ft.Row(
                            spacing=4,
                            controls=[
                                gallery_switch,
                                ft.IconButton(
                                    icon=ft.Icons.DELETE_SWEEP_ROUNDED,
                                    icon_size=18,
                                    icon_color=TEXT_MUTED,
                                    tooltip="Очистить ленту",
                                    on_click=lambda _e: (state["feed"].clear(), render_feed()),
                                ),
                            ],
                        ),
                    ],
                ),
                feed_list_col,
                ft.Row(
                    spacing=8,
                    controls=[
                        msg_input,
                        ft.Button(
                            content="Отпр.",
                            icon=ft.Icons.SEND_ROUNDED,
                            bgcolor=ACCENT_MINT,
                            color=TEXT_DARK,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
                            on_click=on_send_text,
                        ),
                    ],
                ),
                ft.Row(
                    spacing=8,
                    controls=[
                        ft.Button(
                            content="Файлы...",
                            icon=ft.Icons.UPLOAD_FILE_ROUNDED,
                            bgcolor=ACCENT_BLUE,
                            color=TEXT_DARK,
                            expand=True,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
                            on_click=on_pick_and_send_files,
                        ),
                        ft.Button(
                            content="Папка",
                            icon=ft.Icons.FOLDER_OPEN_ROUNDED,
                            bgcolor=BG_ELEVATED,
                            color=TEXT_MAIN,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
                            on_click=on_open_downloads,
                        ),
                    ],
                ),
                download_dir_text,
                progress_bar,
                progress_label,
            ],
        )
    )

    # ── ПРАВАЯ КОЛОНКА / ВКЛАДКИ: МОНИТОР ПК, ПУЛЬТ, ТАЧПАД И ФАЙЛЫ ПК ────────

    cpu_label = ft.Text("CPU: —", size=12, color=TEXT_MAIN)
    cpu_bar = ft.ProgressBar(value=0.0, color=ACCENT_MINT, bgcolor=BG_ELEVATED, height=8, border_radius=4)
    ram_label = ft.Text("RAM: —", size=12, color=TEXT_MAIN)
    ram_bar = ft.ProgressBar(value=0.0, color=ACCENT_BLUE, bgcolor=BG_ELEVATED, height=8, border_radius=4)

    monitor_card = soft_card(
        ft.Column(
            spacing=8,
            controls=[
                ft.Text("Монитор ПК", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                cpu_label,
                cpu_bar,
                ram_label,
                ram_bar,
            ],
        )
    )

    async def send_remote_cmd(action: str, **kwargs):
        target_ip = state["selected_ip"]
        if not target_ip:
            await show_status("Выберите ПК в списке устройств", ACCENT_CORAL)
            return
        res = await asyncio.to_thread(node.send_command, target_ip, action, **kwargs)
        if res.get("ok") and res.get("msg"):
            await show_status(res["msg"], ACCENT_MINT)
        elif not res.get("ok"):
            await show_status(res.get("error", "ПК не ответил на команду"), ACCENT_CORAL)

    remote_card = soft_card(
        ft.Column(
            spacing=10,
            controls=[
                ft.Text("Пульт управления ПК", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                ft.Row(
                    spacing=8,
                    controls=[
                        ft.Button(
                            content="⚡ Разбудить (WOL)",
                            bgcolor="#3B2F14",
                            color=ACCENT_AMBER,
                            expand=True,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                            on_click=lambda _e: page.run_task(on_wol_click, state["selected_ip"]),
                        ),
                    ],
                ),
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.IconButton(icon=ft.Icons.VOLUME_DOWN_ROUNDED, on_click=lambda _e: page.run_task(send_remote_cmd, "vol_down")),
                        ft.IconButton(icon=ft.Icons.VOLUME_OFF_ROUNDED, on_click=lambda _e: page.run_task(send_remote_cmd, "vol_mute")),
                        ft.IconButton(icon=ft.Icons.VOLUME_UP_ROUNDED, on_click=lambda _e: page.run_task(send_remote_cmd, "vol_up")),
                    ],
                ),
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.IconButton(icon=ft.Icons.SKIP_PREVIOUS_ROUNDED, on_click=lambda _e: page.run_task(send_remote_cmd, "media_prev")),
                        ft.IconButton(icon=ft.Icons.PLAY_ARROW_ROUNDED, on_click=lambda _e: page.run_task(send_remote_cmd, "media_play")),
                        ft.IconButton(icon=ft.Icons.SKIP_NEXT_ROUNDED, on_click=lambda _e: page.run_task(send_remote_cmd, "media_next")),
                    ],
                ),
                ft.Row(
                    spacing=8,
                    controls=[
                        ft.Button(
                            content="Блок",
                            bgcolor=BG_ELEVATED,
                            color=TEXT_MAIN,
                            expand=True,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                            on_click=lambda _e: page.run_task(send_remote_cmd, "lock"),
                        ),
                        ft.Button(
                            content="Сон",
                            bgcolor=BG_ELEVATED,
                            color=ACCENT_BLUE,
                            expand=True,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                            on_click=lambda _e: page.run_task(send_remote_cmd, "sleep"),
                        ),
                        ft.Button(
                            content="Выкл",
                            bgcolor="#3B1822",
                            color=ACCENT_CORAL,
                            expand=True,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                            on_click=lambda _e: page.run_task(send_remote_cmd, "shutdown"),
                        ),
                    ],
                ),
            ],
        )
    )

    # ── МУЛЬТИТАЧ-ТАЧПАД И КЛАВИАТУРА (ДЛЯ HONOR 90) ─────────────────────────

    pad_cfg = {
        "sens": 2.2,
        "dragging": False,
        "max_pointers": 0,
        "prev_pointers": 0,
        "start_ts": 0.0,
        "last_pt": None,
        "total_dx": 0.0,
        "total_dy": 0.0,
        "travel": 0.0,
        "last_scale": 1.0,
        "zoom_acc": 0.0,
        "zooming": False,
        "swipe_fired": False,
    }

    remote_type_field = ft.TextField(
        hint_text="Ввод текста в активное окно ПК...",
        text_size=13,
        bgcolor=BG_ELEVATED,
        border_color=BORDER_SUBTLE,
        border_radius=10,
        content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
        expand=True,
    )

    async def on_remote_type(_e):
        txt = remote_type_field.value or ""
        if not txt:
            return
        remote_type_field.value = ""
        page.update()
        await send_remote_cmd("type_text", text=txt, enter=True)

    remote_type_field.on_submit = on_remote_type

    def _get_focal_point(e):
        for attr in ("local_focal_point", "focal_point", "local_position"):
            pt = getattr(e, attr, None)
            if pt is not None:
                return float(getattr(pt, "x", 0.0) or 0.0), float(getattr(pt, "y", 0.0) or 0.0)
        fx = getattr(e, "local_focal_point_x", getattr(e, "focal_point_x", None))
        fy = getattr(e, "local_focal_point_y", getattr(e, "focal_point_y", None))
        if fx is not None and fy is not None:
            return float(fx), float(fy)
        return None

    def _get_focal_delta(e, prev_pt):
        d = getattr(e, "focal_point_delta", None)
        if d is not None:
            dx = float(getattr(d, "x", 0.0) or 0.0)
            dy = float(getattr(d, "y", 0.0) or 0.0)
            if dx != 0.0 or dy != 0.0:
                return dx, dy
        dx = getattr(e, "focal_point_delta_x", None)
        dy = getattr(e, "focal_point_delta_y", None)
        if dx is not None and dy is not None and (dx != 0.0 or dy != 0.0):
            return float(dx), float(dy)
        cur = _get_focal_point(e)
        if cur is not None and prev_pt is not None:
            return cur[0] - prev_pt[0], cur[1] - prev_pt[1]
        return 0.0, 0.0

    def send_gesture(action: str, label: str = ""):
        target_ip = state["selected_ip"]
        if not target_ip:
            page.run_task(show_status, "Сначала выберите ПК во вкладке Лента", ACCENT_CORAL)
            return
        node.send_fast_input(target_ip, action)
        if label:
            page.run_task(show_status, label, ACCENT_BLUE, 1.4)

    def on_pad_click(button: str = "left", count: int = 1):
        target_ip = state["selected_ip"]
        if not target_ip:
            page.run_task(show_status, "Сначала выберите ПК во вкладке Лента", ACCENT_CORAL)
            return
        node.send_fast_input(target_ip, "mouse_click", button=button, count=count)

    drag_btn = ft.Button(
        content="Зажать",
        bgcolor=BG_ELEVATED,
        color=TEXT_MAIN,
        expand=True,
        height=40,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
    )

    def set_drag_lock(enabled: bool):
        target_ip = state["selected_ip"]
        if enabled and not target_ip:
            page.run_task(show_status, "Сначала выберите ПК во вкладке Лента", ACCENT_CORAL)
            return
        if pad_cfg["dragging"] == enabled:
            return
        pad_cfg["dragging"] = enabled
        drag_btn.bgcolor = ACCENT_AMBER if enabled else BG_ELEVATED
        drag_btn.color = TEXT_DARK if enabled else TEXT_MAIN
        drag_btn.content = "Отпуст." if enabled else "Зажать"
        if target_ip:
            node.send_fast_input(target_ip, "mouse_down" if enabled else "mouse_up", button="left")
        page.update()

    drag_btn.on_click = lambda _e: set_drag_lock(not pad_cfg["dragging"])

    def on_pad_single_tap(_e):
        if pad_cfg["dragging"]:
            set_drag_lock(False)
            return
        on_pad_click("left", 1)

    def on_pad_scale_start(e):
        pcount = int(getattr(e, "pointer_count", 1) or 1)
        pad_cfg["max_pointers"] = pcount
        pad_cfg["prev_pointers"] = pcount
        pad_cfg["start_ts"] = time.monotonic()
        pad_cfg["last_pt"] = _get_focal_point(e)
        pad_cfg["total_dx"] = 0.0
        pad_cfg["total_dy"] = 0.0
        pad_cfg["travel"] = 0.0
        pad_cfg["last_scale"] = 1.0
        pad_cfg["zoom_acc"] = 0.0
        pad_cfg["zooming"] = False
        pad_cfg["swipe_fired"] = False

    def on_pad_scale_update(e):
        target_ip = state["selected_ip"]
        if not target_ip:
            return
        pcount = int(getattr(e, "pointer_count", 1) or 1)
        cur_pt = _get_focal_point(e)
        cur_scale = float(getattr(e, "scale", 1.0) or 1.0)

        if pcount > pad_cfg["max_pointers"]:
            pad_cfg["max_pointers"] = pcount

        # При смене числа пальцев сбрасываем опорную точку, чтобы курсор не прыгал
        if pcount != pad_cfg["prev_pointers"]:
            pad_cfg["prev_pointers"] = pcount
            pad_cfg["last_pt"] = cur_pt
            pad_cfg["last_scale"] = cur_scale
            return

        dx, dy = _get_focal_delta(e, pad_cfg["last_pt"])
        pad_cfg["last_pt"] = cur_pt
        pad_cfg["total_dx"] += dx
        pad_cfg["total_dy"] += dy
        pad_cfg["travel"] += (dx * dx + dy * dy) ** 0.5

        max_p = pad_cfg["max_pointers"]

        if max_p == 1:
            if dx != 0.0 or dy != 0.0:
                node.send_fast_input(target_ip, "mouse_move", dx=dx, dy=dy, sens=pad_cfg["sens"])
            return

        if max_p == 2 and pcount == 2:
            scale_diff = cur_scale - pad_cfg["last_scale"]
            pad_cfg["last_scale"] = cur_scale
            if abs(cur_scale - 1.0) > 0.14:
                pad_cfg["zooming"] = True

            if pad_cfg["zooming"]:
                pad_cfg["zoom_acc"] += scale_diff
                if abs(pad_cfg["zoom_acc"]) >= 0.07:
                    step = 1 if pad_cfg["zoom_acc"] > 0 else -1
                    pad_cfg["zoom_acc"] = 0.0
                    node.send_fast_input(target_ip, "mouse_zoom", delta=step)
            elif pad_cfg["travel"] > 4.0:
                if abs(dy) >= abs(dx) and abs(dy) > 0.4:
                    node.send_fast_input(target_ip, "mouse_scroll", dy=dy)
                elif abs(dx) > 0.4:
                    node.send_fast_input(target_ip, "mouse_hscroll", dx=dx)
            return

        if max_p == 3 and pcount == 3 and not pad_cfg["swipe_fired"]:
            if abs(pad_cfg["total_dy"]) >= 55.0 and abs(pad_cfg["total_dy"]) > abs(pad_cfg["total_dx"]):
                pad_cfg["swipe_fired"] = True
                if pad_cfg["total_dy"] < 0:
                    send_gesture("gesture_task_view", "Обзор окон (Win + Tab)")
                else:
                    send_gesture("gesture_desktop", "Рабочий стол (Win + D)")
            elif abs(pad_cfg["total_dx"]) >= 55.0:
                pad_cfg["swipe_fired"] = True
                if pad_cfg["total_dx"] > 0:
                    send_gesture("gesture_alt_tab", "Следующее окно (Alt + Tab)")
                else:
                    send_gesture("gesture_alt_shift_tab", "Предыдущее окно")
            return

        if max_p >= 4 and pcount >= 4 and not pad_cfg["swipe_fired"]:
            if abs(pad_cfg["total_dx"]) >= 55.0 and abs(pad_cfg["total_dx"]) > abs(pad_cfg["total_dy"]):
                pad_cfg["swipe_fired"] = True
                if pad_cfg["total_dx"] > 0:
                    send_gesture("gesture_desk_prev", "Предыдущий рабочий стол")
                else:
                    send_gesture("gesture_desk_next", "Следующий рабочий стол")
            elif abs(pad_cfg["total_dy"]) >= 55.0:
                pad_cfg["swipe_fired"] = True
                if pad_cfg["total_dy"] < 0:
                    send_gesture("gesture_task_view", "Обзор окон (Win + Tab)")
                else:
                    send_gesture("gesture_desktop", "Рабочий стол (Win + D)")

    def on_pad_scale_end(_e):
        target_ip = state["selected_ip"]
        elapsed = time.monotonic() - pad_cfg["start_ts"]
        if (
            target_ip
            and not pad_cfg["swipe_fired"]
            and not pad_cfg["zooming"]
            and elapsed < 0.35
            and pad_cfg["travel"] < 16.0
        ):
            if pad_cfg["max_pointers"] == 2:
                node.send_fast_input(target_ip, "mouse_click", button="right", count=1)
            elif pad_cfg["max_pointers"] == 3:
                node.send_fast_input(target_ip, "mouse_click", button="middle", count=1)
            elif pad_cfg["max_pointers"] >= 4:
                send_gesture("gesture_notifications", "Центр уведомлений")

        pad_cfg["last_pt"] = None
        pad_cfg["max_pointers"] = 0
        pad_cfg["prev_pointers"] = 0

    touchpad_surface = ft.GestureDetector(
        drag_interval=16,
        on_scale_start=on_pad_scale_start,
        on_scale_update=on_pad_scale_update,
        on_scale_end=on_pad_scale_end,
        on_tap=on_pad_single_tap,
        on_double_tap=lambda _e: on_pad_click("left", 2),
        content=ft.Container(
            height=225,
            bgcolor=BG_ELEVATED,
            border=ft.Border.all(1, ACCENT_BLUE),
            border_radius=14,
            alignment=ft.Alignment(0, 0),
            content=ft.Column(
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=4,
                controls=[
                    ft.Icon(ft.Icons.TOUCH_APP_ROUNDED, size=34, color=ACCENT_BLUE),
                    ft.Text("1п — курсор • тап ЛКМ • 2x открыть", size=11, color=TEXT_MAIN),
                    ft.Text("2п — скролл • щипок зум • тап ПКМ", size=11, color=TEXT_MUTED),
                    ft.Text("3п — окна / стол / тап СКМ • 4п — столы", size=11, color=TEXT_MUTED),
                ],
            ),
        ),
    )

    def quick_gesture_chip(icon_val, tooltip_txt: str, action: str, toast: str):
        return ft.Container(
            content=ft.Icon(icon_val, size=18, color=ACCENT_BLUE),
            bgcolor=BG_ELEVATED,
            border=ft.Border.all(1, BORDER_SUBTLE),
            border_radius=10,
            height=36,
            expand=True,
            alignment=ft.Alignment(0, 0),
            tooltip=tooltip_txt,
            ink=True,
            on_click=lambda _e: send_gesture(action, toast),
        )

    quick_gestures_row = ft.Row(
        spacing=6,
        controls=[
            quick_gesture_chip(ft.Icons.ARROW_BACK_ROUNDED, "Назад", "gesture_back", "Назад"),
            quick_gesture_chip(ft.Icons.ARROW_FORWARD_ROUNDED, "Вперёд", "gesture_forward", "Вперёд"),
            quick_gesture_chip(ft.Icons.VIEW_CAROUSEL_ROUNDED, "Обзор окон (Win+Tab)", "gesture_task_view", "Обзор окон"),
            quick_gesture_chip(ft.Icons.SWAP_HORIZ_ROUNDED, "Переключить окно (Alt+Tab)", "gesture_alt_tab", "Alt + Tab"),
            quick_gesture_chip(ft.Icons.DESKTOP_WINDOWS_ROUNDED, "Рабочий стол (Win+D)", "gesture_desktop", "Рабочий стол"),
            quick_gesture_chip(ft.Icons.CHEVRON_LEFT_ROUNDED, "Пред. рабочий стол", "gesture_desk_prev", "Стол ←"),
            quick_gesture_chip(ft.Icons.CHEVRON_RIGHT_ROUNDED, "След. рабочий стол", "gesture_desk_next", "Стол →"),
        ],
    )

    sens_label = ft.Text("Скорость: 2.2x", size=11, color=TEXT_MUTED)

    def on_sens_change(e):
        pad_cfg["sens"] = round(float(e.control.value), 1)
        sens_label.value = f"Скорость: {pad_cfg['sens']}x"
        page.update()

    sens_slider = ft.Slider(
        min=1.0,
        max=4.5,
        divisions=14,
        value=2.2,
        active_color=ACCENT_BLUE,
        expand=True,
        on_change=on_sens_change,
    )

    touchpad_card = soft_card(
        ft.Column(
            spacing=8,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("Мультитач-тачпад", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                        sens_label,
                    ],
                ),
                pad_target_label,
                touchpad_surface,
                ft.Row(
                    spacing=6,
                    controls=[
                        ft.Button(
                            content="ЛКМ",
                            bgcolor=BG_ELEVATED,
                            color=TEXT_MAIN,
                            expand=True,
                            height=40,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                            on_click=lambda _e: on_pad_click("left", 1),
                        ),
                        drag_btn,
                        ft.Button(
                            content="СКМ",
                            bgcolor=BG_ELEVATED,
                            color=ACCENT_MINT,
                            expand=True,
                            height=40,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                            on_click=lambda _e: on_pad_click("middle", 1),
                        ),
                        ft.Button(
                            content="ПКМ",
                            bgcolor=BG_ELEVATED,
                            color=TEXT_MAIN,
                            expand=True,
                            height=40,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                            on_click=lambda _e: on_pad_click("right", 1),
                        ),
                    ],
                ),
                quick_gestures_row,
                ft.Row(
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(ft.Icons.SPEED_ROUNDED, size=18, color=TEXT_MUTED),
                        sens_slider,
                    ],
                ),
                ft.Row(
                    spacing=8,
                    controls=[
                        remote_type_field,
                        ft.Button(
                            content="Ввод",
                            bgcolor=ACCENT_BLUE,
                            color=TEXT_DARK,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                            on_click=on_remote_type,
                        ),
                    ],
                ),
            ],
        ),
        padding=12,
    )

    # ── ПРОВОДНИК ПО ФАЙЛАМ ПК (ДЛЯ HONOR 90) ─────────────────────────────────

    pc_files_col = ft.Column(spacing=8)

    async def refresh_pc_files(_e=None):
        target_ip = state["selected_ip"]
        if not target_ip:
            await show_status("Выберите ПК в списке устройств", ACCENT_CORAL)
            return
        res = await asyncio.to_thread(node.send_command, target_ip, "list_files")
        pc_files_col.controls.clear()
        files = res.get("files", []) if res.get("ok") else []
        if not files:
            pc_files_col.controls.append(
                ft.Text("В папке Downloads/World на ПК пока нет файлов", size=12, color=TEXT_MUTED)
            )
        for f in files:
            fname = f["name"]
            fsize = format_bytes(f["size"])

            async def _pull(_e, name=fname):
                await show_status(f"Скачивание {name} с ПК...", ACCENT_BLUE)
                saved = await asyncio.to_thread(node.pull_remote_file, target_ip, name)
                if saved:
                    add_feed_item("file", f"Скачан с ПК: {saved.name}", fsize, file_path=str(saved))
                    await show_status(f"Файл {saved.name} сохранён в Загрузки", ACCENT_MINT)
                else:
                    await show_status("Не удалось скачать файл с ПК", ACCENT_CORAL)

            pc_files_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                spacing=2,
                                expand=True,
                                controls=[
                                    ft.Text(fname, size=13, color=TEXT_MAIN, overflow=ft.TextOverflow.ELLIPSIS),
                                    ft.Text(fsize, size=11, color=TEXT_MUTED),
                                ],
                            ),
                            ft.IconButton(icon=ft.Icons.DOWNLOAD_ROUNDED, icon_color=ACCENT_MINT, on_click=_pull),
                        ],
                    ),
                    bgcolor=BG_ELEVATED,
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                )
            )
        page.update()

    pc_files_card = soft_card(
        ft.Column(
            spacing=10,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("Файлы на ПК (Downloads/World)", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                        ft.IconButton(icon=ft.Icons.REFRESH_ROUNDED, on_click=refresh_pc_files),
                    ],
                ),
                pc_files_col,
            ],
        )
    )

    # ── СБОРКА МАКЕТА ПОД ПК И HONOR 90 ──────────────────────────────────────

    if not is_android:
        main_layout = ft.ResponsiveRow(
            spacing=14,
            run_spacing=14,
            controls=[
                ft.Column(spacing=14, col={"xs": 12, "md": 3}, controls=[peers_card, web_drop_card]),
                ft.Column(spacing=14, col={"xs": 12, "md": 6}, controls=[feed_card]),
                ft.Column(spacing=14, col={"xs": 12, "md": 3}, controls=[monitor_card, remote_card]),
            ],
        )
    else:
        mobile_tab_container = ft.Container(content=ft.Column(spacing=12, controls=[peers_card, feed_card]))

        tab_buttons = {
            "feed": ft.Button(content="Лента", expand=True, bgcolor=ACCENT_BLUE, color=TEXT_DARK),
            "remote": ft.Button(content="Пульт", expand=True, bgcolor=BG_ELEVATED, color=TEXT_MAIN),
            "touchpad": ft.Button(content="Тачпад", expand=True, bgcolor=BG_ELEVATED, color=TEXT_MAIN),
            "pc_files": ft.Button(content="Файлы ПК", expand=True, bgcolor=BG_ELEVATED, color=TEXT_MAIN),
        }

        def switch_mobile_tab(tab_key: str):
            if tab_key != "touchpad" and pad_cfg["dragging"]:
                set_drag_lock(False)

            state["mobile_tab"] = tab_key
            for k, btn in tab_buttons.items():
                is_active = (k == tab_key)
                btn.bgcolor = ACCENT_BLUE if is_active else BG_ELEVATED
                btn.color = TEXT_DARK if is_active else TEXT_MAIN

            page.scroll = None if tab_key == "touchpad" else ft.ScrollMode.AUTO

            if tab_key == "feed":
                mobile_tab_container.content = ft.Column(spacing=12, controls=[peers_card, feed_card])
            elif tab_key == "remote":
                mobile_tab_container.content = ft.Column(spacing=12, controls=[monitor_card, remote_card])
            elif tab_key == "touchpad":
                update_pad_target_label()
                mobile_tab_container.content = touchpad_card
            elif tab_key == "pc_files":
                mobile_tab_container.content = pc_files_card
                page.run_task(refresh_pc_files)
            page.update()

        for key, button in tab_buttons.items():
            button.on_click = lambda _e, k=key: switch_mobile_tab(k)

        tab_bar = ft.Row(spacing=6, controls=list(tab_buttons.values()))

        bottom_folder_btn = ft.Button(
            content="Открыть папку (Загрузки / World)",
            icon=ft.Icons.FOLDER_OPEN_ROUNDED,
            bgcolor=BG_CARD,
            color=ACCENT_MINT,
            width=float("inf"),
            height=46,
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=14)),
            on_click=on_open_downloads,
        )

        main_layout = ft.Column(spacing=12, controls=[tab_bar, mobile_tab_container, bottom_folder_btn])

    footer = ft.Row(
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        wrap=True,
        controls=[
            status_bar,
            ft.Text(
                f"World v{APP_VERSION}  •  Автор: {AUTHOR_NAME}  •  Только LAN (RFC1918)",
                size=11,
                color=TEXT_MUTED,
            ),
        ],
    )

    root_content = ft.Container(
        padding=ft.Padding.all(14),
        content=ft.Column(spacing=12, controls=[header_card, main_layout, footer]),
    )
    page.add(ft.SafeArea(content=root_content, expand=True))

    # ── ФОНОВЫЕ ЦИКЛЫ СОБЫТИЙ И МОНИТОРИНГА ──────────────────────────────────

    async def process_network_events():
        while True:
            ev_type, payload = await event_queue.get()
            if ev_type == "peers":
                state["peers"] = payload["peers"]
                render_peers()
            elif ev_type == "progress":
                progress_bar.value = max(0.0, min(1.0, payload["ratio"]))
                progress_label.value = f"{payload['filename']} — {payload['pct']}%"
                progress_label.color = ACCENT_BLUE
                page.update()
            elif ev_type == "file_received":
                progress_bar.value = 1.0
                fname = payload["filename"]
                fsize = format_bytes(payload["size"])
                progress_label.value = f"Получен: {fname} ({fsize})"
                progress_label.color = ACCENT_MINT
                add_feed_item("file", f"Получен от {payload['sender']}: {fname}", fsize, file_path=payload.get("path", ""))
                await show_status(f"Получен файл: {fname}", ACCENT_MINT)
            elif ev_type == "text_received":
                txt = payload["text"]
                await ft.Clipboard().set(txt)
                add_feed_item(classify_text(txt), f"От {payload['sender']}", txt, payload_text=txt)
                await show_status(f"Получен текст от {payload['sender']} (скопирован)", ACCENT_MINT)

    async def telemetry_loop():
        while True:
            await asyncio.sleep(2.5)
            if not is_android:
                stats = get_pc_telemetry()
                cpu_label.value = f"CPU: {stats['cpu']}%"
                cpu_bar.value = min(1.0, stats["cpu"] / 100.0)
                ram_label.value = f"RAM: {stats['ram']}%"
                ram_bar.value = min(1.0, stats["ram"] / 100.0)
                page.update()
            elif state["mobile_tab"] == "remote" and state["selected_ip"]:
                res = await asyncio.to_thread(node.send_command, state["selected_ip"], "telemetry")
                if res.get("ok"):
                    cpu_label.value = f"CPU ПК: {res.get('cpu', 0)}%"
                    cpu_bar.value = min(1.0, res.get("cpu", 0) / 100.0)
                    ram_label.value = f"RAM ПК: {res.get('ram', 0)}%"
                    ram_bar.value = min(1.0, res.get("ram", 0) / 100.0)
                    page.update()

    page.run_task(process_network_events)
    page.run_task(telemetry_loop)

    try:
        raw_macs = await ft.SharedPreferences().get(PREFS_MACS_KEY)
        if raw_macs:
            for mip, mmac in json.loads(raw_macs).items():
                node.set_known_mac(mip, mmac)
        raw_saved = await ft.SharedPreferences().get(PREFS_MANUAL_KEY)
        if raw_saved:
            for saved_ip in json.loads(raw_saved):
                node.add_manual_peer(saved_ip, silent=True)
    except Exception:
        pass

    node.start()
    ip_badge_text.value = f"IP: {node.local_ip}"
    web_drop_url_text.value = f"http://{node.local_ip}:{WEB_DROP_PORT}"
    state["peers"] = node.get_merged_peers()
    render_peers()
    render_feed()


if __name__ == "__main__":
    ft.run(main)
