from __future__ import annotations

import hashlib
import json
import shutil
import re
import argparse
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"

BACKUP_DIR = (
    BASE_DIR
    / "backups"
)

RESTORE_TEST_DIR = (
    BASE_DIR
    / "restore_tests"
)

# Número máximo de respaldos automáticos a conservar
MAX_BACKUPS = 10


# ============================================================
# ARCHIVOS Y CARPETAS QUE FORMAN PARTE DEL ESTUDIO
# ============================================================

BACKUP_TARGETS = [

    DATA_DIR / "participants",

    DATA_DIR / "processed" / "summaries",

    DATA_DIR / "processed" / "tasks",
]


# ============================================================
# INTEGRIDAD DE ARCHIVOS
# ============================================================

def calculate_sha256(file_path: Path) -> str:
    """
    Calcula el hash SHA-256 de un archivo.
    Sirve para verificar posteriormente que el contenido
    del respaldo no haya cambiado.
    """

    sha256 = hashlib.sha256()

    with open(file_path, "rb") as f:

        while True:

            chunk = f.read(1024 * 1024)

            if not chunk:
                break

            sha256.update(chunk)

    return sha256.hexdigest()

def create_manifest(
    backup_path: Path,
    created_at: str
) -> Path:
    """
    Genera un manifiesto JSON con información
    de los archivos incluidos en el respaldo.
    """

    files_info = []

    for file_path in backup_path.rglob("*"):

        if not file_path.is_file():
            continue

        # Evitar que el manifiesto se incluya a sí mismo
        if file_path.name == "backup_manifest.json":
            continue

        relative_path = file_path.relative_to(
            backup_path
        )

        files_info.append({
            "path": str(relative_path).replace("\\", "/"),
            "size_bytes": file_path.stat().st_size,
            "sha256": calculate_sha256(file_path),
        })

    total_size = sum(
        item["size_bytes"]
        for item in files_info
    )

    manifest = {
        "backup_version": "1.0",
        "created_at": created_at,
        "file_count": len(files_info),
        "total_size_bytes": total_size,
        "files": files_info,
    }

    manifest_path = (
        backup_path
        / "backup_manifest.json"
    )

    with open(
        manifest_path,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            manifest,
            f,
            indent=4,
            ensure_ascii=False
        )

    return manifest_path


# ============================================================
# VERIFICAR RESPALDO
# ============================================================

def verify_backup(backup_path: Path) -> bool:
    """
    Verifica que los archivos de un respaldo coincidan
    con las huellas SHA-256 guardadas en el manifiesto.
    """

    manifest_path = (
        backup_path
        / "backup_manifest.json"
    )

    if not manifest_path.exists():
        print(
            "ERROR: el respaldo no contiene "
            "backup_manifest.json"
        )
        return False

    try:

        with open(
            manifest_path,
            "r",
            encoding="utf-8"
        ) as f:
            manifest = json.load(f)

    except Exception as e:

        print(
            "ERROR: no se pudo leer el manifiesto:"
        )
        print(e)

        return False

    expected_files = manifest.get(
        "files",
        []
    )

    if not expected_files:

        print(
            "ERROR: el manifiesto no contiene "
            "archivos registrados."
        )

        return False

    valid = True

    print()
    print(
        "=== VERIFICACIÓN DEL RESPALDO ==="
    )

    for item in expected_files:

        relative_path = item.get(
            "path",
            ""
        )

        expected_hash = item.get(
            "sha256",
            ""
        )

        expected_size = item.get(
            "size_bytes",
            None
        )

        file_path = (
            backup_path
            / Path(relative_path)
        )

        # ----------------------------------------------------
        # Archivo faltante
        # ----------------------------------------------------

        if not file_path.exists():

            print(
                f"[FALTA] {relative_path}"
            )

            valid = False
            continue

        # ----------------------------------------------------
        # Tamaño
        # ----------------------------------------------------

        current_size = (
            file_path.stat().st_size
        )

        if (
            expected_size is not None
            and current_size != expected_size
        ):

            print(
                f"[TAMAÑO DISTINTO] {relative_path}"
            )

            valid = False
            continue

        # ----------------------------------------------------
        # Hash
        # ----------------------------------------------------

        current_hash = calculate_sha256(
            file_path
        )

        if current_hash != expected_hash:

            print(
                f"[MODIFICADO] {relative_path}"
            )

            valid = False

        else:

            print(
                f"[OK] {relative_path}"
            )

    print()
    print("-" * 60)

    if valid:

        print(
            "RESPALDO ÍNTEGRO"
        )

    else:

        print(
            "RESPALDO CON INCONSISTENCIAS"
        )

    print("-" * 60)

    return valid


# ============================================================
# CREAR RESPALDO
# ============================================================

def create_backup() -> Path:

    now = datetime.now()

    timestamp = now.strftime(
        "%Y%m%d_%H%M%S"
    )

    created_at = now.isoformat(
        timespec="seconds"
    )

    backup_path = (
        BACKUP_DIR
        / f"backup_{timestamp}"
    )

    backup_path.mkdir(
        parents=True,
        exist_ok=False
    )

    for source in BACKUP_TARGETS:

        if not source.exists():
            continue

        relative_path = source.relative_to(
            BASE_DIR
        )

        destination = (
            backup_path
            / relative_path
        )

        destination.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        if source.is_dir():

            shutil.copytree(
                source,
                destination
            )

        else:

            shutil.copy2(
                source,
                destination
            )

    create_manifest(
        backup_path,
        created_at
    )

    return backup_path


# ============================================================
# RESTAURACIÓN SEGURA DE PRUEBA
# ============================================================

def restore_backup_test(
    backup_path: Path
) -> Path:
    """
    Restaura un respaldo en una carpeta temporal de prueba.

    NO sobrescribe la carpeta data/ original.
    Primero verifica la integridad del respaldo y, si es válido,
    reconstruye los archivos en restore_tests/.
    """

    backup_path = backup_path.resolve()

    # --------------------------------------------------------
    # Verificar que exista
    # --------------------------------------------------------

    if not backup_path.exists():
        raise FileNotFoundError(
            f"No existe el respaldo: {backup_path}"
        )

    if not backup_path.is_dir():
        raise ValueError(
            "La ruta indicada no corresponde "
            "a una carpeta de respaldo."
        )

    # --------------------------------------------------------
    # Verificar integridad antes de restaurar
    # --------------------------------------------------------

    print()
    print(
        "Verificando respaldo antes de restaurar..."
    )

    if not verify_backup(backup_path):

        raise ValueError(
            "El respaldo presenta inconsistencias. "
            "La restauración fue cancelada."
        )

    # --------------------------------------------------------
    # Leer manifiesto
    # --------------------------------------------------------

    manifest_path = (
        backup_path
        / "backup_manifest.json"
    )

    with open(
        manifest_path,
        "r",
        encoding="utf-8"
    ) as f:
        manifest = json.load(f)

    expected_files = manifest.get(
        "files",
        []
    )

    if not expected_files:
        raise ValueError(
            "El manifiesto no contiene archivos."
        )

    # --------------------------------------------------------
    # Crear carpeta de restauración independiente
    # --------------------------------------------------------

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    restore_path = (
        RESTORE_TEST_DIR
        / f"restore_{timestamp}"
    )

    restore_path.mkdir(
        parents=True,
        exist_ok=False
    )

    restore_root = restore_path.resolve()

    # --------------------------------------------------------
    # Restaurar archivos indicados por el manifiesto
    # --------------------------------------------------------

    for item in expected_files:

        relative_path = item.get(
            "path",
            ""
        )

        if not relative_path:
            continue

        source_file = (
            backup_path
            / relative_path
        ).resolve()

        destination_file = (
            restore_path
            / relative_path
        ).resolve()

        # ----------------------------------------------------
        # Protección contra rutas fuera de restore_tests
        # ----------------------------------------------------

        try:
            destination_file.relative_to(
                restore_root
            )

        except ValueError:

            raise ValueError(
                "El manifiesto contiene una ruta "
                "de restauración no segura: "
                f"{relative_path}"
            )

        if not source_file.exists():

            raise FileNotFoundError(
                "Falta un archivo dentro del respaldo: "
                f"{relative_path}"
            )

        destination_file.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        shutil.copy2(
            source_file,
            destination_file
        )

    # --------------------------------------------------------
    # Copiar también el manifiesto
    # --------------------------------------------------------

    shutil.copy2(
        manifest_path,
        restore_path
        / "backup_manifest.json"
    )

    # --------------------------------------------------------
    # Verificar la restauración
    # --------------------------------------------------------

    print()
    print(
        "Verificando archivos restaurados..."
    )

    if not verify_backup(restore_path):

        raise ValueError(
            "La copia restaurada no coincide "
            "con el respaldo original."
        )

    print()
    print("=" * 60)
    print(
        "RESTAURACIÓN DE PRUEBA COMPLETADA"
    )
    print(
        "Los datos originales NO fueron modificados."
    )
    print(
        f"Restauración creada en:\n{restore_path}"
    )
    print("=" * 60)

    return restore_path


# ============================================================
# POLÍTICA DE CONSERVACIÓN DE RESPALDOS
# ============================================================

def cleanup_old_backups(
    max_backups: int = MAX_BACKUPS,
    delete: bool = False
) -> list[Path]:
    """
    Identifica respaldos automáticos antiguos que serían
    candidatos a eliminación.

    MODO SIMULACIÓN:
    No elimina ningún archivo ni carpeta.
    """

    print()
    print("=" * 60)
    print("POLÍTICA DE CONSERVACIÓN DE RESPALDOS")
    print("=" * 60)

    if not BACKUP_DIR.exists():
        print("No existe la carpeta de respaldos.")
        return []

    # Solo aceptar nombres automáticos generados por el sistema.
    backup_pattern = re.compile(
        r"^backup_\d{8}_\d{6}$"
    )

    backups = [
        path
        for path in BACKUP_DIR.iterdir()
        if (
            path.is_dir()
            and backup_pattern.fullmatch(path.name)
        )
    ]

    # El timestamp forma parte del nombre, por lo que
    # ordenarlos por nombre equivale a ordenarlos por fecha.
    backups.sort(
        key=lambda path: path.name,
        reverse=True
    )

    print(
        f"Respaldos automáticos encontrados: {len(backups)}"
    )

    print(
        f"Máximo configurado: {max_backups}"
    )

    # --------------------------------------------------------
    # No hace falta limpiar
    # --------------------------------------------------------

    if len(backups) <= max_backups:

        print()
        print(
            "No existen respaldos antiguos "
            "que requieran limpieza."
        )

        print()

        if delete:

            print(
                "No fue necesario eliminar ningún respaldo."
            )
        else:
            print(
                "MODO SIMULACIÓN: ningún respaldo fue eliminado."
            )

        print("=" * 60)

        return []

    # --------------------------------------------------------
    # Separar respaldos
    # --------------------------------------------------------

    backups_to_keep = backups[:max_backups]

    backups_to_remove = backups[max_backups:]

    print()
    print(
        f"Respaldos a conservar: {len(backups_to_keep)}"
    )

    print(
        "Respaldos candidatos a eliminación: "
        f"{len(backups_to_remove)}"
    )

    print()

    for backup in backups_to_keep:
        print(
            f"[CONSERVAR] {backup.name}"
        )

    print()

    for backup in backups_to_remove:

        if delete:
            print(
                f"[CANDIDATO] {backup.name}"
            )
        else:
            print(
                f"[ELIMINAR]  {backup.name}"
            )

    # --------------------------------------------------------
    # MODO SIMULACIÓN
    # --------------------------------------------------------
    if not delete:
        print()
        print(
            "MODO SIMULACIÓN: ningún respaldo fue eliminado."
        )

        print("=" * 60)

        return backups_to_remove

    # --------------------------------------------------------
    # SALVAGUARDA DE INTEGRIDAD
    # --------------------------------------------------------

    print()
    print(
        "Verificando respaldos recientes antes "
        "de realizar la limpieza..."
    )

    valid_backup_found = False

    for backup in backups_to_keep:

        print()
        print(
            f"Verificando: {backup.name}"
        )

        try:

            if verify_backup(backup):

                valid_backup_found = True

                print()
                print(
                    "Se encontró al menos un respaldo "
                    "reciente íntegro."
                )

                break

        except Exception as e:

            print(
                f"No fue posible verificar "
                f"{backup.name}: {e}"
            )

    # --------------------------------------------------------
    # CANCELAR SI NO EXISTE UN RESPALDO SEGURO
    # --------------------------------------------------------

    if not valid_backup_found:

        print()
        print("=" * 60)

        print(
            "LIMPIEZA CANCELADA"
        )

        print(
            "No se encontró ningún respaldo reciente "
            "íntegro."
        )

        print(
            "Ningún respaldo fue eliminado."
        )

        print("=" * 60)

        return[]

    # --------------------------------------------------------
    # ELIMINACIÓN REAL
    # --------------------------------------------------------

    print()
    print(
        "Iniciando eliminación de respaldos antiguos..."
    )

    deleted_backups = []

    for backup in backups_to_remove:

        try:

            shutil.rmtree(backup)

            deleted_backups.append(
                backup
            )

            print(
                f"[ELIMINADO] {backup.name}"
            )

        except Exception as e:

            print(
                f"[ERROR] No se pudo eliminar "
                f"{backup.name}: {e}"
            )

    print()
    print("=" * 60)

    print(
        "LIMPIEZA DE RESPALDOS COMPLETADA"
    )

    print(
        f"Respaldos eliminados: "
        f"{len(deleted_backups)}"
    )

    print(
        f"Respaldos conservados: "
        f"{len(backups_to_keep)}"
    )

    print("=" * 60)

    return deleted_backups


# ============================================================
# INTERFAZ DE LÍNEA DE COMANDOS
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "Gestor de respaldos del proyecto "
            "Fenotipado Digital."
        )
    )

    group = parser.add_mutually_exclusive_group(
        required=True
    )

    group.add_argument(
        "--create",
        action="store_true",
        help=(
            "Crea un nuevo respaldo y verifica "
            "automáticamente su integridad."
        )
    )

    group.add_argument(
        "--verify",
        type=str,
        metavar="RUTA",
        help=(
            "Verifica la integridad de un "
            "respaldo existente."
        )
    )

    group.add_argument(
        "--restore-test",
        type=str,
        metavar="RUTA",
        help=(
            "Restaura un respaldo en una carpeta "
            "temporal de prueba sin modificar "
            "los datos originales."
        )
    )

    args = parser.parse_args()


    # --------------------------------------------------------
    # CREAR RESPALDO
    # --------------------------------------------------------

    if args.create:

        try:

            backup = create_backup()

            print()
            print(
                "=== RESPALDO DE FENOTIPADO DIGITAL ==="
            )

            print(
                "Respaldo creado correctamente:"
            )

            print(
                backup
            )

            valid = verify_backup(
                backup
            )

            if valid:

                cleanup_old_backups(
                    max_backups=MAX_BACKUPS,
                    delete=True
                )

            else:

                print()
                print(
                    "ADVERTENCIA: el respaldo fue creado, "
                    "pero no superó la verificación "
                    "de integridad."
                )

                print(
                    "Por seguridad, no se realizó "
                    "la limpieza de respaldos antiguos."
                )

        except Exception as e:

            print()
            print(
                "ERROR AL CREAR EL RESPALDO:"
            )

            print(e)


    # --------------------------------------------------------
    # VERIFICAR RESPALDO EXISTENTE
    # --------------------------------------------------------

    elif args.verify:

        try:

            backup_path = Path(
                args.verify
            ).expanduser().resolve()

            if not backup_path.exists():

                print()
                print(
                    "ERROR: la ruta indicada no existe."
                )

                print(
                    backup_path
                )

                return

            if not backup_path.is_dir():

                print()
                print(
                    "ERROR: la ruta indicada no corresponde "
                    "a una carpeta de respaldo."
                )

                return

            print()
            print(
                "Respaldo seleccionado:"
            )

            print(
                backup_path
            )

            verify_backup(
                backup_path
            )

        except Exception as e:

            print()
            print(
                "ERROR AL VERIFICAR EL RESPALDO:"
            )

            print(e)

    # --------------------------------------------------------
    # RESTAURAR RESPALDO EN ENTORNO DE PRUEBA
    # --------------------------------------------------------

    elif args.restore_test:

        try:

            backup_path = Path(
                args.restore_test
            ).expanduser().resolve()

            print()
            print(
                "Respaldo seleccionado para "
                "restauración de prueba:"
            )

            print(
                backup_path
            )

            restore_backup_test(
                backup_path
            )

        except Exception as e:

            print()
            print(
                "ERROR AL RESTAURAR EL RESPALDO:"
            )

            print(e)


if __name__ == "__main__":
    main()