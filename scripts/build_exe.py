"""
Compila la app de escritorio como .exe para distribuirla a participantes.

Se ejecuta en TU PC (Windows), desde la raíz del proyecto:

    pip install -r requirements-client.txt -r requirements-build.txt
    python scripts/build_exe.py --modalidad remoto --server-url https://andy-pc.tu-red.ts.net
    python scripts/build_exe.py --modalidad laboratorio --server-url https://andy-pc.tu-red.ts.net

La clave de dispositivo se toma de server/.env según la modalidad
(o pásala con --device-key). Resultado:

    dist/FenotipadoDigital_remoto.zip
    dist/FenotipadoDigital_laboratorio.zip

Cada zip contiene una carpeta lista para copiar y abrir con doble clic.
No incluye tus datos, tu base del servidor ni server/.env.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlparse


BASE_DIR = Path(__file__).resolve().parent.parent
SPEC = BASE_DIR / "FenotipadoDigital.spec"
ENV_PATH = BASE_DIR / "server" / ".env"
APP_NAME = "FenotipadoDigital"

# Nada de esto debe terminar dentro de un paquete para participantes.
FORBIDDEN = [".env", "fenotipado_server.db", "participant_registry.csv", "session_config.json"]


PARTICIPANT_README = """FENOTIPADO DIGITAL - Instrucciones para participantes
=====================================================

1. Descomprime este archivo en una carpeta de tu elección
   (por ejemplo, Documentos). No lo ejecutes desde dentro del .zip.

2. Abre la carpeta FenotipadoDigital y da doble clic en
   FenotipadoDigital.exe

3. Si Windows muestra "Windows protegió tu PC":
   da clic en "Más información" y luego en "Ejecutar de todos modos".
   Aparece porque la aplicación es un prototipo de investigación sin
   firma comercial y registra la actividad de teclado y mouse durante
   la tarea (no guarda el texto que escribes).

4. Lee y acepta el aviso de privacidad, regístrate y GUARDA tu código
   de acceso. Lo necesitarás para volver a participar y para ver tus
   resultados.

5. Necesitas conexión a internet para registrarte. Si se pierde la
   conexión durante una sesión, los datos se guardan en tu equipo y se
   envían solos la próxima vez que abras la aplicación.

6. Durante la tarea NO presiones Esc, F8, F9 ni F10, no uses el botón
   "Cancelar" y no cierres la aplicación: eso interrumpe el registro.

7. No borres la carpeta hasta que el equipo de investigación te avise
   que el estudio terminó.

Consulta el Manual del participante para ver todos los pasos.

Para ver tus resultados usa el botón "Ver mis resultados" en la
aplicación. Ante cualquier duda, contacta al equipo de investigación.
"""


def device_key_from_env(label: str) -> str | None:
    if not ENV_PATH.exists():
        return None

    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("FENO_DEVICE_KEYS="):
            raw = line.split("=", 1)[1].strip().strip('"').strip("'")
            for item in raw.split(","):
                if ":" in item:
                    item_label, key = item.split(":", 1)
                    if item_label.strip() == label:
                        return key.strip()
    return None


def validate_url(url: str) -> str:
    url = url.rstrip("/")
    parsed = urlparse(url)

    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise SystemExit(f"URL inválida: {url}")

    local = parsed.hostname in {"127.0.0.1", "localhost"}

    if parsed.scheme != "https" and not local:
        raise SystemExit(
            "La URL del servidor debe usar https:// (la del túnel). "
            "http:// solo se permite para 127.0.0.1 en pruebas."
        )

    if local:
        print("AVISO: compilando con 127.0.0.1; este .exe solo funcionará en tu propia PC.\n")

    return url


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Compila la app de escritorio (.exe)")
    parser.add_argument("--modalidad", required=True, choices=["laboratorio", "remoto"])
    parser.add_argument("--server-url", required=True, help="URL pública del servidor (túnel)")
    parser.add_argument("--device-key", default="", help="Por defecto se toma de server/.env")
    parser.add_argument(
        "--formulario-inicial",
        default="",
        help=(
            "URL del cuestionario inicial (sociodemográfico + ASRS). "
            "{participant_id} se reemplaza por el número del participante."
        ),
    )
    parser.add_argument(
        "--formulario-final",
        default="",
        help="URL del cuestionario final (p. ej. UEQ), tras la tercera tarea.",
    )
    parser.add_argument(
        "--fase",
        default="prepilot",
        choices=["prepilot", "pilot"],
        help=(
            "Fase con la que se etiquetan las sesiones. prepilot (por defecto) "
            "para pruebas; pilot solo para la recolección real."
        ),
    )
    args = parser.parse_args()

    if os.name != "nt":
        print("AVISO: el .exe debe compilarse en Windows. En otro sistema solo sirve para pruebas.\n")

    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        raise SystemExit("Falta PyInstaller: pip install -r requirements-build.txt")

    server_url = validate_url(args.server_url)
    device_key = args.device_key or device_key_from_env(args.modalidad)

    if not device_key:
        raise SystemExit(
            f"No encontré la clave '{args.modalidad}' en server/.env. "
            "Pásala con --device-key."
        )

    work_dir = BASE_DIR / "build" / f"pyi_{args.modalidad}"
    dist_root = BASE_DIR / "dist" / args.modalidad
    shutil.rmtree(work_dir, ignore_errors=True)
    shutil.rmtree(dist_root, ignore_errors=True)
    work_dir.mkdir(parents=True)

    config_path = work_dir / "client_config.json"
    config_path.write_text(
        json.dumps(
            {
                "server_url": server_url,
                "device_key": device_key,
                "require_server_registration": True,
                "upload_processed_files": True,
                "upload_raw_files": True,
                "task_assignment": "counterbalanced",
                "participant_mode": True,
                "nasa_tlx": True,
                "pre_session_form_url": args.formulario_inicial,
                "post_study_form_url": args.formulario_final,
                "results_portal": True,
                "study_phase": args.fase,
            },
            indent=4,
        ),
        encoding="utf-8",
    )

    if not args.formulario_inicial or not args.formulario_final:
        print("=" * 70)
        print("AVISO: compilando SIN enlace a", ", ".join(
            name for name, url in [
                ("--formulario-inicial", args.formulario_inicial),
                ("--formulario-final", args.formulario_final),
            ] if not url
        ))
        print("Los participantes NO verán ese cuestionario desde la app.")
        print("=" * 70 + "\n")

    for name, url in [("--formulario-inicial", args.formulario_inicial),
                      ("--formulario-final", args.formulario_final)]:
        if url and "{participant_id}" not in url:
            raise SystemExit(
                f"El enlace de {name} no contiene {{participant_id}}. Usa el "
                "enlace prellenado que imprime el Apps Script."
            )

    print(f"Compilando {APP_NAME} ({args.modalidad}, fase {args.fase}) -> {server_url}\n")

    env = os.environ.copy()
    env["FENO_BUILD_CONFIG"] = str(config_path)

    subprocess.run(
        [
            sys.executable, "-m", "PyInstaller", str(SPEC),
            "--noconfirm",
            "--clean",
            "--distpath", str(dist_root),
            "--workpath", str(work_dir),
        ],
        cwd=BASE_DIR,
        env=env,
        check=True,
    )

    app_dir = dist_root / APP_NAME

    # Verificaciones de seguridad del paquete
    # Archivos sensibles en cualquier parte del paquete, y las carpetas de
    # datos o del servidor del proyecto en la raíz de la app. (Las
    # bibliotecas pueden traer sus propias carpetas "data" internas, p. ej.
    # pyarrow/tests/data; esas no son datos del estudio.)
    problems = [
        str(path.relative_to(app_dir))
        for path in app_dir.rglob("*")
        if path.name in FORBIDDEN
    ]
    problems += [
        name
        for name in ("data", "server")
        if (app_dir / name).exists()
    ]
    problems += [
        str(path.relative_to(app_dir))
        for path in app_dir.rglob("*.csv")
        if path.name.startswith(("session_", "window_session_", "summary_", "nasa_tlx_"))
    ]

    if problems:
        raise SystemExit(f"El paquete contiene archivos que no deben distribuirse: {problems}")

    if not (app_dir / "config" / "client_config.json").exists():
        raise SystemExit("El paquete no incluye config/client_config.json")

    (app_dir / "LEEME.txt").write_text(PARTICIPANT_README, encoding="utf-8-sig")

    zip_path = BASE_DIR / "dist" / f"{APP_NAME}_{args.modalidad}.zip"
    zip_path.unlink(missing_ok=True)

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(app_dir.rglob("*")):
            archive.write(path, Path(APP_NAME) / path.relative_to(app_dir))

    size_mb = zip_path.stat().st_size / (1024 * 1024)

    print("\nListo.")
    print(f"  Paquete: {zip_path}  ({size_mb:.0f} MB)")
    print(f"  SHA-256: {sha256(zip_path)}")
    print("\nPrueba primero en una PC distinta a la tuya antes de enviarlo a participantes.")


if __name__ == "__main__":
    main()
