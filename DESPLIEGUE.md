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
- **Archivos que se suben**: el resumen, los archivos procesados (features de 10 s, métricas de ventanas, resultado de la tarea) y **los registros crudos** de la sesión (`data/raw/session_*.csv` y `window_session_*.csv`). Los crudos hacen falta para calcular después jerk, curvatura y entropía y para modelos de series de tiempo (LSTM). No contienen el texto escrito (cada tecla es solo una categoría) ni títulos de ventana. En el servidor quedan como `server/uploads/P012/S001/raw__session_*.csv`; desde Python: `processing.server_data.server_raw_files()`. Se pueden desactivar con `"upload_raw_files": false` en `client_config.json`.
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

Dependencias del cliente: `pip install -r requirements-client.txt`. Así se configura un equipo que corre la app con Python; para distribuirla a participantes usa el .exe de la sección 4b.

## 4b. Compilar el .exe para participantes

Hazlo en tu PC con Windows, **después** de tener la URL fija del túnel, porque la URL queda grabada dentro del paquete.

```powershell
pip install -r requirements-client.txt -r requirements-build.txt

# Pruebas (las sesiones se etiquetan como prepilot)
python scripts/build_exe.py --modalidad remoto --server-url https://TU-URL-DEL-TUNEL

# Recolección real (las sesiones se etiquetan como pilot)
python scripts/build_exe.py --modalidad remoto      --server-url https://TU-URL-DEL-TUNEL --fase pilot
python scripts/build_exe.py --modalidad laboratorio --server-url https://TU-URL-DEL-TUNEL --fase pilot
```

La clave de cada modalidad se toma de `server/.env`. Cada comando tarda uno o dos minutos y genera:

- `dist\FenotipadoDigital_remoto.zip`: para enviar a los participantes a distancia.
- `dist\FenotipadoDigital_laboratorio.zip`: para instalar en los equipos del laboratorio.

Cada zip contiene la carpeta `FenotipadoDigital` con el `.exe`, su configuración y un `LEEME.txt` con instrucciones para el participante. **No incluye** tus datos, tu base del servidor ni `server/.env`; el script lo verifica y se detiene si encuentra algo así.

Cómo funciona por dentro: el `.exe` se lanza a sí mismo con `--run-script` para correr el logger, el rastreador de ventanas, las tareas y el pipeline como procesos separados, igual que con Python. Los mensajes de cada proceso quedan en `FenotipadoDigital\data\logs\`. Si un participante reporta un problema, pídele esa carpeta.

**Antes de enviarlo a participantes**, pruébalo en una PC distinta a la tuya:

1. Descomprime, abre `FenotipadoDigital.exe`, regístrate y haz una tarea completa.
2. Revisa que la sesión aparezca en tu panel y en el portal (botón **"Ver mis resultados"**).
3. Verifica que se hayan creado `data\raw\session_*.csv` y `data\raw\window_session_*.csv`. Si faltan, el logger o el rastreador no arrancaron: revisa `data\logs\logger_v2.log` y `window_tracker.log`.

**Avisos de Windows:**

- **SmartScreen.** Puede mostrar "Windows protegió tu PC" porque el .exe no tiene firma comercial: Más información → Ejecutar de todos modos. Ya viene explicado en el `LEEME.txt`.
- **Antivirus.** Algunos pueden marcar la app porque captura teclado y mouse en todo el sistema. Si pasa en el laboratorio, agrega una exclusión para la carpeta. Para participantes remotos, avísales con anticipación en la invitación.

**Si cambias la URL o una clave**, vuelve a compilar y reenvía el zip. Para actualizar a un participante, que reemplace los archivos **sin borrar** su carpeta `data\`.

**Sobre la clave de dispositivo dentro del .exe.** Cualquiera con el zip podría extraerla. No es grave: la clave solo filtra tráfico al azar de internet, y lo que protege los datos de cada persona es su código de acceso. Si sospechas un abuso, cambia esa clave en `server/.env`, reinicia el servidor y vuelve a compilar.

## 4c. Protocolo del estudio (intrasujetos)

- **Tres tareas por participante**, una por sesión (S001, S002, S003). La app asigna la tarea; el participante no la elige.
- **Orden contrabalanceado**: las 6 permutaciones posibles se reparten según el número de participante (`processing/study_protocol.py`). Con 30 participantes, cada orden se usa 5 veces y cada tarea aparece 10 veces en cada posición.
- **Línea base intrasujeto**: la transcripción (carga baja) sirve de referencia para normalizar las métricas de cada persona.
- **NASA-TLX** (Raw TLX, 6 dimensiones, 0-100 en pasos de 5) al terminar cada tarea, después de detener la captura. Llega al servidor con cada sesión (`tlx_mental` … `tlx_raw`). Definiciones en español adaptadas de Díaz Ramiro et al. (2010).
- **Cuestionario inicial** (sociodemográfico + ASRS) y **cuestionario final** (p. ej., UEQ-S): formularios externos. La app los abre con el número de participante ya puesto si la URL contiene `{participant_id}`:

```powershell
python scripts/build_exe.py --modalidad remoto --server-url https://TU-URL `
  --formulario-inicial "https://docs.google.com/forms/d/e/XXXX/viewform?usp=pp_url&entry.123456={participant_id}" `
  --formulario-final   "https://docs.google.com/forms/d/e/YYYY/viewform?usp=pp_url&entry.654321={participant_id}"
```

En Google Forms, el enlace prellenado se obtiene en ⋮ → "Obtener enlace prellenado": escribe `{participant_id}` en la pregunta del número de participante y copia el enlace.

**Para crear los dos formularios automáticamente**, usa `scripts/formularios_google.gs` en https://script.google.com (instrucciones al inicio del archivo). Crea el cuestionario inicial (sociodemográfico, consentimiento expreso para datos de salud, diagnóstico autodeclarado, medicación y ASRS) y el final (UEQ-S), e imprime los enlaces prellenados listos para `build_exe.py`. Los reactivos del ASRS y los pares del UEQ-S se crean con texto provisional: reemplázalos por las versiones oficiales en español.

Para pruebas de desarrollo sin protocolo, pon `"task_assignment": "free"` en `config/client_config.json`.

### Respuestas de los cuestionarios en el panel (automático)

Las respuestas de Google Forms pueden llegar solas a tu servidor en cuanto el participante envía el formulario:

1. En tu PC: `python -m server.manage forms-key`. Agrega `FENO_FORMS_KEY` a `server/.env` si falta y la muestra. **Reinicia el servidor.**
2. En script.google.com, pega el `formularios_google.gs` actualizado, escribe esa clave en `CLAVE_FORMULARIOS` y revisa `SERVIDOR_URL`.
3. Ejecuta **una sola vez** la función `instalarEnvioAutomatico`. Google pedirá permiso para "conectarse a un servicio externo".

Desde entonces cada respuesta se envía al momento, y cada hora se reenvían todas por si tu PC estaba apagada (el servidor ignora las repetidas). La app también usa esto: si el servidor ya recibió el cuestionario inicial de un participante, no se lo vuelve a ofrecer; si no, se lo recuerda antes de su primera prueba.

### Respuestas de los cuestionarios en el panel (manual, alternativa)

1. En cada formulario: **Respuestas → Vincular con Hojas de cálculo**.
2. En la hoja: **Archivo → Descargar → Valores separados por comas (.csv)**.
3. Guarda los archivos en `data\questionnaires\` con nombres que empiecen por `inicial` y `final` (por ejemplo, `inicial_2026-10-27.csv`). Si hay varios, el panel usa el más reciente.

El panel muestra el estado de cada participante (tareas completadas y cuestionarios respondidos), el ASRS, el NASA-TLX por tarea, el cruce NASA-TLX × ASRS y el UEQ-S, y permite descargar un **dataset combinado** (una fila por sesión con todo) para el análisis. Las puntuaciones se calculan en `processing/questionnaires.py`. `data/questionnaires/` no se sube a git porque contiene datos de salud.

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

**Respaldo de la base del servidor.** Usa siempre el comando de respaldo: copia en caliente la base (incluido lo que todavía está en `fenotipado_server.db-wal`), la verifica y copia de forma incremental los archivos de `server/uploads/`:

```powershell
python -m server.manage backup
```

Los respaldos quedan en `backups\servidor\` (se conservan los últimos 14). Para guardarlos en otro disco, define `FENO_BACKUP_DIR` en `server/.env`. Guarda también una copia de `server/.env` en un lugar seguro: sin `FENO_SECRET_KEY` los códigos de acceso no se pueden validar. Nunca copies solo el `.db` a mano con el servidor encendido: perderías las sesiones más recientes.

**Arranque automático y respaldo diario.** Doble clic, una sola vez, en `scripts\configurar_inicio_automatico.bat`. Crea dos tareas en el Programador de tareas de Windows: el servidor arranca al iniciar sesión y se hace un respaldo diario a las 23:30 (registro en `backups\respaldos.log`). Si Windows se reinicia por una actualización, el servidor vuelve en cuanto inicies sesión. Para quitarlo: `scripts\quitar_inicio_automatico.bat`.

**Solicitudes ARCO.** Las que registran los participantes en la app llegan también al servidor: `python -m server.manage list-arco`, o en el panel, sección ARCO → "Solicitudes recibidas en el servidor".

**Tareas canceladas.** Si un participante cancela o cierra una tarea antes de terminar, la sesión no se registra y la app le pide repetirla. Los registros crudos del intento se apartan en `data\raw\incompletas\` y la sesión completada lleva la columna `intentos_incompletos`.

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

- [x] **Empaquetar la app como .exe**: ver la sección 4b. Falta probarlo en una PC con Windows distinta a la tuya.
- [x] **Títulos de ventana**: `window_tracker.py` ya no guarda ni imprime el título de la ventana; solo la aplicación y su clasificación. La columna `window_title` se conserva vacía para no cambiar el formato de los archivos. Las sesiones capturadas antes del cambio sí pueden tener títulos: revísalas antes de compartir datos.
- [x] **Aviso de privacidad** (v1.2): institución corregida, sección Transferencias, almacenamiento y transmisión, modalidad remota, portal, títulos de ventana y envío de los registros detallados de la sesión. La app pide aceptar de nuevo a quien aceptó una versión anterior. Cada sesión enviada incluye la versión del aviso aceptada y la fecha (`consent_notice_version`, `consent_timestamp` en tu panel). **Valídalo con la unidad de transparencia y el comité de ética antes de la recolección real.**
- [ ] **Solicitudes ARCO en modalidad remota**: las que se registran en la app se guardan solo en el equipo del participante. Por ahora el manual les pide enviarlas también por correo.
- [ ] **Historial de git**: si alguna vez se versionaron `data/participants/` o `config/session_config.json`, hay que purgarlos con `git filter-repo` y rotar esos códigos.
- [ ] **Rotación de formas del N-Back** (A, B, C): se calcula con el historial local. Si un participante remoto cambia de equipo, la rotación se reinicia.
