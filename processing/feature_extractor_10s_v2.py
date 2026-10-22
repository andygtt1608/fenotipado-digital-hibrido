"""
feature_extractor_10s_v2.py
Lee session_*.csv generado por logger_v2.py y genera métricas por ventana de 10s.

Uso:
  python feature_extractor_10s_v2.py data/session_YYYYMMDD_HHMMSS.csv

Salida:
  data/session_YYYYMMDD_HHMMSS_features_10s_v2.csv
"""

from __future__ import annotations

import csv
import math
import os
import sys
from collections import defaultdict
from dataclasses import dataclass
from typing import Optional
from pathlib import Path


WINDOW_MS = 10_000
WINDOW_SEC = WINDOW_MS / 1000


@dataclass
class KeyState:
    press_ts: int


def safe_float(x: float) -> float:
    return x if math.isfinite(x) else 0.0


def parse_extra(extra: str) -> dict[str, str]:
    result = {}
    for part in extra.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            result[k.strip()] = v.strip()
    return result


def main() -> int:
    if len(sys.argv) < 2:
        print("Uso: python feature_extractor_10s_v2.py data/session_*.csv")
        return 2

    in_path = Path(sys.argv[1])
    processed_dir = Path("data") / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)
    out_path = processed_dir / f"{in_path.stem}_features_10s_v2.csv"

    pressed_keys: dict[str, KeyState] = {}
    last_key_release_ts: Optional[int] = None

    last_mouse_move_ts: Optional[int] = None
    last_mouse_x: Optional[int] = None
    last_mouse_y: Optional[int] = None
    last_mouse_speed: Optional[float] = None

    win_start = 0
    win_end = WINDOW_MS

    def new_acc():
        return {
            "keys_press_count": 0,
            "key_cat_counts": defaultdict(int),

            "dwell_sum": 0,
            "dwell_n": 0,
            "flight_sum": 0,
            "flight_n": 0,
            "pause_count_1s": 0,

            "mouse_move_count": 0,
            "mouse_dist_px": 0.0,
            "mouse_speed_sum_px_s": 0.0,
            "mouse_speed_n": 0,
            "mouse_idle_ms": 0,

            "mouse_acceleration_sum_px_s2": 0.0,
            "mouse_acceleration_n": 0,
            "mouse_acceleration_values": [],

            "click_count": 0,
            "scroll_sum_dy": 0,

            "participant_id": "unknown",
            "session_id": "unknown",
            "active_task": "unknown",
            "task_difficulty": "unknown",
            "condition": "unknown",
        }

    current_context = {
        "participant_id": "unknown",
        "session_id": "unknown",
        "difficulty": "unknown",
        "condition": "unknown",
    }

    acc = new_acc()
    out_rows = []

    def flush_window():
        dwell_mean = acc["dwell_sum"] / acc["dwell_n"] if acc["dwell_n"] else 0.0
        flight_mean = acc["flight_sum"] / acc["flight_n"] if acc["flight_n"] else 0.0
        mouse_speed_mean = (
            acc["mouse_speed_sum_px_s"] / acc["mouse_speed_n"]
            if acc["mouse_speed_n"]
            else 0.0
        )

        mouse_acceleration_mean = (
            acc["mouse_acceleration_sum_px_s2"] / acc["mouse_acceleration_n"]
            if acc["mouse_acceleration_n"]
            else 0.0
        )

        acc_values = acc["mouse_acceleration_values"]
        if len(acc_values) > 1:
            acc_mean = sum(acc_values) / len(acc_values)
            mouse_acceleration_std = math.sqrt(
                sum((v - acc_mean) ** 2 for v in acc_values) / len(acc_values)
            )
        else:
            mouse_acceleration_std = 0.0

        keys = acc["keys_press_count"]
        backspace = acc["key_cat_counts"]["backspace"]
        mouse_moves = acc["mouse_move_count"]
        clicks = acc["click_count"]
        pauses = acc["pause_count_1s"]
        idle_ms = acc["mouse_idle_ms"]

        typing_rate_keys_per_min = keys * (60 / WINDOW_SEC)
        backspace_ratio = backspace / keys if keys else 0.0
        pause_ratio = pauses / keys if keys else 0.0
        mouse_idle_ratio = min (
            1.0,
            idle_ms / WINDOW_MS
        )
        mean_distance_per_move = acc["mouse_dist_px"] / mouse_moves if mouse_moves else 0.0
        click_rate_per_min = clicks * (60 / WINDOW_SEC)

        interaction_density = keys + mouse_moves + clicks + abs(acc["scroll_sum_dy"])

        possible_inattention_flag = 1 if (
            keys <= 2 and
            mouse_moves <= 2 and
            idle_ms >= 7000
        ) else 0

        possible_typing_strain_flag = 1 if (
            pause_ratio >= 0.30 or
            backspace_ratio >= 0.20 or
            flight_mean >= 800
        ) else 0

        low_interaction_flag = 1 if (
            keys <= 2
            and mouse_moves <= 2
            and clicks == 0
            and idle_ms >= 7000
        ) else 0

        possible_inattention_flag = low_interaction_flag

        return {
            "participant_id": acc["participant_id"],
            "session_id": acc["session_id"],
            "task": acc["active_task"],
            "task_difficulty": acc["task_difficulty"],
            "condition": acc["condition"],

            "win_start_ms": win_start,
            "win_end_ms": win_end,

            "keys_press_count": keys,
            "alnum_press_count": acc["key_cat_counts"]["alnum"],
            "backspace_press_count": backspace,
            "enter_press_count": acc["key_cat_counts"]["enter"],
            "space_press_count": acc["key_cat_counts"]["space"],
            "arrow_press_count": acc["key_cat_counts"]["arrow"],
            "ctrl_press_count": acc["key_cat_counts"]["ctrl"],
            "shift_press_count": acc["key_cat_counts"]["shift"],
            "alt_press_count": acc["key_cat_counts"]["alt"],
            "tab_press_count": acc["key_cat_counts"]["tab"],

            "dwell_mean_ms": round(safe_float(dwell_mean), 3),
            "flight_mean_ms": round(safe_float(flight_mean), 3),
            "pause_count_1s": pauses,

            "mouse_move_count": mouse_moves,
            "mouse_dist_px": round(safe_float(acc["mouse_dist_px"]), 3),
            "mouse_speed_mean_px_s": round(safe_float(mouse_speed_mean), 3),
            "mouse_acceleration_mean_px_s2": round(safe_float(mouse_acceleration_mean), 3),
            "mouse_acceleration_std_px_s2": round(safe_float(mouse_acceleration_std), 3),
            "mouse_idle_ms": idle_ms,
            "click_count": clicks,
            "scroll_sum_dy": acc["scroll_sum_dy"],

            "typing_rate_keys_per_min": round(safe_float(typing_rate_keys_per_min), 3),
            "backspace_ratio": round(safe_float(backspace_ratio), 3),
            "pause_ratio": round(safe_float(pause_ratio), 3),
            "mouse_idle_ratio": round(safe_float(mouse_idle_ratio), 3),
            "mean_distance_per_move": round(safe_float(mean_distance_per_move), 3),
            "click_rate_per_min": round(safe_float(click_rate_per_min), 3),
            "interaction_density": round(safe_float(interaction_density), 3),

            "low_interaction_flag": low_interaction_flag,
            "possible_inattention_flag": possible_inattention_flag,
            "possible_typing_strain_flag": possible_typing_strain_flag,
        }

    with open(in_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)

        for ev in reader:
            ts = int(ev["ts_rel_ms"])
            et = ev["event_type"]
            item = ev["item"]
            action = ev["action"]
            extra = ev.get("extra", "")

            while ts >= win_end:
                out_rows.append(flush_window())
                win_start = win_end
                win_end = win_start + WINDOW_MS
                acc = new_acc()

                acc["active_task"] = current_context["task"]
                acc["participant_id"] = current_context["participant_id"]
                acc["session_id"] = current_context["session_id"]
                acc["task_difficulty"] = current_context["difficulty"]
                acc["condition"] = current_context["condition"]

            extra_data = parse_extra(extra)

            if "task" in extra_data:
                current_context["task"] = extra_data["task"]

            if "participant_id" in extra_data:
                current_context["participant_id"] = extra_data["participant_id"]  

            if "session_id" in extra_data:
                current_context["session_id"] = extra_data["session_id"]

            if "difficulty" in extra_data:
                current_context["difficulty"] = extra_data["difficulty"]

            if "condition" in extra_data:
                current_context["condition"] = extra_data["condition"]

            acc["active_task"] = current_context["task"]
            acc["participant_id"] = current_context["participant_id"]
            acc["session_id"] = current_context["session_id"]
            acc["task_difficulty"] = current_context["difficulty"]
            acc["condition"] = current_context["condition"]                 

            if et == "keyboard":
                if action == "press":
                    acc["keys_press_count"] += 1
                    acc["key_cat_counts"][item] += 1

                    if last_key_release_ts is not None:
                        flight_time = ts - last_key_release_ts
                        if flight_time > 0:
                            acc["flight_sum"] += flight_time
                            acc["flight_n"] += 1
                            if flight_time >= 1000:
                                acc["pause_count_1s"] += 1

                    pressed_keys[item] = KeyState(press_ts=ts)

                elif action == "release":
                    st = pressed_keys.get(item)
                    if st is not None:
                        dwell_time = ts - st.press_ts
                        if dwell_time > 0:
                            acc["dwell_sum"] += dwell_time
                            acc["dwell_n"] += 1
                        pressed_keys.pop(item, None)

                    last_key_release_ts = ts

            elif et == "mouse":
                if action == "move":
                    acc["mouse_move_count"] += 1

                    x_raw = ev.get("x", "")
                    y_raw = ev.get("y", "")

                    if x_raw != "" and y_raw != "":
                        x = int(float(x_raw))
                        y = int(float(y_raw))

                        if (
                            last_mouse_x is not None
                            and last_mouse_y is not None
                            and last_mouse_move_ts is not None
                        ):
                            dx = x - last_mouse_x
                            dy = y - last_mouse_y
                            dist = math.hypot(dx, dy)
                            dt_ms = ts - last_mouse_move_ts

                            if dt_ms > 0:
                                dt_sec = dt_ms / 1000.0

                                acc["mouse_dist_px"] += dist
                                
                                speed = dist / dt_sec
                                acc["mouse_speed_sum_px_s"] += speed
                                acc["mouse_speed_n"] += 1

                                if last_mouse_speed is not None:
                                    acceleration = (speed - last_mouse_speed) / dt_sec
                                    acc["mouse_acceleration_sum_px_s2"] += acceleration
                                    acc["mouse_acceleration_n"] += 1
                                    acc["mouse_acceleration_values"].append(acceleration)
                                    
                                last_mouse_speed = speed

                                if dt_ms >= 1000:
                                    acc["mouse_idle_ms"] += dt_ms

                        last_mouse_x = x
                        last_mouse_y = y
                        last_mouse_move_ts = ts

                elif action == "click_press":
                    acc["click_count"] += 1

                elif action == "scroll":
                    dy_val = 0
                    if "dy" in extra_data:
                        try:
                            dy_val = int(extra_data["dy"])
                        except ValueError:
                            dy_val = 0
                    acc["scroll_sum_dy"] += dy_val

    out_rows.append(flush_window())

    if not out_rows:
        print("No se generaron filas.")
        return 1

    with open(out_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
        writer.writeheader()
        writer.writerows(out_rows)

    print(f"✅ Features guardadas en: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())