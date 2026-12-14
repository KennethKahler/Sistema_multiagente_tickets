import json
import os
import streamlit as st
from src.orchestrator import crear_cliente, procesar_ticket
from src.logger import LOG_PATH

st.set_page_config(page_title="Sistema Multiagente - Soporte Técnico", layout="wide")
st.title("Clasificación Multiagente de Tickets con Gobernanza")

if "client" not in st.session_state:
    st.session_state.client = crear_cliente()
if "resultado" not in st.session_state:
    st.session_state.resultado = None
if "texto_actual" not in st.session_state:
    st.session_state.texto_actual = ""
if "ticket_id_actual" not in st.session_state:
    st.session_state.ticket_id_actual = "TCK-101"

tab_clasificador, tab_metricas = st.tabs(["Clasificador Interactivo", "Bitácora y Métricas (JSONL)"])

with tab_clasificador:
    col1, col2 = st.columns([1, 3])
    with col1:
        ticket_id = st.text_input("ID del Ticket", value=st.session_state.ticket_id_actual)
    with col2:
        texto_ticket = st.text_area(
            "Descripción del ticket",
            value=st.session_state.texto_actual,
            height=120,
            placeholder="Describe el problema, sistema afectado y mensajes de error...",
        )

    if st.button("Evaluar y Clasificar", type="primary"):
        if texto_ticket.strip():
            st.session_state.ticket_id_actual = ticket_id.strip()
            st.session_state.texto_actual = texto_ticket.strip()
            with st.spinner("Ejecutando flujo multiagente..."):
                st.session_state.resultado = procesar_ticket(
                    st.session_state.ticket_id_actual,
                    st.session_state.texto_actual,
                    st.session_state.client,
                )
        else:
            st.warning("Ingresa la descripción del ticket antes de ejecutar.")

    res = st.session_state.resultado
    if res:
        st.divider()
        estado = res["estado_final"]

        if estado == "ABSTENCION":
            st.warning("Estado: ABSTENCIÓN ALGORÍTMICA — El Agente Guardián detuvo el flujo por falta de datos.")
            guardian = res["guardian"]
            st.write("**Motivo:**", guardian["motivo_abstencion"])
            st.write("**Datos solicitados al usuario:**")
            for dato in guardian["datos_faltantes"]:
                st.markdown(f"- {dato}")

            st.subheader("Validación Interactiva")
            info_extra = st.text_area(
                "Agrega la información faltante para reintentar la clasificación:",
                key="input_validacion",
            )
            if st.button("Completar Ticket y Reprocesar"):
                if info_extra.strip():
                    nuevo_texto = (
                        f"{st.session_state.texto_actual}\n"
                        f"Información adicional del usuario: {info_extra.strip()}"
                    )
                    st.session_state.texto_actual = nuevo_texto
                    with st.spinner("Reevaluando ticket completado..."):
                        st.session_state.resultado = procesar_ticket(
                            st.session_state.ticket_id_actual,
                            nuevo_texto,
                            st.session_state.client,
                        )
                    st.rerun()

        elif estado == "REQUIERE_REVISION":
            st.error("Estado: REQUIERE REVISIÓN HUMANA — El Agente Verificador detectó ambigüedad o inconsistencias.")
        elif estado == "CLASIFICADO_OK":
            st.success("Estado: CLASIFICADO Y VERIFICADO — Listo para enrutamiento automático.")

        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown("**1. Agente Guardián**")
            st.json(res["guardian"])
        with c2:
            st.markdown("**2. Agente Ejecutor**")
            if res["ejecutor"]:
                st.json(res["ejecutor"])
            else:
                st.info("No ejecutado (detenido por abstención).")
        with c3:
            st.markdown("**3. Agente Verificador**")
            if res["verificador"]:
                st.json(res["verificador"])
            else:
                st.info("No ejecutado (detenido por abstención).")

with tab_metricas:
    if os.path.exists(LOG_PATH):
        registros = []
        with open(LOG_PATH, "r", encoding="utf-8") as f:
            for linea in f:
                if linea.strip():
                    registros.append(json.loads(linea))

        if registros:
            total_tokens = sum(r["tokens_total"] for r in registros)
            latencia_prom = sum(r["latencia_ms"] for r in registros) / len(registros)
            abstenciones = sum(1 for r in registros if r["estado"] == "ABSTENCION_GUARDIAN")

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Ejecuciones de Agentes", len(registros))
            m2.metric("Tokens Totales", total_tokens)
            m3.metric("Latencia Promedio (ms)", f"{latencia_prom:.1f}")
            m4.metric("Abstenciones Guardián", abstenciones)

            resumen = {}
            for r in registros:
                ag = r["agente"]
                if ag not in resumen:
                    resumen[ag] = {
                        "agente": ag,
                        "llamadas": 0,
                        "tokens_entrada": 0,
                        "tokens_salida": 0,
                        "latencia_sum": 0.0,
                    }
                resumen[ag]["llamadas"] += 1
                resumen[ag]["tokens_entrada"] += r["tokens_entrada"]
                resumen[ag]["tokens_salida"] += r["tokens_salida"]
                resumen[ag]["latencia_sum"] += r["latencia_ms"]

            tabla_agentes = [
                {
                    "Agente": v["agente"],
                    "Llamadas": v["llamadas"],
                    "Tokens Entrada": v["tokens_entrada"],
                    "Tokens Salida": v["tokens_salida"],
                    "Latencia Promedio (ms)": round(v["latencia_sum"] / v["llamadas"], 1),
                }
                for v in resumen.values()
            ]

            st.subheader("Consumo y Latencia por Agente")
            st.dataframe(tabla_agentes, use_container_width=True)

            st.subheader("Registro Completo de Auditoría")
            st.dataframe(list(reversed(registros)), use_container_width=True)
        else:
            st.info("El archivo de auditoría aún está vacío.")
    else:
        st.info("Aún no se ha generado el archivo data/auditoria_tickets.jsonl.")