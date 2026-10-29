from __future__ import annotations

import csv
import json
import random
import time
from datetime import datetime
from pathlib import Path

import customtkinter as ctk
from tkinter import messagebox


BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "session_config.json"
OUT_DIR = BASE_DIR / "data" / "processed" / "tasks"
OUT_DIR.mkdir(parents=True, exist_ok=True)

LETTERS = ["A", "B", "C", "D", "E"]
N_BACK = 1
TOTAL_STIMULI = 20
TARGET_RATIO = 0.30
TARGET_COUNT = round(TOTAL_STIMULI * TARGET_RATIO)
DISPLAY_TIME_MS = 2000

NBACK_FORMS = {
    "A": [
        "E", "E", "A", "C", "C",
        "D", "A", "B", "B", "D",
        "D", "A", "E", "E", "B",
        "C", "C", "A", "D", "B"
    ],

    "B": [
        "B", "D", "D", "A", "C",
        "C", "E", "B", "A", "A",
        "D", "E", "E", "C", "B",
        "A", "A", "D", "C", "E"
    ],

    "C": [
        "C", "A", "B", "B", "E",
        "D", "D", "A", "C", "E",
        "E", "B", "D", "D", "A",
        "C", "C", "E", "B", "A"
    ]
}


class NBackTask(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.config = self.load_config()

        self.sequence = self.generate_sequence()
        self.current_index = -1

        self.responses = []
        self.responded_current = False
        self.current_stimulus_start = None
        self.task_start = None
        self.running = False

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Tarea N-Back - Fenotipado Digital")
        self.geometry("860x620")
        self.minsize(800, 560)

        self.build_ui()

    def load_config(self):
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)

        return {
            "participant_id": "P000",
            "session_id": "S000",
            "task_type": "nback",
            "task_difficulty": "high",
            "condition": "demo"
        }

    def generate_sequence(self):
        form = self.config.get("nback_form", "A")

        if form not in NBACK_FORMS:
            form = "A"

        self.nback_form = form

        sequence = NBACK_FORMS[form].copy()

        self.target_positions = []

        for i in range(N_BACK, len(sequence)):
            if sequence[i] == sequence[i - N_BACK]:
                self.target_positions.append(i)

        return sequence                          

    def build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(self, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(
            header,
            text="Tarea N-Back",
            font=ctk.CTkFont(size=30, weight="bold")
        )
        title.grid(row=0, column=0, padx=30, pady=(24, 4), sticky="w")

        subtitle = ctk.CTkLabel(
            header,
            text="Carga cognitiva alta · ¿La letra es igual a la inmediata anterior?",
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

        self.trial_label = ctk.CTkLabel(
            info_bar,
            text=f"Estímulo: 0/{TOTAL_STIMULI}",
            font=ctk.CTkFont(size=15, weight="bold")
        )
        self.trial_label.grid(row=0, column=1, padx=20, pady=16)

        self.progress = ctk.CTkProgressBar(info_bar)
        self.progress.set(0)
        self.progress.grid(row=0, column=2, padx=20, pady=16, sticky="ew")

        main_card = ctk.CTkFrame(self, corner_radius=18)
        main_card.grid(row=2, column=0, padx=30, pady=(0, 20), sticky="nsew")
        main_card.grid_columnconfigure(0, weight=1)
        main_card.grid_rowconfigure(1, weight=1)

        instructions = ctk.CTkLabel(
            main_card,
            text=(
                "Compara cada letra SOLO con la que apareció JUSTO ANTES.\n"
                "SÍ coincide: es la misma letra que la inmediata anterior.\n"
                "NO coincide: es distinta (aunque haya salido antes).\n"
                "Ejemplo:  B → K → K (SÍ) → B (NO, la anterior fue K)\n"
                f"Una respuesta por letra; cada letra dura {DISPLAY_TIME_MS / 1000:g} segundos."
            ),
            font=ctk.CTkFont(size=16),
            text_color="gray80",
            justify="center"
        )
        instructions.grid(row=0, column=0, padx=30, pady=(26, 10))

        stimulus_frame = ctk.CTkFrame(
            main_card,
            corner_radius=26,
            fg_color="#111827"
        )
        stimulus_frame.grid(row=1, column=0, padx=120, pady=20, sticky="nsew")
        stimulus_frame.grid_columnconfigure(0, weight=1)
        stimulus_frame.grid_rowconfigure(0, weight=1)

        self.letter_label = ctk.CTkLabel(
            stimulus_frame,
            text="-",
            font=ctk.CTkFont(size=110, weight="bold"),
            text_color="#60a5fa"
        )
        self.letter_label.grid(row=0, column=0, sticky="nsew")

        self.feedback_label = ctk.CTkLabel(
            main_card,
            text="Presiona iniciar para comenzar.",
            font=ctk.CTkFont(size=15),
            text_color="gray75"
        )
        self.feedback_label.grid(row=2, column=0, padx=30, pady=(0, 18))

        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.grid(row=3, column=0, padx=30, pady=(0, 25), sticky="ew")
        buttons.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self.start_button = ctk.CTkButton(
            buttons,
            text="Iniciar tarea",
            height=44,
            command=self.start_task
        )
        self.start_button.grid(row=0, column=0, padx=8, sticky="ew")

        self.yes_button = ctk.CTkButton(
            buttons,
            text="SÍ coincide",
            height=44,
            fg_color="#16a34a",
            hover_color="#15803d",
            state="disabled",
            command=lambda: self.register_response(True)
        )
        self.yes_button.grid(row=0, column=1, padx=8, sticky="ew")

        self.no_button = ctk.CTkButton(
            buttons,
            text="NO coincide",
            height=44,
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            state="disabled",
            command=lambda: self.register_response(False)
        )
        self.no_button.grid(row=0, column=2, padx=8, sticky="ew")

        self.cancel_button = ctk.CTkButton(
            buttons,
            text="Cancelar",
            height=44,
            fg_color="gray35",
            hover_color="gray25",
            command=self.destroy
        )
        self.cancel_button.grid(row=0, column=3, padx=8, sticky="ew")

    def start_task(self):
        self.task_start = time.time()
        self.running = True

        self.start_button.configure(state="disabled")
        self.yes_button.configure(state="normal")
        self.no_button.configure(state="normal")

        self.status_label.configure(
            text="● Estado: tarea en curso",
            text_color="#4ade80"
        )

        self.next_stimulus()

    def next_stimulus(self):
        if not self.running:
            return

        if self.current_index >= 0 and not self.responded_current:
            self.record_response(response=None, rt_ms=None)

        self.current_index += 1

        if self.current_index >= TOTAL_STIMULI:
            self.finish_task()
            return

        self.responded_current = False
        self.current_stimulus_start = time.time()

        letter = self.sequence[self.current_index]
        self.letter_label.configure(text=letter)

        self.trial_label.configure(
            text=f"Estímulo: {self.current_index + 1}/{TOTAL_STIMULI}"
        )

        self.progress.set((self.current_index + 1) / TOTAL_STIMULI)

        self.feedback_label.configure(
            text="Selecciona si coincide o no coincide.",
            text_color="gray80"
        )

        self.yes_button.configure(state="normal")
        self.no_button.configure(state="normal")

        self.after(DISPLAY_TIME_MS, self.next_stimulus)

    def is_target(self):
        if self.current_index < N_BACK:
            return False

        return (
            self.sequence[self.current_index]
            == self.sequence[self.current_index - N_BACK]
        )

    def register_response(self, response: bool):
        if self.current_index < 0:
            return

        if self.responded_current:
            return

        rt_ms = int((time.time() - self.current_stimulus_start) * 1000)

        self.record_response(response=response, rt_ms=rt_ms)

        self.responded_current = True
        self.yes_button.configure(state="disabled")
        self.no_button.configure(state="disabled")

        last_outcome = self.responses[-1]["outcome"]

        self.feedback_label.configure(
            text="Respuesta registrada.",
            text_color="#38bdf8"
        )

    def record_response(self, response, rt_ms):
        target = self.is_target()

        if response is None:
            outcome = "miss" if target else "omission_non_target"
            correct = False
        elif response is True and target:
            outcome = "hit"
            correct = True
        elif response is True and not target:
            outcome = "false_alarm"
            correct = False
        elif response is False and target:
            outcome = "miss"
            correct = False
        else:
            outcome = "correct_rejection"
            correct = True

        self.responses.append({
            "index": self.current_index + 1,
            "stimulus": self.sequence[self.current_index],
            "target": target,
            "response": response,
            "outcome": outcome,
            "correct": correct,
            "reaction_time_ms": rt_ms if rt_ms is not None else "",
        })

    def finish_task(self):
        self.running = False

        self.yes_button.configure(state="disabled")
        self.no_button.configure(state="disabled")
        self.start_button.configure(state="disabled")

        duration_sec = round(time.time() - self.task_start, 3)

        total_trials = len(self.responses)
        correct_trials = sum(1 for r in self.responses if r["correct"])

        hits = sum(1 for r in self.responses if r["outcome"] == "hit")
        misses = sum(1 for r in self.responses if r["outcome"] == "miss")
        false_alarms = sum(1 for r in self.responses if r["outcome"] == "false_alarm")
        correct_rejections = sum(1 for r in self.responses if r["outcome"] == "correct_rejection")
        omissions = sum(1 for r in self.responses if r["outcome"] == "omission_non_target")

        valid_rts = [
            r["reaction_time_ms"]
            for r in self.responses
            if isinstance(r["reaction_time_ms"], int)
        ]

        mean_rt = sum(valid_rts) / len(valid_rts) if valid_rts else 0
        accuracy = correct_trials / total_trials if total_trials else 0

        target_trials = hits + misses
        non_target_trials = false_alarms + correct_rejections + omissions

        hit_rate = hits / target_trials if target_trials else 0
        false_alarm_rate = false_alarms / non_target_trials if non_target_trials else 0

        summary = {
            "participant_id": self.config.get("participant_id", "P000"),
            "session_id": self.config.get("session_id", "S000"),
            "task_type": "nback",
            "task_version": self.config.get("task_version", "legacy"),
            "task_difficulty": "high",
            "condition": self.config.get("condition", "demo"),
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "n_back": N_BACK,
            "nback_form": self.nback_form,
            "target_ratio": TARGET_RATIO,
            "target_count_expected": TARGET_COUNT,
            "target_count_generated": len(self.target_positions),
            "target_positions": ",".join(
                str(pos + 1)
                for pos in self.target_positions
            ),
            "duration_sec": duration_sec,
            "stimuli_presented": TOTAL_STIMULI,
            "total_trials": total_trials,
            "correct_trials": correct_trials,
            "accuracy": round(accuracy, 3),
            "hits": hits,
            "misses": misses,
            "false_alarms": false_alarms,
            "correct_rejections": correct_rejections,
            "omissions": omissions,
            "hit_rate": round(hit_rate, 3),
            "false_alarm_rate": round(false_alarm_rate, 3),
            "reaction_time_mean_ms": round(mean_rt, 3),
        }

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = f"nback_{summary['session_id']}_{stamp}"

        summary_file = OUT_DIR / f"{base_name}.csv"
        trials_file = OUT_DIR / f"{base_name}_trials.csv"

        with open(summary_file, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(summary.keys()))
            writer.writeheader()
            writer.writerow(summary)

        with open(trials_file, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(self.responses[0].keys()))
            writer.writeheader()
            writer.writerows(self.responses)

        self.status_label.configure(
            text="● Estado: tarea finalizada",
            text_color="#38bdf8"
        )

        self.feedback_label.configure(
            text=f"Finalizado · Accuracy: {accuracy:.1%} · RT promedio: {mean_rt:.0f} ms",
            text_color="#38bdf8"
        )

        messagebox.showinfo(
            "N-Back finalizado",
            f"Accuracy: {accuracy:.1%}\n"
            f"Hits: {hits}\n"
            f"Misses: {misses}\n"
            f"False alarms: {false_alarms}\n"
            f"RT promedio: {mean_rt:.0f} ms\n\n"
            f"Archivos guardados en:\n{OUT_DIR}"
        )

        self.destroy()


def main():
    app = NBackTask()
    app.mainloop()


if __name__ == "__main__":
    main()