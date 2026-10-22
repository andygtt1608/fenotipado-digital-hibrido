"""
Verificación automática del servidor de Fenotipado Digital.

Levanta una copia TEMPORAL del servidor (base de datos y claves de
prueba en una carpeta temporal), ejecuta pruebas de punta a punta y
la apaga. NO toca tu server/.env, tu base real ni tus datos.

Uso (desde la raíz del proyecto, con el entorno virtual activado):
    python scripts/verificar_servidor.py
"""

from __future__ import annotations

import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    import requests
except ImportError:
    sys.exit("Falta 'requests'. Instala con: pip install -r requirements-server.txt")


BASE_DIR = Path(__file__).resolve().parent.parent
PORT = 8765
URL = f"http://127.0.0.1:{PORT}"

results: list[tuple[bool, str]] = []


def check(condition: bool, description: str, detail: str = "") -> None:
    results.append((condition, description))
    mark = "OK   " if condition else "FALLA"
    print(f"  [{mark}] {description}" + (f"  ->  {detail}" if detail and not condition else ""))


def wait_for_server(process: subprocess.Popen, timeout: float = 20) -> bool:
    start = time.time()
    while time.time() - start < timeout:
        if process.poll() is not None:
            return False
        try:
            if requests.get(f"{URL}/health", timeout=1).ok:
                return True
        except requests.RequestException:
            time.sleep(0.3)
    return False


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="feno_verificacion_"))
    lab_key = secrets.token_urlsafe(32)
    remote_key = secrets.token_urlsafe(32)

    env = os.environ.copy()
    env.update({
        "FENO_SECRET_KEY": secrets.token_urlsafe(48),
        "FENO_DEVICE_KEYS": f"laboratorio:{lab_key},remoto:{remote_key}",
        "FENO_DB_PATH": str(tmp / "prueba.db"),
        "FENO_UPLOADS_DIR": str(tmp / "uploads"),
        "FENO_COOKIE_SECURE": "false",
        "FENO_PARTICIPANT_ID_START": "901",
    })

    print("Iniciando servidor temporal de prueba...")
    process = subprocess.Popen(
        [sys.executable, "-m", "server.run", "--port", str(PORT)],
        cwd=BASE_DIR,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    try:
        if not wait_for_server(process):
            output = process.stdout.read() if process.poll() is not None else ""
            print("\nEl servidor no arrancó. Salida:\n")
            print(output)
            return 1

        lab = {"X-Device-Key": lab_key}
        remote = {"X-Device-Key": remote_key}

        print("\n1. Servidor")
        check(requests.get(f"{URL}/health").json().get("status") == "healthy",
              "Responde /health")
        check(requests.get(f"{URL}/docs").status_code == 404,
              "La documentación /docs no está publicada")

        print("\n2. Registro de participantes")
        r = requests.post(f"{URL}/api/participants")
        check(r.status_code == 401, "Sin clave de dispositivo se rechaza", str(r.status_code))
        r = requests.post(f"{URL}/api/participants", headers={"X-Device-Key": "clave-falsa"})
        check(r.status_code == 401, "Con clave falsa se rechaza", str(r.status_code))

        a = requests.post(f"{URL}/api/participants", headers=lab).json()
        b = requests.post(f"{URL}/api/participants", headers=remote).json()
        check(a.get("participant_id") == "P901" and b.get("participant_id") == "P902",
              "El servidor asigna IDs consecutivos sin repetir (P901, P902)", f"{a} {b}")

        r = requests.post(f"{URL}/api/participants/verify", headers=remote,
                          json={"access_code": a["access_code"].lower()})
        check(r.ok and r.json().get("participant_id") == "P901",
              "Un participante existente se reconoce por su código (desde otro equipo)", r.text)

        print("\n3. Recepción de sesiones")
        session = {
            "access_code": a["access_code"],
            "participant_id": "P901", "session_id": "S001",
            "task_type": "nback", "task_difficulty": "high",
            "condition": "pilot", "study_phase": "pilot",
            "iad_score": 75.0, "behavioral_load_score": 40.0, "activity_score": 55.0,
            "observed_duration_sec": 300, "observation_quality": "adequate",
            "extra_metrics": {"typing_rate_mean": 120.5},
        }
        r = requests.post(f"{URL}/api/sessions", headers=lab, json=session)
        check(r.ok and r.json().get("status") == "stored", "Guarda una sesión válida", r.text)
        r = requests.post(f"{URL}/api/sessions", headers=lab, json=session)
        check(r.ok and r.json().get("status") == "already_stored",
              "Un reenvío de la misma sesión no la duplica", r.text)
        r = requests.post(f"{URL}/api/sessions", headers=lab,
                          json={**session, "access_code": b["access_code"]})
        check(r.status_code == 403,
              "No se puede enviar una sesión a nombre de otro participante", str(r.status_code))

        r = requests.post(f"{URL}/api/participants/verify", headers=lab,
                          json={"access_code": a["access_code"]})
        check(r.json().get("next_session_id") == "S002",
              "El servidor indica la siguiente sesión (S002)", r.text)

        files_headers = {**lab, "X-Access-Code": a["access_code"], "Content-Type": "text/csv"}
        r = requests.put(f"{URL}/api/sessions/P901/S001/files/features.csv",
                         headers=files_headers, data=b"window,value\n1,2\n")
        check(r.ok, "Recibe archivos procesados (.csv)", r.text)
        r = requests.put(f"{URL}/api/sessions/P901/S001/files/programa.exe",
                         headers=files_headers, data=b"x")
        check(r.status_code == 400, "Rechaza archivos que no son .csv", str(r.status_code))
        check((tmp / "uploads" / "P901" / "S001" / "features.csv").exists(),
              "El archivo quedó guardado en la carpeta del participante")

        print("\n4. Portal del participante")
        portal_a = requests.Session()
        r = portal_a.post(f"{URL}/portal/login", data={"access_code": a["access_code"]})
        check(r.ok and "Sesión S001" in r.text and "75 / 100" in r.text,
              "P901 inicia sesión y ve su resultado")
        mine = portal_a.get(f"{URL}/api/me/sessions").json()
        check(mine.get("participant_id") == "P901" and len(mine.get("sessions", [])) == 1,
              "P901 solo recibe sus propias sesiones", str(mine))

        portal_b = requests.Session()
        portal_b.post(f"{URL}/portal/login", data={"access_code": b["access_code"]})
        theirs = portal_b.get(f"{URL}/api/me/sessions").json()
        check(theirs.get("participant_id") == "P902" and theirs.get("sessions") == [],
              "P902 no ve las sesiones de P901", str(theirs))

        r = requests.post(f"{URL}/portal/login", data={"access_code": "XXXX-XXXX"})
        check(r.status_code == 401, "Un código incorrecto no entra", str(r.status_code))
        r = requests.get(f"{URL}/api/me/sessions")
        check(r.status_code == 401, "Sin iniciar sesión no se ve nada", str(r.status_code))

    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for ok, _ in results if ok)
    print(f"\nResultado: {passed}/{len(results)} pruebas superadas.")

    if passed == len(results):
        print("El servidor funciona correctamente. No se modificó ningún dato real.")
        return 0

    print("Revisa las pruebas marcadas como FALLA.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
