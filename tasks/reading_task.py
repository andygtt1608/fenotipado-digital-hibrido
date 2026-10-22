"""
reading_task.py
Tarea de lectura comprensiva para el prototipo de Fenotipado Digital.

Uso:
  python tasks/reading_task.py
"""

from __future__ import annotations

import csv
import json
import time
from datetime import datetime
from pathlib import Path

import customtkinter as ctk
from tkinter import messagebox


BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "session_config.json"
OUT_DIR = BASE_DIR / "data" / "processed" / "tasks"

READING_TEXT = (
    "Los entornos digitales ofrecen múltiples oportunidades para el aprendizaje, "
    "pero también presentan retos relacionados con la atención sostenida. "
    "Cuando una persona realiza una actividad académica en computadora, puede alternar "
    "entre leer, responder, desplazarse por la pantalla y corregir sus respuestas. "
    "Estos patrones de interacción pueden analizarse mediante técnicas de fenotipado digital "
    "para identificar señales asociadas con carga cognitiva, fatiga o distracción."
)

QUESTIONS = [
    {
        "question": "¿Qué reto principal mencionan los entornos digitales?",
        "options": [
            "La falta de dispositivos electrónicos",
            "La atención sostenida",
            "El exceso de profesores",
            "La ausencia de internet"
        ],
        "answer": "La atención sostenida"
    },
    {
        "question": "¿Qué técnica permite analizar los patrones de interacción?",
        "options": [
            "Fenotipado digital",
            "Impresión 3D",
            "Edición de video",
            "Diseño gráfico"
        ],
        "answer": "Fenotipado digital"
    },
    {
        "question": "¿Qué señales se pueden identificar con estos patrones?",
        "options": [
            "Carga cognitiva, fatiga o distracción",
            "Color favorito del usuario",
            "Tipo de computadora",
            "Velocidad del internet"
        ],
        "answer": "Carga cognitiva, fatiga o distracción"
    }
]

TASK_DURATION_SEC = 120


class ReadingTask(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.config = self.load_config()
        self.start_time = None
        self.remaining_sec = TASK_DURATION_SEC
        self.timer_running = False
        self.answer_vars = []

        OUT_DIR.mkdir(parents=True, exist_ok=True)

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Tarea de Lectura Comprensiva - Fenotipado Digital")
        self.geometry("1020x760")
        self.minsize(940, 700)

        self.build_ui()

    def load_config(self) -> dict:
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)

        return {
            "participant_id": "P000",
            "session_id": "S000",
            "task_type": "reading",
            "task_difficulty": "medium",
            "condition": "demo"
        }

    def build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(self, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(
            header,
            text="Tarea de Lectura Comprensiva",
            font=ctk.CTkFont(size=30, weight="bold")
        )
        title.grid(row=0, column=0, padx=30, pady=(24, 4), sticky="w")

        subtitle = ctk.CTkLabel(
            header,
            text="Carga cognitiva media · Lee el texto y responde las preguntas.",
            font=ctk.CTkFont(size=15),
            text_color="gray75"
        )
        subtitle.grid(row=1, column=0, padx=30, pady=(0, 18), sticky="w")

        info_bar = ctk.CTkFrame(self, corner_radius=16)
        info_bar.grid(row=1, column=0, padx=30, pady=18, sticky="ew")
        info_bar.grid_columnconfigure((0, 1, 2), weight=1)

        self.status_label = ctk.CTkLabel(
            info_bar,
            text="● Estado: esperando inicio",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#facc15"
        )
        self.status_label.grid(row=0, column=0, padx=20, pady=16, sticky="w")

        self.timer_label = ctk.CTkLabel(
            info_bar,
            text=f"Tiempo: {TASK_DURATION_SEC}s",
            font=ctk.CTkFont(size=15, weight="bold")
        )
        self.timer_label.grid(row=0, column=1, padx=20, pady=16)

        self.progress = ctk.CTkProgressBar(info_bar)
        self.progress.set(0)
        self.progress.grid(row=0, column=2, padx=20, pady=16, sticky="ew")

        content = ctk.CTkFrame(self, corner_radius=18)
        content.grid(row=2, column=0, padx=30, pady=(0, 20), sticky="nsew")
        content.grid_columnconfigure((0, 1), weight=1)
        content.grid_rowconfigure(1, weight=1)

        text_title = ctk.CTkLabel(
            content,
            text="Texto de lectura",
            font=ctk.CTkFont(size=18, weight="bold")
        )
        text_title.grid(row=0, column=0, padx=20, pady=(20, 8), sticky="w")

        questions_title = ctk.CTkLabel(
            content,
            text="Preguntas",
            font=ctk.CTkFont(size=18, weight="bold")
        )
        questions_title.grid(row=0, column=1, padx=20, pady=(20, 8), sticky="w")

        self.reading_box = ctk.CTkTextbox(
            content,
            wrap="word",
            font=ctk.CTkFont(size=15),
            height=420
        )
        self.reading_box.grid(row=1, column=0, padx=(20, 10), pady=(0, 20), sticky="nsew")
        self.reading_box.insert("1.0", READING_TEXT)
        self.reading_box.configure(state="disabled")

        self.questions_scroll = ctk.CTkScrollableFrame(
            content,
            corner_radius=12,
            height=420
        )
        self.questions_scroll.grid(row=1, column=1, padx=(10, 20), pady=(0, 20), sticky="nsew")

        self.build_questions()
        self.set_questions_state("disabled")

        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.grid(row=3, column=0, padx=30, pady=(0, 25), sticky="ew")
        buttons.grid_columnconfigure((0, 1, 2), weight=1)

        self.start_button = ctk.CTkButton(
            buttons,
            text="Iniciar tarea",
            height=44,
            command=self.start_task
        )
        self.start_button.grid(row=0, column=0, padx=8, sticky="ew")

        self.finish_button = ctk.CTkButton(
            buttons,
            text="Finalizar tarea",
            height=44,
            fg_color="#16a34a",
            hover_color="#15803d",
            state="disabled",
            command=self.finish_task
        )
        self.finish_button.grid(row=0, column=1, padx=8, sticky="ew")

        self.cancel_button = ctk.CTkButton(
            buttons,
            text="Cancelar",
            height=44,
            fg_color="gray35",
            hover_color="gray25",
            command=self.destroy
        )
        self.cancel_button.grid(row=0, column=2, padx=8, sticky="ew")

    def build_questions(self):
        self.radio_buttons = []

        for idx, q in enumerate(QUESTIONS, start=1):
            question_card = ctk.CTkFrame(self.questions_scroll, corner_radius=12)
            question_card.pack(fill="x", padx=8, pady=8)

            label = ctk.CTkLabel(
                question_card,
                text=f"{idx}. {q['question']}",
                font=ctk.CTkFont(size=15, weight="bold"),
                wraplength=420,
                justify="left"
            )
            label.pack(anchor="w", padx=16, pady=(14, 8))

            var = ctk.StringVar(value="")
            self.answer_vars.append(var)

            for option in q["options"]:
                rb = ctk.CTkRadioButton(
                    question_card,
                    text=option,
                    variable=var,
                    value=option,
                    font=ctk.CTkFont(size=14)
                )
                rb.pack(anchor="w", padx=18, pady=5)
                self.radio_buttons.append(rb)

            ctk.CTkLabel(
                question_card,
                text="",
                height=6
            ).pack()

    def set_questions_state(self, state: str):
        for rb in getattr(self, "radio_buttons", []):
            rb.configure(state=state)

    def start_task(self):
        self.start_time = time.time()
        self.remaining_sec = TASK_DURATION_SEC
        self.timer_running = True

        self.start_button.configure(state="disabled")
        self.finish_button.configure(state="normal")
        self.set_questions_state("normal")

        self.status_label.configure(
            text="● Estado: tarea en curso",
            text_color="#4ade80"
        )

        self.update_timer()

    def update_timer(self):
        if not self.timer_running:
            return

        elapsed = int(time.time() - self.start_time)
        self.remaining_sec = max(0, TASK_DURATION_SEC - elapsed)

        self.timer_label.configure(text=f"Tiempo: {self.remaining_sec}s")

        progress_value = min(1, elapsed / TASK_DURATION_SEC)
        self.progress.set(progress_value)

        if self.remaining_sec <= 0:
            self.finish_task(force=True)
            return

        self.after(500, self.update_timer)

    def finish_task(self, force: bool = False):
        if self.start_time is None:
            return

        unanswered = [i + 1 for i, var in enumerate(self.answer_vars) if not var.get()]

        if unanswered and not force:
            messagebox.showwarning(
                "Preguntas incompletas",
                f"Faltan respuestas en: {unanswered}"
            )
            return

        self.timer_running = False
        end_time = time.time()
        duration_sec = round(end_time - self.start_time, 3)

        correct_count = 0
        answer_details = []

        for i, q in enumerate(QUESTIONS):
            selected = self.answer_vars[i].get()

            if not selected:
                selected = "SIN_RESPUESTA"

            is_correct = selected == q["answer"]

            if is_correct:
                correct_count += 1

            answer_details.append({
                "question": q["question"],
                "selected": selected,
                "correct": q["answer"],
                "is_correct": is_correct
            })

        accuracy = round(correct_count / len(QUESTIONS), 3)

        result = {
            "participant_id": self.config.get("participant_id", "P000"),
            "session_id": self.config.get("session_id", "S000"),
            "task_type": "reading",
            "task_version": self.config.get("task_version", "legacy"),
            "task_difficulty": "medium",
            "condition": self.config.get("condition", "demo"),
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "duration_sec": duration_sec,
            "question_count": len(QUESTIONS),
            "correct_count": correct_count,
            "accuracy": accuracy,
            "unanswered_count": len([d for d in answer_details if d["selected"] == "SIN_RESPUESTA"]),
        }

        for i, detail in enumerate(answer_details, start=1):
            result[f"q{i}_selected"] = detail["selected"]
            result[f"q{i}_is_correct"] = detail["is_correct"]

        out_file = OUT_DIR / (
            f"reading_{result['session_id']}_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        )

        with open(out_file, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(result.keys()))
            writer.writeheader()
            writer.writerow(result)

        self.status_label.configure(
            text="● Estado: tarea finalizada",
            text_color="#38bdf8"
        )

        self.finish_button.configure(state="disabled")
        self.set_questions_state("disabled")

        messagebox.showinfo(
            "Tarea finalizada",
            f"Tarea guardada correctamente.\n\n"
            f"Respuestas correctas: {correct_count}/{len(QUESTIONS)}\n"
            f"Accuracy: {accuracy * 100:.1f}%\n"
            f"Sin responder: {result['unanswered_count']}"
        )

        self.destroy()

    def run(self):
        self.mainloop()


def main():
    app = ReadingTask()
    app.run()


if __name__ == "__main__":
    main()