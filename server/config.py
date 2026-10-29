"""
Configuración del servidor de Fenotipado Digital.

Los valores se leen, en este orden de prioridad:
  1. Variables de entorno del sistema.
  2. Archivo server/.env (no se versiona; ver server/.env.example).

Genera un .env con secretos nuevos ejecutando:
    python -m server.manage init
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


SERVER_DIR = Path(__file__).resolve().parent
ENV_PATH = SERVER_DIR / ".env"


def _load_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}

    if not path.exists():
        return values

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")

    return values


def _parse_device_keys(raw: str) -> dict[str, str]:
    """
    Formato: "laboratorio:CLAVE1,remoto:CLAVE2"

    La etiqueta identifica la modalidad de recolección y se guarda
    con cada sesión (útil como covariable: presencial vs. remoto).
    Devuelve {clave: etiqueta}.
    """

    keys: dict[str, str] = {}

    for item in raw.split(","):
        item = item.strip()

        if not item:
            continue

        if ":" in item:
            label, key = item.split(":", 1)
        else:
            label, key = "default", item

        label, key = label.strip(), key.strip()

        if len(key) < 24:
            raise RuntimeError(
                f"La clave de dispositivo '{label}' es demasiado corta "
                "(mínimo 24 caracteres). Genera claves nuevas con "
                "'python -m server.manage init'."
            )

        keys[key] = label

    return keys


def _as_bool(value: str, default: bool) -> bool:
    if value == "":
        return default

    return value.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


@dataclass(frozen=True)
class Settings:
    secret_key: str
    device_keys: dict[str, str] = field(default_factory=dict)
    db_path: Path = SERVER_DIR / "fenotipado_server.db"
    uploads_dir: Path = SERVER_DIR / "uploads"
    cookie_secure: bool = True
    allow_registration: bool = True
    participant_id_start: int = 1
    portal_session_hours: int = 2
    max_upload_mb: int = 25
    timezone: str = "America/Mexico_City"
    forms_key: str = ""


def load_settings() -> Settings:
    file_values = _load_env_file(ENV_PATH)

    def get(name: str, default: str = "") -> str:
        return os.environ.get(name, file_values.get(name, default))

    secret_key = get("FENO_SECRET_KEY")

    if len(secret_key) < 32:
        raise RuntimeError(
            "Falta FENO_SECRET_KEY (o es muy corta). "
            "Ejecuta 'python -m server.manage init' para generar server/.env."
        )

    db_path = Path(get("FENO_DB_PATH", str(SERVER_DIR / "fenotipado_server.db")))
    uploads_dir = Path(get("FENO_UPLOADS_DIR", str(SERVER_DIR / "uploads")))

    return Settings(
        secret_key=secret_key,
        device_keys=_parse_device_keys(get("FENO_DEVICE_KEYS")),
        db_path=db_path,
        uploads_dir=uploads_dir,
        cookie_secure=_as_bool(get("FENO_COOKIE_SECURE"), True),
        allow_registration=_as_bool(get("FENO_ALLOW_REGISTRATION"), True),
        participant_id_start=int(get("FENO_PARTICIPANT_ID_START", "1") or 1),
        portal_session_hours=int(get("FENO_PORTAL_SESSION_HOURS", "2") or 2),
        max_upload_mb=int(get("FENO_MAX_UPLOAD_MB", "25") or 25),
        timezone=get("FENO_TIMEZONE", "America/Mexico_City") or "America/Mexico_City",
        forms_key=get("FENO_FORMS_KEY"),
    )
