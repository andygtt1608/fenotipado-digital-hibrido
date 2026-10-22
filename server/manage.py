"""
Herramientas de administración del servidor (solo para la investigadora).

    python -m server.manage init                 # crea server/.env con secretos
    python -m server.manage list                 # participantes y nº de sesiones
    python -m server.manage new-participant      # pre-registra (sesiones presenciales)
    python -m server.manage import-registry      # importa participantes locales existentes
    python -m server.manage cancel P012          # cancelación ARCO en el servidor
"""

from __future__ import annotations

import argparse
import csv
import secrets
import shutil
import sys
from pathlib import Path

from server.config import ENV_PATH


BASE_DIR = Path(__file__).resolve().parent.parent
LOCAL_REGISTRY = BASE_DIR / "data" / "participants" / "participant_registry.csv"


def cmd_init(args) -> None:
    if ENV_PATH.exists() and not args.force:
        print(f"Ya existe {ENV_PATH}. Usa --force para regenerarlo.")
        print("ATENCIÓN: regenerar FENO_SECRET_KEY invalida todos los códigos de acceso.")
        return

    lab_key = secrets.token_urlsafe(32)
    remote_key = secrets.token_urlsafe(32)

    ENV_PATH.write_text(
        "# Configuración del servidor de Fenotipado Digital. NO versionar.\n"
        "# Si cambias FENO_SECRET_KEY, los códigos de acceso existentes dejan de funcionar.\n"
        f"FENO_SECRET_KEY={secrets.token_urlsafe(48)}\n"
        "\n"
        "# Claves de dispositivo: etiqueta:clave. La etiqueta se guarda con cada\n"
        "# sesión como 'modality' (presencial vs. remoto).\n"
        f"FENO_DEVICE_KEYS=laboratorio:{lab_key},remoto:{remote_key}\n"
        "\n"
        "# true detrás de HTTPS (Cloudflare Tunnel). false solo para pruebas en http://127.0.0.1\n"
        "FENO_COOKIE_SECURE=true\n"
        "\n"
        "# Cerrar el registro de nuevos participantes al terminar la recolección\n"
        "FENO_ALLOW_REGISTRATION=true\n"
        "\n"
        "# Primer número de participante del estudio (p. ej. 101 para separar del prepiloto)\n"
        "FENO_PARTICIPANT_ID_START=1\n",
        encoding="utf-8",
    )

    print(f"Creado {ENV_PATH}\n")
    print("Configura cada app de escritorio (config/client_config.json) con:")
    print(f"  Equipos del laboratorio -> device_key: {lab_key}")
    print(f"  Equipos remotos         -> device_key: {remote_key}")


def _db():
    from server import database
    from server.config import load_settings

    settings = load_settings()
    database.configure(settings.db_path)
    database.initialize_database()
    return database, settings


def cmd_list(_args) -> None:
    database, _ = _db()
    rows = database.list_participants()

    if not rows:
        print("No hay participantes registrados en el servidor.")
        return

    print(f"{'ID':<8}{'Estado':<12}{'Modalidad':<14}{'Sesiones':<10}Creado")
    for row in rows:
        print(
            f"{row['participant_id']:<8}{row['status']:<12}"
            f"{(row['modality'] or '-'):<14}{row['session_count']:<10}{row['created_at']}"
        )


def cmd_new_participant(args) -> None:
    from server.security import generate_access_code, hash_access_code

    database, settings = _db()

    for _ in range(args.count):
        code = generate_access_code()
        pid = database.create_participant(
            access_code_hash=hash_access_code(code, settings.secret_key),
            modality=args.modality,
            id_start=settings.participant_id_start,
        )
        print(f"{pid}\t{code}")

    print("\nEntrega cada código solo a su participante. El servidor no guarda los códigos en claro.")


def cmd_import_registry(args) -> None:
    """
    Importa participantes creados localmente antes del despliegue
    (data/participants/participant_registry.csv), conservando su ID
    y código, para que puedan usar el portal y seguir sincronizando.
    """

    from server.security import hash_access_code

    database, settings = _db()
    path = Path(args.path) if args.path else LOCAL_REGISTRY

    if not path.exists():
        print(f"No existe {path}")
        sys.exit(1)

    imported = skipped = 0

    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            pid = (row.get("participant_id") or "").strip().upper()
            code = (row.get("access_code") or "").strip()

            if not pid or not code or database.get_participant(pid) is not None:
                skipped += 1
                continue

            database.create_participant(
                access_code_hash=hash_access_code(code, settings.secret_key),
                modality="importado",
                participant_id=pid,
            )
            imported += 1

    print(f"Importados: {imported} · Omitidos (ya existían o incompletos): {skipped}")


def cmd_cancel(args) -> None:
    database, settings = _db()
    pid = args.participant_id.strip().upper()

    if database.get_participant(pid) is None:
        print(f"{pid} no existe en el servidor.")
        sys.exit(1)

    if not args.yes:
        answer = input(
            f"Esto borra del servidor TODAS las sesiones y archivos de {pid}. "
            "Escribe el ID para confirmar: "
        )
        if answer.strip().upper() != pid:
            print("Cancelado.")
            return

    result = database.cancel_participant(pid)
    folder = settings.uploads_dir / pid
    if folder.exists():
        shutil.rmtree(folder)

    print(
        f"{pid}: {result['sessions']} sesiones y {result['files']} archivos eliminados del servidor. "
        "El ID queda reservado (no se reasigna)."
    )
    print("Recuerda ejecutar también la cancelación en los datos locales (panel ARCO).")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m server.manage")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="Genera server/.env con secretos nuevos")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("list", help="Lista participantes")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("new-participant", help="Pre-registra participantes")
    p.add_argument("--count", type=int, default=1)
    p.add_argument("--modality", default="laboratorio")
    p.set_defaults(func=cmd_new_participant)

    p = sub.add_parser("import-registry", help="Importa el registro local existente")
    p.add_argument("--path", default="")
    p.set_defaults(func=cmd_import_registry)

    p = sub.add_parser("cancel", help="Cancelación ARCO en el servidor")
    p.add_argument("participant_id")
    p.add_argument("--yes", action="store_true")
    p.set_defaults(func=cmd_cancel)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
