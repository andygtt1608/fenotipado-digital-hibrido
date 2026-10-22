from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent

TASKS_DIR = (
    BASE_DIR
    / "data"
    / "processed"
    / "tasks"
)


def load_task_results(include_server: bool = True):

    files = (
        list(TASKS_DIR.glob("*.csv"))
        if TASKS_DIR.exists()
        else []
    )

    # Resultados de tarea subidos al servidor por otros equipos.
    if include_server:
        try:
            from processing.server_data import server_task_files

            files.extend(server_task_files())

        except Exception:
            pass

    if not files:
        return pd.DataFrame()

    dfs = []

    for file in files:

        # Los trials del N-Back contienen cada estímulo individual.
        # Para el análisis agregado queremos solo el resumen.
        if file.name.endswith("_trials.csv"):
            continue

        try:

            task_df = pd.read_csv(file)

            if task_df.empty:
                continue

            task_df["task_result_file"] = file.name

            task_df["task_result_mtime"] = file.stat().st_mtime

            dfs.append(task_df)

        except Exception:
            continue

    if not dfs:
        return pd.DataFrame()

    result = pd.concat(
        dfs,
        ignore_index=True,
        sort=False
    )

    result = result.sort_values(
        "task_result_mtime"
    ).reset_index(drop=True)

    return result


if __name__ == "__main__":

    df = load_task_results()

    print(df)