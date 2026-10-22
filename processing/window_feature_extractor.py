"""
window_feature_extractor.py
Procesa window_session_*.csv y genera métricas de distractores.

Uso:
  python processing/window_feature_extractor.py data/raw/window_session_YYYYMMDD_HHMMSS.csv

Salida:
  data/processed/window_session_YYYYMMDD_HHMMSS_window_features.csv
"""

from __future__ import annotations

import csv
import os
import sys
from pathlib import Path


DISTRACTOR_CLASSES = {"possible_distractor"}
TASK_CLASSES = {"task_related"}


def main() -> int:
    if len(sys.argv) < 2:
        print("Uso: python processing/window_feature_extractor.py data/raw/window_session_*.csv")
        return 2

    in_path = Path(sys.argv[1])

    if not in_path.exists():
        print(f"ERROR: No existe el archivo: {in_path}")
        return 1

    out_dir = Path("data") / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)

    base_name = in_path.stem
    out_path = out_dir / f"{base_name}_window_features.csv"

    rows = []

    with open(in_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                row["ts_rel_ms"] = int(row["ts_rel_ms"])
            except Exception:
                continue
            rows.append(row)

    if not rows:
        print("No hay filas válidas.")
        return 1

    rows = sorted(rows, key=lambda r: r["ts_rel_ms"])

    total_duration_ms = rows[-1]["ts_rel_ms"] - rows[0]["ts_rel_ms"]
    if total_duration_ms <= 0:
        total_duration_ms = 1

    window_change_count = len(rows)
    possible_distractor_count = 0
    task_related_count = 0
    other_count = 0

    time_in_distractor_ms = 0
    time_in_task_related_ms = 0
    time_in_other_ms = 0

    app_counts = {}
    distractor_apps = {}

    for i, row in enumerate(rows):
        classification = row.get("classification", "other")
        app_name = row.get("app_name", "unknown")

        if i < len(rows) - 1:
            duration_ms = rows[i + 1]["ts_rel_ms"] - row["ts_rel_ms"]
        else:
            duration_ms = 0

        app_counts[app_name] = app_counts.get(app_name, 0) + 1

        if classification in DISTRACTOR_CLASSES:
            possible_distractor_count += 1
            time_in_distractor_ms += duration_ms
            distractor_apps[app_name] = distractor_apps.get(app_name, 0) + 1

        elif classification in TASK_CLASSES:
            task_related_count += 1
            time_in_task_related_ms += duration_ms

        else:
            other_count += 1
            time_in_other_ms += duration_ms

    distractor_ratio = time_in_distractor_ms / total_duration_ms
    task_related_ratio = time_in_task_related_ms / total_duration_ms
    other_ratio = time_in_other_ms / total_duration_ms

    top_app = max(app_counts, key=app_counts.get) if app_counts else "none"
    top_distractor_app = (
        max(distractor_apps, key=distractor_apps.get)
        if distractor_apps
        else "none"
    )

    result = {
        "source_file": in_path.name,
        "total_duration_ms": total_duration_ms,
        "total_duration_sec": round(total_duration_ms / 1000, 3),

        "window_change_count": window_change_count,
        "possible_distractor_count": possible_distractor_count,
        "task_related_count": task_related_count,
        "other_count": other_count,

        "time_in_distractor_ms": time_in_distractor_ms,
        "time_in_task_related_ms": time_in_task_related_ms,
        "time_in_other_ms": time_in_other_ms,

        "distractor_ratio": round(distractor_ratio, 3),
        "task_related_ratio": round(task_related_ratio, 3),
        "other_ratio": round(other_ratio, 3),

        "top_app": top_app,
        "top_distractor_app": top_distractor_app,
    }

    with open(out_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(result.keys()))
        writer.writeheader()
        writer.writerow(result)

    print(f"✅ Métricas de ventana guardadas en: {out_path}")
    print()
    print("Resumen:")
    print(f"- Cambios de ventana: {window_change_count}")
    print(f"- Posibles distractores: {possible_distractor_count}")
    print(f"- Tiempo en distractores: {round(time_in_distractor_ms / 1000, 2)} s")
    print(f"- Ratio distractor: {round(distractor_ratio, 3)}")
    print(f"- App más frecuente: {top_app}")
    print(f"- Distractor principal: {top_distractor_app}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())