from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent

CONFIG_PATH = BASE_DIR / "config" / "session_config.json"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
SUMMARY_DIR = PROCESSED_DIR / "summaries"
TASKS_DIR = PROCESSED_DIR / "tasks"
REPORTS_DIR = PROCESSED_DIR / "reports"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)


def load_config() -> dict:
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)

    return {
        "participant_id": "P000",
        "session_id": "S000",
        "task_type": "unknown",
        "task_difficulty": "unknown",
        "condition": "demo"
    }


def latest_file(folder: Path, pattern: str):
    files = list(folder.glob(pattern))
    if not files:
        return None
    return max(files, key=lambda f: f.stat().st_mtime)


def interpret_level(value: float, high: float, medium: float):
    if value >= high:
        return "Alto"
    if value >= medium:
        return "Medio"
    return "Bajo"


def main():
    config = load_config()

    participant_id = config.get("participant_id", "P000")
    session_id = config.get("session_id", "S000")
    task_type = config.get("task_type", "unknown")

    features_file = latest_file(PROCESSED_DIR, "session_*_features_10s_v2.csv")
    window_file = latest_file(PROCESSED_DIR, "window_session_*_window_features.csv")
    summary_file = latest_file(SUMMARY_DIR, f"summary_{session_id}_{task_type}.csv")
    task_file = latest_file(TASKS_DIR, f"{task_type}_{session_id}_*.csv")

    if features_file is None:
        print("ERROR: No se encontró archivo features_10s_v2.")
        return 1

    features_df = pd.read_csv(features_file)

    window_df = pd.read_csv(window_file) if window_file else pd.DataFrame()
    summary_df = pd.read_csv(summary_file) if summary_file else pd.DataFrame()
    task_df = pd.read_csv(task_file) if task_file else pd.DataFrame()

    if not summary_df.empty:
        attention = float(summary_df["attention_score"].iloc[0])
        iad = float(summary_df["iad_score"].iloc[0]) if "iad_score" in summary_df.columns else attention
        cognitive_load = float(summary_df["cognitive_load_score"].iloc[0])
        activity = float(summary_df["activity_score"].iloc[0])
    else:
        attention = 0
        iad = 0
        cognitive_load = 0
        activity = 0

    distraction = 0
    if not window_df.empty and "distractor_ratio" in window_df.columns:
        distraction = float(window_df["distractor_ratio"].iloc[0]) * 100

    executive_summary = pd.DataFrame({
        "Métrica": [
            "Participante",
            "Sesión",
            "Tarea",
            "Nivel de carga",
            "Condición",
            "Fecha de reporte",
            "Índice de Atención Digital (IAD)",
            "Atención",
            "Distracción",
            "Carga cognitiva",
            "Actividad general",
            "Nivel de atención interpretado",
            "Nivel de distracción interpretado",
            "Nivel de carga cognitiva interpretado",
        ],
        "Valor": [
            participant_id,
            session_id,
            task_type,
            config.get("task_difficulty", "unknown"),
            config.get("condition", "demo"),
            datetime.now().isoformat(timespec="seconds"),
            round(iad, 3),
            round(attention, 3),
            round(distraction, 3),
            round(cognitive_load, 3),
            round(activity, 3),
            interpret_level(attention, 75, 50),
            interpret_level(distraction, 50, 25),
            interpret_level(cognitive_load, 70, 40),
        ]
    })

    interpretation = pd.DataFrame({
        "Interpretación automática": [
            f"El Índice de Atención Digital fue de {iad:.1f}/100.",
            f"El nivel de atención estimado fue {interpret_level(attention, 75, 50).lower()}.",
            f"El nivel de distracción estimado fue {interpret_level(distraction, 50, 25).lower()}.",
            f"La carga cognitiva estimada fue {interpret_level(cognitive_load, 70, 40).lower()}.",
            "Estos resultados son indicadores derivados de patrones de interacción teclado-mouse, pausas, actividad motora y cambios de ventana."
        ]
    })

    out_file = REPORTS_DIR / (
        f"Reporte_{participant_id}_{session_id}_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    )

    with pd.ExcelWriter(out_file, engine="openpyxl") as writer:
        executive_summary.to_excel(writer, sheet_name="Resumen Ejecutivo", index=False)
        features_df.to_excel(writer, sheet_name="Biomarcadores", index=False)

        if not window_df.empty:
            window_df.to_excel(writer, sheet_name="Distractores", index=False)

        if not summary_df.empty:
            summary_df.to_excel(writer, sheet_name="Resumen Sesion", index=False)

        if not task_df.empty:
            task_df.to_excel(writer, sheet_name="Tarea Cognitiva", index=False)

        interpretation.to_excel(writer, sheet_name="Interpretacion", index=False)

        workbook = writer.book

        for sheet_name in workbook.sheetnames:
            ws = workbook[sheet_name]

            for cell in ws[1]:
                cell.font = cell.font.copy(bold=True)

            for column_cells in ws.columns:
                max_length = 0
                column_letter = column_cells[0].column_letter

                for cell in column_cells:
                    try:
                        value = str(cell.value)
                        max_length = max(max_length, len(value))
                    except Exception:
                        pass

                ws.column_dimensions[column_letter].width = min(max_length + 3, 45)

    print(f"✅ Reporte generado: {out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
