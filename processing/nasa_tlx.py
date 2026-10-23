"""
NASA-TLX (Task Load Index): carga de trabajo percibida de una tarea.

- Instrumento original: Hart, S. G., & Staveland, L. E. (1988).
  Development of NASA-TLX (Task Load Index): Results of empirical and
  theoretical research. Advances in Psychology, 52, 139-183.
- Puntuación Raw TLX (promedio sin ponderación por pares): Hart, S. G.
  (2006). NASA-Task Load Index (NASA-TLX); 20 years later. Proceedings
  of the HFES Annual Meeting, 50(9), 904-908.
- Definiciones en español: Díaz Ramiro, E., Rubio Valdehita, S.,
  Martín García, J., & Luceño Moreno, L. (2010). Estudio psicométrico
  del índice de carga mental NASA-TLX con una muestra de trabajadores
  españoles. Revista de Psicología del Trabajo y de las Organizaciones,
  26(3), 191-199.

Escala: 0 a 100 en pasos de 5 (21 puntos). En "Rendimiento" el extremo
izquierdo es "Perfecto" y el derecho "Fracaso", como en el original:
en las seis dimensiones un valor alto = más carga.

Se aplica dentro de la app al terminar cada tarea, después de detener
la captura (las respuestas al cuestionario no se registran como
interacción de la tarea).
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
TLX_DIR = BASE_DIR / "data" / "processed" / "questionnaires"

TLX_VERSION = "raw-1.0"

# (clave, nombre, definición de Díaz Ramiro et al. 2010, extremo bajo, extremo alto)
DIMENSIONS = [
    (
        "mental",
        "Demanda mental",
        "Cantidad de actividad mental y perceptiva que requirió la tarea "
        "(pensar, decidir, recordar, buscar, etc.).",
        "Muy baja",
        "Muy alta",
    ),
    (
        "physical",
        "Demanda física",
        "Cantidad de actividad física que requirió la tarea "
        "(pulsar teclas, mover el mouse, etc.).",
        "Muy baja",
        "Muy alta",
    ),
    (
        "temporal",
        "Demanda temporal",
        "Nivel de presión de tiempo que sentiste: el tiempo que "
        "necesitabas frente al tiempo disponible.",
        "Muy baja",
        "Muy alta",
    ),
    (
        "performance",
        "Rendimiento",
        "Qué tan bien crees que hiciste la tarea. Atención: en esta "
        "escala la izquierda es \"Perfecto\" y la derecha \"Fracaso\".",
        "Perfecto",
        "Fracaso",
    ),
    (
        "effort",
        "Esfuerzo",
        "Grado de esfuerzo mental y físico que tuviste que realizar "
        "para obtener tu nivel de rendimiento.",
        "Muy bajo",
        "Muy alto",
    ),
    (
        "frustration",
        "Nivel de frustración",
        "Hasta qué punto te sentiste inseguro, estresado, irritado o "
        "descontento durante la tarea.",
        "Muy bajo",
        "Muy alto",
    ),
]

DIMENSION_KEYS = [key for key, *_ in DIMENSIONS]

FIELDNAMES = [
    "participant_id",
    "session_id",
    "task_type",
    "tlx_version",
    *[f"tlx_{key}" for key in DIMENSION_KEYS],
    "tlx_raw",
    "answered_at",
]


def raw_tlx(scores: dict[str, float]) -> float:
    """Raw TLX = promedio simple de las seis dimensiones (0-100)."""
    return round(sum(float(scores[key]) for key in DIMENSION_KEYS) / len(DIMENSION_KEYS), 2)


def validate_scores(scores: dict[str, float]) -> None:
    missing = [key for key in DIMENSION_KEYS if key not in scores]
    if missing:
        raise ValueError(f"Faltan dimensiones del NASA-TLX: {missing}")

    for key in DIMENSION_KEYS:
        value = float(scores[key])
        if value < 0 or value > 100 or value % 5 != 0:
            raise ValueError(f"Valor fuera de escala en {key}: {value}")


def tlx_path(participant_id: str, session_id: str) -> Path:
    return TLX_DIR / f"nasa_tlx_{participant_id}_{session_id}.csv"


def save_tlx(
    participant_id: str,
    session_id: str,
    task_type: str,
    scores: dict[str, float],
) -> Path:
    validate_scores(scores)
    TLX_DIR.mkdir(parents=True, exist_ok=True)

    row = {
        "participant_id": participant_id,
        "session_id": session_id,
        "task_type": task_type,
        "tlx_version": TLX_VERSION,
        **{f"tlx_{key}": int(scores[key]) for key in DIMENSION_KEYS},
        "tlx_raw": raw_tlx(scores),
        "answered_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    path = tlx_path(participant_id, session_id)

    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerow(row)

    return path


def load_tlx(participant_id: str, session_id: str) -> dict | None:
    path = tlx_path(participant_id, session_id)

    if not path.exists():
        return None

    with open(path, encoding="utf-8", newline="") as f:
        return next(csv.DictReader(f), None)


# ============================================================
# VENTANA DEL CUESTIONARIO
# ============================================================

def ask_nasa_tlx(parent, task_label: str) -> dict[str, int]:
    """
    Muestra el cuestionario como ventana modal y devuelve las seis
    respuestas. No se puede cerrar sin responder: el botón Continuar
    se habilita cuando se movieron las seis barras.
    """

    import customtkinter as ctk
    from tkinter import messagebox

    scores: dict[str, int] = {}
    touched: set[str] = set()

    window = ctk.CTkToplevel(parent)
    window.title("Cuestionario breve sobre la tarea")
    window.geometry("760x760")
    window.minsize(640, 520)
    window.transient(parent)

    header = ctk.CTkFrame(window, fg_color="transparent")
    header.pack(fill="x", padx=24, pady=(20, 6))

    ctk.CTkLabel(
        header,
        text="¿Cómo fue la tarea para ti?",
        font=ctk.CTkFont(size=22, weight="bold"),
        anchor="w",
    ).pack(fill="x")

    ctk.CTkLabel(
        header,
        text=(
            f"Piensa en la tarea que acabas de terminar ({task_label}). "
            "Mueve cada barra al punto que mejor describa tu experiencia. "
            "No hay respuestas correctas ni incorrectas."
        ),
        wraplength=690,
        justify="left",
        anchor="w",
        text_color="gray75",
    ).pack(fill="x", pady=(6, 0))

    body = ctk.CTkScrollableFrame(window, fg_color="transparent")
    body.pack(fill="both", expand=True, padx=16, pady=8)

    continue_button = None
    value_labels = {}

    def refresh_button():
        remaining = len(DIMENSION_KEYS) - len(touched)
        if remaining == 0:
            continue_button.configure(state="normal", text="Continuar")
        else:
            continue_button.configure(
                state="disabled",
                text=f"Continuar (faltan {remaining})",
            )

    def on_move(key, value):
        value = int(round(float(value) / 5) * 5)
        scores[key] = value
        touched.add(key)
        value_labels[key].configure(text=str(value))
        refresh_button()

    for key, name, description, low, high in DIMENSIONS:
        card = ctk.CTkFrame(body, corner_radius=12)
        card.pack(fill="x", padx=8, pady=6)
        card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            card,
            text=name,
            font=ctk.CTkFont(size=15, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, padx=16, pady=(12, 0), sticky="w")

        value_labels[key] = ctk.CTkLabel(
            card,
            text="—",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#93c5fd",
            width=40,
        )
        value_labels[key].grid(row=0, column=2, padx=16, pady=(12, 0), sticky="e")

        ctk.CTkLabel(
            card,
            text=description,
            wraplength=640,
            justify="left",
            anchor="w",
            text_color="gray75",
        ).grid(row=1, column=0, columnspan=3, padx=16, pady=(2, 6), sticky="w")

        ctk.CTkLabel(card, text=low, text_color="gray70").grid(
            row=2, column=0, padx=(16, 8), pady=(0, 12), sticky="w"
        )

        slider = ctk.CTkSlider(
            card,
            from_=0,
            to=100,
            number_of_steps=20,
            command=lambda value, k=key: on_move(k, value),
        )
        slider.set(50)
        slider.grid(row=2, column=1, padx=4, pady=(0, 12), sticky="ew")

        ctk.CTkLabel(card, text=high, text_color="gray70").grid(
            row=2, column=2, padx=(8, 16), pady=(0, 12), sticky="e"
        )

    footer = ctk.CTkFrame(window, fg_color="transparent")
    footer.pack(fill="x", padx=24, pady=(4, 18))

    def finish():
        if len(touched) < len(DIMENSION_KEYS):
            return
        window.grab_release()
        window.destroy()

    continue_button = ctk.CTkButton(footer, height=40, command=finish)
    continue_button.pack(side="right")
    refresh_button()

    def on_close():
        messagebox.showinfo(
            "Cuestionario",
            "Responde las seis preguntas para continuar. Solo toma un minuto.",
            parent=window,
        )

    window.protocol("WM_DELETE_WINDOW", on_close)

    window.after(150, window.lift)
    window.after(200, window.focus_force)
    window.after(250, window.grab_set)

    parent.wait_window(window)

    return {key: scores[key] for key in DIMENSION_KEYS}
