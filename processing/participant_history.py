from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
import secrets
import string


BASE_DIR = Path(__file__).resolve().parent.parent
PARTICIPANTS_DIR = BASE_DIR / "data" / "participants"
HISTORY_FILE = PARTICIPANTS_DIR / "participant_history.csv"
REGISTRY_FILE = PARTICIPANTS_DIR / "participant_registry.csv"

REGISTRY_FIELDNAMES = [
    "participant_id",
    "access_code",
    "created_at",
]

PARTICIPANTS_DIR.mkdir(parents=True, exist_ok=True)

FIELDNAMES = [
    "participant_id",
    "session_id",
    "task_type",
    "task_difficulty",
    "condition",
    "study_phase",
    "nback_form",
    "timestamp",
]

def ensure_history_schema():
    """
    Actualiza participant_history.csv al esquema actual
    sin eliminar los registros existentes.
    """

    if not HISTORY_FILE.exists():
        return

    with open(
        HISTORY_FILE,
        "r",
        encoding="utf-8",
        newline=""
    ) as f:
        reader = csv.DictReader(f)

        old_fieldnames = reader.fieldnames or []

        if old_fieldnames == FIELDNAMES:
            return

        rows = list(reader)

    # Añadir columnas nuevas a registros antiguos.
    for row in rows:

        if "study_phase" not in row:
            row["study_phase"] = ""

    with open(
        HISTORY_FILE,
        "w",
        encoding="utf-8",
        newline=""
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=FIELDNAMES
        )

        writer.writeheader()

        for row in rows:

            clean_row = {
                field: row.get(field, "")
                for field in FIELDNAMES
            }

            writer.writerow(clean_row)

def normalize_participant_id(value: str) -> str:
    """
    Convierte:
      001  -> P001
      p001 -> P001
      P001 -> P001
    """
    value = value.strip().upper()

    if value.startswith("P"):
        value = value[1:]

    if value.isdigit():
        return f"P{int(value):03d}"

    return f"P{value}"

def load_registry() -> list[dict]:
    if not REGISTRY_FILE.exists():
        return []
    
    with open(REGISTRY_FILE, "r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def generate_access_code() -> str:
    """
    Genera códigos tipo:
    K7M4-P2Q8
    """
    chars = string.ascii_uppercase + string.digits

    while True:
        part1 = "".join(secrets.choice(chars) for _ in range(4))
        part2 = "".join(secrets.choice(chars) for _ in range(4))

        code = f"{part1}-{part2}"

        existing_codes = {
            row.get("access_code", "")
            for row in load_registry()
        }

        if code not in existing_codes:
            return code


def generate_next_participant_id() -> str:
    """
    Genera un identificador de participante que nunca haya sido
    utilizado anteriormente.

    Considera:
    - participantes actualmente activos en el registro;
    - participantes presentes en la bitácora histórica ARCO.

    De esta forma, un participant_id cancelado no puede
    reutilizarse para una persona diferente.
    """

    used_numbers = set()

    # --------------------------------------------------------
    # 1. IDs actualmente registrados
    # --------------------------------------------------------

    registry = load_registry()

    for row in registry:

        participant_id = (
            row.get("participant_id", "")
            .strip()
            .upper()
        )

        if (
            participant_id.startswith("P")
            and participant_id[1:].isdigit()
        ):
            used_numbers.add(
                int(participant_id[1:])
            )

    # --------------------------------------------------------
    # 2. IDs conservados históricamente en solicitudes ARCO
    # --------------------------------------------------------

    arco_file = (
        BASE_DIR
        / "data"
        / "participants"
        / "arco_requests.csv"
    )

    if arco_file.exists():

        with open(
            arco_file,
            "r",
            encoding="utf-8",
            newline=""
        ) as f:

            reader = csv.DictReader(f)

            for row in reader:

                participant_id = (
                    row.get("participant_id", "")
                    .strip()
                    .upper()
                )

                if (
                    participant_id.startswith("P")
                    and participant_id[1:].isdigit()
                ):
                    used_numbers.add(
                        int(participant_id[1:])
                    )

    # --------------------------------------------------------
    # 3. Siguiente identificador nunca utilizado
    # --------------------------------------------------------

    next_number = (
        max(used_numbers, default=0) + 1
    )

    return f"P{next_number:03d}"


def create_participant() -> dict:
    participant_id = generate_next_participant_id()
    access_code = generate_access_code()

    file_exists = REGISTRY_FILE.exists()

    with open(REGISTRY_FILE, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=REGISTRY_FIELDNAMES
        )

        if not file_exists:
            writer.writeheader()

        writer.writerow({
            "participant_id": participant_id,
            "access_code": access_code,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        })

    return {
        "participant_id": participant_id,
        "access_code": access_code,
    }


def save_participant_locally(participant_id: str, access_code: str) -> dict:
    """
    Guarda en el registro local un participante asignado por el
    servidor (despliegue híbrido). Si ya existe, no lo duplica.
    """

    participant_id = normalize_participant_id(participant_id)
    access_code = access_code.strip().upper()

    for row in load_registry():
        if row.get("participant_id", "").upper() == participant_id:
            return row

    file_exists = REGISTRY_FILE.exists()

    with open(REGISTRY_FILE, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=REGISTRY_FIELDNAMES)

        if not file_exists:
            writer.writeheader()

        writer.writerow({
            "participant_id": participant_id,
            "access_code": access_code,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        })

    return {"participant_id": participant_id, "access_code": access_code}


def find_participant_by_code(access_code: str):
    code = access_code.strip().upper()

    for row in load_registry():
        if row.get("access_code", "").upper() == code:
            return row

    return None


def load_history() -> list[dict]:
    if not HISTORY_FILE.exists():
        return []

    with open(HISTORY_FILE, "r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def participant_history(participant_id: str) -> list[dict]:
    pid = normalize_participant_id(participant_id)

    return [
        row
        for row in load_history()
        if row.get("participant_id") == pid
    ]


def get_next_session_id(participant_id: str) -> str:
    """
    P001 primera visita -> S001
    P001 segunda visita -> S002
    P001 tercera visita -> S003
    """
    history = participant_history(participant_id)

    session_numbers = []

    for row in history:
        session_id = row.get("session_id", "")

        if session_id.startswith("S") and session_id[1:].isdigit():
            session_numbers.append(int(session_id[1:]))

    next_number = max(session_numbers, default=0) + 1

    return f"S{next_number:03d}"


def get_next_nback_form(participant_id: str) -> str:
    """
    Rota las formas equivalentes:
    A -> B -> C -> A ...
    """
    history = participant_history(participant_id)

    nback_sessions = [
        row
        for row in history
        if row.get("task_type") == "nback"
    ]

    forms = ["A", "B", "C"]

    return forms[len(nback_sessions) % len(forms)]


def register_session(
    participant_id: str,
    session_id: str,
    task_type: str,
    task_difficulty: str,
    condition: str,
    study_phase: str = "prepilot",
    nback_form: str = "",
):
    pid = normalize_participant_id(participant_id)

    ensure_history_schema()

    file_exists = HISTORY_FILE.exists()

    with open(HISTORY_FILE, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)

        if not file_exists:
            writer.writeheader()

        writer.writerow({
            "participant_id": pid,
            "session_id": session_id,
            "task_type": task_type,
            "task_difficulty": task_difficulty,
            "condition": condition,
            "study_phase": study_phase,
            "nback_form": nback_form,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        })