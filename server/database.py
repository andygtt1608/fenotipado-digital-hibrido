from __future__ import annotations

import sqlite3
from pathlib import Path


SERVER_DIR = Path(__file__).resolve().parent
DB_PATH = SERVER_DIR / "fenotipado_server.db"


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def session_exists(
    participant_id: str,
    session_id: str,
) -> bool:
    """
    Comprueba si una sesión ya fue almacenada en el servidor.
    """

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT 1
            FROM sessions
            WHERE participant_id = ?
              AND session_id = ?
            LIMIT 1
            """,
            (
                participant_id,
                session_id,
            ),
        ).fetchone()

    return row is not None


def _ensure_session_columns(connection: sqlite3.Connection) -> None:
    """
    Agrega columnas nuevas a instalaciones existentes sin eliminar
    las sesiones que ya están almacenadas.
    """

    existing_columns = {
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(sessions)"
        ).fetchall()
    }

    new_columns = {
        "task_difficulty": "TEXT",
        "condition": "TEXT",
        "nback_form": "TEXT",
        "task_version": "TEXT",

        # Trazabilidad metodológica
        "pipeline_version": "TEXT",
        "feature_version": "TEXT",
        "summary_version": "TEXT",
        "iad_version": "TEXT",

        # Calidad de la observación
        "window_count": "INTEGER",
        "observed_duration_sec": "REAL",
        "observation_quality": "TEXT",
        "observation_quality_reason": "TEXT",

        # Indicadores procesados
        "iad_score": "REAL",
        "behavioral_load_score": "REAL",
        "activity_score": "REAL",
    }

    for column_name, column_type in new_columns.items():
        if column_name not in existing_columns:
            connection.execute(
                f"ALTER TABLE sessions "
                f"ADD COLUMN {column_name} {column_type}"
            )


def initialize_database() -> None:
    """
    Crea las tablas necesarias del servidor y aplica
    migraciones simples cuando sea necesario.
    """

    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                participant_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                task_type TEXT NOT NULL,
                task_difficulty TEXT,
                condition TEXT,
                study_phase TEXT NOT NULL,
                nback_form TEXT,
                task_version TEXT,
                received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                UNIQUE(participant_id, session_id)
            )
            """
        )

        _ensure_session_columns(connection)

        connection.commit()


def save_session(
    participant_id: str,
    session_id: str,
    task_type: str,
    task_difficulty: str,
    condition: str,
    study_phase: str,
    nback_form: str = "",
    task_version: str = "legacy",

    # Trazabilidad metodológica
    pipeline_version: str = "",
    feature_version: str = "",
    summary_version: str = "",
    iad_version: str = "",

    # Calidad de observación
    window_count: int = 0,
    observed_duration_sec: float = 0.0,
    observation_quality: str = "",
    observation_quality_reason: str = "",

    # Indicadores procesados
    iad_score: float = 0.0,
    behavioral_load_score: float = 0.0,
    activity_score: float = 0.0,
) -> bool:
    
    """
    Guarda los metadatos experimentales y los indicadores
    procesados de una sesión recibida.
    """

    if session_exists(participant_id, session_id):
        return False

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO sessions (
                participant_id,
                session_id,
                task_type,
                task_difficulty,
                condition,
                study_phase,
                nback_form,
                task_version,
                pipeline_version,
                feature_version,
                summary_version,
                iad_version,
                window_count,
                observed_duration_sec,
                observation_quality,
                observation_quality_reason,
                iad_score,
                behavioral_load_score,
                activity_score
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            (
                participant_id,
                session_id,
                task_type,
                task_difficulty,
                condition,
                study_phase,
                nback_form,
                task_version,
                pipeline_version,
                feature_version,
                summary_version,
                iad_version,
                window_count,
                observed_duration_sec,
                observation_quality,
                observation_quality_reason,
                iad_score,
                behavioral_load_score,
                activity_score,
            ),
        )

        connection.commit()

    return True