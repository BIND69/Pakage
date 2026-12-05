"""
World v3.4.0 — Единое кроссплатформенное приложение на Python (Flet 1.x)
Дизайн: Material You (Material Design 3) с динамическими палитрами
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
    resolve_download_dir,
    send_wake_on_lan,
)

AUTHOR_NAME = "Tural"
APP_VERSION = "3.4.0"
PREFS_MANUAL_KEY = "world_manual_ips_v3"
PREFS_MACS_KEY = "world_saved_macs_v3"
PREFS_THEME_SEED_KEY = "world_m3_seed_v3"
PREFS_THEME_DARK_KEY = "world_m3_dark_v3"

M3_THEMES = {
    "lavender": {
        "label": "Лаванда",
        "swatch": "#B69DF8",
        "seed": "#6750A4",
        "dark": {
            "bg": "#141218",
            "surface": "#1D1B20",
            "surface_high": "#2B2930",
            "surface_highest": "#36343B",
            "primary": "#D0BCFF",
            "on_primary": "#381E72",
            "primary_cont": "#4F378B",
            "on_primary_cont": "#EADDFF",
            "secondary_cont": "#4A4458",
            "on_secondary_cont": "#E8DEF8",
            "tertiary_cont": "#633B48",
            "on_tertiary_cont": "#FFD8E4",
            "error_cont": "#8C1D18",
            "on_error_cont": "#F9DEDC",
            "outline": "#49454F",
            "text": "#E6E0E9",
            "muted": "#CAC4D0",
            "ok": "#A6D3A0",
            "warn": "#FCD34D",
            "err": "#F2B8B5",
        },
        "light": {
            "bg": "#FEF7FF",
            "surface": "#F3EDF7",
            "surface_high": "#E6E0E9",
            "surface_highest": "#DDD6E2",
            "primary": "#6750A4",
            "on_primary": "#FFFFFF",
            "primary_cont": "#EADDFF",
            "on_primary_cont": "#21005D",
            "secondary_cont": "#E8DEF8",
            "on_secondary_cont": "#1D192B",
            "tertiary_cont": "#FFD8E4",
            "on_tertiary_cont": "#31111D",
            "error_cont": "#F9DEDC",
            "on_error_cont": "#410E0B",
            "outline": "#CAC4D0",
            "text": "#1D1B20",
            "muted": "#49454F",
            "ok": "#2E6B3E",
            "warn": "#8A5A00",
            "err": "#B3261E",
        },
    },
    "ocean": {
        "label": "Океан",
        "swatch": "#7DB2FF",
        "seed": "#1B5EBA",
        "dark": {
            "bg": "#111318",
            "surface": "#1B1E24",
            "surface_high": "#272B33",
            "surface_highest": "#323740",
            "primary": "#A8C7FA",
            "on_primary": "#062E6F",
            "primary_cont": "#0842A0",
            "on_primary_cont": "#D3E3FD",
            "secondary_cont": "#3B4758",
            "on_secondary_cont": "#D7E3F7",
            "tertiary_cont": "#004A77",
            "on_tertiary_cont": "#C2E7FF",
            "error_cont": "#93000A",
            "on_error_cont": "#FFDAD6",
            "outline": "#43474E",
            "text": "#E2E2E9",
            "muted": "#C4C6D0",
            "ok": "#8CD6A4",
            "warn": "#FCD34D",
            "err": "#FFB4AB",
        },
        "light": {
            "bg": "#F8F9FF",
            "surface": "#EEF1F8",
            "surface_high": "#E1E6F2",
            "surface_highest": "#D6DCE9",
            "primary": "#1B5EBA",
            "on_primary": "#FFFFFF",
            "primary_cont": "#D3E3FD",
            "on_primary_cont": "#041E49",
            "secondary_cont": "#D7E3F7",
            "on_secondary_cont": "#131C2B",
            "tertiary_cont": "#C2E7FF",
            "on_tertiary_cont": "#001D35",
            "error_cont": "#FFDAD6",
            "on_error_cont": "#410002",
            "outline": "#C4C6D0",
            "text": "#191C20",
            "muted": "#44474E",
            "ok": "#1E6B42",
            "warn": "#8A5A00",
            "err": "#BA1A1A",
        },
    },
    "sage": {
        "label": "Шалфей",
        "swatch": "#82C98A",
        "seed": "#35693E",
        "dark": {
            "bg": "#111411",
            "surface": "#1A1E19",
            "surface_high": "#252B24",
            "surface_highest": "#30372E",
            "primary": "#A6D3A0",
            "on_primary": "#103812",
            "primary_cont": "#275026",
            "on_primary_cont": "#C1EFC0",
            "secondary_cont": "#3B4B39",
            "on_secondary_cont": "#D5E8D0",
            "tertiary_cont": "#1F4D53",
            "on_tertiary_cont": "#BCEBF0",
            "error_cont": "#93000A",
            "on_error_cont": "#FFDAD6",
            "outline": "#424940",
            "text": "#E1E4DD",
            "muted": "#C2C8BE",
            "ok": "#A6D3A0",
            "warn": "#F5D06B",
            "err": "#FFB4AB",
        },
        "light": {
            "bg": "#F7FBF2",
            "surface": "#ECF2E6",
            "surface_high": "#DFE7D8",
            "surface_highest": "#D4DDD0",
            "primary": "#35693E",
            "on_primary": "#FFFFFF",
            "primary_cont": "#B7F1BA",
            "on_primary_cont": "#002109",
            "secondary_cont": "#D4E8D1",
            "on_secondary_cont": "#101F10",
            "tertiary_cont": "#BCEBF0",
            "on_tertiary_cont": "#002023",
            "error_cont": "#FFDAD6",
            "on_error_cont": "#410002",
            "outline": "#C2C8BE",
            "text": "#181D17",
            "muted": "#424940",
            "ok": "#256432",
            "warn": "#8A5A00",
            "err": "#BA1A1A",
        },
    },
    "terracotta": {
        "label": "Терракота",
        "swatch": "#F39C82",
        "seed": "#904B37",
        "dark": {
            "bg": "#181210",
            "surface": "#231A17",
            "surface_high": "#302420",
            "surface_highest": "#3B2E29",
            "primary": "#FFB59D",
            "on_primary": "#55200E",
            "primary_cont": "#723522",
            "on_primary_cont": "#FFDBD0",
            "secondary_cont": "#5C4037",
            "on_secondary_cont": "#FFDBD0",
            "tertiary_cont": "#53461A",
            "on_tertiary_cont": "#F5E1A7",
            "error_cont": "#93000A",
            "on_error_cont": "#FFDAD6",
            "outline": "#53433F",
            "text": "#F1DFDA",
            "muted": "#D8C2BC",
            "ok": "#9ED49E",
            "warn": "#F5E1A7",
            "err": "#FFB4AB",
        },
        "light": {
            "bg": "#FFF8F6",
            "surface": "#FCECE7",
            "surface_high": "#F3DFD9",
            "surface_highest": "#E8D3CC",
            "primary": "#904B37",
            "on_primary": "#FFFFFF",
            "primary_cont": "#FFDBD0",
            "on_primary_cont": "#3A0B01",
            "secondary_cont": "#FBDCD3",
            "on_secondary_cont": "#2C150F",
            "tertiary_cont": "#F5E1A7",
            "on_tertiary_cont": "#231B00",
            "error_cont": "#FFDAD6",
            "on_error_cont": "#410002",
            "outline": "#D8C2BC",
            "text": "#231917",
            "muted": "#53433F",
            "ok": "#2D6A3E",
            "warn": "#7A5400",
            "err": "#BA1A1A",
        },
    },
}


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
            ft.Container(width=5, height=5, bgcolor="#141218" if cell else "#FFFFFF")
            for cell in row
        ]
        rows.append(ft.Row(spacing=0, controls=cells))
    return ft.Container(
        content=ft.Column(spacing=0, controls=rows),
        bgcolor="#FFFFFF",
        padding=ft.Padding.all(10),
        border_radius=20,
    )


async def main(page: ft.Page):
    is_android = page.platform == ft.PagePlatform.ANDROID
    os_tag = "ANDROID" if is_android else "WIN"

    page.title = f"World v{APP_VERSION} — Material You"
    page.padding = ft.Padding.all(0)

    if not is_android:
        page.window.width = 1240
        page.window.height = 780
        page.window.min_width = 920
        page.window.min_height = 640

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
        "feed": [],
        "mobile_tab": "feed",
        "theme_key": "lavender",
        "is_dark": True,
        "sens": 2.2,
        "cpu": 0,
        "ram": 0,
    }

    banner_task_ref = {"task": None}
    ui_hooks: dict = {}

    async def save_prefs():
        try:
            prefs = ft.SharedPreferences()
            await prefs.set(PREFS_MANUAL_KEY, json.dumps(list(node.manual_peers.keys())))
            await prefs.set(PREFS_MACS_KEY, json.dumps(node.known_macs))
            await prefs.set(PREFS_THEME_SEED_KEY, state["theme_key"])
            await prefs.set(PREFS_THEME_DARK_KEY, "1" if state["is_dark"] else "0")
        except Exception:
            pass

    def classify_text(txt: str) -> str:
        if re.match(r"^https?://\S+$", txt.strip()):
            return "link"
        if "\n" in txt or "{" in txt or "def " in txt or "import " in txt:
            return "code"
        return "text"

    def build_ui():
        prev_banner = banner_task_ref["task"]
        if prev_banner and not prev_banner.done():
            prev_banner.cancel()

        theme_meta = M3_THEMES.get(state["theme_key"], M3_THEMES["lavender"])
        t = theme_meta["dark" if state["is_dark"] else "light"]
        seed_hex = theme_meta["seed"]

        page.theme_mode = ft.ThemeMode.DARK if state["is_dark"] else ft.ThemeMode.LIGHT
        page.theme = ft.Theme(color_scheme_seed=seed_hex)
        page.dark_theme = ft.Theme(color_scheme_seed=seed_hex)
        page.bgcolor = t["bg"]
        page.scroll = None if (is_android and state["mobile_tab"] == "touchpad") else ft.ScrollMode.AUTO

        def m3_card(content: ft.Control, padding: int = 16, radius: int = 26, elevated: bool = False) -> ft.Container:
            return ft.Container(
                content=content,
                bgcolor=t["surface_high"] if elevated else t["surface"],
                border_radius=radius,
                padding=ft.Padding.all(padding),
            )

        def tonal_icon_pill(icon_val, on_click, tooltip_txt: str = "", active: bool = False, height: int = 40) -> ft.Container:
            return ft.Container(
                content=ft.Icon(
                    icon_val,
                    size=20,
                    color=t["on_primary_cont"] if active else t["on_secondary_cont"],
                ),
                bgcolor=t["primary_cont"] if active else t["surface_high"],
                border_radius=20,
                height=height,
                expand=True,
                alignment=ft.Alignment(0, 0),
                tooltip=tooltip_txt,
                ink=True,
                on_click=on_click,
            )

        # ── СТАТУС-ЧИП (SNACKBAR STYLE) ──────────────────────────────────────

        status_text = ft.Text("", size=12, weight=ft.FontWeight.W_600, color=t["on_primary_cont"])
        status_bar = ft.Container(
            content=status_text,
            bgcolor=t["primary_cont"],
            border_radius=20,
            padding=ft.Padding.symmetric(horizontal=16, vertical=9),
            visible=False,
        )

        async def show_status(msg: str, kind: str = "ok", duration: float = 3.0):
            if kind == "err":
                status_bar.bgcolor = t["error_cont"]
                status_text.color = t["on_error_cont"]
            elif kind == "warn":
                status_bar.bgcolor = t["tertiary_cont"]
                status_text.color = t["on_tertiary_cont"]
            else:
                status_bar.bgcolor = t["primary_cont"]
                status_text.color = t["on_primary_cont"]
            status_text.value = msg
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

        # ── ШАПКА MATERIAL YOU + ВЫБОР ДИНАМИЧЕСКОЙ ТЕМЫ ─────────────────────

        ip_badge_text = ft.Text(f"{node.local_ip}", size=12, font_family="Consolas", weight=ft.FontWeight.W_600, color=t["on_secondary_cont"])

        async def on_copy_own_ip(_e):
            await ft.Clipboard().set(node.local_ip)
            await show_status(f"IP {node.local_ip} скопирован в буфер", "ok")

        ip_chip = ft.Container(
            content=ft.Row(
                spacing=5,
                tight=True,
                controls=[
                    ft.Icon(ft.Icons.WIFI_ROUNDED, size=14, color=t["primary"]),
                    ip_badge_text,
                ],
            ),
            bgcolor=t["surface_high"],
            border_radius=20,
            padding=ft.Padding.symmetric(horizontal=12, vertical=6),
            ink=True,
            on_click=on_copy_own_ip,
        )

        async def on_scan_click(_e):
            node.scan_now()
            ip_badge_text.value = node.local_ip
            web_drop_url_text.value = f"http://{node.local_ip}:{WEB_DROP_PORT}"
            await show_status("Поиск устройств в локальной сети...", "ok")

        async def on_toggle_cloud(_e):
            node.lan_cloud_enabled = not node.lan_cloud_enabled
            cloud_chip.bgcolor = t["primary_cont"] if node.lan_cloud_enabled else t["surface_high"]
            cloud_icon.color = t["on_primary_cont"] if node.lan_cloud_enabled else t["muted"]
            cloud_label.color = t["on_primary_cont"] if node.lan_cloud_enabled else t["muted"]
            page.update()
            await show_status(
                f"LAN Cloud: {'включён' if node.lan_cloud_enabled else 'выключен'}",
                "ok" if node.lan_cloud_enabled else "warn",
            )

        cloud_icon = ft.Icon(
            ft.Icons.CLOUD_ROUNDED,
            size=15,
            color=t["on_primary_cont"] if node.lan_cloud_enabled else t["muted"],
        )
        cloud_label = ft.Text(
            "Cloud",
            size=12,
            weight=ft.FontWeight.W_600,
            color=t["on_primary_cont"] if node.lan_cloud_enabled else t["muted"],
        )
        cloud_chip = ft.Container(
            content=ft.Row(spacing=5, tight=True, controls=[cloud_icon, cloud_label]),
            bgcolor=t["primary_cont"] if node.lan_cloud_enabled else t["surface_high"],
            border_radius=20,
            padding=ft.Padding.symmetric(horizontal=11, vertical=6),
            ink=True,
            on_click=on_toggle_cloud,
        )

        async def on_select_theme(_e, key: str):
            if state["theme_key"] != key:
                state["theme_key"] = key
                await save_prefs()
                build_ui()

        async def on_toggle_dark(_e):
            state["is_dark"] = not state["is_dark"]
            await save_prefs()
            build_ui()

        swatch_controls = []
        for k, meta in M3_THEMES.items():
            is_cur = k == state["theme_key"]
            swatch_controls.append(
                ft.Container(
                    width=22,
                    height=22,
                    border_radius=11,
                    bgcolor=meta["swatch"],
                    border=ft.Border.all(2.5, t["text"]) if is_cur else None,
                    tooltip=f"Тема: {meta['label']}",
                    ink=True,
                    on_click=lambda e, tk=k: page.run_task(on_select_theme, e, tk),
                )
            )

        mode_btn = ft.Container(
            content=ft.Icon(
                ft.Icons.LIGHT_MODE_ROUNDED if state["is_dark"] else ft.Icons.DARK_MODE_ROUNDED,
                size=18,
                color=t["on_secondary_cont"],
            ),
            bgcolor=t["surface_high"],
            border_radius=18,
            width=34,
            height=34,
            alignment=ft.Alignment(0, 0),
            tooltip="Светлая / тёмная тема",
            ink=True,
            on_click=on_toggle_dark,
        )

        scan_pill = ft.Container(
            content=ft.Icon(ft.Icons.REFRESH_ROUNDED, size=18, color=t["on_primary_cont"]),
            bgcolor=t["primary_cont"],
            border_radius=18,
            width=34,
            height=34,
            alignment=ft.Alignment(0, 0),
            tooltip="Обновить поиск по сети",
            ink=True,
            on_click=on_scan_click,
        )

        header_card = m3_card(
            ft.Column(
                spacing=10,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Row(
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Container(
                                        content=ft.Icon(ft.Icons.PUBLIC_ROUNDED, size=20, color=t["on_primary"]),
                                        bgcolor=t["primary"],
                                        border_radius=14,
                                        width=34,
                                        height=34,
                                        alignment=ft.Alignment(0, 0),
                                    ),
                                    ft.Column(
                                        spacing=0,
                                        controls=[
                                            ft.Text("World", size=19, weight=ft.FontWeight.BOLD, color=t["text"]),
                                            ft.Text(f"v{APP_VERSION} • LAN", size=11, color=t["muted"]),
                                        ],
                                    ),
                                ],
                            ),
                            ft.Row(
                                spacing=6,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[*swatch_controls, mode_btn, scan_pill],
                            ),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        wrap=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[ip_chip, cloud_chip],
                    ),
                ],
            ),
            padding=14,
            radius=28,
        )

        # ── УСТРОЙСТВА В СЕТИ, WOL И WEB DROP ────────────────────────────────

        peers_count_text = ft.Text("0", size=12, weight=ft.FontWeight.BOLD, color=t["on_primary_cont"])
        peers_list_col = ft.Column(spacing=8)
        pad_target_label = ft.Text("ПК не выбран — выберите во вкладке Лента", size=12, color=t["err"])

        def update_pad_target_label():
            sel = state["selected_ip"]
            info = state["peers"].get(sel)
            if sel and info:
                pad_target_label.value = f"Активный ПК: {info.get('name', sel)} ({sel})"
                pad_target_label.color = t["ok"]
            else:
                pad_target_label.value = "ПК не выбран — выберите во вкладке Лента"
                pad_target_label.color = t["err"]

        async def on_wol_click(target_ip: str):
            mac = node.get_mac_for_ip(target_ip)
            if not mac:
                await show_status("MAC-адрес ПК ещё не сохранён (подключитесь при включённом ПК)", "err")
                return
            ok = send_wake_on_lan(mac, get_broadcast_address(target_ip))
            if ok:
                await save_prefs()
                await show_status(f"Magic Packet (WOL) отправлен на {mac}", "warn")
            else:
                await show_status("Не удалось отправить пакет WOL", "err")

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
                            "Поиск по UDP 45454...\nЗапустите World на втором устройстве или введите IP ниже.",
                            size=12,
                            color=t["muted"],
                            text_align=ft.TextAlign.CENTER,
                        ),
                        bgcolor=t["surface_high"],
                        border_radius=18,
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
                os_icon = ft.Icons.COMPUTER_ROUNDED if tag == "WIN" else (ft.Icons.SMARTPHONE_ROUNDED if tag == "ANDROID" else ft.Icons.DEVICES_ROUNDED)

                async def _on_select(_e, target=ip, name=info.get("name", ip)):
                    state["selected_ip"] = target
                    render_peers()
                    await show_status(f"Выбрано: {name} ({target})", "ok")

                sub_row = [
                    ft.Text(
                        ip,
                        size=11,
                        font_family="Consolas",
                        color=t["on_primary_cont"] if is_selected else t["muted"],
                    ),
                ]
                if tag == "WIN" or info.get("mac"):
                    sub_row.append(
                        ft.Container(
                            content=ft.Text("⚡ WOL", size=11, weight=ft.FontWeight.W_600, color=t["on_tertiary_cont"]),
                            bgcolor=t["tertiary_cont"],
                            border_radius=12,
                            padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                            ink=True,
                            on_click=lambda _e, target=ip: page.run_task(on_wol_click, target),
                        )
                    )

                row_controls = [
                    ft.Container(
                        content=ft.Icon(
                            os_icon,
                            size=18,
                            color=t["on_primary"] if is_selected else t["primary"],
                        ),
                        bgcolor=t["primary"] if is_selected else t["surface_highest"],
                        border_radius=14,
                        width=38,
                        height=38,
                        alignment=ft.Alignment(0, 0),
                    ),
                    ft.Column(
                        spacing=2,
                        expand=True,
                        controls=[
                            ft.Text(
                                info.get("name", "Device"),
                                size=13,
                                weight=ft.FontWeight.W_600,
                                color=t["on_primary_cont"] if is_selected else t["text"],
                            ),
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
                            icon_color=t["on_primary_cont"] if is_selected else t["muted"],
                            on_click=_on_remove,
                        )
                    )

                peers_list_col.controls.append(
                    ft.Container(
                        content=ft.Row(spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER, controls=row_controls),
                        bgcolor=t["primary_cont"] if is_selected else t["surface_high"],
                        border_radius=20,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                        ink=True,
                        on_click=_on_select,
                    )
                )
            page.update()

        manual_ip_field = ft.TextField(
            hint_text="192.168.1.42",
            text_size=13,
            bgcolor=t["surface_high"],
            border_color=t["surface_high"],
            focused_border_color=t["primary"],
            border_radius=20,
            content_padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            expand=True,
        )

        async def on_add_manual_ip(_e):
            ip = (manual_ip_field.value or "").strip()
            if node.add_manual_peer(ip):
                manual_ip_field.value = ""
                state["selected_ip"] = ip
                await save_prefs()
                await show_status(f"Добавлен IP: {ip}", "ok")
            else:
                await show_status("Введите локальный IP (192.168.x.x / 10.x.x.x)", "err")

        manual_ip_field.on_submit = on_add_manual_ip

        peers_card = m3_card(
            ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Устройства в сети", size=16, weight=ft.FontWeight.W_600, color=t["text"]),
                            ft.Container(
                                content=peers_count_text,
                                bgcolor=t["primary_cont"],
                                border_radius=12,
                                padding=ft.Padding.symmetric(horizontal=10, vertical=3),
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
                                bgcolor=t["primary"],
                                color=t["on_primary"],
                                height=42,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=21)),
                                on_click=on_add_manual_ip,
                            ),
                        ],
                    ),
                ],
            )
        )

        web_drop_url = f"http://{node.local_ip}:{WEB_DROP_PORT}"
        web_drop_url_text = ft.Text(web_drop_url, size=12, font_family="Consolas", color=t["primary"])

        async def on_copy_webdrop(_e):
            await ft.Clipboard().set(web_drop_url_text.value)
            await show_status("Ссылка Web Drop скопирована", "ok")

        web_drop_card = m3_card(
            ft.Column(
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Web Drop", size=15, weight=ft.FontWeight.W_600, color=t["text"]),
                            ft.Switch(
                                value=node.web_drop_enabled,
                                active_color=t["primary"],
                                on_change=lambda e: setattr(node, "web_drop_enabled", bool(e.control.value)),
                            ),
                        ],
                    ),
                    make_qr_widget(web_drop_url),
                    ft.Container(
                        content=web_drop_url_text,
                        bgcolor=t["surface_high"],
                        border_radius=16,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                        ink=True,
                        on_click=on_copy_webdrop,
                    ),
                    ft.Text("Откройте в браузере в той же Wi-Fi сети", size=11, color=t["muted"], text_align=ft.TextAlign.CENTER),
                ],
            )
        )

        # ── ЛЕНТА СЕССИИ И ПЕРЕДАЧА ФАЙЛОВ ───────────────────────────────────

        feed_list_col = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, height=320 if not is_android else 210)
        progress_bar = ft.ProgressBar(value=0, color=t["primary"], bgcolor=t["surface_high"], height=7, border_radius=6)
        progress_label = ft.Text("Готов к обмену по LAN (TCP 45455)", size=11, color=t["muted"])
        download_dir_text = ft.Text(f"Папка: {node.download_dir}", size=11, color=t["muted"])

        def render_feed():
            feed_list_col.controls.clear()
            if not state["feed"]:
                feed_list_col.controls.append(
                    ft.Container(
                        content=ft.Text(
                            "Лента сессии пуста.\nОтправьте файл, ссылку, код или сообщение ниже.",
                            size=12,
                            color=t["muted"],
                            text_align=ft.TextAlign.CENTER,
                        ),
                        bgcolor=t["surface_high"],
                        border_radius=20,
                        padding=ft.Padding.all(22),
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
                        bgcolor=t["primary_cont"],
                        color=t["on_primary_cont"],
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=18)),
                        on_click=_open_url,
                    )
                elif kind in ("text", "code"):
                    async def _copy_txt(_e, txt=item["text"]):
                        await ft.Clipboard().set(txt)
                        await show_status("Скопировано в буфер обмена", "ok")

                    action_btn = ft.Button(
                        content="Копировать",
                        icon=ft.Icons.CONTENT_COPY_ROUNDED,
                        bgcolor=t["secondary_cont"],
                        color=t["on_secondary_cont"],
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=18)),
                        on_click=_copy_txt,
                    )
                elif kind == "file" and os.name == "nt" and item["path"]:
                    action_btn = ft.Button(
                        content="Открыть",
                        icon=ft.Icons.FILE_OPEN_ROUNDED,
                        bgcolor=t["secondary_cont"],
                        color=t["on_secondary_cont"],
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=18)),
                        on_click=lambda _e, fp=item["path"]: os.startfile(fp),
                    )

                card_controls = [
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text(item["title"], size=13, weight=ft.FontWeight.W_600, color=t["text"], expand=True),
                            ft.Text(item["ts"], size=11, color=t["muted"]),
                        ],
                    ),
                    ft.Text(
                        item["subtitle"],
                        size=12,
                        font_family="Consolas" if kind in ("code", "link") else None,
                        color=t["primary"] if kind == "link" else t["muted"],
                        selectable=True,
                    ),
                ]
                if action_btn:
                    card_controls.append(ft.Row(controls=[action_btn]))

                feed_list_col.controls.append(
                    ft.Container(
                        content=ft.Column(spacing=6, controls=card_controls),
                        bgcolor=t["surface_high"],
                        border_radius=18,
                        padding=ft.Padding.all(12),
                    )
                )
            page.update()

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
                    await show_status(f"Открыта папка: {node.download_dir}", "ok")
                    return
                except Exception:
                    continue

            try:
                await ft.FilePicker().pick_files(dialog_title="Входящие файлы (Загрузки / World)", allow_multiple=False)
            except Exception:
                await show_status(f"Откройте в проводнике: {node.download_dir}", "ok")

        async def on_pick_and_send_files(_e):
            target_ip = state["selected_ip"]
            if not target_ip:
                await show_status("Сначала выберите устройство в списке", "err")
                return

            files = await ft.FilePicker().pick_files(dialog_title="Выберите файлы для отправки", allow_multiple=True)
            if not files:
                return
            paths = [f.path for f in files if getattr(f, "path", None)]
            if not paths:
                return

            await show_status(f"Отправка ({len(paths)}) на {target_ip}...", "ok")

            def _send_batch() -> int:
                return sum(1 for fp in paths if node.send_file(target_ip, fp))

            ok_count = await asyncio.to_thread(_send_batch)
            if ok_count == len(paths):
                progress_bar.value = 1.0
                progress_label.value = f"Отправлено файлов: {ok_count}"
                progress_label.color = t["ok"]
                for fp in paths:
                    p = Path(fp)
                    add_feed_item("file", f"Отправлен: {p.name}", f"{format_bytes(p.stat().st_size)} → {target_ip}", file_path=fp)
                await show_status("Файлы успешно доставлены", "ok")
            else:
                progress_label.color = t["err"]
                await show_status(f"Доставлено {ok_count} из {len(paths)}", "err")
            page.update()

        msg_input = ft.TextField(
            hint_text="Текст, код или ссылка...",
            text_size=13,
            bgcolor=t["surface_high"],
            border_color=t["surface_high"],
            focused_border_color=t["primary"],
            border_radius=22,
            content_padding=ft.Padding.symmetric(horizontal=16, vertical=10),
            expand=True,
        )

        async def on_send_text(_e):
            target_ip = state["selected_ip"]
            txt = (msg_input.value or "").strip()
            if not target_ip or not txt:
                await show_status("Выберите получателя и введите текст", "err")
                return
            ok = await asyncio.to_thread(node.send_text, target_ip, txt)
            if ok:
                msg_input.value = ""
                add_feed_item(classify_text(txt), f"Отправлено → {target_ip}", txt, payload_text=txt)
                await show_status("Сообщение отправлено", "ok")
            else:
                await show_status("Не удалось отправить сообщение", "err")

        msg_input.on_submit = on_send_text

        gallery_switch = ft.Switch(
            label="В Галерею",
            value=node.auto_media_gallery,
            active_color=t["primary"],
            visible=is_android,
            on_change=lambda e: setattr(node, "auto_media_gallery", bool(e.control.value)),
        )

        feed_card = m3_card(
            ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Лента сессии", size=16, weight=ft.FontWeight.W_600, color=t["text"]),
                            ft.Row(
                                spacing=4,
                                controls=[
                                    gallery_switch,
                                    ft.IconButton(
                                        icon=ft.Icons.DELETE_SWEEP_ROUNDED,
                                        icon_size=20,
                                        icon_color=t["muted"],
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
                                bgcolor=t["primary"],
                                color=t["on_primary"],
                                height=44,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=22)),
                                on_click=on_send_text,
                            ),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            ft.Button(
                                content="Отправить файлы",
                                icon=ft.Icons.UPLOAD_FILE_ROUNDED,
                                bgcolor=t["primary_cont"],
                                color=t["on_primary_cont"],
                                expand=True,
                                height=44,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=22)),
                                on_click=on_pick_and_send_files,
                            ),
                            ft.Button(
                                content="Папка",
                                icon=ft.Icons.FOLDER_OPEN_ROUNDED,
                                bgcolor=t["secondary_cont"],
                                color=t["on_secondary_cont"],
                                height=44,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=22)),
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

        # ── МОНИТОР ПК И ПУЛЬТ УПРАВЛЕНИЯ ────────────────────────────────────

        cpu_label = ft.Text(f"CPU: {state['cpu']}%" if state["cpu"] else "CPU: —", size=13, weight=ft.FontWeight.W_500, color=t["text"])
        cpu_bar = ft.ProgressBar(value=min(1.0, state["cpu"] / 100.0), color=t["primary"], bgcolor=t["surface_high"], height=9, border_radius=6)
        ram_label = ft.Text(f"RAM: {state['ram']}%" if state["ram"] else "RAM: —", size=13, weight=ft.FontWeight.W_500, color=t["text"])
        ram_bar = ft.ProgressBar(value=min(1.0, state["ram"] / 100.0), color=t["ok"], bgcolor=t["surface_high"], height=9, border_radius=6)

        monitor_card = m3_card(
            ft.Column(
                spacing=10,
                controls=[
                    ft.Text("Монитор ПК", size=16, weight=ft.FontWeight.W_600, color=t["text"]),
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
                await show_status("Выберите ПК в списке устройств", "err")
                return
            res = await asyncio.to_thread(node.send_command, target_ip, action, **kwargs)
            if res.get("ok") and res.get("msg"):
                await show_status(res["msg"], "ok")
            elif not res.get("ok"):
                await show_status(res.get("error", "ПК не ответил на команду"), "err")

        remote_card = m3_card(
            ft.Column(
                spacing=12,
                controls=[
                    ft.Text("Пульт управления ПК", size=16, weight=ft.FontWeight.W_600, color=t["text"]),
                    ft.Button(
                        content="Разбудить ПК (Wake-on-LAN)",
                        icon=ft.Icons.BOLT_ROUNDED,
                        bgcolor=t["tertiary_cont"],
                        color=t["on_tertiary_cont"],
                        width=float("inf"),
                        height=44,
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=22)),
                        on_click=lambda _e: page.run_task(on_wol_click, state["selected_ip"]),
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            tonal_icon_pill(ft.Icons.VOLUME_DOWN_ROUNDED, lambda _e: page.run_task(send_remote_cmd, "vol_down"), "Тише", height=44),
                            tonal_icon_pill(ft.Icons.VOLUME_OFF_ROUNDED, lambda _e: page.run_task(send_remote_cmd, "vol_mute"), "Без звука", height=44),
                            tonal_icon_pill(ft.Icons.VOLUME_UP_ROUNDED, lambda _e: page.run_task(send_remote_cmd, "vol_up"), "Громче", height=44),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            tonal_icon_pill(ft.Icons.SKIP_PREVIOUS_ROUNDED, lambda _e: page.run_task(send_remote_cmd, "media_prev"), "Назад", height=44),
                            tonal_icon_pill(ft.Icons.PLAY_ARROW_ROUNDED, lambda _e: page.run_task(send_remote_cmd, "media_play"), "Пауза / Плей", active=True, height=44),
                            tonal_icon_pill(ft.Icons.SKIP_NEXT_ROUNDED, lambda _e: page.run_task(send_remote_cmd, "media_next"), "Вперёд", height=44),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            ft.Button(
                                content="Блок",
                                bgcolor=t["secondary_cont"],
                                color=t["on_secondary_cont"],
                                expand=True,
                                height=42,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=20)),
                                on_click=lambda _e: page.run_task(send_remote_cmd, "lock"),
                            ),
                            ft.Button(
                                content="Сон",
                                bgcolor=t["primary_cont"],
                                color=t["on_primary_cont"],
                                expand=True,
                                height=42,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=20)),
                                on_click=lambda _e: page.run_task(send_remote_cmd, "sleep"),
                            ),
                            ft.Button(
                                content="Выкл",
                                bgcolor=t["error_cont"],
                                color=t["on_error_cont"],
                                expand=True,
                                height=42,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=20)),
                                on_click=lambda _e: page.run_task(send_remote_cmd, "shutdown"),
                            ),
                        ],
                    ),
                ],
            )
        )

        # ── МУЛЬТИТАЧ-ТАЧПАД И КЛАВИАТУРА (MATERIAL YOU) ─────────────────────

        pad_cfg = {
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
            hint_text="Ввод текста на ПК...",
            text_size=13,
            bgcolor=t["surface_high"],
            border_color=t["surface_high"],
            focused_border_color=t["primary"],
            border_radius=20,
            content_padding=ft.Padding.symmetric(horizontal=14, vertical=8),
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
                page.run_task(show_status, "Сначала выберите ПК во вкладке Лента", "err")
                return
            node.send_fast_input(target_ip, action)
            if label:
                page.run_task(show_status, label, "ok", 1.4)

        def on_pad_click(button: str = "left", count: int = 1):
            target_ip = state["selected_ip"]
            if not target_ip:
                page.run_task(show_status, "Сначала выберите ПК во вкладке Лента", "err")
                return
            node.send_fast_input(target_ip, "mouse_click", button=button, count=count)

        drag_btn = ft.Button(
            content="Зажать",
            bgcolor=t["surface_high"],
            color=t["text"],
            expand=True,
            height=42,
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=20)),
        )

        def set_drag_lock(enabled: bool):
            target_ip = state["selected_ip"]
            if enabled and not target_ip:
                page.run_task(show_status, "Сначала выберите ПК во вкладке Лента", "err")
                return
            if pad_cfg["dragging"] == enabled:
                return
            pad_cfg["dragging"] = enabled
            drag_btn.bgcolor = t["tertiary_cont"] if enabled else t["surface_high"]
            drag_btn.color = t["on_tertiary_cont"] if enabled else t["text"]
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
                    node.send_fast_input(target_ip, "mouse_move", dx=dx, dy=dy, sens=state["sens"])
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
                bgcolor=t["surface_high"],
                border=ft.Border.all(1, t["outline"]),
                border_radius=24,
                alignment=ft.Alignment(0, 0),
                content=ft.Column(
                    alignment=ft.MainAxisAlignment.CENTER,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=5,
                    controls=[
                        ft.Container(
                            content=ft.Icon(ft.Icons.TOUCH_APP_ROUNDED, size=28, color=t["on_primary_cont"]),
                            bgcolor=t["primary_cont"],
                            border_radius=20,
                            width=48,
                            height=48,
                            alignment=ft.Alignment(0, 0),
                        ),
                        ft.Text("1п — курсор • тап ЛКМ • 2x открыть", size=11, weight=ft.FontWeight.W_500, color=t["text"]),
                        ft.Text("2п — скролл • щипок зум • тап ПКМ", size=11, color=t["muted"]),
                        ft.Text("3п — окна / стол / СКМ • 4п — столы", size=11, color=t["muted"]),
                    ],
                ),
            ),
        )

        quick_gestures_row = ft.Row(
            spacing=6,
            controls=[
                tonal_icon_pill(ft.Icons.ARROW_BACK_ROUNDED, lambda _e: send_gesture("gesture_back", "Назад"), "Назад", height=36),
                tonal_icon_pill(ft.Icons.ARROW_FORWARD_ROUNDED, lambda _e: send_gesture("gesture_forward", "Вперёд"), "Вперёд", height=36),
                tonal_icon_pill(ft.Icons.VIEW_CAROUSEL_ROUNDED, lambda _e: send_gesture("gesture_task_view", "Обзор окон"), "Обзор окон", height=36),
                tonal_icon_pill(ft.Icons.SWAP_HORIZ_ROUNDED, lambda _e: send_gesture("gesture_alt_tab", "Alt + Tab"), "Alt + Tab", height=36),
                tonal_icon_pill(ft.Icons.DESKTOP_WINDOWS_ROUNDED, lambda _e: send_gesture("gesture_desktop", "Рабочий стол"), "Рабочий стол", height=36),
                tonal_icon_pill(ft.Icons.CHEVRON_LEFT_ROUNDED, lambda _e: send_gesture("gesture_desk_prev", "Стол ←"), "Пред. стол", height=36),
                tonal_icon_pill(ft.Icons.CHEVRON_RIGHT_ROUNDED, lambda _e: send_gesture("gesture_desk_next", "Стол →"), "След. стол", height=36),
            ],
        )

        sens_label = ft.Text(f"{state['sens']}x", size=12, weight=ft.FontWeight.W_600, color=t["on_secondary_cont"])

        def on_sens_change(e):
            state["sens"] = round(float(e.control.value), 1)
            sens_label.value = f"{state['sens']}x"
            page.update()

        sens_slider = ft.Slider(
            min=1.0,
            max=4.5,
            divisions=14,
            value=state["sens"],
            active_color=t["primary"],
            expand=True,
            on_change=on_sens_change,
        )

        touchpad_card = m3_card(
            ft.Column(
                spacing=10,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Мультитач-тачпад", size=16, weight=ft.FontWeight.W_600, color=t["text"]),
                            ft.Container(
                                content=sens_label,
                                bgcolor=t["secondary_cont"],
                                border_radius=12,
                                padding=ft.Padding.symmetric(horizontal=10, vertical=3),
                            ),
                        ],
                    ),
                    pad_target_label,
                    touchpad_surface,
                    ft.Row(
                        spacing=6,
                        controls=[
                            ft.Button(
                                content="ЛКМ",
                                bgcolor=t["secondary_cont"],
                                color=t["on_secondary_cont"],
                                expand=True,
                                height=42,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=20)),
                                on_click=lambda _e: on_pad_click("left", 1),
                            ),
                            drag_btn,
                            ft.Button(
                                content="СКМ",
                                bgcolor=t["primary_cont"],
                                color=t["on_primary_cont"],
                                expand=True,
                                height=42,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=20)),
                                on_click=lambda _e: on_pad_click("middle", 1),
                            ),
                            ft.Button(
                                content="ПКМ",
                                bgcolor=t["secondary_cont"],
                                color=t["on_secondary_cont"],
                                expand=True,
                                height=42,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=20)),
                                on_click=lambda _e: on_pad_click("right", 1),
                            ),
                        ],
                    ),
                    quick_gestures_row,
                    ft.Row(
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.SPEED_ROUNDED, size=18, color=t["muted"]),
                            sens_slider,
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            remote_type_field,
                            ft.Button(
                                content="Ввод",
                                bgcolor=t["primary"],
                                color=t["on_primary"],
                                height=42,
                                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=20)),
                                on_click=on_remote_type,
                            ),
                        ],
                    ),
                ],
            ),
            padding=14,
            radius=28,
        )

        # ── ПРОВОДНИК ПО ФАЙЛАМ ПК ───────────────────────────────────────────

        pc_files_col = ft.Column(spacing=8)

        async def refresh_pc_files(_e=None):
            target_ip = state["selected_ip"]
            if not target_ip:
                await show_status("Выберите ПК в списке устройств", "err")
                return
            res = await asyncio.to_thread(node.send_command, target_ip, "list_files")
            pc_files_col.controls.clear()
            files = res.get("files", []) if res.get("ok") else []
            if not files:
                pc_files_col.controls.append(
                    ft.Container(
                        content=ft.Text("В папке Downloads/World на ПК пока нет файлов", size=12, color=t["muted"]),
                        bgcolor=t["surface_high"],
                        border_radius=18,
                        padding=ft.Padding.all(16),
                        alignment=ft.Alignment(0, 0),
                    )
                )
            for f in files:
                fname = f["name"]
                fsize = format_bytes(f["size"])

                async def _pull(_e, name=fname, sz=fsize):
                    await show_status(f"Скачивание {name} с ПК...", "ok")
                    saved = await asyncio.to_thread(node.pull_remote_file, target_ip, name)
                    if saved:
                        add_feed_item("file", f"Скачан с ПК: {saved.name}", sz, file_path=str(saved))
                        await show_status(f"Файл {saved.name} сохранён в Загрузки", "ok")
                    else:
                        await show_status("Не удалось скачать файл с ПК", "err")

                pc_files_col.controls.append(
                    ft.Container(
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Row(
                                    spacing=10,
                                    expand=True,
                                    controls=[
                                        ft.Container(
                                            content=ft.Icon(ft.Icons.DESCRIPTION_ROUNDED, size=18, color=t["on_secondary_cont"]),
                                            bgcolor=t["secondary_cont"],
                                            border_radius=14,
                                            width=36,
                                            height=36,
                                            alignment=ft.Alignment(0, 0),
                                        ),
                                        ft.Column(
                                            spacing=2,
                                            expand=True,
                                            controls=[
                                                ft.Text(fname, size=13, weight=ft.FontWeight.W_500, color=t["text"], overflow=ft.TextOverflow.ELLIPSIS),
                                                ft.Text(fsize, size=11, color=t["muted"]),
                                            ],
                                        ),
                                    ],
                                ),
                                ft.Container(
                                    content=ft.Icon(ft.Icons.DOWNLOAD_ROUNDED, size=18, color=t["on_primary_cont"]),
                                    bgcolor=t["primary_cont"],
                                    border_radius=18,
                                    width=36,
                                    height=36,
                                    alignment=ft.Alignment(0, 0),
                                    ink=True,
                                    on_click=_pull,
                                ),
                            ],
                        ),
                        bgcolor=t["surface_high"],
                        border_radius=18,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                    )
                )
            page.update()

        pc_files_card = m3_card(
            ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Файлы на ПК", size=16, weight=ft.FontWeight.W_600, color=t["text"]),
                            ft.Row(
                                spacing=6,
                                controls=[
                                    ft.Button(
                                        content="Загрузки",
                                        icon=ft.Icons.FOLDER_OPEN_ROUNDED,
                                        bgcolor=t["secondary_cont"],
                                        color=t["on_secondary_cont"],
                                        height=36,
                                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=18)),
                                        on_click=on_open_downloads,
                                    ),
                                    ft.Container(
                                        content=ft.Icon(ft.Icons.REFRESH_ROUNDED, size=18, color=t["on_primary_cont"]),
                                        bgcolor=t["primary_cont"],
                                        border_radius=18,
                                        width=36,
                                        height=36,
                                        alignment=ft.Alignment(0, 0),
                                        ink=True,
                                        on_click=refresh_pc_files,
                                    ),
                                ],
                            ),
                        ],
                    ),
                    pc_files_col,
                ],
            )
        )

        # ── СБОРКА МАКЕТА И НАВИГАЦИИ ────────────────────────────────────────

        if not is_android:
            page.navigation_bar = None
            main_layout = ft.ResponsiveRow(
                spacing=16,
                run_spacing=16,
                controls=[
                    ft.Column(spacing=16, col={"xs": 12, "md": 3}, controls=[peers_card, web_drop_card]),
                    ft.Column(spacing=16, col={"xs": 12, "md": 6}, controls=[feed_card]),
                    ft.Column(spacing=16, col={"xs": 12, "md": 3}, controls=[monitor_card, remote_card]),
                ],
            )
        else:
            tab_order = ["feed", "remote", "touchpad", "pc_files"]
            mobile_tab_container = ft.Container()

            def apply_mobile_tab(tab_key: str, do_update: bool = True):
                if tab_key != "touchpad" and pad_cfg["dragging"]:
                    set_drag_lock(False)

                state["mobile_tab"] = tab_key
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

                if do_update:
                    page.update()

            def on_nav_change(e):
                idx = int(e.control.selected_index)
                if 0 <= idx < len(tab_order):
                    apply_mobile_tab(tab_order[idx], do_update=True)

            cur_idx = tab_order.index(state["mobile_tab"]) if state["mobile_tab"] in tab_order else 0
            page.navigation_bar = ft.NavigationBar(
                selected_index=cur_idx,
                bgcolor=t["surface"],
                indicator_color=t["primary_cont"],
                on_change=on_nav_change,
                destinations=[
                    ft.NavigationBarDestination(
                        icon=ft.Icons.FORUM_OUTLINED,
                        selected_icon=ft.Icons.FORUM_ROUNDED,
                        label="Лента",
                    ),
                    ft.NavigationBarDestination(
                        icon=ft.Icons.SETTINGS_REMOTE_OUTLINED,
                        selected_icon=ft.Icons.SETTINGS_REMOTE_ROUNDED,
                        label="Пульт",
                    ),
                    ft.NavigationBarDestination(
                        icon=ft.Icons.TOUCH_APP_OUTLINED,
                        selected_icon=ft.Icons.TOUCH_APP_ROUNDED,
                        label="Тачпад",
                    ),
                    ft.NavigationBarDestination(
                        icon=ft.Icons.FOLDER_OUTLINED,
                        selected_icon=ft.Icons.FOLDER_ROUNDED,
                        label="Файлы ПК",
                    ),
                ],
            )

            apply_mobile_tab(state["mobile_tab"], do_update=False)
            main_layout = mobile_tab_container

        footer = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            wrap=True,
            controls=[
                status_bar,
                ft.Text(
                    f"World v{APP_VERSION} • {AUTHOR_NAME} • Material You",
                    size=11,
                    color=t["muted"],
                ),
            ],
        )

        # Регистрируем коллбеки текущего рендера для фоновых сетевых циклов
        def _update_progress(filename: str, pct: int, ratio: float):
            progress_bar.value = max(0.0, min(
