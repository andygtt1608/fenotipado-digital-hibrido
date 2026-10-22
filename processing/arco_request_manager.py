from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

PARTICIPANTS_DIR = BASE_DIR / "data" / "participants"
ARCO_FILE = PARTICIPANTS_DIR / "arco_requests.csv"

PARTICIPANTS_DIR.mkdir(parents=True, exist_ok=True)


FIELDNAMES = [
    "request_id",
    "participant_id",
    "right_type",
    "status",
    "requested_at",
    "resolved_at",
    "notes",
]


VALID_RIGHTS = {
    "acceso",
    "rectificacion",
    "cancelacion",
    "oposicion",
}


VALID_STATUSES = {
    "received",
    "under_review",
    "resolved",
    "rejected",
}

VALID_TRANSITIONS = {
    "received": {
        "under_review",
    },
    "under_review": {
        "resolved",
        "rejected",
    },
    "resolved": set(),
    "rejected": set(),
}


def load_requests() -> list[dict]:
    """
    Carga todas las solicitudes ARCO registradas.
    """

    if not ARCO_FILE.exists():
        return []

    with open(
        ARCO_FILE,
        "r",
        encoding="utf-8",
        newline=""
    ) as f:
        return list(csv.DictReader(f))


def generate_request_id() -> str:
    """
    Genera identificadores consecutivos:

    ARCO-0001
    ARCO-0002
    ARCO-0003
    """

    requests = load_requests()

    numbers = []

    for row in requests:

        request_id = row.get("request_id", "")

        if (
            request_id.startswith("ARCO-")
            and request_id[5:].isdigit()
        ):
            numbers.append(
                int(request_id[5:])
            )

    next_number = max(
        numbers,
        default=0
    ) + 1

    return f"ARCO-{next_number:04d}"


def register_arco_request(
    participant_id: str,
    right_type: str,
    notes: str = "",
) -> dict:
    """
    Registra una nueva solicitud ARCO.

    Esta función NO modifica ni elimina datos
    del participante.
    """

    participant_id = participant_id.strip().upper()
    right_type = right_type.strip().lower()

    if right_type not in VALID_RIGHTS:
        raise ValueError(
            f"Derecho ARCO no válido: {right_type}"
        )

    request_id = generate_request_id()

    row = {
        "request_id": request_id,
        "participant_id": participant_id,
        "right_type": right_type,
        "status": "received",
        "requested_at": datetime.now().isoformat(
            timespec="seconds"
        ),
        "resolved_at": "",
        "notes": notes.strip(),
    }

    file_exists = ARCO_FILE.exists()

    with open(
        ARCO_FILE,
        "a",
        encoding="utf-8",
        newline=""
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=FIELDNAMES
        )

        if not file_exists:
            writer.writeheader()

        writer.writerow(row)

    return row  


def participant_requests(
    participant_id: str
) -> list[dict]:
    """
    Devuelve las solicitudes ARCO
    correspondientes a un participante.
    """

    participant_id = participant_id.strip().upper()

    return [
        row
        for row in load_requests()
        if row.get(
            "participant_id",
            ""
        ).strip().upper() == participant_id
    ]

def find_request(
    request_id: str
) -> dict | None:
    """
    Busca una solicitud ARCO por su ID.
    """

    request_id = request_id.strip().upper()

    for row in load_requests():

        if (
            row.get(
                "request_id",
                ""
            ).strip().upper()
            == request_id
        ):
            return row

    return None

def update_request_status(
    request_id: str,
    new_status: str,
    notes: str = "",
) -> dict:
    """
    Actualiza el estado de una solicitud ARCO
    respetando las transiciones permitidas.

    Esta función modifica únicamente la bitácora
    administrativa de solicitudes ARCO.
    NO modifica datos experimentales del participante.
    """

    request_id = request_id.strip().upper()
    new_status = new_status.strip().lower()

    if new_status not in VALID_STATUSES:
        raise ValueError(
            f"Estado ARCO no válido: {new_status}"
        )

    requests = load_requests()

    target_index = None

    for index, row in enumerate(
        requests
    ):

        if (
            row.get(
                "request_id",
                ""
            ).strip().upper()
            == request_id
        ):

            target_index = index
            break

    if target_index is None:
        raise ValueError(
            f"No existe la solicitud {request_id}."
        )

    current_status = (
        requests[target_index]
        .get(
            "status",
            ""
        )
        .strip()
        .lower()
    )

    allowed = VALID_TRANSITIONS.get(
        current_status,
        set()
    )

    if new_status not in allowed:

        raise ValueError(
            "Transición de estado no permitida: "
            f"{current_status} → {new_status}"
        )

    requests[target_index][
        "status"
    ] = new_status

    if notes.strip():

        requests[target_index][
            "notes"
        ] = notes.strip()

    if new_status in {
        "resolved",
        "rejected",
    }:

        requests[target_index][
            "resolved_at"
        ] = datetime.now().isoformat(
            timespec="seconds"
        )

    else:

        requests[target_index][
            "resolved_at"
        ] = ""

    with open(
        ARCO_FILE,
        "w",
        encoding="utf-8",
        newline=""
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=FIELDNAMES
        )

        writer.writeheader()

        for row in requests:

            clean_row = {
                field: row.get(
                    field,
                    ""
                )
                for field in FIELDNAMES
            }

            writer.writerow(
                clean_row
            )

    return requests[
        target_index
    ]

def has_active_opposition(
    participant_id: str
) -> bool:
    """
    Indica si el participante tiene una solicitud
    de oposición resuelta y, por tanto, no deben
    iniciarse nuevos tratamientos experimentales.

    No elimina ni modifica datos existentes.
    """

    participant_id = participant_id.strip().upper()

    for row in load_requests():

        row_participant = (
            row.get("participant_id", "")
            .strip()
            .upper()
        )

        right_type = (
            row.get("right_type", "")
            .strip()
            .lower()
        )

        status = (
            row.get("status", "")
            .strip()
            .lower()
        )

        if (
            row_participant == participant_id
            and right_type == "oposicion"
            and status == "resolved"
        ):
            return True

    return False

if __name__ == "__main__":

    print(
        "\n"
        "=============================================="
    )
    print(
        "REGISTRO DE SOLICITUD ARCO"
    )
    print(
        "=============================================="
    )

    participant_id = input(
        "Participante (ej. P003): "
    ).strip().upper()

    right_type = input(
        "Derecho (acceso / rectificacion / "
        "cancelacion / oposicion): "
    ).strip().lower()

    print()
    print(
        "MODO REGISTRO:"
    )
    print(
        "Se registrará la solicitud, pero NO se "
        "modificará ningún dato del participante."
    )

    confirm = input(
        "\n¿Registrar la solicitud? (s/n): "
    ).strip().lower()

    if confirm != "s":

        print(
            "\nOperación cancelada."
        )

        raise SystemExit

    try:

        request = register_arco_request(
            participant_id=participant_id,
            right_type=right_type,
        )

        print(
            "\n"
            "=============================================="
        )
        print(
            "SOLICITUD ARCO REGISTRADA"
        )
        print(
            "=============================================="
        )

        print(
            f"ID de solicitud : "
            f"{request['request_id']}"
        )

        print(
            f"Participante    : "
            f"{request['participant_id']}"
        )

        print(
            f"Derecho         : "
            f"{request['right_type'].upper()}"
        )

        print(
            f"Estado          : "
            f"{request['status']}"
        )

        print(
            f"Fecha           : "
            f"{request['requested_at']}"
        )

        print()
        print(
            "IMPORTANTE:"
        )
        print(
            "La solicitud fue registrada, pero ningún "
            "dato del participante fue modificado."
        )

    except Exception as e:

        print(
            f"\n[ERROR] No fue posible registrar "
            f"la solicitud:\n{e}"
        )