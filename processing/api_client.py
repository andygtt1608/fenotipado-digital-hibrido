from __future__ import annotations

import csv
from pathlib import Path

import requests


API_BASE_URL = "http://127.0.0.1:8000"

BASE_DIR = Path(__file__).resolve().parent.parent
SUMMARY_DIR = BASE_DIR / "data" / "processed" / "summaries"

def load_session_summary(
    participant_id: str,
    session_id: str,
    task_type: str,
) -> dict:
    """
    Carga el resumen procesado correspondiente a una sesión concreta.
    """

    summary_path = SUMMARY_DIR / (
        f"summary_{participant_id}_{session_id}_{task_type}.csv"
    )

    if not summary_path.exists():
        raise FileNotFoundError(
            f"No se encontró el resumen de la sesión: {summary_path}"
        )

    with open(summary_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        summary = next(reader, None)

    if summary is None:
        raise ValueError(
            f"El archivo de resumen está vacío: {summary_path}"
        )

    return summary

def send_session_summary(
    participant_id: str,
    session_id: str,
    task_type: str,
) -> dict:
    """
    Carga el resumen procesado de una sesión y lo envía
    al servidor de Fenotipado Digital.
    """

    summary = load_session_summary(
        participant_id=participant_id,
        session_id=session_id,
        task_type=task_type,
    )

    return send_session(
        participant_id=summary["participant_id"],
        session_id=summary["session_id"],
        task_type=summary["task_type"],
        task_difficulty=summary["task_difficulty"],
        condition=summary["condition"],
        study_phase=summary["study_phase"],
        nback_form=summary.get("nback_form", ""),
        task_version=summary.get("task_version", "legacy"),
        pipeline_version=summary.get("pipeline_version", ""),
        feature_version=summary.get("feature_version", ""),
        summary_version=summary.get("summary_version", ""),
        iad_version=summary.get("iad_version", ""),
        window_count=int(summary.get("window_count", 0) or 0),
        observed_duration_sec=float(
            summary.get("observed_duration_sec", 0) or 0
        ),
        observation_quality=summary.get(
            "observation_quality",
            ""
        ),
        observation_quality_reason=summary.get(
            "observation_quality_reason",
            ""
        ),
        iad_score=float(summary.get("iad_score", 0) or 0),
        behavioral_load_score=float(
            summary.get("behavioral_load_score", 0) or 0
        ),
        activity_score=float(
            summary.get("activity_score", 0) or 0
        ),
    )


def send_session(
    participant_id: str,
    session_id: str,
    task_type: str,
    task_difficulty: str,
    condition: str,
    study_phase: str,
    nback_form: str = "",
    task_version: str = "legacy",

    # Trazabilidad metodológica
    pipeline_version: str | None = None,
    feature_version: str | None = None,
    summary_version: str | None = None,
    iad_version: str | None = None,

    # Calidad de observación
    window_count: int | None = None,
    observed_duration_sec: float | None = None,
    observation_quality: str | None = None,
    observation_quality_reason: str | None = None,

    # Indicadores procesados
    iad_score: float | None = None,
    behavioral_load_score: float | None = None,
    activity_score: float | None = None,
) -> dict:
    """
    Envía los metadatos experimentales y los indicadores
    procesados de una sesión a la API de Fenotipado Digital.
    """

    payload = {
        "participant_id": participant_id,
        "session_id": session_id,
        "task_type": task_type,
        "task_difficulty": task_difficulty,
        "condition": condition,
        "study_phase": study_phase,
        "nback_form": nback_form,
        "task_version": task_version,

        "pipeline_version": pipeline_version,
        "feature_version": feature_version,
        "summary_version": summary_version,
        "iad_version": iad_version,

        "window_count": window_count,
        "observed_duration_sec": observed_duration_sec,
        "observation_quality": observation_quality,
        "observation_quality_reason": observation_quality_reason,

        "iad_score": iad_score,
        "behavioral_load_score": behavioral_load_score,
        "activity_score": activity_score,
    }

    response = requests.post(
        f"{API_BASE_URL}/sessions",
        json=payload,
        timeout=10,
    )

    response.raise_for_status()

    return response.json()