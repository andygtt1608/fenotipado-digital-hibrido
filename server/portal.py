"""
Páginas HTML del portal del participante.

Sin plantillas externas ni JavaScript: HTML generado en el servidor
con todos los valores escapados. El participante solo ve sus propias
sesiones (la consulta se filtra por el participant_id de su cookie).
"""

from __future__ import annotations

from html import escape


TASK_LABELS = {
    "transcription": "Transcripción",
    "reading": "Lectura comprensiva",
    "nback": "N-Back",
}

QUALITY_LABELS = {
    "adequate": "Adecuada",
    "good": "Adecuada",
    "limited": "Limitada",
}

INDICATORS = [
    (
        "iad_score",
        "Continuidad de interacción",
        "Qué tan continua fue tu interacción con teclado y mouse durante la tarea. "
        "Valores altos indican menos periodos sin actividad.",
    ),
    (
        "behavioral_load_score",
        "Carga conductual",
        "Estimación del esfuerzo observado en tu forma de interactuar "
        "(pausas, correcciones, ritmo) en relación con la tarea.",
    ),
    (
        "activity_score",
        "Actividad",
        "Densidad de eventos de teclado y mouse por unidad de tiempo.",
    ),
]


STYLE = """
:root {
  --bg: #f6f7f9; --card: #ffffff; --text: #1d2330; --muted: #5d6677;
  --line: #e3e6ec; --accent: #2f5bd3; --accent-soft: #e6ecfb;
  --warn-bg: #fff6e0; --warn-text: #6b4b00; --error: #b42318;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #12151b; --card: #1b2029; --text: #e7eaf0; --muted: #9aa3b2;
    --line: #2b3240; --accent: #7c9cf5; --accent-soft: #24304d;
    --warn-bg: #3a2f12; --warn-text: #f3d48a; --error: #f97066;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font: 16px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}
main { max-width: 860px; margin: 0 auto; padding: 32px 16px 64px; }
header { display: flex; justify-content: space-between; align-items: baseline;
  gap: 16px; flex-wrap: wrap; margin-bottom: 24px; }
h1 { font-size: 1.5rem; margin: 0; }
h2 { font-size: 1.1rem; margin: 0 0 12px; }
p { margin: 0 0 12px; }
.muted { color: var(--muted); font-size: .92rem; }
.card { background: var(--card); border: 1px solid var(--line);
  border-radius: 12px; padding: 20px; margin-bottom: 16px; }
.notice { background: var(--warn-bg); color: var(--warn-text);
  border-radius: 10px; padding: 14px 16px; margin-bottom: 20px; font-size: .95rem; }
label { display: block; font-weight: 600; margin-bottom: 6px; }
input[type=text] { width: 100%; padding: 12px; font-size: 1.1rem; letter-spacing: .08em;
  border: 1px solid var(--line); border-radius: 8px; background: var(--bg); color: var(--text);
  text-transform: uppercase; }
button { margin-top: 14px; padding: 11px 18px; font-size: 1rem; border: 0;
  border-radius: 8px; background: var(--accent); color: #fff; cursor: pointer; }
button.link { background: none; color: var(--accent); padding: 0; margin: 0; }
.error { color: var(--error); margin-top: 10px; }
.session-head { display: flex; justify-content: space-between; flex-wrap: wrap;
  gap: 8px; margin-bottom: 14px; }
.tag { background: var(--accent-soft); color: var(--accent); border-radius: 999px; white-space: nowrap; align-self: flex-start;
  padding: 2px 10px; font-size: .85rem; font-weight: 600; }
.metric { margin-bottom: 12px; }
.metric-row { display: flex; justify-content: space-between; font-size: .95rem; }
.bar { height: 8px; background: var(--line); border-radius: 999px; overflow: hidden; margin-top: 4px; }
.bar span { display: block; height: 100%; background: var(--accent); }
dl { display: grid; grid-template-columns: max-content 1fr; gap: 6px 14px; margin: 0; }
dt { font-weight: 600; } dd { margin: 0; color: var(--muted); }
"""


def _page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{escape(title)}</title>
<style>{STYLE}</style>
</head>
<body><main>{body}</main></body>
</html>"""


DISCLAIMER = (
    "Estos resultados describen patrones de interacción observados durante "
    "las tareas del estudio. <strong>No constituyen un diagnóstico</strong> de "
    "TDAH ni de ninguna otra condición, y no sustituyen la evaluación de un "
    "profesional de la salud."
)


def login_page(error: str | None = None, blocked: bool = False) -> str:
    message = ""

    if blocked:
        message = (
            '<p class="error">Demasiados intentos fallidos. '
            "Espera unos minutos antes de volver a intentarlo.</p>"
        )
    elif error:
        message = f'<p class="error">{escape(error)}</p>'

    body = f"""
<header><h1>Fenotipado Digital · Mis resultados</h1></header>
<div class="card">
  <h2>Ingresa tu código de acceso</h2>
  <p class="muted">Es el código de 8 caracteres (por ejemplo, ABCD-2345) que
  recibiste al registrarte en la aplicación del estudio.</p>
  <form method="post" action="/portal/login" autocomplete="off">
    <label for="access_code">Código de acceso</label>
    <input id="access_code" name="access_code" type="text" maxlength="12"
           required autofocus spellcheck="false">
    <button type="submit">Ver mis resultados</button>
  </form>
  {message}
</div>
<p class="muted">Solo puedes consultar tus propias sesiones. Si perdiste tu
código, contacta al equipo de investigación.</p>
"""
    return _page("Mis resultados · Fenotipado Digital", body)


def _fmt_score(value) -> tuple[str, float]:
    try:
        number = max(0.0, min(100.0, float(value)))
        return f"{number:.0f}", number
    except (TypeError, ValueError):
        return "—", 0.0


def _fmt_duration(seconds) -> str:
    try:
        total = int(round(float(seconds)))
    except (TypeError, ValueError):
        return "—"

    minutes, secs = divmod(total, 60)
    return f"{minutes} min {secs:02d} s"


def results_page(participant_id: str, sessions: list[dict]) -> str:
    if not sessions:
        sessions_html = """
<div class="card">
  <p>Aún no hay sesiones registradas en el servidor para tu código.</p>
  <p class="muted">Si acabas de terminar una tarea, la aplicación puede tardar
  unos minutos en enviar los resultados.</p>
</div>"""
    else:
        cards = []

        for session in sessions:
            metrics = []

            for key, label, help_text in INDICATORS:
                shown, width = _fmt_score(session.get(key))
                metrics.append(f"""
  <div class="metric" title="{escape(help_text)}">
    <div class="metric-row"><span>{escape(label)}</span><strong>{shown} / 100</strong></div>
    <div class="bar"><span style="width:{width:.0f}%"></span></div>
  </div>""")

            task = TASK_LABELS.get(session.get("task_type") or "", session.get("task_type") or "—")
            quality = QUALITY_LABELS.get(
                session.get("observation_quality") or "",
                session.get("observation_quality") or "—",
            )
            received = (session.get("received_at") or "")[:10]

            cards.append(f"""
<div class="card">
  <div class="session-head">
    <h2>Sesión {escape(session.get("session_id") or "")} · {escape(task)}</h2>
    <span class="tag">{escape(received)}</span>
  </div>
  {''.join(metrics)}
  <dl>
    <dt>Duración observada</dt><dd>{escape(_fmt_duration(session.get("observed_duration_sec")))}</dd>
    <dt>Calidad de la observación</dt><dd>{escape(quality)}</dd>
  </dl>
</div>""")

        sessions_html = "".join(cards)

    glossary = "".join(
        f"<dt>{escape(label)}</dt><dd>{escape(help_text)}</dd>"
        for _, label, help_text in INDICATORS
    )

    body = f"""
<header>
  <h1>Mis resultados</h1>
  <form method="post" action="/portal/logout">
    <span class="muted">Participante {escape(participant_id)} · </span>
    <button class="link" type="submit">Cerrar sesión</button>
  </form>
</header>
<div class="notice">{DISCLAIMER}</div>
{sessions_html}
<div class="card">
  <h2>¿Qué significa cada indicador?</h2>
  <dl>{glossary}</dl>
</div>
<p class="muted">Para ejercer tus derechos de acceso, rectificación, cancelación
u oposición (ARCO), usa la opción correspondiente en la aplicación del estudio
o contacta al equipo de investigación.</p>
"""
    return _page("Mis resultados · Fenotipado Digital", body)
