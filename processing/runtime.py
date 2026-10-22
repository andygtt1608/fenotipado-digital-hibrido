"""
Soporte para ejecutar la app como .exe (PyInstaller) o como Python normal.

Problema que resuelve: la app lanza el logger, el rastreador de
ventanas, las tareas y el pipeline como procesos separados con
[sys.executable, "script.py"]. Dentro de un .exe, sys.executable es
el propio FenotipadoDigital.exe, que no sabe ejecutar archivos .py.

Solución: en modo empaquetado se lanza
    FenotipadoDigital.exe --run-script logger/logger_v2.py [args]
y main.py, al arrancar, detecta --run-script y ejecuta ese script
(incluido en el paquete) en lugar de abrir la ventana principal.
"""

from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path


RUN_SCRIPT_FLAG = "--run-script"

BASE_DIR = Path(__file__).resolve().parent.parent


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def python_command(script_path: Path | str, *args: str) -> list[str]:
    """Comando para ejecutar un script del proyecto como proceso aparte."""

    script_path = Path(script_path)

    if is_frozen():
        try:
            relative = script_path.resolve().relative_to(BASE_DIR)
        except ValueError:
            relative = script_path
        return [sys.executable, RUN_SCRIPT_FLAG, relative.as_posix(), *map(str, args)]

    return [sys.executable, str(script_path), *map(str, args)]


def subprocess_flags() -> dict:
    """
    En el .exe (sin consola) evita que cada proceso hijo abra una
    ventana negra de consola en Windows.
    """

    if is_frozen() and os.name == "nt":
        import subprocess
        return {"creationflags": subprocess.CREATE_NO_WINDOW}

    return {}


def _redirect_output(name: str) -> None:
    """
    Un .exe sin consola no tiene stdout/stderr. Se redirigen a
    data/logs/ para que print() funcione y para poder diagnosticar
    problemas en equipos de participantes.
    """

    if not is_frozen():
        return

    logs_dir = BASE_DIR / "data" / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    log_file = open(
        logs_dir / f"{name}.log",
        "a",
        encoding="utf-8",
        errors="replace",
        buffering=1,
    )

    sys.stdout = log_file
    sys.stderr = log_file


def dispatch_if_requested() -> None:
    """
    Si el proceso fue lanzado con --run-script, ejecuta el script
    pedido y termina. Debe llamarse al inicio de main.py, antes de
    crear la ventana principal.
    """

    if RUN_SCRIPT_FLAG not in sys.argv:
        _redirect_output("app")
        return

    index = sys.argv.index(RUN_SCRIPT_FLAG)

    try:
        relative = sys.argv[index + 1]
    except IndexError:
        raise SystemExit("Falta la ruta del script después de --run-script")

    script = (BASE_DIR / relative).resolve()

    # Solo se permiten scripts dentro del paquete de la app.
    if BASE_DIR.resolve() not in script.parents or script.suffix != ".py":
        raise SystemExit(f"Script no permitido: {relative}")

    if not script.exists():
        raise SystemExit(f"No se encontró el script: {script}")

    _redirect_output(script.stem)

    print(f"--- {script.stem} ---", flush=True)

    os.chdir(BASE_DIR)

    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))

    sys.argv = [str(script), *sys.argv[index + 2:]]

    exit_code = 0

    try:
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as stop:
        exit_code = stop.code if isinstance(stop.code, int) else (0 if stop.code is None else 1)
    finally:
        try:
            sys.stdout.flush()
        except Exception:
            pass

    raise SystemExit(exit_code)
