"""
main.py
Lanzador principal del prototipo de Fenotipado Digital.

Uso:
  python main.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
import tkinter as tk
from tkinter import messagebox


BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config" / "session_config.json"

LOGGER_SCRIPT = BASE_DIR / "logger" / "logger_v2.py"
WINDOW_TRACKER_SCRIPT = BASE_DIR / "logger" / "window_tracker.py"

TASKS = {
    "Transcripción": BASE_DIR / "tasks" / "transcription_task.py",
    "Lectura comprensiva": BASE_DIR / "tasks" / "reading_task.py",
    "N-Back": BASE_DIR / "tasks" / "nback_task.py",
}

PIPELINE_SCRIPT = BASE_DIR / "run_pipeline.py"
DASHBOARD_SCRIPT = BASE_DIR / "app_dashboard.py"

class MainApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Fenotipado Digital - Prototipo")
        self.root.geometry("600x520")

        self.logger_process = None
        self.window_process = None
        self.task_process = None

        self.participant_var = tk.StringVar(value="P001")
        self.session_var = tk.StringVar(value="S001")
        self.condition_var = tk.StringVar(value="demo")
        self.task_var = tk.StringVar(value="Transcripción")

        self.build_ui()

    def build_ui(self):
        tk.Label(
            self.root,
            text="Prototipo de Fenotipado Digital",
            font=("Arial", 18, "bold")
        ).pack(pady=15)

        tk.Label(
            self.root,
            text="Sistema experimental para registrar interacción teclado-mouse,\n"
                 "ventanas activas y tareas cognitivas.",
            font=("Arial", 10),
            justify="center"
        ).pack(pady=5)

        form = tk.Frame(self.root)
        form.pack(pady=20)

        tk.Label(form, text="Participante:").grid(row=0, column=0, sticky="e", padx=5, pady=5)
        tk.Entry(form, textvariable=self.participant_var, width=25).grid(row=0, column=1, padx=5, pady=5)

        tk.Label(form, text="Sesión:").grid(row=1, column=0, sticky="e", padx=5, pady=5)
        tk.Entry(form, textvariable=self.session_var, width=25).grid(row=1, column=1, padx=5, pady=5)

        tk.Label(form, text="Condición:").grid(row=2, column=0, sticky="e", padx=5, pady=5)
        tk.Entry(form, textvariable=self.condition_var, width=25).grid(row=2, column=1, padx=5, pady=5)

        tk.Label(form, text="Tarea:").grid(row=3, column=0, sticky="e", padx=5, pady=5)

        task_menu = tk.OptionMenu(form, self.task_var, *TASKS.keys())
        task_menu.config(width=20)
        task_menu.grid(row=3, column=1, padx=5, pady=5)

        btn_frame = tk.Frame(self.root)
        btn_frame.pack(pady=15)

        tk.Button(
            btn_frame,
            text="Iniciar sesión experimental",
            width=28,
            command=self.start_session
        ).grid(row=0, column=0, padx=8, pady=8)

        tk.Button(
            btn_frame,
            text="Detener logger/window tracker",
            width=28,
            command=self.stop_background_processes
        ).grid(row=1, column=0, padx=8, pady=8)

        tk.Button(
             btn_frame,
             text="Procesar última sesión",
             width=28,
             command=self.run_pipeline
             ).grid(row=2, column=0, padx=8, pady=8)

        tk.Button(
            btn_frame,
            text="Abrir dashboard",
            width=28,
            command=self.open_dashboard
            ).grid(row=3, column=0, padx=8, pady=8)

        tk.Button(
            btn_frame,
            text="Salir",
            width=28,
            command=self.exit_app
        ).grid(row=4, column=0, padx=8, pady=8)

        self.status_label = tk.Label(
            self.root,
            text="Estado: esperando inicio",
            fg="gray",
            font=("Arial", 10)
        )
        self.status_label.pack(pady=15)

        tk.Label(
            self.root,
            text="Nota: al terminar la tarea, detén el logger desde este botón.\n"
                 "Después ejecuta run_pipeline.py y abre el dashboard.",
            font=("Arial", 9),
            fg="gray",
            justify="center"
        ).pack(pady=10)

    def save_config(self):
        task_name = self.task_var.get()

        if task_name == "Transcripción":
            task_type = "transcription"
            difficulty = "low"
        elif task_name == "Lectura comprensiva":
            task_type = "reading"
            difficulty = "medium"
        else:
            task_type = "nback"
            difficulty = "high"

        config = {
            "participant_id": self.participant_var.get().strip() or "P000",
            "session_id": self.session_var.get().strip() or "S000",
            "task_type": task_type,
            "task_difficulty": difficulty,
            "condition": self.condition_var.get().strip() or "demo"
        }

        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)

        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4, ensure_ascii=False)

    def start_session(self):
        try:
            self.save_config()

            task_script = TASKS[self.task_var.get()]

            self.logger_process = subprocess.Popen(
                [sys.executable, str(LOGGER_SCRIPT)],
                cwd=BASE_DIR
            )

            self.window_process = subprocess.Popen(
                [sys.executable, str(WINDOW_TRACKER_SCRIPT)],
                cwd=BASE_DIR
            )

            self.task_process = subprocess.Popen(
                [sys.executable, str(task_script)],
                cwd=BASE_DIR
            )

            self.status_label.config(
                text=f"Estado: ejecutando {self.task_var.get()}",
                fg="green"
            )

            messagebox.showinfo(
                "Sesión iniciada",
                "Se inició el logger, el detector de ventanas y la tarea.\n\n"
                "Cuando termines la tarea, presiona:\n"
                "'Detener logger/window tracker'."
            )

        except Exception as e:
            messagebox.showerror("Error", f"No se pudo iniciar la sesión:\n{e}")

    def stop_background_processes(self):
        stopped = []

        for name, proc in [
            ("logger", self.logger_process),
            ("window tracker", self.window_process)
        ]:
            if proc is not None and proc.poll() is None:
                proc.terminate()
                stopped.append(name)

        self.status_label.config(
            text="Estado: procesos detenidos",
            fg="orange"
        )

        messagebox.showinfo(
            "Procesos detenidos",
            "Se detuvieron: " + ", ".join(stopped) if stopped else "No había procesos activos."
        )

    def run_pipeline(self):
        try:
            subprocess.Popen(
                [sys.executable, str(PIPELINE_SCRIPT)],
                cwd=BASE_DIR
            )

            self.status_label.config(
                text="Estado: procesando última sesión",
                fg="blue"
            )

            messagebox.showinfo(
                "Pipeline iniciado",
                "Se está procesando la última sesión generada."
            )

        except Exception as e:
            messagebox.showerror(
                "Error",
                f"No se pudo ejecutar el pipeline:\n{e}"
            )

    def open_dashboard(self):
        try:
            subprocess.Popen(
                [sys.executable, "-m", "streamlit", "run", str(DASHBOARD_SCRIPT)],
                cwd=BASE_DIR
            )

            self.status_label.config(
                text="Estado: dashboard abierto",
                fg="purple"
            )

            messagebox.showinfo(
                "Dashboard",
                "Se abrió el dashboard en el navegador."
            )

        except Exception as e:
            messagebox.showerror(
                "Error",
                f"No se pudo abrir el dashboard:\n{e}"
            )                

    def exit_app(self):
        self.stop_background_processes()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    app = MainApp()
    app.run()


if __name__ == "__main__":
    main()