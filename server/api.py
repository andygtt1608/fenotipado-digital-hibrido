"""
API de Fenotipado Digital (despliegue híbrido).

Superficies:
  /api/...     Usada por la app de escritorio. Requiere X-Device-Key.
  /portal...   Portal web del participante: solo ve sus propias sesiones.
  /health      Comprobación de estado.

El panel del investigador NO se expone aquí: corre en Streamlit
ligado a 127.0.0.1 y lee la base SQLite directamente.

Arranque (desde la raíz del proyecto):
    python -m server.run
"""

# Nota: este módulo NO usa "from __future__ import annotations" porque las
# dependencias se definen dentro de create_app() y FastAPI necesita
# resolver las anotaciones en tiempo de ejecución.

import hashlib
import re
import time
from typing import Annotated
from urllib.parse import parse_qs

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from server import database, portal
from server.config import Settings, load_settings
from server.security import (
    FailedAttemptLimiter,
    constant_time_equals,
    generate_access_code,
    hash_access_code,
    normalize_access_code,
    sign_token,
    verify_token,
)


PORTAL_COOKIE = "feno_portal"

PID_PATTERN = r"^P\d{3,6}$"
SID_PATTERN = r"^S\d{3,6}$"
FILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,150}\.csv$")


# ============================================================
# MODELOS
# ============================================================

class AccessCodeBody(BaseModel):
    access_code: str = Field(min_length=6, max_length=20)


class FormResponsePayload(BaseModel):
    participant_id: str = Field(max_length=20)
    response_id: str = Field(min_length=1, max_length=200)
    submitted_at: str = Field(min_length=10, max_length=40)
    answers: dict[str, str]


class ArcoPayload(BaseModel):
    access_code: str = Field(min_length=6, max_length=20)
    participant_id: str = Field(pattern=PID_PATTERN)
    request_id: str = Field(min_length=1, max_length=40)
    right_type: str = Field(pattern=r"^(acceso|rectificacion|cancelacion|oposicion)$")
    notes: str = Field(default="", max_length=2000)
    requested_at: str = Field(min_length=10, max_length=40)


class SessionPayload(BaseModel):
    access_code: str = Field(min_length=6, max_length=20)

    participant_id: str = Field(pattern=PID_PATTERN)
    session_id: str = Field(pattern=SID_PATTERN)
    task_type: str = Field(max_length=40)
    task_difficulty: str = Field(default="", max_length=40)
    condition: str = Field(default="", max_length=40)
    study_phase: str = Field(max_length=40)
    nback_form: str = Field(default="", max_length=10)
    task_version: str = Field(default="legacy", max_length=20)

    # Trazabilidad metodológica
    pipeline_version: str | None = None
    feature_version: str | None = None
    summary_version: str | None = None
    iad_version: str | None = None

    # Calidad de observación
    window_count: int | None = None
    observed_duration_sec: float | None = None
    observation_quality: str | None = None
    observation_quality_reason: str | None = None

    # Indicadores procesados
    iad_score: float | None = None
    behavioral_load_score: float | None = None
    activity_score: float | None = None

    # Resumen completo (todas las columnas del summary_*.csv)
    extra_metrics: dict[str, str | float | int | None] | None = None


# ============================================================
# APLICACIÓN
# ============================================================

def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    database.configure(settings.db_path)
    database.initialize_database()
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)

    # Holgado: en un laboratorio varios participantes comparten la misma IP pública.
    login_limiter = FailedAttemptLimiter(max_failures=15, window_sec=900)
    device_limiter = FailedAttemptLimiter(max_failures=20, window_sec=900)

    app = FastAPI(
        title="Fenotipado Digital API",
        version="0.3.0",
        # La documentación interactiva no se publica a internet.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    # --------------------------------------------------------
    # Utilidades
    # --------------------------------------------------------

    def client_key(request: Request) -> str:
        host = request.client.host if request.client else "unknown"

        # Detrás de Cloudflare Tunnel todas las peticiones llegan desde
        # 127.0.0.1; la IP real viene en CF-Connecting-IP. Solo se confía
        # en esa cabecera cuando la conexión es local (el túnel).
        if host in {"127.0.0.1", "::1"}:
            return request.headers.get("cf-connecting-ip", host)

        return host

    def require_device(
        request: Request,
        x_device_key: Annotated[str | None, Header()] = None,
    ) -> str:
        key = client_key(request)

        if device_limiter.is_blocked(key):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Demasiados intentos")

        if x_device_key:
            for configured_key, label in settings.device_keys.items():
                if constant_time_equals(x_device_key, configured_key):
                    return label

        device_limiter.register_failure(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Clave de dispositivo inválida")

    def participant_for_code(access_code: str):
        row = database.get_participant_by_code_hash(
            hash_access_code(access_code, settings.secret_key)
        )

        if row is None or row["status"] != "active":
            return None

        return row

    def require_code_for(request: Request, participant_id: str, access_code: str):
        key = client_key(request)

        if login_limiter.is_blocked(key):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Demasiados intentos")

        row = participant_for_code(access_code)

        if row is None or row["participant_id"] != participant_id:
            login_limiter.register_failure(key)
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "El código de acceso no corresponde a este participante",
            )

        return row

    # --------------------------------------------------------
    # Cabeceras de seguridad
    # --------------------------------------------------------

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'unsafe-inline'; "
            "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
        )
        if request.url.path.startswith(("/portal", "/api")):
            response.headers["Cache-Control"] = "no-store"
        return response

    # --------------------------------------------------------
    # Estado
    # --------------------------------------------------------

    @app.get("/health")
    def health():
        return {"status": "healthy", "app": "Fenotipado Digital"}

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/portal", status_code=status.HTTP_303_SEE_OTHER)

    # --------------------------------------------------------
    # API de la app de escritorio
    # --------------------------------------------------------

    @app.post("/api/participants", status_code=status.HTTP_201_CREATED)
    def register_participant(modality: Annotated[str, Depends(require_device)]):
        """
        Registro central: el servidor asigna el participant_id y el
        código de acceso para que no haya colisiones entre equipos.
        """

        if not settings.allow_registration:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "El registro está cerrado")

        for _ in range(5):
            access_code = generate_access_code()
            try:
                participant_id = database.create_participant(
                    access_code_hash=hash_access_code(access_code, settings.secret_key),
                    modality=modality,
                    id_start=settings.participant_id_start,
                )
                break
            except Exception:
                continue
        else:
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "No se pudo registrar")

        return {
            "participant_id": participant_id,
            "access_code": access_code,
            "next_session_id": "S001",
        }

    @app.post("/api/participants/verify")
    def verify_participant(
        body: AccessCodeBody,
        request: Request,
        _modality: Annotated[str, Depends(require_device)],
    ):
        key = client_key(request)

        if login_limiter.is_blocked(key):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Demasiados intentos")

        row = participant_for_code(body.access_code)

        if row is None:
            login_limiter.register_failure(key)
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Código de acceso no encontrado")

        login_limiter.reset(key)

        return {
            "participant_id": row["participant_id"],
            "next_session_id": database.next_session_id(row["participant_id"]),
            "forms": database.forms_received(row["participant_id"]),
        }

    @app.post("/api/sessions")
    def receive_session(
        session: SessionPayload,
        request: Request,
        modality: Annotated[str, Depends(require_device)],
    ):
        require_code_for(request, session.participant_id, session.access_code)

        data = session.model_dump(exclude={"access_code"})
        data["modality"] = modality

        stored = database.save_session(data)

        return {
            "status": "stored" if stored else "already_stored",
            "participant_id": session.participant_id,
            "session_id": session.session_id,
        }

    @app.post("/api/forms/{kind}")
    def receive_form_response(
        kind: str,
        body: FormResponsePayload,
        request: Request,
        x_forms_key: Annotated[str | None, Header()] = None,
    ):
        """
        Respuestas de Google Forms enviadas por el Apps Script del estudio
        (scripts/formularios_google.gs) al momento de enviarse el formulario.
        Protegido con FENO_FORMS_KEY.
        """

        key = client_key(request)

        if device_limiter.is_blocked(key):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Demasiados intentos")

        if (
            not settings.forms_key
            or not x_forms_key
            or not constant_time_equals(x_forms_key, settings.forms_key)
        ):
            device_limiter.register_failure(key)
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Clave de formularios inválida")

        if kind not in {"inicial", "final"}:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Formulario desconocido")

        participant_id = body.participant_id.strip().upper()
        if not re.match(PID_PATTERN, participant_id):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Número de participante inválido")

        stored = database.save_form_response({
            "kind": kind,
            "participant_id": participant_id,
            "response_id": body.response_id,
            "submitted_at": body.submitted_at,
            "answers": body.answers,
        })

        return {"status": "stored" if stored else "already_stored"}

    @app.post("/api/arco")
    def receive_arco_request(
        body: ArcoPayload,
        request: Request,
        modality: Annotated[str, Depends(require_device)],
    ):
        """
        Solicitudes ARCO registradas en la app. Así llegan también las de
        participantes remotos, que antes solo quedaban en su equipo.
        """

        require_code_for(request, body.participant_id, body.access_code)

        data = body.model_dump(exclude={"access_code"})
        data["modality"] = modality

        stored = database.save_arco_request(data)

        return {"status": "stored" if stored else "already_stored"}

    @app.put("/api/sessions/{participant_id}/{session_id}/files/{file_name}")
    async def upload_session_file(
        participant_id: str,
        session_id: str,
        file_name: str,
        request: Request,
        _modality: Annotated[str, Depends(require_device)],
        x_access_code: Annotated[str, Header()],
    ):
        """
        Recibe archivos procesados de la sesión (features, ventanas,
        resultados de tarea). Solo CSV, con límite de tamaño.
        """

        if not re.match(PID_PATTERN, participant_id) or not re.match(SID_PATTERN, session_id):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Identificador inválido")

        if not FILE_NAME_RE.match(file_name):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nombre de archivo no permitido")

        require_code_for(request, participant_id, x_access_code)

        if not database.session_exists(participant_id, session_id):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Primero debe enviarse el resumen de la sesión",
            )

        limit = settings.max_upload_mb * 1024 * 1024
        chunks = []
        size = 0

        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Archivo demasiado grande")
            chunks.append(chunk)

        content = b"".join(chunks)
        digest = hashlib.sha256(content).hexdigest()

        target_dir = settings.uploads_dir / participant_id / session_id
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / file_name

        # Defensa adicional contra rutas fuera del directorio.
        if target.resolve().parent != target_dir.resolve():
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ruta inválida")

        tmp = target.with_suffix(".part")
        tmp.write_bytes(content)
        tmp.replace(target)

        database.record_session_file(participant_id, session_id, file_name, digest, size)

        return {"status": "stored", "file_name": file_name, "sha256": digest, "size_bytes": size}

    # --------------------------------------------------------
    # Portal del participante
    # --------------------------------------------------------

    def portal_participant(request: Request) -> str | None:
        token = request.cookies.get(PORTAL_COOKIE)
        if not token:
            return None

        payload = verify_token(token, settings.secret_key)
        if not payload:
            return None

        row = database.get_participant(payload.get("pid", ""))
        if row is None or row["status"] != "active":
            return None

        return row["participant_id"]

    @app.get("/portal", response_class=HTMLResponse)
    def portal_home(request: Request):
        participant_id = portal_participant(request)

        if participant_id is None:
            return HTMLResponse(portal.login_page())

        sessions = database.get_sessions_for_participant(participant_id)
        return HTMLResponse(portal.results_page(participant_id, sessions, settings.timezone))

    @app.post("/portal/login")
    async def portal_login(request: Request):
        key = client_key(request)

        if login_limiter.is_blocked(key):
            return HTMLResponse(portal.login_page(blocked=True), status_code=429)

        raw = (await request.body())[:2048].decode("utf-8", errors="ignore")
        access_code = normalize_access_code(parse_qs(raw).get("access_code", [""])[0])

        row = participant_for_code(access_code) if access_code else None

        if row is None:
            login_limiter.register_failure(key)
            return HTMLResponse(
                portal.login_page(error="Código de acceso no válido."),
                status_code=401,
            )

        login_limiter.reset(key)

        max_age = settings.portal_session_hours * 3600
        token = sign_token(
            {"pid": row["participant_id"], "exp": time.time() + max_age},
            settings.secret_key,
        )

        response = RedirectResponse("/portal", status_code=status.HTTP_303_SEE_OTHER)
        response.set_cookie(
            PORTAL_COOKIE,
            token,
            max_age=max_age,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="strict",
            path="/",
        )
        return response

    @app.post("/portal/logout")
    def portal_logout():
        response = RedirectResponse("/portal", status_code=status.HTTP_303_SEE_OTHER)
        response.delete_cookie(PORTAL_COOKIE, path="/")
        return response

    @app.get("/api/me/sessions")
    def my_sessions(request: Request):
        participant_id = portal_participant(request)

        if participant_id is None:
            return JSONResponse({"detail": "No autenticado"}, status_code=401)

        return {
            "participant_id": participant_id,
            "sessions": database.get_sessions_for_participant(participant_id),
        }

    return app


app = create_app()
