from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "session_config.json"
SUMMARY_DIR = BASE_DIR / "data" / "processed" / "summaries"
SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
TASKS_DIR = BASE_DIR / "data" / "processed" / "tasks"

PIPELINE_VERSION = "1.0"
FEATURE_VERSION = "1.0"
SUMMARY_VERSION = "2.1"
IAD_VERSION = "1.0"


def load_config():
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)

    return {
        "participant_id": "P000",
        "session_id": "S000",
        "task_type": "unknown",
        "task_difficulty": "unknown",
        "condition": "demo",
        "study_phase": "development"
    }


def safe_mean(df, col):
    if col in df.columns:
        return float(df[col].mean())
    return 0.0

def clamp_0_100(value: float) -> float:
    return max(0.0, min(100.0, value))

def latest_matching_file(folder: Path, pattern: str):
    files = list(folder.glob(pattern))

    if not files:
        return None

    return max(files, key=lambda f: f.stat().st_mtime)

def safe_first(df, col, default=0.0):
    if df is not None and not df.empty and col in df.columns:
        try:
            return float(df[col].iloc[0])
        except Exception:
            return default
        
    return default

def load_task_result(
        participant_id: str,
        session_id: str,
        task_type: str
    ):
        """
        Busca el resultado de tarea correspondiente al participante
        y sesión actuales.

        No se confía únicamente en session_id porque S001, S002, etc.
        se reutilizan entre participantes.
        """

        if not TASKS_DIR.exists():
            return None

        if task_type == "nback":
            pattern = f"nback_{session_id}_*.csv"

            files = [
                f for f in TASKS_DIR.glob(pattern)
                if "_trials" not in f.name
            ]

        elif task_type == "reading":
            pattern = f"reading_{session_id}_*.csv"
            files = list(TASKS_DIR.glob(pattern))

        elif task_type == "transcription":
            pattern = f"transcription_{session_id}_*.csv"
            files = list(TASKS_DIR.glob(pattern))

        else:
            return None

        if not files:
            return None

        # Más reciente primero
        files = sorted(
            files,
            key=lambda f: f.stat().st_mtime,
            reverse=True
        )

        participant_id = str(participant_id).strip().upper()

        for file in files:

            try:
                task_df = pd.read_csv(file)

                if task_df.empty:
                    continue

                # Verificar participante
                if "participant_id" in task_df.columns:

                    file_participant =(
                        str(task_df["participant_id"].iloc[0])
                        .strip()
                        .upper()
                    )

                    if file_participant != participant_id:
                        continue

                # Verificar sesión
                if "session_id" in task_df.columns:

                    file_session = str(
                        task_df["session_id"].iloc[0]
                    ).strip()

                    if file_session != str(session_id):
                        continue

                # Verificar tarea si la columna existe
                if "task_type" in task_df.columns:

                    file_task = (
                        str(task_df["task_type"].iloc[0])
                        .strip()
                        .lower()
                    )

                    if file_task != str(task_type).lower():
                        continue

                return task_df

            except Exception:
                continue

        return None
    

def calculate_behavioral_load(df, task_type, task_df=None):
    """
    Indicador experimental de demanda/carga conductual.
    No representa una medición clínica directa de carga cognitiva.
    """
    if task_type == "transcription":

        pause_component = min(
            1.0,
            safe_mean(df, "pause_ratio") / 0.20
        )

        correction_component = min(
            1.0,
            safe_mean(df, "backspace_ratio") / 0.15
        )

        flight_component = min(
            1.0,
            safe_mean(df, "flight_mean_ms") / 800
        )

        idle_component = min(
            1.0,
            safe_mean(df, "mouse_idle_ratio")
        )

        score =(
            pause_component * 30
            + correction_component * 30
            + flight_component * 25
            + idle_component * 15
        )

        return clamp_0_100(score)

    elif task_type == "reading":

        idle_component = min(
            1.0,
            safe_mean(df, "mouse_idle_ratio")
        )

        interaction_component = 1 - min(
            1.0,
            safe_mean(df, "interaction_density") / 100
        )

        accuracy = safe_first(
            task_df,
            "accuracy",
            1.0
        )

        error_component = 1 - accuracy

        score = (
            idle_component * 35
            + interaction_component * 25
            + error_component * 40
        )

        return clamp_0_100(score)

    elif task_type == "nback":

        accuracy = safe_first(
            task_df,
            "accuracy",
            1.0
        )

        false_alarm_rate = safe_first(
            task_df,
            "false_alarm_rate",
            0.0
        )

        omissions = safe_first(
            task_df,
            "omissions",
            0.0
        )

        rt_ms = safe_first(
            task_df,
            "reaction_time_mean_ms",
            0.0
        )

        error_component = 1 - accuracy

        false_alarm_component = min(
            1.0,
            false_alarm_rate
        )

        omission_component = min(
            1.0,
            omissions / 5
        )

        rt_component = min(
            1.0,
            rt_ms / 2000
        )

        score = (
            error_component * 40
            + false_alarm_component * 20
            + omission_component * 20
            + rt_component * 20
        )

        return clamp_0_100(score)

    return 0.0

def evaluate_observation_quality(df):
    """
    Evalúa si existe suficiente información temporal para interpretar
    los indicadores de interacción de una sesión.

    Esta evaluación no modifica IAD, carga conductual ni actividad.
    Únicamente añade información sobre la suficiencia de la observación.
    """

    window_count = len(df)

    # Duración observada a partir de las ventanas procesadas
    if (
        not df.empty
        and "win_start_ms" in df.columns
        and "win_end_ms" in df.columns
    ):
        observed_duration_sec = max(
            0.0,
            (
                float(df["win_end_ms"].max())
                - float(df["win_start_ms"].min())
            ) / 1000.0
        )
    else:
        observed_duration_sec = window_count * 10.0

    reasons = []

    # Criterio inicial de calidad para el prepiloto.
    # No altera los indicadores; únicamente señala observaciones breves.
    if observed_duration_sec < 30:
        reasons.append("short_observation")

    if window_count < 3:
        reasons.append("few_windows")

    if reasons:
        quality = "limited"
        reason = ";".join(reasons)
    else:
        quality = "sufficient"
        reason = "none"

    return {
        "observation_quality": quality,
        "observation_quality_reason": reason,
        "observed_duration_sec": round(observed_duration_sec, 3),
    }

def main():
    if len(sys.argv) < 2:
        print("Uso: python processing/session_summary.py data/processed/session_..._features_10s_v2.csv")
        return 2

    features_path = Path(sys.argv[1])

    if not features_path.exists():
        print(f"No existe el archivo: {features_path}")
        return 1

    df = pd.read_csv(features_path)
    config = load_config()
    task_type = config.get("task_type", "unknown")
    session_id = config.get("session_id", "S000")

    participant_id = config.get(
        "participant_id",
        "P000"
    )

    task_df = load_task_result(
        participant_id,
        session_id,
        task_type
    )

    #attention_score = max(
    #    0,
    #    min(
    #        100,
    #        100
    #        - (safe_mean(df, "possible_inattention_flag") * 40)
    #        - (safe_mean(df, "mouse_idle_ratio") * 30)
    #    )
    #)
    
    low_interaction_ratio = safe_mean(
        df,
        "low_interaction_flag"
    )

    mouse_idle_ratio_mean = safe_mean(
        df,
        "mouse_idle_ratio"
    )

    interaction_density_mean = safe_mean(
        df,
        "interaction_density"
    )

    interaction_continuity_score = clamp_0_100(
        100
        - (low_interaction_ratio * 50)
        - (mouse_idle_ratio_mean * 25)
    )

    iad_score = interaction_continuity_score

    behavioral_load_score = calculate_behavioral_load(
        df,
        task_type,
        task_df
    )

    activity_score = max(
        0,
        min(
            100,
            safe_mean(df, "interaction_density")
        )
    )

    observation_quality = evaluate_observation_quality(df)

    summary = {
        "participant_id": config.get("participant_id", "P000"),
        "session_id": config.get("session_id", "S000"),
        "task_type": config.get("task_type", "unknown"),
        "task_difficulty": config.get("task_difficulty", "unknown"),
        "condition": config.get("condition", "demo"),
        "study_phase": config.get(
            "study_phase",
            "development"
        ),
        "task_version": config.get("task_version", "legacy"),
        "pipeline_version": PIPELINE_VERSION,
        "feature_version": FEATURE_VERSION,
        "summary_version": SUMMARY_VERSION,
        "iad_version": IAD_VERSION,
        "experimental_load_level": config.get("task_difficulty","unknown"),
        "behavioral_load_interpretation": (
            "low" if behavioral_load_score < 33.33
            else "moderate" if behavioral_load_score < 66.67
            else "high"
        ),

        "features_file": features_path.name,
        "window_count": len(df),

        "observed_duration_sec": observation_quality[
            "observed_duration_sec"
        ],

        "observation_quality": observation_quality[
            "observation_quality"
        ],

        "observation_quality_reason": observation_quality[
            "observation_quality_reason"
        ],

        #"attention_score": round(attention_score, 3),
        "interaction_continuity_score": round(
            interaction_continuity_score,
            3
        ),
        "iad_score": round(iad_score, 3),
        "low_interaction_ratio": round(low_interaction_ratio, 3),
        "mouse_idle_ratio_mean": round(mouse_idle_ratio_mean, 3),

        "behavioral_load_score": round(behavioral_load_score,3),
        "activity_score": round(activity_score, 3),

        "typing_rate_mean": round(safe_mean(df, "typing_rate_keys_per_min"), 3),
        "pause_ratio_mean": round(safe_mean(df, "pause_ratio"), 3),
        "backspace_ratio_mean": round(safe_mean(df, "backspace_ratio"), 3),
        "mouse_speed_mean": round(safe_mean(df, "mouse_speed_mean_px_s"), 3),
        "mouse_acceleration_mean": round(safe_mean(df, "mouse_acceleration_mean_px_s2"), 3),
        "interaction_density_mean": round(safe_mean(df, "interaction_density"), 3),
        "possible_inattention_total": int(df["possible_inattention_flag"].sum()) if "possible_inattention_flag" in df.columns else 0,
        "low_interaction_total": int(df["low_interaction_flag"].sum()) if "low_interaction_flag" in df.columns else 0,
        "possible_typing_strain_total": int(df["possible_typing_strain_flag"].sum()) if "possible_typing_strain_flag" in df.columns else 0,
    }

    out_file = SUMMARY_DIR / (
        f"summary_{summary['participant_id']}_"
        f"{summary['session_id']}_"
        f"{summary['task_type']}.csv"
    )

    with open(out_file, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary.keys()))
        writer.writeheader()
        writer.writerow(summary)

    print(f"✅ Resumen de sesión guardado en: {out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())