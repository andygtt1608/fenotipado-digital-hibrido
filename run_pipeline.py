import subprocess
import sys
from pathlib import Path

from processing.runtime import python_command, subprocess_flags


BASE_DIR = Path(__file__).resolve().parent

RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"

FEATURE_EXTRACTOR = BASE_DIR / "processing" / "feature_extractor_10s_v2.py"
WINDOW_EXTRACTOR = BASE_DIR / "processing" / "window_feature_extractor.py"
SESSION_SUMMARY = BASE_DIR / "processing" / "session_summary.py"


def get_latest_file(pattern: str):
    files = [
        f for f in RAW_DIR.glob(pattern)
        if "_features" not in f.name
        and "_window_features" not in f.name
    ]

    if not files:
        return None

    return max(files, key=lambda f: f.stat().st_mtime)


def run_script(script_path: Path, input_file: Path):
    subprocess.run(
        python_command(script_path, str(input_file)),
        cwd=BASE_DIR,
        check=True,
        **subprocess_flags()
    )


def main():
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    latest_session = get_latest_file("session_*.csv")
    latest_window = get_latest_file("window_session_*.csv")

    print("=== Pipeline de Fenotipado Digital ===")

    if latest_session:
        print("\nProcesando interacción:")
        print(f"  {latest_session}")
        run_script(FEATURE_EXTRACTOR, latest_session)

        processed_features = (
            PROCESSED_DIR / f"{latest_session.stem}_features_10s_v2.csv"
        )

        if processed_features.exists():
            print("\nGenerando resumen de sesión:")
            print(f"  {processed_features}")
            run_script(SESSION_SUMMARY, processed_features)
        else:
            print("\nNo se encontró el archivo features procesado para generar resumen.")
    else:
        print("\nNo se encontró archivo session_*.csv en data/raw")

    if latest_window:
        print("\nProcesando ventanas:")
        print(f"  {latest_window}")
        run_script(WINDOW_EXTRACTOR, latest_window)
    else:
        print("\nNo se encontró archivo window_session_*.csv en data/raw")

    print("\nPipeline terminado.")


if __name__ == "__main__":
    main()