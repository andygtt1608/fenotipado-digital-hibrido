"""
window_tracker.py
Registra cambios de ventana activa en Windows.

Uso:
  python logger/window_tracker.py
"""

from __future__ import annotations

import csv
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil
import win32gui
import win32process


BASE_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = BASE_DIR / "data" / "raw"
OUT_DIR.mkdir(parents=True, exist_ok=True)

POLL_INTERVAL_SEC = 0.5

ALLOWED_TASK_APPS = [
    "python.exe",
    "pythonw.exe",
    "code.exe",
    # App empaquetada: las tareas corren dentro de este ejecutable.
    "fenotipadodigital.exe",
]

# Privacidad: el título de la ventana (que puede contener asuntos de
# correo, nombres de chats o páginas visitadas) solo se usa en memoria
# para clasificar la ventana; NUNCA se guarda ni se imprime. La columna
# window_title se conserva vacía para mantener el mismo formato de archivo.
STORE_WINDOW_TITLE = False

POSSIBLE_DISTRACTOR_APPS = [
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "whatsapp.exe",
    "discord.exe",
    "telegram.exe",
    "spotify.exe",
]


def now_epoch_ms() -> int:
    return int(time.time() * 1000)


def now_iso_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_active_window_info():
    hwnd = win32gui.GetForegroundWindow()
    title = win32gui.GetWindowText(hwnd)

    _, pid = win32process.GetWindowThreadProcessId(hwnd)

    try:
        process = psutil.Process(pid)
        app_name = process.name().lower()
    except Exception:
        app_name = "unknown"

    return app_name, title


def classify_window(app_name: str, title: str) -> str:
    app = app_name.lower()
    title_l = title.lower()

    if app in ALLOWED_TASK_APPS:
        return "task_related"

    if app in POSSIBLE_DISTRACTOR_APPS:
        return "possible_distractor"

    if "youtube" in title_l or "facebook" in title_l or "instagram" in title_l:
        return "possible_distractor"

    return "other"


def main():
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_file = OUT_DIR / f"window_session_{stamp}.csv"

    print("🪟 Window Tracker iniciado")
    print(f"📝 Archivo: {out_file}")
    print("⛔ Ctrl + C para detener")

    start_perf = time.perf_counter()
    last_app = None
    last_title = None

    with open(out_file, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "ts_rel_ms",
            "ts_epoch_ms",
            "iso_datetime",
            "event_type",
            "app_name",
            "window_title",
            "classification"
        ])

        try:
            while True:
                app_name, title = get_active_window_info()

                if app_name != last_app or title != last_title:
                    ts_rel_ms = int((time.perf_counter() - start_perf) * 1000)
                    classification = classify_window(app_name, title)

                    writer.writerow([
                        ts_rel_ms,
                        now_epoch_ms(),
                        now_iso_utc(),
                        "window_change",
                        app_name,
                        title[:120] if STORE_WINDOW_TITLE else "",
                        classification
                    ])
                    f.flush()

                    print(f"[{classification}] {app_name}")

                    last_app = app_name
                    last_title = title

                time.sleep(POLL_INTERVAL_SEC)

        except KeyboardInterrupt:
            print("\n🛑 Window Tracker detenido")
            print(f"✅ Guardado: {out_file}")


if __name__ == "__main__":
    main()