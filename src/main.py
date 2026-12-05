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
    is_private_lan_ip,
    resolve_download_dir,
    send_wake_on_lan,
)

AUTHOR_NAME = "Tural"
APP_VERSION = "3.4.0"
PREFS_MANUAL_KEY = "world_manual_ips_v3"
PREFS_MACS_KEY = "world_saved_macs_v3"
PREFS_SEED_KEY = "world_m3_seed_v34"
PREFS_DARK_KEY = "world_m3_dark_v34"

SEED_ORDER = ["ocean", "sage", "lavender", "terracotta"]
SEED_LABELS = {
    "ocean": "Океан",
    "sage": "Шалфей",
    "lavender": "Лаванда",
    "terracotta": "Терракота",
}

M3_PALETTES = {
    "ocean": {
        "seed": "#4C8DF6",
        "dark": {
            "bg": "#10141A",
            "surf": "#191E26",
            "surf_high": "#232933",
            "surf_hi": "#2E3542",
            "nav": "#161B23",
            "pri": "#A4C9FF",
            "on_pri": "#00315D",
            "pri_c": "#1E4876",
            "on_pri_c": "#D4E3FF",
            "sec_c": "#35475E",
            "on_sec_c": "#D3E4FF",
            "ter": "#8CD8B0",
            "ter_c": "#144736",
            "on_ter_c": "#B7F5D3",
            "warn_c": "#543F12",
            "on_warn_c": "#FDE08D",
            "err": "#FFB4AB",
            "err_c": "#690005",
            "on_err_c": "#FFDAD6",
            "text": "#E3E8F0",
            "muted": "#9AA6B8",
            "outline": "#3B4454",
        },
        "light": {
            "bg": "#F7F9FF",
            "surf": "#ECF1FA",
            "surf_high": "#E1E8F4",
            "surf_hi": "#D4DDEA",
            "nav": "#EFF4FC",
            "pri": "#285EA7",
            "on_pri": "#FFFFFF",
            "pri_c": "#D6E3FF",
            "on_pri_c": "#001B3E",
            "sec_c": "#D5E3F7",
            "on_sec_c": "#101C2B",
            "ter": "#1C6B4B",
            "ter_c": "#B8F1D2",
            "on_ter_c": "#002113",
            "warn_c": "#FDE7A8",
            "on_warn_c": "#3B2B00",
            "err": "#BA1A1A",
            "err_c": "#FFDAD6",
            "on_err_c": "#410002",
            "text": "#181C22",
            "muted": "#535C6A",
            "outline": "#C4CDDC",
        },
    },
    "sage": {
        "seed": "#3D9970",
        "dark": {
            "bg": "#101512",
            "surf": "#181F1B",
            "surf_high": "#222B26",
            "surf_hi": "#2D3831",
            "nav": "#151B17",
            "pri": "#8CD8B0",
            "on_pri": "#003823",
            "pri_c": "#0D5137",
            "on_pri_c": "#A8F5CA",
            "sec_c": "#344C3F",
            "on_sec_c": "#CFE9D8",
            "ter": "#A4CCE0",
            "ter_c": "#234C5C",
            "on_ter_c": "#C2E8FC",
            "warn_c": "#544114",
            "on_warn_c": "#FBE192",
            "err": "#FFB4AB",
            "err_c": "#690005",
            "on_err_c": "#FFDAD6",
            "text": "#E1E8E3",
            "muted": "#96A69C",
            "outline": "#3B4840",
        },
        "light": {
            "bg": "#F5FBF6",
            "surf": "#E9F2EC",
            "surf_high": "#DEEAE2",
            "surf_hi": "#D1DFD6",
            "nav": "#EDF6F0",
            "pri": "#1C6B4B",
            "on_pri": "#FFFFFF",
            "pri_c": "#A8F2CB",
            "on_pri_c": "#002113",
            "sec_c": "#CFE9D9",
            "on_sec_c": "#0A2016",
            "ter": "#3B6474",
            "ter_c": "#C1E8FB",
            "on_ter_c": "#001F29",
            "warn_c": "#FBE7A9",
            "on_warn_c": "#3B2B00",
            "err": "#BA1A1A",
            "err_c": "#FFDAD6",
            "on_err_c": "#410002",
            "text": "#171D19",
            "muted": "#4F5D55",
            "outline": "#C0CEC5",
        },
    },
    "lavender": {
        "seed": "#8E6CEF",
        "dark": {
            "bg": "#141218",
            "surf": "#1E1B24",
            "surf_high": "#282431",
            "surf_hi": "#342F3E",
            "nav": "#1B1821",
            "pri": "#D0BCFF",
            "on_pri": "#381E72",
            "pri_c": "#4F378B",
            "on_pri_c": "#EADDFF",
            "sec_c": "#4A4458",
            "on_sec_c": "#E8DEF8",
            "ter": "#8CD8B0",
            "ter_c": "#1C4A3A",
            "on_ter_c": "#B9F5D4",
            "warn_c": "#574115",
            "on_warn_c": "#FDE197",
            "err": "#F2B8B5",
            "err_c": "#601410",
            "on_err_c": "#F9DEDC",
            "text": "#E6E1E5",
            "muted": "#A9A0B3",
            "outline": "#484254",
        },
        "light": {
            "bg": "#FEF7FF",
            "surf": "#F3EDF7",
            "surf_high": "#EBE4F0",
            "surf_hi": "#E1D8E8",
            "nav": "#F5EFF9",
            "pri": "#6750A4",
            "on_pri": "#FFFFFF",
            "pri_c": "#EADDFF",
            "on_pri_c": "#21005D",
            "sec_c": "#E8DEF8",
            "on_sec_c": "#1D192B",
            "ter": "#1D6B4E",
            "ter_c": "#B8F1D3",
            "on_ter_c": "#002114",
            "warn_c": "#FDE7A8",
            "on_warn_c": "#3B2B00",
            "err": "#B3261E",
            "err_c": "#F9DEDC",
            "on_err_c": "#410E0B",
            "text": "#1D1B20",
            "muted": "#5E5868",
            "outline": "#CFC6D8",
        },
    },
    "terracotta": {
        "seed": "#D96B43",
        "dark": {
            "bg": "#171210",
            "surf": "#231C19",
            "surf_high": "#2E2521",
            "surf_hi": "#3B302B",
            "nav": "#1F1916",
            "pri": "#FFB59D",
            "on_pri": "#5A1C07",
            "pri_c": "#77321A",
            "on_pri_c": "#FFDBD0",
            "sec_c": "#5B4036",
            "on_sec_c": "#FFDBD0",
            "ter": "#94D6AE",
            "ter_c": "#1C4934",
            "on_ter_c": "#BDF3D1",
            "warn_c": "#554313",
            "on_warn_c": "#FBE18E",
            "err": "#FFB4AB",
            "err_c": "#690005",
            "on_err_c": "#FFDAD6",
            "text": "#EFE0DA",
            "muted": "#B6A199",
            "outline": "#51433D",
        },
        "light": {
            "bg": "#FFF8F6",
            "surf": "#F8ECE8",
            "surf_high": "#F1E1DC",
            "surf_hi": "#E7D4CE",
            "nav": "#FAF0EC",
            "pri": "#9A4528",
            "on_pri": "#FFFFFF",
            "pri_c": "#FFDBD0",
            "on_pri_c": "#3A0B00",
            "sec_c": "#F7DDD4",
            "on_sec_c": "#2C150E",
            "ter": "#1D6A4A",
            "ter_c": "#B8F1D2",
            "on_ter_c": "#002113",
            "warn_c": "#FBE7A9",
            "on_warn_c": "#3B2B00",
            "err": "#BA1A1A",
            "err_c": "#FFDAD6",
            "on_err_c": "#410002",
            "text": "#231917",
            "muted": "#66544F",
            "outline": "#D7C3BC",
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
            ft.Container(width=5, height=5, bgcolor="#111318" if cell else "#FFFFFF")
            for cell in row
        ]
        rows.append(ft.Row(spacing=0, controls=cells))
    return ft.Container(
        content=ft.Column(spacing=0, controls=rows),
        bgcolor="#FFFFFF",
        padding=ft.Padding.all(10),
        border_radius=18,
    )


async def main(page: ft.Page):
    is_android = page.platform == ft.PagePlatform.ANDROID
    os_tag = "ANDROID" if is_android else "WIN"

    page.title = f"World v{APP_VERSION} — Material You"
    page.padding = ft.Padding.all(0)
    page.scroll = None if is_android else ft.ScrollMode.AUTO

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
        "seed": "ocean",
        "dark": True,
        "cpu": 0,
        "ram": 0,
        "pad_sens": 2.2,
    }

    try:
        saved_seed = await ft.SharedPreferences().get(PREFS_SEED_KEY)
        if saved_seed in M3_PALETTES:
            state["seed"] = saved_seed
        saved_dark = await ft.SharedPreferences().get(PREFS_DARK_KEY)
        if saved_dark is not None:
            state["dark"] = (str(saved_dark).lower() != "false")
    except Exception:
        pass

    root_host = ft.Container(expand=True)
    page.add(ft.SafeArea(content=root_host, expand=True))

    banner_task_ref = {"task": None}
    ui_hooks: dict = {}

    def get_tokens() -> dict:
        scheme = M3_PALETTES[state["seed"]]
        return scheme["dark"] if state["dark"] else scheme["light"]

    async def save_theme_prefs():
        try:
            await ft.SharedPreferences().set(PREFS_SEED_KEY, state["seed"])
            await ft.SharedPreferences().set(PREFS_DARK_KEY, "true" if state["dark"] else "false")
        except Exception:
            pass

    async def save_prefs():
        try:
            await ft.SharedPreferences().set(PREFS_MANUAL_KEY, json.dumps(list(node.manual_peers.keys())))
            await ft.SharedPreferences().set(PREFS_MACS_KEY, json.dumps(node.known_macs))
        except Exception:
            pass

    def classify_text(txt: str) -> str:
        if re.match(r"^https?://\S+$", txt.strip()):
            return "link"
        if "\n" in txt or "{" in txt or "def " in txt or "import " in txt:
            return "code"
        return "text"

    def build_ui(initial_toast: str = ""):
        T = get_tokens()
        seed_hex = M3_PALETTES[state["seed"]]["seed"]
        page.theme_mode = ft.ThemeMode.DARK if state["dark"] else ft.ThemeMode.LIGHT
        page.theme = ft.Theme(color_scheme_seed=seed_hex, use_material3=True)
        page.dark_theme = ft.Theme(color_scheme_seed=seed_hex, use_material3=True)
        page.bgcolor = T["bg"]

        def m3_card(content: ft.Control, padding: int = 16, radius: int = 24, bg: str = None) -> ft.Container:
            return ft.Container(
                content=content,
                bgcolor=bg or T["surf"],
                border_radius=radius,
                padding=ft.Padding.all(padding),
            )

        def pill_btn(label: str, icon_val=None, bg: str = None, fg: str = None, on_click=None, expand: bool = False, height: int = 44) -> ft.Button:
            return ft.Button(
                content=label,
                icon=icon_val,
                bgcolor=bg or T["sec_c"],
                color=fg or T["on_sec_c"],
                expand=expand,
                height=height,
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=24),
                    elevation=0,
                ),
                on_click=on_click,
            )

        # ── СТАТУС-БАННЕР (MATERIAL YOU SNACKBAR-ПИЛЮЛЯ) ─────────────────────

        status_text = ft.Text("", size=12, weight=ft.FontWeight.W_600, color=T["on_pri_c"])
        status_bar = ft.Container(
            content=ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.INFO_OUTLINE_ROUNDED, size=16, color=T["on_pri_c"]),
                    status_text,
                ],
            ),
            bgcolor=T["pri_c"],
            border_radius=20,
            padding=ft.Padding.symmetric(horizontal=14, vertical=8),
            visible=False,
        )

        async def show_status(msg: str, tone: str = "info", duration: float = 2.8):
            if tone == "ok":
                bg_c, fg_c = T["ter_c"], T["on_ter_c"]
            elif tone == "warn":
                bg_c, fg_c = T["warn_c"], T["on_warn_c"]
            elif tone == "err":
                bg_c, fg_c = T["err_c"], T["on_err_c"]
            else:
                bg_c, fg_c = T["pri_c"], T["on_pri_c"]

            status_bar.bgcolor = bg_c
            status_text.value = msg
            status_text.color = fg_c
            status_bar.content.controls[0].color = fg_c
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

        # ── ВЕРХНЯЯ ПАНЕЛЬ (MATERIAL YOU TOP APP BAR) ────────────────────────

        ip_badge_text = ft.Text(node.local_ip, size=12, font_family="Consolas", weight=ft.FontWeight.W_600, color=T["on_sec_c"])

        async def on_copy_own_ip(_e):
            await ft.Clipboard().set(node.local_ip)
            await show_status(f"IP {node.local_ip} скопирован", "info")

        ip_chip = ft.Container(
            content=ft.Row(
                spacing=5,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(width=7, height=7, border_radius=4, bgcolor=T["ter"]),
                    ip_badge_text,
                ],
            ),
            bgcolor=T["sec_c"],
            border_radius=20,
            padding=ft.Padding.symmetric(horizontal=11, vertical=6),
            ink=True,
            on_click=on_copy_own_ip,
        )

        async def on_cycle_seed(_e):
            idx = SEED_ORDER.index(state["seed"])
            state["seed"] = SEED_ORDER[(idx + 1) % len(SEED_ORDER)]
            await save_theme_prefs()
            build_ui(initial_toast=f"Палитра Material You: {SEED_LABELS[state['seed']]}")

        async def on_toggle_dark(_e):
            state["dark"] = not state["dark"]
            await save_theme_prefs()
            build_ui(initial_toast="Тёмная тема" if state["dark"] else "Светлая тема")

        async def on_scan_click(_e):
            node.scan_now()
            ip_badge_text.value = node.local_ip
            web_drop_url_text.value = f"http://{node.local_ip}:{WEB_DROP_PORT}"
            await show_status("Поиск устройств в LAN...", "info")

        cloud_btn = ft.IconButton(
            icon=ft.Icons.CLOUD_DONE_ROUNDED if node.lan_cloud_enabled else ft.Icons.CLOUD_OFF_ROUNDED,
            icon_size=20,
            icon_color=T["on_ter_c"] if node.lan_cloud_enabled else T["muted"],
            bgcolor=T["ter_c"] if node.lan_cloud_enabled else T["surf_high"],
            tooltip="LAN Cloud синхронизация",
        )

        async def on_toggle_cloud(_e):
            node.lan_cloud_enabled = not node.lan_cloud_enabled
            cloud_btn.icon = ft.Icons.CLOUD_DONE_ROUNDED if node.lan_cloud_enabled else ft.Icons.CLOUD_OFF_ROUNDED
            cloud_btn.icon_color = T["on_ter_c"] if node.lan_cloud_enabled else T["muted"]
            cloud_btn.bgcolor = T["ter_c"] if node.lan_cloud_enabled else T["surf_high"]
            page.update()
            await show_status(
                f"LAN Cloud ({node.sync_dir.name}): {'включён' if node.lan_cloud_enabled else 'выключен'}",
                "ok" if node.lan_cloud_enabled else "info",
            )

        cloud_btn.on_click = on_toggle_cloud

        top_bar = ft.Container(
            padding=ft.Padding.symmetric(horizontal=16, vertical=10),
            bgcolor=T["bg"],
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Text("World", size=22, weight=ft.FontWeight.BOLD, color=T["text"]),
                            ip_chip,
                        ],
                    ),
                    ft.Row(
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            cloud_btn,
                            ft.IconButton(
                                icon=ft.Icons.PALETTE_ROUNDED,
                                icon_size=20,
                                icon_color=T["on_pri_c"],
                                bgcolor=T["pri_c"],
                                tooltip=f"Палитра: {SEED_LABELS[state['seed']]}",
                                on_click=on_cycle_seed,
                            ),
                            ft.IconButton(
                                icon=ft.Icons.LIGHT_MODE_ROUNDED if state["dark"] else ft.Icons.DARK_MODE_ROUNDED,
                                icon_size=20,
                                icon_color=T["text"],
                                bgcolor=T["surf_high"],
                                tooltip="Переключить светлую/тёмную тему",
                                on_click=on_toggle_dark,
                            ),
                            ft.IconButton(
                                icon=ft.Icons.REFRESH_ROUNDED,
                                icon_size=20,
                                icon_color=T["text"],
                                bgcolor=T["surf_high"],
                                tooltip="Поиск устройств",
                                on_click=on_scan_click,
                            ),
                        ],
                    ),
                ],
            ),
        )

        # ── УСТРОЙСТВА В СЕТИ, WOL И WEB DROP ────────────────────────────────

        peers_count_text = ft.Text("0", size=12, weight=ft.FontWeight.BOLD, color=T["on_pri_c"])
        peers_list_col = ft.Column(spacing=8)
        pad_target_label = ft.Text("ПК не выбран — выберите в разделе Лента", size=12, color=T["err"])

        def update_pad_target_label():
            sel = state["selected_ip"]
            info = state["peers"].get(sel)
            if sel and info:
                pad_target_label.value = f"Подключён ПК: {info.get('name', sel)} ({sel})"
                pad_target_label.color = T["ter"]
            else:
                pad_target_label.value = "ПК не выбран — выберите в разделе Лента"
                pad_target_label.color = T["err"]

        async def on_wol_click(target_ip: str):
            mac = node.get_mac_for_ip(target_ip)
            if not mac:
                await show_status("MAC-адрес ПК ещё не сохранён", "err")
                return
            ok = send_wake_on_lan(mac, get_broadcast_address(target_ip))
            if ok:
                await save_prefs()
                await show_status(f"WOL отправлен на {mac}", "warn")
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
                            color=T["muted"],
                            text_align=ft.TextAlign.CENTER,
                        ),
                        bgcolor=T["surf_high"],
                        border_radius=18,
                        padding=ft.Padding.all(16),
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
                icon_os = ft.Icons.COMPUTER_ROUNDED if tag == "WIN" else (ft.Icons.SMARTPHONE_ROUNDED if tag == "ANDROID" else ft.Icons.DEVICES_ROUNDED)

                async def _on_select(_e, target=ip, name=info.get("name", ip)):
                    state["selected_ip"] = target
                    render_peers()
                    await show_status(f"Выбрано: {name}", "info")

                sub_row = [
                    ft.Text(
                        ip,
                        size=11,
                        font_family="Consolas",
                        color=T["on_pri_c"] if is_selected else T["muted"],
                    ),
                ]
                if tag == "WIN" or info.get("mac"):
                    sub_row.append(
                        ft.Container(
                            content=ft.Text("⚡ WOL", size=10, weight=ft.FontWeight.BOLD, color=T["on_warn_c"]),
                            bgcolor=T["warn_c"],
                            border_radius=10,
                            padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                            ink=True,
                            on_click=lambda _e, target=ip: page.run_task(on_wol_click, target),
                        )
                    )

                row_controls = [
                    ft.Container(
                        content=ft.Icon(
                            icon_os,
                            size=20,
                            color=T["on_pri"] if is_selected else T["on_sec_c"],
                        ),
                        bgcolor=T["pri"] if is_selected else T["sec_c"],
                        border_radius=14,
                        width=40,
                        height=40,
                        alignment=ft.Alignment(0, 0),
                    ),
                    ft.Column(
                        spacing=3,
                        expand=True,
                        controls=[
                            ft.Text(
                                info.get("name", "Device"),
                                size=14,
                                weight=ft.FontWeight.W_600,
                                color=T["on_pri_c"] if is_selected else T["text"],
                            ),
                            ft.Row(spacing=8, controls=sub_row),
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
                            icon_size=18,
                            icon_color=T["on_pri_c"] if is_selected else T["muted"],
                            on_click=_on_remove,
                        )
                    )

                peers_list_col.controls.append(
                    ft.Container(
                        content=ft.Row(spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER, controls=row_controls),
                        bgcolor=T["pri_c"] if is_selected else T["surf_high"],
                        border_radius=18,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                        ink=True,
                        on_click=_on_select,
                    )
                )
            page.update()

        manual_ip_field = ft.TextField(
            hint_text="Добавить IP (192.168.x.x)",
            text_size=13,
            color=T["text"],
            bgcolor=T["surf_high"],
            border_color="transparent",
            focused_border_color=T["pri"],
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
                await show_status("Нужен локальный IP (192.168.x.x / 10.x.x.x)", "err")

        manual_ip_field.on_submit = on_add_manual_ip

        peers_card = m3_card(
            ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Устройства рядом", size=16, weight=ft.FontWeight.W_600, color=T["text"]),
                            ft.Container(
                                content=peers_count_text,
                                bgcolor=T["pri_c"],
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
                            ft.IconButton(
                                icon=ft.Icons.ADD_ROUNDED,
                                icon_color=T["on_pri"],
                                bgcolor=T["pri"],
                                on_click=on_add_manual_ip,
                            ),
                        ],
                    ),
                ],
            )
        )

        web_drop_url = f"http://{node.local_ip}:{WEB_DROP_PORT}"
        web_drop_url_text = ft.Text(web_drop_url, size=12, font_family="Consolas", color=T["pri"])

        async def on_copy_webdrop(_e):
            await ft.Clipboard().set(web_drop_url_text.value)
            await show_status("Ссылка Web Drop скопирована", "info")

        web_drop_card = m3_card(
            ft.Column(
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Web Drop", size=16, weight=ft.FontWeight.W_600, color=T["text"]),
                            ft.Switch(
                                value=node.web_drop_enabled,
                                active_color=T["pri"],
                                on_change=lambda e: setattr(node, "web_drop_enabled", bool(e.control.value)),
                            ),
                        ],
                    ),
                    make_qr_widget(web_drop_url),
                    ft.Container(
                        content=web_drop_url_text,
                        bgcolor=T["surf_high"],
                        border_radius=14,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                        ink=True,
                        on_click=on_copy_webdrop,
                    ),
                    ft.Text("Откройте в браузере устройства в Wi-Fi", size=11, color=T["muted"], text_align=ft.TextAlign.CENTER),
                ],
            )
        )

        # ── ЛЕНТА СЕССИИ И ПЕРЕДАЧА ФАЙЛОВ ───────────────────────────────────

        feed_list_col = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, height=310 if not is_android else 210)
        progress_bar = ft.ProgressBar(value=0, color=T["pri"], bgcolor=T["surf_hi"], height=8, border_radius=8)
        progress_label = ft.Text("Готов к обмену по LAN (TCP 45455)", size=11, color=T["muted"])
        download_dir_text = ft.Text(f"Папка: {node.download_dir}", size=11, color=T["muted"])

        def render_feed():
            feed_list_col.controls.clear()
            if not state["feed"]:
                feed_list_col.controls.append(
                    ft.Container(
                        content=ft.Text(
                            "Лента сессии пуста.\nОтправьте файл, ссылку или сообщение ниже.",
                            size=12,
                            color=T["muted"],
                            text_align=ft.TextAlign.CENTER,
                        ),
                        bgcolor=T["surf_high"],
                        border_radius=18,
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

                    action_btn = pill_btn("Открыть", ft.Icons.OPEN_IN_NEW_ROUNDED, T["pri_c"], T["on_pri_c"], _open_url, height=34)
                elif kind in ("text", "code"):
                    async def _copy_txt(_e, txt=item["text"]):
                        await ft.Clipboard().set(txt)
                        await show_status("Скопировано в буфер", "ok")

                    action_btn = pill_btn("Копировать", ft.Icons.CONTENT_COPY_ROUNDED, T["ter_c"], T["on_ter_c"], _copy_txt, height=34)
                elif kind == "file" and os.name == "nt" and item["path"]:
                    action_btn = pill_btn("Открыть", ft.Icons.FILE_OPEN_ROUNDED, T["sec_c"], T["on_sec_c"], lambda _e, fp=item["path"]: os.startfile(fp), height=34)

                card_controls = [
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text(item["title"], size=13, weight=ft.FontWeight.W_600, color=T["text"], expand=True),
                            ft.Text(item["ts"], size=11, color=T["muted"]),
                        ],
                    ),
                    ft.Text(
                        item["subtitle"],
                        size=12,
                        font_family="Consolas" if kind in ("code", "link") else None,
                        color=T["pri"] if kind == "link" else T["muted"],
                        selectable=True,
                    ),
                ]
                if action_btn:
                    card_controls.append(ft.Row(controls=[action_btn]))

                feed_list_col.controls.append(
                    ft.Container(
                        content=ft.Column(spacing=6, controls=card_controls),
                        bgcolor=T["surf_high"],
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
                    await show_status("Открыта папка Загрузки / World", "info")
                    return
                except Exception:
                    continue

            try:
                await ft.FilePicker().pick_files(dialog_title="Входящие файлы (Загрузки / World)", allow_multiple=False)
            except Exception:
                await show_status(f"Откройте в проводнике: {node.download_dir}", "info")

        async def on_pick_and_send_files(_e):
            target_ip = state["selected_ip"]
            if not target_ip:
                await show_status("Сначала выберите устройство", "err")
                return

            files = await ft.FilePicker().pick_files(dialog_title="Выберите файлы для отправки", allow_multiple=True)
            if not files:
                return
            paths = [f.path for f in files if getattr(f, "path", None)]
            if not paths:
                return

            await show_status(f"Отправка ({len(paths)}) на {target_ip}...", "info")

            def _send_batch() -> int:
                return sum(1 for fp in paths if node.send_file(target_ip, fp))

            ok_count = await asyncio.to_thread(_send_batch)
            if ok_count == len(paths):
                progress_bar.value = 1.0
                progress_label.value = f"Отправлено файлов: {ok_count}"
                progress_label.color = T["ter"]
                for fp in paths:
                    p = Path(fp)
                    add_feed_item("file", f"Отправлен: {p.name}", f"{format_bytes(p.stat().st_size)} → {target_ip}", file_path=fp)
                await show_status("Файлы доставлены", "ok")
            else:
                progress_label.color = T["err"]
                await show_status(f"Доставлено {ok_count} из {len(paths)}", "err")
            page.update()

        msg_input = ft.TextField(
            hint_text="Сообщение, код или ссылка...",
            text_size=13,
            color=T["text"],
            bgcolor=T["surf_high"],
            border_color="transparent",
            focused_border_color=T["pri"],
            border_radius=22,
            content_padding=ft.Padding.symmetric(horizontal=16, vertical=10),
            expand=True,
        )

        async def on_send_text(_e):
            target_ip = state["selected_ip"]
            txt = (msg_input.value or "").strip()
            if not target_ip or not txt:
                await show_status("Выберите устройство и введите текст", "err")
                return
            ok = await asyncio.to_thread(node.send_text, target_ip, txt)
            if ok:
                msg_input.value = ""
                add_feed_item(classify_text(txt), f"Отправлено → {target_ip}", txt, payload_text=txt)
                await show_status("Сообщение отправлено", "ok")
            else:
                await show_status("Не удалось отправить сообщение", "err")

        msg_input.on_submit = on_send_text

        gallery_toggle = ft.Row(
            spacing=4,
            visible=is_android,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Text("В Галерею", size=12, color=T["muted"]),
                ft.Switch(
                    value=node.auto_media_gallery,
                    active_color=T["pri"],
                    on_change=lambda e: setattr(node, "auto_media_gallery", bool(e.control.value)),
                ),
            ],
        )

        feed_card = m3_card(
            ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Обмен", size=16, weight=ft.FontWeight.W_600, color=T["text"]),
                            ft.Row(
                                spacing=4,
                                controls=[
                                    gallery_toggle,
                                    ft.IconButton(
                                        icon=ft.Icons.DELETE_SWEEP_ROUNDED,
                                        icon_size=20,
                                        icon_color=T["muted"],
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
                            ft.IconButton(
                                icon=ft.Icons.SEND_ROUNDED,
                                icon_color=T["on_pri"],
                                bgcolor=T["pri"],
                                on_click=on_send_text,
                            ),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            pill_btn("Отправить файлы", ft.Icons.UPLOAD_FILE_ROUNDED, T["pri"], T["on_pri"], on_pick_and_send_files, expand=True),
                            pill_btn("Папка", ft.Icons.FOLDER_OPEN_ROUNDED, T["sec_c"], T["on_sec_c"], on_open_downloads),
                        ],
                    ),
                    download_dir_text,
                    progress_bar,
                    progress_label,
                ],
            )
        )

        # ── МОНИТОР ПК И ПУЛЬТ УПРАВЛЕНИЯ ────────────────────────────────────

        cpu_label = ft.Text(f"CPU: {state['cpu']}%", size=12, weight=ft.FontWeight.W_600, color=T["text"])
        cpu_bar = ft.ProgressBar(value=min(1.0, state["cpu"] / 100.0), color=T["ter"], bgcolor=T["surf_hi"], height=10, border_radius=8)
        ram_label = ft.Text(f"RAM: {state['ram']}%", size=12, weight=ft.FontWeight.W_600, color=T["text"])
        ram_bar = ft.ProgressBar(value=min(1.0, state["ram"] / 100.0), color=T["pri"], bgcolor=T["surf_hi"], height=10, border_radius=8)

        monitor_card = m3_card(
            ft.Column(
                spacing=10,
                controls=[
                    ft.Text("Состояние ПК", size=16, weight=ft.FontWeight.W_600, color=T["text"]),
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
                await show_status("Выберите ПК в разделе Лента", "err")
                return
            res = await asyncio.to_thread(node.send_command, target_ip, action, **kwargs)
            if res.get("ok") and res.get("msg"):
                await show_status(res["msg"], "ok")
            elif not res.get("ok"):
                await show_status(res.get("error", "ПК не ответил"), "err")

        def remote_tile(icon_val, action: str, bg: str = None, fg: str = None):
            return ft.Container(
                content=ft.Icon(icon_val, size=24, color=fg or T["on_sec_c"]),
                bgcolor=bg or T["surf_high"],
                border_radius=20,
                height=54,
                expand=True,
                alignment=ft.Alignment(0, 0),
                ink=True,
                on_click=lambda _e: page.run_task(send_remote_cmd, action),
            )

        remote_card = m3_card(
            ft.Column(
                spacing=12,
                controls=[
                    ft.Text("Пульт ПК", size=16, weight=ft.FontWeight.W_600, color=T["text"]),
                    pill_btn(
                        "Разбудить ПК (WOL)",
                        ft.Icons.BOLT_ROUNDED,
                        T["warn_c"],
                        T["on_warn_c"],
                        lambda _e: page.run_task(on_wol_click, state["selected_ip"]),
                        expand=True,
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            remote_tile(ft.Icons.VOLUME_DOWN_ROUNDED, "vol_down"),
                            remote_tile(ft.Icons.VOLUME_OFF_ROUNDED, "vol_mute"),
                            remote_tile(ft.Icons.VOLUME_UP_ROUNDED, "vol_up"),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            remote_tile(ft.Icons.SKIP_PREVIOUS_ROUNDED, "media_prev"),
                            remote_tile(ft.Icons.PLAY_ARROW_ROUNDED, "media_play", T["pri_c"], T["on_pri_c"]),
                            remote_tile(ft.Icons.SKIP_NEXT_ROUNDED, "media_next"),
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            pill_btn("Блок", ft.Icons.LOCK_ROUNDED, T["surf_high"], T["text"], lambda _e: page.run_task(send_remote_cmd, "lock"), expand=True),
                            pill_btn("Сон", ft.Icons.BEDTIME_ROUNDED, T["sec_c"], T["on_sec_c"], lambda _e: page.run_task(send_remote_cmd, "sleep"), expand=True),
                            pill_btn("Выкл", ft.Icons.POWER_SETTINGS_NEW_ROUNDED, T["err_c"], T["on_err_c"], lambda _e: page.run_task(send_remote_cmd, "shutdown"), expand=True),
                        ],
                    ),
                ],
            )
        )

        # ── МУЛЬТИТАЧ-ТАЧПАД (MATERIAL YOU) ──────────────────────────────────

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
            color=T["text"],
            bgcolor=T["surf_high"],
            border_color="transparent",
            focused_border_color=T["pri"],
            border_radius=22,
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
                page.run_task(show_status, "Выберите ПК в разделе Лента", "err")
                return
            node.send_fast_input(target_ip, action)
            if label:
                page.run_task(show_status, label, "info", 1.3)

        def on_pad_click(button: str = "left", count: int = 1):
            target_ip = state["selected_ip"]
            if not target_ip:
                page.run_task(show_status, "Выберите ПК в разделе Лента", "err")
                return
            node.send_fast_input(target_ip, "mouse_click", button=button, count=count)

        pad_box = ft.Container(
            height=215,
            bgcolor=T["surf_high"],
            border_radius=28,
            alignment=ft.Alignment(0, 0),
            content=ft.Column(
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=5,
                controls=[
                    ft.Container(
                        content=ft.Icon(ft.Icons.TOUCH_APP_ROUNDED, size=28, color=T["on_pri_c"]),
                        bgcolor=T["pri_c"],
                        border_radius=20,
                        width=52,
                        height=52,
                        alignment=ft.Alignment(0, 0),
                    ),
                    ft.Text("1п — курсор • тап ЛКМ • 2x открыть", size=11, weight=ft.FontWeight.W_500, color=T["text"]),
                    ft.Text("2п — скролл • щипок зум • тап ПКМ", size=11, color=T["muted"]),
                    ft.Text("3п — окна / стол / тап СКМ • 4п — столы", size=11, color=T["muted"]),
                ],
            ),
        )

        drag_btn = pill_btn("Зажать", bg=T["surf_high"], fg=T["text"], expand=True, height=40)

        def set_drag_lock(enabled: bool):
            target_ip = state["selected_ip"]
            if enabled and not target_ip:
                page.run_task(show_status, "Выберите ПК в разделе Лента", "err")
                return
            if pad_cfg["dragging"] == enabled:
                return
            pad_cfg["dragging"] = enabled
            drag_btn.bgcolor = T["warn_c"] if enabled else T["surf_high"]
            drag_btn.color = T["on_warn_c"] if enabled else T["text"]
            drag_btn.content = "Отпуст." if enabled else "Зажать"
            pad_box.bgcolor = T["pri_c"] if enabled else T["surf_high"]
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
                    node.send_fast_input(target_ip, "mouse_move", dx=dx, dy=dy, sens=state["pad_sens"])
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
                        send_gesture("gesture_desk_prev", "Предыдущий стол")
                    else:
                        send_gesture("gesture_desk_next", "Следующий стол")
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
            content=pad_box,
        )

        def quick_gesture_chip(icon_val, tooltip_txt: str, action: str, toast: str):
            return ft.Container(
                content=ft.Icon(icon_val, size=18, color=T["on_sec_c"]),
                bgcolor=T["sec_c"],
                border_radius=16,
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
                quick_gesture_chip(ft.Icons.VIEW_CAROUSEL_ROUNDED, "Обзор окон", "gesture_task_view", "Обзор окон"),
                quick_gesture_chip(ft.Icons.SWAP_HORIZ_ROUNDED, "Alt + Tab", "gesture_alt_tab", "Alt + Tab"),
                quick_gesture_chip(ft.Icons.DESKTOP_WINDOWS_ROUNDED, "Рабочий стол", "gesture_desktop", "Рабочий стол"),
                quick_gesture_chip(ft.Icons.CHEVRON_LEFT_ROUNDED, "Стол ←", "gesture_desk_prev", "Стол ←"),
                quick_gesture_chip(ft.Icons.CHEVRON_RIGHT_ROUNDED, "Стол →", "gesture_desk_next", "Стол →"),
            ],
        )

        sens_label = ft.Text(f"{state['pad_sens']:.1f}x", size=12, weight=ft.FontWeight.W_600, color=T["pri"])

        def on_sens_change(e):
            state["pad_sens"] = round(float(e.control.value), 1)
            sens_label.value = f"{state['pad_sens']:.1f}x"
            page.update()

        sens_slider = ft.Slider(
            min=1.0,
            max=4.5,
            divisions=14,
            value=state["pad_sens"],
            active_color=T["pri"],
            inactive_color=T["surf_hi"],
            expand=True,
            on_change=on_sens_change,
        )

        touchpad_card = m3_card(
            ft.Column(
                spacing=8,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("Тачпад", size=16, weight=ft.FontWeight.W_600, color=T["text"]),
                            sens_label,
                        ],
                    ),
                    pad_target_label,
                    touchpad_surface,
                    ft.Row(
                        spacing=6,
                        controls=[
                            pill_btn("ЛКМ", bg=T["surf_high"], fg=T["text"], on_click=lambda _e: on_pad_click("left", 1), expand=True, height=40),
                            drag_btn,
                            pill_btn("СКМ", bg=T["ter_c"], fg=T["on_ter_c"], on_click=lambda _e: on_pad_click("middle", 1), expand=True, height=40),
                            pill_btn("ПКМ", bg=T["surf_high"], fg=T["text"], on_click=lambda _e: on_pad_click("right", 1), expand=True, height=40),
                        ],
                    ),
                    quick_gestures_row,
                    ft.Row(
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.SPEED_ROUNDED, size=18, color=T["muted"]),
                            sens_slider,
                        ],
                    ),
                    ft.Row(
                        spacing=8,
                        controls=[
                            remote_type_field,
                            ft.IconButton(
                                icon=ft.Icons.KEYBOARD_RETURN_ROUNDED,
                                icon_color=T["on_pri"],
                                bgcolor=T["pri"],
                                on_click=on_remote_type,
                            ),
                        ],
                    ),
                ],
            ),
            padding=14,
        )

        # ── ФАЙЛЫ ПК (УДАЛЁННЫЙ ПРОВОДНИК) ───────────────────────────────────

        pc_files_col = ft.Column(spacing=8)

        async def refresh_pc_files(_e=None):
            target_ip = state["selected_ip"]
            if not target_ip:
                await show_status("Выберите ПК в разделе Лента", "err")
                return
            res = await asyncio.to_thread(node.send_command, target_ip, "list_files")
            pc_files_col.controls.clear()
            files = res.get("files", []) if res.get("ok") else []
            if not files:
                pc_files_col.controls.append(
                    ft.Container(
                        content=ft.Text("В папке Downloads/World на ПК пока нет файлов", size=12, color=T["muted"]),
                        bgcolor=T["surf_high"],
                        border_radius=16,
                        padding=ft.Padding.all(14),
                    )
                )
            for f in files:
                fname = f["name"]
                fsize = format_bytes(f["size"])

                async def _pull(_e, name=fname):
                    await show_status(f"Скачивание {name}...", "info")
                    saved = await asyncio.to_thread(node.pull_remote_file, target_ip, name)
                    if saved:
                        add_feed_item("file", f"Скачан с ПК: {saved.name}", fsize, file_path=str(saved))
                        await show_status(f"{saved.name} сохранён в Загрузки", "ok")
                    else:
                        await show_status("Не удалось скачать файл", "err")

                pc_files_col.controls.append(
                    ft.Container(
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Column(
                                    spacing=2,
                                    expand=True,
                                    controls=[
                                        ft.Text(fname, size=13, weight=ft.FontWeight.W_500, color=T["text"], overflow=ft.TextOverflow.ELLIPSIS),
                                        ft.Text(fsize, size=11, color=T["muted"]),
                                    ],
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.DOWNLOAD_ROUNDED,
                                    icon_color=T["on_ter_c"],
                                    bgcolor=T["ter_c"],
                                    on_click=_pull,
                                ),
                            ],
                        ),
                        bgcolor=T["surf_high"],
                        border_radius=18,
                        padding=ft.Padding.symmetric(horizontal=14, vertical=8),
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
                            ft.Text("Файлы на ПК", size=16, weight=ft.FontWeight.W_600, color=T["text"]),
                            ft.IconButton(
                                icon=ft.Icons.REFRESH_ROUNDED,
                                icon_color=T["on_sec_c"],
                                bgcolor=T["sec_c"],
                                on_click=refresh_pc_files,
                            ),
                        ],
                    ),
                    pc_files_col,
                    pill_btn("Открыть Загрузки / World", ft.Icons.FOLDER_OPEN_ROUNDED, T["sec_c"], T["on_sec_c"], on_open_downloads, expand=True),
                ],
            )
        )

        # ── КОМПОНОВКА WINDOWS И ANDROID (M3 BOTTOM NAV BAR) ─────────────────

        if not is_android:
            desktop_grid = ft.ResponsiveRow(
                spacing=16,
                run_spacing=16,
                controls=[
                    ft.Column(spacing=16, col={"xs": 12, "md": 3}, controls=[peers_card, web_drop_card]),
                    ft.Column(spacing=16, col={"xs": 12, "md": 6}, controls=[feed_card]),
                    ft.Column(spacing=16, col={"xs": 12, "md": 3}, controls=[monitor_card, remote_card]),
                ],
            )
            footer = ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    status_bar,
                    ft.Text(
                        f"World v{APP_VERSION} • Material You ({SEED_LABELS[state['seed']]}) • Автор: {AUTHOR_NAME}",
                        size=11,
                        color=T["muted"],
                    ),
                ],
            )
            root_host.content = ft.Column(
                spacing=12,
                controls=[
                    top_bar,
                    ft.Container(
                        padding=ft.Padding.symmetric(horizontal=16, vertical=4),
                        content=ft.Column(spacing=14, controls=[desktop_grid, footer]),
                    ),
                ],
            )
        else:
            body_col = ft.Column(spacing=12, expand=True, scroll=ft.ScrollMode.AUTO)
            body_wrapper = ft.Container(
                expand=True,
                padding=ft.Padding.symmetric(horizontal=14, vertical=4),
                content=body_col,
            )

            nav_specs = [
                ("feed", "Лента", ft.Icons.FORUM_ROUNDED),
                ("remote", "Пульт", ft.Icons.SETTINGS_REMOTE_ROUNDED),
                ("touchpad", "Тачпад", ft.Icons.TOUCH_APP_ROUNDED),
                ("pc_files", "Файлы", ft.Icons.FOLDER_ROUNDED),
            ]
            nav_items_ui = {}

            def switch_mobile_tab(tab_key: str):
                if tab_key != "touchpad" and pad_cfg["dragging"]:
                    set_drag_lock(False)

                state["mobile_tab"] = tab_key
                for k, parts in nav_items_ui.items():
                    active = (k == tab_key)
                    parts["pill"].bgcolor = T["sec_c"] if active else "transparent"
                    parts["icon"].color = T["on_sec_c"] if active else T["muted"]
                    parts["label"].color = T["text"] if active else T["muted"]
                    parts["label"].weight = ft.FontWeight.W_700 if active else ft.FontWeight.W_500

                body_col.scroll = None if tab_key == "touchpad" else ft.ScrollMode.AUTO
                if tab_key == "feed":
                    body_col.controls = [peers_card, feed_card]
                elif tab_key == "remote":
                    body_col.controls = [monitor_card, remote_card]
                elif tab_key == "touchpad":
                    update_pad_target_label()
                    body_col.controls = [touchpad_card]
                elif tab_key == "pc_files":
                    body_col.controls = [pc_files_card]
                    page.run_task(refresh_pc_files)
                page.update()

            nav_row_controls = []
            for key, label, icon_val in nav_specs:
                icon_ctrl = ft.Icon(icon_val, size=22, color=T["muted"])
                pill_ctrl = ft.Container(
                    content=icon_ctrl,
                    width=62,
                    height=32,
                    border_radius=16,
                    bgcolor="transparent",
                    alignment=ft.Alignment(0, 0),
                )
                label_ctrl = ft.Text(label, size=11, weight=ft.FontWeight.W_500, color=T["muted"])
                nav_items_ui[key] = {"pill": pill_ctrl, "icon": icon_ctrl, "label": label_ctrl}
                nav_row_controls.append(
                    ft.Container(
                        expand=True,
                        padding=ft.Padding.symmetric(vertical=6),
                        ink=True,
                        border_radius=16,
                        on_click=lambda _e, k=key: switch_mobile_tab(k),
                        content=ft.Column(
                            spacing=4,
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[pill_ctrl, label_ctrl],
                        ),
                    )
                )

            bottom_nav = ft.Container(
                bgcolor=T["nav"],
                padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                border_radius=ft.BorderRadius.only(top_left=24, top_right=24),
                content=ft.Row(spacing=4, controls=nav_row_controls),
            )

            root_host.content = ft.Column(
                spacing=4,
                expand=True,
                controls=[
                    top_bar,
                    ft.Container(padding=ft.Padding.symmetric(horizontal=14), content=status_bar),
                    body_wrapper,
                    bottom_nav,
                ],
            )
            switch_mobile_tab(state["mobile_tab"])

        # ── ПРИВЯЗКА ХУКОВ ДЛЯ ФОНОВЫХ ЦИКЛОВ ────────────────────────────────

        async def handle_event(ev_type: str, payload: dict):
            if ev_type == "peers":
                state["peers"] = payload["peers"]
                render_peers()
            elif ev_type == "progress":
                progress_bar.value = max(0.0, min(1.0, payload["ratio"]))
                progress_label.value = f"{payload['filename']} — {payload['pct']}%"
                progress_label.color = T["pri"]
                page.update()
            elif ev_type == "file_received":
                progress_bar.value = 1.0
                fname = payload["filename"]
                fsize = format_bytes(payload["size"])
                progress_label.value = f"Получен: {fname} ({fsize})"
                progress_label.color = T["ter"]
                add_feed_item("file", f"Получен от {payload['sender']}: {fname}", fsize, file_path=payload.get("path", ""))
                await show_status(f"Получен файл: {fname}", "ok")
            elif ev_type == "text_received":
                txt = payload["text"]
                await ft.Clipboard().set(txt)
                add_feed_item(classify_text(txt), f"От {payload['sender']}", txt, payload_text=txt)
                await show_status(f"Текст от {payload['sender']} скопирован", "ok")

        def update_telemetry(cpu_v: int, ram_v: int, remote: bool = False):
            state["cpu"] = cpu_v
            state["ram"] = ram_v
            prefix = " ПК" if remote else ""
            cpu_label.value = f"CPU{prefix}: {cpu_v}%"
            cpu_bar.value = min(1.0, cpu_v / 100.0)
            ram_label.value = f"RAM{prefix}: {ram_v}%"
            ram_bar.value = min(1.0, ram_v / 100.0)
            page.update()

        ui_hooks["handle_event"] = handle_event
        ui_hooks["update_telemetry"] = update_telemetry

        render_peers()
        render_feed()
        page.update()

        if initial_toast:
            page.run_task(show_status, initial_toast, "info", 1.8)

    build_ui()

    # ── ФОНОВЫЕ ЦИКЛЫ СОБЫТИЙ И МОНИТОРИНГА ──────────────────────────────────

    async def process_network_events():
        while True:
            ev_type, payload = await event_queue.get()
            handler = ui_hooks.get("handle_event")
            if handler:
                await handler(ev_type, payload)

    async def telemetry_loop():
        while True:
            await asyncio.sleep(2.5)
            updater = ui_hooks.get("update_telemetry")
            if not updater:
                continue
            if not is_android:
                stats = get_pc_telemetry()
                updater(stats["cpu"], stats["ram"], remote=False)
            elif state["mobile_tab"] == "remote" and state["selected_ip"]:
                res = await asyncio.to_thread(node.send_command, state["selected_ip"], "telemetry")
                if res.get("ok"):
                    updater(int(res.get("cpu", 0)), int(res.get("ram", 0)), remote=True)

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
    state["peers"] = node.get_merged_peers()
    build_ui()


if __name__ == "__main__":
    ft.run(main)
