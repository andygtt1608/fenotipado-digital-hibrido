from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

from processing.arco_request_manager import (
    update_request_status,
    find_request,
)

from processing.participant_data_manager import (
    build_participant_inventory,
    find_registry_record,
)

from processing.backup_manager import calculate_sha256

from processing.backup_manager import (
    create_backup,
    verify_backup,
)

BASE_DIR = Path(__file__).resolve().parent.parent

ARCO_EXPORT_DIR = (
    BASE_DIR
    / "data"
    / "arco_exports"
)

ARCO_CANCELLATION_DIR = (
    BASE_DIR
    / "data"
    / "arco_cancellations"
)

HISTORY_FILE = (
    BASE_DIR
    / "data"
    / "participants"
    / "participant_history.csv"
)

REGISTRY_FILE = (
    BASE_DIR
    / "data"
    / "participants"
    / "participant_registry.csv"
)

# ============================================================
# ESTADOS PERMITIDOS PARA EJECUTAR
# ============================================================

EXECUTABLE_STATUSES = {
    "under_review",
}


# ============================================================
# VALIDAR SOLICITUD
# ============================================================

def validate_request_for_execution(
    request_id: str
) -> dict:
    """
    Valida que una solicitud ARCO exista y esté
    en un estado adecuado para preparar su ejecución.

    Esta función NO modifica ningún dato.
    """

    request_id = request_id.strip().upper()

    request = find_request(
        request_id
    )

    if request is None:
        raise ValueError(
            f"No existe la solicitud {request_id}."
        )

    status = (
        request.get(
            "status",
            ""
        )
        .strip()
        .lower()
    )

    if status not in EXECUTABLE_STATUSES:
        raise ValueError(
            "La solicitud no está en un estado "
            "apto para ejecución. "
            f"Estado actual: {status}"
        )

    return request


# ============================================================
# CONSTRUIR PLAN DE EJECUCIÓN
# ============================================================

def build_execution_plan(
    request_id: str
) -> dict:
    """
    Construye un plan técnico de ejecución ARCO.

    IMPORTANTE:
    Esta función NO modifica datos.
    """

    request = validate_request_for_execution(
        request_id
    )

    participant_id = request[
        "participant_id"
    ]

    right_type = (
        request[
            "right_type"
        ]
        .strip()
        .lower()
    )

    inventory = build_participant_inventory(
        participant_id
    )

    actions = []

    # --------------------------------------------------------
    # ACCESO
    # --------------------------------------------------------

    if right_type == "acceso":

        actions.append(
            "Preparar registro interno del participante."
        )

        actions.append(
            "Preparar historial de sesiones."
        )

        actions.append(
            "Preparar resultados y summaries disponibles."
        )

        actions.append(
            "Preparar registros de consentimiento."
        )

        actions.append(
            "Documentar presencia histórica en respaldos."
        )

    # --------------------------------------------------------
    # RECTIFICACIÓN
    # --------------------------------------------------------

    elif right_type == "rectificacion":

        actions.append(
            "Identificar el dato específico a rectificar."
        )

        actions.append(
            "Preparar modificación controlada en datos activos."
        )

        actions.append(
            "Conservar trazabilidad del valor anterior."
        )

        actions.append(
            "Documentar qué respaldos contienen versiones previas."
        )

    # --------------------------------------------------------
    # CANCELACIÓN
    # --------------------------------------------------------

    elif right_type == "cancelacion":

        actions.append(
            "Retirar el registro activo del participante "
            "del tratamiento ordinario."
        )

        actions.append(
            "Retirar del conjunto activo sus sesiones "
            "experimentales."
        )

        actions.append(
            "Retirar summaries del conjunto activo."
        )

        actions.append(
            "Retirar resultados de tareas del conjunto activo."
        )

        actions.append(
            "Conservar únicamente la trazabilidad administrativa "
            "que corresponda."
        )

        actions.append(
            "Documentar presencia histórica en respaldos "
            "sin modificarlos automáticamente."
        )

    # --------------------------------------------------------
    # OPOSICIÓN
    # --------------------------------------------------------

    elif right_type == "oposicion":

        actions.append(
            "Bloquear futuras sesiones o nuevos tratamientos "
            "para el participante."
        )

        actions.append(
            "Mantener separados los datos existentes mientras "
            "se resuelve el alcance aplicable."
        )

        actions.append(
            "Documentar presencia histórica en respaldos."
        )

    else:

        raise ValueError(
            f"Derecho ARCO no soportado: {right_type}"
        )

    return {
        "request_id": request[
            "request_id"
        ],
        "participant_id": participant_id,
        "right_type": right_type,
        "status": request[
            "status"
        ],
        "inventory": inventory,
        "actions": actions,
        "simulation": True,
    }


# ============================================================
# MOSTRAR PLAN
# ============================================================

def print_execution_plan(
    request_id: str
):

    plan = build_execution_plan(
        request_id
    )

    inventory = plan[
        "inventory"
    ]

    print()
    print("=" * 60)
    print(
        "SIMULACIÓN DE EJECUCIÓN ARCO"
    )
    print("=" * 60)

    print(
        "Solicitud:",
        plan[
            "request_id"
        ]
    )

    print(
        "Participante:",
        plan[
            "participant_id"
        ]
    )

    print(
        "Derecho:",
        plan[
            "right_type"
        ].upper()
    )

    print(
        "Estado:",
        plan[
            "status"
        ]
    )

    print()

    print(
        "--- INVENTARIO RELACIONADO ---"
    )

    print(
        "Registro activo:",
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
        "Resultados:",
        inventory[
            "task_result_count"
        ]
    )

    print(
        "Respaldos:",
        inventory[
            "backup_count"
        ]
    )

    print()

    print(
        "--- ACCIONES QUE SE EJECUTARÍAN ---"
    )

    for number, action in enumerate(
        plan[
            "actions"
        ],
        start=1
    ):

        print(
            f"{number}. {action}"
        )

    print()
    print("=" * 60)

    print(
        "MODO SIMULACIÓN"
    )

    print(
        "Ningún dato fue eliminado, modificado, "
        "movido ni bloqueado."
    )

    print("=" * 60)


# ============================================================
# PREVISUALIZACIÓN DE CANCELACIÓN
# ============================================================

def build_cancellation_preview(
    request_id: str
) -> dict:
    """
    Construye una previsualización detallada de una
    solicitud ARCO de cancelación.

    NO elimina, mueve ni modifica ningún dato.
    """

    request = validate_request_for_execution(
        request_id
    )

    right_type = (
        request.get(
            "right_type",
            ""
        )
        .strip()
        .lower()
    )

    if right_type != "cancelacion":
        raise ValueError(
            "Esta función únicamente puede utilizarse "
            "con solicitudes de CANCELACIÓN."
        )

    participant_id = (
        request.get(
            "participant_id",
            ""
        )
        .strip()
        .upper()
    )

    inventory = build_participant_inventory(
        participant_id
    )

    registry_record = find_registry_record(
        participant_id
    )

    registry_info = None

    if registry_record:

        # NO mostramos ni copiamos access_code.
        registry_info = {
            "participant_id": registry_record.get(
                "participant_id",
                ""
            ),
            "created_at": registry_record.get(
                "created_at",
                ""
            ),
        }

    return {
        "request_id": request[
            "request_id"
        ],
        "participant_id": participant_id,
        "status": request[
            "status"
        ],
        "registry_record": registry_info,
        "history_count": inventory[
            "history_count"
        ],
        "consent_count": inventory[
            "consent_count"
        ],
        "summary_count": inventory[
            "summary_count"
        ],
        "task_result_count": inventory[
            "task_result_count"
        ],
        "backup_count": inventory[
            "backup_count"
        ],
        "arco_request_count": inventory[
            "arco_request_count"
        ],
        "summary_files": inventory[
            "summary_files"
        ],
        "task_result_files": inventory[
            "task_result_files"
        ],
        "backup_occurrences": inventory[
            "backup_occurrences"
        ],
        "simulation": True,
    }


def print_cancellation_preview(
    request_id: str
):
    """
    Muestra qué datos serían afectados por una cancelación.

    NO modifica datos.
    """

    preview = build_cancellation_preview(
        request_id
    )

    print()
    print("=" * 60)
    print(
        "PREVISUALIZACIÓN DE CANCELACIÓN ARCO"
    )
    print("=" * 60)

    print(
        f"Solicitud: "
        f"{preview['request_id']}"
    )

    print(
        f"Participante: "
        f"{preview['participant_id']}"
    )

    print(
        f"Estado: "
        f"{preview['status']}"
    )

    print()

    print(
        "--- DATOS ACTIVOS IDENTIFICADOS ---"
    )

    print(
        "Registro activo:",
        "Sí"
        if preview[
            "registry_record"
        ]
        else "No"
    )

    print(
        "Sesiones:",
        preview[
            "history_count"
        ]
    )

    print(
        "Summaries:",
        preview[
            "summary_count"
        ]
    )

    print(
        "Resultados de tareas:",
        preview[
            "task_result_count"
        ]
    )

    print(
        "Consentimientos:",
        preview[
            "consent_count"
        ]
    )

    print(
        "Solicitudes ARCO:",
        preview[
            "arco_request_count"
        ]
    )

    print(
        "Respaldos con datos:",
        preview[
            "backup_count"
        ]
    )

    # --------------------------------------------------------
    # ARCHIVOS ACTIVOS
    # --------------------------------------------------------

    if preview[
        "summary_files"
    ]:

        print()
        print(
            "--- SUMMARIES QUE SERÍAN AFECTADOS ---"
        )

        for file_path in preview[
            "summary_files"
        ]:

            print(
                f"[AFECTADO] {file_path}"
            )

    if preview[
        "task_result_files"
    ]:

        print()
        print(
            "--- RESULTADOS QUE SERÍAN AFECTADOS ---"
        )

        for file_path in preview[
            "task_result_files"
        ]:

            print(
                f"[AFECTADO] {file_path}"
            )

    # --------------------------------------------------------
    # RESPALDOS
    # --------------------------------------------------------

    if preview[
        "backup_occurrences"
    ]:

        print()
        print(
            "--- PRESENCIA HISTÓRICA EN RESPALDOS ---"
        )

        for occurrence in preview[
            "backup_occurrences"
        ]:

            print(
                f"[BACKUP] "
                f"{occurrence['backup_name']} "
                f"({occurrence['matching_file_count']} archivos)"
            )

    print()
    print("=" * 60)

    print(
        "MODO PREVISUALIZACIÓN"
    )

    print(
        "Ningún dato fue eliminado, movido, "
        "bloqueado ni modificado."
    )

    print(
        "Los respaldos históricos tampoco "
        "fueron alterados."
    )

    print("=" * 60)

    return preview


# ============================================================
# PREPARAR EXPEDIENTE DE CANCELACIÓN
# ============================================================

def prepare_cancellation_request(
    request_id: str
) -> Path:
    """
    Prepara un expediente técnico previo a una cancelación ARCO.

    El expediente documenta qué datos activos existen antes
    de ejecutar la cancelación.

    IMPORTANTE:
    Esta función NO elimina, mueve ni modifica datos activos.
    """

    request = validate_request_for_execution(
        request_id
    )

    right_type = (
        request.get(
            "right_type",
            ""
        )
        .strip()
        .lower()
    )

    if right_type != "cancelacion":
        raise ValueError(
            "Esta función únicamente puede preparar "
            "solicitudes de CANCELACIÓN."
        )

    participant_id = (
        request.get(
            "participant_id",
            ""
        )
        .strip()
        .upper()
    )

    inventory = build_participant_inventory(
        participant_id
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    cancellation_path = (
        ARCO_CANCELLATION_DIR
        / (
            f"{request['request_id']}_"
            f"{participant_id}_"
            f"{timestamp}"
        )
    )

    cancellation_path.mkdir(
        parents=True,
        exist_ok=False
    )

    # --------------------------------------------------------
    # REGISTRO DEL PARTICIPANTE
    # --------------------------------------------------------

    registry_record = find_registry_record(
        participant_id
    )

    participant_record = {}

    if registry_record:

        # Deliberadamente NO se conserva access_code
        # dentro del expediente técnico.
        participant_record = {
            "participant_id": registry_record.get(
                "participant_id",
                ""
            ),
            "created_at": registry_record.get(
                "created_at",
                ""
            ),
        }

    with open(
        cancellation_path / "participant.json",
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            participant_record,
            f,
            indent=4,
            ensure_ascii=False
        )

    # --------------------------------------------------------
    # HISTORIAL DE SESIONES
    # --------------------------------------------------------

    if inventory["history"]:

        write_csv(
            cancellation_path
            / "session_history.csv",
            inventory["history"]
        )

    # --------------------------------------------------------
    # SUMMARIES
    # --------------------------------------------------------

    summary_rows = load_participant_rows_from_files(
        inventory["summary_files"],
        participant_id
    )

    if summary_rows:

        write_csv(
            cancellation_path
            / "summaries.csv",
            summary_rows
        )

    # --------------------------------------------------------
    # RESULTADOS DE TAREAS
    # --------------------------------------------------------

    task_rows = load_participant_rows_from_files(
        inventory["task_result_files"],
        participant_id
    )

    if task_rows:

        write_csv(
            cancellation_path
            / "task_results.csv",
            task_rows
        )

    # --------------------------------------------------------
    # CONSENTIMIENTOS
    # --------------------------------------------------------

    if inventory["consents"]:

        write_csv(
            cancellation_path
            / "consents.csv",
            inventory["consents"]
        )

    # --------------------------------------------------------
    # PRESENCIA EN RESPALDOS
    # --------------------------------------------------------

    backup_report = {
        "participant_id": participant_id,
        "backup_count": inventory["backup_count"],
        "occurrences": inventory[
            "backup_occurrences"
        ],
        "note": (
            "Los respaldos históricos se documentan, "
            "pero no fueron modificados por esta preparación."
        ),
    }

    with open(
        cancellation_path
        / "backup_presence.json",
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            backup_report,
            f,
            indent=4,
            ensure_ascii=False
        )

    # --------------------------------------------------------
    # MANIFIESTO
    # --------------------------------------------------------

    documented_files = []

    for file_path in cancellation_path.iterdir():

        if not file_path.is_file():
            continue

        if file_path.name == "cancellation_manifest.json":
            continue

        documented_files.append({
            "file": file_path.name,
            "size_bytes": file_path.stat().st_size,
            "sha256": calculate_sha256(
                file_path
            ),
        })

    manifest = {
        "cancellation_version": "1.0",
        "request_id": request["request_id"],
        "participant_id": participant_id,
        "right_type": "cancelacion",
        "request_status": request["status"],
        "created_at": datetime.now().isoformat(
            timespec="seconds"
        ),
        "execution_status": "prepared",
        "source_inventory": {
            "registry_found": inventory[
                "registry_found"
            ],
            "history_count": inventory[
                "history_count"
            ],
            "consent_count": inventory[
                "consent_count"
            ],
            "summary_count": inventory[
                "summary_count"
            ],
            "task_result_count": inventory[
                "task_result_count"
            ],
            "backup_count": inventory[
                "backup_count"
            ],
        },
        "file_count": len(
            documented_files
        ),
        "files": documented_files,
        "note": (
            "Expediente técnico previo a la ejecución "
            "de una solicitud ARCO de cancelación. "
            "La preparación no modifica los datos activos."
        ),
    }

    with open(
        cancellation_path
        / "cancellation_manifest.json",
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            manifest,
            f,
            indent=4,
            ensure_ascii=False
        )

    print()
    print("=" * 60)
    print(
        "EXPEDIENTE DE CANCELACIÓN PREPARADO"
    )
    print("=" * 60)

    print(
        f"Solicitud: {request['request_id']}"
    )

    print(
        f"Participante: {participant_id}"
    )

    print(
        f"Archivos documentados: "
        f"{len(documented_files)}"
    )

    print()
    print(
        "Ningún dato activo fue eliminado, "
        "movido ni modificado."
    )

    print()
    print(
        "Expediente creado en:"
    )

    print(
        cancellation_path
    )

    print("=" * 60)

    return cancellation_path

def verify_cancellation_preparation(
    cancellation_path: str | Path
) -> bool:
    """
    Verifica la integridad de un expediente previo
    de cancelación ARCO.

    NO modifica ningún archivo.
    """

    cancellation_path = Path(
        cancellation_path
    )

    print()
    print("=" * 60)
    print(
        "VERIFICACIÓN DE EXPEDIENTE DE CANCELACIÓN"
    )
    print("=" * 60)

    if not cancellation_path.exists():
        print(
            "[ERROR] La carpeta del expediente no existe."
        )
        return False

    manifest_path = (
        cancellation_path
        / "cancellation_manifest.json"
    )

    if not manifest_path.exists():
        print(
            "[ERROR] No existe cancellation_manifest.json."
        )
        return False

    try:
        with open(
            manifest_path,
            "r",
            encoding="utf-8"
        ) as f:
            manifest = json.load(f)

    except Exception as e:
        print(
            f"[ERROR] No fue posible leer el manifiesto: {e}"
        )
        return False

    errors = []

    request_id = str(
        manifest.get(
            "request_id",
            ""
        )
    ).strip()

    participant_id = str(
        manifest.get(
            "participant_id",
            ""
        )
    ).strip().upper()

    print(
        f"Solicitud: {request_id}"
    )
    print(
        f"Participante esperado: {participant_id}"
    )
    print()

    # --------------------------------------------------------
    # VALIDAR ESTADO DEL EXPEDIENTE
    # --------------------------------------------------------

    if (
        manifest.get(
            "execution_status"
        )
        != "prepared"
    ):
        errors.append(
            "El expediente no se encuentra "
            "en estado 'prepared'."
        )
    else:
        print(
            "[OK] Estado del expediente: prepared."
        )

    # --------------------------------------------------------
    # VALIDAR ARCHIVOS Y HASHES
    # --------------------------------------------------------

    manifest_files = manifest.get(
        "files",
        []
    )

    expected_file_count = manifest.get(
        "file_count",
        len(manifest_files)
    )

    if expected_file_count != len(
        manifest_files
    ):
        errors.append(
            "file_count no coincide con la cantidad "
            "de archivos registrada en el manifiesto."
        )

    for file_info in manifest_files:

        file_name = file_info.get(
            "file",
            ""
        )

        expected_hash = file_info.get(
            "sha256",
            ""
        )

        expected_size = file_info.get(
            "size_bytes"
        )

        file_path = (
            cancellation_path
            / file_name
        )

        if not file_path.exists():

            print(
                f"[ERROR] {file_name} no existe."
            )

            errors.append(
                f"Falta {file_name}."
            )

            continue

        current_size = (
            file_path.stat().st_size
        )

        if (
            expected_size is not None
            and current_size
            != expected_size
        ):
            print(
                f"[ERROR] {file_name} "
                "(tamaño diferente)"
            )

            errors.append(
                f"El tamaño de {file_name} "
                "no coincide."
            )

            continue

        current_hash = calculate_sha256(
            file_path
        )

        if current_hash != expected_hash:

            print(
                f"[ERROR] {file_name} "
                "(hash diferente)"
            )

            errors.append(
                f"El hash de {file_name} "
                "no coincide."
            )

        else:

            print(
                f"[OK] {file_name}"
            )

    # --------------------------------------------------------
    # VALIDAR MANIFIESTO CONTRA SOLICITUD ARCO
    # --------------------------------------------------------

    request = find_request(
        request_id
    )

    if request is None:

        print(
            "[ERROR] La solicitud ARCO ya no existe."
        )

        errors.append(
            "No se encontró la solicitud ARCO."
        )

    else:

        request_participant = (
            request.get(
                "participant_id",
                ""
            )
            .strip()
            .upper()
        )

        request_right = (
            request.get(
                "right_type",
                ""
            )
            .strip()
            .lower()
        )

        request_status = (
            request.get(
                "status",
                ""
            )
            .strip()
            .lower()
        )

        if (
            request_participant
            != participant_id
        ):
            print(
                "[ERROR] El participante del manifiesto "
                "no coincide con la solicitud."
            )

            errors.append(
                "Participante inconsistente."
            )

        else:
            print(
                "[OK] El participante coincide "
                "con la solicitud ARCO."
            )

        if request_right != "cancelacion":

            print(
                "[ERROR] La solicitud no corresponde "
                "al derecho de cancelación."
            )

            errors.append(
                "Derecho ARCO inconsistente."
            )

        else:
            print(
                "[OK] Derecho ARCO: CANCELACION."
            )

        if request_status != "under_review":

            print(
                f"[ERROR] Estado actual de la solicitud: "
                f"{request_status}"
            )

            errors.append(
                "La solicitud ya no está en under_review."
            )

        else:
            print(
                "[OK] La solicitud permanece "
                "en under_review."
            )

    # --------------------------------------------------------
    # RESULTADO
    # --------------------------------------------------------

    print()
    print("-" * 60)

    if errors:

        print(
            "EXPEDIENTE DE CANCELACIÓN "
            "CON INCONSISTENCIAS"
        )

        print("-" * 60)

        for error in errors:
            print(
                f"[ERROR] {error}"
            )

        print()
        print(
            "La cancelación NO debe ejecutarse."
        )

        return False

    print(
        "EXPEDIENTE DE CANCELACIÓN ÍNTEGRO"
    )

    print("-" * 60)

    print(
        "La preparación pasó todas "
        "las verificaciones."
    )

    print(
        "La solicitud puede continuar "
        "a la siguiente etapa."
    )

    return True

def prepare_cancellation_execution_backup(
    cancellation_path: str | Path
) -> Path:
    """
    Crea y verifica un respaldo completo inmediatamente antes
    de autorizar una futura ejecución de cancelación ARCO.

    IMPORTANTE:
    Esta función NO elimina, mueve ni modifica datos activos.
    """

    cancellation_path = Path(cancellation_path)

    # --------------------------------------------------------
    # 1. Verificar expediente de cancelación
    # --------------------------------------------------------

    print()
    print("=" * 60)
    print("PREPARACIÓN DE RESPALDO PREVIO A CANCELACIÓN")
    print("=" * 60)

    print()
    print("Verificando expediente de cancelación...")

    if not verify_cancellation_preparation(
        cancellation_path
    ):
        raise ValueError(
            "El expediente de cancelación presenta "
            "inconsistencias. No se creará el respaldo."
        )

    # --------------------------------------------------------
    # 2. Crear respaldo de los datos activos
    # --------------------------------------------------------

    print()
    print("Creando respaldo previo a la cancelación...")

    backup_path = create_backup()

    print()
    print(
        f"Respaldo creado en:\n{backup_path}"
    )

    # --------------------------------------------------------
    # 3. Verificar respaldo
    # --------------------------------------------------------

    print()
    print("Verificando integridad del respaldo...")

    if not verify_backup(
        backup_path
    ):
        raise ValueError(
            "El respaldo fue creado, pero no superó "
            "la verificación de integridad. "
            "La cancelación NO debe continuar."
        )

    # --------------------------------------------------------
    # 4. Resultado
    # --------------------------------------------------------

    print()
    print("=" * 60)
    print("RESPALDO PREVIO A CANCELACIÓN VERIFICADO")
    print("=" * 60)

    print(
        "El expediente de cancelación es íntegro."
    )

    print(
        "El respaldo previo a la cancelación es íntegro."
    )

    print()
    print(
        "La solicitud puede continuar a la siguiente "
        "etapa técnica."
    )

    print()
    print(
        "IMPORTANTE: ningún dato activo fue eliminado, "
        "movido ni modificado."
    )

    print("=" * 60)

    return backup_path

def preview_cancellation_execution(
    request_id: str
) -> dict:
    """
    Simula la ejecución técnica de una solicitud ARCO
    de cancelación.

    NO elimina, modifica ni mueve ningún dato.
    """

    request_id = request_id.strip().upper()

    # --------------------------------------------------------
    # 1. Buscar solicitud
    # --------------------------------------------------------

    request = find_request(request_id)

    if request is None:
        raise ValueError(
            f"No existe la solicitud {request_id}."
        )

    participant_id = (
        request.get("participant_id", "")
        .strip()
        .upper()
    )

    right_type = (
        request.get("right_type", "")
        .strip()
        .lower()
    )

    status = (
        request.get("status", "")
        .strip()
        .lower()
    )

    # --------------------------------------------------------
    # 2. Validaciones administrativas
    # --------------------------------------------------------

    if right_type != "cancelacion":
        raise ValueError(
            "La solicitud no corresponde al "
            "derecho de cancelación."
        )

    if status != "under_review":
        raise ValueError(
            "La solicitud no está en un estado apto "
            "para ejecución. "
            f"Estado actual: {status}"
        )

    # --------------------------------------------------------
    # 3. Inventario actual
    # --------------------------------------------------------

    inventory = build_participant_inventory(
        participant_id
    )

    registry = inventory.get("registry_found",False)
    consents = inventory.get("consents", [])
    history = inventory.get("history", [])
    summaries = inventory.get("summary_files", [])
    task_results = inventory.get(
        "task_result_files",
        []
    )
    backups = inventory.get("backup_occurrences", [])

    # --------------------------------------------------------
    # 4. Mostrar simulación
    # --------------------------------------------------------

    print()
    print("=" * 60)
    print("SIMULACIÓN DE EJECUCIÓN DE CANCELACIÓN")
    print("=" * 60)

    print(
        f"Solicitud: {request_id}"
    )
    print(
        f"Participante: {participant_id}"
    )
    print(
        f"Estado: {status}"
    )

    print()
    print("--- REGISTRO ACTIVO ---")

    if registry:
        print(
            "[RETIRARÍA] Registro del participante "
            "en participant_registry.csv"
        )
    else:
        print(
            "[SIN ACCIÓN] No existe registro activo."
        )

    print()
    print("--- HISTORIAL DE SESIONES ---")

    print(
        f"[RETIRARÍA] {len(history)} "
        "registro(s) de participant_history.csv"
    )

    print()
    print("--- SUMMARIES ---")

    if summaries:

        for path in summaries:
            print(
                f"[RETIRARÍA] {path}"
            )

    else:
        print(
            "[SIN ACCIÓN] No existen summaries."
        )

    print()
    print("--- RESULTADOS DE TAREAS ---")

    if task_results:

        for path in task_results:
            print(
                f"[RETIRARÍA] {path}"
            )

    else:
        print(
            "[SIN ACCIÓN] No existen resultados "
            "de tareas."
        )

    print()
    print("--- CONSENTIMIENTO ---")

    print(
        f"[CONSERVAR TRAZABILIDAD] "
        f"{len(consents)} registro(s)."
    )

    print(
        "Los registros de consentimiento no serían "
        "modificados por esta operación."
    )

    print()
    print("--- SOLICITUD ARCO ---")

    print(
        f"[CONSERVAR] {request_id}"
    )

    print(
        "La solicitud ARCO permanecería registrada "
        "como trazabilidad administrativa."
    )

    print()
    print("--- RESPALDOS HISTÓRICOS ---")

    print(
        f"[NO MODIFICAR] {len(backups)} respaldo(s) "
        "contienen datos históricos del participante."
    )

    print(
        "Los respaldos existentes no serían "
        "alterados automáticamente."
    )

    # --------------------------------------------------------
    # 5. Resumen estructurado
    # --------------------------------------------------------

    result = {
        "request_id": request_id,
        "participant_id": participant_id,
        "status": status,
        "registry_to_remove": bool(registry),
        "history_rows_to_remove": len(history),
        "summary_items_to_remove": len(summaries),
        "task_items_to_remove": len(task_results),
        "consent_rows_preserved": len(consents),
        "backups_untouched": len(backups),
        "dry_run": True,
    }

    print()
    print("-" * 60)
    print("MODO SIMULACIÓN")
    print(
        "Ningún dato fue eliminado, modificado, "
        "movido ni bloqueado."
    )
    print("-" * 60)

    return result


# ============================================================
# UTILIDADES SEGURAS PARA CANCELACIÓN
# ============================================================

def remove_participant_rows_from_csv(
    file_path: str | Path,
    participant_id: str
) -> int:
    """
    Retira de un CSV únicamente las filas correspondientes
    al participante indicado.

    Devuelve la cantidad de filas retiradas.

    IMPORTANTE:
    - Conserva las filas de otros participantes.
    - No elimina el archivo completo.
    - Reemplaza el contenido únicamente después de haber
      construido correctamente el nuevo conjunto de filas.
    """

    file_path = Path(file_path)

    participant_id = (
        participant_id
        .strip()
        .upper()
    )

    if not file_path.exists():
        return 0

    with open(
        file_path,
        "r",
        encoding="utf-8",
        newline=""
    ) as f:

        reader = csv.DictReader(f)

        if not reader.fieldnames:
            return 0

        fieldnames = list(
            reader.fieldnames
        )

        rows = list(reader)

    if "participant_id" not in fieldnames:
        raise ValueError(
            f"El archivo {file_path.name} no contiene "
            "la columna participant_id."
        )

    rows_to_keep = []
    removed_count = 0

    for row in rows:

        row_participant = (
            row.get(
                "participant_id",
                ""
            )
            .strip()
            .upper()
        )

        if row_participant == participant_id:
            removed_count += 1
        else:
            rows_to_keep.append(row)

    # Si no hay nada que retirar, no tocamos el archivo.
    if removed_count == 0:
        return 0

    temporary_path = file_path.with_suffix(
        file_path.suffix + ".tmp"
    )

    with open(
        temporary_path,
        "w",
        encoding="utf-8",
        newline=""
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(
            rows_to_keep
        )

    temporary_path.replace(
        file_path
    )

    return removed_count


def remove_participant_file(
    relative_path: str | Path,
    participant_id: str
) -> bool:
    """
    Elimina un archivo individual solamente si puede
    comprobarse que pertenece al participante esperado.

    Está pensado para summaries y resultados de tareas
    previamente identificados por el inventario.
    """

    relative_path = Path(
        relative_path
    )

    file_path = (
        relative_path
        if relative_path.is_absolute()
        else BASE_DIR / relative_path
    )

    participant_id = (
        participant_id
        .strip()
        .upper()
    )

    if not file_path.exists():
        return False

    if not file_path.is_file():
        raise ValueError(
            f"La ruta no corresponde a un archivo: "
            f"{file_path}"
        )

    # Verificación adicional antes de eliminar.
    participant_found = False

    try:

        with open(
            file_path,
            "r",
            encoding="utf-8",
            newline=""
        ) as f:

            reader = csv.DictReader(f)

            if (
                reader.fieldnames
                and "participant_id" in reader.fieldnames
            ):

                participant_ids = {
                    (
                        row.get(
                            "participant_id",
                            ""
                        )
                        .strip()
                        .upper()
                    )
                    for row in reader
                    if row.get(
                        "participant_id",
                        ""
                    ).strip()
                }

                # El archivo debe contener exclusivamente
                # datos del participante esperado.
                if participant_ids == {
                    participant_id
                }:
                    participant_found = True

    except Exception as e:
        raise ValueError(
            f"No fue posible validar {file_path.name}: {e}"
        ) from e

    if not participant_found:
        raise ValueError(
            f"No se eliminará {file_path.name}: "
            "no pudo comprobarse que pertenezca "
            f"exclusivamente a {participant_id}."
        )

    file_path.unlink()

    return True

def find_prepared_cancellation_record(
    request_id: str
) -> dict:
    """
    Localiza el expediente de cancelación preparado para una
    solicitud ARCO y comprueba que exista una única opción válida.

    Esta función es únicamente de consulta:
    NO elimina ni modifica datos.
    """

    request_id = request_id.strip().upper()

    # 1. Comprobar que la solicitud ARCO existe.
    request = find_request(request_id)

    if request is None:
        raise ValueError(
            f"No existe la solicitud ARCO {request_id}."
        )

    participant_id = (
        request.get("participant_id", "")
        .strip()
        .upper()
    )

    right_type = (
        request.get("right_type", "")
        .strip()
        .lower()
    )

    status = (
        request.get("status", "")
        .strip()
        .lower()
    )

    # 2. Tiene que ser específicamente una cancelación.
    if right_type != "cancelacion":
        raise ValueError(
            f"La solicitud {request_id} no corresponde "
            "al derecho de cancelación."
        )

    # 3. Debe continuar en revisión.
    if status != "under_review":
        raise ValueError(
            f"La solicitud {request_id} no está en un estado "
            f"apto para cancelación. Estado actual: {status}"
        )

    # 4. Localizar expedientes candidatos.
    if not ARCO_CANCELLATION_DIR.exists():
        raise FileNotFoundError(
            "No existe el directorio de expedientes "
            "de cancelación."
        )

    prefix = f"{request_id}_{participant_id}_"

    candidates = [
        path
        for path in ARCO_CANCELLATION_DIR.iterdir()
        if (
            path.is_dir()
            and path.name.startswith(prefix)
        )
    ]

    if not candidates:
        raise FileNotFoundError(
            f"No se encontró un expediente preparado para "
            f"{request_id} / {participant_id}."
        )

    # 5. Revisar cada candidato y conservar únicamente
    #    expedientes cuyo manifiesto coincida.
    valid_candidates = []

    for folder in candidates:

        manifest_path = (
            folder / "cancellation_manifest.json"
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

        manifest_request = (
            str(
                manifest.get("request_id", "")
            )
            .strip()
            .upper()
        )

        manifest_participant = (
            str(
                manifest.get("participant_id", "")
            )
            .strip()
            .upper()
        )

        manifest_status = (
            str(
                manifest.get("execution_status", "")
            )
            .strip()
            .lower()
        )

        if (
            manifest_request == request_id
            and manifest_participant == participant_id
            and manifest_status == "prepared"
        ):
            valid_candidates.append(
                {
                    "folder": folder,
                    "manifest": manifest,
                }
            )

    if not valid_candidates:
        raise ValueError(
            f"Se encontraron carpetas para {request_id}, "
            "pero ninguna contiene un expediente preparado "
            "válido."
        )

    # Si por alguna prueba anterior existen varios expedientes,
    # usamos el más reciente.
    valid_candidates.sort(
        key=lambda item: item["folder"].name,
        reverse=True,
    )

    selected = valid_candidates[0]

    return {
        "request_id": request_id,
        "participant_id": participant_id,
        "right_type": right_type,
        "request_status": status,
        "folder": selected["folder"],
        "manifest": selected["manifest"],
        "candidate_count": len(valid_candidates),
    }

def validate_cancellation_ready_for_execution(
    request_id: str
) -> dict:
    """
    Ejecuta las verificaciones finales necesarias antes de
    permitir una cancelación ARCO real.

    IMPORTANTE:
    Esta función NO elimina, mueve ni modifica datos activos.
    """

    request_id = request_id.strip().upper()

    print()
    print("=" * 60)
    print("VALIDACIÓN FINAL PREVIA A CANCELACIÓN")
    print("=" * 60)

    errors = []

    # --------------------------------------------------------
    # 1. Localizar solicitud y expediente preparado
    # --------------------------------------------------------

    try:
        record = find_prepared_cancellation_record(
            request_id
        )
    except Exception as e:
        return {
            "request_id": request_id,
            "participant_id": "",
            "ready_for_execution": False,
            "errors": [
                f"No fue posible localizar un expediente "
                f"preparado válido: {e}"
            ],
        }

    participant_id = record["participant_id"]
    cancellation_path = record["folder"]
    manifest = record["manifest"]

    print(f"Solicitud: {request_id}")
    print(f"Participante: {participant_id}")
    print(f"Expediente: {cancellation_path.name}")

    # --------------------------------------------------------
    # 2. Verificar nuevamente el expediente
    # --------------------------------------------------------

    print()
    print("Verificando integridad del expediente...")

    if not verify_cancellation_preparation(
        cancellation_path
    ):
        errors.append(
            "El expediente de cancelación no superó "
            "la verificación de integridad."
        )

    # --------------------------------------------------------
    # 3. Comprobar identidad administrativa
    # --------------------------------------------------------

    if (
        str(manifest.get("request_id", ""))
        .strip()
        .upper()
        != request_id
    ):
        errors.append(
            "El request_id del manifiesto no coincide."
        )

    if (
        str(manifest.get("participant_id", ""))
        .strip()
        .upper()
        != participant_id
    ):
        errors.append(
            "El participante del manifiesto no coincide."
        )

    if (
        str(manifest.get("right_type", ""))
        .strip()
        .lower()
        != "cancelacion"
    ):
        errors.append(
            "El expediente no corresponde a una cancelación."
        )

    if (
        str(manifest.get("execution_status", ""))
        .strip()
        .lower()
        != "prepared"
    ):
        errors.append(
            "El expediente no se encuentra en estado prepared."
        )

    # --------------------------------------------------------
    # 4. Verificar que los datos activos aún correspondan
    #    al participante esperado
    # --------------------------------------------------------

    inventory = build_participant_inventory(
        participant_id
    )

    source_inventory = manifest.get(
        "source_inventory",
        {}
    )

    checks = {
        "history_count": inventory.get(
            "history_count",
            0
        ),
        "consent_count": inventory.get(
            "consent_count",
            0
        ),
        "summary_count": inventory.get(
            "summary_count",
            0
        ),
        "task_result_count": inventory.get(
            "task_result_count",
            0
        ),
    }

    for field, current_value in checks.items():

        expected_value = source_inventory.get(
            field
        )

        if expected_value is None:
            errors.append(
                f"El manifiesto no contiene {field}."
            )
            continue

        if current_value != expected_value:
            errors.append(
                f"{field} cambió desde la preparación "
                f"(esperado={expected_value}, "
                f"actual={current_value})."
            )

    expected_registry = bool(
        source_inventory.get(
            "registry_found",
            False
        )
    )

    current_registry = bool(
        inventory.get(
            "registry_found",
            False
        )
    )

    if current_registry != expected_registry:
        errors.append(
            "El estado del registro activo del participante "
            "cambió desde la preparación."
        )

    # --------------------------------------------------------
    # 5. Resultado final
    # --------------------------------------------------------

    ready = len(errors) == 0

    print()
    print("-" * 60)

    if ready:

        print("READY_FOR_EXECUTION = True")
        print("-" * 60)

        print(
            "Todas las verificaciones previas fueron "
            "superadas."
        )

        print(
            "La solicitud está técnicamente preparada "
            "para la etapa de ejecución."
        )

    else:

        print("READY_FOR_EXECUTION = False")
        print("-" * 60)

        print(
            "La cancelación NO debe ejecutarse."
        )

        for error in errors:
            print(f"[ERROR] {error}")

    print()
    print(
        "IMPORTANTE: esta validación NO eliminó ni "
        "modificó ningún dato."
    )

    print("=" * 60)

    return {
        "request_id": request_id,
        "participant_id": participant_id,
        "cancellation_path": cancellation_path,
        "candidate_count": record[
            "candidate_count"
        ],
        "ready_for_execution": ready,
        "errors": errors,
    }


# ============================================================
# GENERAR TOKEN DE CONFIRMACIÓN PARA CANCELACIÓN
# ============================================================

def build_cancellation_confirmation_token(
    request_id: str
) -> str:
    """
    Genera la frase exacta que deberá proporcionarse
    para autorizar una cancelación real.

    Esta función NO modifica ningún dato.
    """

    validation = validate_cancellation_ready_for_execution(
        request_id
    )

    if not validation["ready_for_execution"]:
        raise ValueError(
            "La solicitud no superó la validación final. "
            "No puede generarse autorización de ejecución."
        )

    request_id = (
        validation["request_id"]
        .strip()
        .upper()
    )

    participant_id = (
        validation["participant_id"]
        .strip()
        .upper()
    )

    token = (
        f"CANCELAR {request_id} {participant_id}"
    )

    print()
    print("=" * 60)
    print("CONFIRMACIÓN REQUERIDA PARA CANCELACIÓN")
    print("=" * 60)
    print()
    print("Solicitud:", request_id)
    print("Participante:", participant_id)
    print()
    print(
        "Para autorizar una futura ejecución real deberá "
        "utilizarse exactamente la siguiente confirmación:"
    )
    print()
    print(token)
    print()
    print(
        "IMPORTANTE: generar esta confirmación NO elimina "
        "ni modifica ningún dato."
    )
    print("=" * 60)

    return token

def build_cancellation_execution_plan(
    request_id: str
) -> dict:
    """
    Construye el plan técnico de una cancelación ARCO real.

    Esta función NO elimina, mueve ni modifica datos.
    Únicamente determina qué elementos activos serían
    retirados y qué elementos deben conservarse por
    trazabilidad administrativa.
    """

    validation = validate_cancellation_ready_for_execution(
        request_id
    )

    if not validation.get("ready_for_execution"):
        raise ValueError(
            "La solicitud no está preparada para ejecución."
        )

    request_id = request_id.strip().upper()

    request = find_request(request_id)

    if request is None:
        raise ValueError(
            f"No existe la solicitud ARCO {request_id}."
        )

    participant_id = (
        request.get("participant_id", "")
        .strip()
        .upper()
    )

    inventory = build_participant_inventory(
        participant_id
    )

    confirmation_token = (
        build_cancellation_confirmation_token(
            request_id
        )
    )

    plan = {
        "request_id": request_id,
        "participant_id": participant_id,
        "right_type": request.get(
            "right_type",
            ""
        ),
        "request_status": request.get(
            "status",
            ""
        ),

        # Datos activos que sí serían retirados
        "remove_registry": bool(
            inventory.get("registry_found")
        ),
        "history_rows_to_remove": inventory.get(
            "history_count",
            0
        ),
        "summary_files_to_remove": list(
            inventory.get(
                "summary_files",
                []
            )
        ),
        "task_result_files_to_remove": list(
            inventory.get(
                "task_result_files",
                []
            )
        ),

        # Datos que se conservan por trazabilidad
        "consent_rows_to_preserve": inventory.get(
            "consent_count",
            0
        ),
        "arco_requests_to_preserve": inventory.get(
            "arco_request_count",
            0
        ),
        "historical_backups_to_preserve": inventory.get(
            "backup_count",
            0
        ),

        "confirmation_token": confirmation_token,

        # Sigue siendo únicamente un plan
        "dry_run": True,
    }

    return plan

def validate_cancellation_confirmation(
    request_id: str,
    confirmation: str,
) -> bool:
    """
    Valida la confirmación fuerte requerida para autorizar
    una cancelación ARCO.

    Esta función NO elimina ni modifica ningún dato.
    """

    request_id = request_id.strip().upper()
    confirmation = confirmation.strip()

    expected_confirmation = (
        build_cancellation_confirmation_token(
            request_id
        )
    )

    if confirmation != expected_confirmation:
        raise ValueError(
            "Confirmación de cancelación incorrecta.\n"
            "La operación NO fue autorizada."
        )

    return True

def execute_cancellation_request(
    request_id: str,
    confirmation: str,
    execute: bool = False,
) -> dict:
    """
    Coordina la ejecución de una solicitud ARCO de cancelación.

    Por seguridad:
    - execute=False -> realiza todas las validaciones,
      pero NO modifica datos.
    - execute=True -> permitirá la ejecución real
      en una etapa posterior.

    IMPORTANTE:
    Esta versión todavía NO ejecuta la cancelación real.
    """

    request_id = request_id.strip().upper()

    print(
        "\n"
        "============================================================"
    )
    print(
        "EJECUCIÓN CONTROLADA DE CANCELACIÓN ARCO"
    )
    print(
        "============================================================"
    )

    # --------------------------------------------------------
    # 1. VALIDACIÓN FINAL
    # --------------------------------------------------------

    validation = (
        validate_cancellation_ready_for_execution(
            request_id
        )
    )

    if not validation.get(
        "ready_for_execution",
        False
    ):
        raise ValueError(
            "La solicitud no está preparada para ejecución."
        )

    participant_id = validation[
        "participant_id"
    ]

    # --------------------------------------------------------
    # 2. CONFIRMACIÓN FUERTE
    # --------------------------------------------------------

    validate_cancellation_confirmation(
        request_id=request_id,
        confirmation=confirmation,
    )

    # --------------------------------------------------------
    # 3. PLAN ACTUALIZADO
    # --------------------------------------------------------

    plan = build_cancellation_execution_plan(
        request_id
    )

    if (
        plan.get("participant_id")
        != participant_id
    ):
        raise ValueError(
            "El participante del plan no coincide "
            "con la validación previa."
        )

    print()
    print(
        "Todas las validaciones fueron superadas."
    )

    print(
        f"Solicitud: {request_id}"
    )

    print(
        f"Participante: {participant_id}"
    )

    # --------------------------------------------------------
    # 4. BARRERA DE EJECUCIÓN
    # --------------------------------------------------------

    if not execute:

        print()
        print(
            "MODO SEGURO / DRY RUN"
        )

        print(
            "La ejecución real está BLOQUEADA."
        )

        print(
            "Ningún dato fue eliminado ni modificado."
        )

        return {
            "request_id": request_id,
            "participant_id": participant_id,
            "authorized": True,
            "executed": False,
            "reason": "execute=False",
            "plan": plan,
        }

    # --------------------------------------------------------
    # 5. OPERACIONES PREVISTAS PARA EJECUCIÓN REAL
    # --------------------------------------------------------

    execution_result = {
        "request_id": request_id,
        "participant_id": participant_id,
        "registry_rows_removed": 0,
        "history_rows_removed": 0,
        "summary_files_removed": 0,
        "task_result_files_removed": 0,
        "consent_rows_preserved": (
            plan.get(
                "consent_rows_to_preserve",
                0
            )
        ),
        "arco_requests_preserved": (
            plan.get(
                "arco_requests_to_preserve",
                0
            )
        ),
        "historical_backups_preserved": (
            plan.get(
                "historical_backups_to_preserve",
                0
            )
        ),
        "executed": False,
    }

    print()
    print(
        "OPERACIONES DE CANCELACIÓN PREPARADAS"
    )

    print(
        "Registro activo: "
        f"{'RETIRAR' if plan.get('remove_registry') else 'SIN ACCIÓN'}"
    )

    print(
        "Filas de historial previstas: "
        f"{plan.get('history_rows_to_remove', 0)}"
    )

    print(
        "Summaries previstos: "
        f"{len(plan.get('summary_files_to_remove', []))}"
    )

    print(
        "Resultados de tareas previstos: "
        f"{len(plan.get('task_result_files_to_remove', []))}"
    )


    print()
    print(
        "Consentimientos: CONSERVAR"
    )

    print(
        "Solicitud ARCO: CONSERVAR"
    )

    print(
        "Respaldos históricos: CONSERVAR"
    )

    print()
    print(
        "BARRERA FINAL ACTIVA."
    )

    print(
        "Las funciones destructivas todavía NO fueron llamadas."
    )

    # --------------------------------------------------------
    # 5.1 PREVALIDACIÓN INMEDIATA DE DATOS ACTIVOS
    # --------------------------------------------------------
    
    current_inventory = build_participant_inventory(
        participant_id
    )

    expected_history = plan.get(
        "history_rows_to_remove",
        0
    )

    expected_summaries = len(
        plan.get(
            "summary_files_to_remove",
            []
        )
    )

    expected_task_results = len(
        plan.get(
            "task_result_files_to_remove",
            []
        )
    )

    prevalidation_errors = []

    if (
        current_inventory.get("history_count", 0)
        != expected_history
    ):
        prevalidation_errors.append(
            "El historial activo cambió desde la "
            "construcción del plan."
        )

    if (
        current_inventory.get("summary_count", 0)
        != expected_summaries
    ):
        prevalidation_errors.append(
            "Los summaries activos cambiaron desde "
            "la construcción del plan."
        )

    if (
        current_inventory.get("task_result_count", 0)
        != expected_task_results
    ):
        prevalidation_errors.append(
            "Los resultados de tareas activos cambiaron "
            "desde la construcción del plan."
        )

    if (
        plan.get("remove_registry", False)
        and not current_inventory.get(
            "registry_found",
            False
        )
    ):
        prevalidation_errors.append(
            "El registro activo del participante "
            "ya no existe."
        )

    if prevalidation_errors:

        print()
        print(
            "PREVALIDACIÓN DE EJECUCIÓN FALLIDA"
        )

        for error in prevalidation_errors:
            print(
                f"[ERROR] {error}"
            )

        raise RuntimeError(
            "Los datos activos ya no coinciden con "
            "el plan de cancelación. "
            "No se modificó ningún dato."
        )

    print()
    print(
        "PREVALIDACIÓN DE DATOS ACTIVOS: OK"
    )

    print(
        f"Registro activo: "
        f"{current_inventory.get('registry_found', False)}"
    )

    print(
        f"Historial: "
        f"{current_inventory.get('history_count', 0)}"
    )

    print(
        f"Summaries: "
        f"{current_inventory.get('summary_count', 0)}"
    )

    print(
        f"Resultados de tareas: "
         f"{current_inventory.get('task_result_count', 0)}"
    )

    # --------------------------------------------------------
    # 6. EJECUCIÓN REAL CONTROLADA
    # --------------------------------------------------------

    print()
    print(
        "INICIANDO CANCELACIÓN DE DATOS ACTIVOS..."
    )

    # --------------------------------------------------------
    # 6.1 SUMMARIES
    # --------------------------------------------------------

    for relative_path in plan.get(
        "summary_files_to_remove",
        []
    ):

        removed = remove_participant_file(
            relative_path=relative_path,
            participant_id=participant_id,
        )

        if removed:
            execution_result[
                "summary_files_removed"
            ] += 1

            print(
                f"[OK] Summary retirado: {relative_path}"
            )

    # --------------------------------------------------------
    # 6.2 RESULTADOS DE TAREAS
    # --------------------------------------------------------

    for relative_path in plan.get(
        "task_result_files_to_remove",
        []
    ):

        removed = remove_participant_file(
            relative_path=relative_path,
            participant_id=participant_id,
        )

        if removed:
            execution_result[
                "task_result_files_removed"
            ] += 1

            print(
                f"[OK] Resultado retirado: {relative_path}"
            )

    # --------------------------------------------------------
    # 6.3 HISTORIAL DE SESIONES
    # --------------------------------------------------------

    execution_result[
        "history_rows_removed"
    ] = remove_participant_rows_from_csv(
        file_path=HISTORY_FILE,
        participant_id=participant_id,
    )

    print(
        "[OK] Filas retiradas del historial: "
        f"{execution_result['history_rows_removed']}"
    )

    # --------------------------------------------------------
    # 6.4 REGISTRO ACTIVO
    # --------------------------------------------------------

    if plan.get(
        "remove_registry",
        False
    ):

        execution_result[
            "registry_rows_removed"
        ] = remove_participant_rows_from_csv(
            file_path=REGISTRY_FILE,
            participant_id=participant_id,
        )

        print(
            "[OK] Filas retiradas del registro: "
            f"{execution_result['registry_rows_removed']}"
        )

    # --------------------------------------------------------
    # 7. VERIFICACIÓN DE CANTIDADES
    # --------------------------------------------------------

    errors = []

    expected_history = plan.get(
        "history_rows_to_remove",
        0
    )

    expected_summaries = len(
        plan.get(
            "summary_files_to_remove",
            []
        )
    )

    expected_task_results = len(
        plan.get(
            "task_result_files_to_remove",
            []
        )
    )

    if (
        execution_result["history_rows_removed"]
        != expected_history
    ):

        errors.append(
            "La cantidad de filas retiradas del historial "
            "no coincide con el plan."
        )

    if (
        execution_result["summary_files_removed"]
        != expected_summaries
    ):

        errors.append(
            "La cantidad de summaries retirados "
            "no coincide con el plan."
        )

    if (
        execution_result["task_result_files_removed"]
        != expected_task_results
    ):
        errors.append(
            "La cantidad de resultados de tareas retirados "
            "no coincide con el plan."
        )

    if plan.get(
        "remove_registry",
        False
    ):

        if (
            execution_result["registry_rows_removed"]
            != 1
        ):
            errors.append(
                "No se retiró exactamente un registro "
                "del participante."
            )

    # --------------------------------------------------------
    # 8. RESULTADO DE LA EJECUCIÓN
    # --------------------------------------------------------

    execution_result[
        "errors"
    ] = errors

    execution_result[
        "executed"
    ] = True

    execution_result[
        "execution_verified"
    ] = not errors

    print()
    print(
        "============================================================"
    )

    if errors:

        print(
            "CANCELACIÓN EJECUTADA CON INCONSISTENCIAS"
        )

        print(
            "============================================================"
        )

        for error in errors:
            print(
                f"[ERROR] {error}"
            )

        print()
        print(
            "La solicitud ARCO NO debe marcarse "
            "como resuelta."
        )

    else:

        print(
            "OPERACIONES DE CANCELACIÓN EJECUTADAS"
        )

        print(
            "============================================================"
        )

        print(
            f"Registro retirado: "
            f"{execution_result['registry_rows_removed']}"
        )

        print(
            f"Filas de historial retiradas: "
            f"{execution_result['history_rows_removed']}"
        )

        print(
            f"Summaries retirados: "
            f"{execution_result['summary_files_removed']}"
        )

        print(
            f"Resultados de tareas retirados: "
            f"{execution_result['task_result_files_removed']}"
        )

        print()
        print(
            "Consentimiento conservado."
        )

        print(
            "Solicitud ARCO conservada."
        )

        print(
            "Respaldos históricos conservados."
        )

        print()
        print(
            "IMPORTANTE: la solicitud todavía NO "
            "se marcó como resuelta."
        )

        print(
            "Debe realizarse la verificación "
            "post-cancelación."
        )

    print(
        "============================================================"
    )

    return execution_result


# ============================================================
# VERIFICACIÓN POST-CANCELACIÓN
# ============================================================

def verify_cancellation_execution(
    request_id: str
) -> dict:
    """
    Verifica el estado real del sistema después de ejecutar
    una solicitud ARCO de cancelación.

    La cancelación se considera correctamente ejecutada si:

    - El participante ya no existe en el registro activo.
    - No quedan filas suyas en el historial.
    - No quedan summaries activos.
    - No quedan resultados de tareas activos.
    - El consentimiento se conserva para trazabilidad.
    - La solicitud ARCO se conserva.
    - Los respaldos históricos no fueron modificados.

    Esta función NO elimina ni modifica datos.
    """

    request_id = request_id.strip().upper()

    print()
    print(
        "============================================================"
    )
    print(
        "VERIFICACIÓN POST-CANCELACIÓN ARCO"
    )
    print(
        "============================================================"
    )

    # --------------------------------------------------------
    # 1. LOCALIZAR SOLICITUD
    # --------------------------------------------------------

    request = find_request(
        request_id
    )

    if not request:
        raise ValueError(
            f"No existe la solicitud {request_id}."
        )

    participant_id = (
        request.get(
            "participant_id",
            ""
        )
        .strip()
        .upper()
    )

    if not participant_id:
        raise ValueError(
            "La solicitud no contiene participant_id."
        )

    print(
        f"Solicitud: {request_id}"
    )
    print(
        f"Participante: {participant_id}"
    )

    # --------------------------------------------------------
    # 2. RECONSTRUIR INVENTARIO ACTUAL
    # --------------------------------------------------------

    inventory = build_participant_inventory(
        participant_id
    )

    registry_found = bool(
        inventory.get(
            "registry_found",
            False
        )
    )

    history_count = int(
        inventory.get(
            "history_count",
            0
        )
    )

    summary_count = int(
        inventory.get(
            "summary_count",
            0
        )
    )

    task_result_count = int(
        inventory.get(
            "task_result_count",
            0
        )
    )

    consent_count = int(
        inventory.get(
            "consent_count",
            0
        )
    )

    arco_request_count = int(
        inventory.get(
            "arco_request_count",
            0
        )
    )

    backup_count = int(
        inventory.get(
            "backup_count",
            0
        )
    )

    # --------------------------------------------------------
    # 3. VERIFICAR DATOS ACTIVOS
    # --------------------------------------------------------

    print()
    print(
        "--- DATOS ACTIVOS ---"
    )

    active_data_ok = True
    errors = []

    if registry_found:

        print(
            "[ERROR] El participante todavía aparece "
            "en participant_registry.csv"
        )

        errors.append(
            "El participante permanece en el registro activo."
        )

        active_data_ok = False

    else:

        print(
            "[OK] Registro activo retirado."
        )

    if history_count != 0:

        print(
            f"[ERROR] Persisten {history_count} "
            "fila(s) de historial."
        )

        errors.append(
            f"Persisten {history_count} filas de historial."
        )

        active_data_ok = False

    else:

        print(
            "[OK] Historial activo retirado."
        )

    if summary_count != 0:

        print(
            f"[ERROR] Persisten {summary_count} "
            "summary(s)."
        )

        errors.append(
            f"Persisten {summary_count} summaries."
        )

        active_data_ok = False

    else:

        print(
            "[OK] Summaries activos retirados."
        )

    if task_result_count != 0:

        print(
            f"[ERROR] Persisten {task_result_count} "
            "resultado(s) de tareas."
        )

        errors.append(
            f"Persisten {task_result_count} resultados "
            "de tareas."
        )

        active_data_ok = False

    else:

        print(
            "[OK] Resultados de tareas activos retirados."
        )

    # --------------------------------------------------------
    # 4. VERIFICAR TRAZABILIDAD CONSERVADA
    # --------------------------------------------------------

    print()
    print(
        "--- TRAZABILIDAD CONSERVADA ---"
    )

    traceability_ok = True

    if consent_count > 0:

        print(
            f"[OK] Consentimiento conservado: "
            f"{consent_count} registro(s)."
        )

    else:

        print(
            "[ERROR] No se encontró el consentimiento "
            "que debía conservarse."
        )

        errors.append(
            "No se conserva registro de consentimiento."
        )

        traceability_ok = False

    if arco_request_count > 0:

        print(
            f"[OK] Solicitud ARCO conservada: "
            f"{arco_request_count} registro(s)."
        )

    else:

        print(
            "[ERROR] La solicitud ARCO ya no está registrada."
        )

        errors.append(
            "No se conserva la solicitud ARCO."
        )

        traceability_ok = False

    if backup_count > 0:

        print(
            f"[OK] Respaldos históricos detectados: "
            f"{backup_count}."
        )

    else:

        print(
            "[ADVERTENCIA] No se detectaron respaldos "
            "históricos."
        )

        errors.append(
            "No se detectaron respaldos históricos."
        )

        traceability_ok = False

    # --------------------------------------------------------
    # 5. RESULTADO FINAL
    # --------------------------------------------------------

    post_cancellation_verified = (
        active_data_ok
        and traceability_ok
    )

    print()
    print(
        "------------------------------------------------------------"
    )

    if post_cancellation_verified:

        print(
            "POST_CANCELLATION_VERIFIED = True"
        )

        print(
            "La cancelación fue verificada correctamente."
        )

        print(
            "Los datos activos del participante ya no están "
            "presentes y la trazabilidad requerida se conserva."
        )

    else:

        print(
            "POST_CANCELLATION_VERIFIED = False"
        )

        print(
            "La cancelación presenta inconsistencias."
        )

        print(
            "La solicitud NO debe marcarse como resuelta."
        )

    print(
        "------------------------------------------------------------"
    )

    return {
        "request_id": request_id,
        "participant_id": participant_id,
        "registry_found": registry_found,
        "history_count": history_count,
        "summary_count": summary_count,
        "task_result_count": task_result_count,
        "consent_count": consent_count,
        "arco_request_count": arco_request_count,
        "backup_count": backup_count,
        "active_data_ok": active_data_ok,
        "traceability_ok": traceability_ok,
        "post_cancellation_verified": (
            post_cancellation_verified
        ),
        "errors": errors,
    }


def resolve_cancellation_request(
    request_id: str
) -> dict:
    """
    Cierra formalmente una solicitud ARCO de cancelación
    únicamente después de comprobar que la ejecución fue
    verificada correctamente.

    Esta función NO elimina datos del participante.
    Solamente actualiza el estado administrativo de la
    solicitud ARCO mediante el gestor de solicitudes.
    """

    request_id = request_id.strip().upper()

    print()
    print(
        "============================================================"
    )
    print(
        "CIERRE FORMAL DE SOLICITUD ARCO"
    )
    print(
        "============================================================"
    )

    # --------------------------------------------------------
    # 1. LOCALIZAR LA SOLICITUD
    # --------------------------------------------------------

    request = find_request(
        request_id
    )

    if request is None:
        raise ValueError(
            f"No se encontró la solicitud {request_id}."
        )

    participant_id = (
        request.get(
            "participant_id",
            ""
        )
        .strip()
        .upper()
    )

    right_type = (
        request.get(
            "right_type",
            ""
        )
        .strip()
        .lower()
    )

    current_status = (
        request.get(
            "status",
            ""
        )
        .strip()
        .lower()
    )

    if right_type not in {
        "cancelacion",
        "cancelación",
    }:
        raise ValueError(
            "La solicitud no corresponde al "
            "derecho ARCO de cancelación."
        )

    # --------------------------------------------------------
    # 2. EVITAR UN SEGUNDO CIERRE
    # --------------------------------------------------------

    if current_status == "resolved":

        print()
        print(
            "[INFO] La solicitud ya se encuentra resuelta."
        )

        return {
            "request_id": request_id,
            "participant_id": participant_id,
            "resolved": True,
            "already_resolved": True,
            "status": "resolved",
            "resolved_at": request.get(
                "resolved_at",
                ""
            ),
        }

    if current_status != "under_review":
        raise ValueError(
            "La solicitud no se encuentra en un "
            "estado válido para cierre. "
            f"Estado actual: {current_status}"
        )

    # --------------------------------------------------------
    # 3. VERIFICACIÓN POST-CANCELACIÓN
    # --------------------------------------------------------

    verification = verify_cancellation_execution(
        request_id
    )

    if not verification.get(
        "post_cancellation_verified",
        False
    ):
        raise RuntimeError(
            "La solicitud NO puede marcarse como resuelta. "
            "La verificación post-cancelación no fue superada."
        )

    verified_participant_id = (
        verification.get(
            "participant_id",
            ""
        )
        .strip()
        .upper()
    )

    if verified_participant_id != participant_id:
        raise ValueError(
            "El participante de la solicitud ARCO "
            "no coincide con la verificación "
            "post-cancelación."
        )

    if not verification.get(
        "active_data_ok",
        False
    ):
        raise RuntimeError(
            "La cancelación no puede cerrarse porque "
            "la comprobación de datos activos no fue superada."
        )

    if not verification.get(
        "traceability_ok",
        False
    ):
        raise RuntimeError(
            "La cancelación no puede cerrarse porque "
            "la trazabilidad requerida no fue conservada."
        )

    print()
    print(
        "[OK] Verificación post-cancelación superada."
    )

    print(
        "[OK] Los datos activos fueron retirados."
    )

    print(
        "[OK] La trazabilidad requerida fue conservada."
    )

    print(
        f"[OK] Participante: {participant_id}"
    )

    # --------------------------------------------------------
    # 4. TRANSICIÓN ADMINISTRATIVA
    # --------------------------------------------------------

    updated_request = update_request_status(
        request_id=request_id,
        new_status="resolved",
        notes=(
            "Cancelación ejecutada y verificada "
            "correctamente. Datos activos retirados "
            "y trazabilidad administrativa conservada."
        ),
    )

    # --------------------------------------------------------
    # 5. VERIFICACIÓN DEL CIERRE
    # --------------------------------------------------------

    final_request = find_request(
        request_id
    )

    if final_request is None:
        raise RuntimeError(
            "La solicitud fue actualizada pero no pudo "
            "volver a localizarse para verificar el cierre."
        )

    final_status = (
        final_request.get(
            "status",
            ""
        )
        .strip()
        .lower()
    )

    if final_status != "resolved":
        raise RuntimeError(
            "No fue posible confirmar el estado final "
            "resolved de la solicitud ARCO."
        )

    resolved_at = final_request.get(
        "resolved_at",
        ""
    )

    # --------------------------------------------------------
    # 6. RESULTADO
    # --------------------------------------------------------

    print()
    print(
        "============================================================"
    )
    print(
        "SOLICITUD ARCO RESUELTA"
    )
    print(
        "============================================================"
    )

    print(
        f"Solicitud: {request_id}"
    )

    print(
        f"Participante: {participant_id}"
    )

    print(
        "Estado: resolved"
    )

    print(
        f"Fecha de resolución: {resolved_at}"
    )

    print()
    print(
        "La cancelación fue ejecutada, verificada "
        "y cerrada administrativamente."
    )

    return {
        "request_id": request_id,
        "participant_id": participant_id,
        "resolved": True,
        "already_resolved": False,
        "status": final_status,
        "resolved_at": resolved_at,
        "verification": verification,
    }


# ============================================================
# UTILIDADES DE EXPORTACIÓN
# ============================================================

def write_csv(
    file_path: Path,
    rows: list[dict]
):
    """
    Escribe una lista de diccionarios en CSV.
    """

    if not rows:
        return

    fieldnames = []

    for row in rows:
        for key in row.keys():
            if key not in fieldnames:
                fieldnames.append(key)

    with open(
        file_path,
        "w",
        encoding="utf-8",
        newline=""
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=fieldnames
        )

        writer.writeheader()

        for row in rows:

            clean_row = {
                field: row.get(
                    field,
                    ""
                )
                for field in fieldnames
            }

            writer.writerow(
                clean_row
            )


def load_participant_rows_from_files(
    relative_files: list[str],
    participant_id: str
) -> list[dict]:
    """
    Lee archivos CSV ya identificados por el inventario
    y conserva únicamente filas del participante solicitado.
    """

    participant_id = (
        participant_id
        .strip()
        .upper()
    )

    rows = []

    for relative_file in relative_files:

        file_path = (
            BASE_DIR
            / relative_file
        )

        if not file_path.exists():
            continue

        try:

            with open(
                file_path,
                "r",
                encoding="utf-8",
                newline=""
            ) as f:

                reader = csv.DictReader(f)

                for row in reader:

                    if (
                        row.get(
                            "participant_id",
                            ""
                        )
                        .strip()
                        .upper()
                        == participant_id
                    ):

                        rows.append(
                            dict(row)
                        )

        except Exception:
            continue

    return rows


# ============================================================
# EJECUTAR DERECHO DE ACCESO
# ============================================================

def execute_access_request(
    request_id: str
) -> Path:
    """
    Genera un paquete de acceso con los datos correspondientes
    únicamente al participante de la solicitud.

    NO modifica ni elimina los datos originales.
    """

    request = validate_request_for_execution(
        request_id
    )

    right_type = (
        request.get(
            "right_type",
            ""
        )
        .strip()
        .lower()
    )

    if right_type != "acceso":
        raise ValueError(
            "Esta función únicamente puede ejecutar "
            "solicitudes de ACCESO."
        )

    participant_id = (
        request[
            "participant_id"
        ]
        .strip()
        .upper()
    )

    inventory = build_participant_inventory(
        participant_id
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    export_path = (
        ARCO_EXPORT_DIR
        / (
            f"{request['request_id']}_"
            f"{participant_id}_"
            f"{timestamp}"
        )
    )

    export_path.mkdir(
        parents=True,
        exist_ok=False
    )

    # --------------------------------------------------------
    # REGISTRO DEL PARTICIPANTE
    # --------------------------------------------------------

    registry_record = find_registry_record(
        participant_id
    )

    participant_record = {}

    if registry_record:

        # Deliberadamente NO exportamos access_code.
        participant_record = {
            "participant_id": registry_record.get(
                "participant_id",
                ""
            ),
            "created_at": registry_record.get(
                "created_at",
                ""
            ),
        }

    participant_json = (
        export_path
        / "participant.json"
    )

    with open(
        participant_json,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            participant_record,
            f,
            indent=4,
            ensure_ascii=False
        )

    # --------------------------------------------------------
    # HISTORIAL
    # --------------------------------------------------------

    if inventory[
        "history"
    ]:

        write_csv(
            export_path
            / "session_history.csv",
            inventory[
                "history"
            ]
        )

    # --------------------------------------------------------
    # CONSENTIMIENTOS
    # --------------------------------------------------------

    if inventory[
        "consents"
    ]:

        write_csv(
            export_path
            / "consents.csv",
            inventory[
                "consents"
            ]
        )

    # --------------------------------------------------------
    # SUMMARIES
    # --------------------------------------------------------

    summary_rows = (
        load_participant_rows_from_files(
            inventory[
                "summary_files"
            ],
            participant_id
        )
    )

    if summary_rows:

        write_csv(
            export_path
            / "summaries.csv",
            summary_rows
        )

    # --------------------------------------------------------
    # RESULTADOS DE TAREAS
    # --------------------------------------------------------

    task_rows = (
        load_participant_rows_from_files(
            inventory[
                "task_result_files"
            ],
            participant_id
        )
    )

    if task_rows:

        write_csv(
            export_path
            / "task_results.csv",
            task_rows
        )

    # --------------------------------------------------------
    # MANIFIESTO DEL PAQUETE
    # --------------------------------------------------------

    exported_files = []

    for file_path in export_path.iterdir():

        if not file_path.is_file():
            continue

        if file_path.name == "export_manifest.json":
            continue

        exported_files.append({
            "file": file_path.name,
            "size_bytes": file_path.stat().st_size,
            "sha256": calculate_sha256(
                file_path
            ),
        })

    manifest = {
        "export_version": "1.0",
        "request_id": request[
            "request_id"
        ],
        "participant_id": participant_id,
        "right_type": "acceso",
        "created_at": datetime.now().isoformat(
            timespec="seconds"
        ),
        "file_count": len(
            exported_files
        ),
        "files": exported_files,
        "note": (
            "Paquete generado para atender una solicitud "
            "de acceso. No contiene códigos de acceso "
            "ni información de otros participantes."
        ),
    }

    with open(
        export_path
        / "export_manifest.json",
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            manifest,
            f,
            indent=4,
            ensure_ascii=False
        )

    return export_path


# ============================================================
# VERIFICAR EXPORTACIÓN DE DERECHO DE ACCESO
# ============================================================

def verify_access_export(
    export_path: str | Path
) -> bool:
    """
    Verifica la integridad y el aislamiento de una
    exportación ARCO de derecho de acceso.

    Comprueba:
    - existencia del manifiesto;
    - solicitud y participante;
    - hashes SHA-256;
    - ausencia de access_code;
    - ausencia de otros participantes;
    - estado administrativo de la solicitud.

    NO modifica ningún dato.
    """

    export_path = Path(export_path)

    print()
    print("=" * 60)
    print("VERIFICACIÓN DE EXPORTACIÓN ARCO")
    print("=" * 60)

    # --------------------------------------------------------
    # 1. VALIDAR CARPETA
    # --------------------------------------------------------

    if not export_path.exists():
        print(
            "[ERROR] La carpeta de exportación no existe."
        )
        return False

    if not export_path.is_dir():
        print(
            "[ERROR] La ruta indicada no es una carpeta."
        )
        return False

    manifest_path = (
        export_path
        / "export_manifest.json"
    )

    if not manifest_path.exists():
        print(
            "[ERROR] No existe export_manifest.json."
        )
        return False

    # --------------------------------------------------------
    # 2. CARGAR MANIFIESTO
    # --------------------------------------------------------

    try:

        with open(
            manifest_path,
            "r",
            encoding="utf-8"
        ) as f:

            manifest = json.load(f)

    except Exception as e:

        print(
            f"[ERROR] No fue posible leer el manifiesto: {e}"
        )
        return False

    request_id = (
        str(
            manifest.get(
                "request_id",
                ""
            )
        )
        .strip()
        .upper()
    )

    participant_id = (
        str(
            manifest.get(
                "participant_id",
                ""
            )
        )
        .strip()
        .upper()
    )

    print(
        f"Solicitud: {request_id}"
    )

    print(
        f"Participante esperado: {participant_id}"
    )

    print()

    errors = []

    # --------------------------------------------------------
    # 3. VALIDAR SOLICITUD ARCO
    # --------------------------------------------------------

    request = find_request(
        request_id
    )

    if request is None:

        errors.append(
            "La solicitud indicada en el manifiesto "
            "no existe."
        )

    else:

        request_participant = (
            request.get(
                "participant_id",
                ""
            )
            .strip()
            .upper()
        )

        request_right = (
            request.get(
                "right_type",
                ""
            )
            .strip()
            .lower()
        )

        if request_participant != participant_id:

            errors.append(
                "El participante del manifiesto no "
                "coincide con la solicitud ARCO."
            )

        if request_right != "acceso":

            errors.append(
                "La solicitud no corresponde al "
                "derecho de acceso."
            )

    # --------------------------------------------------------
    # 4. VALIDAR ARCHIVOS Y HASHES
    # --------------------------------------------------------

    manifest_files = manifest.get(
        "files",
        []
    )

    if not isinstance(
        manifest_files,
        list
    ):

        errors.append(
            "La sección 'files' del manifiesto "
            "no es válida."
        )

        manifest_files = []

    for file_info in manifest_files:

        file_name = str(
            file_info.get(
                "file",
                ""
            )
        ).strip()

        expected_hash = str(
            file_info.get(
                "sha256",
                ""
            )
        ).strip().lower()

        if not file_name:

            errors.append(
                "El manifiesto contiene una entrada "
                "de archivo sin nombre."
            )
            continue

        file_path = (
            export_path
            / file_name
        )

        if not file_path.exists():

            print(
                f"[ERROR] {file_name}"
            )

            errors.append(
                f"Falta el archivo {file_name}."
            )

            continue

        current_hash = (
            calculate_sha256(
                file_path
            )
            .lower()
        )

        if current_hash != expected_hash:

            print(
                f"[ERROR] {file_name} "
                "(hash diferente)"
            )

            errors.append(
                f"El hash de {file_name} "
                f"no coincide."
            )

        else:

            print(
                f"[OK] {file_name}"
            )

    # --------------------------------------------------------
    # 5. COMPROBAR ARCHIVOS NO DECLARADOS
    # --------------------------------------------------------

    declared_files = {
        str(
            item.get(
                "file",
                ""
            )
        )
        for item in manifest_files
    }

    actual_files = {
        file_path.name
        for file_path in export_path.iterdir()
        if (
            file_path.is_file()
            and file_path.name
            != "export_manifest.json"
        )
    }

    undeclared_files = (
        actual_files
        - declared_files
    )

    if undeclared_files:

        errors.append(
            "Existen archivos no declarados en el "
            "manifiesto: "
            + ", ".join(
                sorted(
                    undeclared_files
                )
            )
        )

    # --------------------------------------------------------
    # 6. BUSCAR CÓDIGOS DE ACCESO
    # --------------------------------------------------------

    access_code_found = False

    for file_path in export_path.iterdir():

        if not file_path.is_file():
            continue

        try:

            text = file_path.read_text(
                encoding="utf-8"
            )

        except Exception:
            continue

        if "access_code" in text.lower():

            access_code_found = True

            errors.append(
                f"Se encontró el campo access_code "
                f"en {file_path.name}."
            )

    if not access_code_found:

        print(
            "[OK] No se encontraron códigos de acceso."
        )

    # --------------------------------------------------------
    # 7. VALIDAR AISLAMIENTO DEL PARTICIPANTE
    # --------------------------------------------------------

    foreign_participants = set()

    csv_files = list(
        export_path.glob(
            "*.csv"
        )
    )

    for csv_file in csv_files:

        try:

            with open(
                csv_file,
                "r",
                encoding="utf-8",
                newline=""
            ) as f:

                reader = csv.DictReader(f)

                if (
                    not reader.fieldnames
                    or "participant_id"
                    not in reader.fieldnames
                ):
                    continue

                for row in reader:

                    row_pid = (
                        row.get(
                            "participant_id",
                            ""
                        )
                        .strip()
                        .upper()
                    )

                    if (
                        row_pid
                        and row_pid
                        != participant_id
                    ):

                        foreign_participants.add(
                            row_pid
                        )

        except Exception as e:

            errors.append(
                f"No fue posible revisar "
                f"{csv_file.name}: {e}"
            )

    # Revisar participant.json también.

    participant_json = (
        export_path
        / "participant.json"
    )

    if participant_json.exists():

        try:

            with open(
                participant_json,
                "r",
                encoding="utf-8"
            ) as f:

                participant_data = json.load(
                    f
                )

            json_pid = (
                str(
                    participant_data.get(
                        "participant_id",
                        ""
                    )
                )
                .strip()
                .upper()
            )

            if (
                json_pid
                and json_pid
                != participant_id
            ):

                foreign_participants.add(
                    json_pid
                )

        except Exception as e:

            errors.append(
                "No fue posible validar "
                f"participant.json: {e}"
            )

    if foreign_participants:

        errors.append(
            "Se encontraron datos pertenecientes a "
            "otros participantes: "
            + ", ".join(
                sorted(
                    foreign_participants
                )
            )
        )

    else:

        print(
            "[OK] No se encontraron datos de "
            "otros participantes."
        )

    # --------------------------------------------------------
    # 8. VALIDAR MANIFIESTO
    # --------------------------------------------------------

    if request_id:

        print(
            f"[OK] El manifiesto corresponde a "
            f"{request_id}."
        )

    else:

        errors.append(
            "El manifiesto no contiene request_id."
        )

    manifest_right = (
        str(
            manifest.get(
                "right_type",
                ""
            )
        )
        .strip()
        .lower()
    )

    if manifest_right != "acceso":

        errors.append(
            "El manifiesto no corresponde a una "
            "exportación de acceso."
        )

    # --------------------------------------------------------
    # 9. VALIDAR ESTADO ADMINISTRATIVO
    # --------------------------------------------------------

    if request is not None:

        request_status = (
            request.get(
                "status",
                ""
            )
            .strip()
            .lower()
        )

        if request_status == "under_review":

            print(
                "[OK] La solicitud permanece en "
                "under_review."
            )

        else:

            errors.append(
                "La solicitud no está en "
                f"under_review. Estado actual: "
                f"{request_status}"
            )

    # --------------------------------------------------------
    # RESULTADO
    # --------------------------------------------------------

    print()
    print("-" * 60)

    if errors:

        print(
            "EXPORTACIÓN ARCO CON INCONSISTENCIAS"
        )

        print("-" * 60)

        for error in errors:

            print(
                f"[ERROR] {error}"
            )

        print()
        print(
            "La solicitud NO debe marcarse "
            "como resuelta."
        )

        return False

    print(
        "EXPORTACIÓN ARCO ÍNTEGRA"
    )

    print("-" * 60)

    print(
        "La exportación pasó todas las "
        "verificaciones."
    )

    print(
        "La solicitud puede continuar con "
        "el proceso administrativo de atención."
    )

    return True


# ============================================================
# PRUEBA MANUAL
# ============================================================

if __name__ == "__main__":

    request_id = input(
        "Solicitud ARCO a simular "
        "(ej. ARCO-0002): "
    ).strip().upper()

    try:

        print_execution_plan(
            request_id
        )

    except Exception as e:

        print()
        print(
            f"[ERROR] {e}"
        )