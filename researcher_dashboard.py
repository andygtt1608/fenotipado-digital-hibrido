from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px

from processing.load_all_summaries import load_summaries
from processing.load_task_results import load_task_results

from processing.arco_request_manager import (
    load_requests,
    update_request_status,
)

from processing.arco_execution_manager import (
    preview_cancellation_execution,
    prepare_cancellation_request,
    prepare_cancellation_execution_backup,
    validate_cancellation_ready_for_execution,
    build_cancellation_confirmation_token,
    execute_cancellation_request,
    resolve_cancellation_request,
    execute_access_request,
    verify_access_export,
)


# ============================================================
# CONFIGURACIÓN
# ============================================================

st.set_page_config(
    page_title="Panel de investigación - Fenotipado Digital",
    page_icon="🔬",
    layout="wide"
)

st.title("🔬 Panel de investigación")
st.write(
    "Análisis agregado de participantes y sesiones "
    "del prototipo de Fenotipado Digital."
)

st.info(
    "Este panel está destinado exclusivamente al equipo investigador. "
    "Los identificadores mostrados corresponden a códigos internos "
    "de participantes."
)


# ============================================================
# GESTIÓN DE SOLICITUDES ARCO
# ============================================================

st.subheader("🔐 Gestión de solicitudes ARCO")

st.caption(
    "Revisión administrativa de las solicitudes de Acceso, "
    "Rectificación, Cancelación y Oposición registradas por "
    "los participantes."
)

# Solicitudes enviadas desde la app al servidor (incluye participantes
# remotos, cuyas solicitudes locales quedan en su propio equipo).
try:
    from processing.server_data import server_arco_requests

    server_arco_df = server_arco_requests()
except Exception:
    server_arco_df = pd.DataFrame()

with st.expander(
    f"📨 Solicitudes recibidas en el servidor ({len(server_arco_df)})",
    expanded=not server_arco_df.empty,
):
    if server_arco_df.empty:
        st.caption("No hay solicitudes ARCO recibidas en el servidor.")
    else:
        st.dataframe(server_arco_df, hide_index=True, use_container_width=True)
        st.caption(
            "Para atender una cancelación en el servidor usa "
            "`python -m server.manage cancel P0XX`; los datos locales de "
            "este equipo se gestionan abajo."
        )

arco_requests = load_requests()

if not arco_requests:

    st.info(
        "No existen solicitudes ARCO registradas."
    )

else:

    status_labels = {
        "received": "🟡 Recibida",
        "under_review": "🟠 En revisión",
        "resolved": "🟢 Resuelta",
        "rejected": "🔴 No procedente",
    }

    right_labels = {
        "acceso": "Acceso",
        "rectificacion": "Rectificación",
        "cancelacion": "Cancelación",
        "oposicion": "Oposición",
    }

    # Solicitudes todavía pendientes de atención
    pending_requests = [
        request
        for request in arco_requests
        if request.get("status", "").strip().lower()
        in {"received", "under_review"}
    ]

    st.metric(
        "Solicitudes pendientes",
        len(pending_requests)
    )

    for request in reversed(arco_requests):

        request_id = request.get(
            "request_id",
            ""
        )

        participant_id = request.get(
            "participant_id",
            ""
        )

        right_type = (
            request.get(
                "right_type",
                ""
            )
            .strip()
            .lower()
        )

        status = (
            request.get(
                "status",
                ""
            )
            .strip()
            .lower()
        )

        requested_at = request.get(
            "requested_at",
            ""
        )

        notes = request.get(
            "notes",
            ""
        ).strip()

        right_label = right_labels.get(
            right_type,
            right_type
        )

        status_label = status_labels.get(
            status,
            status
        )

        with st.expander(
            f"{request_id} · {participant_id} · "
            f"{right_label} · {status_label}",
            expanded=(status == "received")
        ):

            c1, c2, c3 = st.columns(3)

            c1.write(
                f"**Participante:** {participant_id}"
            )

            c2.write(
                f"**Derecho:** {right_label}"
            )

            c3.write(
                f"**Estado:** {status_label}"
            )

            st.write(
                f"**Fecha de solicitud:** {requested_at}"
            )

            if notes:
                st.write(
                    f"**Comentarios del participante:** {notes}"
                )
            else:
                st.caption(
                    "El participante no agregó comentarios."
                )

            if status == "received":

                st.warning(
                    "Esta solicitud todavía no ha sido "
                    "revisada por el equipo investigador."
                )

                if st.button(
                    "🔎 Iniciar revisión",
                    key=f"review_{request_id}"
                ):

                    try:

                        update_request_status(
                            request_id=request_id,
                            new_status="under_review",
                        )

                        st.success(
                            f"{request_id} pasó a estado "
                            "'En revisión'."
                        )

                        st.rerun()

                    except Exception as e:

                        st.error(
                            "No fue posible actualizar "
                            f"la solicitud: {e}"
                        )

            elif status == "under_review":

                st.info(
                    "La solicitud se encuentra actualmente "
                    "en revisión."
                )

                # --------------------------------------------------------
                # PREVISUALIZACIÓN DE CANCELACIÓN
                # --------------------------------------------------------

                if right_type == "cancelacion":

                    st.write("**📋 Evaluación de la cancelación**")

                    st.caption(
                        "Antes de ejecutar una cancelación puedes revisar "
                        "qué datos activos serían retirados y qué información "
                        "se conservaría por trazabilidad."
                    )

                    if st.button(
                        "🔍 Previsualizar datos afectados",
                        key=f"preview_cancel_{request_id}"
                    ):
                        try:

                            preview = preview_cancellation_execution(
                                request_id
                            )

                            st.session_state[
                                f"cancel_preview_{request_id}"
                            ] = preview

                        except Exception as e:

                            st.error(
                                "No fue posible generar la "
                                f"previsualización: {e}"
                            )

                    preview_key = (
                        f"cancel_preview_{request_id}"
                    )

                    if preview_key in st.session_state:

                        preview = st.session_state[
                            preview_key
                        ]

                        st.warning(
                            "⚠️ Modo previsualización: "
                            "ningún dato ha sido eliminado, "
                            "modificado ni movido."
                        )

                        p1, p2, p3, p4 = st.columns(4)

                        p1.metric(
                            "Registro activo",
                            (
                                "Encontrado"
                                if preview.get(
                                    "registry_to_remove",
                                    False
                                )
                                else "No encontrado"
                            )
                        )

                        p2.metric(
                            "Historial",
                            preview.get(
                                "history_rows_to_remove",
                                0
                            )
                        )

                        p3.metric(
                            "Summaries",
                            preview.get(
                                "summary_items_to_remove",
                                0
                            )
                        )

                        p4.metric(
                            "Resultados de tareas",
                            preview.get(
                                "task_items_to_remove",
                                0
                            )
                        )

                        st.write(
                            "**Información que se conserva por "
                            "trazabilidad**"
                        )

                        t1, t2 = st.columns(2)

                        t1.metric(
                            "Consentimientos conservados",
                            preview.get(
                                "consent_rows_preserved",
                                0
                            )
                        )

                        t2.metric(
                            "Respaldos históricos sin modificar",
                            preview.get(
                                "backups_untouched",
                                0
                            )
                        )

                        st.caption(
                            "La solicitud ARCO también permanece "
                            "registrada como trazabilidad administrativa."
                        )

                        st.divider()

                        st.write("**📦 Preparación de la cancelación**")

                        st.caption(
                            "Esta etapa crea un expediente técnico previo "
                            "con el estado actual de los datos del participante. "
                            "Todavía no se eliminará ningún dato."
                        )

                        prepared_key = (
                            f"cancel_prepared_{request_id}"
                        )

                        if prepared_key not in st.session_state:

                            if st.button(
                                "📦 Preparar cancelación",
                                key=f"prepare_cancel_{request_id}",
                                type="primary"
                            ):

                                try:

                                    cancellation_path = (
                                        prepare_cancellation_request(
                                            request_id
                                        )
                                    )

                                    st.session_state[
                                        prepared_key
                                    ] = str(cancellation_path)

                                    st.success(
                                        "El expediente técnico de cancelación "
                                        "fue creado correctamente."
                                    )

                                    st.rerun()

                                except Exception as e:

                                    st.error(
                                        "No fue posible preparar la "
                                        f"cancelación: {e}"
                                    )

                        else:

                            cancellation_path = st.session_state[
                                prepared_key
                            ]

                            st.success(
                                "✅ Expediente técnico de cancelación preparado."
                            )

                            st.caption(
                                "La preparación fue realizada sin eliminar "
                                "ni modificar los datos activos."
                            )

                            st.code(
                                cancellation_path,
                                language=None
                            )

                            # --------------------------------------------------------
                            # VERIFICACIÓN Y RESPALDO PREVIO
                            # --------------------------------------------------------

                            st.divider()

                            st.write("**🛡️ Verificación y respaldo previo**")

                            st.caption(
                                "Antes de permitir una cancelación real, el sistema "
                                "verificará el expediente técnico y creará un respaldo "
                                "de seguridad cuya integridad también será comprobada."
                            )

                            backup_key = (
                                f"cancel_backup_{request_id}"
                            )

                            if backup_key not in st.session_state:

                                if st.button(
                                    "🛡️ Verificar expediente y preparar respaldo",
                                    key=f"backup_cancel_{request_id}"
                                ):

                                    try:

                                        backup_path = (
                                            prepare_cancellation_execution_backup(
                                                cancellation_path
                                            )
                                        )

                                        st.session_state[
                                            backup_key
                                        ] = str(backup_path)

                                        st.rerun()

                                    except Exception as e:

                                        st.error(
                                            "No fue posible completar la "
                                            "preparación segura de la cancelación: "
                                            f"{e}"
                                        )

                            else:

                                backup_path = st.session_state[
                                    backup_key
                                ]

                                st.success(
                                    "✅ Expediente verificado y respaldo "
                                    "previo preparado correctamente."
                                )

                                st.caption(
                                    "La integridad del respaldo fue comprobada. "
                                    "Los datos activos del participante todavía "
                                    "no han sido eliminados."
                                )

                                st.write("**Respaldo previo:**")

                                st.code(
                                    backup_path,
                                    language=None
                                )

                                st.info(
                                    "🛡️ La solicitud ha superado las etapas "
                                    "previas de preparación. La ejecución real "
                                    "todavía requiere una confirmación explícita."
                                )

                                # --------------------------------------------------------
                                # ZONA DE EJECUCIÓN REAL
                                # --------------------------------------------------------

                                st.divider()

                                st.write("**🔴 Ejecución definitiva de la cancelación**")

                                st.error(
                                    "⚠️ Esta operación retirará los datos activos "
                                    f"asociados al participante {participant_id}. "
                                    "Utiliza esta acción únicamente después de revisar "
                                    "la solicitud y la previsualización."
                                )

                                try:

                                    final_validation = (
                                        validate_cancellation_ready_for_execution(
                                            request_id
                                        )
                                    )

                                    if not final_validation.get(
                                        "ready_for_execution",
                                        False
                                    ):

                                        st.error(
                                            "La solicitud no superó la validación "
                                            "final de seguridad."
                                        )

                                        errors = final_validation.get(
                                            "errors",
                                            []
                                        )

                                        if errors:

                                            st.write(
                                                "**Motivos detectados:**"
                                            )

                                            for error in errors:
                                                st.write(
                                                    f"• {error}"
                                                )

                                        confirmation_token = None

                                    else:

                                        st.success(
                                            "✅ Validación final superada. "
                                            "La solicitud está preparada para ejecución."
                                        )

                                        confirmation_token = (
                                            build_cancellation_confirmation_token(
                                                request_id
                                            )
                                        )

                                except Exception as e:

                                    st.error(
                                        "No fue posible completar la "
                                        f"validación final: {e}"
                                    )

                                    confirmation_token = None

                                if confirmation_token:

                                    st.write(
                                        "Para autorizar la cancelación escribe "
                                        "**exactamente**:"
                                    )

                                    st.code(
                                        confirmation_token,
                                        language=None
                                    )

                                    confirmation_input = st.text_input(
                                        "Confirmación de ejecución",
                                        key=f"confirm_cancel_{request_id}",
                                        placeholder=confirmation_token
                                    )

                                    confirmation_matches = (
                                        confirmation_input.strip()
                                        == confirmation_token
                                    )

                                    if confirmation_input and not confirmation_matches:

                                        st.warning(
                                            "La confirmación escrita no coincide "
                                            "con la requerida."
                                        )

                                    execute_key = (
                                        f"cancel_executed_{request_id}"
                                    )

                                    if execute_key not in st.session_state:

                                        if st.button(
                                            "🗑️ Ejecutar cancelación definitiva",
                                            key=f"execute_cancel_{request_id}",
                                            type="primary",
                                            disabled=not confirmation_matches
                                        ):

                                            try:

                                                result = execute_cancellation_request(
                                                    request_id=request_id,
                                                    confirmation=confirmation_input,
                                                    execute=True,
                                                )

                                                st.session_state[
                                                    execute_key
                                                ] = result

                                                st.rerun()

                                            except Exception as e:

                                                st.error(
                                                    "La cancelación NO fue completada: "
                                                    f"{e}"
                                                )

                                    else:

                                        result = st.session_state[
                                            execute_key
                                        ]

                                        st.success(
                                            "✅ La ejecución técnica de la "
                                            "cancelación fue completada."
                                        )

                                        st.warning(
                                            "Los datos activos fueron retirados. "
                                            "La solicitud todavía debe superar la "
                                            "verificación final antes de marcarse "
                                            "como resuelta."
                                        )

                                        if st.button(
                                            "✅ Verificar y cerrar solicitud",
                                            key=f"resolve_cancel_{request_id}"
                                        ):

                                            try:

                                                resolution = (
                                                    resolve_cancellation_request(
                                                        request_id
                                                    )
                                                )

                                                st.success(
                                                    "La cancelación fue verificada "
                                                    "y la solicitud quedó resuelta."
                                                )

                                                # Limpiar estado temporal de esta solicitud
                                                for key in [
                                                    preview_key,
                                                    prepared_key,
                                                    backup_key,
                                                    execute_key,
                                                    f"confirm_cancel_{request_id}",
                                                ]:
                                                    st.session_state.pop(
                                                        key,
                                                        None
                                                    )

                                                st.rerun()

                                            except Exception as e:

                                                st.error(
                                                    "Los datos pudieron haber sido "
                                                    "procesados, pero la solicitud NO "
                                                    "se marcará como resuelta porque "
                                                    "la verificación final falló: "
                                                    f"{e}"
                                                )

                elif right_type == "acceso": 

                    st.write("**📂 Preparación del derecho de acceso**")

                    st.caption(
                        "El sistema preparará un paquete con los datos "
                        "asociados exclusivamente a este participante. "
                        "Esta operación no modifica ni elimina los datos originales."
                    )

                    access_key = (
                        f"access_export_{request_id}"
                    )

                    if access_key not in st.session_state:

                        if st.button(
                            "📦 Generar paquete de acceso",
                            key=f"generate_access_{request_id}",
                            type="primary"
                        ):
                            
                            try:

                                export_path = execute_access_request(
                                    request_id
                                )

                                verification = verify_access_export(
                                    export_path
                                )

                                if not verification:

                                    st.error(
                                        "El paquete fue generado, pero no "
                                        "superó la verificación de integridad. "
                                        "La solicitud permanecerá en revisión."
                                    )

                                else:

                                    st.session_state[
                                        access_key
                                    ] = str(export_path)

                                    st.rerun()

                            except Exception as e:

                                st.error(
                                    "No fue posible preparar el paquete "
                                    f"de acceso: {e}"
                                )

                    else:

                        export_path = st.session_state[
                            access_key
                        ]

                        st.success(
                            "✅ Paquete de acceso generado y "
                            "verificado correctamente."
                        )

                        st.caption(
                            "La exportación contiene únicamente los datos "
                            "correspondientes al participante y no incluye "
                            "su código de acceso."
                        )

                        st.write("**Ubicación del paquete:**")

                        st.code(
                            export_path,
                            language=None
                        )

                        st.info(
                            "🔐 La solicitud permanece en revisión. "
                            "Todavía no se marcará como resuelta."
                        )

                        st.divider()

                        st.write("**📨 Entrega y cierre de la solicitud**")

                        st.caption(
                            "Una vez que el paquete haya sido puesto a "
                            "disposición del participante, puedes registrar "
                            "la entrega y cerrar administrativamente la solicitud."
                        )

                        delivery_key = (
                            f"access_delivery_confirm_{request_id}"
                        )

                        delivery_confirmed = st.checkbox(
                            "Confirmo que el paquete de acceso fue puesto "
                            "a disposición del participante.",
                            key=delivery_key
                        )

                        if st.button(
                            "✅ Confirmar entrega y resolver solicitud",
                            key=f"resolve_access_{request_id}",
                            type="primary",
                            disabled=not delivery_confirmed
                        ):

                            try:

                                # Volver a verificar el paquete justo
                                # antes del cierre administrativo.
                                verification = verify_access_export(
                                    export_path
                                )

                                if not verification:

                                    st.error(
                                        "El paquete ya no supera la "
                                        "verificación de integridad. "
                                        "La solicitud NO será cerrada."
                                    )

                                else: 

                                    update_request_status(
                                        request_id=request_id,
                                        new_status="resolved",
                                        notes=(
                                            "Paquete de acceso generado, "
                                            "verificado y puesto a disposición "
                                            "del participante."
                                        ),
                                    )

                                    # Limpiar estado temporal de Streamlit
                                    st.session_state.pop(
                                        access_key,
                                        None
                                    )

                                    st.session_state.pop(
                                        delivery_key,
                                        None
                                    )

                                    st.success(
                                        "✅ Entrega registrada y solicitud "
                                        "de acceso resuelta correctamente."
                                    )

                                    st.rerun()

                            except Exception as e:

                                st.error(
                                    "No fue posible cerrar la solicitud "
                                    f"de acceso: {e}"
                                )

                elif right_type == "rectificacion":

                    st.write("**📋 Evaluación de la rectificación**")

                    st.caption(
                        "La rectificación requiere identificar información "
                        "concreta que sea incorrecta o esté desactualizada. "
                        "Los datos experimentales observados no se modifican "
                        "mediante este procedimiento."
                    )

                    st.info(
                        "ℹ️ El registro actual del participante contiene "
                        "únicamente identificadores técnicos y datos de "
                        "trazabilidad. Antes de realizar cualquier cambio, "
                        "debe comprobarse que exista un dato susceptible "
                        "de rectificación."
                    )

                    rectification_decision = st.radio(
                        "Resultado de la evaluación",
                        options=[
                            "Selecciona una opción",
                            "Existe información rectificable",
                            "No existe información rectificable",
                        ],
                        key=f"rectification_decision_{request_id}"
                    )

                    rectification_notes = st.text_area(
                        "Justificación de la evaluación",
                        key=f"rectification_notes_{request_id}",
                        placeholder=(
                            "Describe por qué la solicitud procede o "
                            "no procede."
                        )
                    )

                    if (
                        rectification_decision
                        == "No existe información rectificable"
                    ):

                        st.warning(
                            "La solicitud puede cerrarse como no procedente. "
                            "Ningún dato del participante será modificado."
                        )

                        can_reject = bool(
                            rectification_notes.strip()
                        )

                        if st.button(
                            "🚫 Registrar como no procedente",
                            key=f"reject_rectification_{request_id}",
                            disabled=not can_reject
                        ):

                            try:

                                update_request_status(
                                    request_id=request_id,
                                    new_status="rejected",
                                    notes=rectification_notes.strip(),
                                )

                                st.success(
                                    "✅ La evaluación fue registrada. "
                                    "La solicitud se cerró como no procedente "
                                    "sin modificar datos del participante."
                                )

                                st.rerun()

                            except Exception as e:

                                st.error(
                                    "No fue posible cerrar la solicitud: "
                                    f"{e}"
                                )

                    elif (
                        rectification_decision
                        == "Existe información rectificable"
                    ):

                        st.warning(
                            "⚠️ La solicitud requiere una rectificación "
                            "controlada. La ejecución automática todavía "
                            "no está habilitada para evitar modificaciones "
                            "no autorizadas de los datos experimentales."
                        )

                elif right_type == "oposicion":

                    st.write("**🛑 Evaluación de la oposición**")

                    st.caption(
                        "La oposición permite evaluar si deben detenerse "
                        "nuevos tratamientos experimentales asociados con "
                        "este participante. Los datos previamente registrados "
                        "no se eliminan mediante este procedimiento."
                    )

                    st.info(
                        "Si la oposición procede, el participante conservará "
                        "su registro, pero el sistema bloqueará el inicio de "
                        "nuevas sesiones de captura."
                    )

                    opposition_decision = st.radio(
                        "Resultado de la evaluación",
                        options=[
                            "Selecciona una opción",
                            "La oposición procede",
                            "La oposición no procede",
                        ],
                        key=f"opposition_decision_{request_id}"
                    )

                    opposition_notes = st.text_area(
                        "Justificación de la evaluación",
                        key=f"opposition_notes_{request_id}",
                        placeholder=(
                            "Documenta el motivo de la decisión."
                        )
                    )

                    has_notes = bool(
                        opposition_notes.strip()
                    )

                    if opposition_decision == "La oposición procede":

                        st.warning(
                            "⚠️ Al confirmar esta decisión se bloqueará "
                            "el inicio de nuevas sesiones experimentales "
                            "para este participante. Sus datos existentes "
                            "no serán eliminados."
                        )

                        if st.button (
                            "🛑 Confirmar oposición",
                            key=f"approve_opposition_{request_id}",
                            type="primary",
                            disabled=not has_notes
                        ):

                            try:

                                update_request_status(
                                    request_id=request_id,
                                    new_status="resolved",
                                    notes=opposition_notes.strip(),
                                )

                                st.success(
                                    "✅ La oposición fue registrada. "
                                    "No podrán iniciarse nuevas sesiones "
                                    "experimentales para este participante."
                                )

                                st.rerun()

                            except Exception as e:

                                st.error(
                                    "No fue posible registrar la oposición: "
                                    f"{e}"
                                )

                    elif opposition_decision == "La oposición no procede":

                        st.warning(
                            "La solicitud puede cerrarse como no procedente. "
                            "El participante podrá continuar iniciando "
                            "sesiones experimentales."
                        )

                        if st.button(
                            "🚫 Registrar como no procedente",
                            key=f"reject_opposition_{request_id}",
                            disabled=not has_notes
                        ):

                            try:

                                update_request_status(
                                    request_id=request_id,
                                    new_status="rejected",
                                    notes=opposition_notes.strip(),
                                )

                                st.success(
                                    "✅ La solicitud fue cerrada como "
                                    "no procedente."
                                )

                                st.rerun()

                            except Exception as e:

                                st.error(
                                    "No fue posible cerrar la solicitud: "
                                    f"{e}"
                                )

            elif status == "resolved":

                st.success(
                    "La solicitud fue resuelta."
                )

            elif status == "rejected":

                st.error(
                    "La solicitud fue marcada como "
                    "no procedente."
                )


# ============================================================
# CARGA DE DATOS
# ============================================================

df = load_summaries()
task_results_df = load_task_results()

if df.empty:
    st.warning(
        "Todavía no existen resúmenes de sesiones disponibles."
    )
    st.stop()


# ============================================================
# ORIGEN DE LOS DATOS (DESPLIEGUE HÍBRIDO)
# ============================================================

with st.expander("🌐 Origen de los datos: local y servidor", expanded=False):

    from processing.server_data import server_participants

    if "data_source" in df.columns:
        source_counts = (
            df["data_source"]
            .value_counts()
            .rename_axis("Origen")
            .reset_index(name="Sesiones")
        )
        st.dataframe(source_counts, hide_index=True)

    if "modality" in df.columns:
        modality_counts = (
            df["modality"]
            .fillna("local (sin servidor)")
            .value_counts()
            .rename_axis("Modalidad")
            .reset_index(name="Sesiones")
        )
        st.dataframe(modality_counts, hide_index=True)

    participants_df = server_participants()

    if participants_df.empty:
        st.caption(
            "No se encontró la base del servidor en esta PC; "
            "solo se muestran los datos locales."
        )
    else:
        st.caption(
            f"Participantes registrados en el servidor: "
            f"{(participants_df['status'] == 'active').sum()} activos, "
            f"{(participants_df['status'] == 'cancelled').sum()} cancelados."
        )


# ============================================================
# NORMALIZACIÓN BÁSICA
# ============================================================

for column in ["participant_id", "session_id", "task_type", "condition"]:
    if column in df.columns:
        df[column] = df[column].astype(str)


# ============================================================
# UNIÓN DE RESÚMENES HCI + DESEMPEÑO DE TAREA
# ============================================================

analysis_df = df.copy()
if not task_results_df.empty:

    for column in ["participant_id", "session_id", "task_type"]:
        if column in task_results_df.columns:
            task_results_df[column] = (
                task_results_df[column]
                .astype(str)
            )

    merge_keys = [
        "participant_id",
        "session_id",
        "task_type"
    ]

    # Nos quedamos únicamente con claves que existan
    # en ambos conjuntos.
    valid_keys = [
        key
        for key in merge_keys
        if key in df.columns
        and key in task_results_df.columns
    ]

    if len(valid_keys) == 3:

        task_results_unique = (
            task_results_df
            .drop_duplicates(
                subset=merge_keys,
                keep="last"
            )
        )

        analysis_df = df.merge(
            task_results_unique,
            on=merge_keys,
            how="left",
            suffixes=("", "_task")
        )


# ============================================================
# CUESTIONARIOS (GOOGLE FORMS) Y SEGUIMIENTO DE PARTICIPANTES
# ============================================================

from processing.questionnaires import (
    QUESTIONNAIRES_DIR,
    load_questionnaires,
    participation_status,
)

questionnaires_df = load_questionnaires()

if not questionnaires_df.empty:
    questionnaires_df["participant_id"] = (
        questionnaires_df["participant_id"].astype(str)
    )

    # Variables por participante (ASRS, UEQ-S, sociodemográficas) en
    # cada sesión, para cruzarlas con las métricas y el NASA-TLX.
    analysis_df = analysis_df.merge(
        questionnaires_df,
        on="participant_id",
        how="left",
        suffixes=("", "_cuestionario")
    )

for tlx_column in [c for c in analysis_df.columns if c.startswith("tlx_")]:
    analysis_df[tlx_column] = pd.to_numeric(
        analysis_df[tlx_column],
        errors="coerce"
    )

st.subheader("📋 Cuestionarios y seguimiento de participantes")

if questionnaires_df.empty:
    st.info(
        "Aún no hay respuestas de los cuestionarios. Llegan solas al servidor "
        "cuando se activa el envío automático en Google Forms (función "
        "`instalarEnvioAutomatico` de `scripts/formularios_google.gs`). "
        "También puedes descargar las respuestas como CSV y guardarlas en "
        f"`{QUESTIONNAIRES_DIR.relative_to(Path(__file__).resolve().parent)}` "
        "con un nombre que empiece por `inicial` o por `final`."
    )

status_df = participation_status(df, questionnaires_df)

if not status_df.empty:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Con las 3 tareas", int((status_df["tareas_completadas"] >= 3).sum()))
    c2.metric("Cuestionario inicial", int(status_df["cuestionario_inicial"].sum()))
    c3.metric("Cuestionario final", int(status_df["cuestionario_final"].sum()))
    c4.metric("Participación completa", int(status_df["completo"].sum()))

    with st.expander("Estado por participante", expanded=False):
        st.dataframe(status_df, hide_index=True, use_container_width=True)

if not questionnaires_df.empty and "asrs_total" in questionnaires_df.columns:

    asrs_valid = questionnaires_df.dropna(subset=["asrs_total"])

    if not asrs_valid.empty:
        left, right = st.columns(2)

        with left:
            fig_asrs = px.histogram(
                asrs_valid,
                x="asrs_total",
                nbins=12,
                title="Distribución del ASRS (total 0-72)",
                labels={"asrs_total": "ASRS total"},
            )
            st.plotly_chart(fig_asrs, use_container_width=True)
            st.caption(
                f"{len(asrs_valid)} participantes con ASRS completo · "
                f"{int(asrs_valid['asrs_cribado_positivo'].fillna(False).sum())} "
                "con cribado positivo en la Parte A (no es diagnóstico)."
            )

        if "tlx_raw" in analysis_df.columns:
            cross = analysis_df.dropna(subset=["tlx_raw", "asrs_total"])

            with right:
                if cross.empty:
                    st.caption("Aún no hay sesiones con NASA-TLX y ASRS a la vez.")
                else:
                    fig_cross = px.scatter(
                        cross,
                        x="asrs_total",
                        y="tlx_raw",
                        color="task_type",
                        hover_data=["participant_id", "session_id"],
                        title="Carga percibida (NASA-TLX) según ASRS, por tarea",
                        labels={
                            "asrs_total": "ASRS total (severidad de síntomas)",
                            "tlx_raw": "NASA-TLX (Raw, 0-100)",
                            "task_type": "Tarea",
                        },
                    )
                    st.plotly_chart(fig_cross, use_container_width=True)

if "tlx_raw" in analysis_df.columns and analysis_df["tlx_raw"].notna().any():
    tlx_by_task = (
        analysis_df.dropna(subset=["tlx_raw"])
        .groupby("task_type")[[c for c in analysis_df.columns if c.startswith("tlx_") and c != "tlx_version"]]
        .mean(numeric_only=True)
        .round(1)
    )
    st.markdown("**NASA-TLX promedio por tarea** (debería aumentar con la carga)")
    st.dataframe(tlx_by_task, use_container_width=True)

if not questionnaires_df.empty and "ueq_global" in questionnaires_df.columns:
    ueq_valid = questionnaires_df.dropna(subset=["ueq_global"])
    if not ueq_valid.empty:
        u1, u2, u3 = st.columns(3)
        u1.metric("UEQ-S pragmática", f"{ueq_valid['ueq_pragmatica'].mean():+.2f}")
        u2.metric("UEQ-S hedónica", f"{ueq_valid['ueq_hedonica'].mean():+.2f}")
        u3.metric("UEQ-S global", f"{ueq_valid['ueq_global'].mean():+.2f}")
        st.caption(
            f"Promedio de {len(ueq_valid)} participantes, escala -3 a +3 "
            "(> +0.8 evaluación positiva; < -0.8 negativa)."
        )

st.download_button(
    "⬇️ Descargar dataset combinado (sesiones + NASA-TLX + cuestionarios)",
    data=analysis_df.to_csv(index=False).encode("utf-8-sig"),
    file_name="fenotipado_dataset_combinado.csv",
    mime="text/csv",
    help="Una fila por sesión con métricas, NASA-TLX, ASRS, UEQ-S y datos sociodemográficos, para el análisis en Python/Jupyter.",
)


# ============================================================
# COMPATIBILIDAD DE INDICADORES
# ============================================================

# El IAD actual se almacena como interaction_continuity_score.
# Los registros históricos pueden contener únicamente attention_score.
# No se mezclan ambos indicadores porque corresponden a
# metodologías diferentes.

if "interaction_continuity_score" in df.columns:
    df["interaction_continuity_score"] = pd.to_numeric(
        df["interaction_continuity_score"],
        errors="coerce"
    )

if "interaction_continuity_score" in analysis_df.columns:
    analysis_df["interaction_continuity_score"] = pd.to_numeric(
        analysis_df["interaction_continuity_score"],
        errors="coerce"
    )

# ============================================================
# RESUMEN GENERAL DE LA MUESTRA
# ============================================================

st.subheader("Resumen de la muestra")

participant_count = (
    df["participant_id"].nunique()
    if "participant_id" in df.columns
    else 0
)

# Una sesión se identifica por participante + session_id.
# Así S001 de P001 y S001 de P002 cuentan como sesiones distintas.
if (
    "participant_id" in df.columns
    and "session_id" in df.columns
):
    session_count = (
        df[
            ["participant_id", "session_id"]
        ]
        .drop_duplicates()
        .shape[0]
    )
else:
    session_count = 0

task_count = (
    df["task_type"].nunique()
    if "task_type" in df.columns
    else 0
)

record_count = len(df)

c1, c2, c3, c4 = st.columns(4)

c1.metric(
    "Participantes",
    participant_count
)

c2.metric(
    "Sesiones únicas",
    session_count
)

c3.metric(
    "Tipos de tarea",
    task_count
)

c4.metric(
    "Registros analizados",
    record_count
)


# ============================================================
# FILTROS
# ============================================================

st.subheader("Filtros")

f1, f2, f3, f4, f5, f6 = st.columns(6)


# ---------- Participante ----------

participant_options = ["Todos"]

if "participant_id" in df.columns:
    participant_options += sorted(
        df["participant_id"]
        .dropna()
        .unique()
        .tolist()
    )

with f1:
    selected_participant = st.selectbox(
        "Participante",
        participant_options
    )


# ---------- Tarea ----------

task_options = ["Todas"]

if "task_type" in df.columns:
    task_options += sorted(
        df["task_type"]
        .dropna()
        .unique()
        .tolist()
    )

with f2:
    selected_task = st.selectbox(
        "Tarea",
        task_options
    )


# ---------- Condición ----------

condition_options = ["Todas"]

if "condition" in df.columns:
    condition_options += sorted(
        df["condition"]
        .dropna()
        .unique()
        .tolist()
    )

with f3:
    selected_condition = st.selectbox(
        "Condición",
        condition_options
    )

# ---------- Fase del estudio ----------

study_phase_options = ["Todas"]

if "study_phase" in df.columns:

    available_phases = (
        df["study_phase"]
        .dropna()
        .astype(str)
        .str.strip()
    )

    available_phases = available_phases[
        available_phases != ""
    ]

    study_phase_options += sorted(
        available_phases.unique().tolist()
    )

with f4:
    selected_study_phase = st.selectbox(
        "Fase del estudio",
        study_phase_options
    )


# ---------- Versión metodológica ----------

version_options = ["Todas"]

if "summary_version" in df.columns:

    available_versions = (
        df["summary_version"]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )

    version_options += sorted(
        available_versions
    )

with f5:
    selected_version = st.selectbox(
        "Versión metodológica",
        version_options
    )

with f6:
    quality_options = ["Todas"]

    if "observation_quality" in df.columns:
        available_qualities = (
            df["observation_quality"]
            .dropna()
            .astype(str)
            .unique()
            .tolist()
        )

        # Etiquetas más amigables para el panel
        quality_labels = {
            "sufficient": "Suficiente",
            "limited": "Limitada",
        }

        available_qualities = sorted(available_qualities)

        quality_options.extend(
            [
                quality_labels.get(value, value)
                for value in available_qualities
            ]
        )

    selected_quality = st.selectbox(
        "Calidad de observación",
        quality_options
    )


# ============================================================
# APLICAR FILTROS
# ============================================================

filtered_df = df.copy()

if selected_participant != "Todos":
    filtered_df = filtered_df[
        filtered_df["participant_id"]
        == selected_participant
    ]

if selected_task != "Todas":
    filtered_df = filtered_df[
        filtered_df["task_type"]
        == selected_task
    ]

if selected_condition != "Todas":
    filtered_df = filtered_df[
        filtered_df["condition"]
        == selected_condition
    ]


if selected_study_phase != "Todas":

    if "study_phase" in filtered_df.columns:

        filtered_df = filtered_df[
            filtered_df["study_phase"]
            .astype(str)
            .str.strip()
            == selected_study_phase
        ]

if selected_version != "Todas":
    if "summary_version" in filtered_df.columns:

        filtered_df = filtered_df[
            filtered_df["summary_version"]
            .astype(str)
            == selected_version
        ]

if (
    selected_quality != "Todas"
    and "observation_quality" in filtered_df.columns
):
    quality_values = {
        "Suficiente": "sufficient",
        "Limitada": "limited",
    }

    selected_quality_value = quality_values.get(
        selected_quality,
        selected_quality
    )

    filtered_df = filtered_df[
        filtered_df["observation_quality"]
        .astype(str)
        == selected_quality_value
    ]


# ============================================================
# APLICAR LOS MISMOS FILTROS AL DATASET HCI + DESEMPEÑO
# ============================================================

filtered_analysis_df = analysis_df.copy()

if selected_participant != "Todos":
    filtered_analysis_df = filtered_analysis_df[
        filtered_analysis_df["participant_id"]
        == selected_participant
    ]

if selected_task != "Todas":
    filtered_analysis_df = filtered_analysis_df[
        filtered_analysis_df["task_type"]
        == selected_task
    ]

if selected_condition != "Todas":
    filtered_analysis_df = filtered_analysis_df[
        filtered_analysis_df["condition"]
        == selected_condition
    ]

if selected_study_phase != "Todas":
    if "study_phase" in filtered_analysis_df.columns:

        filtered_analysis_df = filtered_analysis_df[
            filtered_analysis_df["study_phase"]
            .astype(str)
            .str.strip()
            == selected_study_phase
        ]

if selected_version != "Todas":
    if "summary_version" in filtered_analysis_df.columns:

        filtered_analysis_df = filtered_analysis_df[
            filtered_analysis_df["summary_version"]
            .astype(str)
            == selected_version
        ]


# ============================================================
# INDICADORES DEL CONJUNTO FILTRADO
# ============================================================

st.subheader("Indicadores del conjunto seleccionado")


def safe_mean(dataframe, column):
    if column not in dataframe.columns:
        return 0.0

    values = pd.to_numeric(
        dataframe[column],
        errors="coerce"
    )

    if values.dropna().empty:
        return 0.0

    return float(values.mean())


continuity_mean = safe_mean(
    filtered_df,
    "interaction_continuity_score"
)

activity_mean = safe_mean(
    filtered_df,
    "activity_score"
)

valid_continuity_count = 0

if "interaction_continuity_score" in filtered_df.columns:

    valid_continuity_count = (
        pd.to_numeric(
            filtered_df["interaction_continuity_score"],
            errors="coerce"
        )
        .notna()
        .sum()
    )

i1, i2, i3 = st.columns(3)

if valid_continuity_count > 0:
    i1.metric (
        "IAD experimental promedio",
        f"{continuity_mean:.1f}/100"
    )
else: 
    i1.metric(
        "IAD experimental promedio",
        "Sin datos"
    )

i2.metric(
    "Actividad promedio",
    f"{activity_mean:.1f}/100"
)

i3.metric(
    "Registros con IAD actual",
    int(valid_continuity_count)
)

st.caption(
    "El IAD mostrado corresponde únicamente a registros calculados "
    "con la metodología actual de continuidad de interacción. "
    "Los valores históricos de attention_score no se combinan con "
    "este indicador."
)

# ============================================================
# CALIDAD DE OBSERVACIÓN
# ============================================================

if "observation_quality" in filtered_df.columns:

    quality_series = (
        filtered_df["observation_quality"]
        .dropna()
        .astype(str)
        .str.strip()
        .str.lower()
    )

    quality_series = quality_series[
        quality_series != ""
    ]

    if not quality_series.empty:

        quality_counts = quality_series.value_counts()

        sufficient_count = int(
            quality_counts.get("sufficient", 0)
        )

        limited_count = int(
            quality_counts.get("limited", 0)
        )

        evaluated_count = int(
            len(quality_series)
        )

        st.write("**Calidad de las observaciones**")

        q1, q2, q3 = st.columns(3)

        q1.metric(
            "Sesiones evaluadas",
            evaluated_count
        )

        q2.metric(
            "Observación suficiente",
            sufficient_count
        )

        q3.metric(
            "Observación limitada",
            limited_count
        )

        if limited_count > 0:
            st.warning(
                f"{limited_count} sesión(es) presentan una observación "
                "limitada. Estos registros se conservan para trazabilidad, "
                "pero deben interpretarse con cautela en los análisis."
            )

        st.caption(
            "La calidad de observación se determina a partir de la duración "
            "efectivamente registrada y del número de ventanas disponibles. "
            "Una observación limitada no invalida automáticamente la sesión, "
            "pero reduce la cantidad de evidencia conductual disponible."
        )

# ============================================================
# COMPARACIÓN ENTRE TAREAS
# ============================================================

st.subheader("Comparación entre tareas")

st.caption(
    "Comparación descriptiva de patrones de interacción entre las tareas "
    "incluidas actualmente por los filtros. Los indicadores deben "
    "interpretarse considerando que cada tarea tiene una dinámica distinta."
)

# --------------------------------------------------------
# Continuidad de interacción promedio por tarea
# --------------------------------------------------------

if (
    "task_type" in filtered_df.columns
    and "interaction_continuity_score" in filtered_df.columns
):

    continuity_task_df = filtered_df.copy()

    continuity_task_df["interaction_continuity_score"] = pd.to_numeric(
        continuity_task_df["interaction_continuity_score"],
        errors="coerce"
    )

    continuity_task_df = continuity_task_df.dropna(
        subset=[
            "task_type",
            "interaction_continuity_score"
        ]
    )

    if not continuity_task_df.empty:

        continuity_by_task = (
            continuity_task_df
            .groupby(
                "task_type",
                as_index=False
            )["interaction_continuity_score"]
            .mean()
        )

        fig_continuity = px.bar(
            continuity_by_task,
            x="task_type",
            y="interaction_continuity_score",
            text_auto=".1f",
            title="Continuidad de interacción promedio por tarea"
        )

        fig_continuity.update_yaxes(
            range=[0, 100],
            title="IAD experimental (0-100)"
        )

        fig_continuity.update_xaxes(
            title="Tarea"
        )

        st.plotly_chart(
            fig_continuity,
            use_container_width=True
        )

    else:

        st.info(
            "Todavía no existen suficientes sesiones calculadas "
            "con la metodología actual del IAD para comparar tareas."
        )

else:

    st.info(
        "Los registros actuales todavía no contienen el "
        "IAD experimental necesario para esta comparación."
    )


# --------------------------------------------------------
# Densidad de interacción promedio por tarea
# --------------------------------------------------------

if (
    "task_type" in filtered_df.columns
    and "interaction_density_mean" in filtered_df.columns
):

    density_task_df = filtered_df.copy()

    density_task_df["interaction_density_mean"] = pd.to_numeric(
        density_task_df["interaction_density_mean"],
        errors="coerce"
    )

    density_task_df = density_task_df.dropna(
        subset=[
            "task_type",
            "interaction_density_mean"
        ]
    )

    if not density_task_df.empty:

        density_by_task = (
            density_task_df
            .groupby(
                "task_type",
                as_index=False
            )["interaction_density_mean"]
            .mean()
        )

        fig_density = px.bar(
            density_by_task,
            x="task_type",
            y="interaction_density_mean",
            text_auto=".1f",
            title="Densidad de interacción promedio por tarea"
        )

        fig_density.update_yaxes(
            title="Densidad de interacción promedio"
        )

        fig_density.update_xaxes(
            title="Tarea"
        )

        st.plotly_chart(
            fig_density,
            use_container_width=True
        )


# ============================================================
# EVOLUCIÓN LONGITUDINAL
# ============================================================

st.subheader("Evolución longitudinal por participante")

st.caption(
    "Permite analizar la evolución de los indicadores de un "
    "participante a través de sus diferentes sesiones."
)

if "participant_id" in filtered_df.columns:

    longitudinal_participants = sorted(
        filtered_df["participant_id"]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )

    if longitudinal_participants:

        longitudinal_pid = st.selectbox(
            "Selecciona un participante para analizar su evolución",
            longitudinal_participants,
            key="longitudinal_participant"
        )

        participant_df = filtered_df[
            filtered_df["participant_id"].astype(str) == longitudinal_pid
        ].copy()

        # Extraer el número de sesión para ordenar correctamente:
        # S001, S002, S003...

        participant_df["session_number"] = (
            participant_df["session_id"]
            .astype(str)
            .str.extract(r"(\d+)", expand=False)
        )

        participant_df["session_number"] = pd.to_numeric(
            participant_df["session_number"],
            errors="coerce"
        )

        participant_df = participant_df.sort_values(
            ["session_number", "task_type"]
        )

        # Orden cronológico correcto de las sesiones

        session_order = (
            participant_df
            .sort_values("session_number")["session_id"]
            .dropna()
            .drop_duplicates()
            .tolist()
        )

        # ----------------------------------------------------
        # Información general
        # ----------------------------------------------------

        unique_sessions = (
            participant_df["session_id"]
            .dropna()
            .nunique()
        )

        task_count = (
            participant_df["task_type"]
            .dropna()
            .nunique()
        )

        l1, l2, l3 = st.columns(3)

        l1.metric(
            "Participante",
            longitudinal_pid
        )

        l2.metric(
            "Sesiones registradas",
            unique_sessions
        )

        l3.metric(
            "Tipos de tarea realizados",
            task_count
        )

        # ----------------------------------------------------
        # Evolución del IAD experimental
        # ----------------------------------------------------

        if "interaction_continuity_score" in participant_df.columns:

            continuity_long_df = participant_df.copy()

            continuity_long_df["interaction_continuity_score"] = pd.to_numeric(
                continuity_long_df["interaction_continuity_score"],
                errors="coerce"
            )

            continuity_long_df = continuity_long_df.dropna(
                subset=["interaction_continuity_score"]
            )

            if not continuity_long_df.empty:

                fig_long_continuity = px.line(
                    continuity_long_df,
                    x="session_id",
                    y="interaction_continuity_score",
                    color="task_type",
                    markers=True,
                    title="Evolución del IAD experimental"
                )

                fig_long_continuity.update_yaxes(
                    range=[0, 100],
                    title="IAD experimental (0-100)"
                )

                continuity_session_order = sorted(
                    continuity_long_df["session_id"]
                    .dropna()
                    .astype(str)
                    .unique()
                    .tolist()
                )

                fig_long_continuity.update_xaxes (
                    title="Sesión",
                    categoryorder="array",
                    categoryarray=continuity_session_order
                )

                st.plotly_chart(
                    fig_long_continuity,
                    use_container_width=True
                )

                st.caption(
                    "Se muestran únicamente sesiones calculadas con la metodología "
                    "actual del IAD. El indicador representa continuidad de interacción "
                    "y no un porcentaje clínico de atención."
                )

            else:

                st.info(
                    "Este participante todavía no tiene sesiones calculadas "
                    "con la metodología actual del IAD."
                )

        # ----------------------------------------------------
        # Evolución de carga conductual por misma tarea
        # ----------------------------------------------------

        if (
            "behavioral_load_score" in participant_df.columns
            and "task_type" in participant_df.columns
        ):

            available_tasks = sorted(
                participant_df["task_type"]
                .dropna()
                .astype(str)
                .unique()
                .tolist()
            )

            if available_tasks:

                selected_long_task = st.selectbox(
                    "Selecciona una tarea para analizar su respuesta conductual",
                    available_tasks,
                    key="longitudinal_task"
                )

                load_long_df = participant_df[
                    participant_df["task_type"].astype(str)
                    == selected_long_task
                ].copy()

                load_long_df["behavioral_load_score"] = pd.to_numeric(
                    load_long_df["behavioral_load_score"],
                    errors="coerce"
                )

                load_long_df = load_long_df.dropna(
                    subset=["behavioral_load_score"]
                )  

                if not load_long_df.empty:

                    fig_long_load = px.line(
                        load_long_df,
                        x="session_id",
                        y="behavioral_load_score",
                        markers=True,
                        title=(
                            "Evolución de la respuesta conductual "
                            f"en {selected_long_task}"
                        )
                    )

                    fig_long_load.update_yaxes(
                        range=[0, 100],
                        title="Respuesta conductual (0-100)"
                    )

                    fig_long_load.update_xaxes(
                        title="Sesión",
                        categoryorder="array",
                        categoryarray=session_order
                    )

                    st.plotly_chart(
                        fig_long_load,
                        use_container_width=True
                    ) 

                    st.caption(
                        "La comparación se realiza únicamente entre ejecuciones "
                        "de la misma tarea, ya que el indicador conductual se "
                        "calcula de forma específica para cada tarea."
                    )

                else:

                    st.info(
                        "No existen registros válidos de respuesta conductual "
                        "para esta tarea."
                    )         


# ============================================================
# DISTRIBUCIÓN DE LA MUESTRA
# ============================================================

st.subheader("Distribución de la muestra")

st.caption(
    "Distribución descriptiva de indicadores y patrones de interacción "
    "en los registros seleccionados. El IAD incluye únicamente sesiones "
    "calculadas con la metodología actual."
)

d1, d2, d3 = st.columns(3)

# ============================================================
# Distribución del IAD experimental
# ============================================================

with d1:

    if "interaction_continuity_score" in filtered_df.columns:

        iad_distribution_df = filtered_df.copy()

        iad_distribution_df["interaction_continuity_score"] = pd.to_numeric(
            iad_distribution_df["interaction_continuity_score"],
            errors="coerce"
        )

        iad_distribution_df = iad_distribution_df.dropna(
            subset=["interaction_continuity_score"]
        )

        if not iad_distribution_df.empty:

            fig_iad_box = px.box(
                iad_distribution_df,
                y="interaction_continuity_score",
                points="all",
                title="IAD experimental"
            )

            fig_iad_box.update_yaxes(
                range=[0, 100],
                title="IAD experimental (0-100)"
            )

            st.plotly_chart(
                fig_iad_box,
                use_container_width=True
            )

        else:

            st.info(
                "Sin registros con IAD actual."
            )


# ============================================================
# Distribución de densidad de interacción
# ============================================================

with d2:

    if "interaction_density_mean" in filtered_df.columns:

        density_distribution_df = filtered_df.copy()

        density_distribution_df["interaction_density_mean"] = pd.to_numeric(
            density_distribution_df["interaction_density_mean"],
            errors="coerce"
        )

        density_distribution_df = density_distribution_df.dropna(
            subset=["interaction_density_mean"]
        )

        if not density_distribution_df.empty:

            fig_density_box = px.box(
                density_distribution_df,
                y="interaction_density_mean",
                points="all",
                title="Densidad de interacción"
            )

            fig_density_box.update_yaxes(
                title="Densidad de interacción"
            )

            st.plotly_chart(
                fig_density_box,
                use_container_width=True
            )

        else:

            st.info(
                "Sin datos de densidad de interacción."
            )


# ----------------------------------------------------
# Distribución de actividad general
# ----------------------------------------------------

with d3:

    if "activity_score" in filtered_df.columns:

        activity_distribution_df = filtered_df.copy()

        activity_distribution_df["activity_score"] = pd.to_numeric(
            activity_distribution_df["activity_score"],
            errors="coerce"
        )

        activity_distribution_df = activity_distribution_df.dropna(
            subset=["activity_score"]
        )

        if not activity_distribution_df.empty:

            fig_activity_box = px.box(
                activity_distribution_df,
                y="activity_score",
                points="all",
                title="Actividad general"
            )

            fig_activity_box.update_yaxes(
                range=[0, 100],
                title="Actividad (0-100)"
            )

            st.plotly_chart(
                fig_activity_box,
                use_container_width=True
            )

        else:

            st.info(
                "Sin datos de actividad."
            )

# ============================================================
# RESUMEN POR PARTICIPANTE
# ============================================================

st.subheader("Resumen por participante")

st.caption(
    "Vista consolidada del historial experimental de cada participante."
    "El IAD incluye únicamente sesiones calculadas con la metodología actual."
)

if "participant_id" in filtered_df.columns:

    participant_summary_rows = []

    for participant_id, participant_data in filtered_df.groupby("participant_id"):

        participant_data = participant_data.copy()

        # ----------------------------------------------------
        # Sesiones únicas
        # ----------------------------------------------------

        unique_sessions = (
            participant_data["session_id"].nunique()
            if "session_id" in participant_data.columns
            else 0
        )

        # ----------------------------------------------------
        # Última sesión
        # ----------------------------------------------------

        if "session_id" in participant_data.columns:

            session_numbers = (
                participant_data["session_id"]
                .astype(str)
                .str.extract(r"(\d+)", expand=False)
            )

            participant_data["_session_number"] = pd.to_numeric(
                session_numbers,
                errors="coerce"
            )

            participant_data = participant_data.sort_values(
                "_session_number"
            )

            last_session = (
                participant_data["session_id"].iloc[-1]
                if not participant_data.empty
                else "-"
            )

        else:
            last_session = "-"

        # ----------------------------------------------------
        # Tareas realizadas
        # ----------------------------------------------------

        tasks_completed = (
            sorted(
                participant_data["task_type"]
                .dropna()
                .astype(str)
                .unique()
                .tolist()
            )
            if "task_type" in participant_data.columns
            else []
        )

        # ----------------------------------------------------
        # IAD actual
        # ----------------------------------------------------

        iad_avg = None

        iad_session_count = 0

        if "interaction_continuity_score" in participant_data.columns:

            iad_values = pd.to_numeric(
                participant_data["interaction_continuity_score"],
                errors="coerce"
            )

            valid_iad_values = iad_values.dropna()

            iad_session_count = int(
                participant_data.loc[
                    iad_values.notna(),
                    "session_id"
                ].nunique()
            )

            if not valid_iad_values.empty:
                iad_avg = float(valid_iad_values.mean())

        # ----------------------------------------------------
        # Actividad
        # ----------------------------------------------------

        activity_avg = safe_mean(
            participant_data,
            "activity_score"
        )

        # ----------------------------------------------------
        # Verificar tareas específicas
        # ----------------------------------------------------

        has_transcription = (
            "transcription" in tasks_completed
        )

        has_reading = (
            "reading" in tasks_completed
        )

        has_nback = (
            "nback" in tasks_completed
        )

        # ----------------------------------------------------
        # Fila del participante
        # ----------------------------------------------------

        participant_summary_rows.append({
            "Participante": participant_id,
            "Sesiones": unique_sessions,
            "Última sesión": last_session,
            "IAD actual medio": (
                round(iad_avg, 1)
                if iad_avg is not None
                else "—"
            ),
            "Sesiones con IAD actual": iad_session_count,
            "Actividad media": round(activity_avg, 1),
            "Transcripción": "✓" if has_transcription else "—",
            "Lectura": "✓" if has_reading else "—",
            "N-Back": "✓" if has_nback else "—",
        })

    participant_summary_df = pd.DataFrame (
        participant_summary_rows
    )

    if not participant_summary_df.empty:

        participant_summary_df = (
            participant_summary_df
            .sort_values("Participante")
            .reset_index(drop=True)
        )

        st.dataframe(
            participant_summary_df,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info(
            "Todavía no existen participantes suficientes "
            "para generar el resumen."
        )


# ============================================================
# DESEMPEÑO EN LAS TAREAS
# ============================================================

st.subheader("Desempeño en las tareas")

st.caption(
    "Relación descriptiva entre el rendimiento observado durante las tareas "
    "y los patrones de interacción registrados. Las métricas de desempeño "
    "dependen de la tarea realizada."
)

if not filtered_analysis_df.empty:

    performance_columns = [
        "participant_id",
        "session_id",
        "task_type",
        "experimental_load_level",
        "interaction_continuity_score",
        "behavioral_load_score",
        "activity_score",
        "accuracy",
        "reaction_time_mean_ms",
        "false_alarm_rate",
        "omissions",
        "correct_count",
        "completion_ratio",
    ]

    visible_performance_columns = [
        col
        for col in performance_columns
        if col in filtered_analysis_df.columns
    ]

    performance_df = filtered_analysis_df[
        visible_performance_columns
    ].copy()

    performance_display_df = performance_df.copy()

    performance_display_df = performance_display_df.fillna("—")

    st.dataframe(
        performance_display_df,
        use_container_width=True,
        hide_index=True
    )


# ============================================================
# N-BACK: DESEMPEÑO VS INDICADORES
# ============================================================

if (
    "task_type" in filtered_analysis_df.columns
    and "accuracy" in filtered_analysis_df.columns
):

    nback_df = filtered_analysis_df[
        filtered_analysis_df["task_type"] == "nback"
    ].copy()

    nback_df["accuracy"] = pd.to_numeric(
        nback_df["accuracy"],
        errors="coerce"
    )

    nback_df = nback_df.dropna(
        subset=["accuracy"]
    )

    if not nback_df.empty:

        st.write(
            "**N-Back: precisión e indicador conductual de carga**"
        )

        st.caption(
            "Análisis exploratorio dentro de la tarea N-Back. "
            "La relación visual no implica causalidad y requiere una muestra "
            "suficiente para realizar inferencias estadísticas."
        )

        if "behavioral_load_score" in nback_df.columns:

            fig_nback_performance = px.scatter(
                nback_df,
                x="behavioral_load_score",
                y="accuracy",
                hover_data=[
                    "participant_id",
                    "session_id"
                ],
                labels={
                    "behavioral_load_score":
                        "Carga conductual (0-100)",
                    "accuracy":
                        "Precisión"
                },
                title=(
                    "Relación entre carga conductual "
                    "y precisión en N-Back"
                )
            )

            fig_nback_performance.update_yaxes(
                range=[0, 1]
            )

            st.plotly_chart(
                fig_nback_performance,
                use_container_width=True
            )


# ============================================================
# CONDICIÓN EXPERIMENTAL Y PATRONES HCI
# ============================================================

st.subheader("Condición experimental y patrones de interacción")

st.caption(
    "Comparación descriptiva de patrones HCI observados durante las "
    "condiciones experimentales. En el diseño actual, cada nivel de carga "
    "corresponde a una tarea diferente, por lo que las diferencias observadas "
    "no deben atribuirse exclusivamente a la carga experimental."
)

hci_df = filtered_df.copy()

# ------------------------------------------------------------
# Variables HCI disponibles
# ------------------------------------------------------------

hci_metric_options = {}

if "interaction_density_mean" in hci_df.columns:

    hci_metric_options[
        "Densidad de interacción"
    ] = "interaction_density_mean"

if "mouse_speed_mean" in hci_df.columns:

    hci_metric_options[
        "Velocidad promedio del mouse"
    ] = "mouse_speed_mean"

if "mouse_idle_ratio_mean" in hci_df.columns:

    hci_metric_options[
        "Proporción de inactividad del mouse"
    ] = "mouse_idle_ratio_mean"

if "low_interaction_ratio" in hci_df.columns:

    hci_metric_options[
        "Proporción de ventanas de baja interacción"
    ] = "low_interaction_ratio"

if(
    "experimental_load_level" in hci_df.columns
    and hci_metric_options
):

    selected_hci_label = st.selectbox(
        "Patrón HCI a analizar",
        list(hci_metric_options.keys()),
        key="experimental_hci_metric"
    )

    selected_hci_column = hci_metric_options[
        selected_hci_label
    ]

    hci_df[selected_hci_column] = pd.to_numeric(
        hci_df[selected_hci_column],
        errors="coerce"
    )

    hci_df = hci_df.dropna(
        subset=[
            "experimental_load_level",
            selected_hci_column
        ]
    )

    # Solo niveles experimentales reconocidos

    load_order = [
        "low",
        "medium",
        "high"
    ]

    hci_df = hci_df[
        hci_df["experimental_load_level"].isin(
            load_order
        )
    ].copy()

    if not hci_df.empty:

        hci_df["experimental_load_level"] = pd.Categorical(
            hci_df["experimental_load_level"],
            categories=load_order,
            ordered=True
        )

        # ----------------------------------------------------
        # Resumen descriptivo
        # ----------------------------------------------------

        hci_summary = (
            hci_df
            .groupby(
                "experimental_load_level",
                observed=True
            )[selected_hci_column]
            .agg([
                "mean",
                "median",
                "std",
                "count"
            ])
            .reset_index()
        )

        hci_summary.columns = [
            "Carga experimental",
            "Media",
            "Mediana",
            "Desviación estándar",
            "Registros"
        ]

        st.write(
            f"**Resumen descriptivo: {selected_hci_label}**"
        )

        st.dataframe(
            hci_summary.round(3),
            use_container_width=True,
            hide_index=True
        )

        # ----------------------------------------------------
        # Distribución
        # ----------------------------------------------------

        hover_columns = [
            col
            for col in [
                "participant_id",
                "session_id",
                "task_type"
            ]
            if col in hci_df.columns
        ]

        fig_hci_load = px.box(
            hci_df,
            x="experimental_load_level",
            y=selected_hci_column,
            points="all",
            hover_data=hover_columns,
            category_orders={
                "experimental_load_level": load_order
            },
            labels={
                "experimental_load_level":
                    "Carga experimental asignada",
                selected_hci_column:
                    selected_hci_label
            },
            title=(
                f"{selected_hci_label} según "
                "condición experimental"
            )
        )

        st.plotly_chart(
            fig_hci_load,
            use_container_width=True
        )

        # ----------------------------------------------------
        # Mostrar tarea asociada
        # ----------------------------------------------------

        if "task_type" in hci_df.columns:

            fig_hci_task = px.scatter(
                hci_df,
                x="experimental_load_level",
                y=selected_hci_column,
                color="task_type",
                hover_data=hover_columns,
                category_orders={
                    "experimental_load_level": load_order
                },
                labels={
                    "experimental_load_level":
                        "Carga experimental asignada",
                    selected_hci_column:
                        selected_hci_label,
                    "task_type":
                        "Tarea"
                },
                title=(
                    f"{selected_hci_label}: "
                    "condición experimental y tarea"
                )
            )

            st.plotly_chart(
                fig_hci_task,
                use_container_width=True
            )

        st.info(
            "Interpretación: estas gráficas permiten explorar si los patrones "
            "de interacción varían entre las condiciones del protocolo. "
            "Debido a que cada nivel de carga está asociado a una tarea "
            "diferente, no permiten separar por sí solas el efecto de la "
            "dificultad del efecto propio de la tarea."
        )

    else:

        st.info(
            "Todavía no existen registros suficientes con la variable "
            "HCI seleccionada y nivel experimental."
        )

else:

    st.info(
        "Los registros actuales todavía no contienen las variables "
        "necesarias para este análisis."
    )


# ============================================================
# EXPORTACIÓN DEL DATASET OFICIAL DEL PILOTO
# ============================================================

st.subheader("Exportar dataset oficial del piloto")

st.caption(
    "Genera un archivo de análisis que incluye únicamente registros "
    "pertenecientes a la fase oficial del piloto y procesados con la "
    "metodología vigente. No incluye códigos de acceso ni registros "
    "de consentimiento."
)

# ------------------------------------------------------------
# Construir dataset oficial independientemente de los filtros
# visuales seleccionados en el panel
# ------------------------------------------------------------

pilot_export_df = analysis_df.copy()

if "study_phase" in pilot_export_df.columns:

    pilot_export_df = pilot_export_df[
        pilot_export_df["study_phase"]
        .astype(str)
        .str.strip()
        .str.lower()
        == "pilot"
    ]

else:
    pilot_export_df = pilot_export_df.iloc[0:0]


# ------------------------------------------------------------
# Solo metodología actual
# ------------------------------------------------------------

CURRENT_SUMMARY_VERSION = "2.1"

if (
    not pilot_export_df.empty
    and "summary_version" in pilot_export_df.columns
):

    pilot_export_df["_summary_version_normalized"] = (
        pd.to_numeric(
            pilot_export_df["summary_version"],
            errors="coerce"
        )
    )

    pilot_export_df = pilot_export_df[
        pilot_export_df["_summary_version_normalized"]
        == float(CURRENT_SUMMARY_VERSION)
    ]

    pilot_export_df = pilot_export_df.drop(
        columns=["_summary_version_normalized"]
    )

else:
    pilot_export_df = pilot_export_df.iloc[0:0]


# ------------------------------------------------------------
# Columnas permitidas para exportación
# ------------------------------------------------------------

export_columns = [
    # Identificación pseudonimizada
    "participant_id",
    "session_id",

    # Diseño experimental
    "task_type",
    "task_difficulty",
    "experimental_load_level",
    "condition",
    "study_phase",

    # Versionado
    "pipeline_version",
    "feature_version",
    "summary_version",
    "iad_version",

    # Indicadores experimentales
    "interaction_continuity_score",
    "behavioral_load_score",
    "activity_score",

    # Patrones HCI
    "interaction_density_mean",
    "mouse_idle_ratio_mean",
    "low_interaction_ratio",
    "typing_rate_mean",
    "pause_ratio_mean",
    "backspace_ratio_mean",
    "mouse_speed_mean",
    "mouse_acceleration_mean",

    # Eventos / banderas
    "low_interaction_total",
    "possible_typing_strain_total",

    # Desempeño
    "accuracy",
    "reaction_time_mean_ms",
    "false_alarm_rate",
    "omissions",
    "correct_count",
    "completion_ratio",

    # Metadatos técnicos útiles
    "window_count",
    "features_file",
]

available_export_columns = [
    column
    for column in export_columns
    if column in pilot_export_df.columns
]

pilot_export_df = pilot_export_df[
    available_export_columns
].copy()


# ------------------------------------------------------------
# Estado de la exportación
# ------------------------------------------------------------

if pilot_export_df.empty:

    st.info(
        "Todavía no existen registros pertenecientes a la fase oficial "
        "del piloto con la metodología vigente. Los datos de development "
        "y prepilot no se exportan mediante este botón."
    )

else:

    export_participants = (
        pilot_export_df["participant_id"].nunique()
        if "participant_id" in pilot_export_df.columns
        else 0
    )

    export_sessions = (
        pilot_export_df[
            ["participant_id", "session_id"]
        ]
        .drop_duplicates()
        .shape[0]
        if {
            "participant_id",
            "session_id"
        }.issubset(pilot_export_df.columns)
        else 0
    )

    export_records = len(
        pilot_export_df
    )

    e1, e2, e3 = st.columns(3)

    e1.metric(
        "Participantes incluidos",
        export_participants
    )

    e2.metric(
        "Sesiones incluidas",
        export_sessions
    )

    e3.metric(
        "Registros incluidos",
        export_records
    )

    st.dataframe(
        pilot_export_df,
        use_container_width=True,
        hide_index=True
    )

    csv_data = pilot_export_df.to_csv(
        index=False
    ).encode("utf-8-sig")

    st.download_button(
        label="📥 Descargar dataset oficial del piloto",
        data=csv_data,
        file_name="fenotipado_dataset_pilot.csv",
        mime="text/csv"
    )


# ============================================================
# SESIONES / REGISTROS
# ============================================================

st.subheader("Registros de sesiones")

preferred_columns = [
    "participant_id",
    "session_id",
    "task_type",
    "task_difficulty",
    "experimental_load_level",
    "condition",
    "interaction_continuity_score",
    "behavioral_load_score",
    "activity_score",
    "interaction_density_mean",
    "mouse_idle_ratio_mean",
    "low_interaction_ratio",
]

visible_columns = [
    col
    for col in preferred_columns
    if col in filtered_df.columns
]

if filtered_df.empty:

    st.warning(
        "No existen registros que coincidan "
        "con los filtros seleccionados."
    )

else:

    st.dataframe(
        filtered_df[visible_columns],
        use_container_width=True,
        hide_index=True
    )


# ============================================================
# NOTA METODOLÓGICA
# ============================================================

st.divider()

st.caption(
    "Los indicadores presentados corresponden a métricas experimentales "
    "y patrones conductuales derivados de la interacción con el prototipo. "
    "El IAD representa continuidad de interacción y no un porcentaje clínico "
    "de atención. La respuesta conductual de carga se calcula de manera "
    "específica para cada tarea y no debe compararse directamente entre "
    "tareas diferentes. Ninguno de estos indicadores constituye por sí mismo "
    "una evaluación clínica ni un diagnóstico de TDAH."
)