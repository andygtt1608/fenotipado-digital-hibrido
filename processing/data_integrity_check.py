from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd


# ============================================================
# RUTAS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

PARTICIPANTS_DIR = BASE_DIR / "data" / "participants"
PROCESSED_DIR = BASE_DIR / "data" / "processed"

REGISTRY_FILE = PARTICIPANTS_DIR / "participant_registry.csv"
HISTORY_FILE = PARTICIPANTS_DIR / "participant_history.csv"
CONSENT_FILE = PARTICIPANTS_DIR / "consent_log.csv"

SUMMARY_DIR = PROCESSED_DIR / "summaries"
TASKS_DIR = PROCESSED_DIR / "tasks"
REPORTS_DIR = PROCESSED_DIR / "reports"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# VERSIONES ACTUALES
# ============================================================

CURRENT_PIPELINE_VERSION = "1.0"
CURRENT_FEATURE_VERSION = "1.0"
CURRENT_SUMMARY_VERSION = "2.0"
CURRENT_IAD_VERSION = "1.0"
CURRENT_NOTICE_VERSION = "1.0"


# ============================================================
# CONFIGURACIÓN DEL PROTOCOLO
# ============================================================

VALID_TASKS = {
    "transcription": "low",
    "reading": "medium",
    "nback": "high",
}

PARTICIPANT_PATTERN = re.compile(r"^P\d{3,}$")
SESSION_PATTERN = re.compile(r"^S\d{3,}$")


# ============================================================
# RESULTADOS DE AUDITORÍA
# ============================================================

issues: list[dict] = []


def add_issue(
    status: str,
    area: str,
    message: str,
    key: str = "",
    file: str = "",
):
    issues.append({
        "status": status,
        "area": area,
        "key": key,
        "message": message,
        "file": file,
    })


# ============================================================
# UTILIDADES
# ============================================================

def normalize_text(value) -> str:
    if pd.isna(value):
        return ""

    return str(value).strip()


def normalize_upper(value) -> str:
    return normalize_text(value).upper()


def normalize_lower(value) -> str:
    return normalize_text(value).lower()


def normalize_version(value) -> str:
    """
    Convierte 2, 2.0, '2.0', etc. a una representación comparable.
    """

    text = normalize_text(value)

    if not text:
        return ""

    try:
        number = float(text)

        if number.is_integer():
            return f"{int(number)}.0"

        return str(number)

    except ValueError:
        return text


def normalize_bool(value) -> bool:
    return normalize_lower(value) in {
        "true",
        "1",
        "yes",
        "si",
        "sí",
    }


def safe_read_csv(path: Path) -> pd.DataFrame:
    try:
        if not path.exists():
            return pd.DataFrame()

        return pd.read_csv(path)

    except Exception as exc:
        add_issue(
            "ERROR",
            "lectura",
            f"No se pudo leer el archivo: {exc}",
            file=path.name,
        )
        return pd.DataFrame()


def safe_number(value):
    try:
        if pd.isna(value):
            return None

        return float(value)

    except Exception:
        return None


def valid_range(
    value,
    minimum: float,
    maximum: float,
) -> bool:

    number = safe_number(value)

    if number is None:
        return False

    return minimum <= number <= maximum


def make_key(
    participant_id: str,
    session_id: str,
    task_type: str,
) -> str:

    return (
        f"{participant_id}/"
        f"{session_id}/"
        f"{task_type}"
    )


# ============================================================
# CARGA DE DATOS BASE
# ============================================================

registry_df = safe_read_csv(REGISTRY_FILE)
history_df = safe_read_csv(HISTORY_FILE)
consent_df = safe_read_csv(CONSENT_FILE)


# ============================================================
# 1. REGISTRO DE PARTICIPANTES
# ============================================================

print("\n=== REGISTRO DE PARTICIPANTES ===")

registered_participants: set[str] = set()

if registry_df.empty:

    add_issue(
        "ERROR",
        "participantes",
        "No existe un registro válido de participantes.",
        file=REGISTRY_FILE.name,
    )

else:

    required_registry_columns = {
        "participant_id",
        "access_code",
    }

    missing = required_registry_columns - set(
        registry_df.columns
    )

    if missing:

        add_issue(
            "ERROR",
            "participantes",
            (
                "Faltan columnas obligatorias en el registro: "
                + ", ".join(sorted(missing))
            ),
            file=REGISTRY_FILE.name,
        )

    else:

        registry_df["participant_id"] = (
            registry_df["participant_id"]
            .map(normalize_upper)
        )

        registered_participants = set(
            registry_df["participant_id"]
            .dropna()
            .tolist()
        )

        # IDs inválidos
        for participant_id in registered_participants:

            if not PARTICIPANT_PATTERN.match(
                participant_id
            ):
                add_issue(
                    "ERROR",
                    "participantes",
                    "Formato de participant_id inválido.",
                    key=participant_id,
                    file=REGISTRY_FILE.name,
                )

        # participant_id duplicado
        duplicate_ids = registry_df[
            registry_df.duplicated(
                subset=["participant_id"],
                keep=False,
            )
        ]

        for participant_id in (
            duplicate_ids["participant_id"]
            .dropna()
            .unique()
        ):
            add_issue(
                "ERROR",
                "participantes",
                "participant_id duplicado.",
                key=participant_id,
                file=REGISTRY_FILE.name,
            )

        # access_code duplicado
        duplicate_codes = registry_df[
            registry_df.duplicated(
                subset=["access_code"],
                keep=False,
            )
        ]

        for code in (
            duplicate_codes["access_code"]
            .dropna()
            .unique()
        ):
            add_issue(
                "ERROR",
                "participantes",
                "Código de acceso duplicado.",
                key=str(code),
                file=REGISTRY_FILE.name,
            )


# ============================================================
# 2. HISTORIAL DE SESIONES
# ============================================================

print("=== HISTORIAL DE SESIONES ===")

history_keys: set[tuple[str, str, str]] = set()
history_conditions: dict[
    tuple[str, str, str],
    str
] = {}

if history_df.empty:

    add_issue(
        "WARN",
        "historial",
        "No existen sesiones registradas en el historial.",
        file=HISTORY_FILE.name,
    )

else:

    required_history_columns = {
        "participant_id",
        "session_id",
        "task_type",
        "condition",
    }

    missing = required_history_columns - set(
        history_df.columns
    )

    if missing:

        add_issue(
            "ERROR",
            "historial",
            (
                "Faltan columnas obligatorias: "
                + ", ".join(sorted(missing))
            ),
            file=HISTORY_FILE.name,
        )

    else:

        history_df["participant_id"] = (
            history_df["participant_id"]
            .map(normalize_upper)
        )

        history_df["session_id"] = (
            history_df["session_id"]
            .map(normalize_upper)
        )

        history_df["task_type"] = (
            history_df["task_type"]
            .map(normalize_lower)
        )

        history_df["condition"] = (
            history_df["condition"]
            .map(normalize_lower)
        )

        for _, row in history_df.iterrows():

            participant_id = row["participant_id"]
            session_id = row["session_id"]
            task_type = row["task_type"]
            condition = row["condition"]

            key_tuple = (
                participant_id,
                session_id,
                task_type,
            )

            key_text = make_key(
                participant_id,
                session_id,
                task_type,
            )

            history_keys.add(key_tuple)
            history_conditions[key_tuple] = condition

            # Participante no registrado
            if (
                registered_participants
                and participant_id
                not in registered_participants
            ):
                add_issue(
                    "ERROR"
                    if condition == "pilot"
                    else "WARN",
                    "historial",
                    (
                        "La sesión pertenece a un "
                        "participante no registrado."
                    ),
                    key=key_text,
                    file=HISTORY_FILE.name,
                )

            # ID de sesión
            if not SESSION_PATTERN.match(
                session_id
            ):
                add_issue(
                    "ERROR",
                    "historial",
                    "Formato de session_id inválido.",
                    key=key_text,
                    file=HISTORY_FILE.name,
                )

            # Tarea
            if task_type not in VALID_TASKS:

                add_issue(
                    "ERROR",
                    "historial",
                    f"Tarea desconocida: {task_type}",
                    key=key_text,
                    file=HISTORY_FILE.name,
                )

            else:

                expected_difficulty = VALID_TASKS[
                    task_type
                ]

                actual_difficulty = normalize_lower(
                    row.get(
                        "task_difficulty",
                        "",
                    )
                )

                if (
                    actual_difficulty
                    and actual_difficulty
                    != expected_difficulty
                ):
                    add_issue(
                        "ERROR"
                        if condition == "pilot"
                        else "WARN",
                        "historial",
                        (
                            "Dificultad inconsistente. "
                            f"Esperada={expected_difficulty}, "
                            f"encontrada={actual_difficulty}."
                        ),
                        key=key_text,
                        file=HISTORY_FILE.name,
                    )

        # Duplicados exactos
        duplicated_history = history_df[
            history_df.duplicated(
                subset=[
                    "participant_id",
                    "session_id",
                    "task_type",
                ],
                keep=False,
            )
        ]

        for _, row in (
            duplicated_history[
                [
                    "participant_id",
                    "session_id",
                    "task_type",
                    "condition",
                ]
            ]
            .drop_duplicates()
            .iterrows()
        ):

            key_text = make_key(
                row["participant_id"],
                row["session_id"],
                row["task_type"],
            )

            add_issue(
                "ERROR"
                if row["condition"] == "pilot"
                else "WARN",
                "historial",
                "Sesión/tarea duplicada en participant_history.csv.",
                key=key_text,
                file=HISTORY_FILE.name,
            )


# ============================================================
# 3. CONSENTIMIENTO
# ============================================================

print("=== CONSENTIMIENTO ===")

valid_consents: set[str] = set()

if consent_df.empty:

    add_issue(
        "ERROR",
        "consentimiento",
        "No existen registros de consentimiento.",
        file=CONSENT_FILE.name,
    )

else:

    required_consent_columns = {
        "participant_id",
        "notice_version",
        "accepted",
    }

    missing = required_consent_columns - set(
        consent_df.columns
    )

    if missing:

        add_issue(
            "ERROR",
            "consentimiento",
            (
                "Faltan columnas obligatorias: "
                + ", ".join(sorted(missing))
            ),
            file=CONSENT_FILE.name,
        )

    else:

        consent_df["participant_id"] = (
            consent_df["participant_id"]
            .map(normalize_upper)
        )

        consent_df["_notice_version"] = (
            consent_df["notice_version"]
            .map(normalize_version)
        )

        consent_df["_accepted"] = (
            consent_df["accepted"]
            .map(normalize_bool)
        )

        current_notice = normalize_version(
            CURRENT_NOTICE_VERSION
        )

        accepted_current = consent_df[
            (consent_df["_accepted"])
            & (
                consent_df["_notice_version"]
                == current_notice
            )
        ]

        valid_consents = set(
            accepted_current["participant_id"]
            .dropna()
            .tolist()
        )

        # Consentimientos repetidos
        duplicate_consents = (
            accepted_current
            .groupby(
                [
                    "participant_id",
                    "_notice_version",
                ]
            )
            .size()
        )

        duplicate_consents = duplicate_consents[
            duplicate_consents > 1
        ]

        for (
            participant_id,
            version
        ), count in duplicate_consents.items():

            add_issue(
                "LEGACY",
                "consentimiento",
                (
                    f"Existen {count} aceptaciones "
                    f"registradas para la misma versión "
                    f"del aviso ({version})."
                ),
                key=participant_id,
                file=CONSENT_FILE.name,
            )


# ============================================================
# 4. RESULTADOS DE TAREAS
# ============================================================

print("=== RESULTADOS DE TAREAS ===")

task_results: dict[
    tuple[str, str, str],
    list[Path]
] = {}

if TASKS_DIR.exists():

    for task_file in TASKS_DIR.glob("*.csv"):

        # Los trials N-Back no son el resumen
        if task_file.name.endswith(
            "_trials.csv"
        ):
            continue

        task_df = safe_read_csv(task_file)

        if task_df.empty:
            continue

        participant_id = ""

        if "participant_id" in task_df.columns:
            participant_id = normalize_upper(
                task_df["participant_id"].iloc[0]
            )

        session_id = ""

        if "session_id" in task_df.columns:
            session_id = normalize_upper(
                task_df["session_id"].iloc[0]
            )

        task_type = ""

        if "task_type" in task_df.columns:
            task_type = normalize_lower(
                task_df["task_type"].iloc[0]
            )

        # Fallback SOLO para reconocer legacy
        if not task_type:

            filename_lower = (
                task_file.name.lower()
            )

            for known_task in VALID_TASKS:
                if filename_lower.startswith(
                    known_task + "_"
                ):
                    task_type = known_task
                    break

        if not participant_id:

            add_issue(
                "LEGACY",
                "resultado_tarea",
                (
                    "Resultado sin participant_id; "
                    "no puede asociarse de forma segura "
                    "entre varios participantes."
                ),
                key=(
                    f"{session_id}/{task_type}"
                ),
                file=task_file.name,
            )

            continue

        if (
            not session_id
            or not task_type
        ):

            add_issue(
                "WARN",
                "resultado_tarea",
                (
                    "No fue posible identificar "
                    "completamente el resultado."
                ),
                file=task_file.name,
            )

            continue

        key_tuple = (
            participant_id,
            session_id,
            task_type,
        )

        task_results.setdefault(
            key_tuple,
            []
        ).append(task_file)

        # Métricas mínimas por tarea
        expected_metric = {
            "nback": "accuracy",
            "reading": "accuracy",
            "transcription": "completion_ratio",
        }.get(task_type)

        if (
            expected_metric
            and expected_metric
            not in task_df.columns
        ):

            add_issue(
                "WARN",
                "resultado_tarea",
                (
                    f"No contiene la métrica esperada "
                    f"'{expected_metric}'."
                ),
                key=make_key(
                    participant_id,
                    session_id,
                    task_type,
                ),
                file=task_file.name,
            )


# ============================================================
# 5. SUMMARIES
# ============================================================

print("=== RESÚMENES DE SESIÓN ===")

summary_keys: set[
    tuple[str, str, str]
] = set()

current_summary_count = 0
legacy_summary_count = 0

if not SUMMARY_DIR.exists():

    add_issue(
        "ERROR",
        "summary",
        "No existe el directorio de summaries.",
    )

else:

    for summary_file in SUMMARY_DIR.glob(
        "summary_*.csv"
    ):

        summary_df = safe_read_csv(
            summary_file
        )

        if summary_df.empty:
            continue

        row = summary_df.iloc[0]

        participant_id = normalize_upper(
            row.get(
                "participant_id",
                "",
            )
        )

        session_id = normalize_upper(
            row.get(
                "session_id",
                "",
            )
        )

        task_type = normalize_lower(
            row.get(
                "task_type",
                "",
            )
        )

        condition = normalize_lower(
            row.get(
                "condition",
                "",
            )
        )

        study_phase = normalize_lower(
            row.get(
                "study_phase",
                "",
            )
        )

        key_tuple = (
            participant_id,
            session_id,
            task_type,
        )

        key_text = make_key(
            participant_id,
            session_id,
            task_type,
        )

        summary_keys.add(key_tuple)

        summary_version = normalize_version(
            row.get(
                "summary_version",
                "",
            )
        )

        pipeline_version = normalize_version(
            row.get(
                "pipeline_version",
                "",
            )
        )

        feature_version = normalize_version(
            row.get(
                "feature_version",
                "",
            )
        )

        iad_version = normalize_version(
            row.get(
                "iad_version",
                "",
            )
        )

        is_current = (
            summary_version
            == normalize_version(
                CURRENT_SUMMARY_VERSION
            )
        )

        is_official_pilot =(
            study_phase == "pilot"
        )

        is_prepilot = (
            study_phase == "prepilot"
        )

        is_legacy = (
            study_phase == ""
        )

        if is_current:
            current_summary_count += 1
        else:
            legacy_summary_count += 1

        # ----------------------------------------------------
        # Legacy
        # ----------------------------------------------------

        if not summary_version:

            add_issue(
                "LEGACY",
                "summary",
                (
                    "Summary generado antes del "
                    "versionado metodológico."
                ),
                key=key_text,
                file=summary_file.name,
            )

        # ----------------------------------------------------
        # Reglas estrictas para condition=pilot
        # ----------------------------------------------------

        if (
            (is_official_pilot or is_prepilot)
            and participant_id not in valid_consents
        ):

            expected_versions = {
                "pipeline_version":
                    CURRENT_PIPELINE_VERSION,
                "feature_version":
                    CURRENT_FEATURE_VERSION,
                "summary_version":
                    CURRENT_SUMMARY_VERSION,
                "iad_version":
                    CURRENT_IAD_VERSION,
            }

            actual_versions = {
                "pipeline_version":
                    pipeline_version,
                "feature_version":
                    feature_version,
                "summary_version":
                    summary_version,
                "iad_version":
                    iad_version,
            }

            for (
                version_name,
                expected
            ) in expected_versions.items():

                expected_normalized = (
                    normalize_version(
                        expected
                    )
                )

                actual = actual_versions[
                    version_name
                ]

                if actual != expected_normalized:

                    add_issue(
                        "ERROR",
                        "versionado",
                        (
                            f"{version_name} inválida. "
                            f"Esperada={expected_normalized}, "
                            f"encontrada={actual or 'vacía'}."
                        ),
                        key=key_text,
                        file=summary_file.name,
                    )

            # Nombre actual del summary
            expected_prefix = (
                f"summary_{participant_id}_"
                f"{session_id}_{task_type}"
            )

            if not summary_file.stem.startswith(
                expected_prefix
            ):

                add_issue(
                    "ERROR",
                    "summary",
                    (
                        "El nombre del summary no incluye "
                        "correctamente participante, sesión "
                        "y tarea."
                    ),
                    key=key_text,
                    file=summary_file.name,
                )

        # ----------------------------------------------------
        # Participante registrado
        # ----------------------------------------------------

        if (
            registered_participants
            and participant_id
            not in registered_participants
        ):

            add_issue(
                "ERROR"
                if (is_official_pilot or is_prepilot)
                else "WARN",
                "summary",
                "Participante no encontrado en el registro.",
                key=key_text,
                file=summary_file.name,
            )

        # ----------------------------------------------------
        # Historial correspondiente
        # ----------------------------------------------------

        if (
            history_keys
            and key_tuple
            not in history_keys
        ):

            add_issue(
                "ERROR"
                if (is_official_pilot or is_prepilot)
                else "WARN",
                "summary",
                (
                    "No existe una entrada correspondiente "
                    "en participant_history.csv."
                ),
                key=key_text,
                file=summary_file.name,
            )

        # ----------------------------------------------------
        # Condición consistente
        # ----------------------------------------------------

        if key_tuple in history_conditions:

            history_condition = (
                history_conditions[
                    key_tuple
                ]
            )

            if (
                condition
                and history_condition
                and condition
                != history_condition
            ):

                add_issue(
                    "ERROR"
                    if (is_official_pilot or is_prepilot)
                    else "WARN",
                    "summary",
                    (
                        "La condición no coincide con "
                        "participant_history.csv."
                    ),
                    key=key_text,
                    file=summary_file.name,
                )

        # ----------------------------------------------------
        # Dificultad experimental
        # ----------------------------------------------------

        if task_type in VALID_TASKS:

            expected_difficulty = (
                VALID_TASKS[task_type]
            )

            task_difficulty = normalize_lower(
                row.get(
                    "task_difficulty",
                    "",
                )
            )

            experimental_load = (
                normalize_lower(
                    row.get(
                        "experimental_load_level",
                        "",
                    )
                )
            )

            if (
                condition == "pilot"
                and task_difficulty
                != expected_difficulty
            ):

                add_issue(
                    "ERROR",
                    "summary",
                    (
                        "task_difficulty no coincide con "
                        "la tarea."
                    ),
                    key=key_text,
                    file=summary_file.name,
                )

            if (
                condition == "pilot"
                and experimental_load
                != expected_difficulty
            ):

                add_issue(
                    "ERROR",
                    "summary",
                    (
                        "experimental_load_level no coincide "
                        "con la condición esperada de la tarea."
                    ),
                    key=key_text,
                    file=summary_file.name,
                )

        # ----------------------------------------------------
        # Consentimiento
        # ----------------------------------------------------

        if (
            condition == "pilot"
            and participant_id
            not in valid_consents
        ):

            add_issue(
                "ERROR",
                "consentimiento",
                (
                    "Participante con datos pilot sin "
                    "consentimiento válido para la versión "
                    f"{CURRENT_NOTICE_VERSION}."
                ),
                key=participant_id,
                file=summary_file.name,
            )

        # ----------------------------------------------------
        # Resultado de tarea correspondiente
        # ----------------------------------------------------

        matching_task_files = (
            task_results.get(
                key_tuple,
                []
            )
        )

        if not matching_task_files:

            if is_official_pilot or is_prepilot:
                status = "ERROR"
            else:
                status = "LEGACY"

            add_issue(
                status,
                "resultado_tarea",
                (
                    "No se encontró un resultado de tarea "
                    "identificado con el mismo participante, "
                    "sesión y tarea."
                ),
                key=key_text,
                file=summary_file.name,
            )

        elif len(matching_task_files) > 1:

            status = (
                "ERROR"
                if (is_official_pilot or is_prepilot)
                else "WARN"
            )

            add_issue(
                status,
                "resultado_tarea",
                (
                    f"Existen {len(matching_task_files)} "
                    "resultados para la misma clave."
                ),
                key=key_text,
            )

        # ----------------------------------------------------
        # Métricas actuales
        # ----------------------------------------------------

        if is_current:

            required_current_fields = [
                "interaction_continuity_score",
                "behavioral_load_score",
                "activity_score",
                "interaction_density_mean",
                "low_interaction_ratio",
                "mouse_idle_ratio_mean",
            ]

            for field in required_current_fields:

                if (
                    field not in summary_df.columns
                    or pd.isna(
                        row.get(
                            field,
                            None,
                        )
                    )
                ):

                    add_issue(
                        "ERROR"
                        if (is_official_pilot or is_prepilot)
                        else "WARN",
                        "summary",
                        (
                            f"Falta el indicador actual "
                            f"'{field}'."
                        ),
                        key=key_text,
                        file=summary_file.name,
                    )

            # Rangos 0-100
            for field in [
                "interaction_continuity_score",
                "behavioral_load_score",
                "activity_score",
            ]:

                if (
                    field in summary_df.columns
                    and not valid_range(
                        row.get(field),
                        0,
                        100,
                    )
                ):

                    add_issue(
                        "ERROR",
                        "rangos",
                        (
                            f"{field} está fuera del "
                            "rango 0-100 o no es válido."
                        ),
                        key=key_text,
                        file=summary_file.name,
                    )

            # Ratios 0-1
            for field in [
                "low_interaction_ratio",
                "mouse_idle_ratio_mean",
            ]:

                if (
                    field in summary_df.columns
                    and not valid_range(
                        row.get(field),
                        0,
                        1,
                    )
                ):

                    add_issue(
                        "ERROR",
                        "rangos",
                        (
                            f"{field} está fuera del "
                            "rango 0-1 o no es válido."
                        ),
                        key=key_text,
                        file=summary_file.name,
                    )


# ============================================================
# 6. DUPLICADOS DE SUMMARY
# ============================================================

summary_key_counts = {}

for summary_file in SUMMARY_DIR.glob(
    "summary_*.csv"
):

    summary_df = safe_read_csv(
        summary_file
    )

    if summary_df.empty:
        continue

    row = summary_df.iloc[0]

    key_tuple = (
        normalize_upper(
            row.get(
                "participant_id",
                "",
            )
        ),
        normalize_upper(
            row.get(
                "session_id",
                "",
            )
        ),
        normalize_lower(
            row.get(
                "task_type",
                "",
            )
        ),
    )

    summary_key_counts.setdefault(
        key_tuple,
        [],
    ).append(summary_file.name)


for key_tuple, files in (
    summary_key_counts.items()
):

    if len(files) <= 1:
        continue

    participant_id, session_id, task_type = (
        key_tuple
    )

    condition = history_conditions.get(
        key_tuple,
        "",
    )

    add_issue(
        "ERROR"
        if (is_official_pilot or is_prepilot)
        else "WARN",
        "summary",
        (
            f"Existen {len(files)} summaries "
            "para la misma clave experimental."
        ),
        key=make_key(
            participant_id,
            session_id,
            task_type,
        ),
        file=" | ".join(files),
    )


# ============================================================
# 7. HISTORIAL PILOT SIN SUMMARY
# ============================================================

for _, row in history_df.iterrows():

    participant_id = normalize_upper(
        row.get(
            "participant_id",
            "",
        )
    )

    session_id = normalize_upper(
        row.get(
            "session_id",
            "",
        )
    )

    task_type = normalize_lower(
        row.get(
            "task_type",
            "",
        )
    )

    condition = normalize_lower(
        row.get(
            "condition",
            "",
        )
    )

    key_tuple = (
        participant_id,
        session_id,
        task_type,
    )

    if (
        condition == "pilot"
        and key_tuple not in summary_keys
    ):

        add_issue(
            "ERROR",
            "historial",
            (
                "La sesión está registrada como pilot "
                "pero no tiene summary."
            ),
            key=make_key(
                participant_id,
                session_id,
                task_type,
            ),
            file=HISTORY_FILE.name,
        )


# ============================================================
# 8. REPORTE FINAL
# ============================================================

report_df = pd.DataFrame(
    issues,
    columns=[
        "status",
        "area",
        "key",
        "message",
        "file",
    ]
)

timestamp = datetime.now().strftime(
    "%Y%m%d_%H%M%S"
)

report_path = (
    REPORTS_DIR
    / f"integrity_report_{timestamp}.csv"
)

report_df.to_csv(
    report_path,
    index=False,
    encoding="utf-8-sig",
)


# ============================================================
# RESUMEN EN CONSOLA
# ============================================================

error_count = (
    int(
        (report_df["status"] == "ERROR").sum()
    )
    if not report_df.empty
    else 0
)

warning_count = (
    int(
        (report_df["status"] == "WARN").sum()
    )
    if not report_df.empty
    else 0
)

legacy_count = (
    int(
        (report_df["status"] == "LEGACY").sum()
    )
    if not report_df.empty
    else 0
)


print()
print("=" * 62)
print("AUDITORIA DE INTEGRIDAD - FENOTIPADO DIGITAL")
print("=" * 62)

print(
    f"Participantes registrados : "
    f"{len(registered_participants)}"
)

print(
    f"Sesiones en historial     : "
    f"{len(history_df)}"
)

print(
    f"Summaries actuales        : "
    f"{current_summary_count}"
)

print(
    f"Summaries legacy          : "
    f"{legacy_summary_count}"
)

print("-" * 62)

print(
    f"[ERROR]  {error_count}"
)

print(
    f"[WARN]   {warning_count}"
)

print(
    f"[LEGACY] {legacy_count}"
)

print("-" * 62)

if error_count == 0:

    print(
        "ESTADO: SIN ERRORES CRITICOS DETECTADOS"
    )

else:

    print(
        "ESTADO: REQUIERE REVISION ANTES DEL PILOTO"
    )

print()
print(
    f"Reporte guardado en:\n{report_path}"
)
print("=" * 62)


# Mostrar problemas importantes en consola
if not report_df.empty:

    important = report_df[
        report_df["status"].isin(
            [
                "ERROR",
                "WARN",
            ]
        )
    ]

    if not important.empty:

        print()
        print(
            "PROBLEMAS QUE REQUIEREN REVISION:"
        )

        for _, issue in important.iterrows():

            print(
                f"[{issue['status']}] "
                f"{issue['area']} | "
                f"{issue['key']} | "
                f"{issue['message']}"
            )


sys.exit(
    1 if error_count > 0 else 0
)