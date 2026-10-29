from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


SERVER_DIR = Path(__file__).resolve().parent
DB_PATH = SERVER_DIR / "fenotipado_server.db"


def configure(db_path: Path) -> None:
    """Permite que la API (o las pruebas) indiquen otra ruta de base."""

    global DB_PATH
    DB_PATH = Path(db_path)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ============================================================
# ESQUEMA Y MIGRACIONES
# ============================================================

SESSION_COLUMNS = {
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

    # Despliegue híbrido
    "modality": "TEXT",          # etiqueta de la clave de dispositivo
    "extra_metrics": "TEXT",     # resumen completo en JSON
}


def _ensure_session_columns(connection: sqlite3.Connection) -> None:
    """
    Agrega columnas nuevas a instalaciones existentes sin eliminar
    las sesiones que ya están almacenadas.
    """

    existing_columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(sessions)").fetchall()
    }

    for column_name, column_type in SESSION_COLUMNS.items():
        if column_name not in existing_columns:
            connection.execute(
                f"ALTER TABLE sessions ADD COLUMN {column_name} {column_type}"
            )


def initialize_database() -> None:
    with get_connection() as connection:
        connection.execute("PRAGMA journal_mode = WAL")

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS participants (
                participant_id   TEXT PRIMARY KEY,
                access_code_hash TEXT NOT NULL UNIQUE,
                status           TEXT NOT NULL DEFAULT 'active',
                modality         TEXT,
                created_at       TEXT NOT NULL,
                cancelled_at     TEXT
            )
            """
        )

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

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS arco_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                participant_id TEXT NOT NULL,
                request_id TEXT NOT NULL,
                right_type TEXT NOT NULL,
                notes TEXT,
                requested_at TEXT NOT NULL,
                modality TEXT,
                received_at TEXT NOT NULL,

                UNIQUE(participant_id, request_id, requested_at)
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS form_responses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,
                participant_id TEXT NOT NULL,
                response_id TEXT NOT NULL UNIQUE,
                submitted_at TEXT NOT NULL,
                answers_json TEXT NOT NULL,
                received_at TEXT NOT NULL
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS session_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                participant_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                file_name TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                received_at TEXT NOT NULL,

                UNIQUE(participant_id, session_id, file_name)
            )
            """
        )

        connection.commit()


# ============================================================
# PARTICIPANTES
# ============================================================

_PID_RE = re.compile(r"^P(\d+)$")
_SID_RE = re.compile(r"^S(\d+)$")


def _max_participant_number(connection: sqlite3.Connection) -> int:
    numbers = []

    for table in ("participants", "sessions"):
        for row in connection.execute(f"SELECT DISTINCT participant_id FROM {table}"):
            match = _PID_RE.match(row["participant_id"] or "")
            if match:
                numbers.append(int(match.group(1)))

    return max(numbers, default=0)


def create_participant(
    access_code_hash: str,
    modality: str,
    id_start: int = 1,
    participant_id: str | None = None,
) -> str:
    """
    Registra un participante. Si no se da participant_id, asigna el
    siguiente número nunca usado (incluye cancelados), empezando en
    id_start. Así dos equipos distintos nunca generan el mismo ID.
    """

    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")

        if participant_id is None:
            next_number = max(_max_participant_number(connection) + 1, id_start)
            participant_id = f"P{next_number:03d}"

        connection.execute(
            """
            INSERT INTO participants
                (participant_id, access_code_hash, status, modality, created_at)
            VALUES (?, ?, 'active', ?, ?)
            """,
            (participant_id, access_code_hash, modality, utc_now()),
        )

        connection.commit()

    return participant_id


def get_participant_by_code_hash(access_code_hash: str) -> sqlite3.Row | None:
    with get_connection() as connection:
        return connection.execute(
            "SELECT * FROM participants WHERE access_code_hash = ?",
            (access_code_hash,),
        ).fetchone()


def get_participant(participant_id: str) -> sqlite3.Row | None:
    with get_connection() as connection:
        return connection.execute(
            "SELECT * FROM participants WHERE participant_id = ?",
            (participant_id,),
        ).fetchone()


def list_participants() -> list[sqlite3.Row]:
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT p.*,
                   (SELECT COUNT(*) FROM sessions s
                    WHERE s.participant_id = p.participant_id) AS session_count
            FROM participants p
            ORDER BY p.participant_id
            """
        ).fetchall()


def cancel_participant(participant_id: str) -> dict:
    """
    Cancelación (derecho ARCO) en el servidor: borra sesiones y
    registros de archivos; conserva el ID como 'cancelled' para que
    nunca se reasigne a otra persona. El borrado de los archivos en
    disco lo hace quien llama (manage.py).
    """

    with get_connection() as connection:
        deleted_sessions = connection.execute(
            "DELETE FROM sessions WHERE participant_id = ?", (participant_id,)
        ).rowcount
        deleted_files = connection.execute(
            "DELETE FROM session_files WHERE participant_id = ?", (participant_id,)
        ).rowcount
        connection.execute(
            """
            UPDATE participants
            SET status = 'cancelled',
                cancelled_at = ?,
                access_code_hash = 'cancelled:' || participant_id
            WHERE participant_id = ?
            """,
            (utc_now(), participant_id),
        )
        connection.commit()

    return {"sessions": deleted_sessions, "files": deleted_files}


# ============================================================
# SESIONES
# ============================================================

def session_exists(participant_id: str, session_id: str) -> bool:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT 1 FROM sessions WHERE participant_id = ? AND session_id = ? LIMIT 1",
            (participant_id, session_id),
        ).fetchone()

    return row is not None


def next_session_id(participant_id: str) -> str:
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT session_id FROM sessions WHERE participant_id = ?",
            (participant_id,),
        ).fetchall()

    numbers = [
        int(m.group(1))
        for m in (_SID_RE.match(r["session_id"] or "") for r in rows)
        if m
    ]

    return f"S{max(numbers, default=0) + 1:03d}"


def save_session(data: dict) -> bool:
    """
    Guarda los metadatos experimentales y los indicadores procesados.
    Devuelve False si la sesión ya existía (reenvío idempotente).
    """

    data = dict(data)

    if isinstance(data.get("extra_metrics"), dict):
        data["extra_metrics"] = json.dumps(data["extra_metrics"], ensure_ascii=False)

    columns = [
        "participant_id", "session_id", "task_type", "study_phase",
        *SESSION_COLUMNS.keys(),
    ]
    values = [data.get(column) for column in columns]
    placeholders = ", ".join("?" for _ in columns)

    try:
        with get_connection() as connection:
            connection.execute(
                f"INSERT INTO sessions ({', '.join(columns)}) VALUES ({placeholders})",
                values,
            )
            connection.commit()
    except sqlite3.IntegrityError:
        return False

    return True


def get_sessions_for_participant(participant_id: str) -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT session_id, task_type, task_difficulty, condition,
                   observed_duration_sec, observation_quality,
                   iad_score, behavioral_load_score, activity_score,
                   received_at
            FROM sessions
            WHERE participant_id = ?
            ORDER BY session_id
            """,
            (participant_id,),
        ).fetchall()

    return [dict(row) for row in rows]


def record_session_file(
    participant_id: str,
    session_id: str,
    file_name: str,
    sha256: str,
    size_bytes: int,
) -> None:
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO session_files
                (participant_id, session_id, file_name, sha256, size_bytes, received_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(participant_id, session_id, file_name)
            DO UPDATE SET sha256 = excluded.sha256,
                          size_bytes = excluded.size_bytes,
                          received_at = excluded.received_at
            """,
            (participant_id, session_id, file_name, sha256, size_bytes, utc_now()),
        )
        connection.commit()


# ============================================================
# SOLICITUDES ARCO ENVIADAS DESDE LA APP
# ============================================================

def save_arco_request(data: dict) -> bool:
    """Guarda una solicitud ARCO. False si ya se había recibido."""

    try:
        with get_connection() as connection:
            connection.execute(
                """
                INSERT INTO arco_requests
                    (participant_id, request_id, right_type, notes,
                     requested_at, modality, received_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["participant_id"],
                    data["request_id"],
                    data["right_type"],
                    data.get("notes", ""),
                    data["requested_at"],
                    data.get("modality", ""),
                    utc_now(),
                ),
            )
            connection.commit()
    except sqlite3.IntegrityError:
        return False

    return True


def list_arco_requests() -> list[sqlite3.Row]:
    with get_connection() as connection:
        return connection.execute(
            "SELECT * FROM arco_requests ORDER BY received_at DESC"
        ).fetchall()


# ============================================================
# RESPUESTAS DE LOS CUESTIONARIOS (GOOGLE FORMS)
# ============================================================

def save_form_response(data: dict) -> bool:
    """Guarda una respuesta de formulario. False si ya existía (reenvío)."""

    try:
        with get_connection() as connection:
            connection.execute(
                """
                INSERT INTO form_responses
                    (kind, participant_id, response_id, submitted_at, answers_json, received_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    data["kind"],
                    data["participant_id"],
                    data["response_id"],
                    data["submitted_at"],
                    json.dumps(data["answers"], ensure_ascii=False),
                    utc_now(),
                ),
            )
            connection.commit()
    except sqlite3.IntegrityError:
        return False

    return True


def forms_received(participant_id: str) -> dict:
    with get_connection() as connection:
        kinds = {
            row["kind"]
            for row in connection.execute(
                "SELECT DISTINCT kind FROM form_responses WHERE participant_id = ?",
                (participant_id,),
            )
        }

    return {"inicial": "inicial" in kinds, "final": "final" in kinds}
