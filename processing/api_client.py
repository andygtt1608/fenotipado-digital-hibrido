"""
Cliente de la API de Fenotipado Digital (app de escritorio).

Configuración: config/client_config.json (ver client_config.example.json)
o variables de entorno FENO_SERVER_URL y FENO_DEVICE_KEY.

Si el servidor no responde, la sesión queda en una cola local
(data/pending_sync/) y se reenvía automáticamente después.
"""

from __future__ import annotations

import csv
import json
import os
import time
from pathlib import Path

import requests


BASE_DIR = Path(__file__).resolve().parent.parent
CLIENT_CONFIG_PATH = BASE_DIR / "config" / "client_config.json"
SUMMARY_DIR = BASE_DIR / "data" / "processed" / "summaries"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
RAW_DIR = BASE_DIR / "data" / "raw"

# Prefijo con el que se guardan en el servidor los registros crudos.
RAW_PREFIX = "raw__"
PENDING_DIR = BASE_DIR / "data" / "pending_sync"

TIMEOUT_SEC = 15

# Campos que la API acepta como columnas propias; el resto del resumen
# viaja en extra_metrics.
_TEXT_FIELDS = [
    "participant_id", "session_id", "task_type", "task_difficulty", "condition",
    "study_phase", "nback_form", "task_version", "pipeline_version",
    "feature_version", "summary_version", "iad_version",
    "observation_quality", "observation_quality_reason",
]
_INT_FIELDS = ["window_count"]
_FLOAT_FIELDS = [
    "observed_duration_sec", "iad_score", "behavioral_load_score", "activity_score",
]


class ServerUnavailable(Exception):
    """El servidor no respondió (sin red, PC apagada, túnel caído)."""


class ServerRejected(Exception):
    """El servidor respondió con un error (código inválido, etc.)."""


# ============================================================
# CONFIGURACIÓN
# ============================================================

def load_client_config() -> dict:
    config = {
        "server_url": "http://127.0.0.1:8000",
        "device_key": "",
        "require_server_registration": True,
        "upload_processed_files": True,
        "upload_raw_files": True,
    }

    if CLIENT_CONFIG_PATH.exists():
        with open(CLIENT_CONFIG_PATH, encoding="utf-8") as f:
            config.update(json.load(f))

    config["server_url"] = os.environ.get("FENO_SERVER_URL", config["server_url"]).rstrip("/")
    config["device_key"] = os.environ.get("FENO_DEVICE_KEY", config["device_key"])

    return config


def _request(method: str, path: str, **kwargs) -> requests.Response:
    config = load_client_config()

    headers = kwargs.pop("headers", {})
    headers["X-Device-Key"] = config["device_key"]

    try:
        response = requests.request(
            method,
            f"{config['server_url']}{path}",
            headers=headers,
            timeout=TIMEOUT_SEC,
            **kwargs,
        )
    except requests.RequestException as error:
        raise ServerUnavailable(str(error)) from error

    # 5xx: servidor o túnel caído. 429: límite temporal. Ambos se reintentan.
    if response.status_code >= 500 or response.status_code == 429:
        raise ServerUnavailable(f"HTTP {response.status_code}")

    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise ServerRejected(f"{detail} (HTTP {response.status_code})")

    return response


def check_server() -> bool:
    try:
        return _request("GET", "/health").ok
    except (ServerUnavailable, ServerRejected):
        return False


# ============================================================
# PARTICIPANTES
# ============================================================

def register_participant_remote() -> dict:
    """Pide al servidor un participant_id y un código nuevos."""
    return _request("POST", "/api/participants").json()


def verify_participant_remote(access_code: str) -> dict | None:
    """
    Devuelve {"participant_id", "next_session_id"} o None si el
    código no existe. Lanza ServerUnavailable si no hay conexión.
    """

    try:
        return _request(
            "POST",
            "/api/participants/verify",
            json={"access_code": access_code},
        ).json()
    except ServerRejected as error:
        if "HTTP 404" in str(error):
            return None
        raise


# ============================================================
# SESIONES
# ============================================================

def load_session_summary(participant_id: str, session_id: str, task_type: str) -> dict:
    summary_path = SUMMARY_DIR / f"summary_{participant_id}_{session_id}_{task_type}.csv"

    if not summary_path.exists():
        raise FileNotFoundError(f"No se encontró el resumen de la sesión: {summary_path}")

    with open(summary_path, "r", encoding="utf-8", newline="") as f:
        summary = next(csv.DictReader(f), None)

    if summary is None:
        raise ValueError(f"El archivo de resumen está vacío: {summary_path}")

    return summary


def _to_number(value):
    try:
        number = float(value)
        return int(number) if number.is_integer() else number
    except (TypeError, ValueError):
        return value


def build_payload(summary: dict, access_code: str) -> dict:
    payload: dict = {"access_code": access_code}

    for field in _TEXT_FIELDS:
        payload[field] = summary.get(field) or ""

    payload["task_version"] = payload["task_version"] or "legacy"

    for field in _INT_FIELDS:
        payload[field] = int(float(summary.get(field) or 0))

    for field in _FLOAT_FIELDS:
        payload[field] = float(summary.get(field) or 0)

    payload["extra_metrics"] = {
        key: _to_number(value)
        for key, value in summary.items()
        if key not in payload
    }

    # NASA-TLX de la sesión (carga percibida), si se respondió.
    try:
        from processing.nasa_tlx import load_tlx

        tlx = load_tlx(payload["participant_id"], payload["session_id"])
    except Exception:
        tlx = None

    if tlx:
        for key, value in tlx.items():
            if key.startswith("tlx_"):
                payload["extra_metrics"][key] = _to_number(value)

    # Intentos cancelados o interrumpidos antes de completar esta sesión.
    try:
        from processing.task_attempts import incomplete_attempts

        payload["extra_metrics"]["intentos_incompletos"] = incomplete_attempts(
            payload["participant_id"], payload["session_id"]
        )
    except Exception:
        pass

    # Constancia del consentimiento (versión del aviso y fecha de aceptación).
    try:
        from processing.consent_manager import latest_consent

        consent = latest_consent(payload["participant_id"])
    except Exception:
        consent = None

    payload["extra_metrics"]["consent_notice_version"] = (
        consent["notice_version"] if consent else ""
    )
    payload["extra_metrics"]["consent_timestamp"] = (
        consent["timestamp"] if consent else ""
    )

    return payload


def collect_session_files(
    since_epoch: float | None,
    include_raw: bool = True,
) -> list[str]:
    """
    Archivos generados durante la sesión:

    - Procesados: features por ventana de 10 s, métricas de ventanas,
      resultados de la tarea y resumen.
    - Crudos (include_raw): registro de eventos de teclado y mouse
      (session_*.csv) y de cambios de aplicación (window_session_*.csv).
      Son necesarios para calcular después métricas sobre la secuencia
      completa (jerk, curvatura, entropía) y para modelos de series de
      tiempo. No contienen el texto escrito: cada tecla se guarda solo
      como categoría (letra, espacio, borrar...), y no incluyen títulos
      de ventana.
    """

    if since_epoch is None:
        return []

    files = []

    for folder in (
        PROCESSED_DIR,
        PROCESSED_DIR / "tasks",
        PROCESSED_DIR / "questionnaires",
        SUMMARY_DIR,
    ):
        if not folder.exists():
            continue

        for path in folder.glob("*.csv"):
            if path.stat().st_mtime >= since_epoch - 2:
                files.append(str(path))

    if include_raw and RAW_DIR.exists():
        for path in RAW_DIR.glob("*.csv"):
            is_session_log = path.name.startswith(("session_", "window_session_"))
            if is_session_log and path.stat().st_mtime >= since_epoch - 2:
                files.append(str(path))

    return sorted(set(files))


def _remote_file_name(path: Path) -> str:
    if path.parent.resolve() == RAW_DIR.resolve():
        return f"{RAW_PREFIX}{path.name}"

    try:
        relative = path.relative_to(PROCESSED_DIR)
    except ValueError:
        return path.name

    return "__".join(relative.parts)


def _push(entry: dict) -> dict:
    """Envía resumen + archivos. Lanza ServerUnavailable/ServerRejected."""

    if entry.get("kind") == "arco":
        return _request("POST", "/api/arco", json=entry["payload"]).json()


    payload = entry["payload"]
    response = _request("POST", "/api/sessions", json=payload).json()

    uploaded = set(entry.get("uploaded", []))

    for file_path in entry.get("files", []):
        path = Path(file_path)

        if file_path in uploaded or not path.exists():
            continue

        _request(
            "PUT",
            f"/api/sessions/{payload['participant_id']}/{payload['session_id']}"
            f"/files/{_remote_file_name(path)}",
            headers={
                "X-Access-Code": payload["access_code"],
                "Content-Type": "text/csv",
            },
            data=path.read_bytes(),
        )

        uploaded.add(file_path)
        entry["uploaded"] = sorted(uploaded)

    response["files_uploaded"] = len(uploaded)
    return response


def _pending_path(payload: dict) -> Path:
    if "request_id" in payload:
        stamp = payload["requested_at"].replace(":", "").replace("-", "")
        return PENDING_DIR / f"arco_{payload['participant_id']}_{payload['request_id']}_{stamp}.json"
    return PENDING_DIR / f"{payload['participant_id']}_{payload['session_id']}.json"


def _save_pending(entry: dict) -> None:
    PENDING_DIR.mkdir(parents=True, exist_ok=True)
    path = _pending_path(entry["payload"])
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def send_session_summary(
    participant_id: str,
    session_id: str,
    task_type: str,
    access_code: str,
    session_started_at: float | None = None,
) -> dict:
    """
    Envía el resumen y los archivos de una sesión (procesados y,
    salvo que upload_raw_files sea false, los registros crudos).
    Si el servidor no está disponible, la deja en cola y lanza
    ServerUnavailable; los datos locales no se pierden.
    """

    config = load_client_config()
    summary = load_session_summary(participant_id, session_id, task_type)

    entry = {
        "payload": build_payload(summary, access_code),
        "files": (
            collect_session_files(
                session_started_at,
                include_raw=config.get("upload_raw_files", True),
            )
            if config.get("upload_processed_files", True)
            else []
        ),
        "uploaded": [],
        "queued_at": time.time(),
    }

    try:
        return _push(entry)
    except ServerUnavailable:
        _save_pending(entry)
        raise


def pending_count() -> int:
    return len(list(PENDING_DIR.glob("*.json"))) if PENDING_DIR.exists() else 0


def flush_pending_sync() -> dict:
    """
    Reintenta las sesiones en cola. Devuelve un conteo:
    {"sent", "pending", "rejected"}. Las rechazadas (p. ej. código
    inválido) se mueven a data/pending_sync/rejected/ para revisión.
    """

    result = {"sent": 0, "pending": 0, "rejected": 0}

    if not PENDING_DIR.exists():
        return result

    for path in sorted(PENDING_DIR.glob("*.json")):
        entry = json.loads(path.read_text(encoding="utf-8"))

        try:
            _push(entry)
            path.unlink()
            result["sent"] += 1

        except ServerUnavailable:
            # Guardar progreso parcial de archivos y detener: sin servidor
            # no tiene caso seguir intentando.
            path.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")
            result["pending"] = pending_count()
            return result

        except ServerRejected as error:
            rejected_dir = PENDING_DIR / "rejected"
            rejected_dir.mkdir(exist_ok=True)
            entry["error"] = str(error)
            (rejected_dir / path.name).write_text(
                json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            path.unlink()
            result["rejected"] += 1

    result["pending"] = pending_count()
    return result


# ============================================================
# SOLICITUDES ARCO
# ============================================================

def send_arco_request(request: dict, access_code: str) -> bool:
    """
    Envía al servidor una solicitud ARCO registrada en la app.
    Devuelve True si llegó; si no hay conexión, la deja en la cola de
    reenvío (data/pending_sync/) y devuelve False.
    """

    entry = {
        "kind": "arco",
        "payload": {
            "access_code": access_code,
            "participant_id": request["participant_id"],
            "request_id": request["request_id"],
            "right_type": request["right_type"],
            "notes": request.get("notes", ""),
            "requested_at": request["requested_at"],
        },
        "files": [],
        "uploaded": [],
        "queued_at": time.time(),
    }

    try:
        _push(entry)
        return True
    except ServerUnavailable:
        _save_pending(entry)
        return False
