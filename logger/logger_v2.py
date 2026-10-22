"""
logger_v2.py
Captura teclado + mouse con timestamps (ms) y logging robusto.
- ts_rel_ms (perf_counter) + ts_epoch_ms + iso_datetime
- buffer (flush por lote)
- throttle de mouse move (reduce filas)
- marcadores experimentales: F9 start, F10 end, F8 pause/resume
- privacidad: NO guarda texto literal (categoriza teclas)
Detener: ESC
"""

from __future__ import annotations

import csv
import os
import time
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from pynput import keyboard, mouse

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "session_config.json"

def now_rel_ms() -> int:
    return int(time.perf_counter() * 1000)


def now_epoch_ms() -> int:
    return int(time.time() * 1000)


def now_iso_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class LogRow:
    ts_rel_ms: int
    ts_epoch_ms: int
    iso_dt: str
    event_type: str
    item: str
    action: str
    x: Optional[int] = None
    y: Optional[int] = None
    extra: str = ""


class InteractionLogger:
    def __init__(
        self,
        out_dir: str = "data",
        flush_every_rows: int = 300,
        flush_every_sec: float = 1.0,
        mouse_move_min_interval_ms: int = 15,  # ~66 Hz
        mouse_move_min_pixels: int = 2,
        store_raw_chars: bool = False,  # privacidad por defecto
    ) -> None:
        os.makedirs(out_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.filepath = os.path.join(out_dir, f"session_{stamp}.csv")

        self._f = open(self.filepath, "w", newline="", encoding="utf-8")
        self._w = csv.writer(self._f)
        self._w.writerow([
            "ts_rel_ms", "ts_epoch_ms", "iso_datetime",
            "event_type", "item", "action", "x", "y", "extra"
        ])

        self._start_rel_ms = now_rel_ms()
        self._running = True

        # buffering
        self._buf: list[list] = []
        self._flush_every_rows = flush_every_rows
        self._flush_every_sec = flush_every_sec
        self._last_flush_t = time.time()

        # mouse throttle
        self._mm_min_dt = mouse_move_min_interval_ms
        self._mm_min_px = mouse_move_min_pixels
        self._last_mm_t: int = 0
        self._last_x: Optional[int] = None
        self._last_y: Optional[int] = None

        # privacy + experiment state
        self._store_raw_chars = store_raw_chars
        self._paused = False

        # Información experimental
        self._config = self._load_session_config()

        self._participant_id = self._config.get("participant_id", "P000")
        self._session_id = self._config.get("session_id", "S000")
        self._current_task = self._config.get("task_type", "unknown")
        self._task_difficulty = self._config.get("task_difficulty", "unknown")
        self._condition = self._config.get("condition", "unknown")

        self._kb_listener = keyboard.Listener(
            on_press=self._on_key_press,
            on_release=self._on_key_release,
            suppress=False,
        )
        self._mouse_listener = mouse.Listener(
            on_move=self._on_move,
            on_click=self._on_click,
            on_scroll=self._on_scroll,
            suppress=False,
        )

        self._mark(
            "session", 
            "start", 
            extra=(
                f"file={os.path.basename(self.filepath)};"
                f"{self._event_context()}"
            )
        )

    def _load_session_config(self) -> dict:
        if CONFIG_PATH.exists():
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ No se pudo leer session_config.json: {e}")

        return{
            "participant_id": "P000",
            "session_id": "S000",
            "task_type": "unknown",
            "task_difficulty": "unknown",
            "condition": "unknown",
        }            

    def _rel_ms(self) -> int:
        return now_rel_ms() - self._start_rel_ms

    def _enqueue(self, row: LogRow) -> None:
        self._buf.append([
            row.ts_rel_ms, row.ts_epoch_ms, row.iso_dt,
            row.event_type, row.item, row.action, row.x, row.y, row.extra
        ])

        if len(self._buf) >= self._flush_every_rows:
            self._flush()
        elif (time.time() - self._last_flush_t) >= self._flush_every_sec:
            self._flush()

    def _flush(self) -> None:
        if not self._buf:
            return
        self._w.writerows(self._buf)
        self._buf.clear()
        self._f.flush()
        self._last_flush_t = time.time()

    def _mark(self, event_type: str, action: str, extra: str = "") -> None:
        self._enqueue(LogRow(
            ts_rel_ms=self._rel_ms(),
            ts_epoch_ms=now_epoch_ms(),
            iso_dt=now_iso_utc(),
            event_type=event_type,
            item=self._current_task,
            action=action,
            extra=extra
        ))

    def _event_context(self) -> str:
        return(
            f"task={self._current_task};"
            f"participant_id={self._participant_id};"
            f"session_id={self._session_id};"
            f"difficulty={self._task_difficulty};"
            f"condition={self._condition}"
        )    

    # ---------- keyboard ----------
    def _key_category(self, key: keyboard.Key | keyboard.KeyCode) -> str:
        if key == keyboard.Key.space:
            return "space"
        if key == keyboard.Key.enter:
            return "enter"
        if key == keyboard.Key.backspace:
            return "backspace"
        if key in (keyboard.Key.shift, keyboard.Key.shift_l, keyboard.Key.shift_r):
            return "shift"
        if key in (keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.ctrl_r):
            return "ctrl"
        if key in (keyboard.Key.alt, keyboard.Key.alt_l, keyboard.Key.alt_r, keyboard.Key.alt_gr):
            return "alt"
        if key in (keyboard.Key.left, keyboard.Key.right, keyboard.Key.up, keyboard.Key.down):
            return "arrow"
        if key == keyboard.Key.tab:
            return "tab"
        if key == keyboard.Key.esc:
            return "esc"

        if isinstance(key, keyboard.KeyCode) and key.char:
            return key.char if self._store_raw_chars else "alnum"

        return str(key).replace("Key.", "")

    def _on_key_press(self, key):
        # markers
        if key == keyboard.Key.f9:
            self._mark(
                "marker",
                "task_start",
                extra=f"F9;{self._event_context()}"
            )
            return None
        if key == keyboard.Key.f10:
            self._mark(
                "marker", 
                "task_end", 
                extra=f"F10;{self._event_context()}"
            )
            return None
        if key == keyboard.Key.f8:
            self._paused = not self._paused
            self._mark("marker", "pause" if self._paused else "resume", extra="F8")
            return None

        cat = self._key_category(key)

        if key == keyboard.Key.esc:
            self._enqueue(LogRow(self._rel_ms(), now_epoch_ms(), now_iso_utc(), "keyboard", cat, "press"))
            self.stop()
            return False

        if self._paused:
            return None

        self._enqueue(LogRow(
            ts_rel_ms=self._rel_ms(),
            ts_epoch_ms=now_epoch_ms(),
            iso_dt=now_iso_utc(),
            event_type="keyboard",
            item=cat,
            action="press",
            extra=self._event_context(),
        ))
        return None

    def _on_key_release(self, key):
        if self._paused:
            return None
        cat = self._key_category(key)
        self._enqueue(LogRow(
            ts_rel_ms=self._rel_ms(),
            ts_epoch_ms=now_epoch_ms(),
            iso_dt=now_iso_utc(),
            event_type="keyboard",
            item=cat,
            action="release",
            extra=self._event_context(),
        ))
        return None

    # ---------- mouse ----------
    def _on_move(self, x: int, y: int):
        if self._paused:
            return

        t = self._rel_ms()
        if self._last_mm_t and (t - self._last_mm_t) < self._mm_min_dt:
            return

        if self._last_x is not None and self._last_y is not None:
            if abs(x - self._last_x) < self._mm_min_px and abs(y - self._last_y) < self._mm_min_px:
                return

        self._last_mm_t = t
        self._last_x, self._last_y = x, y

        self._enqueue(LogRow(
            ts_rel_ms=t,
            ts_epoch_ms=now_epoch_ms(),
            iso_dt=now_iso_utc(),
            event_type="mouse",
            item="move",
            action="move",
            x=x, y=y,
            extra=self._event_context(),
        ))

    def _on_click(self, x: int, y: int, button: mouse.Button, pressed: bool):
        if self._paused:
            return
        action = "press" if pressed else "release"
        self._enqueue(LogRow(
            ts_rel_ms=self._rel_ms(),
            ts_epoch_ms=now_epoch_ms(),
            iso_dt=now_iso_utc(),
            event_type="mouse",
            item=str(button).replace("Button.", ""),
            action=f"click_{action}",
            x=x, y=y,
            extra=self._event_context(),
        ))

    def _on_scroll(self, x: int, y: int, dx: int, dy: int):
        if self._paused:
            return
        self._enqueue(LogRow(
            ts_rel_ms=self._rel_ms(),
            ts_epoch_ms=now_epoch_ms(),
            iso_dt=now_iso_utc(),
            event_type="mouse",
            item="scroll",
            action="scroll",
            x=x, y=y,
            extra=(
                f"dx={dx};dy={dy};"
                f"{self._event_context()}"
            ),
        ))

    # ---------- control ----------
    def start(self):
        print("✅ Logger iniciado")
        print(f"📝 Archivo: {self.filepath}")
        print("⛔ ESC detener | ▶ F9 start / F10 end | ⏸ F8 pause/resume")

        self._kb_listener.start()
        self._mouse_listener.start()

        try:
            while self._running:
                time.sleep(0.2)
                if (time.time() - self._last_flush_t) >= self._flush_every_sec:
                    self._flush()
        except KeyboardInterrupt:
            self.stop()

    def stop(self):
        if not self._running:
            return
        self._running = False
        print("\n🛑 Deteniendo…")
        self._mark("session", "stop")
        self._flush()

        try:
            self._kb_listener.stop()
        except Exception:
            pass
        try:
            self._mouse_listener.stop()
        except Exception:
            pass
        try:
            self._f.close()
        except Exception:
            pass

        print(f"✅ Guardado: {self.filepath}")


def main() -> int:
    InteractionLogger(out_dir="data/raw").start()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())