"""
Utilidades de seguridad del servidor (solo biblioteca estándar).

- Los códigos de acceso NUNCA se guardan en claro: se almacena un
  HMAC-SHA256 con FENO_SECRET_KEY. Es determinista (permite buscar al
  participante por su código) y no puede invertirse sin la clave.
- Las cookies del portal son tokens firmados con HMAC y con caducidad.
- Limitador simple de intentos fallidos de inicio de sesión.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import defaultdict, deque


# Sin 0/O, 1/I/L para evitar confusiones al dictar o copiar el código.
ACCESS_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def normalize_access_code(code: str) -> str:
    return code.strip().upper().replace(" ", "")


def generate_access_code() -> str:
    part1 = "".join(secrets.choice(ACCESS_CODE_ALPHABET) for _ in range(4))
    part2 = "".join(secrets.choice(ACCESS_CODE_ALPHABET) for _ in range(4))
    return f"{part1}-{part2}"


def hash_access_code(code: str, secret_key: str) -> str:
    return hmac.new(
        secret_key.encode("utf-8"),
        normalize_access_code(code).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


# ------------------------------------------------------------
# Tokens firmados para la cookie del portal
# ------------------------------------------------------------

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def sign_token(payload: dict, secret_key: str) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(
        secret_key.encode("utf-8"),
        b"portal:" + body.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{body}.{_b64(signature)}"


def verify_token(token: str, secret_key: str) -> dict | None:
    try:
        body, signature = token.split(".", 1)
        expected = hmac.new(
            secret_key.encode("utf-8"),
            b"portal:" + body.encode("ascii"),
            hashlib.sha256,
        ).digest()

        if not hmac.compare_digest(expected, _unb64(signature)):
            return None

        payload = json.loads(_unb64(body))

        if float(payload.get("exp", 0)) < time.time():
            return None

        return payload

    except Exception:
        return None


# ------------------------------------------------------------
# Limitador de intentos fallidos
# ------------------------------------------------------------

class FailedAttemptLimiter:
    """
    Bloquea temporalmente una llave (IP) tras demasiados intentos
    fallidos en una ventana de tiempo. En memoria: se reinicia
    con el servidor, suficiente para un estudio de esta escala.
    """

    def __init__(self, max_failures: int = 8, window_sec: int = 900):
        self.max_failures = max_failures
        self.window_sec = window_sec
        self._failures: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque:
        attempts = self._failures[key]
        while attempts and now - attempts[0] > self.window_sec:
            attempts.popleft()
        return attempts

    def is_blocked(self, key: str) -> bool:
        with self._lock:
            return len(self._prune(key, time.time())) >= self.max_failures

    def register_failure(self, key: str) -> None:
        with self._lock:
            now = time.time()
            self._prune(key, now).append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
