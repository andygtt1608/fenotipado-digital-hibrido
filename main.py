"""
main.py
Interfaz principal del prototipo de Fenotipado Digital.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

# ---------------------------------------------------------
# Modo .exe: si este proceso fue lanzado para ejecutar un
# script auxiliar (logger, tarea, pipeline...), se ejecuta
# aquí y termina, sin abrir la ventana principal.
# ---------------------------------------------------------
from processing.runtime import (
    dispatch_if_requested,
    is_frozen,
    python_command,
    subprocess_flags,
)

if __name__ == "__main__":
    dispatch_if_requested()

import customtkinter as ctk
from tkinter import messagebox

from processing.participant_history import (
    get_next_session_id,
    get_next_nback_form,
    register_session,
    create_participant,
    find_participant_by_code,
    save_participant_locally,
)

from processing.consent_manager import register_consent
from processing.study_protocol import (
    SESSIONS_PER_PARTICIPANT,
    session_number,
    task_for_session,
)
from processing.nasa_tlx import ask_nasa_tlx, save_tlx
from processing.task_attempts import (
    record_incomplete_attempt,
    set_aside_raw_files,
    task_completed,
)
from processing.backup_manager import (
    create_backup,
    verify_backup,
    cleanup_old_backups,
    MAX_BACKUPS,
)

from processing.arco_request_manager import (
    register_arco_request,
    participant_requests,
    has_active_opposition,
)

from processing.api_client import (
    ServerRejected,
    ServerUnavailable,
    flush_pending_sync,
    load_client_config,
    pending_count,
    register_participant_remote,
    send_arco_request,
    send_session_summary,
    verify_participant_remote,
)

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config" / "session_config.json"

# ---------------------------------------------------------
# Fase metodológica actual del estudio
# ---------------------------------------------------------
# Valores previstos:
# "development" -> desarrollo del prototipo
# "prepilot"    -> pruebas técnicas y prepiloto
# "pilot"       -> estudio piloto real
VALID_STUDY_PHASES = {"development", "prepilot", "pilot"}

# Se toma de config/client_config.json ("study_phase"); el .exe la trae
# definida desde la compilación (scripts/build_exe.py --fase).
STUDY_PHASE = load_client_config().get("study_phase", "prepilot")

if STUDY_PHASE not in VALID_STUDY_PHASES:
    STUDY_PHASE = "prepilot"

LOGGER_SCRIPT = BASE_DIR / "logger" / "logger_v2.py"
WINDOW_TRACKER_SCRIPT = BASE_DIR / "logger" / "window_tracker.py"
PIPELINE_SCRIPT = BASE_DIR / "run_pipeline.py"
DASHBOARD_SCRIPT = BASE_DIR / "app_dashboard.py"

TASKS = {
    "Transcripción": {
        "script": BASE_DIR / "tasks" / "transcription_task.py",
        "task_type": "transcription",
        "difficulty": "low",
        "task_version": "1.0",
        "label": "Carga baja"
    },
    "Lectura comprensiva": {
        "script": BASE_DIR / "tasks" / "reading_task.py",
        "task_type": "reading",
        "difficulty": "medium",
        "task_version": "1.0",
        "label": "Carga media"
    },
    "N-Back": {
        "script": BASE_DIR / "tasks" / "nback_task.py",
        "task_type": "nback",
        "difficulty": "high",
        "task_version": "1.0",
        "label": "Carga alta"
    },
}

REPORT_GENERATOR = (
    BASE_DIR
    / "processing"
    / "report_generator.py"
)

class FenotipadoApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Fenotipado Digital - Prototipo")
        self.geometry("980x620")
        self.minsize(900, 580)

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.logger_process = None
        self.window_process = None
        self.task_process = None
        self.pipeline_process = None
        self.dashboard_process = None
        self.current_config = None

        self.participant_var = ctk.StringVar(value="")
        self.session_var = ctk.StringVar(value="")
        self.access_code_var = ctk.StringVar(value="")
        self.condition_var = ctk.StringVar(value="pilot")
        self.task_var = ctk.StringVar(value="Transcripción")

        self.current_participant_id = None
        self.privacy_accepted = False

        # Despliegue híbrido
        self.server_next_session = None
        self.session_started_at = None
        self.forms_status = None  # {"inicial": bool, "final": bool} según el servidor
        self._sync_running = False

        self.build_ui()

        self.after(
            300,
            self.show_privacy_notice
        )

        # Reenviar sesiones que quedaron pendientes en usos anteriores.
        self.after(
            2000,
            self.sync_pending_in_background
        )

    def set_capturing(self, capturing):
        """Evita iniciar dos pruebas a la vez y habilita Detener captura."""

        if capturing:
            self.start_button.configure(state="disabled", text="● Prueba en curso…")
        else:
            self.start_button.configure(state="normal")
            self.update_start_button()

        stop_button = getattr(self, "stop_button", None)
        if stop_button is not None:
            stop_button.configure(state="normal" if capturing else "disabled")

    def update_start_button(self):
        if not hasattr(self, "start_button"):
            return

        if not self.counterbalanced() or not self.current_participant_id:
            self.start_button.configure(text="▶ Iniciar prueba", state="normal")
            return

        task_name, number = self.assigned_task()

        if task_name is None:
            self.start_button.configure(text="✓ Estudio completado", state="disabled")
        elif number:
            self.start_button.configure(
                text=f"▶ Iniciar prueba {number} de {SESSIONS_PER_PARTICIPANT}",
                state="normal",
            )
        else:
            self.start_button.configure(text="▶ Iniciar prueba", state="normal")

    def build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(self, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_rowconfigure(9, weight=1)

        main_area = ctk.CTkFrame(self, corner_radius=18)
        main_area.grid(row=0, column=1, sticky="nsew", padx=18, pady=18)
        main_area.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(
            sidebar,
            text="Fenotipado\nDigital",
            font=ctk.CTkFont(size=30, weight="bold"),
            justify="left"
        )
        title.grid(row=0, column=0, padx=28, pady=(30, 10), sticky="w")

        subtitle = ctk.CTkLabel(
            sidebar,
            text="Prototipo experimental\nteclado · mouse · ventanas",
            font=ctk.CTkFont(size=14),
            text_color="gray75",
            justify="left"
        )
        subtitle.grid(row=1, column=0, padx=28, pady=(0, 25), sticky="w")

        self.status_badge = ctk.CTkLabel(
            sidebar,
            text="● Estado: listo",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#4ade80"
        )
        self.status_badge.grid(row=2, column=0, padx=28, pady=(0, 20), sticky="w")

        self.start_button = ctk.CTkButton(
            sidebar,
            text="▶ Iniciar prueba",
            height=48,
            font=ctk.CTkFont(size=15, weight="bold"),
            command=self.start_session
        )
        self.start_button.grid(row=3, column=0, padx=28, pady=8, sticky="ew")

        if not self.participant_mode():
            # Solo se habilita mientras hay una prueba en curso.
            self.stop_button = ctk.CTkButton(
                sidebar,
                text="⏹ Detener captura (prueba en curso)",
                height=42,
                fg_color="#b91c1c",
                hover_color="#991b1b",
                state="disabled",
                command=self.stop_background_processes
            )
            self.stop_button.grid(row=4, column=0, padx=28, pady=8, sticky="ew")

            ctk.CTkButton(
                sidebar,
                text="🔄 Reprocesar última sesión",
                height=42,
                fg_color="#2563eb",
                hover_color="#1d4ed8",
                command=self.run_pipeline
            ).grid(row=5, column=0, padx=28, pady=8, sticky="ew")

        ctk.CTkButton(
            sidebar,
            text=(
                "📊 Ver mis resultados"
                if self.use_results_portal()
                else "Abrir dashboard manualmente"
            ),
            height=42,
            fg_color="#7c3aed",
            hover_color="#6d28d9",
            command=self.open_dashboard
        ).grid(row=6, column=0, padx=28, pady=8, sticky="ew")

        if not self.participant_mode():
            ctk. CTkButton(
                sidebar,
                text="📄 Exportar reporte Excel",
                height=42,
                fg_color="#0f766e",
                hover_color="#115e59",
                command=self.export_report
            ).grid(row=7, column=0, padx=28, pady=8, sticky="ew")

        self.arco_button = ctk.CTkButton(
            sidebar,
            text="🔐 Privacidad y mis datos",
            command=self.show_arco_window,
            height=55,
        )

        self.arco_button.grid(
            row=8,
            column=0,
            padx=28,
            pady=8,
            sticky="ew" 
        )

        ctk.CTkButton(
            sidebar,
            text="Salir",
            height=38,
            fg_color="gray30",
            hover_color="gray25",
            command=self.exit_app
        ).grid(row=10, column=0, padx=28, pady=(8, 28), sticky="ew")

        header = ctk.CTkLabel(
            main_area,
            text=(
                "Tu sesión"
                if self.participant_mode()
                else "Configuración experimental"
            ),
            font=ctk.CTkFont(size=26, weight="bold")
        )
        header.grid(row=0, column=0, padx=30, pady=(30, 8), sticky="w")

        desc = ctk.CTkLabel(
            main_area,
            text=(
                "Identifícate con tu código y realiza la tarea que te corresponde."
                if self.participant_mode()
                else "Define los datos de sesión y selecciona la tarea cognitiva a ejecutar."
            ),
            text_color="gray75",
            font=ctk.CTkFont(size=14)
        )
        desc.grid(row=1, column=0, padx=30, pady=(0, 20), sticky="w")

        form = ctk.CTkFrame(main_area, corner_radius=16)
        form.grid(row=2, column=0, padx=30, pady=10, sticky="ew")
        form.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            form,
            text="Código de acceso",
            font=ctk.CTkFont(size=14, weight="bold")
        ).grid(row=0, column=0, padx=20, pady=14, sticky="w")

        self.access_code_entry = ctk.CTkEntry(
            form,
            textvariable=self.access_code_var,
            height=36,
            placeholder_text="Ej. ABCD-2345"
        )

        self.access_code_entry.grid(
            row=0,
            column=1,
            padx=20,
            pady=14,
            sticky="ew"
        )

        participant_buttons = ctk.CTkFrame(
            form,
            fg_color="transparent"
        )

        participant_buttons.grid(
            row=1,
            column=0,
            columnspan=2,
            padx=20,
            pady=(0, 12),
            sticky="ew"
        )

        participant_buttons.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            participant_buttons,
            text="Ya participé anteriormente",
            command=self.login_existing_participant
        ).grid(
            row=0,
            column=0,
            padx=(0, 6),
            sticky="ew"
        )

        ctk.CTkButton(
            participant_buttons,
            text="Soy participante nuevo",
            fg_color="#0f766e",
            hover_color="#115e59",
            command=self.create_new_participant
        ).grid(
            row=0,
            column=1,
            padx=(6, 0),
            sticky="ew"
        )

        self.participant_info = ctk.CTkLabel(
            form,
            text="Participante no identificado",
            text_color="gray70"
        )

        self.participant_info.grid(
            row=2,
            column=0,
            columnspan=2,
            padx=20,
            pady=(0, 10),
            sticky="w"
        )

        # La condición experimental la fija el equipo de investigación.
        if not self.participant_mode():
            self.add_input(
                form,
                "Condición",
                self.condition_var,
                3
            )

        ctk.CTkLabel(
            form,
            text="Tarea cognitiva",
            font=ctk.CTkFont(size=14, weight="bold")
        ).grid(row=4, column=0, padx=20, pady=14, sticky="w")

        self.task_menu = ctk.CTkOptionMenu(
            form,
            values=list(TASKS.keys()),
            variable=self.task_var,
            command=lambda _: self.update_task_info()
        )
        self.task_menu.grid(row=4, column=1, padx=20, pady=14, sticky="ew")

        if self.counterbalanced():
            # En el protocolo la tarea la asigna la app, no el participante.
            self.task_menu.configure(state="disabled")

        self.task_info = ctk.CTkLabel(
            main_area,
            text="Tarea seleccionada: Transcripción · Carga baja",
            font=ctk.CTkFont(size=15),
            text_color="#93c5fd"
        )
        self.task_info.grid(row=3, column=0, padx=30, pady=(10, 5), sticky="w")

        if self.counterbalanced():
            self.task_info.configure(
                text="La tarea se asigna automáticamente al identificarte."
            )

        cards = ctk.CTkFrame(main_area, fg_color="transparent")
        cards.grid(row=4, column=0, padx=30, pady=20, sticky="ew")
        cards.grid_columnconfigure((0, 1, 2), weight=1)

        self.create_card(
            cards,
            0,
            "Captura",
            "Registra teclado, mouse y pausas mediante logger."
        )
        self.create_card(
            cards,
            1,
            "Ventanas",
            "Detecta cambios de ventana y posibles distractores."
        )
        self.create_card(
            cards,
            2,
            "Análisis",
            "Genera biomarcadores, IAD y comparación entre tareas."
        )

        note = ctk.CTkLabel(
            main_area,
            text=(
                (
                    "Cómo participar: da clic en \"Iniciar prueba\", "
                    "realiza la tarea y responde el cuestionario breve al "
                    "terminar. Durante la tarea no presiones Esc, F8, F9 ni F10."
                )
                if self.participant_mode()
                else (
                    "Flujo recomendado: Iniciar experimento → realizar tarea → detener captura "
                    "→ procesar datos → abrir dashboard. "
                    "Modo automático: usa 'Iniciar prueba'. "
                    "Los botones manuales permiten reprocesar datos o revisar el dashboard sin ejecutar una nueva tarea."
                )
            ),
            text_color="gray70",
            wraplength=600,
            justify="left"
        )
        note.grid(row=5, column=0, padx=30, pady=(10, 30), sticky="w")

    def add_input(self, parent, label, variable, row):
        ctk.CTkLabel(
            parent,
            text=label,
            font=ctk.CTkFont(size=14, weight="bold")
        ).grid(row=row, column=0, padx=20, pady=14, sticky="w")

        ctk.CTkEntry(
            parent,
            textvariable=variable,
            height=36
        ).grid(row=row, column=1, padx=20, pady=14, sticky="ew")

    def create_card(self, parent, col, title, text):
        card = ctk.CTkFrame(parent, corner_radius=14)
        card.grid(row=0, column=col, padx=8, sticky="nsew")

        ctk.CTkLabel(
            card,
            text=title,
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(anchor="w", padx=18, pady=(16, 6))

        body = ctk.CTkLabel(
            card,
            text=text,
            text_color="gray75",
            wraplength=180,
            justify="left",
            anchor="w"
        )
        body.pack(anchor="w", fill="x", padx=18, pady=(0, 18))

        # Ajustar el ancho de línea al tamaño real de la tarjeta para que
        # el texto no se corte cuando la ventana es angosta.
        card.bind(
            "<Configure>",
            lambda event, label=body: label.configure(
                wraplength=max(120, event.width - 40)
            )
        )


    def show_privacy_notice(self):

        privacy_path = (
            BASE_DIR
            / "privacy"
            / "privacy_notice.txt"
        )

        if privacy_path.exists():
            with open(
                privacy_path,
                "r",
                encoding="utf-8"
            ) as f:
                privacy_text = f.read()

        else:
            privacy_text = (
                "No se encontró el aviso de privacidad."
            )

        window = ctk.CTkToplevel(self)

        window.title(
            "Aviso de privacidad y consentimiento"
        )

        window.geometry("780x650")
        window.minsize(700, 550)

        # Mantener esta ventana encima de la principal
        window.transient(self)
        window.grab_set()

        title = ctk.CTkLabel(
            window,
            text="Aviso de privacidad",
            font=ctk.CTkFont(
                size=24,
                weight="bold"
            )
        )

        title.pack(
            pady=(20, 10)
        )

        subtitle = ctk.CTkLabel(
            window,
            text=(
                "Lee la información antes de participar."
            ),
            text_color="gray70"
        )

        subtitle.pack(
            pady=(0, 10)
        )

        textbox = ctk.CTkTextbox(
            window,
            wrap="word"
        )

        textbox.pack(
            fill="both",
            expand=True,
            padx=25,
            pady=10
        )

        textbox.insert(
            "1.0",
            privacy_text
        )

        textbox.configure(
            state="disabled"
        )

        consent_var = ctk.BooleanVar(
            value=False
        )

        checkbox = ctk.CTkCheckBox(
            window,
            text=(
                "He leído el aviso de privacidad y "
                "acepto participar voluntariamente."
            ),
            variable=consent_var
        )

        checkbox.pack(
            padx=25,
            pady=12,
            anchor="w"
        )

        def accept():

            if not consent_var.get():

                messagebox.showwarning(
                    "Consentimiento requerido",
                    (
                        "Debes marcar la casilla de aceptación "
                        "para continuar."
                    )
                )

                return

            self.privacy_accepted = True

            window.grab_release()
            window.destroy()

            messagebox.showinfo(
                "Consentimiento aceptado",
                (
                    "El aviso fue aceptado correctamente.\n\n"
                    "Ahora puedes identificarte como participante."
                )
            )

        def decline():

            self.privacy_accepted = False

            try:
                window.grab_release()
            except Exception:
                pass

            window.destroy()

            messagebox.showinfo(
                "Participación no iniciada",
                (
                    "No se realizará ninguna captura de datos "
                    "sin tu consentimiento.\n\n"
                    "La aplicación se cerrará."
                )
            )

            self.destroy()

        buttons = ctk.CTkFrame(
            window,
            fg_color="transparent"
        )

        buttons.pack(
            pady=(5, 20)
        )

        ctk.CTkButton(
            buttons,
            text="Aceptar y continuar",
            command=accept
        ).grid(
            row=0,
            column=0,
            padx=8
        )

        ctk.CTkButton(
            buttons,
            text="No acepto",
            fg_color="#b91c1c",
            hover_color="#991b1b",
            command=decline
        ).grid(
            row=0,
            column=1,
            padx=8
        )

        # Si cierra con la X, cuenta como no aceptar.
        window.protocol(
            "WM_DELETE_WINDOW",
            decline
        )

    def create_new_participant(self):
        try:
            client_config = load_client_config()

            try:
                # El servidor asigna ID y código: evita que dos equipos
                # distintos generen el mismo participant_id.
                remote = register_participant_remote()
                participant = save_participant_locally(
                    remote["participant_id"],
                    remote["access_code"],
                )
                self.server_next_session = remote.get("next_session_id")
                self.forms_status = {"inicial": False, "final": False}

            except ServerUnavailable as connection_error:
                if client_config.get("require_server_registration", True):
                    messagebox.showerror(
                        "Sin conexión con el servidor",
                        (
                            "No fue posible conectar con el servidor del "
                            "estudio para registrarte.\n\n"
                            "Verifica tu conexión a internet e inténtalo "
                            "de nuevo. Si el problema continúa, contacta "
                            "al equipo de investigación.\n\n"
                            f"Detalle:\n{connection_error}"
                        )
                    )
                    return

                # Modo sin servidor (solo desarrollo o pruebas aisladas).
                participant = create_participant()
                self.server_next_session = None

            except ServerRejected as rejected_error:
                messagebox.showerror(
                    "Registro no disponible",
                    f"El servidor rechazó el registro:\n{rejected_error}"
                )
                return

            self.current_participant_id = participant["participant_id"]

            access_code = participant["access_code"]

            self.access_code_var.set(access_code)

            self.refresh_participant_session_info()

            if self.privacy_accepted:
                register_consent(
                    participant_id=self.current_participant_id,
                    accepted=True
                )

            messagebox.showinfo(
                "Participante creado",
                (
                    "Tu registro fue creado correctamente.\n\n"
                    f"Código de acceso:\n{access_code}\n\n"
                    "Guarda este código. Lo necesitarás "
                    "para participar nuevamente."
                )
            )

            self.offer_initial_form()

        except Exception as e:
            messagebox.showerror(
                "Error",
                f"No fue posible crear el participante:\n{e}"
            )

    def refresh_participant_session_info(self):
        """
        Recalcula y muestra la próxima sesión disponible
        para el participante actualmente identificado.
        """

        if not self.current_participant_id:
            return

        next_session = self.next_session_id(
            self.current_participant_id
        )

        self.participant_var.set(
            self.current_participant_id
        )

        self.session_var.set(
            next_session
        )

        self.participant_info.configure(
            text=(
                f"Participante identificado: "
                f"{self.current_participant_id} · "
                f"Próxima sesión: {next_session}"
            ),
            text_color="#4ade80"
        )

        self.apply_task_assignment()

    # ---------------------------------------------------------
    # Protocolo intrasujetos (ver processing/study_protocol.py)
    # ---------------------------------------------------------

    def counterbalanced(self):
        return (
            load_client_config().get("task_assignment", "counterbalanced")
            == "counterbalanced"
        )

    def assigned_task(self):
        """
        (nombre de la tarea en TASKS, número de sesión) que le toca al
        participante actual, o (None, número) si ya completó las tres.
        """

        session_id = self.next_session_id(self.current_participant_id)

        try:
            number = session_number(session_id)
            task_type = task_for_session(self.current_participant_id, session_id)
        except ValueError:
            # Identificador con formato antiguo: se deja elegir la tarea.
            self.task_menu.configure(state="normal")
            return self.task_var.get(), 0

        if task_type is None:
            return None, number

        task_name = next(
            name for name, info in TASKS.items()
            if info["task_type"] == task_type
        )

        return task_name, number

    def apply_task_assignment(self):
        if not self.counterbalanced() or not self.current_participant_id:
            return

        task_name, number = self.assigned_task()

        if task_name is None:
            self.update_start_button()
            self.task_info.configure(
                text=(
                    "Completaste las "
                    f"{SESSIONS_PER_PARTICIPANT} tareas del estudio. ¡Gracias!"
                ),
                text_color="#4ade80"
            )
            return

        self.task_var.set(task_name)
        self.update_start_button()

        self.task_info.configure(
            text=(
                f"Tarea {number} de {SESSIONS_PER_PARTICIPANT}: "
                f"{task_name} · {TASKS[task_name]['label']}"
            ),
            text_color="#93c5fd"
        )

    def offer_form(self, config_key, title, message):
        """
        Ofrece abrir un formulario externo (Google/Microsoft Forms)
        configurado en client_config.json. En la URL, {participant_id}
        se reemplaza por el número del participante (prellenado).
        """

        url = load_client_config().get(config_key, "")

        if not url or not self.current_participant_id:
            return

        url = url.replace("{participant_id}", self.current_participant_id)

        if messagebox.askyesno(title, message):
            webbrowser.open(url)

    def refresh_forms_status(self):
        """Pregunta al servidor si ya llegaron los cuestionarios."""

        code = self.access_code_var.get().strip().upper()

        if not code:
            return

        try:
            remote = verify_participant_remote(code)
            if remote:
                self.forms_status = remote.get("forms") or self.forms_status
        except Exception:
            pass  # sin conexión: se conserva lo último conocido

    def form_received(self, kind):
        return bool(self.forms_status and self.forms_status.get(kind))

    def offer_initial_form(self):
        if self.form_received("inicial"):
            return

        self.offer_form(
            "pre_session_form_url",
            "Cuestionario inicial",
            (
                "Antes de empezar las tareas, responde el cuestionario "
                "inicial (unos 5 minutos).\n\n"
                f"Tu número de participante es {self.current_participant_id}. "
                "Escríbelo en el cuestionario; nunca escribas tu nombre.\n\n"
                "¿Abrir el cuestionario ahora?"
            )
        )

    def offer_final_form(self):
        self.refresh_forms_status()

        if self.form_received("final"):
            return

        self.offer_form(
            "post_study_form_url",
            "Cuestionario final",
            (
                f"Completaste las {SESSIONS_PER_PARTICIPANT} tareas del "
                "estudio. ¡Gracias!\n\n"
                "Para terminar, responde un último cuestionario breve sobre "
                "tu experiencia con la aplicación (unos 2 minutos).\n\n"
                f"Tu número de participante es {self.current_participant_id}.\n\n"
                "¿Abrir el cuestionario ahora?"
            )
        )

    def next_session_id(self, participant_id):
        """
        Siguiente sesión considerando el historial local y el del
        servidor (un participante remoto puede cambiar de equipo).
        """

        local_next = get_next_session_id(participant_id)

        candidates = [local_next]

        if self.server_next_session:
            candidates.append(self.server_next_session)

        return max(
            candidates,
            key=lambda sid: int(sid[1:]) if sid[1:].isdigit() else 0
        )

    def login_existing_participant(self):
        access_code = self.access_code_var.get().strip()

        if not access_code:
            messagebox.showwarning(
                "Código requerido",
                "Ingresa tu código de acceso."
            )
            return

        participant = None
        self.server_next_session = None

        try:
            remote = verify_participant_remote(access_code)

            if remote is not None:
                participant = save_participant_locally(
                    remote["participant_id"],
                    access_code,
                )
                self.server_next_session = remote.get("next_session_id")
                self.forms_status = remote.get("forms")

        except ServerUnavailable:
            # Sin conexión: se identifica con el registro local y la
            # sesión se sincroniza cuando vuelva la conexión.
            participant = find_participant_by_code(access_code)

        except ServerRejected as rejected_error:
            messagebox.showerror(
                "Servidor",
                f"No fue posible verificar el código:\n{rejected_error}"
            )
            return

        if participant is None:
            self.current_participant_id = None

            self.participant_info.configure(
                text="Código de acceso no encontrado.",
                text_color="#ef4444"
            )

            messagebox.showerror(
                "Código no encontrado",
                (
                    "No existe un participante registrado "
                    "con ese código."
                )
            )

            return

        self.current_participant_id = (
            participant["participant_id"]
        )

        next_session = self.next_session_id(
            self.current_participant_id
        )

        self.participant_var.set(
            self.current_participant_id
        )

        self.session_var.set(
            next_session
        )

        self.participant_info.configure(
            text=(
                f"Participante identificado: "
                f"{self.current_participant_id} · "
                f"Próxima sesión: {next_session}"
            ),
            text_color="#4ade80"
        )

        if self.privacy_accepted:
            register_consent(
                participant_id=self.current_participant_id,
                accepted=True
            )

        messagebox.showinfo(
            "Participante reconocido",
            (
                "Registro encontrado correctamente.\n\n"
                f"Participante: {self.current_participant_id}\n"
                f"Nueva sesión: {next_session}"
            )
        )

        self.apply_task_assignment()

        if next_session == "S001":
            self.offer_initial_form()

    def update_task_info(self):
        task_name = self.task_var.get()
        info = TASKS[task_name]
        self.task_info.configure(
            text=f"Tarea seleccionada: {task_name} · {info['label']}"
        )

    def save_config(self):
        if self.current_participant_id is None:
            raise ValueError(
                "Primero debes identificarte como "
                "participante nuevo o recurrente."
            )

        task_name = self.task_var.get()
        info = TASKS[task_name]

        participant_id = self.current_participant_id

        session_id = self.next_session_id(
            participant_id
        )

        nback_form = "" 

        if info["task_type"] == "nback":
            nback_form = get_next_nback_form(
                participant_id
            )

        config = {
            "participant_id": participant_id,
            "session_id": session_id,
            "task_type": info["task_type"],
            "task_version": info["task_version"],
            "task_difficulty": info["difficulty"],
            "condition": (
                self.condition_var.get().strip()
                or "pilot"
            ),
            "study_phase": STUDY_PHASE,
            "nback_form": nback_form,
            "access_code": self.access_code_var.get().strip().upper(),
        }

        self.participant_var.set(
            participant_id
        )

        self.session_var.set(
            session_id
        )

        CONFIG_PATH.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with open(
            CONFIG_PATH,
            "w",
            encoding="utf-8"
        ) as f:
            json.dump(
                config,
                f,
                indent=4,
                ensure_ascii=False
            )

        return config

    def show_arco_window(self):

        if self.current_participant_id is None:
            messagebox.showwarning(
                "Participante no identificado",
                (
                    "Primero debes identificarte con tu código "
                    "de acceso para gestionar tus datos."
                )
            ) 
            return

        participant_id = self.current_participant_id

        window = ctk.CTkToplevel(self)
        window.title("Privacidad y mis datos")
        window.geometry("720x650")
        window.minsize(650, 580)

        window.transient(self)
        window.grab_set()

        title = ctk.CTkLabel(
            window,
            text="Privacidad y mis datos",
            font=ctk.CTkFont(
                size=24,
                weight="bold"
            )
        )
        title.pack(pady=(20, 5))

        subtitle = ctk.CTkLabel(
            window,
            text=(
                f"Participante: {participant_id}\n"
                "Puedes ejercer tus derechos sobre los datos "
                "registrados durante el estudio."
            ),
            justify="center",
            text_color="gray70"
        )
        subtitle.pack(
            padx=25,
            pady=(0, 15)
        )

        # --------------------------------------------------------
        # DESCRIPCIÓN DE LOS DERECHOS
        # --------------------------------------------------------

        rights_frame = ctk.CTkFrame(window)
        rights_frame.pack(
            fill="x",
            padx=25,
            pady=10
        )

        ctk.CTkLabel(
            rights_frame,
            text="Derecho que deseas ejercer",
            font=ctk.CTkFont(
                size=17,
                weight="bold"
            )
        ).pack(
            anchor="w",
            padx=20,
            pady=(15, 5)
        )

        right_var = ctk.StringVar(
            value="Acceso"
        )

        right_menu = ctk.CTkOptionMenu(
            rights_frame,
            variable=right_var,
            values=[
                "Acceso",
                "Rectificación",
                "Cancelación",
                "Oposición",
            ]
        )

        right_menu.pack(
            fill="x",
            padx=20,
            pady=(5, 10)
        )

        description_label = ctk.CTkLabel(
            rights_frame,
            text="",
            justify="left",
            wraplength=610,
            text_color="gray70"
        )

        description_label.pack(
            fill="x",
            padx=20,
            pady=(0, 15)
        )

        descriptions = {
            "Acceso": (
                "Solicita conocer los datos personales y "
                "experimentales asociados con tu participación."
            ),
            "Rectificación": (
                "Solicita la corrección de información que "
                "consideres incorrecta o desactualizada."
            ),
            "Cancelación": (
                "Solicita la cancelación de los datos asociados "
                "con tu participación. La solicitud será revisada "
                "antes de realizar cualquier modificación."
            ),
            "Oposición": (
                "Permite manifestar tu oposición al tratamiento "
                "de tus datos en los términos aplicables al estudio."
            ),
        }

        def update_description(choice):
            description_label.configure(
                text=descriptions.get(
                    choice,
                    ""
                )
            )

        right_menu.configure(
            command=update_description
        )

        update_description(
            right_var.get()
        )

        # --------------------------------------------------------
        # NOTAS
        # --------------------------------------------------------

        ctk.CTkLabel(
            window,
            text="Comentarios o detalles adicionales (opcional)",
            font=ctk.CTkFont(
                weight="bold"
            )
        ).pack(
            anchor="w",
            padx=30,
            pady=(10, 5)
        )

        notes_box = ctk.CTkTextbox(
            window,
            height=90
        )

        notes_box.pack(
            fill="x",
            padx=25,
            pady=(0, 15)
        )

        # --------------------------------------------------------
        #  REGISTRAR SOLICITUD
        # --------------------------------------------------------

        def submit_request():

            selected = right_var.get()

            mapping = {
                "Acceso": "acceso",
                "Rectificación": "rectificacion",
                "Cancelación": "cancelacion",
                "Oposición": "oposicion",
            }

            right_type = mapping[selected]

            # Cancelación y oposición requieren confirmación adicional.
            if right_type in {
                "cancelacion",
                "oposicion",
            }:
                confirmed = messagebox.askyesno(
                    "Confirmar solicitud",
                    (
                        f"Vas a registrar una solicitud de "
                        f"{selected.upper()}.\n\n"
                        "La solicitud será registrada para revisión. "
                        "Esta acción NO eliminará ni modificará "
                        "automáticamente tus datos.\n\n"
                        "¿Deseas continuar?"
                    )
                )

                if not confirmed:
                    return

            notes = notes_box.get(
                "1.0",
                "end"
            ).strip()

            try:

                request = register_arco_request(
                    participant_id=participant_id,
                    right_type=right_type,
                    notes=notes,
                )

                # Enviar al servidor para que llegue al equipo de
                # investigación también en participación remota.
                try:
                    delivered = send_arco_request(
                        request,
                        self.access_code_var.get().strip().upper(),
                    )
                except Exception as send_error:
                    print("[ARCO] No se pudo enviar al servidor:", send_error)
                    delivered = False

                delivery_text = (
                    "La solicitud ya llegó al equipo de investigación."
                    if delivered
                    else (
                        "Se enviará al equipo de investigación en cuanto "
                        "haya conexión. Si es urgente, escribe también a "
                        "al243865@edu.uaa.mx con tu número de participante."
                    )
                )

                messagebox.showinfo(
                    "Solicitud registrada",
                    (
                        "Tu solicitud fue registrada correctamente.\n\n"
                        f"Folio: {request['request_id']}\n"
                        f"Derecho: {selected}\n"
                        f"Estado: {request['status']}\n\n"
                        f"{delivery_text}\n\n"
                        "Conserva el folio para futuras consultas."
                    )
                )

                refresh_requests()

                notes_box.delete(
                    "1.0",
                    "end"
                )

            except Exception as e:
                messagebox.showerror(
                    "Error",
                    (
                        "No fue posible registrar la solicitud.\n\n"
                        f"{e}"
                    )
                )

        ctk.CTkButton(
            window,
            text="Registrar solicitud",
            command=submit_request
        ).pack(
            pady=(0, 15)
        )

        # --------------------------------------------------------
        # SOLICITUDES DEL PARTICIPANTE
        # --------------------------------------------------------

        ctk.CTkLabel(
            window,
            text="Mis solicitudes",
            font=ctk.CTkFont(
                size=17,
                weight="bold"
            )
        ).pack(
            anchor="w",
            padx=30,
            pady=(5, 5)
        )

        requests_box = ctk.CTkTextbox(
            window,
            height=130
        )

        requests_box.pack(
            fill="both",
            expand=True,
            padx=25,
            pady=(0, 15)
        )

        def refresh_requests():

            requests = participant_requests(
                participant_id
            )

            requests_box.configure(
                state="normal"
            )

            requests_box.delete(
                "1.0",
                "end"
            )

            if not requests:

                requests_box.insert(
                    "end",
                    "No hay solicitudes registradas."
                )

            else:

                status_names = {
                    "received": "Recibida",
                    "under_review": "En revisión",
                    "resolved": "Resuelta",
                    "rejected": "No procedente",
                }

                for request in reversed(requests):

                    status = status_names.get(
                        request.get("status", ""),
                        request.get("status", "")
                    )

                    requests_box.insert(
                        "end",
                        (
                            f"{request.get('request_id', '')}  |  "
                            f"{request.get('right_type', '').capitalize()}  |  "
                            f"{status}\n"
                            f"Fecha: {request.get('requested_at', '')}\n"
                            "----------------------------------------\n"
                        )
                    )

            requests_box.configure(
                state="disabled"
            )

        refresh_requests()

        ctk.CTkButton(
            window,
            text="Cerrar",
            fg_color="gray40",
            command=window.destroy
        ).pack(
            pady=(0, 20)
        )


    def set_status(self, text, color="#4ade80"):
        self.status_badge.configure(text=f"● Estado: {text}", text_color=color)

    def start_session(self):

        if self.counterbalanced() and self.current_participant_id:
            task_name, number = self.assigned_task()

            if task_name is None:
                messagebox.showinfo(
                    "Estudio completado",
                    (
                        f"Ya completaste las {SESSIONS_PER_PARTICIPANT} "
                        "tareas del estudio. ¡Gracias por participar!"
                    )
                )
                return

            self.task_var.set(task_name)

            if number == 1 and load_client_config().get("pre_session_form_url"):
                self.refresh_forms_status()

                if not self.form_received("inicial"):
                    self.offer_initial_form()

        if not self.privacy_accepted:
            messagebox.showwarning(
                "Consentimiento requerido",
                (
                    "Debes aceptar el aviso de privacidad "
                    "antes de iniciar el experimento."
                )
            )

            self.show_privacy_notice()

            return

        # Verificar si el participante tiene
        # una oposición ARCO activa
        if (
            self.current_participant_id
            and has_active_opposition(
                self.current_participant_id
            )
        ):

            messagebox.showwarning(
                "Oposición activa",
                (
                    "Este participante tiene una solicitud de "
                    "oposición resuelta.\n\n"
                    "No pueden iniciarse nuevas sesiones de captura "
                    "ni nuevos tratamientos experimentales asociados "
                    "con su participación.\n\n"
                    "Los datos previamente registrados no han sido "
                    "eliminados por esta acción."
                )
            )

            self.set_status(
                "Oposición activa: nueva captura bloqueada",
                "#f59e0b"
            )

            return
        
        try:
            self.current_config = self.save_config()

            task_script = TASKS[self.task_var.get()]["script"]

            self.session_started_at = time.time()

            self.logger_process = subprocess.Popen(
                python_command(LOGGER_SCRIPT),
                cwd=BASE_DIR,
                **subprocess_flags()
            )

            self.window_process = subprocess.Popen(
                python_command(WINDOW_TRACKER_SCRIPT),
                cwd=BASE_DIR,
                **subprocess_flags()
            )

            self.task_process = subprocess.Popen(
                python_command(task_script),
                cwd=BASE_DIR,
                **subprocess_flags()
            )

            self.after(
                1000,
                self.monitor_task_completion
            )

            self.set_status("prueba en curso", "#22c55e")
            self.set_capturing(True)

            messagebox.showinfo(
                "Prueba iniciada",
                (
                    f"Participante: {self.current_participant_id}\n"
                    f"Tarea: {self.task_var.get()}\n\n"
                    "Se abrirá la ventana de la tarea. Lee las instrucciones "
                    "y, cuando estés listo, da clic en \"Iniciar tarea\".\n\n"
                    "Recuerda: no presiones Esc, F8, F9 ni F10."
                )
            )

        except Exception as e:
            self.set_status("error", "#ef4444")
            messagebox.showerror("Error", f"No se pudo iniciar la sesión:\n{e}")

    def monitor_task_completion(self):

        if self.task_process is None:
            return
        
        if self.task_process.poll() is None:

            self.after(
                1000,
                self.monitor_task_completion
            )

            return

        self.set_status(
            "procesando resultados",
            "#38bdf8"
        )

        self.stop_capture_only()

        # Tarea cancelada o interrumpida: no cuenta como sesión.
        if self.current_config and not task_completed(
            self.current_config["task_type"],
            self.current_config["session_id"],
            self.session_started_at,
        ):
            self.handle_incomplete_task()
            return

        # NASA-TLX: carga percibida de la tarea que acaba de terminar.
        if self.current_config and load_client_config().get("nasa_tlx", True):
            try:
                task_label = next(
                    name for name, info in TASKS.items()
                    if info["task_type"] == self.current_config["task_type"]
                )

                self.set_status("cuestionario de la tarea", "#38bdf8")

                scores = ask_nasa_tlx(self, task_label)

                save_tlx(
                    self.current_config["participant_id"],
                    self.current_config["session_id"],
                    self.current_config["task_type"],
                    scores,
                )

            except Exception as tlx_error:
                print("[NASA-TLX] No se pudo registrar:", tlx_error)

            self.set_status("procesando resultados", "#38bdf8")

        try:

            subprocess.run(
                python_command(PIPELINE_SCRIPT),
                cwd=BASE_DIR,
                check=True,
                **subprocess_flags()
            )

            self.set_status(
                "experimento completado",
                "#4ade80"
            )

            if self.current_config:
                register_session(
                    participant_id=self.current_config["participant_id"],
                    session_id=self.current_config["session_id"],
                    task_type=self.current_config["task_type"],
                    task_difficulty=self.current_config["task_difficulty"],
                    condition=self.current_config["condition"],
                    study_phase=self.current_config.get(
                        "study_phase",
                        "prepilot"
                    ),
                    nback_form=self.current_config.get("nback_form", ""),
                )

                # --------------------------------------------------
                # Sincronización con el servidor
                # --------------------------------------------------

                try:
                    server_response = send_session_summary(
                        participant_id=self.current_config["participant_id"],
                        session_id=self.current_config["session_id"],
                        task_type=self.current_config["task_type"],
                        access_code=self.current_config.get("access_code", ""),
                        session_started_at=self.session_started_at,
                    )

                    print(
                        "[SERVER] Sesión sincronizada:",
                        server_response
                    )

                    # La sesión ya existe en el servidor: la siguiente
                    # se calcula a partir de ella.
                    self.server_next_session = None

                    self.sync_pending_in_background()

                except ServerUnavailable as server_error:
                    print(
                        "[SERVER] Servidor no disponible; sesión en cola:",
                        server_error
                    )

                    messagebox.showwarning(
                        "Sincronización pendiente",
                        (
                            "La sesión fue procesada y guardada "
                            "correctamente en este equipo.\n\n"
                            "No fue posible enviarla al servidor en este "
                            "momento. Quedó en cola y se enviará "
                            "automáticamente la próxima vez que abras "
                            "la aplicación con conexión.\n\n"
                            "Los datos locales no se han perdido."
                        )
                    )

                except Exception as server_error:
                    print(
                        "[SERVER] No fue posible sincronizar la sesión:",
                        server_error
                    )

                    messagebox.showwarning(
                        "Sesión no sincronizada",
                        (
                            "La sesión fue procesada y guardada "
                            "correctamente en este equipo, pero el "
                            "servidor no la aceptó.\n\n"
                            "Avisa al equipo de investigación.\n\n"
                            f"Detalle:\n{server_error}"
                        )
                    )

                self.refresh_participant_session_info()

                try:
                    backup_path = create_backup()

                    backup_ok = verify_backup(
                        backup_path
                    )

                    if backup_ok:

                        cleanup_old_backups(
                            max_backups=MAX_BACKUPS,
                            delete=True
                        )

                    else:

                        messagebox.showwarning(
                            "Advertencia de respaldo",
                            (
                                "La sesión se registró correctamente, "
                                "pero el respaldo automático presentó "
                                "inconsistencias.\n\n"
                                "Por seguridad, no se realizó ninguna "
                                "limpieza de respaldos anteriores.\n\n"
                                f"Ruta:\n{backup_path}"
                            )
                        )

                except Exception as backup_error:
                    messagebox.showwarning(
                        "Advertencia de respaldo",
                        (
                            "La sesión se registró correctamente, "
                            "pero no fue posible crear el respaldo automático.\n\n"
                            f"Detalle:\n{backup_error}"
                        )
                    )

            abrir = messagebox.askyesno(
                "Experimento completado",
                (
                    "La tarea terminó correctamente.\n\n"
                    "Los datos fueron procesados automáticamente.\n\n"
                    + (
                        "¿Quieres ver tus resultados ahora?"
                        if self.use_results_portal()
                        else "¿Quieres abrir el dashboard ahora?"
                    )
                )
            )

            if abrir:
                self.open_dashboard()

            if self.counterbalanced() and self.current_participant_id:
                task_name, _ = self.assigned_task()

                if task_name is None:
                    self.offer_final_form()

        except Exception as e:

            messagebox.showerror(
                "Error",
                f"No se pudo ejecutar el pipeline:\n{e}"
            )

        finally:
            # Hasta aquí (cuestionario y procesamiento) no se puede
            # iniciar otra prueba.
            self.set_capturing(False)

    def handle_incomplete_task(self):
        """
        La tarea terminó sin generar resultados (Cancelar, ventana
        cerrada o interrupción). No se registra la sesión, el protocolo
        no avanza y los registros crudos del intento se apartan.
        """

        try:
            set_aside_raw_files(self.session_started_at)
            record_incomplete_attempt(
                self.current_config["participant_id"],
                self.current_config["session_id"],
                self.current_config["task_type"],
                self.session_started_at,
            )
        except Exception as error:
            print("[TAREA] No se pudo registrar el intento incompleto:", error)

        self.set_status("tarea no completada", "#f59e0b")
        self.set_capturing(False)

        messagebox.showwarning(
            "Tarea no completada",
            (
                "La tarea se cerró antes de terminar, así que esta sesión "
                "no se guardó.\n\n"
                "Cuando estés listo, da clic en \"Iniciar prueba\" "
                "para repetir la misma tarea desde el inicio."
            )
        )

        self.refresh_participant_session_info()

    def sync_pending_in_background(self):
        """
        Reenvía en segundo plano las sesiones en cola, sin congelar
        la interfaz.
        """

        if self._sync_running or pending_count() == 0:
            return

        self._sync_running = True

        def worker():
            try:
                result = flush_pending_sync()
                print("[SERVER] Cola de sincronización:", result)
            except Exception as error:
                print("[SERVER] Error al reenviar la cola:", error)
            finally:
                self._sync_running = False

        threading.Thread(target=worker, daemon=True).start()

    def stop_capture_only(self):

        # La captura terminó, pero falta el cuestionario y el
        # procesamiento: el botón de inicio sigue bloqueado.
        stop_button = getattr(self, "stop_button", None)
        if stop_button is not None:
            stop_button.configure(state="disabled")

        if hasattr(self, "start_button"):
            self.start_button.configure(state="disabled", text="… Procesando")

        for proc in [
            self.logger_process,
            self.window_process
        ]:

            if proc is not None:

                if proc.poll() is None:
                    proc.terminate()                


    def stop_background_processes(self):
        stopped = []

        for name, proc in [
            ("logger", self.logger_process),
            ("window tracker", self.window_process),
        ]:
            if proc is not None and proc.poll() is None:
                proc.terminate()
                stopped.append(name)

        self.set_capturing(False)
        self.set_status("captura detenida", "#f59e0b")

        if stopped:
            messagebox.showinfo("Procesos detenidos", "Se detuvieron: " + ", ".join(stopped))
        else:
            messagebox.showinfo("Procesos detenidos", "No había procesos activos.")

    def run_pipeline(self):
        try:
            self.pipeline_process = subprocess.Popen(
                python_command(PIPELINE_SCRIPT),
                cwd=BASE_DIR,
                **subprocess_flags()
            )

            self.set_status("procesando datos", "#38bdf8")

            messagebox.showinfo(
                "Reprocesar última sesión",
                (
                    "Se están recalculando las métricas (features de 10 s, "
                    "ventanas y resumen) de la sesión más reciente a partir "
                    "de sus registros crudos.\n\n"
                    "Úsalo solo si cambiaste el código del procesamiento o si "
                    "el procesamiento automático falló. No envía nada al servidor."
                )
            )

        except Exception as e:
            self.set_status("error", "#ef4444")
            messagebox.showerror("Error", f"No se pudo ejecutar el pipeline:\n{e}")

    def participant_mode(self):
        """
        Interfaz para participantes: en el .exe (o con
        "participant_mode": true en client_config.json) se ocultan las
        herramientas del equipo de investigación.
        """

        return is_frozen() or load_client_config().get("participant_mode", False)

    def use_results_portal(self):
        """
        En el .exe de participantes los resultados se consultan en el
        portal web del servidor (Streamlit no se incluye en el paquete).
        """

        return (
            is_frozen()
            or self.participant_mode()
            or load_client_config().get("results_portal", False)
        )

    def open_dashboard(self):
        if self.use_results_portal():
            portal_url = f"{load_client_config()['server_url']}/portal"

            webbrowser.open(portal_url)

            self.set_status("resultados abiertos en el navegador", "#a78bfa")

            return

        try:
            self.dashboard_process = subprocess.Popen(
                [sys.executable, "-m", "streamlit", "run", str(DASHBOARD_SCRIPT)],
                cwd=BASE_DIR
            )

            self.set_status("dashboard abierto", "#a78bfa")

            messagebox.showinfo(
                "Dashboard",
                "El dashboard se abrirá en el navegador."
            )

        except Exception as e:
            self.set_status("error", "#ef4444")
            messagebox.showerror("Error", f"No se pudo abrir el dashboard:\n{e}")    

    def export_report(self):

        try:

            subprocess.run(
                python_command(REPORT_GENERATOR),
                cwd=BASE_DIR,
                check=True,
                **subprocess_flags()
            )

            reports_dir = BASE_DIR / "data" / "processed" / "reports"
            reports = sorted(
                reports_dir.glob("*.xlsx"),
                key=lambda path: path.stat().st_mtime,
            ) if reports_dir.exists() else []

            if not reports:
                messagebox.showwarning(
                    "Reporte",
                    "No se encontró el reporte generado."
                )
                return

            latest = reports[-1]

            open_folder = messagebox.askyesno(
                "Reporte generado",
                (
                    "Se generó el reporte Excel de la última sesión:\n\n"
                    f"{latest.name}\n\n"
                    f"Carpeta:\n{reports_dir}\n\n"
                    "¿Abrir la carpeta?"
                )
            )

            if open_folder:
                try:
                    os.startfile(reports_dir)  # Windows
                except AttributeError:
                    webbrowser.open(reports_dir.as_uri())

        except Exception as e:

            messagebox.showerror(
                "Error",
                str(e)
            )

    def exit_app(self):
        self.stop_capture_only()
        self.destroy()
        

def main():
    app = FenotipadoApp()
    app.mainloop()


if __name__ == "__main__":
    main()