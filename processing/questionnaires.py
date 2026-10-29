"""
Respuestas de los cuestionarios externos (Google Forms) para el panel
del investigador.

Fuentes (se combinan; si un participante aparece en ambas, se usa la
respuesta más reciente):
  A. Automática: el Apps Script del estudio envía cada respuesta al
     servidor al momento de enviarse (tabla form_responses).
  B. Manual: CSV descargados de Google Forms, como se describe abajo.

Uso manual:
  1. En cada formulario: Respuestas -> Vincular con Hojas de cálculo.
  2. En la hoja: Archivo -> Descargar -> Valores separados por comas (.csv).
  3. Guarda los archivos en data/questionnaires/ con un nombre que empiece por:
       inicial...  (cuestionario inicial: sociodemográfico + ASRS)
       final...    (cuestionario final: UEQ-S)
     Si hay varios archivos de un mismo tipo, se usa el más reciente.

Puntuaciones (una fila por participante):

ASRS v1.1 (Nunca=0, Raramente=1, Algunas veces=2, A menudo=3, Muy a menudo=4)
  asrs_total            suma de los 18 reactivos (0-72): severidad continua
  asrs_parte_a          suma de los reactivos 1-6 (0-24)
  asrs_inatencion       reactivos 1-4 y 7-11 (0-36)
  asrs_hiperactividad   reactivos 5-6 y 12-18 (0-36)
  asrs_parte_a_cribado  reactivos de la Parte A en la zona sombreada:
                        1-3 desde "Algunas veces", 4-6 desde "A menudo" (0-6)
  asrs_cribado_positivo 4 o más en la zona sombreada (cribado, NO diagnóstico)
  Solo se calculan si los 18 reactivos tienen respuesta.

UEQ-S (respuesta 1-7 -> -3..+3)
  ueq_pragmatica  promedio de los pares 1-4
  ueq_hedonica    promedio de los pares 5-8
  ueq_global      promedio de los 8
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent
QUESTIONNAIRES_DIR = BASE_DIR / "data" / "questionnaires"

ASRS_SCALE = {
    "nunca": 0,
    "raramente": 1,
    "rara vez": 1,
    "algunas veces": 2,
    "a menudo": 3,
    "con frecuencia": 3,
    "muy a menudo": 4,
    "muy frecuentemente": 4,
}

ASRS_INATTENTION = [1, 2, 3, 4, 7, 8, 9, 10, 11]
ASRS_HYPERACTIVITY = [5, 6, 12, 13, 14, 15, 16, 17, 18]
# Umbral de la zona sombreada en la Parte A
ASRS_PART_A_THRESHOLD = {1: 2, 2: 2, 3: 2, 4: 3, 5: 3, 6: 3}

_PID_RE = re.compile(r"^P\d{3,6}$")
_ASRS_COL_RE = re.compile(r"\[\s*(\d{1,2})\s*\.")
_UEQ_COL_RE = re.compile(r"^\s*Par\s+(\d)\s*$", re.IGNORECASE)

# Columnas del cuestionario inicial: fragmento del título -> nombre corto
INITIAL_COLUMNS = [
    ("edad", "edad"),
    ("género", "genero"),
    ("programa o carrera", "carrera"),
    ("semestre", "semestre"),
    ("modalidad en la que estudias", "modalidad_estudio"),
    ("horas usas la computadora", "horas_computadora"),
    ("mano usas el mouse", "mano_mouse"),
    ("cómo escribes en el teclado", "forma_teclear"),
    ("harás las tareas", "dispositivo"),
    ("consentimiento expreso", "consentimiento_salud"),
    ("diagnosticado tdah", "tdah_diagnostico"),
    ("medicamento para la atención", "medicacion"),
    ("lo tomaste hoy", "medicacion_hoy"),
]


# ============================================================
# Lectura
# ============================================================

def _latest(prefix: str, folder: Path) -> Path | None:
    if not folder.exists():
        return None

    files = [
        path for path in folder.glob("*.csv")
        if path.name.lower().startswith(prefix)
    ]

    return max(files, key=lambda p: p.stat().st_mtime) if files else None


def _participant_column(df: pd.DataFrame) -> str | None:
    for column in df.columns:
        if "participante" in column.lower():
            return column
    return None


def _timestamp_column(df: pd.DataFrame) -> str | None:
    for column in df.columns:
        if column.strip().lower() in {"marca temporal", "timestamp"}:
            return column
    return None


def _one_row_per_participant(df: pd.DataFrame) -> pd.DataFrame:
    """
    Normaliza el número de participante, descarta filas sin un número
    válido y, si alguien respondió más de una vez, conserva la última
    respuesta (y cuenta cuántas hubo).
    """

    pid_col = _participant_column(df)

    if pid_col is None:
        return pd.DataFrame()

    df = df.copy()
    df["participant_id"] = df[pid_col].astype(str).str.strip().str.upper()
    df = df[df["participant_id"].str.match(_PID_RE)]

    ts_col = _timestamp_column(df)
    if ts_col:
        df["_order"] = pd.to_datetime(
            df[ts_col], errors="coerce", dayfirst=True, format="mixed", utc=True
        )
        df = df.sort_values("_order", kind="stable")

    counts = df.groupby("participant_id").size().rename("respuestas")
    df = df.drop_duplicates("participant_id", keep="last").set_index("participant_id")
    df["respuestas"] = counts

    return df


def _read_csv(path: Path) -> pd.DataFrame:
    # utf-8-sig quita el BOM que a veces agrega la descarga
    return pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")


# ============================================================
# Puntuación
# ============================================================

def score_asrs(df: pd.DataFrame) -> pd.DataFrame:
    """Recibe las columnas de la cuadrícula ASRS y devuelve las puntuaciones."""

    items: dict[int, pd.Series] = {}

    for column in df.columns:
        match = _ASRS_COL_RE.search(column)
        if match and "asrs" in column.lower():
            number = int(match.group(1))
            values = df[column].astype(str).str.strip().str.lower().map(ASRS_SCALE)
            items[number] = values

    scores = pd.DataFrame(index=df.index)

    if sorted(items) != list(range(1, 19)):
        return scores

    item_df = pd.DataFrame({f"asrs_{n:02d}": items[n] for n in range(1, 19)})
    complete = item_df.notna().all(axis=1)

    def subtotal(numbers):
        return item_df[[f"asrs_{n:02d}" for n in numbers]].sum(axis=1).where(complete)

    scores = item_df.copy()
    scores["asrs_completo"] = complete
    scores["asrs_total"] = subtotal(range(1, 19))
    scores["asrs_parte_a"] = subtotal(range(1, 7))
    scores["asrs_inatencion"] = subtotal(ASRS_INATTENTION)
    scores["asrs_hiperactividad"] = subtotal(ASRS_HYPERACTIVITY)

    shaded = sum(
        (item_df[f"asrs_{n:02d}"] >= threshold).astype(int)
        for n, threshold in ASRS_PART_A_THRESHOLD.items()
    )
    scores["asrs_parte_a_cribado"] = shaded.where(complete)
    scores["asrs_cribado_positivo"] = (shaded >= 4).where(complete)

    return scores


def score_ueq_s(df: pd.DataFrame) -> pd.DataFrame:
    items: dict[int, pd.Series] = {}

    for column in df.columns:
        match = _UEQ_COL_RE.match(column)
        if match:
            items[int(match.group(1))] = pd.to_numeric(df[column], errors="coerce") - 4

    scores = pd.DataFrame(index=df.index)

    if sorted(items) != list(range(1, 9)):
        return scores

    item_df = pd.DataFrame({f"ueq_{n}": items[n] for n in range(1, 9)})
    scores = item_df.copy()
    scores["ueq_pragmatica"] = item_df[[f"ueq_{n}" for n in range(1, 5)]].mean(axis=1)
    scores["ueq_hedonica"] = item_df[[f"ueq_{n}" for n in range(5, 9)]].mean(axis=1)
    scores["ueq_global"] = item_df.mean(axis=1)

    return scores.round(3)


# ============================================================
# API para el panel
# ============================================================

def _raw_responses(kind: str, folder: Path, include_server: bool) -> pd.DataFrame:
    frames = []

    if include_server:
        try:
            from processing.server_data import server_form_responses

            server_df = server_form_responses(kind)
            if not server_df.empty:
                frames.append(server_df)
        except Exception:
            pass

    path = _latest(kind, folder)
    if path is not None:
        frames.append(_read_csv(path))

    if not frames:
        return pd.DataFrame()

    return pd.concat(frames, ignore_index=True, sort=False).fillna("")


def load_initial(folder: Path = QUESTIONNAIRES_DIR, include_server: bool = True) -> pd.DataFrame:
    raw = _raw_responses("inicial", folder, include_server)
    if raw.empty:
        return pd.DataFrame()

    df = _one_row_per_participant(raw)
    if df.empty:
        return df

    out = pd.DataFrame(index=df.index)
    out["cuestionario_inicial"] = True
    out["respuestas_inicial"] = df["respuestas"]

    for fragment, name in INITIAL_COLUMNS:
        column = next((c for c in df.columns if fragment in c.lower()), None)
        if column is not None:
            out[name] = df[column].replace("", pd.NA)

    if "edad" in out.columns:
        out["edad"] = pd.to_numeric(out["edad"], errors="coerce")

    return out.join(score_asrs(df))


def load_final(folder: Path = QUESTIONNAIRES_DIR, include_server: bool = True) -> pd.DataFrame:
    raw = _raw_responses("final", folder, include_server)
    if raw.empty:
        return pd.DataFrame()

    df = _one_row_per_participant(raw)
    if df.empty:
        return df

    out = pd.DataFrame(index=df.index)
    out["cuestionario_final"] = True
    out["respuestas_final"] = df["respuestas"]

    return out.join(score_ueq_s(df))


def load_questionnaires(folder: Path = QUESTIONNAIRES_DIR, include_server: bool = True) -> pd.DataFrame:
    """Una fila por participante con todo lo de ambos cuestionarios."""

    initial = load_initial(folder, include_server)
    final = load_final(folder, include_server)

    if initial.empty and final.empty:
        return pd.DataFrame()

    if initial.empty:
        combined = final
    elif final.empty:
        combined = initial
    else:
        combined = initial.join(final, how="outer")

    combined.index.name = "participant_id"
    return combined.reset_index()


def participation_status(sessions: pd.DataFrame, questionnaires: pd.DataFrame) -> pd.DataFrame:
    """
    Estado por participante: tareas completadas (de 3) y si respondió
    cada cuestionario. Sirve para dar seguimiento a la recolección.
    """

    if sessions.empty or "participant_id" not in sessions.columns:
        tasks = pd.DataFrame(columns=["participant_id", "tareas_completadas"])
    else:
        tasks = (
            sessions.assign(participant_id=sessions["participant_id"].astype(str))
            .groupby("participant_id")["task_type"]
            .nunique()
            .rename("tareas_completadas")
            .reset_index()
        )

    status = tasks

    if not questionnaires.empty:
        keep = [
            c for c in ["participant_id", "cuestionario_inicial", "cuestionario_final",
                        "asrs_completo", "asrs_total"]
            if c in questionnaires.columns
        ]
        status = tasks.merge(questionnaires[keep], on="participant_id", how="outer")

    for column in ["cuestionario_inicial", "cuestionario_final"]:
        if column not in status.columns:
            status[column] = False
        status[column] = status[column].fillna(False).astype(bool)

    status["tareas_completadas"] = status["tareas_completadas"].fillna(0).astype(int)
    status["completo"] = (
        (status["tareas_completadas"] >= 3)
        & status["cuestionario_inicial"]
        & status["cuestionario_final"]
    )

    return status.sort_values("participant_id").reset_index(drop=True)
