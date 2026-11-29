"""
World v3.0 — Единое кроссплатформенное приложение на Python (Flet 1.x)
Автор и издатель: Tural
Один исходный код для Windows (.exe) и Android (.apk).
"""

import asyncio
import datetime
import json
import os
import sys
from pathlib import Path

import flet as ft

# Подключаем локальный пакет core
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from core.lan_engine import WorldLanNode, format_bytes, is_private_lan_ip, resolve_download_dir

AUTHOR_NAME = "Tural"
APP_VERSION = "3.0.0"
PREFS_MANUAL_KEY = "world_manual_ips_v3"

# Единая мягкая тёмно-графитовая палитра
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


def soft_card(content: ft.Control, padding: int = 16) -> ft.Container:
    return ft.Container(
        content=content,
        bgcolor=BG_CARD,
        border=ft.Border.all(1, BORDER_SUBTLE),
        border_radius=16,
        padding=ft.Padding.all(padding),
    )


async def main(page: ft.Page):
    is_android = page.platform == ft.PagePlatform.ANDROID
    os_tag = "ANDROID" if is_android else "WIN"

    page.title = f"World v{APP_VERSION} — Локальный обмен данными"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = BG_MAIN
    page.padding = ft.Padding.all(16)
    page.scroll = ft.ScrollMode.AUTO

    if not is_android:
        page.window.width = 1000
        page.window.height = 700
        page.window.min_width = 760
        page.window.min_height = 560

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
    }

    # ── UI-ЭЛЕМЕНТЫ ──────────────────────────────────────────────────────────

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

    async def show_status(msg: str, color: str = ACCENT_MINT, duration: float = 3.5):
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

    ip_badge_text = ft.Text(f"IP: {node.local_ip}", size=12, font_family="Consolas", color=TEXT_MAIN)

    async def on_copy_own_ip(_e):
        await ft.Clipboard().set(node.local_ip)
        await show_status(f"Ваш IP {node.local_ip} скопирован в буфер", ACCENT_BLUE)

    ip_badge = ft.Container(
        content=ip_badge_text,
        bgcolor=BG_ELEVATED,
        border=ft.Border.all(1, BORDER_SUBTLE),
        border_radius=10,
        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
        ink=True,
        on_click=on_copy_own_ip,
        tooltip="Нажмите, чтобы скопировать свой IP",
    )

    async def on_scan_click(_e):
        node.scan_now()
        ip_badge_text.value = f"IP: {node.local_ip}"
        await show_status("Поиск устройств в локальной сети...", ACCENT_BLUE)

    scan_btn = ft.Button(
        content="Поиск",
        icon=ft.Icons.REFRESH_ROUNDED,
        bgcolor=BG_ELEVATED,
        color=TEXT_MAIN,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
        on_click=on_scan_click,
    )

    lan_pill = ft.Container(
        content=ft.Text(
            "●  Только LAN (RFC1918)  |  WAN: Отключён",
            size=12,
            weight=ft.FontWeight.W_600,
            color=ACCENT_MINT,
        ),
        bgcolor=BG_LAN_PILL,
        border=ft.Border.all(1, BORDER_LAN_PILL),
        border_radius=10,
        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
    )

    header_card = soft_card(
        ft.Column(
            spacing=10,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    wrap=True,
                    controls=[
                        ft.Row(
                            spacing=12,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Text("World", size=24, weight=ft.FontWeight.BOLD, color=ACCENT_BLUE),
                                ip_badge,
                            ],
                        ),
                        ft.Row(
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            wrap=True,
                            controls=[lan_pill, scan_btn],
                        ),
                    ],
                )
            ],
        ),
        padding=14,
    )

    # ── КОЛОНКА УСТРОЙСТВ ────────────────────────────────────────────────────

    peers_count_text = ft.Text("0", size=12, weight=ft.FontWeight.BOLD, color=ACCENT_BLUE)
    peers_count_badge = ft.Container(
        content=peers_count_text,
        bgcolor=BG_ELEVATED,
        border_radius=8,
        padding=ft.Padding.symmetric(horizontal=9, vertical=3),
    )

    peers_list_col = ft.Column(spacing=8)

    async def save_manual_peers():
        try:
            ips = list(node.manual_peers.keys())
            await ft.SharedPreferences().set(PREFS_MANUAL_KEY, json.dumps(ips))
        except Exception:
            pass

    def render_peers():
        peers = state["peers"]
        peers_count_text.value = str(len(peers))
        peers_list_col.controls.clear()

        if not peers:
            state["selected_ip"] = ""
            peers_list_col.controls.append(
                ft.Container(
                    content=ft.Text(
                        "Поиск устройств по UDP 45454...\nЗапустите World на втором устройстве или добавьте IP ниже.",
                        size=12,
                        color=TEXT_MUTED,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    bgcolor=BG_ELEVATED,
                    border_radius=12,
                    padding=ft.Padding.all(18),
                    alignment=ft.Alignment(0, 0),
                )
            )
            page.update()
            return

        if state["selected_ip"] not in peers:
            state["selected_ip"] = next(iter(peers.keys()))

        for ip, info in peers.items():
            is_selected = (ip == state["selected_ip"])
            tag = info.get("os", "LAN")
            badge_bg = "#1E3A5F" if tag == "WIN" else ("#163D34" if tag == "ANDROID" else "#2B3347")
            badge_fg = ACCENT_BLUE if tag == "WIN" else (ACCENT_MINT if tag == "ANDROID" else TEXT_MAIN)

            async def _on_select(_e, target=ip, name=info.get("name", ip)):
                state["selected_ip"] = target
                render_peers()
                await show_status(f"Выбран получатель: {name} ({target})", ACCENT_BLUE)

            row_controls = [
                ft.Container(
                    content=ft.Text(tag, size=10, weight=ft.FontWeight.BOLD, color=badge_fg),
                    bgcolor=badge_bg,
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                    width=62,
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
                            color=TEXT_MAIN,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        ft.Text(
                            ip,
                            size=11,
                            font_family="Consolas",
                            color=ACCENT_BLUE if is_selected else TEXT_MUTED,
                        ),
                    ],
                ),
            ]

            if is_selected:
                row_controls.append(ft.Text("●", size=12, color=ACCENT_MINT))

            if info.get("manual"):
                async def _on_remove(_e, target=ip):
                    node.remove_manual_peer(target)
                    await save_manual_peers()

                row_controls.append(
                    ft.IconButton(
                        icon=ft.Icons.CLOSE_ROUNDED,
                        icon_size=16,
                        icon_color=TEXT_MUTED,
                        tooltip="Удалить ручной IP",
                        on_click=_on_remove,
                    )
                )

            peers_list_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=row_controls,
                    ),
                    bgcolor=BG_PEER_ACTIVE if is_selected else BG_ELEVATED,
                    border=ft.Border.all(1, ACCENT_BLUE if is_selected else BORDER_SUBTLE),
                    border_radius=12,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=9),
                    ink=True,
                    on_click=_on_select,
                )
            )

        page.update()

    manual_ip_field = ft.TextField(
        hint_text="192.168.1.42 или 10.x.x.x",
        text_size=13,
        bgcolor=BG_CARD,
        border_color=BORDER_SUBTLE,
        focused_border_color=ACCENT_BLUE,
        border_radius=10,
        content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
        expand=True,
    )

    async def on_add_manual_ip(_e):
        ip = (manual_ip_field.value or "").strip()
        if not ip:
            return
        if node.add_manual_peer(ip):
            manual_ip_field.value = ""
            state["selected_ip"] = ip
            await save_manual_peers()
            await show_status(f"Устройство {ip} добавлено и выбрано", ACCENT_MINT)
        else:
            await show_status("Введите корректный локальный IP (192.168.x.x / 10.x.x.x)", ACCENT_CORAL)

    manual_ip_field.on_submit = on_add_manual_ip

    add_ip_btn = ft.Button(
        content="+",
        bgcolor=ACCENT_BLUE,
        color=TEXT_DARK,
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=10),
            padding=ft.Padding.symmetric(horizontal=14, vertical=12),
        ),
        on_click=on_add_manual_ip,
    )

    peers_card = soft_card(
        ft.Column(
            spacing=12,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("Устройства в сети", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                        peers_count_badge,
                    ],
                ),
                peers_list_col,
                ft.Container(
                    content=ft.Column(
                        spacing=6,
                        controls=[
                            ft.Text("Добавить устройство по IP (LAN)", size=11, weight=ft.FontWeight.W_600, color=TEXT_MUTED),
                            ft.Row(spacing=8, controls=[manual_ip_field, add_ip_btn]),
                        ],
                    ),
                    bgcolor=BG_ELEVATED,
                    border_radius=12,
                    padding=ft.Padding.all(10),
                ),
            ],
        )
    )

    # ── КАРТОЧКА ПЕРЕДАЧИ ФАЙЛОВ ─────────────────────────────────────────────

    download_dir_text = ft.Text(f"Папка входящих: {node.download_dir}", size=11, color=TEXT_MUTED)
    progress_bar = ft.ProgressBar(value=0, color=ACCENT_BLUE, bgcolor=BG_ELEVATED, height=8, border_radius=4)
    progress_label = ft.Text(
        "Готов к передаче по локальной сети (TCP 45455)",
        size=12,
        color=TEXT_MUTED,
    )

    async def on_pick_and_send_files(_e):
        target_ip = state["selected_ip"]
        if not target_ip:
            await show_status("Сначала выберите устройство или добавьте его IP", ACCENT_CORAL)
            return
        if not is_private_lan_ip(target_ip):
            await show_status("Блокировка WAN: разрешены только локальные IP", ACCENT_CORAL)
            return

        files = await ft.FilePicker().pick_files(
            dialog_title="Выберите файлы для отправки (World LAN)",
            allow_multiple=True,
        )
        if not files:
            return

        paths = [f.path for f in files if getattr(f, "path", None)]
        if not paths:
            await show_status("Не удалось получить локальный путь к файлам", ACCENT_CORAL)
            return

        total = len(paths)
        await show_status(f"Отправка файлов ({total}) на {target_ip}...", ACCENT_BLUE)

        def _send_batch() -> int:
            ok = 0
            for fp in paths:
                if node.send_file(target_ip, fp):
                    ok += 1
            return ok

        ok_count = await asyncio.to_thread(_send_batch)
        if ok_count == total:
            progress_bar.value = 1.0
            progress_label.value = f"Успешно отправлено файлов: {ok_count}"
            progress_label.color = ACCENT_MINT
            await show_status(f"Передача завершена ({ok_count}/{total})", ACCENT_MINT)
        else:
            progress_label.value = f"Доставлено {ok_count} из {total} (проверьте получателя)"
            progress_label.color = ACCENT_CORAL
            await show_status(f"Доставлено {ok_count} из {total} файлов", ACCENT_CORAL)
        page.update()

    async def on_open_downloads(_e):
        if is_android:
            node.download_dir = resolve_download_dir(is_android=True)
            download_dir_text.value = f"Папка входящих: {node.download_dir}"
            page.update()

        node.download_dir.mkdir(parents=True, exist_ok=True)

        if os.name == "nt":
            os.startfile(str(node.download_dir))
            return

        opened = False
        for uri in (
            "content://com.android.externalstorage.documents/document/primary%3ADownload%2FWorld",
            "content://com.android.externalstorage.documents/document/primary%3ADownload",
            "content://com.android.externalstorage.documents/root/downloads",
        ):
            try:
                await ft.UrlLauncher().launch_url(uri)
                opened = True
                break
            except Exception:
                continue

        if opened:
            await show_status(f"Открыта папка: {node.download_dir}", ACCENT_BLUE)
            return

        # Резервный способ для Honor 90 (MagicOS): открываем системный файловый менеджер
        try:
            await ft.FilePicker().pick_files(
                dialog_title="Входящие файлы (Загрузки / World)",
                allow_multiple=False,
            )
            await show_status(f"Папка входящих: {node.download_dir}", ACCENT_BLUE)
        except Exception:
            await show_status(f"Откройте в проводнике: {node.download_dir}", ACCENT_BLUE)

    open_folder_btn = ft.Button(
        content="Открыть папку",
        icon=ft.Icons.FOLDER_OPEN_ROUNDED,
        bgcolor=BG_ELEVATED,
        color=TEXT_MAIN,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
        on_click=on_open_downloads,
    )

    send_files_btn = ft.Button(
        content="Выбрать и отправить файлы...",
        icon=ft.Icons.UPLOAD_FILE_ROUNDED,
        bgcolor=ACCENT_BLUE,
        color=TEXT_DARK,
        expand=True,
        height=44,
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=12),
            text_style=ft.TextStyle(weight=ft.FontWeight.BOLD, size=14),
        ),
        on_click=on_pick_and_send_files,
    )

    file_card = soft_card(
        ft.Column(
            spacing=10,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    wrap=True,
                    controls=[
                        ft.Text("Передача файлов", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                        open_folder_btn,
                    ],
                ),
                download_dir_text,
                ft.Row(controls=[send_files_btn]),
                progress_bar,
                progress_label,
            ],
        )
    )

    # ── КАРТОЧКА БУФЕРА ОБМЕНА ───────────────────────────────────────────────

    text_input = ft.TextField(
        hint_text="Введите текст или вставьте ссылку для отправки...",
        multiline=True,
        min_lines=3,
        max_lines=5,
        text_size=13,
        bgcolor=BG_ELEVATED,
        border_color=BORDER_SUBTLE,
        focused_border_color=ACCENT_MINT,
        border_radius=12,
    )

    async def on_send_text(_e):
        target_ip = state["selected_ip"]
        if not target_ip:
            await show_status("Сначала выберите получателя", ACCENT_CORAL)
            return
        txt = (text_input.value or "").strip()
        if not txt:
            await show_status("Введите текст перед отправкой", ACCENT_CORAL)
            return
        ok = await asyncio.to_thread(node.send_text, target_ip, txt)
        if ok:
            await show_status(f"Текст отправлен на {target_ip}", ACCENT_MINT)
        else:
            await show_status(f"Не удалось доставить текст на {target_ip}", ACCENT_CORAL)

    async def on_paste_clip(_e):
        clip = await ft.Clipboard().get()
        if clip:
            text_input.value = clip
            page.update()
            await show_status("Текст вставлен из буфера обмена", ACCENT_BLUE)
        else:
            await show_status("Буфер обмена пуст", ACCENT_CORAL)

    async def on_copy_clip(_e):
        txt = (text_input.value or "").strip()
        if txt:
            await ft.Clipboard().set(txt)
            await show_status("Скопировано в буфер обмена", ACCENT_MINT)
        else:
            await show_status("Поле текста пустое", ACCENT_CORAL)

    clip_card = soft_card(
        ft.Column(
            spacing=10,
            controls=[
                ft.Text("Локальный буфер обмена (Текст / Ссылки)", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                text_input,
                ft.Row(
                    wrap=True,
                    spacing=8,
                    run_spacing=8,
                    controls=[
                        ft.Button(
                            content="Отправить текст",
                            icon=ft.Icons.SEND_ROUNDED,
                            bgcolor=ACCENT_MINT,
                            color=TEXT_DARK,
                            style=ft.ButtonStyle(
                                shape=ft.RoundedRectangleBorder(radius=12),
                                text_style=ft.TextStyle(weight=ft.FontWeight.BOLD),
                            ),
                            on_click=on_send_text,
                        ),
                        ft.Button(
                            content="Вставить",
                            icon=ft.Icons.CONTENT_PASTE_ROUNDED,
                            bgcolor=BG_ELEVATED,
                            color=TEXT_MAIN,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
                            on_click=on_paste_clip,
                        ),
                        ft.Button(
                            content="Скопировать",
                            icon=ft.Icons.CONTENT_COPY_ROUNDED,
                            bgcolor=BG_ELEVATED,
                            color=TEXT_MAIN,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
                            on_click=on_copy_clip,
                        ),
                    ],
                ),
            ],
        )
    )

    # ── ЖУРНАЛ СЕССИИ ────────────────────────────────────────────────────────

    log_text = ft.Text(
        "Инициализация локального узла...",
        size=11,
        font_family="Consolas",
        color=TEXT_MUTED,
        selectable=True,
    )

    def append_log(msg: str):
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        state["logs"].append(f"[{ts}] {msg}")
        state["logs"] = state["logs"][-12:]
        log_text.value = "\n".join(state["logs"])

    async def on_clear_log(_e):
        state["logs"].clear()
        log_text.value = "Журнал очищен"
        page.update()

    log_card = soft_card(
        ft.Column(
            spacing=8,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("Журнал локальной сессии", size=13, weight=ft.FontWeight.W_600, color=TEXT_MUTED),
                        ft.TextButton(content="Очистить", on_click=on_clear_log),
                    ],
                ),
                ft.Container(
                    content=log_text,
                    bgcolor=BG_ELEVATED,
                    border_radius=10,
                    padding=ft.Padding.all(10),
                    width=float("inf"),
                ),
            ],
        ),
        padding=14,
    )

    # ── АДАПТИВНАЯ СЕТКА (2 КОЛОНКИ НА ПК, 1 КОЛОНКА НА ТЕЛЕФОНЕ) ───────────

    main_grid = ft.ResponsiveRow(
        spacing=14,
        run_spacing=14,
        controls=[
            ft.Container(content=peers_card, col={"xs": 12, "md": 4}),
            ft.Column(
                spacing=14,
                col={"xs": 12, "md": 8},
                controls=[file_card, clip_card, log_card],
            ),
        ],
    )

    footer = ft.Row(
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        wrap=True,
        controls=[
            status_bar,
            ft.Text(
                f"World v{APP_VERSION}  •  Автор и издатель: {AUTHOR_NAME}  •  Только LAN (RFC1918)",
                size=11,
                color=TEXT_MUTED,
            ),
        ],
    )

    page.add(
        ft.Column(
            spacing=14,
            controls=[header_card, main_grid, footer],
        )
    )

    # ── ОБРАБОТКА СОБЫТИЙ СЕТЕВОГО ЯДРА В ASYNC-ЦИКЛЕ FLET ──────────────────

    async def process_network_events():
        while True:
            ev_type, payload = await event_queue.get()
            if ev_type == "log":
                append_log(payload["msg"])
                page.update()
            elif ev_type == "peers":
                state["peers"] = payload["peers"]
                render_peers()
            elif ev_type == "progress":
                progress_bar.value = max(0.0, min(1.0, payload["ratio"]))
                progress_label.value = f"Передача: {payload['filename']} — {payload['pct']}%"
                progress_label.color = ACCENT_BLUE
                page.update()
            elif ev_type == "file_received":
                progress_bar.value = 1.0
                fname = payload["filename"]
                fsize = format_bytes(payload["size"])
                progress_label.value = f"Получен: {fname} ({fsize} • SHA256: {payload['sha']})"
                progress_label.color = ACCENT_MINT
                await show_status(f"Получен файл {fname} от {payload['sender']}", ACCENT_MINT)
            elif ev_type == "text_received":
                text_input.value = payload["text"]
                await ft.Clipboard().set(payload["text"])
                await show_status(f"Получен текст от {payload['sender']} (скопирован в буфер)", ACCENT_MINT)

    page.run_task(process_network_events)

    # Загружаем сохранённые ручные IP-адреса
    try:
        raw_saved = await ft.SharedPreferences().get(PREFS_MANUAL_KEY)
        if raw_saved:
            for saved_ip in json.loads(raw_saved):
                node.add_manual_peer(saved_ip, silent=True)
    except Exception:
        pass

    node.start()
    ip_badge_text.value = f"IP: {node.local_ip}"
    state["peers"] = node.get_merged_peers()
    render_peers()


if __name__ == "__main__":
    ft.run(main)
