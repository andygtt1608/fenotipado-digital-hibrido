# -*- mode: python ; coding: utf-8 -*-
"""
Especificación de PyInstaller para la app de escritorio.

No se usa directamente: ejecuta
    python scripts/build_exe.py --modalidad remoto --server-url https://...
que genera la configuración del equipo y llama a PyInstaller con este archivo.
"""

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules


ROOT = Path(SPECPATH)
BUILD_CONFIG = os.environ.get("FENO_BUILD_CONFIG")

if not BUILD_CONFIG or not Path(BUILD_CONFIG).exists():
    raise SystemExit(
        "Falta la configuración del equipo. Compila con scripts/build_exe.py."
    )

if Path(BUILD_CONFIG).name != "client_config.json":
    raise SystemExit("La configuración debe llamarse client_config.json.")


def project_modules(package: str) -> list[str]:
    return [
        f"{package}.{path.stem}"
        for path in sorted((ROOT / package).glob("*.py"))
        if path.stem != "__init__"
    ]


# Los scripts auxiliares (logger, tareas, pipeline) se ejecutan desde su
# código fuente con --run-script, así que se copian como archivos. Además se
# listan como hiddenimports para que PyInstaller incluya TODAS las
# bibliotecas que usan (pynput, win32gui, pandas, etc.).
datas = [
    (str(ROOT / "logger" / "*.py"), "logger"),
    (str(ROOT / "tasks" / "*.py"), "tasks"),
    (str(ROOT / "processing" / "*.py"), "processing"),
    (str(ROOT / "run_pipeline.py"), "."),
    (str(ROOT / "privacy" / "privacy_notice.txt"), "privacy"),
    (BUILD_CONFIG, "config"),
]
datas += collect_data_files("customtkinter")

hiddenimports = (
    project_modules("processing")
    + project_modules("logger")
    + project_modules("tasks")
    + ["run_pipeline"]
    + collect_submodules("pynput")
    + [
        "psutil",
        "win32gui",
        "win32process",
        "win32api",
        "win32con",
        "pywintypes",
        "pandas",
        "openpyxl",
        "requests",
        "tkinter",
        "tkinter.messagebox",
    ]
)

excludes = [
    # Solo se usan en el servidor o en el panel del investigador.
    "server",
    "streamlit",
    "plotly",
    "fastapi",
    "uvicorn",
    "sklearn",
    "scipy",
    "matplotlib",
    "IPython",
    "jupyter",
    "pytest",
]


a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FenotipadoDigital",
    debug=False,
    strip=False,
    upx=False,            # UPX aumenta las alertas de antivirus
    console=False,        # sin ventana de consola
    contents_directory=".",  # data/ y config/ quedan junto al .exe
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="FenotipadoDigital",
)
