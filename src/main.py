"""
World v3.2.1 — Единое кроссплатформенное приложение на Python (Flet 1.x)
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
APP_VERSION = "3.2.1"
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
        "pad_dx": 0.0,
        "pad_dy": 0.0,
        "pad_last_send": 0.0,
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
            peers_list_col.controls.append(
                ft.Container(
