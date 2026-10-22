# Despliegue híbrido: Fenotipado Digital

```
 Equipo del participante                 Tu PC (servidor)
 ┌────────────────────────┐   HTTPS     ┌──────────────────────────────────┐
 │ App de escritorio      │ ──────────► │ FastAPI  (127.0.0.1:8000)        │
 │ (captura + tarea +     │  clave de   │  ├─ /api/...  recibe sesiones    │
 │  procesamiento local)  │  dispositivo│  ├─ /portal   resultados propios │
 └────────────────────────┘  + código   │  └─ SQLite + server/uploads/     │
                                        │                                  │
 Navegador del participante ──────────► │ Panel del investigador           │
   https://.../portal                   │  Streamlit 127.0.0.1:8501        │
                                        │  (NUNCA se publica)              │
                                        └──────────────────────────────────┘
                     Internet ⇄ túnel (Cloudflare Tunnel o Tailscale Funnel)
```

- **La captura sigue en el equipo del participante.** `pynput` y `win32gui` necesitan acceso al sistema operativo, así que no pueden correr en el navegador.
- **El servidor registra a los participantes.** Él asigna el `participant_id` y el código de acceso, así dos equipos nunca generan el mismo ID.
- **El servidor guarda solo un HMAC del código de acceso**, nunca el código en claro.
- **Cada sesión queda etiquetada con su modalidad** (`laboratorio` o `remoto`) según la clave del equipo. Esto te sirve como covariable en el análisis.
- **Archivos que se suben**: el resumen y los archivos procesados (features de 10 s, métricas de ventanas, resultado de la tarea). **Los registros crudos de `data/raw` no salen del equipo**, por minimización de datos.
- **Si el servidor no responde**, la sesión queda en `data/pending_sync/` y se reenvía sola la próxima vez que se abra la app.

---

## 1. Preparar tu PC (servidor)

```powershell
cd fenotipado_digital
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-server.txt

python -m server.manage init
```

`init` crea `server/.env` con una clave secreta y **dos claves de dispositivo**, `laboratorio` y `remoto`. Las muestra en pantalla.

> ⚠️ Respalda `server/.env` en un lugar seguro. Si pierdes o cambias `FENO_SECRET_KEY`, ningún código de acceso volverá a funcionar.

Opcional pero recomendado: abre `server/.env` y pon `FENO_PARTICIPANT_ID_START=101`. Así los participantes del piloto empiezan en P101 y se distinguen de los del prepiloto (P001 a P007).

**Participantes que ya existen** (si quieres que sigan usando su código):

```powershell
python -m server.manage import-registry
```

## 2. Verificación automática

```powershell
python scripts/verificar_servidor.py
```

Levanta un servidor **temporal**, con base de datos y claves de prueba, y ejecuta 18 pruebas: registro, envío de sesiones, archivos y portal. Al final debe decir `18/18 pruebas superadas`. No toca tu `server/.env` ni tus datos.

## 2b. Probar a mano en local

En `server/.env` cambia temporalmente `FENO_COOKIE_SECURE=false`, porque en local no hay HTTPS.

```powershell
python -m server.run
```

- http://127.0.0.1:8000/health debe responder `healthy`.
- http://127.0.0.1:8000/portal muestra el inicio de sesión del participante.

Para probar el ciclo completo en la misma PC, copia `config/client_config.example.json` como `config/client_config.json` con `"server_url": "http://127.0.0.1:8000"` y la clave `laboratorio`. Luego ejecuta `python main.py`.

Cuando termines, regresa `FENO_COOKIE_SECURE=true`.

## 3. Publicar el servidor en internet

No abras puertos en tu módem. Usa un túnel: tu PC inicia la conexión hacia afuera, obtienes HTTPS automático y tu IP no queda expuesta. **Publica únicamente el puerto 8000**, nunca el 8501 del panel.

### Opción A: Tailscale Funnel (gratis, URL fija)

1. Instala Tailscale en tu PC e inicia sesión.
2. En la consola de administración de Tailscale, activa HTTPS y Funnel para tu cuenta.
3. Ejecuta:
   ```powershell
   tailscale funnel --bg 8000
   ```
4. Tu URL queda como `https://NOMBRE-PC.TU-RED.ts.net`.

### Opción B: Cloudflare Tunnel (requiere un dominio propio en Cloudflare, unos US$10 al año)

```powershell
cloudflared tunnel login
cloudflared tunnel create fenotipado
cloudflared tunnel route dns fenotipado fenotipado.TU-DOMINIO.com
```

Crea `%USERPROFILE%\.cloudflared\config.yml`:

```yaml
tunnel: fenotipado
credentials-file: C:\Users\TU_USUARIO\.cloudflared\<ID-DEL-TUNEL>.json
ingress:
  - hostname: fenotipado.TU-DOMINIO.com
    service: http://127.0.0.1:8000
  - service: http_status:404
```

Inícialo con `scripts\iniciar_tunel.bat`.

> No uses el túnel rápido `cloudflared tunnel --url ...`: su URL cambia en cada reinicio y los equipos de los participantes dejarían de encontrar el servidor.

## 4. Configurar los equipos de los participantes

En cada equipo, crea `config/client_config.json` a partir del ejemplo:

```json
{
    "server_url": "https://TU-URL-DEL-TUNEL",
    "device_key": "CLAVE_laboratorio_O_CLAVE_remoto",
    "require_server_registration": true,
    "upload_processed_files": true
}
```

- **Equipos del laboratorio**: usan la clave `laboratorio`.
- **Equipos remotos**: usan la clave `remoto`.
- Con `require_server_registration: true`, la app no deja registrar a un participante nuevo sin conexión. Esto evita IDs duplicados. Un participante que ya existe sí puede hacer su sesión sin conexión; se sincroniza después.

Dependencias del cliente: `pip install -r requirements-client.txt`. El empaquetado como .exe está pendiente (ver la sección 8).

## 5. Durante la recolección

Cada día de sesiones:

1. `scripts\iniciar_servidor.bat`
2. `scripts\iniciar_tunel.bat` (o confirmar que Tailscale Funnel esté activo)
3. Desde tu celular con datos móviles, abre `https://TU-URL/health` para confirmar que responde desde fuera.
4. Desactiva la suspensión de tu PC mientras haya sesiones.

Tu panel: `scripts\iniciar_panel_investigador.bat`, luego abre http://127.0.0.1:8501. El panel ahora une los datos locales con los del servidor. La sección **"Origen de los datos"** muestra cuántas sesiones vienen de cada modalidad.

Comandos útiles:

```powershell
python -m server.manage list                            # participantes y sesiones
python -m server.manage new-participant --count 5       # pre-registrar códigos para el laboratorio
```

Cuando completes la muestra, pon `FENO_ALLOW_REGISTRATION=false` en `server/.env` y reinicia el servidor.

**Respaldo de la base del servidor.** No la copies mientras el servidor está escribiendo. Usa la copia en caliente de SQLite:

```powershell
python -c "import sqlite3; s=sqlite3.connect('server/fenotipado_server.db'); d=sqlite3.connect('backups/server_backup.db'); s.backup(d)"
```

## 6. Derechos ARCO (cancelación)

La cancelación ahora tiene dos partes:

1. **En el servidor**: `python -m server.manage cancel P012`. Borra las sesiones y los archivos subidos. El ID queda reservado y nunca se reasigna.
2. **En los datos locales**: el flujo de siempre en el panel del investigador.

## 7. Qué ve cada quien

| Quién | Dónde | Qué ve |
|---|---|---|
| Participante | `https://TU-URL/portal` con su código | Solo sus propias sesiones: continuidad, carga conductual, actividad, duración y calidad, con el aviso de "no es diagnóstico". |
| Investigadora | http://127.0.0.1:8501, solo desde tu PC | Todos los datos y la gestión ARCO. |
| Internet | `/api/*` | Solo acepta peticiones con una clave de dispositivo válida. La documentación `/docs` está desactivada. |

## 8. Pendientes antes de la recolección real

- [ ] **Empaquetar la app como .exe** (PyInstaller) para los participantes remotos. Hay que ajustar cómo `main.py` lanza el logger, el tracker y las tareas: dentro de un .exe, `sys.executable` ya no es Python.
- [ ] **Títulos de ventana** (`window_tracker.py`): hoy guarda hasta 120 caracteres del título, que pueden incluir asuntos de correo o nombres de chats. Es más delicado en equipos personales; conviene guardar solo la aplicación y su clasificación.
- [ ] **Aviso de privacidad**: llenar la sección "Transferencias", declarar dónde se almacenan los datos (tu PC y el túnel) y corregir el nombre de la institución. Confirmar con el comité de ética si este cambio de método requiere una enmienda al protocolo.
- [ ] **Historial de git**: si alguna vez se versionaron `data/participants/` o `config/session_config.json`, hay que purgarlos con `git filter-repo` y rotar esos códigos.
- [ ] **Rotación de formas del N-Back** (A, B, C): se calcula con el historial local. Si un participante remoto cambia de equipo, la rotación se reinicia.
