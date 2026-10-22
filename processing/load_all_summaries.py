from pathlib import Path
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent

SUMMARY_DIR = (
    BASE_DIR
    / "data"
    / "processed"
    / "summaries"
)


def load_summaries(participant_id: str | None = None):

    csv_files = list(
        SUMMARY_DIR.glob("summary_*.csv")
    )

    if not csv_files:
        return pd.DataFrame()

    dfs = []

    for file in csv_files:
        try:
            df = pd.read_csv(file)

            if not df.empty:
                dfs.append(df)

        except Exception:
            pass

    if not dfs:
        return pd.DataFrame()

    result = pd.concat(
        dfs,
        ignore_index=True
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