"""
Protocolo experimental intrasujetos (medidas repetidas).

Cada participante realiza las tres tareas, una por sesión:
    S001, S002, S003

El orden se asigna con contrabalanceo completo: las 6 permutaciones
posibles de las 3 tareas se reparten según el número de participante
(P001 -> orden 1, P002 -> orden 2, ..., P007 -> orden 1 ...). Con una
muestra múltiplo de 6 (p. ej., 30 participantes) cada orden se usa el
mismo número de veces, así el efecto del orden (práctica, fatiga) no se
confunde con el efecto de la carga cognitiva.

La transcripción (carga baja) funciona como condición de referencia
(línea base intrasujeto) para normalizar las métricas de cada persona.
"""

from __future__ import annotations

import re
from itertools import permutations


TASK_TYPES = ["transcription", "reading", "nback"]

SESSIONS_PER_PARTICIPANT = len(TASK_TYPES)

# Orden fijo y documentado de las 6 permutaciones (no depende de la
# implementación de itertools en ninguna versión de Python).
TASK_ORDERS: list[tuple[str, ...]] = [
    ("transcription", "reading", "nback"),
    ("transcription", "nback", "reading"),
    ("reading", "transcription", "nback"),
    ("reading", "nback", "transcription"),
    ("nback", "transcription", "reading"),
    ("nback", "reading", "transcription"),
]

assert sorted(TASK_ORDERS) == sorted(permutations(TASK_TYPES))

_PID_RE = re.compile(r"^P(\d+)$")
_SID_RE = re.compile(r"^S(\d+)$")


def participant_number(participant_id: str) -> int:
    match = _PID_RE.match(participant_id.strip().upper())
    if not match:
        raise ValueError(f"Identificador de participante no válido: {participant_id}")
    return int(match.group(1))


def order_index(participant_id: str) -> int:
    """Índice (0-5) del orden asignado al participante."""
    return (participant_number(participant_id) - 1) % len(TASK_ORDERS)


def assigned_order(participant_id: str) -> tuple[str, ...]:
    return TASK_ORDERS[order_index(participant_id)]


def session_number(session_id: str) -> int:
    match = _SID_RE.match(session_id.strip().upper())
    if not match:
        raise ValueError(f"Identificador de sesión no válido: {session_id}")
    return int(match.group(1))


def task_for_session(participant_id: str, session_id: str) -> str | None:
    """
    Tarea que corresponde a esa sesión según el orden asignado, o None
    si el participante ya completó las tres tareas del protocolo.
    """

    number = session_number(session_id)

    if number < 1 or number > SESSIONS_PER_PARTICIPANT:
        return None

    return assigned_order(participant_id)[number - 1]
