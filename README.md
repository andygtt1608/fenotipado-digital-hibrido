# Fenotipado Digital

Software de investigación que registra patrones de interacción con teclado, mouse y ventanas mientras una persona realiza tareas cognitivas en computadora, calcula indicadores de comportamiento y los reúne en un servidor propio para su análisis. Forma parte de la tesis de Andrea Fernanda Pérez Estrada en la Maestría en Informática y Tecnologías Computacionales (MITC) de la Universidad Autónoma de Aguascalientes, bajo la dirección del Dr. Carlos Argelio Arévalo Mercado, y se enmarca en el estudio de fenotipado digital y TDAH.

> [!IMPORTANT]
> Este software es experimental. **No diagnostica TDAH** ni ninguna otra condición, y sus indicadores no sustituyen la evaluación de un profesional de la salud.

## Contenido

- [Qué hace](#qué-hace)
- [Arquitectura](#arquitectura)
- [Protocolo experimental](#protocolo-experimental)
- [Datos e indicadores](#datos-e-indicadores)
- [Instalación y uso](#instalación-y-uso)
- [Estructura del repositorio](#estructura-del-repositorio)
- [Privacidad y seguridad](#privacidad-y-seguridad)
- [Estado y limitaciones](#estado-y-limitaciones)

## Qué hace

- **Aplicación de escritorio (Windows).** Gestiona el consentimiento, el registro de participantes, las tres tareas, el cuestionario NASA-TLX y las solicitudes ARCO.
- **Captura local.** Registra eventos de teclado y mouse y los cambios de aplicación activa mientras dura la tarea.
- **Procesamiento local.** Genera métricas por ventanas de 10 segundos, métricas de uso de aplicaciones y un resumen por sesión.
- **Sincronización.** Envía resúmenes y archivos CSV a una API propia. Si no hay conexión, la sesión queda en cola y se reenvía después.
- **Portal del participante.** Cada persona consulta únicamente sus resultados con su código de acceso.
- **Panel del investigador.** Muestra el seguimiento de la muestra, los cuestionarios, las comparaciones entre tareas, la exportación del dataset y la gestión ARCO.

## Arquitectura

El despliegue es híbrido. La captura ocurre en el equipo de cada participante, porque `pynput` y `win32gui` requieren acceso al sistema operativo. El servidor corre en la computadora de la investigadora y se publica a internet mediante un túnel HTTPS. El panel del investigador solo escucha en `127.0.0.1`.

```mermaid
flowchart TB
    subgraph EQ["Equipo del participante (Windows)"]
        APP["App de escritorio<br/>main.py"]
        TASKS["Tareas cognitivas<br/>tasks/"]
        TLX["NASA-TLX<br/>nasa_tlx.py"]
        CAP["Captura<br/>logger_v2.py<br/>window_tracker.py"]
        RAW[("data/raw/<br/>eventos crudos")]
        PIPE["Pipeline<br/>run_pipeline.py"]
        PROC[("data/processed/<br/>métricas y resúmenes")]
        SYNC["Cliente API<br/>api_client.py"]
        QUEUE[("data/pending_sync/<br/>cola sin conexión")]

        APP -->|inicia| TASKS
        APP -->|inicia y detiene| CAP
        APP -->|al terminar la tarea| TLX
        APP -->|ejecuta| PIPE
        CAP --> RAW
        RAW --> PIPE
        TASKS --> PROC
        TLX --> PROC
        PIPE --> PROC
        APP -->|sesiones y ARCO| SYNC
        PROC --> SYNC
        RAW --> SYNC
        SYNC <-->|reintentos| QUEUE
    end

    TUN{{"Túnel HTTPS<br/>Tailscale Funnel o Cloudflare Tunnel"}}

    subgraph SRV["Computadora de la investigadora"]
        API["API FastAPI<br/>server/api.py<br/>127.0.0.1:8000"]
        PORTAL["Portal del participante<br/>/portal"]
        DB[("SQLite<br/>fenotipado_server.db")]
        UP[("server/uploads/<br/>CSV por sesión")]
        DASH["Panel del investigador<br/>researcher_dashboard.py<br/>127.0.0.1:8501"]
        ADM["Administración<br/>server/manage.py"]

        API --> DB
        API --> UP
        API --- PORTAL
        DB -->|solo lectura| DASH
        UP --> DASH
        ADM <--> DB
        ADM -->|respaldo y cancelación| UP
    end

    BROWSER["Navegador del participante"]
    FORMS["Google Forms + Apps Script<br/>cuestionarios inicial y final"]
    INV(["Investigadora"])

    SYNC -->|clave de dispositivo y código de acceso| TUN
    BROWSER -->|código de acceso| TUN
    FORMS -->|clave de formularios| TUN
    TUN --> API
    APP -.->|abre en el navegador| FORMS
    INV -->|solo acceso local| DASH
    INV --> ADM
```

### Flujo de una sesión

1. La persona acepta el aviso de privacidad y se registra. El servidor asigna el identificador (`P012`) y el código de acceso.
2. La app asigna la tarea que corresponde e inicia el registro de teclado, mouse y ventanas junto con la tarea.
3. Al terminar, detiene la captura y presenta el NASA-TLX.
4. El pipeline calcula las métricas y el resumen de la sesión.
5. La app registra la sesión, la envía al servidor y crea un respaldo local.

Una tarea cancelada o interrumpida no cuenta como sesión. Sus registros se apartan en `data/raw/incompletas/` y la persona repite la misma tarea.

### Superficies del servidor

| Ruta | Uso | Autenticación |
|---|---|---|
| `GET /health` | Estado del servidor | Ninguna |
| `POST /api/participants` | Registro de participante | Clave de dispositivo |
| `POST /api/participants/verify` | Verificación del código | Clave de dispositivo y código |
| `POST /api/sessions` | Resumen de sesión | Clave de dispositivo y código |
| `PUT /api/sessions/{pid}/{sid}/files/{nombre}` | Archivos CSV de la sesión | Clave de dispositivo y código |
| `POST /api/arco` | Solicitudes ARCO | Clave de dispositivo y código |
| `POST /api/forms/{inicial\|final}` | Respuestas de Google Forms | Clave de formularios |
| `/portal` | Resultados propios | Código de acceso y cookie firmada |
| `GET /api/me/sessions` | Sesiones propias en JSON | Cookie del portal |

## Protocolo experimental

El diseño es intrasujetos. Cada participante realiza las tres tareas, una por sesión (`S001` a `S003`). El orden se asigna con contrabalanceo completo de las 6 permutaciones según el número de participante ([`study_protocol.py`](processing/study_protocol.py)).

| Tarea | Carga asignada en el diseño | Configuración actual |
|---|---|---|
| Transcripción | Baja (línea base) | Copia de un texto, 90 s |
| Lectura comprensiva | Media | Lectura con preguntas, 120 s |
| N-Back | Alta | 1-back, 20 estímulos, formas A, B y C |

Instrumentos asociados:

- **NASA-TLX en su modalidad Raw TLX**, con 6 dimensiones de 0 a 100, aplicado al terminar cada tarea (Hart & Staveland, 1988; Hart, 2006). Las definiciones en español se adaptan de Díaz Ramiro et al. (2010).
- **Cuestionario inicial** con datos sociodemográficos y la escala ASRS v1.1, usada como autorreporte de síntomas y no como diagnóstico.
- **Cuestionario final** UEQ-S sobre la experiencia de uso.

Los formularios se generan con [`formularios_google.gs`](scripts/formularios_google.gs). Los reactivos del ASRS y del UEQ-S se crean con texto provisional y deben reemplazarse por las versiones oficiales en español antes de usarse con participantes.

## Datos e indicadores

### Archivos generados

| Archivo | Contenido |
|---|---|
| `data/raw/session_*.csv` | Eventos de teclado y mouse con marca de tiempo |
| `data/raw/window_session_*.csv` | Cambios de aplicación activa y su clasificación |
| `data/processed/*_features_10s_v2.csv` | Métricas de teclado y mouse por ventana de 10 s |
| `data/processed/*_window_features.csv` | Cambios y tiempos por categoría de aplicación |
| `data/processed/tasks/` | Resultados de cada tarea |
| `data/processed/questionnaires/` | Respuestas del NASA-TLX |
| `data/processed/summaries/summary_*.csv` | Resumen por participante, sesión y tarea |

Las métricas por ventana incluyen frecuencia de tecleo, tiempos de pulsación y de transición entre teclas, pausas, proporción de borrados, distancia, velocidad y aceleración del cursor, inactividad, clics y desplazamiento.

### Indicadores del resumen

| Indicador | Cálculo actual (escala 0 a 100) |
|---|---|
| `iad_score` (continuidad de la interacción) | 100 − 50 × proporción de ventanas con baja interacción − 25 × proporción media de inactividad del mouse |
| `behavioral_load_score` | Suma ponderada cuyos componentes cambian según la tarea (ver abajo) |
| `activity_score` | Densidad media de interacción, limitada a 100 |

| Tarea | Componentes de `behavioral_load_score` (peso) |
|---|---|
| Transcripción | Pausas (30), correcciones (30), transición entre teclas (25), inactividad (15) |
| Lectura | Errores (40), inactividad (35), baja interacción (25) |
| N-Back | Errores (40), falsas alarmas (20), omisiones (20), tiempo de reacción (20) |

Estos indicadores son heurísticos y están en etapa experimental. La definición vigente está en [`session_summary.py`](processing/session_summary.py).

## Instalación y uso

### Requisitos

- Python 3.10 o posterior.
- Windows para la aplicación de captura y para compilar el ejecutable.
- Tailscale o Cloudflare Tunnel para recibir datos desde otros equipos.

| Archivo de dependencias | Uso |
|---|---|
| `requirements-server.txt` | API y panel del investigador |
| `requirements-client.txt` | Aplicación de captura |
| `requirements-build.txt` | Compilación del ejecutable |
| `requirements.txt` | Entorno completo de desarrollo (servidor y cliente) |

### Prueba local en una sola computadora

Los comandos usan PowerShell y se ejecutan desde la raíz del proyecto.

**1. Preparar el entorno y el servidor**

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

python -m server.manage init
```

El comando `init` crea `server/.env` y muestra las claves de dispositivo. Como la prueba local no usa HTTPS, cambia temporalmente `FENO_COOKIE_SECURE=false` en ese archivo.

**2. Verificar y arrancar el servidor**

```powershell
python scripts/verificar_servidor.py   # servidor temporal, no toca tus datos
python -m server.run                   # http://127.0.0.1:8000
```

**3. Configurar y abrir la aplicación** (en otra terminal con el entorno activado)

```powershell
copy config\client_config.example.json config\client_config.json
```

En `config/client_config.json` define `"server_url": "http://127.0.0.1:8000"` y pega en `device_key` la clave `laboratorio`. Después ejecuta:

```powershell
python main.py
```

**4. Abrir el panel del investigador**

```powershell
python -m streamlit run researcher_dashboard.py --server.address 127.0.0.1 --server.port 8501
```

Para revisar una sola sesión a partir de sus archivos CSV está disponible `streamlit run app_dashboard.py`.

Al terminar las pruebas, regresa `FENO_COOKIE_SECURE=true`.

### Despliegue y distribución

La guía completa está en [**DESPLIEGUE.md**](DESPLIEGUE.md) e incluye el túnel, la configuración de equipos, los formularios, los respaldos y las solicitudes ARCO.

Para compilar el paquete que reciben los participantes, una vez fijada la URL pública:

```powershell
pip install -r requirements-client.txt -r requirements-build.txt
python scripts/build_exe.py --modalidad remoto --server-url https://TU-URL-DEL-TUNEL
```

La fase por defecto es `prepilot`. Para la recolección real se agrega `--fase pilot`. Los enlaces a los cuestionarios se indican con `--formulario-inicial` y `--formulario-final`.

### Administración del servidor

| Comando (`python -m server.manage ...`) | Función |
|---|---|
| `init` | Crea `server/.env` con claves nuevas |
| `list` | Lista participantes y número de sesiones |
| `new-participant --count 5` | Pre-registra participantes |
| `import-registry` | Importa el registro local existente |
| `forms-key` | Muestra o crea la clave de los formularios |
| `list-arco` | Lista las solicitudes ARCO recibidas |
| `backup` | Respalda y verifica la base y los archivos |
| `cancel P012` | Borra en el servidor las sesiones y archivos de un participante |

## Estructura del repositorio

```text
.
├── main.py                    # Aplicación de escritorio
├── run_pipeline.py            # Orquesta el procesamiento de la última sesión
├── app_dashboard.py           # Panel de una sesión
├── researcher_dashboard.py    # Panel del investigador
├── logger/                    # Captura de teclado, mouse y ventanas
├── tasks/                     # Transcripción, lectura y N-Back
├── processing/                # Métricas, protocolo, cuestionarios,
│                              # sincronización, consentimiento, ARCO y respaldos
├── server/                    # API, portal, base de datos y administración
├── scripts/                   # Compilación, verificación y tareas de Windows
├── config/                    # Ejemplo de configuración del cliente
├── privacy/                   # Aviso de privacidad
├── DESPLIEGUE.md              # Guía de despliegue híbrido
└── FenotipadoDigital.spec     # Especificación de PyInstaller
```

`main_old.py` es una versión anterior de la aplicación que se conserva como referencia.

## Privacidad y seguridad

El tratamiento de datos se describe en el [**aviso de privacidad**](privacy/privacy_notice.txt), que también indica cómo ejercer los derechos ARCO.

- El registrador guarda la categoría de cada tecla (por ejemplo, alfanumérica, espacio o borrado) en lugar del texto escrito.
- Los títulos de ventana se usan en memoria para clasificar y no se guardan.
- Los registros detallados de cada sesión **sí se envían al servidor** de forma predeterminada. Se controla con `upload_raw_files`.
- El servidor guarda un HMAC-SHA256 del código de acceso, no el código.
- El portal usa cookies firmadas con caducidad, y la API limita los intentos fallidos.
- El servidor y los paneles escuchan en `127.0.0.1`. Solo debe publicarse el puerto 8000.

### Antes de subir cambios

No deben versionarse `server/.env`, `config/client_config.json`, la base de datos, `server/uploads/`, los respaldos ni los datos de participantes. El archivo `.gitignore` cubre estas rutas, pero conviene revisar `git status` antes de cada *commit*.

Si se pierde o cambia `FENO_SECRET_KEY`, los códigos de acceso existentes dejan de funcionar. Respalda `server/.env` en un lugar seguro y separado del repositorio.

## Estado y limitaciones

El proyecto está en fase de prepiloto.

- Los indicadores no tienen validación clínica ni psicométrica.
- `behavioral_load_score` usa componentes distintos en cada tarea, por lo que sus valores no son directamente comparables entre tareas.
- Las ventanas de 10 s sin ningún evento no se marcan actualmente como baja interacción, así que `iad_score` puede sobrestimar la continuidad.
- Las métricas de ventanas se generan y envían, pero no intervienen en los tres indicadores del resumen.
- La clasificación de aplicaciones distractoras depende de una lista fija en [`window_tracker.py`](logger/window_tracker.py).
- La rotación de formas del N-Back se calcula con el historial local y se reinicia si la persona cambia de equipo.
- El ejecutable no tiene firma comercial, por lo que Windows o el antivirus pueden mostrar advertencias.

## Referencias

- Díaz Ramiro, E., Rubio Valdehita, S., Martín García, J., & Luceño Moreno, L. (2010). Estudio psicométrico del índice de carga mental NASA-TLX con una muestra de trabajadores españoles. *Revista de Psicología del Trabajo y de las Organizaciones, 26*(3), 191-199.
- Hart, S. G. (2006). NASA-Task Load Index (NASA-TLX); 20 years later. *Proceedings of the Human Factors and Ergonomics Society Annual Meeting, 50*(9), 904-908.
- Hart, S. G., & Staveland, L. E. (1988). Development of NASA-TLX (Task Load Index): Results of empirical and theoretical research. *Advances in Psychology, 52*, 139-183.
