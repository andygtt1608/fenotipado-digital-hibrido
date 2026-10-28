"""
Intentos de tarea que no se completaron (botón Cancelar, ventana cerrada,
aplicación interrumpida).

Una tarea se considera completada solo si generó su archivo de
resultados (data/processed/tasks/<tarea>_<sesión>_*.csv) durante el
intento. Si no, el intento no se registra como sesión, el protocolo no
avanza y el participante puede repetir la misma tarea.

Los registros crudos del intento se apartan en data/raw/incompletas/
(no se borran) y el intento se anota en
data/participants/incomplete_attempts.csv. El número de intentos
incompletos viaja con la sesión cuando por fin se completa
(intentos_incompletos), para poder reportarlo en la tesis.
"""

from __future__ import annotations

import csv
import shutil
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
TASK_RESULTS_DIR = BASE_DIR / "data" / "processed" / "tasks"
RAW_DIR = BASE_DIR / "data" / "raw"
INCOMPLETE_RAW_DIR = RAW_DIR / "incompletas"
ATTEMPTS_FILE = BASE_DIR / "data" / "participants" / "incomplete_attempts.csv"

FIELDNAMES = ["participant_id", "session_id", "task_type", "started_at", "recorded_at"]


def task_result_files(task_type: str, session_id: str, since_epoch: float) -> list[Path]:
    if not TASK_RESULTS_DIR.exists():
        return []

    return [
        path
        for path in TASK_RESULTS_DIR.glob(f"{task_type}_{session_id}_*.csv")
        if not path.name.endswith("_trials.csv")
        and path.stat().st_mtime >= since_epoch - 1
    ]


def task_completed(task_type: str, session_id: str, since_epoch: float | None) -> bool:
    if since_epoch is None:
        return True  # sin referencia de tiempo no se puede saber: no bloquear
    return bool(task_result_files(task_type, session_id, since_epoch))


def set_aside_raw_files(since_epoch: float) -> list[Path]:
    """Mueve los registros crudos del intento a data/raw/incompletas/."""

    if not RAW_DIR.exists():
        return []

    moved = []
    INCOMPLETE_RAW_DIR.mkdir(parents=True, exist_ok=True)

    for path in RAW_DIR.glob("*.csv"):
        if (
            path.name.startswith(("session_", "window_session_"))
            and path.stat().st_mtime >= since_epoch - 2
        ):
            target = INCOMPLETE_RAW_DIR / path.name
            shutil.move(str(path), str(target))
            moved.append(target)

    return moved


def record_incomplete_attempt(
    participant_id: str,
    session_id: str,
    task_type: str,
    since_epoch: float,
) -> None:
    ATTEMPTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    exists = ATTEMPTS_FILE.exists()

    with open(ATTEMPTS_FILE, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        if not exists:
            writer.writeheader()
        writer.writerow({
            "participant_id": participant_id,
            "session_id": session_id,
            "task_type": task_type,
            "started_at": datetime.fromtimestamp(since_epoch).isoformat(timespec="seconds"),
            "recorded_at": datetime.now().isoformat(timespec="seconds"),
        })


def incomplete_attempts(participant_id: str, session_id: str) -> int:
    if not ATTEMPTS_FILE.exists():
        return 0

    with open(ATTEMPTS_FILE, encoding="utf-8", newline="") as f:
        return sum(
            1
            for row in csv.DictReader(f)
            if row.get("participant_id") == participant_id
            and row.get("session_id") == session_id
        )
