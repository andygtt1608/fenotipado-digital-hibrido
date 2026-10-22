from pathlib import Path
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent

SUMMARY_DIR = (
    BASE_DIR
    / "data"
    / "processed"
    / "summaries"
)


def load_summaries(
    participant_id: str | None = None,
    include_server: bool = True,
):
    """
    Une los resúmenes locales (data/processed/summaries) con las
    sesiones recibidas por el servidor (si la base existe en esta PC).
    Columna 'data_source': 'local' o 'servidor'. Si una sesión está en
    ambos, se conserva la versión local.
    """

    csv_files = list(
        SUMMARY_DIR.glob("summary_*.csv")
    )

    dfs = []

    for file in csv_files:
        try:
            df = pd.read_csv(file)

            if not df.empty:
                df["data_source"] = "local"
                dfs.append(df)

        except Exception:
            pass

    if include_server:
        try:
            from processing.server_data import load_server_summaries

            server_df = load_server_summaries()

            if not server_df.empty:
                server_df["data_source"] = "servidor"
                dfs.append(server_df)

        except Exception:
            pass

    if not dfs:
        return pd.DataFrame()

    result = pd.concat(
        dfs,
        ignore_index=True,
        sort=False
    )

    dedupe_keys = [
        key
        for key in ["participant_id", "session_id", "task_type"]
        if key in result.columns
    ]

    if len(dedupe_keys) == 3:
        for key in dedupe_keys:
            result[key] = result[key].astype(str)

        # Si una sesión existe en local y en el servidor, se combina:
        # prevalece el valor local y las columnas que solo trae el
        # servidor (modalidad, consentimiento...) se conservan.
        result = (
            result
            .groupby(dedupe_keys, sort=False, as_index=False, dropna=False)
            .first()
        )

    # Filtro opcional por participante
    if participant_id is not None:

        participant_id = participant_id.strip().upper()

        if "participant_id" in result.columns:
            result = result[
                result["participant_id"]
                .astype(str)
                .str.upper()
                == participant_id
            ]

    return result.reset_index(drop=True)


if __name__ == "__main__":
    df = load_summaries()
    print(df)