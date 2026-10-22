"""
transcription_task.py
Tarea de transcripción breve para el prototipo de Fenotipado Digital.

Uso:
  python tasks/transcription_task.py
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

TEXT_TO_COPY = (
    "La atención sostenida permite mantener el enfoque durante una actividad. "
    "En los entornos digitales, los estudiantes pueden experimentar pausas, "
    "distracciones y cambios en su ritmo de interacción."
)

TASK_DURATION_SEC = 90


class TranscriptionTask(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.config = self.load_config()
        self.start_time = None
        self.remaining_sec = TASK_DURATION_SEC
        self.timer_running = False

        OUT_DIR.mkdir(parents=True, exist_ok=True)

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Tarea de Transcripción - Fenotipado Digital")
        self.geometry("980x680")
        self.minsize(900, 620)

        self.build_ui()

    def load_config(self) -> dict:
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)

        return {
            "participant_id": "P000",
            "session_id": "S000",
            "task_type": "transcription",
            "task_difficulty": "low",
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
            text="Tarea de Transcripción",
            font=ctk.CTkFont(size=30, weight="bold")
        )
        title.grid(row=0, column=0, padx=30, pady=(24, 4), sticky="w")

        subtitle = ctk.CTkLabel(
            header,
            text="Carga cognitiva baja · Copia el texto mostrado en el área de respuesta.",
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

        source_title = ctk.CTkLabel(
            content,
            text="Texto a copiar",
            font=ctk.CTkFont(size=18, weight="bold")
        )
        source_title.grid(row=0, column=0, padx=20, pady=(20, 8), sticky="w")

        answer_title = ctk.CTkLabel(
            content,
            text="Respuesta del participante",
            font=ctk.CTkFont(size=18, weight="bold")
        )
        answer_title.grid(row=0, column=1, padx=20, pady=(20, 8), sticky="w")

        self.source_text = ctk.CTkTextbox(
            content,
            wrap="word",
            font=ctk.CTkFont(size=15),
            height=300
        )
        self.source_text.grid(row=1, column=0, padx=(20, 10), pady=(0, 20), sticky="nsew")
        self.source_text.insert("1.0", TEXT_TO_COPY)
        self.source_text.configure(state="disabled")

        self.answer_text = ctk.CTkTextbox(
            content,
            wrap="word",
            font=ctk.CTkFont(size=15),
            height=300
        )
        self.answer_text.grid(row=1, column=1, padx=(10, 20), pady=(0, 20), sticky="nsew")
        self.answer_text.configure(state="disabled")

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

    def start_task(self):
        self.start_time = time.time()
        self.remaining_sec = TASK_DURATION_SEC
        self.timer_running = True

        self.answer_text.configure(state="normal")
        self.answer_text.focus()

        self.start_button.configure(state="disabled")
        self.finish_button.configure(state="normal")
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
            self.finish_task()
            return

        self.after(500, self.update_timer)

    def finish_task(self):
        if self.start_time is None:
            return

        self.timer_running = False

        end_time = time.time()
        duration_sec = round(end_time - self.start_time, 3)

        user_text = self.answer_text.get("1.0", "end").strip()

        result = {
            "participant_id": self.config.get("participant_id", "P000"),
            "session_id": self.config.get("session_id", "S000"),
            "task_type": "transcription",
            "task_version": self.config.get("task_version", "legacy"),
            "task_difficulty": self.config.get("task_difficulty", "low"),
            "condition": self.config.get("condition", "demo"),
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "duration_sec": duration_sec,
            "source_text_length": len(TEXT_TO_COPY),
            "typed_text_length": len(user_text),
            "typed_word_count": len(user_text.split()),
            "completion_ratio": round(len(user_text) / len(TEXT_TO_COPY), 3) if TEXT_TO_COPY else 0,
        }

        out_file = OUT_DIR / (
            f"transcription_{result['session_id']}_"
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
        self.answer_text.configure(state="disabled")
        self.finish_button.configure(state="disabled")

        messagebox.showinfo(
            "Tarea finalizada",
            f"Tarea guardada correctamente.\n\n"
            f"Duración: {duration_sec}s\n"
            f"Palabras escritas: {result['typed_word_count']}\n"
            f"Completitud: {result['completion_ratio'] * 100:.1f}%"
        )

        self.destroy()

    def run(self):
        self.mainloop()


def main():
    app = TranscriptionTask()
    app.run()


if __name__ == "__main__":
    main()