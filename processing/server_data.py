"""
Lectura de los datos recibidos por el servidor (despliegue híbrido)
para el panel del investigador.

El panel corre en la misma PC que el servidor y lee la base SQLite
en modo de solo lectura; no expone nada a la red.
"""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent
SERVER_DIR = BASE_DIR / "server"


def _env_value(name: str, default: Path) -> Path:
    if os.environ.get(name):
        return Path(os.environ[name])

    env_file = SERVER_DIR / ".env"

    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith(f"{name}="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                if value:
                    return Path(value)

    return default


def server_db_path() -> Path:
    return _env_value("FENO_DB_PATH", SERVER_DIR / "fenotipado_server.db")


def server_uploads_dir() -> Path:
    return _env_value("FENO_UPLOADS_DIR", SERVER_DIR / "uploads")


def _connect_read_only(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def load_server_summaries() -> pd.DataFrame:
    """
    Una fila por sesión recibida, con el resumen completo
    (extra_metrics expandido) y las columnas 'modality' y
    'received_at'.
    """

    path = server_db_path()

    if not path.exists():
        return pd.DataFrame()

    try:
        with _connect_read_only(path) as connection:
            rows = connection.execute("SELECT * FROM sessions").fetchall()
    except sqlite3.Error:
        return pd.DataFrame()

    records = []

    for row in rows:
        record = dict(row)
        extra = record.pop("extra_metrics", None)
        record.pop("id", None)

        if extra:
            try:
                for key, value in json.loads(extra).items():
                    record.setdefault(key, value)
            except ValueError:
                pass

        records.append(record)

    return pd.DataFrame(records)


def server_arco_requests() -> pd.DataFrame:
    path = server_db_path()

    if not path.exists():
        return pd.DataFrame()

    try:
        with _connect_read_only(path) as connection:
            rows = connection.execute(
                "SELECT received_at, participant_id, request_id, right_type, "
                "notes, modality FROM arco_requests ORDER BY received_at DESC"
            ).fetchall()
    except sqlite3.Error:
        return pd.DataFrame()

    return pd.DataFrame([dict(r) for r in rows])


def server_form_responses(kind: str) -> pd.DataFrame:
    """
    Respuestas de un cuestionario enviadas por Google Forms al servidor,
    con las mismas columnas que la descarga en CSV de Google
    ("Marca temporal", "Número de participante", títulos de preguntas).
    """

    path = server_db_path()

    if not path.exists():
        return pd.DataFrame()

    try:
        with _connect_read_only(path) as connection:
            rows = connection.execute(
                "SELECT participant_id, submitted_at, answers_json "
                "FROM form_responses WHERE kind = ?",
                (kind,),
            ).fetchall()
    except sqlite3.Error:
        return pd.DataFrame()

    records = []

    for row in rows:
        try:
            answers = json.loads(row["answers_json"])
        except ValueError:
            continue
        record = {str(k): "" if v is None else str(v) for k, v in answers.items()}
        record["Marca temporal"] = row["submitted_at"]
        record["Número de participante"] = row["participant_id"]
        records.append(record)

    return pd.DataFrame(records).fillna("") if records else pd.DataFrame()


def server_participants() -> pd.DataFrame:
    path = server_db_path()

    if not path.exists():
        return pd.DataFrame()

    try:
        with _connect_read_only(path) as connection:
            rows = connection.execute(
                "SELECT participant_id, status, modality, created_at FROM participants"
            ).fetchall()
    except sqlite3.Error:
        return pd.DataFrame()

    return pd.DataFrame([dict(r) for r in rows])


def server_raw_files(kind: str = "session") -> list[Path]:
    """
    Registros crudos subidos por los equipos, uno por sesión:
      kind="session" -> eventos de teclado y mouse (raw__session_*.csv)
      kind="window"  -> cambios de aplicación (raw__window_session_*.csv)
    La carpeta de cada archivo indica participante y sesión:
      server/uploads/P012/S001/raw__session_20261022_101500.csv
    """

    uploads = server_uploads_dir()

    if not uploads.exists():
        return []

    pattern = "raw__window_session_*.csv" if kind == "window" else "raw__session_*.csv"

    return sorted(uploads.glob(f"P*/S*/{pattern}"))


def server_task_files() -> list[Path]:
    """Resultados de tarea subidos por los equipos (tasks__*.csv)."""

    uploads = server_uploads_dir()

    if not uploads.exists():
        return []

    return sorted(uploads.glob("P*/S*/tasks__*.csv"))
