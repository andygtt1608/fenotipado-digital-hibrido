from __future__ import annotations

import csv
import json
from pathlib import Path

from processing.participant_history import (
    normalize_participant_id,
    load_registry,
    participant_history,
)

from processing.backup_manager import BACKUP_DIR
from processing.arco_request_manager import participant_requests


BASE_DIR = Path(__file__).resolve().parent.parent

PARTICIPANTS_DIR = (
    BASE_DIR
    / "data"
    / "participants"
)

PROCESSED_DIR = (
    BASE_DIR
    / "data"
    / "processed"
)

SUMMARY_DIR = (
    PROCESSED_DIR
    / "summaries"
)

TASKS_DIR = (
    PROCESSED_DIR
    / "tasks"
)

CONSENT_FILE = (
    PARTICIPANTS_DIR
    / "consent_log.csv"
)


# ============================================================
# REGISTRO DEL PARTICIPANTE
# ============================================================

def find_registry_record(
    participant_id: str
) -> dict | None:

    pid = normalize_participant_id(
        participant_id
    )

    for row in load_registry():

        if (
            row.get("participant_id", "")
            == pid
        ):
            return row

    return None


# ============================================================
# CONSENTIMIENTOS
# ============================================================

def load_participant_consents(
    participant_id: str
) -> list[dict]:

    pid = normalize_participant_id(
        participant_id
    )

    if not CONSENT_FILE.exists():
        return []

    with open(
        CONSENT_FILE,
        "r",
        encoding="utf-8",
        newline=""
    ) as f:

        rows = list(
            csv.DictReader(f)
        )

    return [
        row
        for row in rows
        if row.get(
            "participant_id",
            ""
        ) == pid
    ]


# ============================================================
# SUMMARIES
# ============================================================

def find_summary_files(
    participant_id: str
) -> list[Path]:

    pid = normalize_participant_id(
        participant_id
    )

    if not SUMMARY_DIR.exists():
        return []

    matches = []

    for file_path in SUMMARY_DIR.glob(
        "*.csv"
    ):

        try:

            with open(
                file_path,
                "r",
                encoding="utf-8",
                newline=""
            ) as f:

                reader = csv.DictReader(
                    f
                )

                first_row = next(
                    reader,
                    None
                )

            if (
                first_row
                and first_row.get(
                    "participant_id",
                    ""
                ) == pid
            ):

                matches.append(
                    file_path
                )

        except Exception:
            continue

    return sorted(
        matches,
        key=lambda path: path.name
    )


# ============================================================
# RESULTADOS DE TAREAS
# ============================================================

def find_task_result_files(
    participant_id: str
) -> list[Path]:

    pid = normalize_participant_id(
        participant_id
    )

    if not TASKS_DIR.exists():
        return []

    matches = []

    for file_path in TASKS_DIR.glob(
        "*.csv"
    ):

        try:

            with open(
                file_path,
                "r",
                encoding="utf-8",
                newline=""
            ) as f:

                reader = csv.DictReader(
                    f
                )

                first_row = next(
                    reader,
                    None
                )

            if (
                first_row
                and first_row.get(
                    "participant_id",
                    ""
                ) == pid
            ):

                matches.append(
                    file_path
                )

        except Exception:
            continue

    return sorted(
        matches,
        key=lambda path: path.name
    )


# ============================================================
# BÚSQUEDA DE PARTICIPANTE DENTRO DE UN CSV
# ============================================================

def csv_contains_participant(
    file_path: Path,
    participant_id: str
) -> bool:

    pid = normalize_participant_id(
        participant_id
    )

    try:

        with open(
            file_path,
            "r",
            encoding="utf-8",
            newline=""
        ) as f:

            reader = csv.DictReader(f)

            if not reader.fieldnames:
                return False

            if "participant_id" not in reader.fieldnames:
                return False

            for row in reader:

                if (
                    row.get(
                        "participant_id",
                        ""
                    ).strip().upper()
                    == pid
                ):
                    return True

    except Exception:
        return False

    return False


# ============================================================
# PRESENCIA EN RESPALDOS
# ============================================================

def find_participant_in_backups(
    participant_id: str
) -> list[dict]:

    pid = normalize_participant_id(
        participant_id
    )

    if not BACKUP_DIR.exists():
        return []

    occurrences = []

    backup_dirs = sorted(
        [
            path
            for path in BACKUP_DIR.iterdir()
            if (
                path.is_dir()
                and path.name.startswith(
                    "backup_"
                )
            )
        ],
        key=lambda path: path.name,
        reverse=True
    )

    for backup_path in backup_dirs:

        manifest_path = (
            backup_path
            / "backup_manifest.json"
        )

        if not manifest_path.exists():
            continue

        try:

            with open(
                manifest_path,
                "r",
                encoding="utf-8"
            ) as f:

                manifest = json.load(f)

        except Exception:
            continue

        matching_files = []

        for item in manifest.get(
            "files",
            []
        ):

            relative_path = item.get(
                "path",
                ""
            )

            if not relative_path:
                continue

            if not relative_path.lower().endswith(
                ".csv"
            ):
                continue

            file_path = (
                backup_path
                / relative_path
            )

            if csv_contains_participant(
                file_path,
                pid
            ):

                matching_files.append(
                    relative_path
                )

        if matching_files:

            occurrences.append({
                "backup_name": backup_path.name,
                "created_at": manifest.get(
                    "created_at",
                    ""
                ),
                "matching_file_count": len(
                    matching_files
                ),
                "matching_files": matching_files,
            })

    return occurrences


# ============================================================
# INVENTARIO COMPLETO DEL PARTICIPANTE
# ============================================================

def build_participant_inventory(
    participant_id: str
) -> dict:

    pid = normalize_participant_id(
        participant_id
    )

    registry_record = (
        find_registry_record(
            pid
        )
    )

    history = participant_history(
        pid
    )

    consents = (
        load_participant_consents(
            pid
        )
    )

    summaries = (
        find_summary_files(
            pid
        )
    )

    task_results = (
        find_task_result_files(
            pid
        )
    )

    backup_occurrences = (
        find_participant_in_backups(
            pid
        )
    )

    arco_requests = (
        participant_requests(
            pid
        )
    )

    inventory = {
        "participant_id": pid,

        "registry_found": (
            registry_record
            is not None
        ),

        "history_count": len(
            history
        ),

        "consent_count": len(
            consents
        ),

        "summary_count": len(
            summaries
        ),

        "task_result_count": len(
            task_results
        ),

        "backup_count": len(
            backup_occurrences
        ),

        "arco_request_count": len(
            arco_requests
        ),

        "backup_occurrences": (
            backup_occurrences
        ),

        "arco_requests": (
            arco_requests
        ),

        "history": history,

        "consents": consents,

        "summary_files": [
            str(
                path.relative_to(
                    BASE_DIR
                )
            )
            for path in summaries
        ],

        "task_result_files": [
            str(
                path.relative_to(
                    BASE_DIR
                )
            )
            for path in task_results
        ],
    }

    return inventory


# ============================================================
# PLANIFICACIÓN DE SOLICITUDES ARCO
# ============================================================

VALID_ARCO_RIGHTS = {
    "acceso",
    "rectificacion",
    "cancelacion",
    "oposicion",
}


def normalize_arco_right(
    value: str
) -> str:
    """
    Normaliza el nombre del derecho ARCO.
    Acepta texto con o sin acentos.
    """

    normalized = (
        value.strip()
        .lower()
        .replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
    )

    if normalized not in VALID_ARCO_RIGHTS:
        raise ValueError(
            "Derecho ARCO no válido. "
            "Usa: acceso, rectificacion, "
            "cancelacion u oposicion."
        )

    return normalized


def build_arco_plan(
    participant_id: str,
    arco_right: str
) -> dict:
    """
    Construye un plan de actuación ARCO.

    IMPORTANTE:
    Esta función NO modifica ni elimina datos.
    Únicamente describe las operaciones que
    serían necesarias.
    """

    inventory = build_participant_inventory(
        participant_id
    )

    pid = inventory[
        "participant_id"
    ]

    right = normalize_arco_right(
        arco_right
    )

    actions = []

    # --------------------------------------------------------
    # ACCESO
    # --------------------------------------------------------

    if right == "acceso":

        actions.append({
            "area": "registro",
            "action": (
                "Localizar el registro interno "
                "del participante."
            ),
            "affected_items": (
                1
                if inventory[
                    "registry_found"
                ]
                else 0
            ),
        })

        actions.append({
            "area": "consentimientos",
            "action": (
                "Localizar los registros de "
                "consentimiento asociados."
            ),
            "affected_items": inventory[
                "consent_count"
            ],
        })

        actions.append({
            "area": "historial",
            "action": (
                "Preparar el historial de "
                "sesiones asociado."
            ),
            "affected_items": inventory[
                "history_count"
            ],
        })

        actions.append({
            "area": "resultados",
            "action": (
                "Preparar summaries y resultados "
                "de tareas para consulta."
            ),
            "affected_items": (
                inventory[
                    "summary_count"
                ]
                + inventory[
                    "task_result_count"
                ]
            ),
        })

    # --------------------------------------------------------
    # RECTIFICACIÓN
    # --------------------------------------------------------

    elif right == "rectificacion":

        actions.append({
            "area": "datos activos",
            "action": (
                "Identificar exactamente qué dato "
                "solicita rectificar el participante."
            ),
            "affected_items": (
                inventory[
                    "history_count"
                ]
                + inventory[
                    "consent_count"
                ]
            ),
        })

        actions.append({
            "area": "trazabilidad",
            "action": (
                "Registrar la rectificación sin "
                "sobrescribir silenciosamente la "
                "evidencia histórica."
            ),
            "affected_items": 0,
        })

        actions.append({
            "area": "respaldos",
            "action": (
                "Identificar copias históricas que "
                "contienen el dato anterior. "
                "No modificar respaldos automáticamente."
            ),
            "affected_items": inventory[
                "backup_count"
            ],
        })

    # --------------------------------------------------------
    # CANCELACIÓN
    # --------------------------------------------------------

    elif right == "cancelacion":

        actions.append({
            "area": "registro",
            "action": (
                "Marcar el registro activo como "
                "candidato a cancelación."
            ),
            "affected_items": (
                1
                if inventory[
                    "registry_found"
                ]
                else 0
            ),
        })

        actions.append({
            "area": "historial",
            "action": (
                "Identificar sesiones activas "
                "asociadas al participante."
            ),
            "affected_items": inventory[
                "history_count"
            ],
        })

        actions.append({
            "area": "summaries",
            "action": (
                "Identificar summaries que serían "
                "objeto de cancelación."
            ),
            "affected_items": inventory[
                "summary_count"
            ],
        })

        actions.append({
            "area": "resultados",
            "action": (
                "Identificar resultados de tareas "
                "que serían objeto de cancelación."
            ),
            "affected_items": inventory[
                "task_result_count"
            ],
        })

        actions.append({
            "area": "consentimientos",
            "action": (
                "Conservar la trazabilidad necesaria "
                "para documentar que existió "
                "consentimiento y una solicitud posterior."
            ),
            "affected_items": inventory[
                "consent_count"
            ],
        })

        actions.append({
            "area": "respaldos",
            "action": (
                "Registrar qué respaldos contienen "
                "información del participante. "
                "No alterar los respaldos íntegros "
                "durante esta simulación."
            ),
            "affected_items": inventory[
                "backup_count"
            ],
        })

    # --------------------------------------------------------
    # OPOSICIÓN
    # --------------------------------------------------------

    elif right == "oposicion":

        actions.append({
            "area": "tratamiento futuro",
            "action": (
                "Bloquear futuras sesiones o "
                "procesamientos para este participante "
                "si la solicitud resulta procedente."
            ),
            "affected_items": 1,
        })

        actions.append({
            "area": "datos existentes",
            "action": (
                "Mantener separados los datos ya "
                "existentes mientras se determina "
                "el tratamiento aplicable."
            ),
            "affected_items": (
                inventory[
                    "summary_count"
                ]
                + inventory[
                    "task_result_count"
                ]
            ),
        })

        actions.append({
            "area": "respaldos",
            "action": (
                "Documentar en qué respaldos existe "
                "información del participante."
            ),
            "affected_items": inventory[
                "backup_count"
            ],
        })

    return {
        "participant_id": pid,
        "right": right,
        "inventory": inventory,
        "actions": actions,
        "simulation": True,
    }


# ============================================================
# MOSTRAR PLAN ARCO
# ============================================================

def print_arco_plan(
    participant_id: str,
    arco_right: str
):

    plan = build_arco_plan(
        participant_id,
        arco_right
    )

    inventory = plan[
        "inventory"
    ]

    print()
    print("=" * 60)
    print(
        "SIMULACIÓN DE SOLICITUD ARCO"
    )
    print("=" * 60)

    print(
        "Participante:",
        plan[
            "participant_id"
        ]
    )

    print(
        "Derecho solicitado:",
        plan[
            "right"
        ].upper()
    )

    print()

    print(
        "--- DATOS ACTIVOS IDENTIFICADOS ---"
    )

    print(
        "Registro:",
        "Sí"
        if inventory[
            "registry_found"
        ]
        else "No"
    )

    print(
        "Consentimientos:",
        inventory[
            "consent_count"
        ]
    )

    print(
        "Sesiones:",
        inventory[
            "history_count"
        ]
    )

    print(
        "Summaries:",
        inventory[
            "summary_count"
        ]
    )

    print(
        "Resultados de tareas:",
        inventory[
            "task_result_count"
        ]
    )

    print(
        "Respaldos con datos:",
        inventory[
            "backup_count"
        ]
    )

    print()
    print(
        "--- PLAN DE ACTUACIÓN ---"
    )

    for number, action in enumerate(
        plan["actions"],
        start=1
    ):

        print()

        print(
            f"{number}. Área: "
            f"{action['area']}"
        )

        print(
            "   Acción:",
            action[
                "action"
            ]
        )

        print(
            "   Elementos relacionados:",
            action[
                "affected_items"
            ]
        )

    print()
    print("=" * 60)

    print(
        "MODO SIMULACIÓN"
    )

    print(
        "Ningún dato fue eliminado, "
        "rectificado, bloqueado ni modificado."
    )

    print("=" * 60)


# ============================================================
# MOSTRAR INVENTARIO
# ============================================================

def print_participant_inventory(
    participant_id: str
):

    inventory = (
        build_participant_inventory(
            participant_id
        )
    )

    print()
    print("=" * 60)
    print(
        "INVENTARIO DE DATOS DEL PARTICIPANTE"
    )
    print("=" * 60)

    print(
        "Participante:",
        inventory[
            "participant_id"
        ]
    )

    print()

    print(
        "Registro encontrado:",
        "Sí"
        if inventory[
            "registry_found"
        ]
        else "No"
    )

    print(
        "Consentimientos:",
        inventory[
            "consent_count"
        ]
    )

    print(
        "Sesiones en historial:",
        inventory[
            "history_count"
        ]
    )

    print(
        "Summaries:",
        inventory[
            "summary_count"
        ]
    )

    print(
        "Resultados de tareas:",
        inventory[
            "task_result_count"
        ]
    )

    print(
        "Respaldos con datos:",
        inventory[
            "backup_count"
        ]
    )

    print(
        "Solicitudes ARCO:",
        inventory[
            "arco_request_count"
        ]
    )

    print()

    if inventory[
        "summary_files"
    ]:

        print(
            "--- SUMMARIES ---"
        )

        for file_path in inventory[
            "summary_files"
        ]:

            print(
                f"[OK] {file_path}"
            )

    print()

    if inventory[
        "task_result_files"
    ]:

        print(
            "--- RESULTADOS DE TAREAS ---"
        )

        for file_path in inventory[
            "task_result_files"
        ]:

            print(
                f"[OK] {file_path}"
            )

    print()
    print("=" * 60)

    if inventory[
        "backup_occurrences"
    ]:

        print()
        print(
            "--- PRESENCIA EN RESPALDOS ---"
        )

        for occurrence in inventory[
            "backup_occurrences"
        ]:

            print()
            print(
                f"[BACKUP] "
                f"{occurrence['backup_name']}"
            )

            print(
                f"         Fecha: "
                f"{occurrence['created_at']}"
            )

            print(
                f"         Archivos con datos: "
                f"{occurrence['matching_file_count']}"
            )

            for file_path in occurrence[
                "matching_files"
            ]:

                print(
                    f"         - {file_path}"
                )

    if inventory[
        "arco_requests"
    ]:

        print()
        print(
            "--- SOLICITUDES ARCO ---"
        )

        for request in inventory[
            "arco_requests"
        ]:

            print()

            print(
                f"[{request.get('request_id', '')}]"
            )

            print(
                "Derecho :",
                request.get(
                    "right_type",
                    ""
                ).upper()
            )

            print(
                "Estado  :",
                request.get(
                    "status",
                    ""
                )
            )

            print(
                "Fecha   :",
                request.get(
                    "requested_at",
                    ""
                )
            )

            resolved_at = request.get(
                "resolved_at",
                ""
            ).strip()

            if resolved_at:

                print(
                    "Resuelta:",
                    resolved_at
                )

            notes = request.get(
                "notes",
                ""
            ).strip()

            if notes:

                print(
                    "Notas   :",
                    notes
                )

    print(
        "MODO CONSULTA: ningún dato fue modificado."
    )

    print("=" * 60)


# ============================================================
# PRUEBA MANUAL
# ============================================================

if __name__ == "__main__":

    participant_id = input(
        "Participante a consultar "
        "(ej. P003): "
    )

    print_participant_inventory(
        participant_id
    )

    print()

    simulate_arco = input(
        "¿Deseas simular una solicitud ARCO? "
        "(s/n): "
    ).strip().lower()

    if simulate_arco == "s":

        arco_right = input(
            "Derecho solicitado "
            "(acceso / rectificacion / "
            "cancelacion / oposicion): "
        )

        try:

            print_arco_plan(
                participant_id,
                arco_right
            )

        except ValueError as e:

            print()
            print(
                f"ERROR: {e}"
            )