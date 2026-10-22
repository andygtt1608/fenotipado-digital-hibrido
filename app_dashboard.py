import streamlit as st
import pandas as pd
import plotly.express as px
from pandas.errors import EmptyDataError
from pathlib import Path
from processing.load_all_summaries import load_summaries

st.set_page_config(page_title="Fenotipado Digital", layout="wide")

st.title("Prototipo de Fenotipado Digital")
st.write("Análisis de interacción teclado-mouse, ventanas activas y biomarcadores digitales.")

st.warning(
    "⚠️ Importante: este prototipo es una herramienta experimental de investigación. "
    "Los resultados mostrados describen patrones de interacción observados durante las tareas "
    "y no constituyen un diagnóstico de TDAH ni sustituyen una evaluación realizada por "
    "profesionales de la salud."
)

features_file = st.file_uploader(
    "Sube el archivo features_10s_v2.csv",
    type=["csv"],
    key="features"
)

window_file = st.file_uploader(
    "Opcional: sube el archivo window_features.csv",
    type=["csv"],
    key="window"
)

if not features_file:
    st.info("Sube primero el archivo session_..._features_10s_v2.csv.")
    st.stop()

try:
    df = pd.read_csv(features_file)
except EmptyDataError:
    st.error("El archivo features está vacío. Genera otra sesión o vuelve a ejecutar run_pipeline.py.")
    st.stop()

if df.empty:
    st.error("El archivo features no contiene filas.")
    st.stop()

df["time_sec"] = df["win_start_ms"] / 1000

participant_id =(
    str(df["participant_id"].iloc[0])
    if "participant_id" in df.columns
    else "unknown"
)

session_id =(
    str(df["session_id"].iloc[0])
    if "session_id" in df.columns
    else "unknown"
)

task_type =(
    str(df["task"].iloc[0])
    if "task" in df.columns
    else "unknown"
)

task_difficulty = (
    str(df["task_difficulty"].iloc[0])
    if "task_difficulty" in df.columns
    else "unknown"
)

summary_df = load_summaries(
    participant_id=participant_id
)

current_summary = pd.DataFrame()

if not summary_df.empty:
    current_summary = summary_df[
        (summary_df["participant_id"].astype(str) == participant_id)
        & (summary_df["session_id"].astype(str) == session_id)
        & (summary_df["task_type"].astype(str) == task_type)
    ]

behavioral_load_score = 0.0

behavioral_load_level = "sin datos"

if not current_summary.empty:

    if "behavioral_load_score" in current_summary.columns:
        behavioral_load_score = float(
            current_summary["behavioral_load_score"].iloc[0]
        )

    if "behavioral_load_interpretation" in current_summary.columns:
        behavioral_load_level = str(
            current_summary["behavioral_load_interpretation"].iloc[0]
        )

wdf = None
if window_file:
    try:
        wdf = pd.read_csv(window_file)
        if wdf.empty:
            st.warning("El archivo window_features está vacío. Se omitirá la sección de distractores.")
            wdf = None
    except EmptyDataError:
        st.warning("El archivo window_features está vacío o no tiene columnas. Se omitirá la sección de distractores.")
        wdf = None
    except Exception as e:
        st.warning(f"No se pudo leer window_features: {e}")
        wdf = None

load_translation = {
    "low": "baja",
    "medium": "media",
    "high": "alta",
    "sin datos": "sin datos"
}

behavioral_load_level_es = load_translation.get(
    behavioral_load_level.lower(),
    behavioral_load_level
)

difficulty_translation = {
    "low": "BAJA",
    "medium": "MEDIA",
    "high": "ALTA",
    "unknown": "SIN DATOS"
}

task_difficulty_es = difficulty_translation.get(
    task_difficulty.lower(),
    task_difficulty.upper()
)

st.subheader("Resumen general")

col1, col2, col3, col4 = st.columns(4)

col1.metric("Ventanas analizadas", len(df))
col2.metric("Teclas totales", int(df["keys_press_count"].sum()))
col3.metric("Movimientos mouse", int(df["mouse_move_count"].sum()))

if "low_interaction_flag" in df.columns:
    low_interaction_total = int(df["low_interaction_flag"].sum())
elif "possible_inattention_flag" in df.columns:
    # Compatibilidad con sesiones antiguas
    low_interaction_total = int(df["possible_inattention_flag"].sum())
else:
    low_interaction_total = 0
col4.metric("Ventanas de baja interacción", low_interaction_total)

#attention_score = max(
#    0,
#    min(
#        100,
#        100
#        - (df["possible_inattention_flag"].mean() * 40)
#        - (df["mouse_idle_ratio"].mean() * 30)
#    )
#)

interaction_continuity_score = None
iad_score = None

if not current_summary.empty:

    if "interaction_continuity_score" in current_summary.columns:
        value = current_summary["interaction_continuity_score"].iloc[0]

    if pd.notna(value):
        interaction_continuity_score = float(value)
        iad_score = interaction_continuity_score

activity_score = max(
    0,
    min(
        100,
        df["interaction_density"].mean()
    )
)

distraction_score = 0
if wdf is not None and "distractor_ratio" in wdf.columns:
    distraction_score = min(
        100,
        float(wdf["distractor_ratio"].iloc[0]) * 100
    )

st.subheader("Perfil de la sesión")

st.info(
    "El indicador conductual de carga representa una estimación experimental "
    "derivada del desempeño y de patrones de interacción. "
     "No constituye una medición clínica directa de carga cognitiva."
)

st.caption(
    f"Carga experimental asignada: {task_difficulty_es} · " 
    f"Respuesta conductual observada: {behavioral_load_level_es.upper()}"
)

st.caption(
    "Los indicadores de continuidad de interacción, distracción y "
    "respuesta conductual mostrados son estimaciones experimentales "
    "y no deben interpretarse como indicadores diagnósticos de TDAH."
)

p1, p2, p3, p4  = st.columns(4)

with p1:
    st.write("**Continuidad de interacción (IAD)**")

    if interaction_continuity_score is not None:
        st.progress(interaction_continuity_score / 100)
        st.write(f"{interaction_continuity_score:.1f}/100")
    else:
        st.write("Sin datos")

with p2:
    st.write("**Distracción**")
    st.progress(distraction_score / 100)
    st.write(f"{distraction_score:.1f}%")

with p3:
    st.write("**Carga conductual**")
    st.progress(behavioral_load_score / 100)
    st.write(f"{behavioral_load_score:.1f}/100")

with p4:
    st.write("**Actividad general**")
    st.progress(activity_score / 100)
    st.write(f"{activity_score:.1f}%")

#with p5:

#    acc_mean = (
#        df["mouse_acceleration_mean_px_s2"].mean()
#        if "mouse_acceleration_mean_px_s2" in df.columns
#        else 0
#    )

#    st.write("**Aceleración Mouse**")
#    st.metric(
#        "",
#        f"{acc_mean:.2f}"
#    )

st.caption(
    "El IAD es un indicador experimental de continuidad de interacción "
    "durante la tarea. No representa un porcentaje real de atención "
    "ni una medición clínica."
)

if interaction_continuity_score is None:
    continuity_level = "sin datos"
elif interaction_continuity_score >= 75:
    continuity_level = "alta"
elif interaction_continuity_score >= 50:
    continuity_level = "media"

else:
    continuity_level = "baja"

if distraction_score >= 50:
    distraction_level = "alta"
elif distraction_score >= 25:
    distraction_level = "media"
else:
    distraction_level = "baja"

st.subheader("Índice de Atención Digital (IAD)")

st.caption(
    "Indicador experimental de continuidad de interacción derivado de "
    "patrones registrados durante la tarea. Se utiliza para observar "
    "variaciones entre ejecuciones y no representa un porcentaje clínico "
    "de atención."
)

col_iad1, col_iad2 = st.columns([1, 3])

if iad_score is not None:

    with col_iad1:
        st.metric(
            "IAD experimental",
            f"{iad_score:.1f}/100"
        )

    with col_iad2:
        st.progress(iad_score / 100)

    if iad_score >= 75:
        st.success(
            "Durante esta sesión se observó una continuidad de interacción alta."
        )

    elif iad_score >= 50:
        st.warning(
            "Durante esta sesión se observó una continuidad de interacción moderada."
        )

    else:
        st.info(
            "Durante esta sesión se observó una continuidad de interacción baja."
        )

else:
    st.info(
        "Esta sesión corresponde a una versión anterior del indicador "
        "o no contiene un IAD calculado con la metodología actual."
    )

st.success(
    f"Perfil conductual de la sesión: continuidad de interacción "
    f"{continuity_level}, distracción {distraction_level} y "
    f"respuesta conductual de carga {behavioral_load_level_es}."
) 

st.subheader("Actividad de escritura")
fig1 = px.line(df, x="time_sec", y="typing_rate_keys_per_min")
st.plotly_chart(fig1, use_container_width=True)

st.subheader("Actividad del mouse")
fig2 = px.line(df, x="time_sec", y="mouse_move_count")
st.plotly_chart(fig2, use_container_width=True)

st.subheader("Aceleración del mouse")

if "mouse_acceleration_mean_px_s2" in df.columns:

    fig_acc = px.line(
        df,
        x="time_sec",
        y="mouse_acceleration_mean_px_s2",
        title="Aceleración promedio del mouse"
    )

    st.plotly_chart(
        fig_acc,
        use_container_width=True
    )

st.subheader("Densidad de interacción")
fig3 = px.line(df, x="time_sec", y="interaction_density")
st.plotly_chart(fig3, use_container_width=True)

st.subheader("Señales de esfuerzo durante escritura")
if "possible_typing_strain_flag" in df.columns:
    fig4 = px.bar(
        df, 
        x="time_sec", 
        y="possible_typing_strain_flag",
        title="Patrones de escritura con pausas, correcciones o flight time elevados"
    )
    st.plotly_chart(
        fig4, 
        use_container_width=True
    )
else:
    st.info(
        "Esta sesión no contiene señales de esfuerzo específicas de escritura."
    )

st.subheader("Distracciones digitales")

if wdf is not None:
    d1, d2, d3, d4 = st.columns(4)

    d1.metric("Cambios de ventana", int(wdf["window_change_count"].iloc[0]))
    d2.metric("Posibles distractores", int(wdf["possible_distractor_count"].iloc[0]))
    d3.metric("Tiempo en distractores", f'{round(wdf["time_in_distractor_ms"].iloc[0] / 1000, 2)} s')
    d4.metric("Ratio distractor", f'{round(wdf["distractor_ratio"].iloc[0] * 100, 1)}%')

    st.write("**Aplicación más frecuente:**", wdf["top_app"].iloc[0])
    st.write("**Distractor principal:**", wdf["top_distractor_app"].iloc[0])

    distractor_summary = pd.DataFrame({
        "Métrica": ["Tiempo en tarea", "Tiempo en distractores", "Otros"],
        "Proporción": [
            float(wdf["task_related_ratio"].iloc[0]),
            float(wdf["distractor_ratio"].iloc[0]),
            float(wdf["other_ratio"].iloc[0])
        ]
    })

    fig5 = px.bar(
        distractor_summary,
        x="Métrica",
        y="Proporción",
        title="Distribución del tiempo por tipo de ventana"
    )
    st.plotly_chart(fig5, use_container_width=True)
else:
    st.info("Sube el archivo window_session_..._window_features.csv para visualizar distractores.")

st.subheader("Timeline experimental")

timeline_events = []

for _, row in df.iterrows():
    time_sec = row["win_start_ms"] / 1000

    low_interaction_value = row.get(
        "low_interaction_flag",
        row.get("possible_inattention_flag", 0)
    )
    if low_interaction_value == 1:
        timeline_events.append({
            "Tiempo (s)": time_sec,
            "Evento": "Baja interacción",
            "Detalle": (
                "Baja actividad observable de teclado/mouse "
                "durante esta ventana"
            )
        })

    if row.get("possible_typing_strain_flag", 0) == 1:
        timeline_events.append({
            "Tiempo (s)": time_sec,
            "Evento": "Esfuerzo de escritura",
            "Detalle": "Pausas, correcciones o flight time elevados"
        })

    if row.get("pause_count_1s", 0) >= 2:
        timeline_events.append({
            "Tiempo (s)": time_sec,
            "Evento": "Pausas frecuentes",
            "Detalle": f"{int(row['pause_count_1s'])} pausas mayores a 1s"
        })

    if row.get("backspace_ratio", 0) >= 0.20:
        timeline_events.append({
            "Tiempo (s)": time_sec,
            "Evento": "Alta corrección",
            "Detalle": f"Backspace ratio: {row['backspace_ratio']}"
        })

if timeline_events:
    timeline_df = pd.DataFrame(timeline_events)

    fig_timeline = px.scatter(
        timeline_df,
        x="Tiempo (s)",
        y="Evento",
        hover_data=["Detalle"],
        title="Eventos relevantes durante la sesión"
    )

    st.plotly_chart(fig_timeline, use_container_width=True)
    st.dataframe(timeline_df)
else:
    st.success("No se detectaron eventos relevantes en esta sesión.")

st.subheader("Mi evolución")

if not summary_df.empty:

    participant_sessions = summary_df.copy()

    # Extraer número de sesión para ordenar S001, S002, S003...

    participant_sessions["session_number"] = (
        participant_sessions["session_id"]
        .astype(str)
        .str.replace("S", "", regex=False)
    )

    participant_sessions["session_number"] = pd.to_numeric(
        participant_sessions["session_number"],
        errors="coerce"
    )

    participant_sessions = participant_sessions.sort_values(
        "session_number"
    )

    total_sessions = (
        participant_sessions["session_id"]
        .astype(str)
        .nunique()
    )

    first_session = (
        participant_sessions["session_id"].iloc[0]
        if total_sessions > 0
        else "-"
    )

    last_session = (
        participant_sessions["session_id"].iloc[-1]
        if total_sessions > 0
        else "-"
    )

    m1, m2, m3 = st.columns(3)

    m1.metric(
        "Sesiones registradas",
        total_sessions
    )

    m2.metric(
        "Primera sesión",
        first_session
    )

    m3.metric(
        "Sesión más reciente",
        last_session
    )

    st.caption(
        f"Resultados históricos correspondientes únicamente al participante {participant_id}."
    )

    # --------------------------
    # Evolución de atención
    # --------------------------

    if "interaction_continuity_score" in participant_sessions.columns:

        continuity_history = participant_sessions[
            participant_sessions["interaction_continuity_score"].notna()
        ].copy()

        if not continuity_history.empty:
            fig_continuity_history = px.line(
                continuity_history,
                x="session_id",
                y="interaction_continuity_score",
                markers=True,
                color="task_type",
                title="Evolución del IAD experimental"
            )

            fig_continuity_history.update_yaxes(
                range=[0, 100],
                title="IAD experimental"
            )

            st.plotly_chart(
                fig_continuity_history,
                use_container_width=True
            )

            st.caption(
                "Solo se incluyen sesiones calculadas con la metodología "
                "actual del IAD. Los valores permiten observar cambios en "
                "la continuidad de interacción y no representan porcentajes "
                "de atención."
            )

    # --------------------------
    # Evolución de carga conductual
    # --------------------------

    if "behavioral_load_score" in participant_sessions.columns:

        fig_load_history = px.line(
            participant_sessions,
            x="session_id",
            y="behavioral_load_score",
            markers=True,
            color="task_type",
            title="Evolución del indicador conductual de carga"
        )

        fig_load_history.update_yaxes(
            range=[0, 100]
        )

        st.plotly_chart(
            fig_load_history,
            use_container_width=True
        )

    # --------------------------
    # Evolución de actividad
    # --------------------------

    if "activity_score" in participant_sessions.columns:

        fig_activity_history = px.line(
            participant_sessions,
            x="session_id",
            y="activity_score",
            markers=True,
            color="task_type",
            title="Evolución de la actividad de interacción"
        )

        fig_activity_history.update_yaxes(
            range=[0, 100]
        )

        st.plotly_chart(
            fig_activity_history,
            use_container_width=True
        )

    # --------------------------
    # Comparación por tarea
    # --------------------------

    st.subheader(
        "Comparación de mis resultados por tarea"
    )

    if (
        "iad_score" in participant_sessions.columns
        and participant_sessions["iad_score"].notna().any()
    ):

        task_attention = (
            participant_sessions
            .dropna(subset=["iad_score"])
            .groupby("task_type", as_index=False)["iad_score"]
            .mean()
        )

        fig_task_attention = px.bar(
            task_attention,
            x="task_type",
            y="iad_score",
            title="IAD experimental promedio por tipo de tarea"
        )

        fig_task_attention.update_yaxes(
            range=[0, 100]
        )

        st.plotly_chart(
            fig_task_attention,
            use_container_width=True
        )

    if "behavioral_load_score" in participant_sessions.columns:

        task_load = (
            participant_sessions
            .groupby("task_type", as_index=False)["behavioral_load_score"]
            .mean()
        )

        fig_task_load = px.bar(
            task_load,
            x="task_type",
            y="behavioral_load_score",
            title="Respuesta conductual promedio por tipo de tarea"
        )

        fig_task_load.update_yaxes(
            range=[0, 100]
        )

        st.plotly_chart(
            fig_task_load,
            use_container_width=True
        )

    # --------------------------
    # Evolución de la misma tarea
    # --------------------------

    same_task_sessions = participant_sessions[
        participant_sessions["task_type"]
        .astype(str)
        == task_type
    ]

    if len(same_task_sessions) >= 2:

        st.subheader(
            f"Evolución en la tarea: {task_type}"
        )

        same_task_melted = same_task_sessions.melt(
            id_vars=["session_id"],
            value_vars=[
                col
                for col in [
                    "iad_score",
                    "behavioral_load_score",
                    "activity_score"
                ]
                if (
                    col in same_task_sessions.columns
                    and same_task_sessions[col].notna().any()
                )
            ],
            var_name="Indicador",
            value_name="Valor"
        )

        fig_same_task = px.line(
            same_task_melted,
            x="session_id",
            y="Valor",
            color="Indicador",
            markers=True,
            title=(
                "Comparación con ejecuciones anteriores "
                "de la misma tarea"
            )
        )

        fig_same_task.update_yaxes(
            range=[0, 100]
        )

        st.plotly_chart(
            fig_same_task,
            use_container_width=True
        )

    else:

        st.info(
            "Cuando realices nuevamente esta misma tarea, "
            "aquí podrás comparar tus resultados con sesiones anteriores."
        )

else:
    st.info(
        "Todavía no existen sesiones anteriores "
        "para este participante."
    )

st.subheader("Datos procesados")
st.dataframe(df)

st.divider()

st.info(
    "ℹ️ Recordatorio: este prototipo no diagnostica TDAH. "
    "Los resultados corresponden únicamente a indicadores experimentales derivados "
    "de la interacción registrada durante esta sesión."
)