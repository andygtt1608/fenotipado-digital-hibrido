from __future__ import annotations

from pathlib import Path

import pandas as pd

from processing.participant_history import load_history


BASE_DIR = Path(__file__).resolve().parent.parent

RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
SUMMARY_DIR = PROCESSED_DIR / "summaries"
TASKS_DIR = PROCESSED_DIR / "tasks"


def load_task_result_index() -> dict[tuple[str, str, str], list[Path]]:
    """
    Crea un índice de resultados de tareas utilizando:
    participant_id + session_id + task_type.

    Los archivos *_trials.csv de N-Back no se consideran
    resultados principales de tarea.
    """

    index: dict[tuple[str, str, str], list[Path]] = {}

    if not TASKS_DIR.exists():
        return index

    for file in TASKS_DIR.glob("*.csv"):

        if file.name.endswith("_trials.csv"):
            continue

        try:
            df = pd.read_csv(file)
        except Exception:
            continue

        if df.empty:
            continue

        required = {
            "participant_id",
            "session_id",
            "task_type",
        }

        if not required.issubset(df.columns):
            continue

        participant_id = str(
            df.iloc[0]["participant_id"]
        ).strip().upper()

        session_id = str(
            df.iloc[0]["session_id"]
        ).strip().upper()

        task_type = str(
            df.iloc[0]["task_type"]
        ).strip().lower()

        key = (
            participant_id,
            session_id,
            task_type,
        )

        index.setdefault(key, []).append(file)

    return index


def get_summary_file(
    participant_id: str,
    session_id: str,
    task_type: str,
) -> Path:

    return SUMMARY_DIR / (
        f"summary_{participant_id}_{session_id}_{task_type}.csv"
    )


def extract_session_stamp(features_file: str) -> str | None:
    """
    Extrae:
        20260921_163621

    desde:
        session_20260921_163621_features_10s_v2.csv
    """

    name = Path(features_file).name

    prefix = "session_"
    suffix = "_features_10s_v2.csv"

    if not name.startswith(prefix):
        return None

    if not name.endswith(suffix):
        return None

    return name[
        len(prefix):-len(suffix)
    ]


def audit_sessions() -> pd.DataFrame:

    history = load_history()
    task_index = load_task_result_index()

    results = []

    for row in history:

        participant_id = str(
            row.get("participant_id", "")
        ).strip().upper()

        session_id = str(
            row.get("session_id", "")
        ).strip().upper()

        task_type = str(
            row.get("task_type", "")
        ).strip().lower()

        summary_file = get_summary_file(
            participant_id,
            session_id,
            task_type,
        )

        summary_exists = summary_file.exists()

        features_file = None
        session_stamp = None

        features_exists = False
        raw_exists = False
        window_raw_exists = False
        window_features_exists = False

        observation_quality = None

        if summary_exists:

            try:
                summary_df = pd.read_csv(summary_file)

                if not summary_df.empty:

                    if "features_file" in summary_df.columns:
                        features_file = str(
                            summary_df.iloc[0]["features_file"]
                        )

                        features_path = (
                            PROCESSED_DIR / features_file
                        )

                        features_exists = features_path.exists()

                        session_stamp = extract_session_stamp(
                            features_file
                        )

                    if "observation_quality" in summary_df.columns:
                        observation_quality = str(
                            summary_df.iloc[0]["observation_quality"]
                        )

            except Exception:
                pass

        if session_stamp:

            raw_exists = (
                RAW_DIR
                / f"session_{session_stamp}.csv"
            ).exists()

            window_raw_exists = (
                RAW_DIR
                / f"window_session_{session_stamp}.csv"
            ).exists()

            window_features_exists = (
                PROCESSED_DIR
                / (
                    f"window_session_{session_stamp}"
                    "_window_features.csv"
                )
            ).exists()

        task_key = (
            participant_id,
            session_id,
            task_type,
        )

        task_matches = task_index.get(
            task_key,
            [],
        )

        task_result_count = len(task_matches)

        task_result_exists = (
            task_result_count == 1
        )

        task_result_duplicate = (
            task_result_count > 1
        )

        complete = all(
            [
                summary_exists,
                features_exists,
                raw_exists,
                window_raw_exists,
                window_features_exists,
                task_result_exists,
            ]
        )

        missing = []

        if not summary_exists:
            missing.append("summary")

        if not features_exists:
            missing.append("features")

        if not raw_exists:
            missing.append("raw")

        if not window_raw_exists:
            missing.append("window_raw")

        if not window_features_exists:
            missing.append("window_features")

        if task_result_count == 0:
            missing.append("task_result")

        if task_result_duplicate:
            missing.append("duplicate_task_result")

        results.append(
            {
                "participant_id": participant_id,
                "session_id": session_id,
                "task_type": task_type,
                "summary": summary_exists,
                "features": features_exists,
                "raw": raw_exists,
                "window_raw": window_raw_exists,
                "window_features": window_features_exists,
                "task_result": task_result_exists,
                "task_result_count": task_result_count,
                "observation_quality": observation_quality,
                "integrity_status": (
                    "complete"
                    if complete
                    else "incomplete"
                ),
                "integrity_issues": (
                    ";".join(missing)
                    if missing
                    else ""
                ),
            }
        )

    return pd.DataFrame(results)


if __name__ == "__main__":

    audit_df = audit_sessions()

    if audit_df.empty:
        print("No hay sesiones registradas.")
    else:
        print(
            audit_df.to_string(
                index=False
            )
        )