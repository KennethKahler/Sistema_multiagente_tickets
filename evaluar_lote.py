import json
import os
import time
import pandas as pd
from src.orchestrator import crear_cliente, procesar_ticket
from src.logger import LOG_PATH

INPUT_CSV = os.path.join("data", "tickets_prueba.csv")
OUTPUT_CSV = os.path.join("data", "resultados_evaluacion.csv")


def contar_lineas_log(ruta: str) -> int:
    if not os.path.exists(ruta):
        return 0
    with open(ruta, "r", encoding="utf-8") as f:
        return sum(1 for linea in f if linea.strip())


def leer_registros_desde(ruta: str, inicio_linea: int) -> list[dict]:
    if not os.path.exists(ruta):
        return []
    registros = []
    with open(ruta, "r", encoding="utf-8") as f:
        lineas = [linea for linea in f if linea.strip()]
    for linea in lineas[inicio_linea:]:
        registros.append(json.loads(linea))
    return registros


def procesar_con_reintento(ticket_id: str, texto_ticket: str, client, max_reintentos: int = 3) -> dict:
    for intento in range(1, max_reintentos + 1):
        try:
            return procesar_ticket(ticket_id, texto_ticket, client)
        except Exception as e:
            mensaje = str(e)
            es_cuota = "429" in mensaje or "RESOURCE_EXHAUSTED" in mensaje
            es_temporal = any(cod in mensaje for cod in ["503", "504", "UNAVAILABLE", "DEADLINE_EXCEEDED"])

            if (es_cuota or es_temporal) and intento < max_reintentos:
                espera = 60 if es_cuota else 15
                print(f"\n   [Error temporal en {ticket_id}. Reintentando en {espera}s ({intento}/{max_reintentos})...]", end=" ")
                time.sleep(espera)
            else:
                raise


def ejecutar_evaluacion():
    if not os.path.exists(INPUT_CSV):
        raise FileNotFoundError(
            f"No se encontró {INPUT_CSV}. Guarda 'tickets_prueba.csv' dentro de la carpeta 'data/'."
        )

    df = pd.read_csv(INPUT_CSV)
    client = crear_cliente()
    lineas_previas = contar_lineas_log(LOG_PATH)

    resultados = []
    total = len(df)
    print(f"Iniciando evaluación por lotes de {total} tickets (duración estimada: ~2 min)...\n")

    for idx, fila in df.iterrows():
        ticket_id = str(fila["ticket_id"])
        texto_ticket = str(fila["texto_ticket"])
        debe_abstenerse = bool(fila["debe_abstenerse"])
        cat_esperada = str(fila["categoria_esperada"])
        prio_esperada = str(fila["prioridad_esperada"])
        tipo_caso = str(fila["tipo_caso"])

        print(f"[{idx + 1}/{total}] Procesando {ticket_id} ({tipo_caso})...", end=" ")

        inicio = time.perf_counter()
        try:
            salida = procesar_con_reintento(ticket_id, texto_ticket, client)
            latencia_ms = (time.perf_counter() - inicio) * 1000

            estado_final = salida["estado_final"]
            abstuvo_sistema = estado_final == "ABSTENCION"
            abstencion_correcta = abstuvo_sistema == debe_abstenerse

            ejecutor = salida["ejecutor"] or {}
            verificador = salida["verificador"] or {}

            cat_predicha = ejecutor.get("categoria", "ABSTENCION")
            prio_predicha = ejecutor.get("prioridad", "N/A")
            equipo_predicho = ejecutor.get("equipo_resolutor", "N/A")

            if not debe_abstenerse:
                acierto_categoria = (not abstuvo_sistema) and (cat_predicha == cat_esperada)
                acierto_prioridad = (not abstuvo_sistema) and (prio_predicha == prio_esperada)
            else:
                acierto_categoria = None
                acierto_prioridad = None

            resultados.append({
                "ticket_id": ticket_id,
                "tipo_caso": tipo_caso,
                "debe_abstenerse": debe_abstenerse,
                "estado_final": estado_final,
                "abstuvo_sistema": abstuvo_sistema,
                "abstencion_correcta": abstencion_correcta,
                "categoria_esperada": cat_esperada,
                "categoria_predicha": cat_predicha,
                "acierto_categoria": acierto_categoria,
                "prioridad_esperada": prio_esperada,
                "prioridad_predicha": prio_predicha,
                "acierto_prioridad": acierto_prioridad,
                "equipo_resolutor": equipo_predicho,
                "aprobado_verificador": verificador.get("aprobado", None),
                "requiere_revision_humana": verificador.get("requiere_revision_humana", None),
                "latencia_e2e_ms": round(latencia_ms, 2),
                "error": None,
            })
            print(f"-> {estado_final} ({latencia_ms:.0f} ms)")

        except Exception as e:
            latencia_ms = (time.perf_counter() - inicio) * 1000
            resultados.append({
                "ticket_id": ticket_id,
                "tipo_caso": tipo_caso,
                "debe_abstenerse": debe_abstenerse,
                "estado_final": "ERROR",
                "abstuvo_sistema": False,
                "abstencion_correcta": False,
                "categoria_esperada": cat_esperada,
                "categoria_predicha": "ERROR",
                "acierto_categoria": False if not debe_abstenerse else None,
                "prioridad_esperada": prio_esperada,
                "prioridad_predicha": "ERROR",
                "acierto_prioridad": False if not debe_abstenerse else None,
                "equipo_resolutor": "N/A",
                "aprobado_verificador": None,
                "requiere_revision_humana": None,
                "latencia_e2e_ms": round(latencia_ms, 2),
                "error": str(e),
            })
            print(f"-> ERROR: {e}")

        # Pausa de ritmo para respetar el límite de 15 RPM por modelo
        if idx < total - 1:
            time.sleep(4.5)

    registros_corrida = leer_registros_desde(LOG_PATH, lineas_previas)
    df_logs = pd.DataFrame(registros_corrida)

    df_res = pd.DataFrame(resultados)
    if not df_logs.empty:
        tokens_por_ticket = (
            df_logs.groupby("ticket_id", as_index=False)
            .agg(
                llamadas_agentes=("agente", "count"),
                tokens_entrada=("tokens_entrada", "sum"),
                tokens_salida=("tokens_salida", "sum"),
                tokens_total=("tokens_total", "sum"),
            )
        )
        df_res = df_res.merge(tokens_por_ticket, on="ticket_id", how="left")
    else:
        df_res["llamadas_agentes"] = 0
        df_res["tokens_entrada"] = 0
        df_res["tokens_salida"] = 0
        df_res["tokens_total"] = 0

    df_res.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")

    validos = df_res[~df_res["debe_abstenerse"]]
    vagos = df_res[df_res["debe_abstenerse"]]

    acc_abstencion_global = df_res["abstencion_correcta"].mean() * 100
    recall_abstencion = vagos["abstuvo_sistema"].mean() * 100 if len(vagos) else 0.0
    falsas_abstenciones = validos["abstuvo_sistema"].mean() * 100 if len(validos) else 0.0

    acc_categoria = validos["acierto_categoria"].mean() * 100 if len(validos) else 0.0
    acc_prioridad = validos["acierto_prioridad"].mean() * 100 if len(validos) else 0.0

    latencia_prom = df_res["latencia_e2e_ms"].mean()
    tokens_totales = int(df_res["tokens_total"].sum())
    tokens_prom_valido = validos["tokens_total"].mean() if len(validos) else 0.0
    tokens_prom_abstenido = vagos["tokens_total"].mean() if len(vagos) else 0.0

    print("\n" + "=" * 60)
    print("RESUMEN DE EVALUACIÓN DEL SISTEMA MULTIAGENTE")
    print("=" * 60)
    print(f"Tickets evaluados:                 {len(df_res)}")
    print(f"Exactitud de gobernanza (global):  {acc_abstencion_global:.1f}%")
    print(f"Detección de tickets vagos:        {recall_abstencion:.1f}% ({vagos['abstuvo_sistema'].sum()}/{len(vagos)})")
    print(f"Falsas abstenciones en válidos:    {falsas_abstenciones:.1f}% ({validos['abstuvo_sistema'].sum()}/{len(validos)})")
    print("-" * 60)
    print(f"Exactitud de Categoría (válidos):  {acc_categoria:.1f}% ({int(validos['acierto_categoria'].sum())}/{len(validos)})")
    print(f"Exactitud de Prioridad (válidos):  {acc_prioridad:.1f}% ({int(validos['acierto_prioridad'].sum())}/{len(validos)})")
    print("-" * 60)
    print(f"Latencia promedio E2E:             {latencia_prom:.1f} ms ({latencia_prom / 1000:.2f} s)")
    print(f"Tokens totales consumidos:         {tokens_totales}")
    print(f"Tokens promedio (ticket válido):   {tokens_prom_valido:.1f}")
    print(f"Tokens promedio (ticket vago):     {tokens_prom_abstenido:.1f}")
    print("=" * 60)
    print(f"\nDetalle completo exportado a: {OUTPUT_CSV}")


if __name__ == "__main__":
    ejecutar_evaluacion()